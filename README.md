# GitHub Issue Analytics

Analyze public GitHub issue lifecycle signals for Java open-source projects: issue inflow, closure, backlog, maintainer response, anomaly weeks, and drill-down contribution factors.

This MVP uses GitHub REST API data only. It identifies statistical associations and contribution patterns; it does not claim strict causality.

## Project Goal

Build a reproducible analytics pipeline and Streamlit dashboard for issue lifecycle and maintenance-load diagnosis.

Default repositories:

- `spring-projects/spring-boot`
- `mybatis/mybatis-3`
- `apache/dubbo`

Default window: `2024-01-01` to `2025-12-31`.

## Business Questions

- Which repositories show weekly issue inflow spikes, closure drops, or backlog growth?
- Which repository and label groups close more slowly?
- Are anomalies concentrated in Bug, Feature, Documentation, Question, or Other issues?
- Is first maintainer response associated with close duration?
- Which repository, label, and interaction patterns contribute to anomaly weeks?

## Data Source and Scope

Data comes from the public GitHub REST API. The fetcher stores issue metadata, raw labels, standardized label groups, and comment metadata. Comment bodies are not stored.

Pull requests returned by the GitHub Issues API are filtered out when the `pull_request` field is present.

## Data Model

Core tables:

- `repositories`
- `issues`
- `issue_labels`
- `issue_comments`

SQLite output path defaults to `data/processed/github_issues.sqlite`.

## Metric Definitions

- `created_count`: issues created in a week
- `closed_count`: issues closed in a week
- `net_flow`: `created_count - closed_count`
- `backlog_count`: issues open at the end of a week
- `close_hours`: `closed_at - created_at`
- `first_maintainer_response_hours`: first OWNER, MEMBER, or COLLABORATOR comment after issue creation
- `long_backlog`: currently open issues older than 30 days

## Data Quality Checks

The pipeline writes `results/tables/data_quality_checks.csv` with:

- unique issue key check
- pull request filtering check
- negative close duration count
- missing label rate
- comment metadata missing rate
- monthly issue counts by repository

## Anomaly Detection Method

For each repository and label group, the pipeline monitors:

- `created_count`
- `backlog_count`
- `p90_close_hours`
- `median_first_maintainer_response_hours`

It uses an 8-week rolling robust z-score:

```text
baseline = median(previous 8 weeks)
MAD = median(abs(previous 8 weeks - baseline))
robust_z = 0.6745 * (current - baseline) / MAD
```

Rows with insufficient history or zero MAD are marked and not forced into anomaly status. `abs(robust_z) >= 3.5` is anomalous.

## Drill-down Method

For anomaly weeks, `results/tables/anomaly_drilldown.csv` compares current created and closed counts against the prior 8-week baseline by repository and label group. Generated descriptions are association statements, not causal explanations.

## Statistical Tests

The MVP runs:

- Kruskal-Wallis for close duration by label group
- Mann-Whitney U for close duration with vs without maintainer response

Results include p-values, sample sizes, direction summaries, and status flags.

## Dashboard

Run:

```bash
streamlit run dashboard/app.py
```

Tabs:

- Overview
- Anomaly Monitor
- Drill-down
- Issue Lifecycle
- Quality

## How to Run

Create and fill `.env`:

```bash
cp .env.example .env
```

Install dependencies:

```bash
pip install -r requirements.txt
```

Run the full pipeline:

```bash
python run_pipeline.py
```

If raw JSON files already exist in `data/raw`, skip API fetch:

```bash
python run_pipeline.py --skip-fetch
```

## Project Structure

```text
data/raw/                 raw GitHub JSON
data/processed/           normalized CSV and SQLite outputs
src/                      pipeline modules
sql/                      schema and analysis SQL
dashboard/app.py          Streamlit app
results/tables/           result CSVs
results/figures/          exported Plotly HTML figures
tests/                    pytest coverage
run_pipeline.py           end-to-end runner
```

## Limitations

- GitHub labels vary by repository, so label-group mapping may introduce cross-repository comparison bias.
- Maintainer response is approximated with `author_association`; it may not perfectly match real maintainer identity.
- Anomaly drill-down detects statistical association and contribution sources, not strict causality.
- Results represent only the selected repositories and date window.
- The project does not fabricate missing data or conclusions; failed API requests and insufficient data are surfaced.

## Resume Highlights

Use these only after the pipeline has successfully run on real data:

- Built a GitHub REST API pipeline for issue, label, and comment metadata across multiple Java repositories.
- Modeled weekly issue inflow, closure, backlog, P50/P90 close duration, and first maintainer response metrics in SQLite and pandas.
- Implemented rolling robust z-score anomaly detection and repository/label drill-down tables.
- Created a Streamlit and Plotly dashboard for issue lifecycle, backlog, anomaly, and statistical-test exploration.
