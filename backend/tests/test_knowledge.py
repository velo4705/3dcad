"""Ingestion, FTS retrieval and deletion isolation."""

from fastapi.testclient import TestClient


def test_ingest_search_and_delete_isolation(client: TestClient) -> None:
    content = (
        b"DEMO TEST NOTE\n\nFluoropolymer gasket inspection.\n"
        b"Fluoropolymer gaskets require a torque check of 12 Nm during shutdown.\n"
    )
    uploaded = client.post(
        "/api/v1/knowledge/documents",
        files={"file": ("unit_guide.txt", content, "text/plain")},
        data={"title": "DEMO Unit Guide", "asset_applicability": "PUMP-DEMO-001"},
    )
    assert uploaded.status_code == 201, uploaded.text
    document = uploaded.json()
    assert document["source_name"] == "unit_guide.txt"
    assert document["chunk_count"] >= 1
    assert document["asset_applicability"] == ["PUMP-DEMO-001"]

    results = client.post(
        "/api/v1/knowledge/search",
        json={"query": "fluoropolymer torque check", "asset_id": "PUMP-DEMO-001", "top_k": 5},
    ).json()
    assert results
    assert any(result["document_id"] == document["id"] for result in results)
    top = results[0]
    assert top["score"] > 0
    assert set(top) == {
        "document_id", "document_title", "chunk_id", "text", "page",
        "section", "score", "source_ref",
    }

    deleted = client.delete(f"/api/v1/knowledge/documents/{document['id']}")
    assert deleted.status_code == 200
    assert deleted.json() == {"deleted": True, "chunks_removed": document["chunk_count"]}

    after = client.post(
        "/api/v1/knowledge/search",
        json={"query": "fluoropolymer torque check", "asset_id": None, "top_k": 5},
    ).json()
    assert all(result["document_id"] != document["id"] for result in after)
    assert len(client.get("/api/v1/knowledge/documents").json()) == 3


def test_search_respects_asset_applicability(client: TestClient) -> None:
    pump_results = client.post(
        "/api/v1/knowledge/search",
        json={"query": "vibration inspection", "asset_id": "PUMP-DEMO-001", "top_k": 10},
    ).json()
    other_results = client.post(
        "/api/v1/knowledge/search",
        json={"query": "vibration inspection", "asset_id": "UNRELATED-ASSET", "top_k": 10},
    ).json()
    assert pump_results
    # Doc 2 has global applicability, so only the globally applicable document remains.
    assert {result["document_id"] for result in other_results} == {"DOC-DEMO-002"}
