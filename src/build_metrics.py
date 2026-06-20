from __future__ import annotations

import numpy as np
import pandas as pd

from src.config import Settings


COMMENTS_BUCKETS = ["0", "1-5", "6+"]


def _week_range(issues: pd.DataFrame) -> pd.DatetimeIndex:
    start = issues["created_week"].min()
    candidates = [issues["created_week"].max(), issues["closed_week"].max()]
    valid_candidates = [candidate for candidate in candidates if pd.notna(candidate)]
    end = max(valid_candidates)
    return pd.date_range(start=start, end=end, freq="W-MON", tz="UTC")


def _duration_summary(issues: pd.DataFrame, group_columns: list[str]) -> pd.DataFrame:
    closed = issues.dropna(subset=["close_hours", "closed_week"])
    if closed.empty:
        return pd.DataFrame(columns=group_columns + ["week_start"])
    return (
        closed.groupby(group_columns + ["closed_week"], as_index=False)
        .agg(
            closed_issue_count=("issue_number", "count"),
            p50_close_hours=("close_hours", "median"),
            p90_close_hours=("close_hours", lambda s: float(np.nanpercentile(s, 90))),
            avg_close_hours=("close_hours", "mean"),
            over_14d_closed_share=("close_hours", lambda s: float((s > 14 * 24).mean())),
        )
        .rename(columns={"closed_week": "week_start"})
    )


def _add_backlog(
    weekly: pd.DataFrame,
    issues: pd.DataFrame,
    group_columns: list[str],
) -> pd.DataFrame:
    rows: list[dict[str, object]] = []
    keys = weekly[group_columns + ["week_start"]].drop_duplicates()
    for _, row in keys.iterrows():
        week_end = row["week_start"] + pd.Timedelta(days=6, hours=23, minutes=59, seconds=59)
        mask = (issues["created_at"] <= week_end) & (
            issues["closed_at"].isna() | (issues["closed_at"] > week_end)
        )
        for column in group_columns:
            mask &= issues[column] == row[column]
        long_mask = mask & ((week_end - issues["created_at"]).dt.days > 30)
        backlog_count = int(mask.sum())
        long_backlog_count = int(long_mask.sum())
        rows.append(
            {
                **{column: row[column] for column in group_columns},
                "week_start": row["week_start"],
                "backlog_count": backlog_count,
                "long_backlog_count": long_backlog_count,
                "long_backlog_share": long_backlog_count / backlog_count if backlog_count else 0.0,
            }
        )
    backlog = pd.DataFrame(rows)
    return weekly.merge(backlog, on=group_columns + ["week_start"], how="left")


def build_weekly_label_metrics(
    frames: dict[str, pd.DataFrame],
    settings: Settings,
) -> pd.DataFrame:
    issues = frames["issues"].copy()
    repos = sorted(issues["repo_full_name"].unique())
    groups = sorted(issues["label_group"].fillna("Other").unique())
    weeks = _week_range(issues)
    group_columns = ["repo_full_name", "label_group", "comments_bucket"]
    base = pd.MultiIndex.from_product(
        [repos, groups, COMMENTS_BUCKETS, weeks],
        names=group_columns + ["week_start"],
    ).to_frame(index=False)

    created = (
        issues.groupby(group_columns + ["created_week"], as_index=False)
        .size()
        .rename(columns={"created_week": "week_start", "size": "created_count"})
    )
    closed = (
        issues.dropna(subset=["closed_week"])
        .groupby(group_columns + ["closed_week"], as_index=False)
        .size()
        .rename(columns={"closed_week": "week_start", "size": "closed_count"})
    )
    weekly = (
        base.merge(created, on=group_columns + ["week_start"], how="left")
        .merge(closed, on=group_columns + ["week_start"], how="left")
        .merge(_duration_summary(issues, group_columns), on=group_columns + ["week_start"], how="left")
    )
    weekly[["created_count", "closed_count"]] = weekly[
        ["created_count", "closed_count"]
    ].fillna(0).astype(int)
    weekly["closed_issue_count"] = weekly["closed_issue_count"].fillna(0).astype(int)
    weekly["net_flow"] = weekly["created_count"] - weekly["closed_count"]
    weekly = _add_backlog(weekly, issues, group_columns)
    weekly["week"] = weekly["week_start"].dt.strftime("%G-W%V")
    weekly = weekly.sort_values(group_columns + ["week_start"])
    weekly.to_csv(settings.results_tables_dir / "weekly_label_metrics.csv", index=False)
    weekly.to_csv(settings.results_tables_dir / "weekly_metrics.csv", index=False)
    return weekly


def build_weekly_repo_metrics(
    frames: dict[str, pd.DataFrame],
    settings: Settings,
) -> pd.DataFrame:
    issues = frames["issues"].copy()
    repos = sorted(issues["repo_full_name"].unique())
    weeks = _week_range(issues)
    group_columns = ["repo_full_name"]
    base = pd.MultiIndex.from_product(
        [repos, weeks],
        names=group_columns + ["week_start"],
    ).to_frame(index=False)

    created = (
        issues.groupby(group_columns + ["created_week"], as_index=False)
        .size()
        .rename(columns={"created_week": "week_start", "size": "created_count"})
    )
    closed = (
        issues.dropna(subset=["closed_week"])
        .groupby(group_columns + ["closed_week"], as_index=False)
        .size()
        .rename(columns={"closed_week": "week_start", "size": "closed_count"})
    )
    weekly = (
        base.merge(created, on=group_columns + ["week_start"], how="left")
        .merge(closed, on=group_columns + ["week_start"], how="left")
        .merge(_duration_summary(issues, group_columns), on=group_columns + ["week_start"], how="left")
    )
    weekly[["created_count", "closed_count"]] = weekly[
        ["created_count", "closed_count"]
    ].fillna(0).astype(int)
    weekly["closed_issue_count"] = weekly["closed_issue_count"].fillna(0).astype(int)
    weekly["net_flow"] = weekly["created_count"] - weekly["closed_count"]
    weekly = _add_backlog(weekly, issues, group_columns)
    weekly["week"] = weekly["week_start"].dt.strftime("%G-W%V")
    weekly = weekly.sort_values(group_columns + ["week_start"])
    weekly.to_csv(settings.results_tables_dir / "weekly_repo_metrics.csv", index=False)
    return weekly


def build_repo_weekly_view(weekly_label_metrics: pd.DataFrame) -> pd.DataFrame:
    grouped = weekly_label_metrics.groupby(["repo_full_name", "week_start"], as_index=False).agg(
        created_count=("created_count", "sum"),
        closed_count=("closed_count", "sum"),
        closed_issue_count=("closed_issue_count", "sum"),
        backlog_count=("backlog_count", "sum"),
        long_backlog_count=("long_backlog_count", "sum"),
    )
    grouped["net_flow"] = grouped["created_count"] - grouped["closed_count"]
    grouped["long_backlog_share"] = grouped["long_backlog_count"] / grouped["backlog_count"].replace(0, np.nan)
    grouped["long_backlog_share"] = grouped["long_backlog_share"].fillna(0.0)
    grouped["week"] = grouped["week_start"].dt.strftime("%G-W%V")
    return grouped.sort_values(["repo_full_name", "week_start"])


def build_weekly_metrics(frames: dict[str, pd.DataFrame], settings: Settings) -> pd.DataFrame:
    return build_weekly_label_metrics(frames, settings)


def build_issue_lifecycle_tables(
    frames: dict[str, pd.DataFrame],
    settings: Settings,
) -> dict[str, pd.DataFrame]:
    issues = frames["issues"].copy()
    lifecycle_summary = (
        issues.groupby(["repo_full_name", "label_group", "comments_bucket"], as_index=False)
        .agg(
            issue_count=("issue_number", "count"),
            closed_count=("close_hours", lambda s: int(s.notna().sum())),
            p50_close_hours=("close_hours", "median"),
            p90_close_hours=(
                "close_hours",
                lambda s: float(np.nanpercentile(s.dropna(), 90)) if s.notna().any() else np.nan,
            ),
            avg_close_hours=("close_hours", "mean"),
            long_backlog_count=("long_backlog", "sum"),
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
                "comments_bucket",
                "close_hours",
            ]
        ]
    )
    lifecycle_summary.to_csv(settings.results_tables_dir / "lifecycle_summary.csv", index=False)
    top_slow.to_csv(settings.results_tables_dir / "top_slow_issues.csv", index=False)
    return {"lifecycle_summary": lifecycle_summary, "top_slow_issues": top_slow}
