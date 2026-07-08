"""Tests for anomaly detection and triage."""
import sys
from pathlib import Path

import pandas as pd
import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from anomaly_detector import detect_anomalies
from llm_triage import triage_anomaly


@pytest.fixture
def sample_df():
    csv = ROOT / "data" / "sample_ingest_volume.csv"
    if not csv.exists():
        pytest.skip("Run scripts/generate_sample_data.py first")
    df = pd.read_csv(csv)
    df["index"] = df["orig_index"]
    ts = pd.to_datetime(df["_time"], unit="s", utc=True)
    df["date_hour"] = ts.dt.strftime("%H")
    df["date_wday"] = ts.dt.day_name()
    return df


def test_detects_spike(sample_df):
    anomalies = detect_anomalies(sample_df, recent_hours=3)
    indexes = {a.index for a in anomalies}
    assert "web-app-index" in indexes


def test_detects_drop(sample_df):
    anomalies = detect_anomalies(sample_df, recent_hours=3)
    statuses = {a.volume_status for a in anomalies}
    assert "UNUSUALLY LOW" in statuses or "UNUSUALLY HIGH" in statuses


def test_mock_triage(sample_df):
    anomalies = detect_anomalies(sample_df, recent_hours=3)
    assert anomalies
    report = triage_anomaly(anomalies[0], use_mock=True)
    assert report.severity in ("critical", "high", "medium", "low")
    assert len(report.recommended_actions) >= 1


def test_benchmark(sample_df):
    from benchmark import run_benchmark

    result = run_benchmark(sample_df, dataset="sample")
    assert len(result["results"]) == 3
    assert result["labeled"] is False


def test_prometheus_metrics():
    from observability import init_observability, prometheus_metrics

    init_observability()
    body, ctype = prometheus_metrics()
    assert b"http_requests_total" in body or b"detection_latency" in body
    assert "text/plain" in ctype
