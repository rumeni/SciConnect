"""An undo must remove only the relationship created by that request."""

from fastapi.testclient import TestClient


def _create(client, path, payload):
    response = client.post("/api/v1/" + path, json=payload)
    assert response.status_code == 201, response.text
    return response.json()


def make_relationship(client: TestClient, kind):
    inst = _create(client, "catalog/institutions", {
        "name": "Undo lab", "city": "Nis", "country": "Serbia",
    })
    typ = _create(client, "catalog/analysis-types", {"name": "Analysis"})
    analysis = _create(client, "catalog/institution-analyses", {
        "institution_id": inst["id"], "analysis_type_id": typ["id"],
    })
    if kind == "instruments":
        it = _create(client, "catalog/instrument-types", {"name": "PCR"})
        entity = _create(client, "catalog/institution-instruments", {
            "institution_id": inst["id"], "instrument_type_id": it["id"],
        })
        payload = {"institution_instrument_id": entity["id"], "usage": "required"}
    elif kind == "targets":
        entity = _create(client, "catalog/microorganisms", {"scientific_name": "Organism"})
        payload = {"microorganism_id": entity["id"]}
    else:
        entity = _create(client, "catalog/researchers", {
            "institution_id": inst["id"], "full_name": "Person",
        })
        payload = {"researcher_id": entity["id"], "role": "lead"}

    path = f"institution-analyses/{analysis['id']}/{kind}"
    url = f"/api/v1/{path}/{entity['id']}"
    return path, url, payload


def check_stale_undo(client: TestClient, kind, *, changed_role=True):
    path, url, payload = make_relationship(client, kind)
    first = _create(client, path, payload)["generation"]
    assert len(first) == 32
    assert client.delete(url).status_code == 200
    if kind == "researchers" and changed_role:
        payload["role"] = "contact"
    second = _create(client, path, payload)["generation"]
    assert first != second
    assert client.delete(url, params={"generation": first}).status_code == 409
    assert client.post("/api/v1/" + path, json=payload).status_code == 409
    assert client.delete(url, params={"generation": second}).status_code == 200
    assert client.delete(url, params={"generation": second}).status_code == 409
    assert client.delete(url, params={"generation": ""}).status_code == 422
