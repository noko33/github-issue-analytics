from __future__ import annotations

import pandas as pd

from src.config import Settings


DRILLDOWN_COLUMNS = [
    "repo_full_name",
    "week",
    "week_start",
    "metric_name",
    "metric_value",
    "baseline",
    "delta_vs_baseline",
    "robust_z",
    "description",
]

CONTRIBUTION_COLUMNS = [
    "repo_full_name",
    "week",
    "week_start",
    "metric_name",
    "dimension",
    "dimension_value",
    "current_created_count",
    "baseline_created_count",
    "created_delta",
    "created_delta_share",
    "current_closed_count",
    "baseline_closed_count",
    "closed_delta",
]


def _history_baseline(
    frame: pd.DataFrame,
    repo: str,
    week_start: pd.Timestamp,
    group_columns: list[str],
    value_columns: list[str],
) -> pd.DataFrame:
    history = frame[
        (frame["repo_full_name"] == repo)
        & (frame["week_start"] < week_start)
    ].sort_values("week_start")
    history = history[history["week_start"].isin(history["week_start"].drop_duplicates().tail(8))]
    if history["week_start"].nunique() < 8:
        return pd.DataFrame(columns=group_columns + [f"baseline_{column}" for column in value_columns])
    return (
        history.groupby(group_columns, as_index=False)[value_columns]
        .median(numeric_only=True)
        .rename(columns={column: f"baseline_{column}" for column in value_columns})
    )


def _build_contribution_rows(
    anomaly: pd.Series,
    weekly_label_metrics: pd.DataFrame,
    dimension: str,
) -> list[dict[str, object]]:
    repo = anomaly["repo_full_name"]
    week_start = anomaly["week_start"]
    if dimension == "label_group":
        group_columns = ["label_group"]
        current = (
            weekly_label_metrics[
                (weekly_label_metrics["repo_full_name"] == repo)
                & (weekly_label_metrics["week_start"] == week_start)
            ]
            .groupby(group_columns, as_index=False)
            .agg(created_count=("created_count", "sum"), closed_count=("closed_count", "sum"))
        )
    else:
        group_columns = ["comments_bucket"]
        current = (
            weekly_label_metrics[
                (weekly_label_metrics["repo_full_name"] == repo)
                & (weekly_label_metrics["week_start"] == week_start)
            ]
            .groupby(group_columns, as_index=False)
            .agg(created_count=("created_count", "sum"), closed_count=("closed_count", "sum"))
        )

    historical = weekly_label_metrics.copy()
    if dimension == "label_group":
        historical = (
            historical.groupby(["repo_full_name", "week_start", "label_group"], as_index=False)
            .agg(created_count=("created_count", "sum"), closed_count=("closed_count", "sum"))
        )
    else:
        historical = (
            historical.groupby(["repo_full_name", "week_start", "comments_bucket"], as_index=False)
            .agg(created_count=("created_count", "sum"), closed_count=("closed_count", "sum"))
        )
    baseline = _history_baseline(
        historical,
        repo,
        week_start,
        group_columns,
        ["created_count", "closed_count"],
    )
    merged = current.merge(baseline, on=group_columns, how="left")
    merged["baseline_created_count"] = merged["baseline_created_count"].fillna(0.0)
    merged["baseline_closed_count"] = merged["baseline_closed_count"].fillna(0.0)
    merged["created_delta"] = merged["created_count"] - merged["baseline_created_count"]
    merged["closed_delta"] = merged["closed_count"] - merged["baseline_closed_count"]
    total_positive_delta = merged["created_delta"].clip(lower=0).sum()
    merged["created_delta_share"] = (
        merged["created_delta"].clip(lower=0) / total_positive_delta
        if total_positive_delta
        else 0.0
    )
    rows: list[dict[str, object]] = []
    for _, row in merged.iterrows():
        rows.append(
            {
                "repo_full_name": repo,
                "week": anomaly["week"],
                "week_start": week_start,
                "metric_name": anomaly["metric_name"],
                "dimension": dimension,
                "dimension_value": row[group_columns[0]],
                "current_created_count": int(row["created_count"]),
                "baseline_created_count": float(row["baseline_created_count"]),
                "created_delta": float(row["created_delta"]),
                "created_delta_share": float(row["created_delta_share"]),
                "current_closed_count": int(row["closed_count"]),
                "baseline_closed_count": float(row["baseline_closed_count"]),
                "closed_delta": float(row["closed_delta"]),
            }
        )
    return rows


def build_anomaly_drilldowns(
    anomalies: pd.DataFrame,
    weekly_repo_metrics: pd.DataFrame,
    weekly_label_metrics: pd.DataFrame,
    settings: Settings,
) -> dict[str, pd.DataFrame]:
    anomaly_rows = anomalies[anomalies["is_anomaly"] == True].copy()
    drilldowns: list[dict[str, object]] = []
    label_contributions: list[dict[str, object]] = []
    bucket_contributions: list[dict[str, object]] = []
    for _, anomaly in anomaly_rows.iterrows():
        delta = (
            float(anomaly["metric_value"] - anomaly["baseline"])
            if pd.notna(anomaly["baseline"]) and pd.notna(anomaly["metric_value"])
            else pd.NA
        )
        description = _describe_anomaly(anomaly, delta)
        drilldowns.append(
            {
                "repo_full_name": anomaly["repo_full_name"],
                "week": anomaly["week"],
                "week_start": anomaly["week_start"],
                "metric_name": anomaly["metric_name"],
                "metric_value": anomaly["metric_value"],
                "baseline": anomaly["baseline"],
                "delta_vs_baseline": delta,
                "robust_z": anomaly["robust_z"],
                "description": description,
            }
        )
        label_contributions.extend(_build_contribution_rows(anomaly, weekly_label_metrics, "label_group"))
        bucket_contributions.extend(_build_contribution_rows(anomaly, weekly_label_metrics, "comments_bucket"))

    drilldown = pd.DataFrame(drilldowns, columns=DRILLDOWN_COLUMNS)
    label_table = pd.DataFrame(label_contributions, columns=CONTRIBUTION_COLUMNS)
    bucket_table = pd.DataFrame(bucket_contributions, columns=CONTRIBUTION_COLUMNS)
    drilldown.to_csv(settings.results_tables_dir / "anomaly_drilldown.csv", index=False)
    label_table.to_csv(settings.results_tables_dir / "anomaly_label_contributions.csv", index=False)
    bucket_table.to_csv(settings.results_tables_dir / "anomaly_comment_bucket_contributions.csv", index=False)
    return {
        "anomaly_drilldown": drilldown,
        "anomaly_label_contributions": label_table,
        "anomaly_comment_bucket_contributions": bucket_table,
    }


def _describe_anomaly(anomaly: pd.Series, delta: float | pd.NA) -> str:
    direction = "above" if anomaly["robust_z"] > 0 else "below"
    delta_text = "insufficient baseline delta" if pd.isna(delta) else f"delta {delta:.1f}"
    return (
        f"{anomaly['week']} {anomaly['repo_full_name']} {anomaly['metric_name']} was {direction} "
        f"its 8-week median baseline (robust_z={anomaly['robust_z']:.2f}, {delta_text}). "
        "Drill-down highlights dimensions where changes are mainly concentrated and associated with the same week."
    )
