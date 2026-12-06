"""Shared undo contract exercised with the suite's database fixture."""
import pytest
from fastapi.testclient import TestClient

from tests_integration.link_undo_cases import check_stale_undo


@pytest.mark.parametrize("kind", ["instruments", "targets", "researchers"])
def test_stale_undo_preserves_recreated_link(client: TestClient, kind):
    check_stale_undo(client, kind)


def test_stale_undo_preserves_recreated_researcher_with_same_role(client: TestClient):
    check_stale_undo(client, "researchers", changed_role=False)
