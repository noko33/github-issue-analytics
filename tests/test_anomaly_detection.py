from __future__ import annotations

import pandas as pd

from src.detect_anomalies import robust_z_scores


def test_robust_z_requires_full_history():
    scores = robust_z_scores(pd.Series([1, 1, 1, 1, 1, 1, 1, 1]))
    assert scores["status"].eq("insufficient_history").all()


def test_robust_z_detects_spike_after_history():
    values = pd.Series([1, 2, 1, 2, 1, 2, 1, 2, 100])
    scores = robust_z_scores(values)
    assert bool(scores.iloc[-1]["is_anomaly"]) is True
    assert scores.iloc[-1]["robust_z"] > 3.5


def test_robust_z_marks_small_p90_sample_insufficient():
    values = pd.Series([10, 11, 9, 10, 11, 9, 10, 11, 99])
    samples = pd.Series([12, 12, 12, 12, 12, 12, 12, 12, 3])
    scores = robust_z_scores(values, sample_sizes=samples, min_sample_size=10)
    assert scores.iloc[-1]["status"] == "insufficient_sample"
    assert bool(scores.iloc[-1]["is_anomaly"]) is False
