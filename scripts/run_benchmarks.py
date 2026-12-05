"""Benchmark suite runner recording empirical hardware/software metrics to JSON."""

import argparse
import asyncio
import json
import os
import platform
import sys
from datetime import datetime, timezone
from pathlib import Path

from scripts.load_test import (
    run_end_to_end_load_test,
    run_engine_throughput_benchmark,
)


async def run_all(with_10k_e2e: bool = False) -> dict:
    results = {
        "timestamp_utc": datetime.now(timezone.utc).isoformat(),
        "environment": {
            "python_version": sys.version.split()[0],
            "platform": platform.platform(),
            "processor": platform.processor(),
            "cpu_count": os.cpu_count(),
        },
        "runs": [],
    }

    print("Running 1,000-call end-to-end pipeline benchmark (SQLite WAL + Queue + 8 Workers)...")
    results["runs"].append(await run_end_to_end_load_test(1000, concurrency=8))

    if with_10k_e2e:
        print("Running 10,000-call end-to-end pipeline benchmark...")
        results["runs"].append(await run_end_to_end_load_test(10000, concurrency=8))

    print("Running 10,000-call Safety Evaluation Engine benchmark...")
    results["runs"].append(await run_engine_throughput_benchmark(10000))

    print("Running 100,000-call Safety Evaluation Engine benchmark...")
    results["runs"].append(await run_engine_throughput_benchmark(100000))

    return results


def main() -> None:
    parser = argparse.ArgumentParser(description="Run VoiceGuard AI empirical benchmarks.")
    parser.add_argument("--with-10k-e2e", action="store_true")
    args = parser.parse_args()

    report = asyncio.run(run_all(with_10k_e2e=args.with_10k_e2e))
    out = Path("benchmark_results.json")
    out.write_text(json.dumps(report, indent=2), encoding="utf-8")
    print(json.dumps(report, indent=2))
    print(f"Saved empirical benchmark results to {out}")


if __name__ == "__main__":
    main()
