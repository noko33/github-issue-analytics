from __future__ import annotations

import pandas as pd
from sqlalchemy import create_engine, text

from src.config import Settings


def build_database(frames: dict[str, pd.DataFrame], settings: Settings) -> None:
    engine = create_engine(f"sqlite:///{settings.database_path}")
    with engine.begin() as connection:
        for table_name, frame in frames.items():
            frame.to_sql(table_name, connection, if_exists="replace", index=False)
        connection.execute(
            text(
                "CREATE UNIQUE INDEX IF NOT EXISTS idx_issues_key "
                "ON issues(repo_full_name, issue_number)"
            )
        )
        connection.execute(
            text(
                "CREATE INDEX IF NOT EXISTS idx_issue_labels_key "
                "ON issue_labels(repo_full_name, issue_number)"
            )
        )
        connection.execute(
            text(
                "CREATE INDEX IF NOT EXISTS idx_comments_key "
                "ON issue_comments(repo_full_name, issue_number)"
            )
        )
