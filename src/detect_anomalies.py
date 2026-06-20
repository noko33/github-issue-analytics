from __future__ import annotations

import numpy as np
import pandas as pd

from src.config import Settings


MONITORED_METRICS = [
    "created_count",
    "backlog_count",
    "p90_close_hours",
]


def robust_z_scores(
    values: pd.Series,
    window: int = 8,
    sample_sizes: pd.Series | None = None,
    min_sample_size: int | None = None,
) -> pd.DataFrame:
    rows: list[dict[str, float | str | bool]] = []
    numeric = pd.to_numeric(values, errors="coerce").reset_index(drop=True)
    sizes = sample_sizes.reset_index(drop=True) if sample_sizes is not None else None
    for idx, current in enumerate(numeric):
        sample_size = int(sizes.iloc[idx]) if sizes is not None and pd.notna(sizes.iloc[idx]) else np.nan
        if min_sample_size is not None and (pd.isna(sample_size) or sample_size < min_sample_size):
            rows.append(
                {
                    "baseline": np.nan,
                    "mad": np.nan,
                    "robust_z": np.nan,
                    "is_anomaly": False,
                    "status": "insufficient_sample",
                    "sample_size": sample_size,
                }
            )
            continue
        history = numeric.iloc[max(0, idx - window) : idx].dropna()
        if len(history) < window or pd.isna(current):
            rows.append(
                {
                    "baseline": np.nan,
                    "mad": np.nan,
                    "robust_z": np.nan,
                    "is_anomaly": False,
                    "status": "insufficient_history",
                    "sample_size": sample_size,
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
                    "sample_size": sample_size,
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
                "sample_size": sample_size,
            }
        )
    return pd.DataFrame(rows)


def detect_anomalies(weekly_repo_metrics: pd.DataFrame, settings: Settings) -> pd.DataFrame:
    anomaly_frames: list[pd.DataFrame] = []
    grouping = ["repo_full_name"]
    for metric in MONITORED_METRICS:
        working = weekly_repo_metrics.sort_values(grouping + ["week_start"]).copy()
        if metric == "p90_close_hours":
            values = np.log1p(pd.to_numeric(working[metric], errors="coerce"))
            sample_sizes = working["closed_issue_count"]
            min_sample_size = 10
        else:
            values = pd.to_numeric(working[metric], errors="coerce")
            sample_sizes = None
            min_sample_size = None
        working[f"{metric}_input"] = values
        scored_parts: list[pd.DataFrame] = []
        for _, group in working.groupby(grouping, sort=False):
            scores = robust_z_scores(
                group[f"{metric}_input"],
                sample_sizes=group["closed_issue_count"] if sample_sizes is not None else None,
                min_sample_size=min_sample_size,
            )
            scored = group.reset_index(drop=True).join(scores)
            scored["metric_name"] = metric
            scored["metric_value"] = group[metric].reset_index(drop=True)
            scored_parts.append(scored)
        anomaly_frames.append(pd.concat(scored_parts, ignore_index=True))

    anomalies = pd.concat(anomaly_frames, ignore_index=True)
    columns = [
        "repo_full_name",
        "week",
        "week_start",
        "metric_name",
        "metric_value",
        "baseline",
        "mad",
        "robust_z",
        "sample_size",
        "is_anomaly",
        "status",
    ]
    anomalies = anomalies[columns].sort_values(["repo_full_name", "week_start", "metric_name"])
    anomalies.to_csv(settings.results_tables_dir / "anomaly_weeks.csv", index=False)
    return anomalies
