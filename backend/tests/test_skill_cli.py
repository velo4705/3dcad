"""Regression test: CLI conversions are registered for the API/Three.js viewer."""

from __future__ import annotations

import json
import os
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
CLI = ROOT / "scripts/convert_2d_to_3d.py"
FIXTURE = ROOT / "tests/fixtures/authored/plate_100x60_holes.dxf"


def test_cli_registers_job_metadata(tmp_path: Path) -> None:
    data_dir = tmp_path / "data"
    env = {**os.environ, "VISUALIQ_DATA_DIR": str(data_dir)}
    completed = subprocess.run(
        [sys.executable, str(CLI), str(FIXTURE), "--depth", "8", "--name", "CliJob"],
        cwd=tmp_path,
        env=env,
        capture_output=True,
        text=True,
        check=True,
    )
    result = json.loads(completed.stdout.strip())
    job_dir = data_dir / "conversions" / result["id"]
    assert (job_dir / "result.json").is_file()
    stored = json.loads((job_dir / "result.json").read_text())
    assert stored["name"] == "CliJob"
    assert stored["output_bbox_mm"] == [100.0, 60.0, 8.0]
    for fmt in ("obj", "glb", "stl"):
        assert (job_dir / f"{result['id']}.{fmt}").is_file()
