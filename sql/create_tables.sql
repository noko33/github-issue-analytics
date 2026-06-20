CREATE TABLE IF NOT EXISTS repositories (
    repo_full_name TEXT PRIMARY KEY,
    repo_owner TEXT NOT NULL,
    repo_name TEXT NOT NULL,
    language TEXT,
    fetched_at TEXT
);

CREATE TABLE IF NOT EXISTS issues (
    repo_full_name TEXT NOT NULL,
    issue_number INTEGER NOT NULL,
    issue_id INTEGER,
    title TEXT,
    state TEXT,
    created_at TEXT NOT NULL,
    closed_at TEXT,
    comments_count INTEGER DEFAULT 0,
    author_association TEXT,
    is_pull_request BOOLEAN NOT NULL DEFAULT 0,
    label_group TEXT,
    comments_bucket TEXT,
    close_hours REAL,
    created_week TEXT,
    closed_week TEXT,
    long_backlog BOOLEAN,
    PRIMARY KEY (repo_full_name, issue_number),
    FOREIGN KEY (repo_full_name) REFERENCES repositories(repo_full_name)
);

CREATE TABLE IF NOT EXISTS issue_labels (
    repo_full_name TEXT NOT NULL,
    issue_number INTEGER NOT NULL,
    label_name TEXT,
    label_group TEXT NOT NULL,
    FOREIGN KEY (repo_full_name, issue_number)
        REFERENCES issues(repo_full_name, issue_number)
);
