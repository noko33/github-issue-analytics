from __future__ import annotations

import pandas as pd

from src.build_metrics import build_repo_weekly_view


def test_repo_weekly_view_sums_backlog_across_label_groups():
    weekly_label_metrics = pd.DataFrame(
        [
            {
                "repo_full_name": "owner/repo",
                "week_start": pd.Timestamp("2025-01-06T00:00:00Z"),
                "label_group": "Bug",
                "comments_bucket": "0",
                "created_count": 1,
                "closed_count": 0,
                "closed_issue_count": 0,
                "backlog_count": 3,
                "long_backlog_count": 1,
            },
            {
                "repo_full_name": "owner/repo",
                "week_start": pd.Timestamp("2025-01-06T00:00:00Z"),
                "label_group": "Feature",
                "comments_bucket": "0",
                "created_count": 2,
                "closed_count": 1,
                "closed_issue_count": 1,
                "backlog_count": 4,
                "long_backlog_count": 2,
            },
        ]
    )

    repo_view = build_repo_weekly_view(weekly_label_metrics)

    assert repo_view.iloc[0]["backlog_count"] == 7
    assert repo_view.iloc[0]["created_count"] == 3
    assert repo_view.iloc[0]["closed_count"] == 1
