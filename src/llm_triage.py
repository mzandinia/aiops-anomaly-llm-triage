"""
LLM triage layer: anomaly context → root-cause hypothesis + recommended actions.
Supports OpenAI API or deterministic mock for demo/CI.
"""
from __future__ import annotations

import json
import os
from dataclasses import asdict, dataclass
from typing import Optional

from anomaly_detector import AnomalyResult


@dataclass
class TriageReport:
    index: str
    timestamp: str
    anomaly_summary: str
    severity: str  # critical | high | medium | low
    root_cause_hypothesis: str
    recommended_actions: list[str]
    confidence: str  # high | medium | low
    llm_model: str


TRIAGE_SYSTEM = """You are an AIOps engineer triaging Splunk ingest anomalies.
Given structured anomaly context, respond ONLY with valid JSON:
{
  "severity": "critical|high|medium|low",
  "root_cause_hypothesis": "one concise paragraph",
  "recommended_actions": ["action 1", "action 2", "action 3"],
  "confidence": "high|medium|low"
}
Base hypotheses on common causes: forwarder outage, log flood, index misconfiguration,
upstream app spike, license pressure, parsing errors, HEC batching issues."""


def _mock_triage(anomaly: AnomalyResult) -> dict:
    """Deterministic triage for demo without API key."""
    if anomaly.volume_status == "UNUSUALLY HIGH":
        return {
            "severity": "high",
            "root_cause_hypothesis": (
                f"Ingest spike on {anomaly.index} ({int(anomaly.count)} events/hr vs "
                f"normal max {int(anomaly.normal_max or 0)}). Likely log flood from a "
                f"chatty source, misconfigured forwarder, or application error loop."
            ),
            "recommended_actions": [
                f"Run: index={anomaly.index} | stats count by sourcetype, source | sort - count | head 10",
                "Check forwarder connectivity and queue status on contributing hosts",
                "Review recent deployments or config changes on top sourcetypes",
            ],
            "confidence": "medium",
        }
    return {
        "severity": "medium",
        "root_cause_hypothesis": (
            f"Ingest drop on {anomaly.index} ({int(anomaly.count)} events/hr vs "
            f"normal min {int(anomaly.normal_min or 0)}). Likely forwarder outage, "
            f"network partition, or upstream logging disabled."
        ),
        "recommended_actions": [
            f"Verify Universal Forwarders feeding {anomaly.index} are online",
            "Check _internal logs for TcpOutputProc / queue blocked messages",
            "Confirm no recent firewall or routing changes to indexers",
        ],
        "confidence": "medium",
    }


def triage_anomaly(
    anomaly: AnomalyResult,
    *,
    model: str = "gpt-4o-mini",
    use_mock: Optional[bool] = None,
) -> TriageReport:
    use_mock = use_mock if use_mock is not None else not os.getenv("OPENAI_API_KEY")

    context = {
        "index": anomaly.index,
        "timestamp": str(anomaly.timestamp),
        "count": anomaly.count,
        "normal_band": f"{anomaly.normal_min} – {anomaly.normal_max}",
        "volume_status": anomaly.volume_status,
        "summary": anomaly.summary,
    }

    if use_mock:
        parsed = _mock_triage(anomaly)
        llm_model = "mock"
    else:
        from openai import OpenAI

        client = OpenAI()
        resp = client.chat.completions.create(
            model=model,
            messages=[
                {"role": "system", "content": TRIAGE_SYSTEM},
                {"role": "user", "content": json.dumps(context, indent=2)},
            ],
            response_format={"type": "json_object"},
            temperature=0.2,
        )
        parsed = json.loads(resp.choices[0].message.content or "{}")
        llm_model = model

    return TriageReport(
        index=anomaly.index,
        timestamp=str(anomaly.timestamp),
        anomaly_summary=anomaly.summary,
        severity=parsed.get("severity", "medium"),
        root_cause_hypothesis=parsed.get("root_cause_hypothesis", "Unknown"),
        recommended_actions=parsed.get("recommended_actions", []),
        confidence=parsed.get("confidence", "low"),
        llm_model=llm_model,
    )


def triage_to_dict(report: TriageReport) -> dict:
    return asdict(report)
