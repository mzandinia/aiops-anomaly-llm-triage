"""Generate sanitized synthetic ingest-volume data for demo."""
from __future__ import annotations

import argparse
from pathlib import Path

import numpy as np
import pandas as pd

INDEXES = [
    ("web-app-index", 800, 120),
    ("security-index", 1500, 200),
    ("infra-index", 400, 80),
    ("sysmon-index", 1200, 150),
]

SPIKE_INDEX = "web-app-index"
SPIKE_HOUR_OFFSET = -1  # last complete hour


def generate(hours: int = 720, seed: int = 42) -> pd.DataFrame:
    rng = np.random.default_rng(seed)
    end = pd.Timestamp.now("UTC").floor("h")
    times = pd.date_range(end - pd.Timedelta(hours=hours - 1), periods=hours, freq="h")
    rows = []

    for ts in times:
        for name, mu, sigma in INDEXES:
            count = max(10, int(rng.normal(mu, sigma)))
            rows.append({"_time": int(ts.timestamp()), "orig_index": name, "count": count})

    df = pd.DataFrame(rows)

    # Inject spike in recent window
    spike_ts = int((end + pd.Timedelta(hours=SPIKE_HOUR_OFFSET)).timestamp())
    mask = (df["orig_index"] == SPIKE_INDEX) & (df["_time"] == spike_ts)
    df.loc[mask, "count"] = 8500

    # Inject drop on infra-index
    drop_ts = int((end + pd.Timedelta(hours=-2)).timestamp())
    mask2 = (df["orig_index"] == "infra-index") & (df["_time"] == drop_ts)
    df.loc[mask2, "count"] = 15

    return df.sort_values(["orig_index", "_time"]).reset_index(drop=True)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("-o", "--output", type=Path, default=Path("data/sample_ingest_volume.csv"))
    parser.add_argument("--hours", type=int, default=720)
    args = parser.parse_args()
    args.output.parent.mkdir(parents=True, exist_ok=True)
    df = generate(hours=args.hours)
    df.to_csv(args.output, index=False)
    print(f"Wrote {len(df)} rows to {args.output}")


if __name__ == "__main__":
    main()
