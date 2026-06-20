from __future__ import annotations

from pathlib import Path

import pandas as pd

from src.build_database import build_database
from src.config import Settings, parse_datetime
from src.run_sql_analysis import run_sql_analysis


def test_sql_reconciliation_matches_pandas_totals(tmp_path: Path):
    settings = Settings(
        repositories=["owner/repo"],
        start_date=parse_datetime("2025-01-01T00:00:00Z"),
        end_date=parse_datetime("2025-12-31T23:59:59Z"),
        github_token=None,
        fetch_comments=False,
        database_path=tmp_path / "test.sqlite",
        raw_dir=tmp_path,
        processed_dir=tmp_path,
        results_tables_dir=tmp_path,
        results_figures_dir=tmp_path,
    )
    issues = pd.DataFrame(
        [
            {
                "repo_full_name": "owner/repo",
                "issue_number": 1,
                "issue_id": 10,
                "title": "Bug",
                "state": "closed",
                "created_at": "2025-01-06T00:00:00Z",
                "closed_at": "2025-01-13T00:00:00Z",
                "comments_count": 2,
                "author_association": "CONTRIBUTOR",
                "is_pull_request": False,
                "label_group": "Bug",
                "comments_bucket": "1-5",
                "close_hours": 168.0,
                "created_week": "2025-01-06T00:00:00Z",
                "closed_week": "2025-01-13T00:00:00Z",
                "long_backlog": False,
            }
        ]
    )
    frames = {
        "repositories": pd.DataFrame(
            [
                {
                    "repo_full_name": "owner/repo",
                    "repo_owner": "owner",
                    "repo_name": "repo",
                    "language": "Java",
                    "fetched_at": "2026-06-20T00:00:00Z",
                }
            ]
        ),
        "issues": issues,
        "issue_labels": pd.DataFrame(
            [
                {
                    "repo_full_name": "owner/repo",
                    "issue_number": 1,
                    "label_name": "bug",
                    "label_group": "Bug",
                }
            ]
        ),
    }
    weekly_repo_metrics = pd.DataFrame(
        [
            {
                "repo_full_name": "owner/repo",
                "week_start": pd.Timestamp("2025-01-06T00:00:00Z"),
                "created_count": 1,
                "closed_count": 0,
            },
            {
                "repo_full_name": "owner/repo",
                "week_start": pd.Timestamp("2025-01-13T00:00:00Z"),
                "created_count": 0,
                "closed_count": 1,
            },
        ]
    )

    build_database(frames, settings)
    outputs = run_sql_analysis(frames, weekly_repo_metrics, settings)

    assert outputs["sql_reconciliation"].iloc[0]["status"] == "ok"
