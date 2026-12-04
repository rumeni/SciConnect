from fastapi.testclient import TestClient


def create(client, path, payload):
    result = client.post("/api/v1/catalog/" + path, json=payload)
    assert result.status_code == 201, result.text
    return result.json()


def test_keywords_roundtrip_and_validation(client: TestClient):
    institution = create(client, "institutions", {
        "name": "Research lab", "city": "Belgrade", "country": "Serbia",
    })
    researcher = create(client, "researchers", {
        "institution_id": institution["id"], "full_name": "Researcher",
        "keywords": [" Microbiology ", "PCR"],
    })
    assert researcher["keywords"] == ["Microbiology", "PCR"]
    url = f"/api/v1/catalog/researchers/{researcher['id']}"
    assert client.get(url).json()["keywords"] == ["Microbiology", "PCR"]
    assert client.patch(url, json={"keywords": ["PCR", "pcr"]}).status_code == 422
    assert client.patch(url, json={"keywords": [str(i) for i in range(11)]}).status_code == 422
    assert client.patch(url, json={"keywords": []}).json()["keywords"] == []


def test_instrument_duplicates_and_reusable_catalog(client: TestClient):
    institution = create(client, "institutions", {
        "name": "Research lab", "city": "Belgrade", "country": "Serbia",
    })
    kind = create(client, "instrument-types", {"name": "PCR"})
    payload = {
        "institution_id": institution["id"], "instrument_type_id": kind["id"],
        "manufacturer": "Bio-Rad", "model": "CFX96",
    }
    unit = create(client, "institution-instruments", payload)
    response = client.post("/api/v1/catalog/institution-instruments", json={
        **payload, "manufacturer": "bio-rad", "model": " cfx96 ",
    })
    assert response.status_code == 409
    url = f"/api/v1/catalog/institution-instruments/{unit['id']}"
    assert client.delete(url).status_code == 200
    entries = client.get("/api/v1/catalog/instrument-catalog").json()
    assert {"manufacturer": "Bio-Rad", "model": "CFX96",
            "instrument_type_id": kind["id"]} in entries
