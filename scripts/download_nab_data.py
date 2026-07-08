"""Download NAB (Numenta Anomaly Benchmark) sample — real public telemetry."""
from __future__ import annotations

import argparse
import urllib.request
from pathlib import Path

NAB_FILES = {
    "ambient_temperature_system_failure": (
        "https://raw.githubusercontent.com/numenta/NAB/master/data/realKnownCause/"
        "ambient_temperature_system_failure.csv"
    ),
}


def download(name: str, output_dir: Path) -> Path:
    url = NAB_FILES[name]
    output_dir.mkdir(parents=True, exist_ok=True)
    dest = output_dir / f"{name}.csv"
    print(f"Downloading {url} -> {dest}")
    urllib.request.urlretrieve(url, dest)
    return dest


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument(
        "--file",
        default="ambient_temperature_system_failure",
        choices=list(NAB_FILES.keys()),
    )
    parser.add_argument(
        "-o",
        "--output-dir",
        type=Path,
        default=Path("data/nab_realKnownCause"),
    )
    args = parser.parse_args()
    dest = download(args.file, args.output_dir)
    print(f"Saved {dest.stat().st_size} bytes")


if __name__ == "__main__":
    main()
