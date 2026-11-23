"""Bounded five-specialist workflow trace."""

from fastapi.testclient import TestClient

EXPECTED_FIVE = [
    "AssetContext",
    "KnowledgeRetrieval",
    "Diagnostic",
    "PartsLookup",
    "MaintenanceDraft",
]


def test_maintenance_request_produces_five_ordered_steps(client: TestClient) -> None:
    response = client.post(
        "/api/v1/copilot/chat",
        json={
            "message": "Draft a maintenance work order for the seal leak on P-101",
            "asset_id": "PUMP-DEMO-001",
            "component_id": "CMP-SEAL",
            "include_workflow": True,
        },
    )
    assert response.status_code == 200
    steps = response.json()["steps"]
    assert [step["agent_name"] for step in steps] == EXPECTED_FIVE
    assert all(step["status"] == "completed" for step in steps)
    assert all(step["duration_is_simulated"] is True for step in steps)
    assert all(step["duration_ms"] > 0 for step in steps)
    assert all(step["run_id"] == response.json()["run_id"] for step in steps)
    knowledge_step = steps[1]
    assert knowledge_step["sources"]
    assert "retrieved" in knowledge_step["output_summary"].lower()
    assert steps[3]["sources"] == ["PMP-SEL-044"]


def test_diagnostic_request_omits_maintenance_draft(client: TestClient) -> None:
    response = client.post(
        "/api/v1/copilot/chat",
        json={
            "message": "Show the vibration inspection procedure",
            "asset_id": "PUMP-DEMO-001",
            "component_id": None,
            "include_workflow": True,
        },
    )
    steps = response.json()["steps"]
    assert [step["agent_name"] for step in steps] == EXPECTED_FIVE[:4]
    assert all(step["output_summary"] for step in steps)
    assert all(isinstance(step["sources"], list) for step in steps)
