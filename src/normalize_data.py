from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import pandas as pd

from src.config import (
    Settings,
    comments_bucket,
    label_group_for,
    label_to_group,
    safe_repo_filename,
    to_utc_datetime,
)


FRAME_COLUMNS = {
    "repositories": ["repo_full_name", "repo_owner", "repo_name", "language", "fetched_at"],
    "issues": [
        "repo_full_name",
        "issue_number",
        "issue_id",
        "title",
        "state",
        "created_at",
        "closed_at",
        "comments_count",
        "author_association",
        "is_pull_request",
        "label_group",
        "comments_bucket",
    ],
    "issue_labels": ["repo_full_name", "issue_number", "label_name", "label_group"],
}


def _read_raw_files(raw_dir: Path, repositories: list[str]) -> list[dict[str, Any]]:
    files = [raw_dir / f"{safe_repo_filename(repo)}.json" for repo in repositories]
    files = [file for file in files if file.exists()]
    if not files:
        raise FileNotFoundError(
            f"No raw JSON files found in {raw_dir}. Run the fetch step after adding GITHUB_TOKEN."
        )
    payloads: list[dict[str, Any]] = []
    for file in files:
        with file.open("r", encoding="utf-8") as handle:
            payloads.append(json.load(handle))
    return payloads


def normalize_payloads(payloads: list[dict[str, Any]]) -> dict[str, pd.DataFrame]:
    repositories: list[dict[str, Any]] = []
    issues: list[dict[str, Any]] = []
    issue_labels: list[dict[str, Any]] = []

    for payload in payloads:
        repo = payload["repository"]
        repo_full_name = repo["full_name"]
        repositories.append(
            {
                "repo_full_name": repo_full_name,
                "repo_owner": repo["owner"],
                "repo_name": repo["name"],
                "language": repo.get("language"),
                "fetched_at": repo.get("fetched_at"),
            }
        )
        for issue in payload.get("issues", []):
            issue_number = int(issue["number"])
            labels = [label.get("name", "") for label in issue.get("labels", [])]
            issue_label_group = label_group_for(labels)
            issue_comment_count = issue.get("comments", 0)
            issues.append(
                {
                    "repo_full_name": repo_full_name,
                    "issue_number": issue_number,
                    "issue_id": issue.get("id"),
                    "title": issue.get("title"),
                    "state": issue.get("state"),
                    "created_at": issue.get("created_at"),
                    "closed_at": issue.get("closed_at"),
                    "comments_count": issue_comment_count,
                    "author_association": issue.get("author_association"),
                    "is_pull_request": "pull_request" in issue,
                    "label_group": issue_label_group,
                    "comments_bucket": comments_bucket(issue_comment_count),
                }
            )
            if labels:
                for label in labels:
                    issue_labels.append(
                        {
                            "repo_full_name": repo_full_name,
                            "issue_number": issue_number,
                            "label_name": label,
                            "label_group": label_to_group(label),
                        }
                    )
            else:
                issue_labels.append(
                    {
                        "repo_full_name": repo_full_name,
                        "issue_number": issue_number,
                        "label_name": None,
                        "label_group": "Other",
                    }
                )
    frames = {
        "repositories": pd.DataFrame(repositories, columns=FRAME_COLUMNS["repositories"]).drop_duplicates("repo_full_name"),
        "issues": pd.DataFrame(issues, columns=FRAME_COLUMNS["issues"]),
        "issue_labels": pd.DataFrame(issue_labels, columns=FRAME_COLUMNS["issue_labels"]),
    }
    return enrich_issues(frames)


def enrich_issues(frames: dict[str, pd.DataFrame]) -> dict[str, pd.DataFrame]:
    issues = frames["issues"].copy()
    if issues.empty:
        raise ValueError("No issues were found after normalization.")

    issues["created_at"] = to_utc_datetime(issues["created_at"])
    issues["closed_at"] = to_utc_datetime(issues["closed_at"])
    issues["close_hours"] = (
        (issues["closed_at"] - issues["created_at"]).dt.total_seconds() / 3600
    )
    issues.loc[issues["closed_at"].isna(), "close_hours"] = pd.NA
    issues["created_week"] = week_start(issues["created_at"])
    issues["closed_week"] = week_start(issues["closed_at"])
    issues["long_backlog"] = (
        issues["closed_at"].isna()
        & ((pd.Timestamp.now(tz="UTC") - issues["created_at"]).dt.days > 30)
    )

    frames["issues"] = issues
    return frames


def week_start(values: pd.Series) -> pd.Series:
    normalized = values.dt.normalize()
    weekday = values.dt.weekday
    return normalized - pd.to_timedelta(weekday.fillna(0), unit="D")


def write_processed_frames(frames: dict[str, pd.DataFrame], settings: Settings) -> None:
    for name, frame in frames.items():
        frame.to_csv(settings.processed_dir / f"{name}.csv", index=False)


def run_normalization(settings: Settings) -> dict[str, pd.DataFrame]:
    frames = normalize_payloads(_read_raw_files(settings.raw_dir, settings.repositories))
    write_processed_frames(frames, settings)
    return frames


def run_quality_checks(frames: dict[str, pd.DataFrame]) -> pd.DataFrame:
    issues = frames["issues"]
    labels = frames["issue_labels"]
    checks = [
        {
            "check_name": "unique_issue_key",
            "metric_value": int(
                issues.duplicated(["repo_full_name", "issue_number"]).sum() == 0
            ),
            "details": "1 means repo_full_name + issue_number is unique.",
        },
        {
            "check_name": "pull_requests_filtered",
            "metric_value": int((~issues["is_pull_request"]).all()),
            "details": "1 means no pull request records are present.",
        },
        {
            "check_name": "negative_close_hours",
            "metric_value": int(issues["close_hours"].dropna().lt(0).sum()),
            "details": "Must be 0.",
        },
        {
            "check_name": "missing_label_rate",
            "metric_value": float(labels["label_name"].isna().mean()) if not labels.empty else 1.0,
            "details": "Share of issue-label rows with no raw label.",
        },
    ]
    monthly_counts = (
        issues.assign(month=issues["created_at"].dt.strftime("%Y-%m"))
        .groupby(["repo_full_name", "month"], as_index=False)
        .size()
        .rename(columns={"size": "issue_count"})
    )
    for _, row in monthly_counts.iterrows():
        checks.append(
            {
                "check_name": "monthly_issue_count",
                "metric_value": int(row["issue_count"]),
                "details": f"{row['repo_full_name']} {row['month']}",
            }
        )
    return pd.DataFrame(checks)
