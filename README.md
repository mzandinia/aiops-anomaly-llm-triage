# AIOps Anomaly Detection + LLM Triage

Production-style pipeline for **Splunk ingest-volume anomaly detection** with **LLM-assisted root-cause triage**. Built by a Splunk/DevOps engineer applying ML and agentic AI to real telemetry patterns.

[![CI](https://github.com/mzandinia/aiops-anomaly-llm-triage/actions/workflows/ci.yml/badge.svg)](https://github.com/mzandinia/aiops-anomaly-llm-triage/actions)

## Why this exists

Large Splunk estates (3+ TB/day) fail silently: log floods, ingest drops, license spikes. Static thresholds miss context. This project shows:

1. **ML layer** — DensityFunction-style anomaly detection with per-index, hour-of-day, day-of-week baselines
2. **MLOps layer** — summary-index feeds, weekly retraining, hourly alerting (Splunk `savedsearches.conf`)
3. **LLM layer** — structured triage: severity, root-cause hypothesis, recommended SPL actions

## Architecture

See [docs/architecture.md](docs/architecture.md) for the full diagram.

```
Telemetry → summary index → weekly fit → hourly apply → alert → LLM triage → actionable report
```

## Quick start (standalone Python)

```bash
python3 -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt

# Generate sanitized sample data (720 hours, 4 indexes, injected spike + drop)
python scripts/generate_sample_data.py

# Run API
uvicorn main:app --reload --app-dir src

# Detect anomalies
curl http://127.0.0.1:8000/anomalies

# LLM triage (mock mode — no API key needed)
curl -X POST http://127.0.0.1:8000/triage -H "Content-Type: application/json" -d '{"use_mock": true}'

# With OpenAI
export OPENAI_API_KEY=sk-...
curl -X POST http://127.0.0.1:8000/triage -H "Content-Type: application/json" -d '{"use_mock": false}'
```

## Docker

```bash
python scripts/generate_sample_data.py
docker build -t aiops-triage .
docker run -p 8000:8000 -e OPENAI_API_KEY=$OPENAI_API_KEY aiops-triage
```

## Splunk deployment

Reference config in [`splunk/savedsearches.conf`](splunk/savedsearches.conf):

- Phase 1: hourly summary-index feed (`tstats` + `collect`)
- Phase 2: weekly `fit DensityFunction` by `index,date_hour,date_wday`
- Phase 3: hourly `apply` + alert on outliers
- Phase 4 (optional): `| ai provider="openai" ...` for LLM triage in SPL

Requires Splunk Enterprise 10.x, AI Toolkit 5.7.4, PSC 4.3.2.

## API endpoints

| Method | Path | Description |
|--------|------|-------------|
| GET | `/health` | Service health + data status |
| GET | `/anomalies` | List recent anomalies |
| POST | `/triage` | Triage all recent anomalies |
| POST | `/triage/{index}` | Triage specific index |

## Example triage output

```json
{
  "index": "web-app-index",
  "severity": "high",
  "root_cause_hypothesis": "Ingest spike (8500 events/hr vs normal max ~920). Likely log flood...",
  "recommended_actions": [
    "Run: index=web-app-index | stats count by sourcetype, source | sort - count | head 10",
    "Check forwarder connectivity and queue status",
    "Review recent deployments on top sourcetypes"
  ],
  "confidence": "medium"
}
```

## Observability (OpenTelemetry + Prometheus + Grafana)

Apple ASE Observability stack alignment:

```bash
cd ../project2-agentic-incident-assistant/observability
docker compose up -d
export OTEL_ENABLED=true OTEL_EXPORTER_OTLP_ENDPOINT=http://localhost:4317
uvicorn main:app --app-dir src --port 8001
curl http://127.0.0.1:8001/metrics
```

See [docs/design.md](docs/design.md) and [ondevice/README.md](ondevice/README.md).

## Real public dataset (NAB)

```bash
python scripts/download_nab_data.py
curl http://127.0.0.1:8001/benchmark
```

## Benchmark

`GET /benchmark` compares z-score, IsolationForest, and KDE on labeled NAB data.


## Background

Python KDE detector replicates Splunk `DensityFunction` behavior from first principles (see companion notebook concept in Splunk-ML work). Sample data is **fully synthetic** — no customer telemetry.

## Author

**Majid Zandinia** — [LinkedIn](https://www.linkedin.com/in/majid-zandinia/) · [GitHub](https://github.com/mzandinia)

DeepLearning.AI Agentic AI · Splunk architect · 3+ TB/day observability

## License

MIT
