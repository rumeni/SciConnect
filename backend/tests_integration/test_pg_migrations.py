"""Alembic migrations, applied to a real PostgreSQL 17 database.

The container entrypoint runs `alembic upgrade head` on every start, so a
migration that only fails on PostgreSQL would otherwise first fail in
production.
"""

from collections.abc import Iterator

import pytest
from alembic.autogenerate import compare_metadata
from alembic.runtime.migration import MigrationContext
from alembic.script import ScriptDirectory
from sqlalchemy import URL, create_engine, inspect, text
from sqlalchemy.engine import Engine

from app.core.database import Base
from app.modules.catalog import models  # noqa: F401
from tests_integration.conftest import (
    _scratch_name,
    alembic_config,
    create_database,
    downgrade,
    drop_database,
    upgrade,
)


def _head() -> str:
    heads = ScriptDirectory.from_config(alembic_config()).get_heads()
    assert len(heads) == 1, f"migrations have {len(heads)} heads: {heads}"
    return heads[0]


def _current(engine: Engine) -> str | None:
    with engine.connect() as connection:
        return MigrationContext.configure(connection).get_current_revision()


def test_an_empty_database_migrates_to_the_single_head(pg_engine: Engine) -> None:
    assert _current(pg_engine) == _head()


def test_the_migrated_schema_matches_the_models(pg_engine: Engine) -> None:
    # The same check as `alembic check`: autogenerate finds nothing to add.
    with pg_engine.connect() as connection:
        context = MigrationContext.configure(connection, opts={"compare_type": True})
        differences = compare_metadata(context, Base.metadata)
    assert differences == []


def test_the_postgres_server_is_version_17(pg_engine: Engine) -> None:
    with pg_engine.connect() as connection:
        version = connection.execute(text("SHOW server_version_num")).scalar_one()
    assert int(version) // 10000 == 17, f"expected PostgreSQL 17, got {version}"


@pytest.fixture
def scratch_url() -> Iterator[URL]:
    """A second, empty database for tests that move the schema up and down."""
    name = _scratch_name("sciconnect_mig")
    url = create_database(name)
    try:
        yield url
    finally:
        drop_database(name)


def test_migrations_downgrade_to_base_and_upgrade_again(scratch_url: URL) -> None:
    engine = create_engine(scratch_url)
    try:
        upgrade(scratch_url)
        assert _current(engine) == _head()

        downgrade(scratch_url, "base")
        assert _current(engine) is None
        assert set(inspect(engine).get_table_names()) == {"alembic_version"}

        upgrade(scratch_url)
        assert _current(engine) == _head()
    finally:
        engine.dispose()


def test_every_revision_applies_one_step_at_a_time(scratch_url: URL) -> None:
    script = ScriptDirectory.from_config(alembic_config())
    revisions = [revision.revision for revision in script.walk_revisions("base", "heads")]
    engine = create_engine(scratch_url)
    try:
        for revision in reversed(revisions):
            upgrade(scratch_url, revision)
            assert _current(engine) == revision
    finally:
        engine.dispose()


def test_feedback_migration_preserves_existing_records(scratch_url: URL) -> None:
    upgrade(scratch_url, "20261202_06")
    engine = create_engine(scratch_url)
    try:
        with engine.begin() as db:
            institution = db.execute(text("""
                INSERT INTO institutions (name, slug, city, country, status)
                VALUES ('Existing', 'existing', 'Nis', 'Serbia', 'active') RETURNING id
            """)).scalar_one()
            kind = db.execute(text("""
                INSERT INTO instrument_types (name) VALUES ('PCR') RETURNING id
            """)).scalar_one()
            db.execute(text("""
                INSERT INTO researchers (institution_id, full_name, status, orcid)
                VALUES (:id, 'Existing researcher', 'active',
                        'https://orcid.org/0000-0002-1825-0097')
            """), {"id": institution})
            db.execute(text("""
                INSERT INTO institution_instruments
                    (institution_id, instrument_type_id, manufacturer, model, status)
                VALUES (:id, :kind, 'Bio-Rad', 'CFX96', 'operational')
            """), {"id": institution, "kind": kind})
        upgrade(scratch_url)
        with engine.connect() as db:
            assert db.execute(text("SELECT keywords FROM researchers")).scalar_one() == []
            assert db.execute(text("SELECT orcid FROM researchers")).scalar_one() == (
                "0000-0002-1825-0097"
            )
            assert db.execute(text("SELECT manufacturer, model FROM instrument_catalog_entries"
                                   )).one() == ("Bio-Rad", "CFX96")
            assert db.execute(text("SELECT count(*) FROM institutions")).scalar_one() == 1
        downgrade(scratch_url, "20261202_06")
        with engine.connect() as db:
            assert db.execute(text("SELECT count(*) FROM researchers")).scalar_one() == 1
            count = db.execute(text("SELECT count(*) FROM institution_instruments")).scalar_one()
            assert count == 1
    finally:
        engine.dispose()


def test_identity_migration_refuses_existing_duplicates_without_deleting(scratch_url: URL):
    upgrade(scratch_url, "20261204_07")
    engine = create_engine(scratch_url)
    try:
        with engine.begin() as db:
            institution = db.execute(text("""
                INSERT INTO institutions (name, slug, city, country, status)
                VALUES ('Existing', 'existing', 'Nis', 'Serbia', 'active') RETURNING id
            """)).scalar_one()
            kind = db.execute(text("""
                INSERT INTO instrument_types (name) VALUES ('PCR') RETURNING id
            """)).scalar_one()
            for manufacturer in ("Bio-Rad", " bio-rad "):
                db.execute(text("""
                    INSERT INTO institution_instruments
                        (institution_id, instrument_type_id, manufacturer, model, status)
                    VALUES (:id, :kind, :manufacturer, 'CFX96', 'operational')
                """), {"id": institution, "kind": kind, "manufacturer": manufacturer})
        with pytest.raises(RuntimeError, match="Duplicate instrument identities"):
            upgrade(scratch_url)
        with engine.connect() as db:
            count = db.execute(text("SELECT count(*) FROM institution_instruments")).scalar_one()
            assert count == 2
            assert _current(engine) == "20261204_07"
    finally:
        engine.dispose()


@pytest.mark.parametrize("start", ["20261202_06", "20261204_08"])
def test_www_orcid_normalized_on_fresh_and_previously_migrated_db(scratch_url: URL, start):
    upgrade(scratch_url, start)
    engine = create_engine(scratch_url)
    try:
        with engine.begin() as db:
            institution = db.execute(text("""
                INSERT INTO institutions (name, slug, city, country, status)
                VALUES ('Existing', 'existing', 'Nis', 'Serbia', 'active') RETURNING id
            """)).scalar_one()
            db.execute(text("""
                INSERT INTO researchers (institution_id, full_name, status, orcid)
                VALUES (:id, 'Existing', 'active', 'http://www.orcid.org/0000-0002-1825-0097')
            """), {"id": institution})
        upgrade(scratch_url)
        with engine.connect() as db:
            assert db.execute(text("SELECT orcid FROM researchers")).scalar_one() == (
                "0000-0002-1825-0097"
            )
    finally:
        engine.dispose()


def test_www_orcid_conflict_aborts_migration_without_merging(scratch_url: URL):
    upgrade(scratch_url, "20261204_08")
    engine = create_engine(scratch_url)
    try:
        with engine.begin() as db:
            institution = db.execute(text("""
                INSERT INTO institutions (name, slug, city, country, status)
                VALUES ('Existing', 'existing', 'Nis', 'Serbia', 'active') RETURNING id
            """)).scalar_one()
            for value in ("0000-0002-1825-0097", "http://www.orcid.org/0000-0002-1825-0097"):
                db.execute(text("""
                    INSERT INTO researchers (institution_id, full_name, status, orcid)
                    VALUES (:id, 'Existing', 'active', :value)
                """), {"id": institution, "value": value})
        with pytest.raises(RuntimeError, match="Duplicate ORCID identities"):
            upgrade(scratch_url)
        with engine.connect() as db:
            assert db.execute(text("SELECT count(*) FROM researchers")).scalar_one() == 2
            assert _current(engine) == "20261204_08"
    finally:
        engine.dispose()
