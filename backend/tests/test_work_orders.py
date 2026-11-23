"""Work-order state machine and history tests."""

from fastapi.testclient import TestClient


def _create(client: TestClient, title: str = "Inspect bearing temperature") -> dict:
    response = client.post(
        "/api/v1/work-orders",
        json={
            "title": title,
            "description": "Demo inspection derived from knowledge citations.",
            "asset_id": "PUMP-DEMO-001",
            "component_id": "CMP-BEARINGS",
            "priority": "High",
            "requested_date": "2026-12-15",
            "evidence_refs": ["DOC-DEMO-003-c001"],
        },
    )
    assert response.status_code == 201, response.text
    return response.json()


def test_full_approval_lifecycle(client: TestClient) -> None:
    order = _create(client)
    assert order["status"] == "draft"
    assert order["evidence_refs"] == ["DOC-DEMO-003-c001"]
    assert [entry["action"] for entry in order["history"]] == ["created"]

    patched = client.patch(
        f"/api/v1/work-orders/{order['id']}", json={"priority": "Critical", "description": "Updated"}
    ).json()
    assert patched["priority"] == "Critical"
    assert [entry["action"] for entry in patched["history"]] == ["created", "updated"]

    submitted = client.post(f"/api/v1/work-orders/{order['id']}/submit").json()
    assert submitted["status"] == "pending_approval"
    assert [entry["action"] for entry in submitted["history"]][-1] == "submitted"

    approved = client.post(
        f"/api/v1/work-orders/{order['id']}/approve", json={"comment": "Approved for next stop"}
    ).json()
    assert approved["status"] == "approved"
    assert approved["history"][-1]["comment"] == "Approved for next stop"
    assert client.get(f"/api/v1/work-orders/{order['id']}").json()["status"] == "approved"


def test_rejection_and_invalid_transitions(client: TestClient) -> None:
    order = _create(client, "Replace seal")
    client.post(f"/api/v1/work-orders/{order['id']}/submit")
    rejected = client.post(
        f"/api/v1/work-orders/{order['id']}/reject", json={"comment": "Need more evidence"}
    ).json()
    assert rejected["status"] == "rejected"
    assert rejected["history"][-1]["action"] == "rejected"
    assert rejected["history"][-1]["comment"] == "Need more evidence"

    assert client.post(f"/api/v1/work-orders/{order['id']}/submit").status_code == 409
    assert client.patch(f"/api/v1/work-orders/{order['id']}", json={"title": "nope"}).status_code == 409
    assert client.get("/api/v1/work-orders/UNKNOWN").status_code == 404
