"""Conditional undo contract and real PostgreSQL concurrency tests."""
from concurrent.futures import ThreadPoolExecutor
from threading import Barrier

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import text
from sqlalchemy.engine import Engine

from tests_integration.link_undo_cases import check_stale_undo, make_relationship


@pytest.mark.parametrize("kind", ["instruments", "targets", "researchers"])
def test_stale_undo_preserves_recreated_link(client: TestClient, kind):
    check_stale_undo(client, kind)


def test_stale_undo_preserves_recreated_researcher_with_same_role(client: TestClient):
    check_stale_undo(client, "researchers", changed_role=False)


@pytest.mark.parametrize("kind", ["instruments", "targets", "researchers"])
def test_legacy_null_generation_is_never_undone(client: TestClient, pg_engine: Engine, kind):
    path, url, payload = make_relationship(client, kind)
    response = client.post("/api/v1/" + path, json=payload)
    assert response.status_code == 201
    generation = response.json()["generation"]
    table = {
        "instruments": "institution_analysis_instruments",
        "targets": "institution_analysis_targets",
        "researchers": "institution_analysis_researchers",
    }[kind]
    with pg_engine.begin() as conn:
        conn.execute(text(f"UPDATE {table} SET generation = NULL WHERE generation = :token"),
                     {"token": generation})
    assert client.delete(url, params={"generation": generation}).status_code == 409
    assert client.post("/api/v1/" + path, json=payload).status_code == 409
    assert client.delete(url).status_code == 200


def test_concurrent_undo_only_one_succeeds(client: TestClient):
    path, url, payload = make_relationship(client, "instruments")
    response = client.post("/api/v1/" + path, json=payload)
    assert response.status_code == 201
    generation = response.json()["generation"]
    barrier = Barrier(2, timeout=10)

    def undo():
        barrier.wait()
        return client.delete(url, params={"generation": generation}).status_code

    with ThreadPoolExecutor(max_workers=2) as pool:
        requests = [pool.submit(undo) for _ in range(2)]
        assert sorted(request.result(timeout=15) for request in requests) == [200, 409]
