import pytest
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app.modules.catalog.models import Researcher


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


def test_identical_physical_units_can_have_distinct_names(client: TestClient):
    institution = create(client, "institutions", {
        "name": "Research lab", "city": "Belgrade", "country": "Serbia",
    })
    kind = create(client, "instrument-types", {"name": "PCR"})
    base = {"institution_id": institution["id"], "instrument_type_id": kind["id"]}
    first = create(client, "institution-instruments", {
        **base, "manufacturer": "Bio-Rad", "model": "CFX96", "display_name": "Unit 1",
    })
    second = create(client, "institution-instruments", {
        **base, "manufacturer": "Bio-Rad", "model": "CFX96", "display_name": "Unit 2",
    })
    assert first["id"] != second["id"]
    url = f"/api/v1/catalog/institution-instruments/{second['id']}"
    assert client.patch(url, json={"display_name": " unit 1 "}).status_code == 409
    create(client, "institution-instruments", base)
    create(client, "institution-instruments", base)


def test_unlinked_organism_is_discoverable(client: TestClient):
    organism = create(client, "microorganisms", {"scientific_name": "New organism"})
    result = client.get("/api/v1/capabilities/filter-options").json()
    assert {"id": organism["id"], "label": "New organism"} in result["microorganisms"]
    result = client.get("/api/v1/capabilities/search", params={"microorganism_ids": organism["id"]})
    assert result.json()["total"] == 0


def test_orcid_url_and_bare_id_are_the_same_identity(client: TestClient):
    institution = create(client, "institutions", {
        "name": "Research lab", "city": "Belgrade", "country": "Serbia",
    })
    data = {"institution_id": institution["id"], "full_name": "First"}
    researcher = create(client, "researchers", {
        **data, "orcid": "https://orcid.org/0000-0002-1825-0097/",
    })
    assert researcher["orcid"] == "0000-0002-1825-0097"
    response = client.post("/api/v1/catalog/researchers", json={
        **data, "full_name": "Second", "orcid": "0000-0002-1825-0097",
    })
    assert response.status_code == 409


def test_unused_catalog_typo_can_be_removed(client: TestClient):
    institution = create(client, "institutions", {
        "name": "Research lab", "city": "Belgrade", "country": "Serbia",
    })
    kind = create(client, "instrument-types", {"name": "PCR"})
    unit = create(client, "institution-instruments", {
        "institution_id": institution["id"], "instrument_type_id": kind["id"],
        "manufacturer": "Typo", "model": "CFX96",
    })
    params = {"instrument_type_id": kind["id"], "manufacturer": "typo", "model": "cfx96"}
    url = "/api/v1/catalog/instrument-catalog"
    assert client.delete(url, params=params).status_code == 409
    client.patch(f"/api/v1/catalog/institution-instruments/{unit['id']}",
                 json={"manufacturer": "Correct"})
    assert client.delete(url, params=params).json() == {"removed": 1}
    assert all(row["manufacturer"] != "Typo" for row in client.get(url).json())


@pytest.mark.parametrize("invalid", [
    "orcid:0000-0002-1825-0097", "not an orcid", "0000-0002-1825-0098",
    "https://example.org/0000-0002-1825-0097", "００００-0002-1825-0097",
])
def test_invalid_orcid_rejected_on_create_and_patch(client: TestClient, invalid: str):
    institution = create(client, "institutions", {
        "name": "Research lab", "city": "Belgrade", "country": "Serbia",
    })
    payload = {"institution_id": institution["id"], "full_name": "Researcher"}
    assert client.post("/api/v1/catalog/researchers", json={
        **payload, "orcid": invalid,
    }).status_code == 422
    researcher = create(client, "researchers", payload)
    url = f"/api/v1/catalog/researchers/{researcher['id']}"
    assert client.patch(url, json={"orcid": invalid}).status_code == 422
    assert client.get(url).json()["orcid"] is None


def test_orcid_www_and_checksum_x_and_legacy_patch(client: TestClient, db: Session):
    institution = create(client, "institutions", {
        "name": "Research lab", "city": "Belgrade", "country": "Serbia",
    })
    payload = {"institution_id": institution["id"], "full_name": "Researcher"}
    person = create(client, "researchers", {
        **payload, "orcid": "https://www.orcid.org/0000-0002-1694-233x/",
    })
    assert person["orcid"] == "0000-0002-1694-233X"
    assert client.post("/api/v1/catalog/researchers", json={
        **payload, "orcid": "0000-0002-1694-233X",
    }).status_code == 409
    row = db.get(Researcher, person["id"])
    row.orcid = "old nonstandard identifier"
    db.commit()
    url = f"/api/v1/catalog/researchers/{person['id']}"
    assert client.patch(url, json={"title": "Dr"}).json()["orcid"] == row.orcid
    assert client.patch(url, json={"orcid": row.orcid}).status_code == 422
    assert client.patch(url, json={"orcid": "  "}).json()["orcid"] is None
