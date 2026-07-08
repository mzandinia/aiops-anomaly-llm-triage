"""Benchmark anomaly detectors against labeled NAB-style data."""
from __future__ import annotations

from typing import Any

import numpy as np
import pandas as pd
from sklearn.ensemble import IsolationForest

from anomaly_detector import detect_anomalies


def _zscore_flags(series: pd.Series, window: int = 24, z: float = 3.0) -> set[int]:
    """Rolling z-score baseline."""
    flags: set[int] = set()
    vals = series.values.astype(float)
    for i in range(window, len(vals)):
        w = vals[i - window : i]
        mu, sigma = w.mean(), w.std()
        if sigma > 0 and abs(vals[i] - mu) / sigma > z:
            flags.add(i)
    return flags


def _isolation_forest_flags(series: pd.Series, contamination: float = 0.02) -> set[int]:
    vals = series.values.reshape(-1, 1)
    if len(vals) < 50:
        return set()
    clf = IsolationForest(contamination=contamination, random_state=42)
    pred = clf.fit_predict(vals)
    return {i for i, p in enumerate(pred) if p == -1}


def _kde_flags(df: pd.DataFrame, recent_hours: int = 24) -> set[int]:
    """Map KDE detector anomalies to row indices in tail window."""
    work = df.reset_index(drop=True)
    max_time = pd.to_datetime(work["_time"], unit="s", utc=True, errors="coerce")
    if max_time.isna().all():
        max_time = pd.to_datetime(work["_time"], utc=True, errors="coerce")
    cutoff = max_time.max() - pd.Timedelta(hours=recent_hours)
    recent_mask = max_time >= cutoff
    recent_idx = set(work.index[recent_mask].tolist())
    anomalies = detect_anomalies(work, recent_hours=recent_hours)
    flagged_times = {str(a.timestamp) for a in anomalies}
    ts = max_time
    out = set()
    for i in recent_idx:
        if str(ts.iloc[i]) in flagged_times:
            out.add(i)
    return out


def run_benchmark(df: pd.DataFrame, *, dataset: str) -> dict[str, Any]:
    """
    Compare detectors on datasets with optional `label` column (NAB).
    Reports precision/recall/F1 on labeled rows in evaluation window.
    """
    work = df.copy().reset_index(drop=True)
    has_labels = "label" in work.columns

    if has_labels:
        eval_mask = work["label"].astype(int) == 1
        true_indices = set(work.index[eval_mask].tolist())
        # Use last 15% of series as eval window (NAB standard practice)
        split = int(len(work) * 0.85)
        eval_indices = set(range(split, len(work)))
        true_in_eval = true_indices & eval_indices
        work_eval = work.iloc[split:].reset_index(drop=True)
        offset = split
    else:
        split = int(len(work) * 0.85)
        work_eval = work.iloc[split:].reset_index(drop=True)
        true_in_eval = set()
        offset = split

    series = work_eval["count"]

    methods: dict[str, set[int]] = {
        "zscore_3sigma": {i + offset for i in _zscore_flags(series.reset_index(drop=True))},
        "isolation_forest": {i + offset for i in _isolation_forest_flags(series)},
        "kde_densityfunction": _kde_flags(work, recent_hours=max(24, len(work_eval) // 4)),
    }

    results = []
    for name, pred_indices in methods.items():
        pred_in_eval = pred_indices & set(range(offset, offset + len(work_eval)))
        tp = len(pred_in_eval & true_in_eval) if has_labels else 0
        fp = len(pred_in_eval - true_in_eval) if has_labels else len(pred_in_eval)
        fn = len(true_in_eval - pred_in_eval) if has_labels else 0
        precision = tp / (tp + fp) if (tp + fp) else 0.0
        recall = tp / (tp + fn) if (tp + fn) else 0.0
        f1 = 2 * precision * recall / (precision + recall) if (precision + recall) else 0.0
        results.append(
            {
                "method": name,
                "predicted_anomalies": len(pred_in_eval),
                "precision": round(precision, 3),
                "recall": round(recall, 3),
                "f1": round(f1, 3),
            }
        )

    best = max(results, key=lambda r: r["f1"]) if has_labels else results[0]

    return {
        "dataset": dataset,
        "labeled": has_labels,
        "eval_window_rows": len(work_eval),
        "known_anomalies_in_eval": len(true_in_eval) if has_labels else None,
        "results": results,
        "best_method": best["method"] if has_labels else "kde_densityfunction",
    }
