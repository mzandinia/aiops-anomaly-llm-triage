"""
DensityFunction-style anomaly detection using per-group KDE.
Replicates Splunk AI Toolkit DensityFunction behavior for ingest volume.
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import Optional

import numpy as np
import pandas as pd
from scipy import stats


@dataclass
class AnomalyResult:
    index: str
    timestamp: pd.Timestamp
    count: float
    normal_min: Optional[float]
    normal_max: Optional[float]
    is_outlier: bool
    volume_status: str
    summary: str
    vs_normal_max: Optional[float]


def _fit_kde(values: np.ndarray) -> stats.gaussian_kde:
    """Fit KDE; fall back to wider bandwidth on small samples."""
    values = values.astype(float)
    if len(values) < 5:
        # Not enough data — use wide normal approximation
        std = max(values.std(), 1.0)
        return stats.gaussian_kde(values, bw_method=std / max(values.mean(), 1))
    return stats.gaussian_kde(values)


def _boundary_ranges(values: np.ndarray, threshold: float = 0.01) -> tuple[float, float]:
    """
    Find lower/upper bounds enclosing (1 - threshold) of probability mass.
    Mirrors Splunk BoundaryRanges interpretation.
    """
    kde = _fit_kde(values)
    lo, hi = float(values.min()), float(values.max())
    pad = max((hi - lo) * 0.5, 1.0)
    grid = np.linspace(max(0, lo - pad), hi + pad, 500)
    pdf = kde(grid)
    pdf = pdf / pdf.sum()

    # Lower bound: cumulative from left until threshold/2
    tail = threshold / 2
    cdf = np.cumsum(pdf)
    lower_idx = np.searchsorted(cdf, tail)
    upper_idx = np.searchsorted(cdf, 1 - tail)

    normal_min = float(grid[min(lower_idx, len(grid) - 1)])
    normal_max = float(grid[min(upper_idx, len(grid) - 1)])
    return normal_min, normal_max


def detect_anomalies(
    df: pd.DataFrame,
    *,
    value_col: str = "count",
    group_cols: tuple[str, ...] = ("index", "date_hour", "date_wday"),
    threshold: float = 0.01,
    recent_hours: int = 2,
) -> list[AnomalyResult]:
    """
    Train on historical rows, score the most recent `recent_hours` per index.
    Expects columns: _time, index, count, date_hour, date_wday.
    """
    work = df.copy()
    work["_time"] = pd.to_datetime(work["_time"], unit="s", utc=True, errors="coerce")
    if work["_time"].isna().all():
        work["_time"] = pd.to_datetime(df["_time"], utc=True)
    work["date_hour"] = work["date_hour"].astype(str).str.zfill(2)
    max_time = work["_time"].max()
    cutoff = max_time - pd.Timedelta(hours=recent_hours)
    history = work[work["_time"] < cutoff]
    recent = work[work["_time"] >= cutoff]

    results: list[AnomalyResult] = []

    for _, row in recent.iterrows():
        key = tuple(str(row[c]) for c in group_cols)
        mask = np.ones(len(history), dtype=bool)
        for col, val in zip(group_cols, key):
            mask &= history[col].astype(str) == val
        group_hist = history.loc[mask, value_col].values

        if len(group_hist) < 3:
            continue

        normal_min, normal_max = _boundary_ranges(group_hist, threshold)
        count = float(row[value_col])
        is_high = count > normal_max
        is_low = count < normal_min
        is_outlier = is_high or is_low

        if is_high:
            status = "UNUSUALLY HIGH"
            vs_max = round(count / normal_max, 1) if normal_max > 0 else None
            summary = (
                f"Spike: {int(count)} events/hr — expected "
                f"{int(normal_min)} – {int(normal_max)} events/hr. "
                f"{vs_max}x the upper normal limit."
                if vs_max
                else f"Spike: {int(count)} events/hr."
            )
        elif is_low:
            status = "UNUSUALLY LOW"
            vs_max = None
            summary = (
                f"Drop: {int(count)} events/hr — expected "
                f"{int(normal_min)} – {int(normal_max)} events/hr."
            )
        else:
            status = "WITHIN NORMAL BAND"
            vs_max = None
            summary = (
                f"Normal: {int(count)} events/hr "
                f"(expected {int(normal_min)} – {int(normal_max)})."
            )

        results.append(
            AnomalyResult(
                index=str(row["index"]),
                timestamp=row["_time"],
                count=count,
                normal_min=normal_min,
                normal_max=normal_max,
                is_outlier=is_outlier,
                volume_status=status,
                summary=summary,
                vs_normal_max=vs_max,
            )
        )

    return [r for r in results if r.is_outlier]
