"""Regression checks for the adaptive injury colour heuristic."""

from __future__ import annotations

import numpy as np

from app.convert.hand_texture import injury_mask


def test_dark_skin_and_creases_are_not_flagged_as_injuries() -> None:
    image = np.full((100, 100, 3), [107, 76, 65], dtype=np.uint8)
    image[::10, :] = [70, 50, 42]
    mask = injury_mask(image, np.ones((100, 100), dtype=bool))
    assert mask.mean() == 0.0


def test_local_red_patch_is_flagged() -> None:
    image = np.full((100, 100, 3), [180, 124, 96], dtype=np.uint8)
    image[40:60, 40:60] = [220, 90, 80]
    mask = injury_mask(image, np.ones((100, 100), dtype=bool))
    assert bool(mask[40:60, 40:60].all())
    assert not bool(mask[:40].any())
    assert not bool(mask[60:].any())


def test_mask_is_limited_to_supplied_roi() -> None:
    image = np.full((100, 100, 3), [180, 124, 96], dtype=np.uint8)
    image[40:60, 40:60] = [220, 90, 80]
    roi = np.zeros((100, 100), dtype=bool)
    roi[60:80, 60:80] = True
    mask = injury_mask(image, roi)
    assert not bool(mask.any())
