# Design Document — AIOps Anomaly + LLM Triage

**Author:** Majid Zandinia  
**Status:** Implemented (v1.1)  
**Audience:** Platform / observability engineers (Apple-style review)

---

## 1. Goals

- Detect contextual anomalies in time-series ingest metrics (hour-of-day, day-of-week aware)
- Provide actionable triage output (hypothesis + recommended steps)
- Instrument with **OpenTelemetry + Prometheus + Grafana** (vendor-neutral observability)
- Benchmark against public labeled data (NAB) with precision/recall table
- Support on-device scoring path for privacy-sensitive deployments

## 2. Non-goals

- Real-time streaming at Splunk scale (batch/hourly window only in v1)
- Multi-tenant SaaS or billing
- GPU training or foundation model fine-tuning
- Replacing Splunk entirely — Splunk config provided as reference deployment

## 3. Architecture

```
Metrics source → Feature enrichment (hour, dow)
              → KDE per-group detector OR on-device MLP
              → Anomaly event → LLM triage (optional, API key)
              → OTel trace + Prometheus metrics → Grafana
```

## 4. Trade-offs

| Decision | Choice | Alternative | Why |
|----------|--------|-------------|-----|
| Detector | KDE (DensityFunction analog) | Deep learning | Interpretable bands; matches Splunk MLTK |
| LLM default | OpenAI when key present | Always cloud | Cost control; mock for CI |
| Data | NAB public + synthetic | Customer logs | Privacy; reproducible benchmarks |
| Triage | Structured JSON | Free text | Parseable alerts; eval-friendly |
| Observability | Prometheus pull | Splunk only | Apple ASE stack alignment |

## 5. Scale considerations

- **Cardinality:** Group by `(index, hour, dow)` — bounded groups vs raw series
- **Training window:** 85% history / 15% eval (benchmark mode)
- **Summary index pattern:** Splunk deployment avoids 91-day full-cluster rescans
- **Go ingest service:** Worker pool + bounded queue for backpressure at high EPS

At Apple scale (petabytes, global), would add: trace sampling, metric aggregation tiers, remote write sharding.

## 6. Privacy & security

- No customer telemetry in repo — NAB + synthetic only
- On-device model: raw counts never leave host; see [ondevice/README.md](../ondevice/README.md)
- LLM triage sends **aggregated anomaly context**, not raw logs
- Secrets via `OPENAI_API_KEY` env only; never committed
- For Apple: on-device inference aligns with privacy-by-design

## 7. Reliability

- `/health` for load balancers
- Prometheus metrics on all endpoints
- CI: pytest + Docker build
- LLM fallback: mock triage when API unavailable

## 8. Evaluation

- `GET /benchmark` — compares z-score, IsolationForest, KDE on labeled NAB data
- Target: KDE F1 competitive or better vs baselines on known anomalies

## 9. Future work

- Remote write to Prometheus / Cortex
- Core ML Neural Engine benchmark on device
- Streaming detector (Flink / Kafka)
