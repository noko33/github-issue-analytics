from __future__ import annotations

from src.normalize_data import normalize_payloads


def test_normalize_filters_label_priority_and_comments_bucket():
    payload = {
        "repository": {
            "full_name": "owner/repo",
            "owner": "owner",
            "name": "repo",
            "language": "Java",
            "fetched_at": "2026-01-01T00:00:00Z",
        },
        "issues": [
            {
                "number": 1,
                "id": 10,
                "title": "Broken docs",
                "state": "closed",
                "created_at": "2025-01-01T00:00:00Z",
                "closed_at": "2025-01-03T00:00:00Z",
                "comments": 1,
                "author_association": "CONTRIBUTOR",
                "labels": [{"name": "documentation"}, {"name": "bug"}],
            }
        ],
    }

    frames = normalize_payloads([payload])
    issue = frames["issues"].iloc[0]

    assert issue["label_group"] == "Bug"
    assert issue["close_hours"] == 48
    assert issue["comments_bucket"] == "1-5"
    assert set(frames) == {"repositories", "issues", "issue_labels"}
