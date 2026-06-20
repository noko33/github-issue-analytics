from __future__ import annotations

import numpy as np
import pandas as pd

from src.config import Settings


def _week_range(issues: pd.DataFrame) -> pd.DatetimeIndex:
    start = issues["created_week"].min()
    candidates = [issues["created_week"].max(), issues["closed_week"].max()]
    valid_candidates = [candidate for candidate in candidates if pd.notna(candidate)]
    end = max(valid_candidates)
    return pd.date_range(start=start, end=end, freq="W-MON", tz="UTC")


def build_weekly_metrics(frames: dict[str, pd.DataFrame], settings: Settings) -> pd.DataFrame:
    issues = frames["issues"].copy()
    repos = sorted(issues["repo_full_name"].unique())
    groups = sorted(issues["label_group"].fillna("Other").unique())
    weeks = _week_range(issues)
    base = pd.MultiIndex.from_product(
        [repos, groups, weeks], names=["repo_full_name", "label_group", "week_start"]
    ).to_frame(index=False)

    created = (
        issues.groupby(["repo_full_name", "label_group", "created_week"], as_index=False)
        .size()
        .rename(columns={"created_week": "week_start", "size": "created_count"})
    )
    closed = (
        issues.dropna(subset=["closed_week"])
        .groupby(["repo_full_name", "label_group", "closed_week"], as_index=False)
        .size()
        .rename(columns={"closed_week": "week_start", "size": "closed_count"})
    )
    closed_durations = (
        issues.dropna(subset=["close_hours", "closed_week"])
        .groupby(["repo_full_name", "label_group", "closed_week"], as_index=False)
        .agg(
            p50_close_hours=("close_hours", "median"),
            p90_close_hours=("close_hours", lambda s: float(np.nanpercentile(s, 90))),
            avg_close_hours=("close_hours", "mean"),
            over_14d_closed_share=("close_hours", lambda s: float((s > 14 * 24).mean())),
        )
        .rename(columns={"closed_week": "week_start"})
    )
    response = (
        issues.dropna(subset=["first_maintainer_response_hours"])
        .groupby(["repo_full_name", "label_group", "created_week"], as_index=False)
        .agg(
            median_first_maintainer_response_hours=(
                "first_maintainer_response_hours",
                "median",
            ),
            response_within_48h_share=("has_response_within_48h", "mean"),
        )
        .rename(columns={"created_week": "week_start"})
    )

    weekly = (
        base.merge(created, on=["repo_full_name", "label_group", "week_start"], how="left")
        .merge(closed, on=["repo_full_name", "label_group", "week_start"], how="left")
        .merge(closed_durations, on=["repo_full_name", "label_group", "week_start"], how="left")
        .merge(response, on=["repo_full_name", "label_group", "week_start"], how="left")
    )
    weekly[["created_count", "closed_count"]] = weekly[
        ["created_count", "closed_count"]
    ].fillna(0).astype(int)
    weekly["net_flow"] = weekly["created_count"] - weekly["closed_count"]

    backlog_rows: list[dict[str, object]] = []
    for _, row in base.iterrows():
        week_end = row["week_start"] + pd.Timedelta(days=6, hours=23, minutes=59, seconds=59)
        mask = (
            (issues["repo_full_name"] == row["repo_full_name"])
            & (issues["label_group"] == row["label_group"])
            & (issues["created_at"] <= week_end)
            & (issues["closed_at"].isna() | (issues["closed_at"] > week_end))
        )
        long_mask = mask & ((week_end - issues["created_at"]).dt.days > 30)
        backlog_count = int(mask.sum())
        long_backlog_count = int(long_mask.sum())
        backlog_rows.append(
            {
                "repo_full_name": row["repo_full_name"],
                "label_group": row["label_group"],
                "week_start": row["week_start"],
                "backlog_count": backlog_count,
                "long_backlog_count": long_backlog_count,
                "long_backlog_share": long_backlog_count / backlog_count if backlog_count else 0.0,
            }
        )
    backlog = pd.DataFrame(backlog_rows)
    weekly = weekly.merge(backlog, on=["repo_full_name", "label_group", "week_start"], how="left")
    weekly["week"] = weekly["week_start"].dt.strftime("%G-W%V")
    weekly = weekly.sort_values(["repo_full_name", "label_group", "week_start"])
    weekly.to_csv(settings.results_tables_dir / "weekly_metrics.csv", index=False)
    return weekly


def build_issue_lifecycle_tables(frames: dict[str, pd.DataFrame], settings: Settings) -> dict[str, pd.DataFrame]:
    issues = frames["issues"].copy()
    lifecycle_summary = (
        issues.groupby(["repo_full_name", "label_group"], as_index=False)
        .agg(
            issue_count=("issue_number", "count"),
            closed_count=("close_hours", lambda s: int(s.notna().sum())),
            p50_close_hours=("close_hours", "median"),
            p90_close_hours=("close_hours", lambda s: float(np.nanpercentile(s.dropna(), 90)) if s.notna().any() else np.nan),
            avg_close_hours=("close_hours", "mean"),
            long_backlog_count=("long_backlog", "sum"),
            has_maintainer_response_share=("has_maintainer_response", "mean"),
        )
    )
    top_slow = (
        issues.dropna(subset=["close_hours"])
        .sort_values(["repo_full_name", "close_hours"], ascending=[True, False])
        .groupby("repo_full_name")
        .head(20)[
            [
                "repo_full_name",
                "issue_number",
                "created_at",
                "closed_at",
                "label_group",
                "close_hours",
            ]
        ]
    )
    lifecycle_summary.to_csv(settings.results_tables_dir / "lifecycle_summary.csv", index=False)
    top_slow.to_csv(settings.results_tables_dir / "top_slow_issues.csv", index=False)
    return {"lifecycle_summary": lifecycle_summary, "top_slow_issues": top_slow}
