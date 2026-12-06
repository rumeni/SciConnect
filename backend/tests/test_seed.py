import pytest
from sqlalchemy import func, select
from sqlalchemy.orm import Session, sessionmaker

from app import seed as seed_module
from app.modules.catalog.models import (
    AnalysisType,
    Institution,
    InstitutionAnalysis,
    InstitutionAnalysisResearcher,
    InstitutionInstrument,
    InstrumentCatalogEntry,
    InstrumentType,
    Microorganism,
    Researcher,
)
from app.seed import INSTITUTIONS, cleanup_demo, is_empty, reset_catalog, seed_catalog

EXPECTED_RESEARCHERS = sum(len(spec["researchers"]) for spec in INSTITUTIONS)
EXPECTED_ROLES = sum(
    len(offering.get("researchers", {}))
    for spec in INSTITUTIONS
    for offering in spec["offerings"]
)


def _count(db: Session, model: type) -> int:
    return db.scalar(select(func.count()).select_from(model)) or 0


def test_seeding_an_empty_catalog_populates_it(db: Session) -> None:
    assert is_empty(db)

    message = seed_catalog(db)

    assert message.startswith("Seed completed")
    assert _count(db, Institution) == len(INSTITUTIONS)
    assert _count(db, Researcher) == EXPECTED_RESEARCHERS
    assert _count(db, InstitutionAnalysisResearcher) == EXPECTED_ROLES


def test_seeding_twice_leaves_the_catalog_unchanged(db: Session) -> None:
    seed_catalog(db)
    before = _count(db, Institution)

    message = seed_catalog(db)

    assert message == "Seed skipped: the catalog already contains data."
    assert _count(db, Institution) == before


def test_a_catalog_holding_only_reference_data_is_not_reseeded(db: Session) -> None:
    """A partly populated database must be left alone rather than collide."""
    db.add(InstrumentType(name="Real-Time PCR System"))
    db.flush()

    assert not is_empty(db)
    assert seed_catalog(db).startswith("Seed skipped")
    assert _count(db, Institution) == 0


def test_reset_empties_the_catalogue(db: Session) -> None:
    seed_catalog(db)
    assert not is_empty(db)

    removed = reset_catalog(db)

    assert removed > 0
    assert is_empty(db)
    assert _count(db, InstitutionAnalysisResearcher) == 0
    assert _count(db, InstrumentType) == 0


def test_reset_then_seed_restores_the_same_catalogue(db: Session) -> None:
    """What `--reset` does: a second full load, not a doubled one."""
    seed_catalog(db)
    before = (_count(db, Institution), _count(db, Researcher))

    reset_catalog(db)
    message = seed_catalog(db)

    assert message.startswith("Seed completed")
    assert (_count(db, Institution), _count(db, Researcher)) == before


def test_reset_clears_hand_made_records_too(db: Session) -> None:
    db.add(InstrumentType(name="Something Added By Hand"))
    db.flush()

    reset_catalog(db)

    assert is_empty(db)


def test_selective_cleanup_preserves_real_and_modified_records(db: Session) -> None:
    seed_catalog(db)
    real = Institution(name="Real lab", slug="real-lab", city="Nis", country="Serbia")
    db.add(real)
    changed = db.scalar(select(Institution).where(Institution.slug == INSTITUTIONS[0]["slug"]))
    changed.name = "Edited demo"
    db.flush()
    preview = cleanup_demo(db)
    assert preview["counts"]["institutions"] == len(INSTITUTIONS) - 1
    assert _count(db, Institution) == len(INSTITUTIONS) + 1
    assert changed.slug in preview["preserved"]
    report = cleanup_demo(db, dry_run=False)
    assert report == preview
    assert _count(db, Institution) == 2
    assert db.scalar(select(Institution).where(Institution.slug == "real-lab")) is not None
    assert _count(db, InstrumentType) > 0


def test_exact_demo_snapshot_can_be_fully_cleared(db: Session) -> None:
    seed_catalog(db)
    preview = cleanup_demo(db, include_reference_data=True)
    assert preview["counts"]["institutions"] == len(INSTITUTIONS)
    cleanup_demo(db, dry_run=False, include_reference_data=True, expected_report=preview)
    assert is_empty(db)


def test_full_cleanup_refuses_mixed_catalog(db: Session) -> None:
    seed_catalog(db)
    db.add(Institution(name="Real lab", slug="real-lab", city="Nis", country="Serbia"))
    db.flush()
    with pytest.raises(ValueError, match="differs"):
        cleanup_demo(db, dry_run=False, include_reference_data=True)
    assert _count(db, Institution) == len(INSTITUTIONS) + 1


def test_cleanup_removes_unused_demo_suggestions_but_keeps_shared_and_real(db: Session):
    seed_catalog(db)
    units = list(db.scalars(select(InstitutionInstrument)))
    keys = {(u.instrument_type_id, u.manufacturer or "", u.model or "") for u in units
            if u.manufacturer or u.model}
    for type_id, manufacturer, model in keys:
        db.add(InstrumentCatalogEntry(instrument_type_id=type_id,
                                      manufacturer=manufacturer, model=model))
    chosen = units[0]
    real = Institution(name="Real lab", slug="real-lab", city="Nis", country="Serbia")
    db.add(real)
    db.flush()
    db.add(InstitutionInstrument(
        institution_id=real.id, instrument_type_id=chosen.instrument_type_id,
        manufacturer=chosen.manufacturer, model=chosen.model,
    ))
    db.add(InstrumentCatalogEntry(
        instrument_type_id=chosen.instrument_type_id, manufacturer="Real brand", model="R1",
    ))
    db.flush()
    preview = cleanup_demo(db)
    assert preview["counts"]["instrument_catalog"] == len(keys) - 1
    assert _count(db, InstrumentCatalogEntry) == len(keys) + 1
    cleanup_demo(db, dry_run=False, expected_report=preview)
    remaining = {(r.instrument_type_id, r.manufacturer, r.model)
                 for r in db.scalars(select(InstrumentCatalogEntry))}
    assert remaining == {
        (chosen.instrument_type_id, chosen.manufacturer or "", chosen.model or ""),
        (chosen.instrument_type_id, "Real brand", "R1"),
    }


@pytest.mark.parametrize(("args", "startup", "answer"), [
    (["--demo-only", "--reset"], "false", None),
    (["--demo-only"], "false", None),
    (["--demo-only", "--backup-verified"], "true", None),
    (["--demo-only", "--backup-verified"], "1", None),
    (["--demo-only", "--backup-verified"], "false", "wrong database"),
    (["--dry-run"], "false", None),
])
def test_cleanup_cli_refuses_unsafe_requests(db, monkeypatch, args, startup, answer):
    seed_catalog(db)
    db.commit()
    monkeypatch.setattr(seed_module, "SessionLocal", sessionmaker(bind=db.get_bind()))
    monkeypatch.setenv("APP_SEED_ON_STARTUP", startup)
    monkeypatch.setattr("builtins.input", lambda _: answer)
    with pytest.raises(SystemExit) as error:
        seed_module.main(args)
    assert error.value.code == 2
    db.expire_all()
    assert _count(db, Institution) == len(INSTITUTIONS)


def test_cleanup_cli_preview_then_confirm(db, monkeypatch, capsys):
    seed_catalog(db)
    db.commit()
    monkeypatch.setattr(seed_module, "SessionLocal", sessionmaker(bind=db.get_bind()))
    monkeypatch.setenv("APP_SEED_ON_STARTUP", "false")
    def confirm(prompt):
        assert "local/:memory:" in prompt
        return "local/:memory:"
    monkeypatch.setattr("builtins.input", confirm)
    seed_module.main(["--demo-only", "--dry-run"])
    assert "Target database: local/:memory:" in capsys.readouterr().out
    assert _count(db, Institution) == len(INSTITUTIONS)
    db.rollback()
    seed_module.main(["--demo-only", "--include-reference-data", "--backup-verified"])
    db.expire_all()
    assert is_empty(db)


def test_demo_researchers_have_no_fabricated_orcids(db: Session):
    seed_catalog(db)
    assert all(row.orcid is None for row in db.scalars(select(Researcher)))
    assert cleanup_demo(db, include_reference_data=True)["counts"]["institutions"] == len(
        INSTITUTIONS
    )


def test_cleanup_still_recognizes_old_demo_orcids(db: Session):
    seed_catalog(db)
    serial = 0
    for spec in INSTITUTIONS:
        institution = db.scalar(select(Institution).where(Institution.slug == spec["slug"]))
        for _, name, *_ in spec["researchers"]:
            serial += 1
            person = next(r for r in institution.researchers if r.full_name == name)
            person.orcid = f"0000-0002-{serial:04d}-0000"
    db.flush()
    assert cleanup_demo(db)["counts"]["institutions"] == len(INSTITUTIONS)


def test_unused_reference_cleanup_preserves_real_and_used_records(db: Session):
    seed_catalog(db)
    real = Institution(name="Real lab", slug="real-lab", city="Nis", country="Serbia")
    db.add(real)
    db.flush()
    kind = db.scalar(select(InstrumentType).order_by(InstrumentType.id))
    analysis_type = db.scalar(select(AnalysisType).order_by(AnalysisType.id))
    db.add(InstitutionInstrument(institution_id=real.id, instrument_type_id=kind.id))
    db.add(InstitutionAnalysis(institution_id=real.id, analysis_type_id=analysis_type.id))
    db.add(InstrumentType(name="Curated type"))
    organism = db.scalar(select(Microorganism).order_by(Microorganism.id))
    organism.description = "Verified by researcher"
    db.flush()
    preview = cleanup_demo(db, unused_reference_data=True)
    assert preview["counts"]["instrument_types"] > 0
    assert preview["counts"]["analysis_types"] > 0
    assert preview["counts"]["microorganisms"] > 0
    assert _count(db, Institution) == len(INSTITUTIONS) + 1
    cleanup_demo(db, dry_run=False, unused_reference_data=True, expected_report=preview)
    assert _count(db, Institution) == 1
    assert db.get(InstrumentType, kind.id) is not None
    assert db.get(AnalysisType, analysis_type.id) is not None
    assert db.get(Microorganism, organism.id) is not None
    assert _count(db, InstrumentType) == 2
    assert _count(db, AnalysisType) == 1
    assert _count(db, Microorganism) == 1
