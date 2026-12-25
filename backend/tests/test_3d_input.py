"""Checks for the 3D input sub-section: imported models and panoramas."""

from __future__ import annotations

import io
from pathlib import Path

import numpy as np
import pytest
import trimesh
from fastapi.testclient import TestClient
from PIL import Image
from trimesh.visual.material import PBRMaterial
from trimesh.visual.texture import TextureVisuals

from app.convert.hand_service import reconstruct_hand_panorama
from app.convert.model_import import import_model, load_model, triage_textured_model
from app.convert.panorama import (
    equirectangular_views,
    is_equirectangular,
    panorama_tiles,
)
from worker.app import app as worker_app


def _textured_grid(size: int = 40) -> trimesh.Trimesh:
    coords = np.linspace(0, 100, size)
    xx, yy = np.meshgrid(coords, coords)
    vertices = np.column_stack((xx.ravel(), yy.ravel(), np.zeros(size * size)))
    faces = []
    for row in range(size - 1):
        for col in range(size - 1):
            a = row * size + col
            faces += [[a, a + 1, a + size], [a + 1, a + size + 1, a + size]]
    uv = np.column_stack((xx.ravel() / 100.0, yy.ravel() / 100.0))
    texture = np.full((100, 100, 3), [180, 124, 96], np.uint8)
    texture[40:60, 40:60] = [220, 90, 80]
    mesh = trimesh.Trimesh(vertices=vertices, faces=np.array(faces))
    mesh.visual = TextureVisuals(
        uv=uv, material=PBRMaterial(baseColorTexture=Image.fromarray(texture))
    )
    return mesh


def test_import_glb_reports_geometry_and_units() -> None:
    box = trimesh.creation.box(extents=[20.0, 30.0, 40.0])
    buffer = io.BytesIO()
    box.export(buffer, file_type="glb")

    mesh, meta = import_model(buffer.getvalue(), "hand.glb")
    assert meta["engine"] == "imported-model"
    assert meta["source_format"] == "glb"
    assert meta["scale_source"] == "model-units-assumed-mm"
    assert meta["faces"] == 12
    assert meta["watertight"] is True
    assert meta["extents_mm"] == pytest.approx([20.0, 30.0, 40.0], abs=0.01)

    scaled, scaled_meta = import_model(buffer.getvalue(), "hand.glb", unit_scale_mm=1000.0)
    assert scaled_meta["scale_source"] == "user-unit-scale"
    assert scaled.extents.max() == pytest.approx(40000.0, rel=1e-3)


def test_import_rejects_bad_input() -> None:
    with pytest.raises(ValueError, match="unsupported 3D format"):
        load_model(b"data", "hand.xyz")
    with pytest.raises(ValueError, match="empty"):
        load_model(b"", "hand.glb")
    with pytest.raises(ValueError):
        load_model(b"not a model", "hand.glb")


def test_textured_model_triage() -> None:
    mesh = _textured_grid()
    triage = triage_textured_model(mesh)
    assert triage["textured"] is True
    assert triage["texture_size"] == [100, 100]
    assert triage["burn_colour"]["severity"] in {"moderate", "severe"}
    assert triage["injury_area_cm2"] > 0
    assert triage["injury_flag"] == "possible"
    assert "tbsa_illustrative_percent" not in triage  # open scan, no TBSA line
    assert triage["tbsa_note"]
    emissive = np.asarray(mesh.visual.material.emissiveTexture)
    assert emissive.any()  # flagged texels glow
    assert int(emissive[0:5, 0:5].max()) == 0  # untouched atlas corner stays dark

    plain = trimesh.creation.box()
    assert triage_textured_model(plain)["textured"] is False


def test_zip_export_with_texture_imports(tmp_path: Path) -> None:
    import zipfile

    mesh = _textured_grid(size=40)
    obj = tmp_path / "model.obj"
    mesh.export(obj)
    archive = tmp_path / "meshroom_export.zip"
    with zipfile.ZipFile(archive, "w") as bundle:
        for companion in tmp_path.iterdir():
            if companion.name != archive.name:
                bundle.write(companion, companion.name)

    loaded, meta = import_model(archive.read_bytes(), "meshroom_export.zip")
    assert meta["source_format"] == "zip"
    assert len(loaded.faces) > 0
    assert meta["textured"] is True


def test_panorama_tiles_cover_a_wide_image() -> None:
    wide = np.zeros((100, 1000, 3), np.uint8)
    tiles = panorama_tiles(wide)
    assert 2 <= len(tiles) <= 6
    assert tiles[0][0] == 0
    coverage = np.zeros(1000, dtype=bool)
    for offset, tile in tiles:
        coverage[offset:offset + tile.shape[1]] = True
    assert coverage.all()  # no gap the hand could hide in

    single = panorama_tiles(np.zeros((100, 120, 3), np.uint8))
    assert len(single) == 1


def test_panorama_reconstruction_picks_the_hand_tile(monkeypatch: pytest.MonkeyPatch) -> None:
    wide = np.zeros((100, 1000, 3), np.uint8)
    wide[:, 600:700] = 255  # the "hand" marker

    def fake_detect(tile: np.ndarray) -> list[dict]:
        return [{"score": 0.9, "screen": [], "world": []}] if tile.max() > 200 else []

    def fake_reconstruct(*_args: object, **_kwargs: object) -> tuple[trimesh.Trimesh, dict]:
        return trimesh.creation.box(), {"source": "photo", "landmarks": 21}

    monkeypatch.setattr("app.convert.hand_service.detect_hands", fake_detect)
    monkeypatch.setattr("app.convert.hand_service.reconstruct_hand", fake_reconstruct)
    _, meta = reconstruct_hand_panorama(wide, detail="draft")
    assert meta["source"] == "panorama"
    assert meta["panorama"]["detection_score"] == 0.9
    offset = meta["panorama"]["tile_offset_px"]
    assert offset <= 600 < offset + meta["panorama"]["tile_size_px"][0]


def test_equirectangular_views_unwrap_the_right_longitude() -> None:
    equirect = np.zeros((400, 800, 3), np.uint8)
    equirect[180:220, 380:420] = (0, 0, 255)  # red at longitude 0 (centre)
    equirect[180:220, 580:620] = (0, 255, 0)  # green at x=600 -> longitude 90
    assert is_equirectangular(equirect)
    assert not is_equirectangular(np.zeros((400, 500, 3), np.uint8))

    views = dict(
        equirectangular_views(equirect, yaws_deg=(0, 90, 180), fov_deg=90, out_size=101)
    )
    centre = lambda view: view[50, 50].tolist()  # noqa: E731
    assert centre(views[0])[2] > 200  # red straight ahead
    assert centre(views[90])[1] > 200  # green a quarter turn right
    assert max(centre(views[180])) < 10  # nothing behind


def test_panorama_reconstruction_unwraps_an_equirectangular_photo(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    equirect = np.zeros((200, 400, 3), np.uint8)
    equirect[95:105, 262:272] = 255  # marker at longitude 60

    def fake_detect(tile: np.ndarray) -> list[dict]:
        centre = tile[tile.shape[0] // 2, tile.shape[1] // 2]
        return [{"score": 0.9}] if int(centre.max()) > 200 else []

    def fake_reconstruct(*_args: object, **_kwargs: object) -> tuple[trimesh.Trimesh, dict]:
        return trimesh.creation.box(), {"source": "photo", "landmarks": 21}

    monkeypatch.setattr("app.convert.hand_service.detect_hands", fake_detect)
    monkeypatch.setattr("app.convert.hand_service.reconstruct_hand", fake_reconstruct)
    _, meta = reconstruct_hand_panorama(equirect, detail="draft")
    assert meta["panorama"]["mode"] == "equirectangular-views"
    assert meta["panorama"]["view_yaw_deg"] == 60


def test_worker_import_route_returns_a_glb() -> None:
    box = trimesh.creation.box(extents=[20.0, 30.0, 40.0])
    buffer = io.BytesIO()
    box.export(buffer, file_type="glb")
    response = TestClient(worker_app).post(
        "/hand/import",
        files={"file": ("hand.glb", buffer.getvalue(), "model/gltf-binary")},
        data={"unit_scale_mm": "1"},
    )
    assert response.status_code == 200
    body = response.json()
    assert body["status"] == "completed"
    assert body["hand"]["engine"] == "imported-model"
    assert body["artifacts_base64"]["glb"]


def test_import_bakes_deviant_texel_glow() -> None:
    mesh = _textured_grid(size=40)
    buffer = io.BytesIO()
    mesh.export(buffer, file_type="glb")
    loaded, meta = import_model(buffer.getvalue(), "hand.glb")
    assert meta["analysis_mode"] == "ai"
    assert meta["textured"] is True
    # The estimation is AI-only, but deviant texels still glow as a visual aid.
    emissive = loaded.visual.material.emissiveTexture
    assert emissive is not None
    assert np.asarray(emissive).any()


def test_worker_ai_estimate_renders_and_assesses(monkeypatch: pytest.MonkeyPatch) -> None:
    import worker.app as worker_module

    seen: dict = {}

    def fake_render(glb_bytes: bytes) -> tuple[bytes, dict]:
        seen["glb_len"] = len(glb_bytes)
        import json as _json
        import struct as _struct

        doc = _json.loads(glb_bytes[20 : 20 + _struct.unpack("<I", glb_bytes[12:16])[0]])
        materials = doc.get("materials", [{}])
        seen["emissive"] = "emissiveTexture" in materials[0]
        return b"\x89PNG-fake", {
            "renderer": "blender-cycles",
            "views": ["front"],
            "selected_view": "front",
        }

    def fake_analyse(data: bytes, mime: str, manual: dict) -> dict:
        seen["mime"] = mime
        seen["manual"] = manual
        return {
            "mode": "ai",
            "provider": "openai-compatible",
            "model": "medgemma:latest",
            "severity": "moderate",
            "burn_degree": "second",
            "confidence": 0.7,
            "findings": "blistering visible",
            "notable_colours": ["red"],
            "agreement": "no-manual-result",
            "manual_severity": None,
            "basis": "test",
        }

    monkeypatch.setattr(worker_module, "render_best_view", fake_render)
    monkeypatch.setattr(worker_module, "analyse_burn", fake_analyse)
    monkeypatch.setattr(
        worker_module,
        "triage_textured_model",
        lambda _mesh: {
            "textured": True,
            "dark_neutral_share": 0.0,
            "pale_blister_share": 0.023,
        },
    )

    buffer = io.BytesIO()
    _textured_grid(size=12).export(buffer, file_type="glb")
    response = TestClient(worker_app).post(
        "/hand/import/ai-estimate",
        files={"file": ("hand.glb", buffer.getvalue(), "model/gltf-binary")},
    )
    assert response.status_code == 200
    body = response.json()
    assert body["available"] is True
    assert body["severity"] == "moderate"
    assert body["burn_degree"] == "second"
    assert body["renderer"] == "blender-cycles"
    assert seen["mime"] == "image/png"
    assert seen["emissive"] is False  # AI assesses true colours, not the glow
    assert seen["manual"] == {}  # AI-only: no manual summary is sent


def test_worker_ai_estimate_unavailable_without_texture(monkeypatch: pytest.MonkeyPatch) -> None:
    import worker.app as worker_module

    def boom(*_args: object, **_kwargs: object) -> dict:
        raise AssertionError("AI must not be called for an untextured model")

    monkeypatch.setattr(worker_module, "analyse_burn", boom)
    buffer = io.BytesIO()
    trimesh.creation.box().export(buffer, file_type="glb")
    response = TestClient(worker_app).post(
        "/hand/import/ai-estimate",
        files={"file": ("box.glb", buffer.getvalue(), "model/gltf-binary")},
    )
    body = response.json()
    assert body["available"] is False
    assert "no texture" in body["reason"]


def test_render_best_view_produces_a_png() -> None:
    from app.convert.mesh_cleanup import _find_blender
    from app.convert.model_render import render_best_view

    if _find_blender() is None:
        pytest.skip("Blender is not installed")
    buffer = io.BytesIO()
    _textured_grid(size=12).export(buffer, file_type="glb")
    png, meta = render_best_view(buffer.getvalue())
    assert png.startswith(b"\x89PNG")
    assert meta["selected_view"] in {"front", "back", "front-left", "front-right"}
    assert meta["views"] == [meta["selected_view"]]
    from PIL import Image as PILImage

    with PILImage.open(io.BytesIO(png)) as view:
        assert view.size == (640, 640)


def test_strip_emissive_removes_the_glow() -> None:
    from app.convert.model_render import strip_emissive

    mesh = _textured_grid(size=40)
    triage_textured_model(mesh)  # bakes the glow
    assert mesh.visual.material.emissiveTexture is not None
    strip_emissive(mesh)
    assert mesh.visual.material.emissiveTexture is None


def test_dark_neutral_share_separates_char_from_red() -> None:
    mesh = _textured_grid(size=40)
    texture = np.asarray(mesh.visual.material.baseColorTexture.convert("RGB")).copy()
    texture[35:65, 35:65] = [30, 26, 24]  # charred centre replaces the red patch
    from PIL import Image as PILImage

    mesh.visual.material.baseColorTexture = PILImage.fromarray(texture)
    triage = triage_textured_model(mesh)
    assert triage["dark_neutral_share"] > 0.15


def test_worker_ai_estimate_upgrades_second_on_char_evidence(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    import worker.app as worker_module

    monkeypatch.setattr(
        worker_module,
        "render_best_view",
        lambda _b: (b"\x89PNG-fake", {"renderer": "blender-cycles", "views": ["front"]}),
    )
    monkeypatch.setattr(
        worker_module,
        "analyse_burn",
        lambda *_a, **_k: {
            "mode": "ai",
            "provider": "openai-compatible",
            "model": "medgemma:latest",
            "severity": "moderate",
            "burn_degree": "second",
            "confidence": 0.6,
            "findings": "red area with white spots",
            "notable_colours": ["red", "white"],
            "agreement": "no-manual-result",
            "manual_severity": None,
            "basis": "test",
        },
    )
    monkeypatch.setattr(
        worker_module,
        "triage_textured_model",
        lambda _mesh: {"textured": True, "dark_neutral_share": 0.42},
    )
    buffer = io.BytesIO()
    _textured_grid(size=40).export(buffer, file_type="glb")
    response = TestClient(worker_app).post(
        "/hand/import/ai-estimate",
        files={"file": ("hand.glb", buffer.getvalue(), "model/gltf-binary")},
    )
    body = response.json()
    assert body["burn_degree"] == "third"
    assert body["dark_neutral_share"] == 0.42


def test_worker_ai_estimate_downgrades_second_without_blister_evidence(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    import worker.app as worker_module

    monkeypatch.setattr(
        worker_module,
        "render_best_view",
        lambda _b: (b"\x89PNG-fake", {"renderer": "blender-cycles", "views": ["front"]}),
    )
    monkeypatch.setattr(
        worker_module,
        "analyse_burn",
        lambda *_a, **_k: {
            "mode": "ai",
            "provider": "openai-compatible",
            "model": "medgemma:latest",
            "severity": "moderate",
            "burn_degree": "second",
            "confidence": 0.6,
            "findings": "red, blistered area",
            "notable_colours": ["red"],
            "agreement": "no-manual-result",
            "manual_severity": None,
            "basis": "test",
        },
    )
    monkeypatch.setattr(
        worker_module,
        "triage_textured_model",
        lambda _mesh: {
            "textured": True,
            "dark_neutral_share": 0.0,
            "pale_blister_share": 0.0,
        },
    )
    buffer = io.BytesIO()
    _textured_grid(size=40).export(buffer, file_type="glb")
    response = TestClient(worker_app).post(
        "/hand/import/ai-estimate",
        files={"file": ("hand.glb", buffer.getvalue(), "model/gltf-binary")},
    )
    body = response.json()
    assert body["burn_degree"] == "first"
    assert body["pale_blister_share"] == 0.0
