from __future__ import annotations

import numpy as np
import pandas as pd

from src.config import Settings


MONITORED_METRICS = [
    "created_count",
    "backlog_count",
    "p90_close_hours",
    "median_first_maintainer_response_hours",
]


def robust_z_scores(values: pd.Series, window: int = 8) -> pd.DataFrame:
    rows: list[dict[str, float | str | bool]] = []
    numeric = pd.to_numeric(values, errors="coerce")
    for idx, current in enumerate(numeric):
        history = numeric.iloc[max(0, idx - window) : idx].dropna()
        if len(history) < window or pd.isna(current):
            rows.append(
                {
                    "baseline": np.nan,
                    "mad": np.nan,
                    "robust_z": np.nan,
                    "is_anomaly": False,
                    "status": "insufficient_history",
                }
            )
            continue
        baseline = float(history.median())
        mad = float((history - baseline).abs().median())
        if mad == 0:
            rows.append(
                {
                    "baseline": baseline,
                    "mad": mad,
                    "robust_z": np.nan,
                    "is_anomaly": False,
                    "status": "zero_mad",
                }
            )
            continue
        robust_z = float(0.6745 * (current - baseline) / mad)
        rows.append(
            {
                "baseline": baseline,
                "mad": mad,
                "robust_z": robust_z,
                "is_anomaly": abs(robust_z) >= 3.5,
                "status": "ok",
            }
        )
    return pd.DataFrame(rows)


def detect_anomalies(weekly_metrics: pd.DataFrame, settings: Settings) -> pd.DataFrame:
    anomaly_frames: list[pd.DataFrame] = []
    grouping = ["repo_full_name", "label_group"]
    for metric in MONITORED_METRICS:
        working = weekly_metrics.sort_values(grouping + ["week_start"]).copy()
        if metric in {"p90_close_hours", "median_first_maintainer_response_hours"}:
            values = np.log1p(pd.to_numeric(working[metric], errors="coerce"))
        else:
            values = pd.to_numeric(working[metric], errors="coerce")
        working[f"{metric}_input"] = values
        scored_parts: list[pd.DataFrame] = []
        for _, group in working.groupby(grouping, sort=False):
            scores = robust_z_scores(group[f"{metric}_input"])
            scored = group.reset_index(drop=True).join(scores)
            scored["metric_name"] = metric
            scored["metric_value"] = group[metric].reset_index(drop=True)
            scored_parts.append(scored)
        anomaly_frames.append(pd.concat(scored_parts, ignore_index=True))

    anomalies = pd.concat(anomaly_frames, ignore_index=True)
    columns = [
        "repo_full_name",
        "label_group",
        "week",
        "week_start",
        "metric_name",
        "metric_value",
        "baseline",
        "mad",
        "robust_z",
        "is_anomaly",
        "status",
    ]
    anomalies = anomalies[columns].sort_values(
        ["repo_full_name", "label_group", "week_start", "metric_name"]
    )
    anomalies.to_csv(settings.results_tables_dir / "anomaly_weeks.csv", index=False)
    return anomalies
