from __future__ import annotations

from src.normalize_data import normalize_payloads


def test_normalize_filters_label_priority_and_response_hours():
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
                "created_at": "2024-01-01T00:00:00Z",
                "closed_at": "2024-01-03T00:00:00Z",
                "comments": 1,
                "author_association": "CONTRIBUTOR",
                "labels": [{"name": "documentation"}, {"name": "bug"}],
            }
        ],
        "comments_by_issue": {
            "1": [
                {
                    "id": 100,
                    "created_at": "2024-01-01T12:00:00Z",
                    "author_association": "MEMBER",
                }
            ]
        },
    }

    frames = normalize_payloads([payload])
    issue = frames["issues"].iloc[0]

    assert issue["label_group"] == "Bug"
    assert issue["close_hours"] == 48
    assert issue["first_maintainer_response_hours"] == 12
    assert bool(issue["has_response_within_48h"]) is True
