#!/usr/bin/env python3
"""Batch-convert a folder of raster 2D drawings into measured 3D meshes.

    python scripts/batch_convert.py drawings/ models/ --source manual --spec-dir specs/

Each image needs dimensions: a sidecar {name}.json spec, or --source google with
GOOGLE_API_KEY set so Gemini can read the annotations. Images with no dimensions
are reported, never guessed.
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
BACKEND = ROOT / "backend"
if str(BACKEND) not in sys.path:
    sys.path.insert(0, str(BACKEND))

from app.adapters.drawing_spec_adapter import get_extractor  # noqa: E402
from app.services.batch_service import process_dataset  # noqa: E402


def main() -> int:
    parser = argparse.ArgumentParser(description="Convert a dataset of 2D drawings to measured 3D")
    parser.add_argument("images", type=Path, help="Folder of .png/.jpg/.jpeg/.webp images")
    parser.add_argument("output", type=Path, help="Output folder for meshes and report")
    parser.add_argument("--source", choices=("manual", "google"), default="manual")
    parser.add_argument("--spec-dir", type=Path, default=None, help="Folder of {name}.json specs")
    args = parser.parse_args()

    if not args.images.is_dir():
        print(f"error: not a directory: {args.images}", file=sys.stderr)
        return 2
    extractor = get_extractor(args.source, args.spec_dir)
    if not extractor.configured:
        print(
            f"error: dimension source '{args.source}' is not configured. "
            "Use --source manual with sidecar specs, or set GOOGLE_API_KEY.",
            file=sys.stderr,
        )
        return 2

    report = process_dataset(args.images, args.output, extractor)
    summary = {key: report[key] for key in
               ("images", "converted", "mismatches", "needs_dimensions", "failed")}
    print(json.dumps(summary, indent=2))
    print(f"report: {args.output / 'report.json'}")
    for row in report["rows"]:
        print(f"  {row['status']:18} {row['image']:40} {row['detail'][:90]}")
    return 0 if report["mismatches"] == 0 and report["failed"] == 0 else 1


if __name__ == "__main__":
    raise SystemExit(main())
