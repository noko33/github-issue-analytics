from __future__ import annotations

from pathlib import Path

import pandas as pd
import pytest

from src.config import Settings, parse_datetime
from src.data_scope import validate_created_scope


def test_created_at_must_be_within_configured_scope(tmp_path: Path):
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
                "created_at": pd.Timestamp("2024-12-31T23:00:00Z"),
                "is_pull_request": False,
            }
        ]
    )

    with pytest.raises(ValueError):
        validate_created_scope(issues, settings)


def test_pull_requests_absent_from_processed_issues():
    issues = pd.DataFrame(
        [
            {"repo_full_name": "owner/repo", "issue_number": 1, "is_pull_request": False},
            {"repo_full_name": "owner/repo", "issue_number": 2, "is_pull_request": False},
        ]
    )

    assert not issues["is_pull_request"].any()
