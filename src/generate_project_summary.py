from __future__ import annotations

import pandas as pd

from src.config import Settings


def _format_hours(value: float) -> str:
    if pd.isna(value):
        return "insufficient data"
    return f"{value:.1f} hours"


def generate_project_summary(
    frames: dict[str, pd.DataFrame],
    weekly_repo_metrics: pd.DataFrame,
    anomalies: pd.DataFrame,
    statistical_tests: pd.DataFrame,
    settings: Settings,
) -> str:
    issues = frames["issues"].copy()
    scope = pd.read_csv(settings.results_tables_dir / "data_scope_summary.csv").iloc[0]
    repo_rows = []
    for repo, group in issues.groupby("repo_full_name"):
        latest = weekly_repo_metrics[weekly_repo_metrics["repo_full_name"] == repo].sort_values("week_start").tail(1)
        closed = group.dropna(subset=["close_hours"])
        repo_rows.append(
            {
                "repo": repo,
                "created": int(len(group)),
                "closed": int(group["closed_at"].notna().sum()),
                "backlog": int(latest["backlog_count"].iloc[0]) if not latest.empty else 0,
                "p50": closed["close_hours"].median() if not closed.empty else pd.NA,
                "p90": closed["close_hours"].quantile(0.9) if not closed.empty else pd.NA,
            }
        )

    anomaly_rows = anomalies[anomalies["is_anomaly"] == True].copy()
    if anomaly_rows.empty:
        anomaly_text = "No anomaly weeks were detected under the configured threshold."
    else:
        strongest = anomaly_rows.reindex(anomaly_rows["robust_z"].abs().sort_values(ascending=False).index).iloc[0]
        anomaly_text = (
            f"{len(anomaly_rows)} anomaly rows detected. Strongest: "
            f"{strongest['repo_full_name']} {strongest['week']} {strongest['metric_name']} "
            f"robust_z={strongest['robust_z']:.2f}."
        )

    test_text = "insufficient data"
    if not statistical_tests.empty:
        row = statistical_tests.iloc[0]
        if row.get("status") == "ok":
            test_text = (
                f"{row['method']} p-value={row['p_value']:.4g}; "
                f"{row['effect_direction']}"
            )
        else:
            test_text = str(row.get("effect_direction", "insufficient data"))

    lines = [
        "# Project Summary",
        "",
        "## 1. Data Scope and Sample Size",
        "",
        f"- Configured created-at window: {scope['configured_start_date']} to {scope['configured_end_date']}",
        f"- Actual created-at range: {scope['actual_min_created_at']} to {scope['actual_max_created_at']}",
        f"- Lifecycle observation latest close: {scope['actual_max_closed_at']}",
        f"- Repositories: {scope['repositories_analyzed']}",
        f"- Issues: {int(scope['issue_count'])}; closed: {int(scope['closed_issue_count'])}; open cohort backlog: {int(scope['open_issue_count'])}",
        f"- Pull requests filtered during fetch: {int(scope['pull_requests_filtered'])}",
        f"- Comment metadata rows available in raw data: {int(scope['comment_rows_available'])}",
        "",
        "## 2. Repository Totals",
        "",
    ]
    for row in repo_rows:
        lines.append(
            f"- {row['repo']}: created {row['created']}, closed {row['closed']}, cohort backlog {row['backlog']}"
        )
    lines.extend(["", "## 3. Close Duration", ""])
    for row in repo_rows:
        lines.append(
            f"- {row['repo']}: P50 {_format_hours(row['p50'])}, P90 {_format_hours(row['p90'])}"
        )
    lines.extend(
        [
            "",
            "## 4. Anomalies",
            "",
            anomaly_text,
            "",
            "## 5. Label Close-Duration Test",
            "",
            test_text,
            "",
            "## 6. Data Limitations",
            "",
            "- Backlog is cohort backlog for issues created in 2025, not full repository historical backlog.",
            "- Comment bodies are not stored. Existing raw comment metadata may be present only if an earlier fetch collected it.",
            "- Anomaly drill-down describes associations and contribution patterns, not strict causality.",
        ]
    )
    content = "\n".join(lines) + "\n"
    (settings.results_tables_dir / "project_summary.md").write_text(content, encoding="utf-8")
    return content
