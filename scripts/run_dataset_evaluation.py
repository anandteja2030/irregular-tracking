#!/usr/bin/env python3
"""Run the real pipeline over a dataset manifest and store one evaluation run.

Usage:
    .venv/bin/python scripts/run_dataset_evaluation.py \
        --manifest datasets/dataset_manifest.json

Only test-split clips count as independent validation. Without a manifest and
verified clips the command refuses to run; it never invents a dataset or a
number.
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

_ROOT = Path(__file__).resolve().parents[1]
if str(_ROOT) not in sys.path:
    sys.path.insert(0, str(_ROOT))

from src.evaluation.datasets import DatasetError, run_benchmark  # noqa: E402


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--manifest", type=Path, default=None,
                        help="dataset manifest (default datasets/dataset_manifest.json)")
    parser.add_argument("--allow-non-test", action="store_true",
                        help="diagnostic run on non-test clips (not independent)")
    parser.add_argument("--max-frames", type=int, default=None,
                        help="process at most this many frames per clip")
    parser.add_argument("--iou-threshold", type=float, default=0.5)
    parser.add_argument("--output-root", type=Path, default=None,
                        help="directory for run artifacts")
    args = parser.parse_args(argv)
    try:
        record = run_benchmark(
            args.manifest, allow_non_test=args.allow_non_test,
            max_frames=args.max_frames, iou_threshold=args.iou_threshold,
            output_root=args.output_root)
    except DatasetError as exc:
        print(f"error: {exc.code}: {exc.message}", file=sys.stderr)
        return 2
    overall = record["metrics"]
    print(f"run {record['run_id']} on {record['videos']} video(s), "
          f"{record['frames']} frame(s)")
    print(f"detection precision={overall['detection']['precision']} "
          f"recall={overall['detection']['recall']} "
          f"f1={overall['detection']['f1']} "
          f"mAP={overall['detection'].get('mean_average_precision')}")
    print(f"tracking id_switches={overall['tracking']['id_switches']} "
          f"continuity={overall['tracking']['track_continuity']}")
    print(f"anomaly precision={overall['anomaly']['precision']} "
          f"recall={overall['anomaly']['recall']} "
          f"f1={overall['anomaly']['f1']} "
          f"roc_auc={overall['anomaly'].get('roc_auc')}")
    print(f"independent_validation={record['independent_validation']}")
    print(f"report: {record['report_path']}")
    print(json.dumps({"run_id": record["run_id"]}))
    return 0


if __name__ == "__main__":
    sys.exit(main())
