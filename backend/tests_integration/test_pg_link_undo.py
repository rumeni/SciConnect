"""Conditional undo contract and real PostgreSQL concurrency tests."""
from concurrent.futures import ThreadPoolExecutor
from threading import Barrier
from time import monotonic, sleep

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


@pytest.mark.parametrize("kind", ["instruments", "targets", "researchers"])
def test_undo_rechecks_generation_after_waiting_for_row_lock(
    client: TestClient, pg_engine: Engine, kind,
):
    """A stale Undo must not remove a replacement committed while it waits."""
    path, url, payload = make_relationship(client, kind)
    response = client.post("/api/v1/" + path, json=payload)
    assert response.status_code == 201
    generation = response.json()["generation"]
    table = {
        "instruments": "institution_analysis_instruments",
        "targets": "institution_analysis_targets",
        "researchers": "institution_analysis_researchers",
    }[kind]
    replacement = "f" * 32 if generation != "f" * 32 else "e" * 32
    with ThreadPoolExecutor(max_workers=1) as pool:
        with pg_engine.connect() as blocker:
            transaction = blocker.begin()
            try:
                pid = blocker.scalar(text("SELECT pg_backend_pid()"))
                # Model a recreated relationship with the same key but a new generation.
                changed = blocker.execute(
                    text(f"UPDATE {table} SET generation = :replacement WHERE generation = :token"),
                    {"replacement": replacement, "token": generation},
                )
                assert changed.rowcount == 1
                pending = pool.submit(client.delete, url, params={"generation": generation})
                deadline = monotonic() + 10
                with pg_engine.connect().execution_options(isolation_level="AUTOCOMMIT") as monitor:
                    while monotonic() < deadline:
                        blocked = monitor.scalar(text(
                            "SELECT EXISTS (SELECT 1 FROM pg_stat_activity "
                            "WHERE :pid = ANY(pg_blocking_pids(pid)) "
                            "AND query ILIKE :statement)"
                        ), {"pid": pid, "statement": f"%DELETE FROM {table}%"})
                        if blocked:
                            break
                        assert not pending.done(), "HTTP DELETE finished before the lock released"
                        sleep(0.025)
                    else:
                        pytest.fail("HTTP DELETE was never observed waiting for the row lock")
                transaction.commit()
            finally:
                if transaction.is_active:
                    transaction.rollback()
            assert pending.result(timeout=10).status_code == 409
    with pg_engine.connect() as conn:
        assert conn.scalar(text(f"SELECT count(*) FROM {table} WHERE generation = :token"),
                           {"token": replacement}) == 1
    assert client.delete(url, params={"generation": replacement}).status_code == 200
    assert client.delete(url, params={"generation": replacement}).status_code == 409
