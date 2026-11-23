"""Grounded answering: abstention, real citations and persistence."""

from fastapi.testclient import TestClient


def test_abstention_without_evidence(client: TestClient) -> None:
    response = client.post(
        "/api/v1/copilot/chat",
        json={
            "message": "qzxwv florbnix unindexed hypothetical",
            "asset_id": "PUMP-DEMO-001",
            "component_id": None,
            "include_workflow": False,
        },
    )
    assert response.status_code == 200
    body = response.json()
    assert "insufficient evidence" in body["answer"]
    assert body["citations"] == []
    assert body["context"]["sources"] == []
    assert body["answer_type_breakdown"] == {
        "sourced_facts": [], "diagnostic_hypotheses": [], "suggested_actions": [],
    }
    assert body["mode"] == "local-demo"
    assert body["steps"] == []


def test_grounded_answer_citations_and_followups(client: TestClient) -> None:
    response = client.post(
        "/api/v1/copilot/chat",
        json={
            "message": "What grease type and interval are specified for the bearings?",
            "asset_id": "PUMP-DEMO-001",
            "component_id": "CMP-BEARINGS",
            "include_workflow": False,
        },
    )
    assert response.status_code == 200
    body = response.json()
    sources = body["context"]["sources"]
    assert sources
    assert len(body["citations"]) == len(sources)
    source_ids = {item["chunk_id"] for item in sources}
    for citation in body["citations"]:
        assert citation["chunk_id"] in source_ids
        assert citation["quote"]
        assert set(citation) == {"chunk_id", "document_title", "page", "section", "quote"}
    assert "sourced" in body["answer"].lower() or "facts" in body["answer"].lower()
    assert body["context"]["asset"]["id"] == "PUMP-DEMO-001"
    assert body["context"]["component"]["id"] == "CMP-BEARINGS"
    assert body["answer_type_breakdown"]["sourced_facts"]
    assert body["answer_type_breakdown"]["diagnostic_hypotheses"]
    assert body["suggested_followups"]

    persisted = client.get(f"/api/v1/copilot/runs/{body['run_id']}")
    assert persisted.status_code == 200
    assert persisted.json()["answer"] == body["answer"]
    assert persisted.json()["citations"] == body["citations"]
    assert client.get("/api/v1/copilot/runs/NO-SUCH-RUN").status_code == 404
