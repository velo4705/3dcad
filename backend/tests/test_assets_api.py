"""Asset and component contract tests."""

from fastapi.testclient import TestClient

EXPECTED_NODES = {"casing", "impeller", "shaft", "bearings", "coupling", "motor", "seal"}


def test_asset_list_and_detail(client: TestClient) -> None:
    assets = client.get("/api/v1/assets").json()
    assert len(assets) == 12
    primary = next(asset for asset in assets if asset["id"] == "PUMP-DEMO-001")
    assert primary["name"] == "Centrifugal Pump P-101"
    assert primary["status"] == "Needs attention"
    assert set(primary) == {
        "id", "name", "category", "plant", "location", "manufacturer", "model",
        "serial_number", "criticality", "status", "description", "created_at",
    }

    detail = client.get("/api/v1/assets/PUMP-DEMO-001").json()
    assert detail["id"] == primary["id"]
    assert client.get("/api/v1/assets/DOES-NOT-EXIST").status_code == 404


def test_component_tree_and_model_nodes(client: TestClient) -> None:
    components = client.get("/api/v1/assets/PUMP-DEMO-001/components").json()
    assert len(components) == 7
    assert {component["model_node_id"] for component in components} == EXPECTED_NODES
    by_name = {component["name"]: component for component in components}
    assert by_name["Casing"]["parent_id"] is None
    assert by_name["Impeller"]["parent_id"] == "CMP-CASING"
    assert by_name["Bearings"]["bom_part_number"] == "PMP-BRG-620"
    assert by_name["Mechanical Seal"]["supplier"] == "FlowSeal Ltd"
    assert set(components[0]) == {
        "id", "asset_id", "name", "type", "description", "parent_id",
        "bom_part_number", "supplier", "criticality", "maintenance_notes",
        "model_node_id",
    }
