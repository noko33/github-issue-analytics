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
