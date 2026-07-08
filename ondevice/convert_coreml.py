"""Train small MLP and export to Core ML (macOS) or sklearn bundle (Linux CI)."""
from __future__ import annotations

import argparse
import json
import platform
import time
from pathlib import Path

import numpy as np
import pandas as pd
from sklearn.neural_network import MLPClassifier
from sklearn.preprocessing import StandardScaler


def load_features(csv_path: Path) -> tuple[np.ndarray, np.ndarray]:
    df = pd.read_csv(csv_path)
    if "value" in df.columns:
        df = df.rename(columns={"value": "count"})
    if "_time" not in df.columns and "timestamp" in df.columns:
        df["_time"] = df["timestamp"]
    ts = pd.to_datetime(df["_time"], unit="s", errors="coerce")
    if ts.isna().all():
        ts = pd.to_datetime(df["_time"])
    df["hour"] = ts.dt.hour
    df["dow"] = ts.dt.dayofweek
    # Synthetic labels: top 2% counts as anomaly for demo training
    threshold = df["count"].quantile(0.98)
    df["label"] = (df["count"] >= threshold).astype(int)
    X = df[["count", "hour", "dow"]].values.astype(np.float32)
    y = df["label"].values
    return X, y


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--input", type=Path, default=Path("data/sample_ingest_volume.csv"))
    parser.add_argument("-o", type=Path, default=Path("ondevice"))
    args = parser.parse_args()
    args.o.mkdir(parents=True, exist_ok=True)

    X, y = load_features(args.input)
    scaler = StandardScaler()
    Xs = scaler.fit_transform(X)

    clf = MLPClassifier(hidden_layer_sizes=(16, 8), max_iter=300, random_state=42)
    clf.fit(Xs, y)

    # Latency benchmark
    sample = Xs[:1]
    start = time.perf_counter()
    for _ in range(1000):
        clf.predict(sample)
    latency_ms = (time.perf_counter() - start) / 1000 * 1000

    import joblib

    bundle = args.o / "ingest_anomaly_sklearn.joblib"
    joblib.dump({"model": clf, "scaler": scaler}, bundle)

    spec = {
        "model_type": "MLPClassifier",
        "hidden_layers": [16, 8],
        "input_features": ["count", "hour", "dow"],
        "bundle_size_bytes": bundle.stat().st_size,
        "estimated_latency_ms_cpu": round(latency_ms, 3),
        "quantization": "float32",
        "privacy": "on-device inference; no raw telemetry egress",
        "platform": platform.system(),
    }

    if platform.system() == "Darwin":
        try:
            import coremltools as ct

            # Simple wrapper for Core ML
            from sklearn.pipeline import Pipeline

            pipe = Pipeline([("scaler", scaler), ("clf", clf)])
            mlmodel = ct.converters.sklearn.convert(
                pipe,
                input_features=["count", "hour", "dow"],
                output_feature_names="anomaly_label",
            )
            mlmodel.author = "Majid Zandinia"
            mlmodel.short_description = "On-device ingest anomaly scorer"
            mlmodel_path = args.o / "IngestAnomaly.mlmodel"
            mlmodel.save(str(mlmodel_path))
            spec["coreml_path"] = str(mlmodel_path)
            spec["coreml_size_bytes"] = mlmodel_path.stat().st_size
            spec["quantization"] = "float16-ready via Core ML"
        except ImportError:
            spec["coreml_note"] = "Install coremltools on macOS for .mlmodel export"

    spec_path = args.o / "model_spec.json"
    spec_path.write_text(json.dumps(spec, indent=2))
    print(json.dumps(spec, indent=2))


if __name__ == "__main__":
    main()
