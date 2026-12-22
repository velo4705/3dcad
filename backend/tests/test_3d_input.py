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
from app.convert.panorama import panorama_tiles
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

    mesh = _textured_grid(size=12)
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
