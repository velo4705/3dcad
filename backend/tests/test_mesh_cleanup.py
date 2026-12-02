"""Mesh cleanup produces a smaller watertight mesh."""

from __future__ import annotations

import io

import trimesh

from app.convert.mesh_cleanup import cleanup_glb, cleanup_trimesh


def test_cleanup_trimesh_decimates_and_keeps_volume() -> None:
    original = trimesh.creation.box()
    cleaned, meta = cleanup_trimesh(original, target_faces=8)
    assert meta["engine"] == "trimesh"
    assert meta["watertight"] is True
    assert len(cleaned.faces) == 8
    assert cleaned.volume > 0


def test_cleanup_glb_round_trip() -> None:
    buffer = io.BytesIO()
    trimesh.creation.box().export(buffer, file_type="glb")
    cleaned, meta = cleanup_glb(buffer.getvalue(), target_faces=8, engine="trimesh")
    mesh = trimesh.load(io.BytesIO(cleaned), file_type="glb", force="mesh")
    assert meta["engine"] == "trimesh"
    assert mesh.is_watertight
    assert len(mesh.faces) == 8
