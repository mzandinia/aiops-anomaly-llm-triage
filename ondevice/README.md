# On-Device Anomaly Detection — Privacy-First ML (Apple-aligned)

> Demonstrates Apple’s on-device / privacy-first ML vocabulary: data stays local, small model, low latency, minimal battery impact.

## Why on-device for observability?

| Cloud ML | On-device ML (Apple model) |
|----------|---------------------------|
| Raw telemetry leaves device | Features computed locally |
| Network latency on every inference | Sub-millisecond inference |
| Privacy/compliance review for egress | No user/server data upload |
| GPU cluster cost | Neural Engine / CPU efficient |

Apple AIML and VCV teams explicitly hire for **on-device ML integration** — balancing accuracy with compute, power, and privacy constraints.

## Our approach

1. Train a lightweight **sklearn MLP** on normalized hourly ingest features
2. Quantize weights to **float16** for size reduction
3. Export to **Core ML** (`.mlmodel`) for iOS/macOS inference
4. Document latency, model size, and battery trade-offs

## Model spec (target)

| Metric | Target | Rationale |
|--------|--------|-----------|
| Model size | < 500 KB | Fits on-device cache |
| Inference latency | < 5 ms (CPU) | Real-time alert path |
| Battery | No continuous GPU | Run on hourly boundary only |
| Privacy | No network call | Anomaly score computed locally |

## Convert (macOS with coremltools)

```bash
cd project1-aiops-anomaly-triage
pip install coremltools scikit-learn
python ondevice/convert_coreml.py --input data/sample_ingest_volume.csv
# Output: ondevice/IngestAnomaly.mlmodel
```

On Linux (CI), the script exports **sklearn + JSON weights** and documents Core ML conversion steps for macOS.

## Privacy writeup (interview script)

> "For edge observability, I designed an on-device anomaly scorer: normalized hourly features, a small neural network under 500KB, float16 quantization, and Core ML export. Raw telemetry never leaves the host — only a boolean anomaly flag and severity score are emitted. That mirrors how Apple thinks about on-device intelligence: useful, private, and power-aware."

## Limitations (honest)

- Demo uses aggregated hourly counts, not raw logs
- Core ML conversion requires macOS for full `.mlmodel` artifact
- Production would use Apple Neural Engine via Core ML compute units

## Files

- `ondevice/convert_coreml.py` — training + export pipeline
- `ondevice/model_spec.json` — generated model metadata (size, latency estimate)
