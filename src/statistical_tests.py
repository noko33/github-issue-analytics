from __future__ import annotations

import numpy as np
import pandas as pd
from scipy import stats

from src.config import Settings


def run_statistical_tests(frames: dict[str, pd.DataFrame], settings: Settings) -> pd.DataFrame:
    issues = frames["issues"].dropna(subset=["close_hours"]).copy()
    rows: list[dict[str, object]] = []
    if issues.empty:
        result = pd.DataFrame(
            [{"test_name": "close_hours", "status": "no_closed_issues", "p_value": np.nan}]
        )
        result.to_csv(settings.results_tables_dir / "statistical_tests.csv", index=False)
        return result

    label_groups = [
        group["close_hours"].to_numpy()
        for _, group in issues.groupby("label_group")
        if len(group) >= 2
    ]
    if len(label_groups) >= 2:
        statistic, p_value = stats.kruskal(*label_groups)
        rows.append(
            {
                "test_name": "close_hours_by_label_group",
                "method": "Kruskal-Wallis",
                "statistic": statistic,
                "p_value": p_value,
                "sample_size": int(sum(len(group) for group in label_groups)),
                "effect_direction": _median_direction(issues, "label_group", "close_hours"),
                "status": "ok",
            }
        )
    else:
        rows.append(
            {
                "test_name": "close_hours_by_label_group",
                "method": "Kruskal-Wallis",
                "statistic": np.nan,
                "p_value": np.nan,
                "sample_size": int(len(issues)),
                "effect_direction": "insufficient groups with at least 2 samples",
                "status": "insufficient_data",
            }
        )

    has_response = issues[issues["has_maintainer_response"]]["close_hours"]
    no_response = issues[~issues["has_maintainer_response"]]["close_hours"]
    if len(has_response) >= 2 and len(no_response) >= 2:
        statistic, p_value = stats.mannwhitneyu(has_response, no_response, alternative="two-sided")
        rows.append(
            {
                "test_name": "close_hours_by_maintainer_response",
                "method": "Mann-Whitney U",
                "statistic": statistic,
                "p_value": p_value,
                "sample_size": int(len(has_response) + len(no_response)),
                "effect_direction": (
                    f"median with response={has_response.median():.2f}h; "
                    f"median without response={no_response.median():.2f}h"
                ),
                "status": "ok",
            }
        )
    else:
        rows.append(
            {
                "test_name": "close_hours_by_maintainer_response",
                "method": "Mann-Whitney U",
                "statistic": np.nan,
                "p_value": np.nan,
                "sample_size": int(len(issues)),
                "effect_direction": "insufficient samples in response/no-response groups",
                "status": "insufficient_data",
            }
        )

    result = pd.DataFrame(rows)
    result.to_csv(settings.results_tables_dir / "statistical_tests.csv", index=False)
    return result


def _median_direction(frame: pd.DataFrame, group_column: str, value_column: str) -> str:
    medians = frame.groupby(group_column)[value_column].median().sort_values()
    if medians.empty:
        return "no medians available"
    return f"lowest median: {medians.index[0]}={medians.iloc[0]:.2f}h; highest median: {medians.index[-1]}={medians.iloc[-1]:.2f}h"
