from __future__ import annotations

import sqlite3
from pathlib import Path

import pandas as pd

from src.config import Settings


def _read_sql(query: str, database_path: Path) -> pd.DataFrame:
    with sqlite3.connect(database_path) as connection:
        return pd.read_sql_query(query, connection)


def run_sql_analysis(
    frames: dict[str, pd.DataFrame],
    weekly_repo_metrics: pd.DataFrame,
    settings: Settings,
) -> dict[str, pd.DataFrame]:
    weekly_flow = _read_sql(
        """
        WITH created AS (
            SELECT repo_full_name, created_week AS week_start, COUNT(*) AS created_count
            FROM issues
            GROUP BY repo_full_name, created_week
        ),
        closed AS (
            SELECT repo_full_name, closed_week AS week_start, COUNT(*) AS closed_count
            FROM issues
            WHERE closed_week IS NOT NULL
            GROUP BY repo_full_name, closed_week
        ),
        weeks AS (
            SELECT repo_full_name, week_start FROM created
            UNION
            SELECT repo_full_name, week_start FROM closed
        )
        SELECT
            w.repo_full_name,
            w.week_start,
            COALESCE(c.created_count, 0) AS created_count,
            COALESCE(cl.closed_count, 0) AS closed_count,
            COALESCE(c.created_count, 0) - COALESCE(cl.closed_count, 0) AS net_flow
        FROM weeks w
        LEFT JOIN created c
            ON c.repo_full_name = w.repo_full_name AND c.week_start = w.week_start
        LEFT JOIN closed cl
            ON cl.repo_full_name = w.repo_full_name AND cl.week_start = w.week_start
        ORDER BY w.repo_full_name, w.week_start
        """,
        settings.database_path,
    )
    label_summary = _read_sql(
        """
        SELECT
            repo_full_name,
            label_group,
            COUNT(*) AS issue_count,
            SUM(CASE WHEN close_hours IS NOT NULL THEN 1 ELSE 0 END) AS closed_count,
            AVG(close_hours) AS avg_close_hours
        FROM issues
        GROUP BY repo_full_name, label_group
        ORDER BY repo_full_name, label_group
        """,
        settings.database_path,
    )
    comment_bucket_summary = _read_sql(
        """
        SELECT
            repo_full_name,
            comments_bucket,
            COUNT(*) AS issue_count,
            SUM(CASE WHEN close_hours IS NOT NULL THEN 1 ELSE 0 END) AS closed_count,
            AVG(close_hours) AS avg_close_hours
        FROM issues
        GROUP BY repo_full_name, comments_bucket
        ORDER BY repo_full_name, comments_bucket
        """,
        settings.database_path,
    )

    issues = frames["issues"]
    pandas_totals = (
        issues.groupby("repo_full_name", as_index=False)
        .agg(
            pandas_issue_count=("issue_number", "count"),
            pandas_created_count=("issue_number", "count"),
            pandas_closed_count=("closed_at", lambda s: int(s.notna().sum())),
        )
    )
    sql_totals = _read_sql(
        """
        SELECT
            repo_full_name,
            COUNT(*) AS sql_issue_count,
            COUNT(*) AS sql_created_count,
            SUM(CASE WHEN closed_at IS NOT NULL THEN 1 ELSE 0 END) AS sql_closed_count
        FROM issues
        GROUP BY repo_full_name
        ORDER BY repo_full_name
        """,
        settings.database_path,
    )
    repo_metric_totals = (
        weekly_repo_metrics.groupby("repo_full_name", as_index=False)
        .agg(
            repo_metric_created_count=("created_count", "sum"),
            repo_metric_closed_count=("closed_count", "sum"),
        )
    )
    reconciliation = (
        pandas_totals.merge(sql_totals, on="repo_full_name", how="outer")
        .merge(repo_metric_totals, on="repo_full_name", how="outer")
        .fillna(0)
    )
    reconciliation["issue_count_match"] = (
        reconciliation["pandas_issue_count"].astype(int) == reconciliation["sql_issue_count"].astype(int)
    )
    reconciliation["created_count_match"] = (
        reconciliation["pandas_created_count"].astype(int)
        == reconciliation["repo_metric_created_count"].astype(int)
    ) & (
        reconciliation["sql_created_count"].astype(int)
        == reconciliation["repo_metric_created_count"].astype(int)
    )
    reconciliation["closed_count_match"] = (
        reconciliation["pandas_closed_count"].astype(int)
        == reconciliation["repo_metric_closed_count"].astype(int)
    ) & (
        reconciliation["sql_closed_count"].astype(int)
        == reconciliation["repo_metric_closed_count"].astype(int)
    )
    reconciliation["status"] = reconciliation[
        ["issue_count_match", "created_count_match", "closed_count_match"]
    ].all(axis=1).map({True: "ok", False: "mismatch"})

    outputs = {
        "sql_weekly_flow": weekly_flow,
        "sql_label_summary": label_summary,
        "sql_comment_bucket_summary": comment_bucket_summary,
        "sql_reconciliation": reconciliation,
    }
    for name, frame in outputs.items():
        frame.to_csv(settings.results_tables_dir / f"{name}.csv", index=False)

    mismatches = reconciliation[reconciliation["status"] != "ok"]
    if not mismatches.empty:
        raise ValueError(f"SQL reconciliation failed: {mismatches.to_dict('records')}")
    return outputs
