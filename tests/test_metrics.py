from __future__ import annotations

from pathlib import Path

import pandas as pd

from src.build_metrics import build_weekly_metrics
from src.config import Settings, parse_datetime


def test_build_weekly_metrics_counts_created_and_closed(tmp_path: Path):
    settings = Settings(
        repositories=["owner/repo"],
        start_date=parse_datetime("2025-01-01T00:00:00Z"),
        end_date=parse_datetime("2025-02-01T00:00:00Z"),
        github_token=None,
        fetch_comments=False,
        database_path=tmp_path / "test.sqlite",
        results_tables_dir=tmp_path,
    )
    issues = pd.DataFrame(
        [
            {
                "repo_full_name": "owner/repo",
                "issue_number": 1,
                "label_group": "Bug",
                "comments_bucket": "1-5",
                "created_at": pd.Timestamp("2025-01-06T00:00:00Z"),
                "closed_at": pd.Timestamp("2025-01-13T00:00:00Z"),
                "created_week": pd.Timestamp("2025-01-06T00:00:00Z"),
                "closed_week": pd.Timestamp("2025-01-13T00:00:00Z"),
                "close_hours": 168.0,
                "long_backlog": False,
            }
        ]
    )
    weekly = build_weekly_metrics({"issues": issues}, settings)
    first_week = weekly[
        (weekly["week_start"] == pd.Timestamp("2025-01-06T00:00:00Z"))
        & (weekly["comments_bucket"] == "1-5")
    ].iloc[0]
    second_week = weekly[
        (weekly["week_start"] == pd.Timestamp("2025-01-13T00:00:00Z"))
        & (weekly["comments_bucket"] == "1-5")
    ].iloc[0]

    assert first_week["created_count"] == 1
    assert second_week["closed_count"] == 1
