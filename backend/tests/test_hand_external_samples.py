"""Case matrix built from openly licensed external hand photos.

The fixtures live in `local_test/hand_samples/` with attribution and a manifest
that records source, licence and expected outcome. This suite verifies that the
local landmark/texture pipeline handles varied real photos honestly: clear hands
reconstruct, close-ups without a full hand are rejected, dark skin and creases
are not flagged as injuries, and a visible red burn is flagged.
"""

from __future__ import annotations

import json
from pathlib import Path

import cv2
import pytest

from app.convert.hand_service import MODEL_PATH, detect_hands, reconstruct_hand

ROOT = Path(__file__).resolve().parents[2]
SAMPLE_DIR = ROOT / "local_test" / "hand_samples"
MANIFEST = SAMPLE_DIR / "manifest.json"

pytestmark = pytest.mark.skipif(
    not MODEL_PATH.exists() or not MANIFEST.exists(),
    reason="landmark model or external fixtures not available",
)

CASES = json.loads(MANIFEST.read_text())


@pytest.mark.parametrize("case", CASES, ids=[case["name"] for case in CASES])
def test_external_hand_sample(case: dict) -> None:
    image = cv2.imread(str(SAMPLE_DIR / case["file"]))
    assert image is not None, f"unreadable fixture: {case['file']}"
    hands = detect_hands(image)

    if not case["expect_hand"]:
        assert hands == []
        with pytest.raises(ValueError, match="no hand"):
            reconstruct_hand([image], detail="draft")
        return

    assert len(hands) >= 1
    mesh, meta = reconstruct_hand([image], detail="draft", target_length_mm=180.0)
    assert mesh.is_watertight
    assert len(mesh.faces) > 300
    assert meta["landmarks"] == 21
    assert meta["textured"] is True
    assert meta["texture_source"].startswith("photo-uv")
    assert meta["visible_side"] in {"front", "back", "unknown"}
    assert meta["opposite_side"] == "estimated"
    assert meta["texture_preserves_source_pixels"] is True

    if "expect_injury_roi_min" in case:
        assert meta["injury_roi_ratio"] >= case["expect_injury_roi_min"]
        assert meta["injury_flag"] == "possible"
    if "expect_injury_ratio_max" in case:
        assert meta["injury_roi_ratio"] <= case["expect_injury_ratio_max"]
        assert meta["injury_flag"] == "none"
