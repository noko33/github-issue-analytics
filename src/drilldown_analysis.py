from __future__ import annotations

import pandas as pd

from src.config import Settings


def _baseline_for(
    weekly_metrics: pd.DataFrame,
    repo_full_name: str,
    label_group: str,
    week_start: pd.Timestamp,
    value_column: str,
) -> float | None:
    history = weekly_metrics[
        (weekly_metrics["repo_full_name"] == repo_full_name)
        & (weekly_metrics["label_group"] == label_group)
        & (weekly_metrics["week_start"] < week_start)
    ].sort_values("week_start").tail(8)
    if len(history) < 8:
        return None
    return float(pd.to_numeric(history[value_column], errors="coerce").median())


def build_anomaly_drilldowns(
    anomalies: pd.DataFrame,
    weekly_metrics: pd.DataFrame,
    settings: Settings,
) -> pd.DataFrame:
    anomaly_rows = anomalies[anomalies["is_anomaly"]].copy()
    drilldowns: list[dict[str, object]] = []
    for _, anomaly in anomaly_rows.iterrows():
        repo = anomaly["repo_full_name"]
        label = anomaly["label_group"]
        week_start = anomaly["week_start"]
        current = weekly_metrics[
            (weekly_metrics["repo_full_name"] == repo)
            & (weekly_metrics["label_group"] == label)
            & (weekly_metrics["week_start"] == week_start)
        ]
        if current.empty:
            continue
        row = current.iloc[0]
        created_baseline = _baseline_for(weekly_metrics, repo, label, week_start, "created_count")
        closed_baseline = _baseline_for(weekly_metrics, repo, label, week_start, "closed_count")
        net_flow_delta = None
        if created_baseline is not None and closed_baseline is not None:
            net_flow_delta = float(
                (row["created_count"] - row["closed_count"])
                - (created_baseline - closed_baseline)
            )
        description = _describe_anomaly(
            anomaly,
            row,
            created_baseline,
            closed_baseline,
            net_flow_delta,
        )
        drilldowns.append(
            {
                "repo_full_name": repo,
                "label_group": label,
                "week": anomaly["week"],
                "metric_name": anomaly["metric_name"],
                "metric_value": anomaly["metric_value"],
                "robust_z": anomaly["robust_z"],
                "created_count": row["created_count"],
                "created_baseline_8w": created_baseline,
                "closed_count": row["closed_count"],
                "closed_baseline_8w": closed_baseline,
                "net_flow_delta_vs_baseline": net_flow_delta,
                "description": description,
            }
        )
    result = pd.DataFrame(drilldowns)
    result.to_csv(settings.results_tables_dir / "anomaly_drilldown.csv", index=False)
    return result


def _describe_anomaly(
    anomaly: pd.Series,
    weekly_row: pd.Series,
    created_baseline: float | None,
    closed_baseline: float | None,
    net_flow_delta: float | None,
) -> str:
    direction = "above" if anomaly["robust_z"] > 0 else "below"
    created_phrase = (
        "insufficient 8-week history for created_count baseline"
        if created_baseline is None
        else f"created_count={weekly_row['created_count']} vs 8-week baseline {created_baseline:.1f}"
    )
    closed_phrase = (
        "insufficient 8-week history for closed_count baseline"
        if closed_baseline is None
        else f"closed_count={weekly_row['closed_count']} vs 8-week baseline {closed_baseline:.1f}"
    )
    flow_phrase = (
        "net flow delta is unavailable"
        if net_flow_delta is None
        else f"net flow shifted by {net_flow_delta:.1f} issues versus baseline"
    )
    return (
        f"{anomaly['week']} {anomaly['repo_full_name']} {anomaly['label_group']} "
        f"{anomaly['metric_name']} was {direction} its rolling baseline "
        f"(robust_z={anomaly['robust_z']:.2f}); {created_phrase}; "
        f"{closed_phrase}; {flow_phrase}. This is an association drill-down, not a causal claim."
    )
