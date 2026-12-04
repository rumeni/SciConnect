"""Editing records in place: only the fields sent change, and nothing is orphaned."""

from fastapi.testclient import TestClient

from app.core.security import ADMIN_TOKEN_HEADER
from app.modules.catalog.geocoding import GeocodingUnavailable, Location


def _create(client: TestClient, path: str, payload: dict) -> dict:
    response = client.post(f"/api/v1{path}", json=payload)
    assert response.status_code == 201, response.text
    return response.json()


def _patch(client: TestClient, path: str, payload: dict):
    return client.patch(f"/api/v1{path}", json=payload)


def _institution(client: TestClient, name: str = "Edit Institute") -> dict:
    return _create(
        client,
        "/catalog/institutions",
        {"name": name, "city": "Belgrade", "country": "Serbia", "website": "https://a.example.org"},
    )


def test_an_institution_changes_only_the_fields_sent(client: TestClient) -> None:
    institution = _institution(client)

    response = _patch(
        client, f"/catalog/institutions/{institution['id']}", {"description": "Now described"}
    )

    assert response.status_code == 200, response.text
    body = response.json()
    assert body["description"] == "Now described"
    assert body["name"] == "Edit Institute"
    assert body["website"] == "https://a.example.org"
    assert body["slug"] == institution["slug"]


def test_a_renamed_institution_keeps_its_slug(client: TestClient) -> None:
    institution = _institution(client)

    body = _patch(
        client, f"/catalog/institutions/{institution['id']}", {"name": "Another Name"}
    ).json()

    assert body["name"] == "Another Name"
    assert body["slug"] == institution["slug"]


def test_a_required_field_cannot_be_cleared(client: TestClient) -> None:
    institution = _institution(client)

    response = _patch(client, f"/catalog/institutions/{institution['id']}", {"city": "  "})

    assert response.status_code == 422


def test_an_optional_field_can_be_cleared(client: TestClient) -> None:
    institution = _institution(client)

    body = _patch(client, f"/catalog/institutions/{institution['id']}", {"website": ""}).json()

    assert body["website"] is None


def test_a_moved_institution_is_looked_up_again(client: TestClient, use_geocoder) -> None:
    institution = _institution(client)
    asked = use_geocoder(Location(latitude=45.25, longitude=19.84, label="Stub"))

    body = _patch(client, f"/catalog/institutions/{institution['id']}", {"city": "Novi Sad"}).json()

    assert asked == ["Novi Sad, Serbia"]
    assert (body["latitude"], body["longitude"]) == (45.25, 19.84)


def test_a_move_that_cannot_be_placed_drops_the_old_coordinates(
    client: TestClient, use_geocoder
) -> None:
    use_geocoder(Location(latitude=44.8, longitude=20.46, label="Stub"))
    institution = _institution(client)
    assert institution["latitude"] == 44.8
    use_geocoder(None)

    body = _patch(
        client, f"/catalog/institutions/{institution['id']}", {"address": "Nowhere 1"}
    ).json()

    assert body["latitude"] is None
    assert body["longitude"] is None


def test_an_unchanged_address_is_not_looked_up(client: TestClient, use_geocoder) -> None:
    institution = _institution(client)
    asked = use_geocoder(Location(latitude=1, longitude=1, label="Stub"))

    _patch(client, f"/catalog/institutions/{institution['id']}", {"city": "Belgrade"})

    assert asked == []


def test_editing_a_missing_record_is_404(client: TestClient) -> None:
    assert _patch(client, "/catalog/institutions/9999", {"name": "X"}).status_code == 404
    assert _patch(client, "/catalog/researchers/9999", {"full_name": "X"}).status_code == 404


def test_a_researcher_is_edited_and_orcid_stays_unique(client: TestClient) -> None:
    institution = _institution(client)
    first = _create(
        client,
        "/catalog/researchers",
        {"institution_id": institution["id"], "full_name": "Ana", "orcid": "0000-0002-1825-0097"},
    )
    second = _create(
        client,
        "/catalog/researchers",
        {"institution_id": institution["id"], "full_name": "Bojan"},
    )

    renamed = _patch(client, f"/catalog/researchers/{first['id']}", {"title": "Dr"})
    clash = _patch(client, f"/catalog/researchers/{second['id']}", {"orcid": "0000-0002-1825-0097"})

    assert renamed.status_code == 200
    assert renamed.json()["title"] == "Dr"
    assert renamed.json()["orcid"] == "0000-0002-1825-0097"
    assert clash.status_code == 409


def test_an_instrument_can_change_type_and_status(client: TestClient) -> None:
    institution = _institution(client)
    pcr = _create(client, "/catalog/instrument-types", {"name": "PCR"})
    ms = _create(client, "/catalog/instrument-types", {"name": "MS"})
    instrument = _create(
        client,
        "/catalog/institution-instruments",
        {"institution_id": institution["id"], "instrument_type_id": pcr["id"]},
    )

    body = _patch(
        client,
        f"/catalog/institution-instruments/{instrument['id']}",
        {"instrument_type_id": ms["id"], "status": "maintenance"},
    ).json()

    assert body["instrument_type_id"] == ms["id"]
    assert body["status"] == "maintenance"
    assert body["institution_id"] == institution["id"]


def test_an_instrument_cannot_point_at_a_missing_type(client: TestClient) -> None:
    institution = _institution(client)
    pcr = _create(client, "/catalog/instrument-types", {"name": "PCR"})
    instrument = _create(
        client,
        "/catalog/institution-instruments",
        {"institution_id": institution["id"], "instrument_type_id": pcr["id"]},
    )

    response = _patch(
        client,
        f"/catalog/institution-instruments/{instrument['id']}",
        {"instrument_type_id": 9999},
    )

    assert response.status_code == 404


def test_an_analysis_cannot_take_a_type_its_institution_already_offers(
    client: TestClient,
) -> None:
    institution = _institution(client)
    pcr = _create(client, "/catalog/analysis-types", {"name": "PCR analysis"})
    culture = _create(client, "/catalog/analysis-types", {"name": "Culture"})
    first = _create(
        client,
        "/catalog/institution-analyses",
        {"institution_id": institution["id"], "analysis_type_id": pcr["id"]},
    )
    _create(
        client,
        "/catalog/institution-analyses",
        {"institution_id": institution["id"], "analysis_type_id": culture["id"]},
    )

    clash = _patch(
        client, f"/catalog/institution-analyses/{first['id']}", {"analysis_type_id": culture["id"]}
    )
    edited = _patch(
        client,
        f"/catalog/institution-analyses/{first['id']}",
        {"turnaround_days": 3, "availability": "limited"},
    )

    assert clash.status_code == 409
    assert edited.status_code == 200
    assert edited.json()["turnaround_days"] == 3
    assert edited.json()["availability"] == "limited"


def test_a_microorganism_is_renamed_but_not_onto_another(client: TestClient) -> None:
    first = _create(client, "/catalog/microorganisms", {"scientific_name": "E. coli"})
    _create(client, "/catalog/microorganisms", {"scientific_name": "S. aureus"})

    edited = _patch(client, f"/catalog/microorganisms/{first['id']}", {"common_name": "Coli"})
    clash = _patch(
        client, f"/catalog/microorganisms/{first['id']}", {"scientific_name": "S. aureus"}
    )

    assert edited.status_code == 200
    assert edited.json()["common_name"] == "Coli"
    assert clash.status_code == 409


def test_an_edit_cannot_move_a_record_to_another_institution(client: TestClient) -> None:
    """Ownership is what keeps every link inside one institution, so it is not editable."""
    home = _institution(client, "Home Institute")
    other = _institution(client, "Other Institute")
    pcr = _create(client, "/catalog/instrument-types", {"name": "PCR"})
    culture = _create(client, "/catalog/analysis-types", {"name": "Culture"})
    instrument = _create(
        client,
        "/catalog/institution-instruments",
        {"institution_id": home["id"], "instrument_type_id": pcr["id"]},
    )
    analysis = _create(
        client,
        "/catalog/institution-analyses",
        {"institution_id": home["id"], "analysis_type_id": culture["id"]},
    )
    researcher = _create(
        client, "/catalog/researchers", {"institution_id": home["id"], "full_name": "Ana"}
    )

    moved = [
        _patch(
            client,
            f"/catalog/institution-instruments/{instrument['id']}",
            {"institution_id": other["id"]},
        ).json(),
        _patch(
            client,
            f"/catalog/institution-analyses/{analysis['id']}",
            {"institution_id": other["id"]},
        ).json(),
        _patch(
            client, f"/catalog/researchers/{researcher['id']}", {"institution_id": other["id"]}
        ).json(),
    ]

    assert [record["institution_id"] for record in moved] == [home["id"]] * 3


def test_a_turnaround_must_stay_positive(client: TestClient) -> None:
    institution = _institution(client)
    culture = _create(client, "/catalog/analysis-types", {"name": "Culture"})
    analysis = _create(
        client,
        "/catalog/institution-analyses",
        {"institution_id": institution["id"], "analysis_type_id": culture["id"]},
    )

    response = _patch(
        client, f"/catalog/institution-analyses/{analysis['id']}", {"turnaround_days": 0}
    )

    assert response.status_code == 422


def test_a_busy_lookup_keeps_the_coordinates_an_institution_had(
    client: TestClient, use_geocoder
) -> None:
    """A passing outage must not take a correctly placed institution off the map."""
    use_geocoder(Location(latitude=44.8, longitude=20.46, label="Stub"))
    institution = _institution(client)
    use_geocoder(_unavailable)

    body = _patch(
        client, f"/catalog/institutions/{institution['id']}", {"address": "Knez Mihailova 1"}
    ).json()

    assert body["address"] == "Knez Mihailova 1"
    assert (body["latitude"], body["longitude"]) == (44.8, 20.46)
    # The editor is told the pin still marks the previous address.
    assert body["location_stale"] is True


def _unavailable(query: str) -> Location | None:
    raise GeocodingUnavailable("rate limited")


def test_a_found_address_is_not_stale(client: TestClient, use_geocoder) -> None:
    institution = _institution(client)
    use_geocoder(Location(latitude=45.25, longitude=19.84, label="Stub"))

    body = _patch(client, f"/catalog/institutions/{institution['id']}", {"city": "Novi Sad"}).json()

    assert body["location_stale"] is False
    assert body["location_manual"] is False


def test_a_hand_placed_pin_survives_an_address_change(client: TestClient, use_geocoder) -> None:
    institution = _institution(client)
    path = f"/catalog/institutions/{institution['id']}"
    pinned = _patch(client, path, {"latitude": 45.0, "longitude": 19.5}).json()
    asked = use_geocoder(Location(latitude=1, longitude=1, label="Stub"))

    body = _patch(client, path, {"address": "Trg 2"}).json()

    assert pinned["location_manual"] is True
    assert asked == []
    assert (body["latitude"], body["longitude"]) == (45.0, 19.5)
    assert body["location_manual"] is True


def test_relocate_looks_the_address_up_again(client: TestClient, use_geocoder) -> None:
    institution = _institution(client)
    path = f"/catalog/institutions/{institution['id']}"
    _patch(client, path, {"latitude": 45.0, "longitude": 19.5})
    asked = use_geocoder(Location(latitude=44.8, longitude=20.46, label="Stub"))

    body = _patch(client, path, {"relocate": True}).json()

    assert asked == ["Belgrade, Serbia"]
    assert (body["latitude"], body["longitude"]) == (44.8, 20.46)
    assert body["location_manual"] is False
    assert client.get(f"/api/v1{path}").json()["location_manual"] is False


def test_relocate_during_an_outage_keeps_the_pin(client: TestClient, use_geocoder) -> None:
    institution = _institution(client)
    path = f"/catalog/institutions/{institution['id']}"
    _patch(client, path, {"latitude": 45.0, "longitude": 19.5})
    use_geocoder(_unavailable)

    body = _patch(client, path, {"relocate": True}).json()

    assert (body["latitude"], body["longitude"]) == (45.0, 19.5)
    assert body["location_manual"] is True
    assert body["location_stale"] is True


def test_relocate_and_coordinates_together_are_refused(client: TestClient) -> None:
    institution = _institution(client)

    response = _patch(
        client,
        f"/catalog/institutions/{institution['id']}",
        {"relocate": True, "latitude": 45.0, "longitude": 19.5},
    )

    assert response.status_code == 422


def test_hand_placed_coordinates_are_stored_without_a_lookup(
    client: TestClient, use_geocoder
) -> None:
    institution = _institution(client)
    asked = use_geocoder(Location(latitude=1, longitude=1, label="Stub"))

    body = _patch(
        client,
        f"/catalog/institutions/{institution['id']}",
        {"address": "Trg 1", "latitude": 45.0, "longitude": 19.5},
    ).json()

    assert asked == []
    assert (body["latitude"], body["longitude"]) == (45.0, 19.5)


def test_coordinates_can_be_cleared_together_but_not_half_sent(client: TestClient) -> None:
    institution = _institution(client)
    path = f"/catalog/institutions/{institution['id']}"
    _patch(client, path, {"latitude": 45.0, "longitude": 19.5})

    half = _patch(client, path, {"latitude": 44.0})
    mixed = _patch(client, path, {"latitude": 44.0, "longitude": None})
    cleared = _patch(client, path, {"latitude": None, "longitude": None})

    assert half.status_code == 422
    assert mixed.status_code == 422
    assert (cleared.json()["latitude"], cleared.json()["longitude"]) == (None, None)


def test_an_institution_lists_what_each_analysis_still_lacks(client: TestClient) -> None:
    institution = _institution(client)
    culture = _create(client, "/catalog/analysis-types", {"name": "Culture"})
    organism = _create(client, "/catalog/microorganisms", {"scientific_name": "E. coli"})
    analysis = _create(
        client,
        "/catalog/institution-analyses",
        {"institution_id": institution["id"], "analysis_type_id": culture["id"]},
    )
    detail = f"/api/v1/catalog/institutions/{institution['id']}"
    before = client.get(detail).json()["analyses"][0]["missing"]

    _create(
        client,
        f"/institution-analyses/{analysis['id']}/targets",
        {"microorganism_id": organism["id"]},
    )
    after = client.get(detail).json()["analyses"][0]["missing"]

    assert before == ["instrument", "target"]
    assert after == ["instrument"]


def test_an_analysis_not_offered_is_flagged(client: TestClient) -> None:
    institution = _institution(client)
    culture = _create(client, "/catalog/analysis-types", {"name": "Culture"})
    _create(
        client,
        "/catalog/institution-analyses",
        {
            "institution_id": institution["id"],
            "analysis_type_id": culture["id"],
            "availability": "archived",
        },
    )

    body = client.get(f"/api/v1/catalog/institutions/{institution['id']}").json()

    assert body["analyses"][0]["missing"] == ["unavailable"]


def test_a_guest_is_not_shown_what_analyses_lack(client: TestClient, admin_token: str) -> None:
    admin = {ADMIN_TOKEN_HEADER: admin_token}
    institution = client.post(
        "/api/v1/catalog/institutions",
        json={"name": "Open Institute", "city": "Nis", "country": "Serbia"},
        headers=admin,
    ).json()
    culture = client.post(
        "/api/v1/catalog/analysis-types", json={"name": "Culture"}, headers=admin
    ).json()
    client.post(
        "/api/v1/catalog/institution-analyses",
        json={"institution_id": institution["id"], "analysis_type_id": culture["id"]},
        headers=admin,
    )
    path = f"/api/v1/catalog/institutions/{institution['id']}"

    as_guest = client.get(path).json()["analyses"][0]["missing"]
    as_admin = client.get(path, headers=admin).json()["analyses"][0]["missing"]

    assert as_guest is None
    assert as_admin == ["instrument", "target"]
