from __future__ import annotations

import json
from pathlib import Path

import pandas as pd

from src.config import Settings, safe_repo_filename


def _load_raw_payload(path: Path) -> dict:
    if not path.exists():
        return {}
    with path.open("r", encoding="utf-8") as file:
        return json.load(file)


def raw_metadata_summary(settings: Settings) -> dict[str, int]:
    pull_requests_filtered = 0
    comment_rows_available = 0
    for repo in settings.repositories:
        payload = _load_raw_payload(settings.raw_dir / f"{safe_repo_filename(repo)}.json")
        summary = payload.get("fetch_summary", {})
        pull_requests_filtered += int(summary.get("pull_requests_filtered", 0) or 0)
        comments_by_issue = payload.get("comments_by_issue", {})
        comment_rows_available += sum(len(comments or []) for comments in comments_by_issue.values())
    return {
        "pull_requests_filtered": pull_requests_filtered,
        "comment_rows_available": comment_rows_available,
    }


def validate_created_scope(issues: pd.DataFrame, settings: Settings) -> None:
    out_of_scope = issues[
        (issues["created_at"] < settings.start_date)
        | (issues["created_at"] > settings.end_date)
    ]
    if not out_of_scope.empty:
        examples = out_of_scope[
            ["repo_full_name", "issue_number", "created_at"]
        ].head(5).to_dict("records")
        raise ValueError(
            "Processed issues contain created_at values outside configured scope. "
            f"Examples: {examples}"
        )


def build_data_scope_summary(
    frames: dict[str, pd.DataFrame],
    settings: Settings,
) -> pd.DataFrame:
    issues = frames["issues"].copy()
    validate_created_scope(issues, settings)
    raw_summary = raw_metadata_summary(settings)
    closed = issues[issues["closed_at"].notna()]
    summary = pd.DataFrame(
        [
            {
                "configured_start_date": settings.start_date.isoformat(),
                "configured_end_date": settings.end_date.isoformat(),
                "actual_min_created_at": issues["created_at"].min().isoformat(),
                "actual_max_created_at": issues["created_at"].max().isoformat(),
                "actual_max_closed_at": closed["closed_at"].max().isoformat() if not closed.empty else "",
                "repositories_analyzed": ",".join(sorted(issues["repo_full_name"].unique())),
                "issue_count": int(len(issues)),
                "closed_issue_count": int(issues["closed_at"].notna().sum()),
                "open_issue_count": int(issues["closed_at"].isna().sum()),
                "pull_requests_filtered": raw_summary["pull_requests_filtered"],
                "comment_rows_available": raw_summary["comment_rows_available"],
            }
        ]
    )
    summary.to_csv(settings.results_tables_dir / "data_scope_summary.csv", index=False)
    return summary
