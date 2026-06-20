from __future__ import annotations

import json
from dataclasses import asdict, dataclass
from datetime import datetime
from pathlib import Path
from typing import Any

import requests
from tenacity import retry, retry_if_exception_type, stop_after_attempt, wait_exponential

from src.config import Settings, load_settings, safe_repo_filename, utc_now_iso


API_BASE = "https://api.github.com"


class GitHubApiError(RuntimeError):
    pass


@dataclass
class FetchSummary:
    repo_full_name: str
    fetched_at: str
    start_date: str
    end_date: str
    issues_saved: int = 0
    pull_requests_filtered: int = 0
    requests_failed: int = 0
    comments_saved: int = 0


class GitHubClient:
    def __init__(self, token: str) -> None:
        self.session = requests.Session()
        self.session.headers.update(
            {
                "Accept": "application/vnd.github+json",
                "Authorization": f"Bearer {token}",
                "X-GitHub-Api-Version": "2022-11-28",
                "User-Agent": "github-issue-analytics-mvp",
            }
        )

    @retry(
        retry=retry_if_exception_type((requests.RequestException, GitHubApiError)),
        wait=wait_exponential(multiplier=1, min=2, max=60),
        stop=stop_after_attempt(5),
        reraise=True,
    )
    def get_json(self, url: str, params: dict[str, Any] | None = None) -> requests.Response:
        response = self.session.get(url, params=params, timeout=30)
        if response.status_code in {403, 429} or 500 <= response.status_code < 600:
            raise GitHubApiError(
                f"GitHub API request failed with {response.status_code}: {response.text[:300]}"
            )
        if response.status_code >= 400:
            raise GitHubApiError(
                f"GitHub API request failed with {response.status_code}: {response.text[:300]}"
            )
        return response

    def get_paginated(self, url: str, params: dict[str, Any] | None = None) -> list[dict[str, Any]]:
        records: list[dict[str, Any]] = []
        next_url: str | None = url
        next_params = params.copy() if params else {}
        while next_url:
            response = self.get_json(next_url, next_params)
            payload = response.json()
            if not isinstance(payload, list):
                raise GitHubApiError(f"Expected a list response from {next_url}")
            records.extend(payload)
            next_url = response.links.get("next", {}).get("url")
            next_params = {}
        return records


def fetch_repository(client: GitHubClient, repo_full_name: str, settings: Settings) -> FetchSummary:
    owner, repo = repo_full_name.split("/", 1)
    summary = FetchSummary(
        repo_full_name=repo_full_name,
        fetched_at=utc_now_iso(),
        start_date=settings.start_date.isoformat(),
        end_date=settings.end_date.isoformat(),
    )
    repo_meta = client.get_json(f"{API_BASE}/repos/{owner}/{repo}").json()
    issues: list[dict[str, Any]] = []
    comments_by_issue: dict[str, list[dict[str, Any]]] = {}

    page = 1
    while True:
        response = client.get_json(
            f"{API_BASE}/repos/{owner}/{repo}/issues",
            {
                "state": "all",
                "sort": "created",
                "direction": "asc",
                "since": settings.start_date.isoformat().replace("+00:00", "Z"),
                "per_page": 100,
                "page": page,
            },
        )
        page_payload = response.json()
        if not page_payload:
            break
        stop_due_to_end = False
        for issue in page_payload:
            created_at = datetime.fromisoformat(issue["created_at"].replace("Z", "+00:00"))
            if created_at > settings.end_date:
                stop_due_to_end = True
                continue
            if created_at < settings.start_date:
                continue
            if "pull_request" in issue:
                summary.pull_requests_filtered += 1
                continue
            issues.append(issue)
            issue_number = str(issue["number"])
            comments = client.get_paginated(issue["comments_url"], {"per_page": 100})
            metadata = [
                {
                    "id": comment.get("id"),
                    "created_at": comment.get("created_at"),
                    "author_association": comment.get("author_association"),
                    "user_login": (comment.get("user") or {}).get("login"),
                }
                for comment in comments
            ]
            comments_by_issue[issue_number] = metadata
            summary.comments_saved += len(metadata)
        if stop_due_to_end or "next" not in response.links:
            break
        page += 1

    summary.issues_saved = len(issues)
    output = {
        "repository": {
            "full_name": repo_meta.get("full_name", repo_full_name),
            "owner": (repo_meta.get("owner") or {}).get("login", owner),
            "name": repo_meta.get("name", repo),
            "language": repo_meta.get("language"),
            "fetched_at": summary.fetched_at,
        },
        "issues": issues,
        "comments_by_issue": comments_by_issue,
        "fetch_summary": asdict(summary),
    }
    output_path = settings.raw_dir / f"{safe_repo_filename(repo_full_name)}.json"
    with output_path.open("w", encoding="utf-8") as file:
        json.dump(output, file, ensure_ascii=False, indent=2)
    return summary


def fetch_all(settings: Settings) -> list[FetchSummary]:
    if not settings.github_token:
        raise RuntimeError(
            "GITHUB_TOKEN is required for API fetches. Add it to .env or run with --skip-fetch "
            "after placing raw JSON files in data/raw."
        )
    client = GitHubClient(settings.github_token)
    summaries = [fetch_repository(client, repo, settings) for repo in settings.repositories]
    summary_path = settings.results_tables_dir / "fetch_log.csv"
    import pandas as pd

    pd.DataFrame([asdict(summary) for summary in summaries]).to_csv(summary_path, index=False)
    return summaries


if __name__ == "__main__":
    fetch_all(load_settings(require_token=True))
