#!/usr/bin/env python3
"""Thin CLI over the shared spec author: spec.json -> measured DXF.

Usage: python author_dxf.py spec.json out.dxf
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[4]
BACKEND = ROOT / "backend"
if str(BACKEND) not in sys.path:
    sys.path.insert(0, str(BACKEND))

from app.convert.spec_author import author_dxf  # noqa: E402


def main() -> int:
    if len(sys.argv) != 3:
        print("usage: author_dxf.py spec.json out.dxf", file=sys.stderr)
        return 2
    spec = json.loads(Path(sys.argv[1]).read_text())
    result = author_dxf(spec, sys.argv[2])
    print(f"wrote {result['dxf']} ({result['holes']} holes)")
    print(f"expected bbox: {result['expected_bbox_mm']}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
