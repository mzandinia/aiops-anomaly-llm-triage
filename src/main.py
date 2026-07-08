"""FastAPI service: anomaly detection + LLM triage."""
from __future__ import annotations

import sys
import time
from pathlib import Path

import pandas as pd
from fastapi import FastAPI, HTTPException
from fastapi.responses import Response
from pydantic import BaseModel, Field

sys.path.insert(0, str(Path(__file__).parent))

from anomaly_detector import detect_anomalies
from benchmark import run_benchmark
from llm_triage import triage_anomaly, triage_to_dict
from observability import (
    ANOMALIES_DETECTED,
    DETECTION_LATENCY,
    TRIAGE_REQUESTS,
    init_observability,
    prometheus_metrics,
    record_http,
    span,
)

app = FastAPI(
    title="AIOps Anomaly + LLM Triage",
    description="DensityFunction-style detection with LLM root-cause triage",
    version="1.1.0",
)

init_observability()

DATA_DIR = Path(__file__).parent.parent / "data"
DATA_PATH = DATA_DIR / "sample_ingest_volume.csv"
NAB_PATH = DATA_DIR / "nab_realKnownCause" / "ambient_temperature_system_failure.csv"


class TriageRequest(BaseModel):
    use_mock: bool = Field(default_factory=lambda: __import__("os").getenv("OPENAI_API_KEY") is None)
    model: str = "gpt-4o-mini"
    recent_hours: int = 2


class HealthResponse(BaseModel):
    status: str
    data_loaded: bool
    rows: int
    dataset: str


def _load_data() -> tuple[pd.DataFrame, str]:
    if NAB_PATH.exists():
        df = pd.read_csv(NAB_PATH)
        df = df.rename(columns={"timestamp": "_time", "value": "count"})
        df["orig_index"] = "nab-ambient-temp"
        df["index"] = df["orig_index"]
        ts = pd.to_datetime(df["_time"])
        if ts.dt.tz is None:
            ts = ts.dt.tz_localize("UTC")
        df["date_hour"] = ts.dt.strftime("%H")
        df["date_wday"] = ts.dt.day_name()
        return df, "nab_realKnownCause/ambient_temperature_system_failure"

    if not DATA_PATH.exists():
        raise FileNotFoundError(f"No data found in {DATA_DIR}")
    df = pd.read_csv(DATA_PATH)
    df["index"] = df["orig_index"]
    ts = pd.to_datetime(df["_time"], unit="s", utc=True)
    df["date_hour"] = ts.dt.strftime("%H")
    df["date_wday"] = ts.dt.day_name()
    return df, "sample_ingest_volume.csv"


@app.get("/health", response_model=HealthResponse)
def health():
    try:
        df, name = _load_data()
        record_http("GET", "/health", 200)
        return HealthResponse(status="ok", data_loaded=True, rows=len(df), dataset=name)
    except FileNotFoundError:
        record_http("GET", "/health", 503)
        return HealthResponse(status="degraded", data_loaded=False, rows=0, dataset="none")


@app.get("/metrics")
def metrics():
    body, content_type = prometheus_metrics()
    return Response(content=body, media_type=content_type)


@app.get("/anomalies")
def list_anomalies(recent_hours: int = 2):
    df, _ = _load_data()
    with DETECTION_LATENCY.time():
        with span("detect_anomalies", {"recent_hours": recent_hours}):
            anomalies = detect_anomalies(df, recent_hours=recent_hours)
    ANOMALIES_DETECTED.set(len(anomalies))
    record_http("GET", "/anomalies", 200)
    return {
        "count": len(anomalies),
        "anomalies": [
            {
                "index": a.index,
                "timestamp": str(a.timestamp),
                "count": a.count,
                "volume_status": a.volume_status,
                "summary": a.summary,
                "normal_min": a.normal_min,
                "normal_max": a.normal_max,
            }
            for a in anomalies
        ],
    }


@app.get("/benchmark")
def benchmark():
    df, dataset = _load_data()
    with span("benchmark"):
        result = run_benchmark(df, dataset=dataset)
    record_http("GET", "/benchmark", 200)
    return result


@app.post("/triage")
def triage_all(req: TriageRequest):
    df, _ = _load_data()
    with DETECTION_LATENCY.time():
        anomalies = detect_anomalies(df, recent_hours=req.recent_hours)
    ANOMALIES_DETECTED.set(len(anomalies))
    if not anomalies:
        record_http("POST", "/triage", 200)
        return {"count": 0, "reports": [], "message": "No anomalies in recent window"}

    mode = "mock" if req.use_mock else "openai"
    reports = []
    with span("triage_batch", {"count": len(anomalies), "mode": mode}):
        for a in anomalies:
            reports.append(
                triage_to_dict(triage_anomaly(a, model=req.model, use_mock=req.use_mock))
            )
    TRIAGE_REQUESTS.labels(mode=mode).inc(len(reports))
    record_http("POST", "/triage", 200)
    return {"count": len(reports), "reports": reports}


@app.post("/triage/{index_name}")
def triage_index(index_name: str, req: TriageRequest):
    df, _ = _load_data()
    anomalies = detect_anomalies(df, recent_hours=req.recent_hours)
    match = [a for a in anomalies if a.index == index_name]
    if not match:
        raise HTTPException(404, f"No anomaly for index '{index_name}' in recent window")
    mode = "mock" if req.use_mock else "openai"
    TRIAGE_REQUESTS.labels(mode=mode).inc()
    record_http("POST", f"/triage/{index_name}", 200)
    return triage_to_dict(triage_anomaly(match[0], model=req.model, use_mock=req.use_mock))
