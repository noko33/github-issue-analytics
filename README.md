# GitHub Issue Analytics V1.1

GitHub Issue lifecycle and maintenance-load anomaly analysis for selected Java open-source repositories.

By default, this project analyzes Issues created in 2025 for:

- `spring-projects/spring-boot`
- `mybatis/mybatis-3`

The latest validated local run used existing raw JSON files and `python -u run_pipeline.py --skip-fetch`; no GitHub API refresh was performed during V1.1 validation.

## Current Data Scope

Values below are generated from `results/tables/data_scope_summary.csv` and `results/tables/project_summary.md`.

- Configured Issue creation window in the latest local run: `2024-01-01T00:00:00+00:00` to `2025-12-31T23:59:59+00:00`
- Actual created-at range: `2025-01-02T05:33:11+00:00` to `2025-12-31T16:13:21+00:00`
- Lifecycle observation latest close time: `2026-03-31T07:54:56+00:00`
- Repositories analyzed: 2
- Processed Issues: 4,288
- Closed Issues: 4,201
- Open 2025-created cohort backlog: 87
- Pull Requests filtered during fetch: 843
- Comment metadata rows available in raw data: 0
- Per-issue comment metadata is not fetched or used in V1.1; only Issue-level `comments_count` is used.

Backlog in this project means backlog inside the 2025-created Issue cohort. It is not the full historical repository backlog.

## Pipeline

The pipeline uses:

- Python/pandas for ETL, lifecycle fields, cohort backlog, Robust Z-score anomaly detection, drill-down tables, and statistical tests.
- SQLite/SQL for normalized storage, indexes, executed aggregation queries, and reconciliation checks.
- Streamlit and Plotly for the dashboard.

Core commands:

```powershell
python -m pip install -r requirements.txt
python -m pytest -q
python -u run_pipeline.py --skip-fetch
streamlit run dashboard/app.py
```

If `.pytest_cache` is not writable in the local environment, tests do not depend on the cache. Use:

```powershell
python -m pytest -q -p no
```

`START_DATE`, `END_DATE`, and `REPOSITORIES` are read from `.env` when present; otherwise `.env.example` defaults are used (`2025-01-01` to `2025-12-31`, Spring Boot and MyBatis).

To fetch fresh Issue metadata in the future, add a `GITHUB_TOKEN` to `.env` and run `python -u run_pipeline.py`. V1.1 defaults to `FETCH_COMMENTS=false`; slow per-Issue comment fetching is disabled.

## Data Model

SQLite database:

```text
data/processed/github_issues.sqlite
```

Core tables:

- `repositories`
- `issues`
- `issue_labels`

Processed CSVs:

- `data/processed/issues.csv`
- `data/processed/issue_labels.csv`
- `data/processed/repositories.csv`

## Metrics

V1.1 generates two weekly metric layers:

- `results/tables/weekly_repo_metrics.csv`: repository-level metrics for Overview and Anomaly Monitor.
- `results/tables/weekly_label_metrics.csv`: label and comments-bucket metrics for Drill-down.

Metrics include:

- weekly created Issue count
- weekly closed Issue count
- cohort backlog
- P50/P90 close hours
- long backlog count and share for Issues open over 30 days
- label group: Bug / Feature / Documentation / Question / Other
- comments bucket from Issue-level `comments_count`: `0`, `1-5`, `6+`

## SQL Outputs

V1.1 actually executes SQL against SQLite and exports:

- `results/tables/sql_weekly_flow.csv`
- `results/tables/sql_label_summary.csv`
- `results/tables/sql_comment_bucket_summary.csv`
- `results/tables/sql_reconciliation.csv`

SQL reconciliation currently passes for both repositories:

- `mybatis/mybatis-3`: 40 Issues, 24 closed, status `ok`
- `spring-projects/spring-boot`: 4,248 Issues, 4,177 closed, status `ok`

If SQL and pandas totals disagree, the pipeline fails.

## Anomaly Detection and Drill-down

Repository-level anomaly detection monitors:

- `created_count`
- `backlog_count`
- `p90_close_hours`

It uses an 8-week rolling robust z-score:

```text
baseline = median(previous 8 weeks)
MAD = median(abs(previous 8 weeks - baseline))
robust_z = 0.6745 * (current - baseline) / MAD
```

For `p90_close_hours`, weeks with fewer than 10 closed Issues are marked `insufficient_sample` and are not flagged as anomalies.

Latest validated output detected 8 anomaly rows. The strongest row was:

```text
spring-projects/spring-boot 2025-W32 p90_close_hours robust_z=-5.13
```

Drill-down tables:

- `results/tables/anomaly_drilldown.csv`
- `results/tables/anomaly_label_contributions.csv`
- `results/tables/anomaly_comment_bucket_contributions.csv`

Descriptions use association language such as "mainly concentrated", "associated with", and "same week"; they do not claim causality.

## Statistical Test

V1.1 runs Kruskal-Wallis for close duration by label group.

Latest validated output:

```text
p-value = 1.684e-93
lowest median: Documentation = 0.04h
highest median: Feature = 248.68h
```

## Dashboard

Run:

```powershell
streamlit run dashboard/app.py
```

Tabs:

- Overview: one metric view at a time, using repository-level totals.
- Anomaly Monitor: repository-level anomaly rows and scatter plot.
- Drill-down: select one anomaly, then inspect label and comments-bucket contribution tables.
- Issue Lifecycle: log-scale close-duration distribution and Top 20 slow Issues.
- Quality: quality summary, full checks, and statistical test table.

## Key Result Files

- `results/tables/data_scope_summary.csv`
- `results/tables/project_summary.md`
- `results/tables/data_quality_checks.csv`
- `results/tables/weekly_repo_metrics.csv`
- `results/tables/weekly_label_metrics.csv`
- `results/tables/anomaly_weeks.csv`
- `results/tables/sql_reconciliation.csv`

## Limitations

- GitHub labels vary by repository, so label-group mapping can introduce cross-repository comparison bias.
- Backlog is only for Issues created in 2025, not full repository backlog.
- V1.1 does not fetch per-Issue comments and cannot measure first maintainer response time.
- `comments_count` is used only for interaction-density buckets.
- Anomaly drill-down identifies statistical association and contribution patterns, not strict causality.
- The project does not fabricate missing data, anomalies, or conclusions; failed checks stop the pipeline or are recorded as limitations.

## Resume-Safe Summary

After the validated V1.1 run, it is safe to say the project analyzed 4,288 Issues created in 2025 across Spring Boot and MyBatis, filtered 843 Pull Requests, generated repository-level and label-level lifecycle metrics, executed SQLite aggregation queries with reconciliation, detected repository-level anomaly weeks with Robust Z-score, and visualized results in Streamlit.
