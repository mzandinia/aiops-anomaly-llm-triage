# Architecture — AIOps Anomaly + LLM Triage

## End-to-end pipeline

```mermaid
flowchart TB
    subgraph sources [Data Sources]
        IDX[All Splunk Indexes]
        LIC[Splunk License Usage]
    end

    subgraph feed [Phase 1 - Hourly Feeds]
        TSTATS[tstats hourly counts]
        SUM[summary-index]
    end

    subgraph ml [Phase 2 - Weekly Training]
        FIT["fit DensityFunction<br/>by index,hour,dow"]
        MODEL[(Saved Model Artifact)]
    end

    subgraph detect [Phase 3 - Detection]
        APPLY[apply model hourly]
        ALERT[Splunk Alert]
    end

    subgraph triage [Phase 4 - LLM Triage]
        CTX[Anomaly Context JSON]
        LLM[OpenAI / Splunk ai command]
        OUT[Root Cause + Actions]
    end

    subgraph standalone [Standalone Mode]
        PY[Python KDE Detector]
        API[FastAPI Service]
    end

    IDX --> TSTATS --> SUM --> FIT --> MODEL
    MODEL --> APPLY --> ALERT --> CTX --> LLM --> OUT
    PY --> API --> CTX
```

## Design decisions

| Decision | Rationale |
|----------|-----------|
| Summary index between raw data and training | Avoids re-scanning 91 days of `_internal`/all indexes every training run |
| Group by index + hour + day-of-week | Context-aware baselines; Monday 3am ≠ Friday 3pm |
| `dist=auto` in Splunk | Count/bytes data is right-skewed; forcing normal fails |
| KDE replica in Python | Same mental model as DensityFunction; portable outside Splunk |
| Mock LLM for CI/demo | No API key required; deterministic tests |

## Splunk vs standalone

| Component | Splunk deployment | Standalone (this repo) |
|-----------|-------------------|------------------------|
| Data feed | tstats + collect | CSV sample / your export |
| Training | `fit DensityFunction` | scipy KDE per group |
| Detection | `apply` + scheduled alert | `/anomalies` API |
| Triage | `ai` SPL command | `/triage` API + OpenAI |

## Data flow (standalone)

```
sample_ingest_volume.csv
    → add time features (hour, dow)
    → train KDE on history (exclude recent 2h)
    → score recent window
    → filter is_outlier
    → LLM triage (mock or OpenAI)
    → JSON report
```

## Security notes

- Never commit `.env` or real telemetry exports
- Use Ollama or Splunk Hosted Models for on-prem data egress control
- RBAC: `apply_ai_commander_command` for Splunk `ai` command
