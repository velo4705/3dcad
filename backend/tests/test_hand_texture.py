"""Regression checks for the adaptive injury colour heuristic and UV texture."""

from __future__ import annotations

import io
import json
import struct
from pathlib import Path

import cv2
import numpy as np
import pytest
import trimesh

from app.convert.hand_service import MODEL_PATH, detect_hands, reconstruct_hand
from app.convert.hand_silhouette import (
    build_forearm_mesh,
    forearm_frame,
    measure_forearm,
    segment_forearm,
    segment_hand,
    segment_hand_silhouette,
    trim_forearm,
)
from app.convert.hand_texture import (
    burn_colour_stats,
    colourise_hand,
    injury_area_metrics,
    injury_mask,
)

SAMPLE = Path(__file__).resolve().parents[1] / "models" / "woman_hands.jpg"


def test_dark_skin_and_creases_are_not_flagged_as_injuries() -> None:
    image = np.full((100, 100, 3), [107, 76, 65], dtype=np.uint8)
    image[::10, :] = [70, 50, 42]
    mask = injury_mask(image, np.ones((100, 100), dtype=bool))
    assert mask.mean() == 0.0


def test_local_red_patch_is_flagged() -> None:
    image = np.full((100, 100, 3), [180, 124, 96], dtype=np.uint8)
    image[40:60, 40:60] = [220, 90, 80]
    mask = injury_mask(image, np.ones((100, 100), dtype=bool))
    # Shape coherence erodes the patch corners, so check its interior.
    assert bool(mask[43:57, 43:57].all())
    assert not bool(mask[:40].any())
    assert not bool(mask[60:].any())


def test_white_black_and_purple_patches_are_flagged() -> None:
    image = np.full((160, 160, 3), [180, 124, 96], dtype=np.uint8)
    image[20:60, 20:60] = [245, 240, 235]   # pale / white
    image[20:60, 90:130] = [35, 25, 20]     # charred / black
    image[90:130, 20:60] = [110, 60, 120]   # purple
    mask = injury_mask(image, np.ones((160, 160), dtype=bool))
    assert bool(mask[30:50, 30:50].all())
    assert bool(mask[30:50, 100:120].all())
    assert bool(mask[100:120, 30:50].all())


def test_mask_is_limited_to_supplied_roi() -> None:
    image = np.full((100, 100, 3), [180, 124, 96], dtype=np.uint8)
    image[40:60, 40:60] = [220, 90, 80]
    roi = np.zeros((100, 100), dtype=bool)
    roi[60:80, 60:80] = True
    mask = injury_mask(image, roi)
    assert not bool(mask.any())


def test_forearm_measurement_stops_at_sleeve() -> None:
    points = np.zeros((21, 2))
    points[0] = (100, 100)
    points[5], points[9], points[13], points[17] = (
        (80, 60),
        (100, 55),
        (120, 60),
        (140, 70),
    )
    points[12] = (105, 10)
    wrist, direction, perpendicular, half = forearm_frame(points)

    image = np.full((400, 400, 3), (120, 150, 190), dtype=np.uint8)
    mask = np.zeros((400, 400), dtype=np.uint8)
    end = wrist + direction * 200
    cv2.fillConvexPoly(
        mask,
        np.array(
            [
                wrist + perpendicular * half * 0.7,
                end + perpendicular * half * 0.6,
                end - perpendicular * half * 0.6,
                wrist - perpendicular * half * 0.7,
            ],
            dtype=np.int32,
        ),
        1,
    )
    sleeve = np.zeros((400, 400), dtype=np.uint8)
    sleeve_start = wrist + direction * 150
    sleeve_end = wrist + direction * 220
    cv2.fillConvexPoly(
        sleeve,
        np.array(
            [
                sleeve_start + perpendicular * half,
                sleeve_end + perpendicular * half,
                sleeve_end - perpendicular * half,
                sleeve_start - perpendicular * half,
            ],
            dtype=np.int32,
        ),
        1,
    )
    mask[sleeve > 0] = 1
    # Blue fabric is outside the skin/burn hue family and must stop the read.
    image[sleeve > 0] = (120, 50, 30)

    measured = measure_forearm(mask, image, points)
    assert 100.0 < measured < 155.0

    trimmed = trim_forearm(mask.copy(), image, points)
    ys, xs = np.nonzero(trimmed)
    offsets = np.column_stack((xs - wrist[0], ys - wrist[1])).astype(float)
    assert float((offsets @ direction).max()) < 160.0


def test_burned_forearm_is_read_to_its_end() -> None:
    points = np.zeros((21, 2))
    points[0] = (100, 100)
    points[5], points[9], points[13], points[17] = (
        (80, 60),
        (100, 55),
        (120, 60),
        (140, 70),
    )
    points[12] = (105, 10)
    wrist, direction, perpendicular, half = forearm_frame(points)

    image = np.full((500, 500, 3), (120, 150, 190), dtype=np.uint8)
    mask = np.zeros((500, 500), dtype=np.uint8)
    length = 260
    end = wrist + direction * length
    cv2.fillConvexPoly(
        mask,
        np.array(
            [
                wrist + perpendicular * half * 0.8,
                end + perpendicular * half * 0.6,
                end - perpendicular * half * 0.6,
                wrist - perpendicular * half * 0.8,
            ],
            dtype=np.int32,
        ),
        1,
    )
    # Mottled burn tissue along the whole forearm, all far from wrist skin.
    rng = np.random.default_rng(3)
    burn_colours = [(55, 60, 145), (60, 85, 165), (200, 215, 225), (40, 45, 70)]
    for fraction in np.linspace(0.15, 0.95, 14):
        centre = wrist + direction * (fraction * length)
        colour = burn_colours[int(rng.integers(0, len(burn_colours)))]
        offset = perpendicular * rng.uniform(-0.4, 0.4) * half
        axes = (
            int(rng.uniform(0.2, 0.4) * half),
            int(rng.uniform(0.15, 0.35) * half),
        )
        cv2.ellipse(
            image,
            tuple((centre + offset).astype(int)),
            axes,
            float(np.degrees(np.arctan2(direction[1], direction[0]))),
            0,
            360,
            colour,
            -1,
            cv2.LINE_AA,
        )

    measured = measure_forearm(mask, image, points)
    assert measured > 0.8 * length


def test_hand_without_forearm_measures_short() -> None:
    points = np.zeros((21, 2))
    points[0] = (100, 100)
    points[5], points[9], points[13], points[17] = (
        (80, 60),
        (100, 55),
        (120, 60),
        (140, 70),
    )
    points[12] = (105, 10)
    _, _, _, half = forearm_frame(points)
    image = np.full((300, 300, 3), (120, 150, 190), dtype=np.uint8)
    mask = np.zeros((300, 300), dtype=np.uint8)
    cv2.circle(mask, (100, 80), int(half), 1, -1)
    assert measure_forearm(mask, image, points) < 30.0


def _forearm_photo(burn: bool = False) -> np.ndarray:
    """A synthetic forearm-only photo: skin-toned limb on a plain background."""
    image = np.full((600, 900, 3), (208, 208, 208), np.uint8)
    start, end = (150, 500), (760, 130)
    skin = (120, 150, 200)
    cv2.line(image, start, end, skin, 120, cv2.LINE_AA)
    cv2.circle(image, start, 60, skin, -1, cv2.LINE_AA)
    cv2.circle(image, end, 60, skin, -1, cv2.LINE_AA)
    if burn:
        direction = (np.array(end, float) - start) / np.linalg.norm(np.array(end, float) - start)
        perpendicular = np.array([-direction[1], direction[0]])
        angle = float(np.degrees(np.arctan2(direction[1], direction[0])))
        for fraction in (0.25, 0.45, 0.65):
            centre = start + (np.array(end, float) - start) * fraction
            cv2.ellipse(
                image,
                tuple((centre + perpendicular * 20).astype(int)),
                (45, 25),
                angle,
                0,
                360,
                (60, 70, 130),
                -1,
                cv2.LINE_AA,
            )
    return image


def test_forearm_only_photo_builds_a_volumetric_mesh() -> None:
    image = _forearm_photo()
    mask = segment_forearm(image)
    assert mask.sum() > 0.05 * mask.size

    mesh, meta, uv = build_forearm_mesh(
        image, mask, detail="draft", target_length_mm=250.0
    )
    assert meta["subject"] == "forearm"
    assert meta["forearm_source"] == "photo"
    assert meta["scale_source"] == "target-length-assumed"
    assert meta["forearm_mm"] == pytest.approx(250.0, abs=0.2)
    assert mesh.is_watertight
    assert len(mesh.faces) > 100
    assert uv.shape == (len(mesh.vertices), 2)


def test_non_limb_photo_is_not_treated_as_a_forearm() -> None:
    image = np.full((300, 400, 3), 255, np.uint8)
    cv2.rectangle(image, (140, 100), (260, 220), (200, 60, 30), -1)
    with pytest.raises(ValueError):
        segment_forearm(image)


def _side_hand_photo() -> np.ndarray:
    """Synthetic side-on hand: palm blob, drooping fingers, thumb, no landmarks."""
    image = np.full((480, 640, 3), (90, 105, 120), np.uint8)
    skin = (140, 170, 205)
    cv2.ellipse(image, (300, 250), (150, 80), -12, 0, 360, skin, -1, cv2.LINE_AA)
    for x, y, dx, dy in [(380, 310, 35, 105), (415, 330, 30, 115), (450, 345, 20, 120), (480, 355, 5, 118)]:
        cv2.line(image, (x, y), (x + dx, y + dy), skin, 34, cv2.LINE_AA)
        cv2.circle(image, (x + dx, y + dy), 17, skin, -1, cv2.LINE_AA)
    cv2.line(image, (195, 240), (115, 330), skin, 40, cv2.LINE_AA)
    cv2.circle(image, (115, 330), 20, skin, -1, cv2.LINE_AA)
    return image


def test_side_hand_without_landmarks_reconstructs() -> None:
    mesh, meta = reconstruct_hand([_side_hand_photo()], detail="draft", target_length_mm=180.0)
    assert meta["subject"] == "hand"
    assert meta["engine"] == "photo-volume"
    assert meta["landmarks"] == 0
    assert meta["detections"] == 0
    assert meta["scale_source"] == "target-length-assumed"
    assert meta["forearm_mm"] == 0.0
    assert meta["forearm_source"] == "not_visible"
    assert meta["textured"] is True
    assert meta["geometry_fallback"] is None
    assert "Silhouette-only hand" in meta["side_note"]
    assert mesh.is_watertight
    # Curvature: the inflated surface has real depth, not a flat extrusion.
    assert float(mesh.extents[2]) > 10.0


def test_closeup_skin_photo_is_not_a_hand() -> None:
    rng = np.random.default_rng(0)
    image = np.clip(
        rng.normal([190, 150, 130], 12, size=(300, 320, 3)), 0, 255
    ).astype(np.uint8)
    with pytest.raises(ValueError):
        segment_hand_silhouette(image)


def test_silhouette_falls_back_to_sam_when_grabcut_rejects(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    image = np.full((200, 200, 3), 128, np.uint8)
    mask = np.zeros((200, 200), np.uint8)
    mask[50:150, 50:150] = 1

    def reject(_image: np.ndarray, **_kwargs: object) -> np.ndarray:
        raise ValueError("image is a close-up, not a whole hand")

    monkeypatch.setattr("app.convert.hand_silhouette._segment_hand_grabcut", reject)
    monkeypatch.setattr("app.convert.ai_segment.sam_available", lambda: False)
    with pytest.raises(ValueError, match="close-up"):
        segment_hand_silhouette(image)

    monkeypatch.setattr("app.convert.ai_segment.sam_available", lambda: True)
    monkeypatch.setattr("app.convert.ai_segment.segment_with_sam", lambda _image: mask)
    assert np.array_equal(segment_hand_silhouette(image), mask)


def test_unsegmentable_photo_reports_the_reasons() -> None:
    image = np.full((300, 400, 3), 255, np.uint8)
    cv2.rectangle(image, (140, 100), (260, 220), (200, 60, 30), -1)
    with pytest.raises(ValueError, match="forearm:.*hand:"):
        reconstruct_hand([image], detail="draft")


def test_hidden_side_is_white_not_mirrored() -> None:
    image = _forearm_photo()
    mask = segment_forearm(image)
    mesh, _, uv = build_forearm_mesh(
        image, mask, detail="draft", target_length_mm=250.0
    )
    rgb = cv2.cvtColor(image, cv2.COLOR_BGR2RGB)
    mesh, meta = colourise_hand(
        mesh,
        image_rgb=rgb,
        target_length_mm=250.0,
        vertex_uv=uv,
        source_mask=mask.astype(bool),
    )

    hidden = mesh.vertices[:, 2] < 0
    front = ~hidden
    assert hidden.any() and front.any()
    assert meta["paired_views"] is False
    assert meta["hidden_side"] == "untextured-white"
    assert "never mirrored" in meta["pair_note"]

    # Every hidden vertex maps to the same plain white texel...
    hidden_uv = mesh.visual.uv[hidden]
    assert np.allclose(hidden_uv, hidden_uv[0])
    texture = np.asarray(mesh.visual.material.baseColorTexture)
    canvas_x = int(round(hidden_uv[0, 0] * (texture.shape[1] - 1)))
    canvas_y = int(round((1.0 - hidden_uv[0, 1]) * (texture.shape[0] - 1)))
    assert tuple(texture[canvas_y, canvas_x]) == (255, 255, 255)

    # ...and the reported bbox marks that side as unobserved for the viewer.
    # It is reported in GLB UV space, where glTF export flips V.
    u0, v0, u1, v1 = meta["hidden_uv_bbox"]
    assert u0 <= hidden_uv[0, 0] <= u1
    assert v0 <= 1.0 - hidden_uv[0, 1] <= v1

    # ...while the photographed side still samples the photo.
    front_uv = mesh.visual.uv[front]
    assert not np.allclose(front_uv, hidden_uv[0])


def test_flagged_burn_gets_an_emissive_overlay() -> None:
    image = _forearm_photo()
    mask = segment_forearm(image)
    mesh, _, uv = build_forearm_mesh(
        image, mask, detail="draft", target_length_mm=250.0
    )
    rgb = cv2.cvtColor(image, cv2.COLOR_BGR2RGB)
    rgb[280:360, 380:500] = [212, 68, 58]  # red patch on the limb

    mesh, meta = colourise_hand(
        mesh,
        image_rgb=rgb,
        target_length_mm=250.0,
        vertex_uv=uv,
        source_mask=mask.astype(bool),
    )
    assert meta["injury_vertex_ratio"] > 0
    glow = np.asarray(mesh.visual.material.emissiveTexture)
    assert glow.any()  # the flagged tissue glows
    assert int(glow[:20, :20].max()) == 0  # hidden-side pad and padding stay dark


def test_burn_colour_stats_reports_pixel_values_and_severity() -> None:
    image = np.full((100, 100, 3), [180, 124, 96], dtype=np.uint8)
    image[40:60, 40:60] = [225, 85, 70]
    flagged = np.zeros((100, 100), dtype=bool)
    flagged[40:60, 40:60] = True

    stats = burn_colour_stats(image, flagged)
    assert stats["severity"] in {"moderate", "severe"}
    assert stats["skin_rgb"] == pytest.approx([180.0, 124.0, 96.0], abs=0.5)
    assert stats["flagged_rgb"] == pytest.approx([225.0, 85.0, 70.0], abs=0.5)
    assert len(stats["skin_hsv"]) == len(stats["flagged_hsv"]) == 3
    assert stats["redness_delta"] > 20
    # Core colour: the most-deviant flagged tissue, reported separately.
    assert len(stats["core_rgb"]) == 3
    assert stats["severity_core_deviation"] >= 0.9
    # CIELAB core distance and erythema index against this hand's own skin.
    assert stats["core_delta_e"] >= 15
    assert stats["erythema_index_core"] > stats["erythema_index_skin"]
    # Red-only patch: degree is indeterminate by colour alone (BMJ: depth
    # needs blanching/sensation, which a photo does not contain).
    assert stats["degree_impression"] == "indeterminate"
    assert stats["dark_neutral_share"] == 0.0
    assert stats["flagged_pixels"] == 400
    assert "cannot be determined from colour" in stats["severity_basis"]

    dark = np.full((100, 100, 3), [180, 124, 96], dtype=np.uint8)
    dark[40:60, 40:60] = [32, 30, 28]
    dark_stats = burn_colour_stats(dark, flagged)
    assert dark_stats["severity"] == "severe"
    assert dark_stats["value_ratio"] < 0.55
    assert dark_stats["degree_impression"] == "third"

    pale = np.full((100, 160, 3), [180, 124, 96], dtype=np.uint8)
    pale[40:60, 40:80] = [242, 212, 182]  # pale blister domes
    pale_flag = np.zeros((100, 160), dtype=bool)
    pale_flag[40:60, 40:80] = True
    pale_stats = burn_colour_stats(pale, pale_flag)
    assert pale_stats["degree_impression"] == "second"
    assert pale_stats["pale_blister_share"] > 0.01

    uniform = np.full((100, 100, 3), [180, 124, 96], dtype=np.uint8)
    # A mixed burn keeps its worst tissue: char + grey must not average to mild.
    mixed = np.full((100, 100, 3), [180, 124, 96], dtype=np.uint8)
    mixed[40:60, 40:60] = [35, 30, 28]
    mixed[40:60, 60:80] = [220, 90, 80]
    mixed_flag = np.zeros((100, 100), dtype=bool)
    mixed_flag[40:60, 40:80] = True
    mixed_stats = burn_colour_stats(mixed, mixed_flag)
    assert mixed_stats["severity"] == "severe"
    assert mixed_stats["severity_deviation_p85"] >= 1.0

    empty = burn_colour_stats(uniform, np.zeros((100, 100), dtype=bool))
    assert empty["severity"] == "none"
    assert empty["skin_rgb"] == pytest.approx([180.0, 124.0, 96.0], abs=0.5)
    assert "flagged_rgb" not in empty


@pytest.mark.skipif(not MODEL_PATH.exists(), reason="landmark model not downloaded")
def test_forearm_only_photo_reconstructs_without_a_hand() -> None:
    image = _forearm_photo(burn=True)
    mesh, meta = reconstruct_hand(
        [image], detail="draft", target_length_mm=250.0
    )
    assert meta["subject"] == "forearm"
    assert meta["landmarks"] == 0
    assert meta["detections"] == 0
    assert meta["handedness"] == "Unknown"
    assert meta["forearm_source"] == "photo"
    assert meta["textured"] is True
    assert meta["texture_preserves_source_pixels"] is True
    assert meta["forearm_cap_ignored"] is True
    assert meta["accuracy_percent"] == round(100.0 * meta["texture_coverage"], 1)
    assert mesh.is_watertight


def test_injury_area_metrics_are_measured_not_claimed() -> None:
    box = trimesh.creation.box(extents=[100.0, 100.0, 100.0])  # mm
    flagged = np.ones(len(box.vertices), dtype=bool)

    metrics = injury_area_metrics(box, flagged, hand_reference_percent=1.25)
    assert metrics["injury_area_cm2"] == pytest.approx(600.0, abs=0.01)
    assert metrics["injury_visible_area_cm2"] == pytest.approx(600.0, abs=0.01)
    assert metrics["injury_surface_ratio"] == pytest.approx(1.0)
    # Whole surface measured: the full hand reference, 2 x 1.25%.
    assert metrics["tbsa_illustrative_percent"] == pytest.approx(2.5)
    assert metrics["tbsa_visible_surface_percent"] == pytest.approx(1.25)
    assert "not a clinical TBSA" in metrics["tbsa_note"]
    assert metrics["observed_surface_fraction"] == pytest.approx(1.0)
    assert metrics["estimated_surface_fraction"] == pytest.approx(0.0)

    top_only = box.vertices[:, 2] > 0
    half = injury_area_metrics(box, top_only, hand_reference_percent=1.25)
    # Top face fully flagged (10,000 mm²) + half of each side face (20,000 mm²).
    assert half["injury_area_cm2"] == pytest.approx(300.0, abs=0.01)
    assert half["injury_surface_ratio"] == pytest.approx(0.5, abs=1e-3)
    # Whole surface measured: 50% of the hand reference.
    assert half["tbsa_illustrative_percent"] == pytest.approx(1.25)

    # Photographed side only (top view): a fully burned visible side is 1/6 of
    # the part, so 1/6 x 2.5% = 0.4167%.
    top_visible = box.vertices[:, 2] >= 0
    side = injury_area_metrics(
        box, top_only, visible=top_visible, hand_reference_percent=1.25
    )
    assert side["injury_surface_ratio"] == pytest.approx(1.0)
    assert side["tbsa_illustrative_percent"] == pytest.approx(0.4167, abs=1e-3)
    assert side["tbsa_visible_surface_percent"] == pytest.approx(1.25)

    none = injury_area_metrics(
        box, np.zeros(len(box.vertices), dtype=bool), hand_reference_percent=1.25
    )
    assert none["injury_area_cm2"] == 0.0
    assert none["tbsa_illustrative_percent"] == 0.0

    # A hidden-side flag is not counted against the visible surface.
    bottom_only = box.vertices[:, 2] < 0
    hidden = injury_area_metrics(
        box,
        bottom_only,
        visible=box.vertices[:, 2] >= 0,
        hand_reference_percent=1.25,
    )
    assert hidden["injury_area_cm2"] == 0.0

    no_reference = injury_area_metrics(box, flagged)
    assert "tbsa_illustrative_percent" not in no_reference


@pytest.mark.skipif(not MODEL_PATH.exists(), reason="landmark model not downloaded")
def test_white_background_is_not_kept_in_hand_mask() -> None:
    bgr = cv2.imread(str(SAMPLE))
    assert bgr is not None
    hand = detect_hands(bgr)[0]
    mask = segment_hand(bgr, hand["screen"]).astype(bool)
    composite = np.full_like(bgr, 255)
    composite[mask] = bgr[mask]

    clean = segment_hand(composite, hand["screen"]).astype(bool)
    near_white = composite.min(axis=2) > 235
    leak = float((clean & near_white).sum() / max(clean.sum(), 1))
    assert leak < 0.01


@pytest.mark.skipif(not MODEL_PATH.exists(), reason="landmark model not downloaded")
def test_glb_embeds_source_photo_as_uv_texture() -> None:
    bgr = cv2.imread(str(SAMPLE))
    assert bgr is not None
    mesh, meta = reconstruct_hand([bgr], detail="draft")
    buffer = io.BytesIO()
    mesh.export(buffer, file_type="glb")
    raw = buffer.getvalue()

    json_length = struct.unpack("<I", raw[12:16])[0]
    document = json.loads(raw[20:20 + json_length])
    primitive = document["meshes"][0]["primitives"][0]
    assert "TEXCOORD_0" in primitive["attributes"]
    assert "COLOR_0" not in primitive["attributes"]
    material = document["materials"][0]["pbrMetallicRoughness"]
    assert material["baseColorTexture"]["index"] == 0
    assert document["images"]

    loaded = trimesh.load(io.BytesIO(raw), file_type="glb", force="mesh")
    assert loaded.visual.kind == "texture"
    texture = np.array(loaded.visual.material.baseColorTexture)
    padding = meta["uv_padding_px"]
    height, width = bgr.shape[:2]
    patch = texture[padding:padding + height, padding:padding + width]

    # Hand pixels survive exactly (check well inside the mask, since GrabCut
    # boundary pixels can vary slightly between runs); the frame background is
    # replaced by flat skin, never the scene.
    assert meta["background_masked"] is True
    hand_mask = segment_hand(bgr, detect_hands(bgr)[0]["screen"]).astype(bool)
    interior = hand_mask.copy()
    for _ in range(3):
        interior = (
            interior
            & np.roll(interior, 1, axis=0)
            & np.roll(interior, -1, axis=0)
            & np.roll(interior, 1, axis=1)
            & np.roll(interior, -1, axis=1)
        )
    source = cv2.cvtColor(bgr, cv2.COLOR_BGR2RGB)
    assert np.array_equal(patch[interior], source[interior])

    corners = np.concatenate(
        [
            patch[:20, :20].reshape(-1, 3),
            patch[:20, -20:].reshape(-1, 3),
            patch[-20:, :20].reshape(-1, 3),
            patch[-20:, -20:].reshape(-1, 3),
        ]
    )
    assert np.unique(corners, axis=0).shape[0] == 1
