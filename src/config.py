from __future__ import annotations

import os
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path

from dotenv import load_dotenv


DEFAULT_REPOSITORIES = [
    "spring-projects/spring-boot",
    "mybatis/mybatis-3",
]
DEFAULT_START_DATE = "2025-01-01T00:00:00Z"
DEFAULT_END_DATE = "2025-12-31T23:59:59Z"

LABEL_PRIORITY = ["Bug", "Feature", "Documentation", "Question", "Other"]


@dataclass(frozen=True)
class Settings:
    repositories: list[str]
    start_date: datetime
    end_date: datetime
    github_token: str | None
    fetch_comments: bool
    database_path: Path
    raw_dir: Path = Path("data/raw")
    processed_dir: Path = Path("data/processed")
    results_tables_dir: Path = Path("results/tables")
    results_figures_dir: Path = Path("results/figures")


def parse_datetime(value: str) -> datetime:
    cleaned = value.strip().replace("Z", "+00:00")
    parsed = datetime.fromisoformat(cleaned)
    if parsed.tzinfo is None:
        parsed = parsed.replace(tzinfo=UTC)
    return parsed.astimezone(UTC)


def parse_repositories(value: str | None) -> list[str]:
    if not value:
        return DEFAULT_REPOSITORIES.copy()
    repos = [repo.strip() for repo in value.split(",") if repo.strip()]
    if not repos:
        raise ValueError("REPOSITORIES is set but no valid owner/name values were found.")
    for repo in repos:
        if "/" not in repo:
            raise ValueError(f"Invalid repository '{repo}'. Use owner/name format.")
    return repos


def load_settings(require_token: bool = False) -> Settings:
    load_dotenv()
    token = os.getenv("GITHUB_TOKEN")
    if require_token and not token:
        raise RuntimeError(
            "GITHUB_TOKEN is required for fetching GitHub data. "
            "Create a .env file from .env.example and add a personal access token."
        )

    settings = Settings(
        repositories=parse_repositories(os.getenv("REPOSITORIES")),
        start_date=parse_datetime(os.getenv("START_DATE", DEFAULT_START_DATE)),
        end_date=parse_datetime(os.getenv("END_DATE", DEFAULT_END_DATE)),
        github_token=token,
        fetch_comments=os.getenv("FETCH_COMMENTS", "false").strip().lower() == "true",
        database_path=Path(os.getenv("DATABASE_PATH", "data/processed/github_issues.sqlite")),
    )
    ensure_directories(settings)
    return settings


def ensure_directories(settings: Settings) -> None:
    for path in [
        settings.raw_dir,
        settings.processed_dir,
        settings.results_tables_dir,
        settings.results_figures_dir,
        settings.database_path.parent,
    ]:
        path.mkdir(parents=True, exist_ok=True)


def safe_repo_filename(repo_full_name: str) -> str:
    return repo_full_name.replace("/", "__")


def utc_now_iso() -> str:
    return datetime.now(UTC).isoformat().replace("+00:00", "Z")


def to_utc_datetime(series):
    return series.pipe(lambda s: __import__("pandas").to_datetime(s, utc=True, errors="coerce"))


def label_group_for(labels: list[str]) -> str:
    groups = {label_to_group(label) for label in labels}
    for group in LABEL_PRIORITY:
        if group in groups:
            return group
    return "Other"


def label_to_group(label_name: str | None) -> str:
    label = (label_name or "").lower()
    if any(keyword in label for keyword in ["bug", "defect", "type/bug"]):
        return "Bug"
    if any(keyword in label for keyword in ["feature", "enhancement", "proposal"]):
        return "Feature"
    if any(keyword in label for keyword in ["doc", "documentation", "docs"]):
        return "Documentation"
    if any(keyword in label for keyword in ["question", "support", "help wanted"]):
        return "Question"
    return "Other"


def comments_bucket(comments_count: int | float | None) -> str:
    try:
        count = int(comments_count or 0)
    except (TypeError, ValueError):
        count = 0
    if count == 0:
        return "0"
    if count <= 5:
        return "1-5"
    return "6+"
