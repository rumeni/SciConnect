import logging
import re
import unicodedata
from collections.abc import Iterable
from dataclasses import dataclass, field, replace

from sqlalchemy import Select, delete, exists, func, select
from sqlalchemy.orm import Session, selectinload

from app.modules.catalog.geocoding import (
    Geocoder,
    GeocodingUnavailable,
    address_query,
    no_geocoder,
)
from app.modules.catalog.models import (
    INSTITUTION_SLUG_MAX_LENGTH,
    AnalysisType,
    Institution,
    InstitutionAnalysis,
    InstitutionAnalysisInstrument,
    InstitutionAnalysisResearcher,
    InstitutionAnalysisTarget,
    InstitutionInstrument,
    InstrumentCatalogEntry,
    InstrumentType,
    Microorganism,
    Researcher,
)
from app.modules.catalog.schemas import (
    AnalysisMatch,
    CapabilityResult,
    CapabilitySearchResponse,
    FilterOption,
    FilterOptions,
    InstitutionAnalysisCreate,
    InstitutionAnalysisUpdate,
    InstitutionCreate,
    InstitutionInstrumentCreate,
    InstitutionInstrumentUpdate,
    InstitutionSummary,
    InstitutionUpdate,
    InstrumentMatch,
    MicroorganismCreate,
    MicroorganismUpdate,
    ResearcherCreate,
    ResearcherMatch,
    ResearcherUpdate,
    TargetMatch,
)

logger = logging.getLogger(__name__)


class DomainError(Exception):
    """A write was rejected because it would break a capability invariant."""


class NotFoundError(DomainError):
    """A referenced record does not exist."""


class ConflictError(DomainError):
    """A record or link with the same identity already exists."""


@dataclass(frozen=True)
class CapabilityFilters:
    institution_ids: list[int] = field(default_factory=list)
    instrument_type_ids: list[int] = field(default_factory=list)
    analysis_type_ids: list[int] = field(default_factory=list)
    microorganism_ids: list[int] = field(default_factory=list)
    researcher_ids: list[int] = field(default_factory=list)
    country: str | None = None
    city: str | None = None


def _instrument_match(instrument: InstitutionInstrument) -> InstrumentMatch:
    return InstrumentMatch(
        id=instrument.id,
        instrument_type_id=instrument.instrument_type_id,
        type_name=instrument.instrument_type.name,
        display_name=instrument.display_name,
        manufacturer=instrument.manufacturer,
        model=instrument.model,
        status=instrument.status,
    )


def _researcher_match(researcher: Researcher, role: str | None = None) -> ResearcherMatch:
    return ResearcherMatch(
        id=researcher.id,
        full_name=researcher.full_name,
        title=researcher.title,
        email=researcher.email,
        orcid=researcher.orcid,
        expertise=researcher.expertise,
        keywords=researcher.keywords,
        status=researcher.status,
        role=role,
    )


def _base_query(filters: CapabilityFilters) -> Select[tuple[Institution]]:
    query = select(Institution).where(Institution.status == "active")

    if filters.institution_ids:
        query = query.where(Institution.id.in_(filters.institution_ids))
    if filters.country:
        query = query.where(Institution.country.ilike(filters.country))
    if filters.city:
        query = query.where(Institution.city.ilike(filters.city))

    has_analysis_filter = bool(filters.analysis_type_ids or filters.microorganism_ids)
    if has_analysis_filter:
        offering = select(InstitutionAnalysis.id).where(
            InstitutionAnalysis.institution_id == Institution.id,
            InstitutionAnalysis.availability.in_(["available", "limited"]),
        )
        if filters.analysis_type_ids:
            offering = offering.where(
                InstitutionAnalysis.analysis_type_id.in_(filters.analysis_type_ids)
            )
        if filters.microorganism_ids:
            offering = offering.where(
                exists().where(
                    InstitutionAnalysisTarget.institution_analysis_id == InstitutionAnalysis.id,
                    InstitutionAnalysisTarget.microorganism_id.in_(filters.microorganism_ids),
                )
            )
        if filters.instrument_type_ids:
            offering = offering.where(
                exists()
                .where(
                    InstitutionAnalysisInstrument.institution_analysis_id
                    == InstitutionAnalysis.id,
                    InstitutionAnalysisInstrument.institution_instrument_id
                    == InstitutionInstrument.id,
                    InstitutionInstrument.instrument_type_id.in_(filters.instrument_type_ids),
                    InstitutionInstrument.status == "operational",
                )
                .correlate(InstitutionAnalysis)
            )
        if filters.researcher_ids:
            offering = offering.where(
                exists()
                .where(
                    InstitutionAnalysisResearcher.institution_analysis_id
                    == InstitutionAnalysis.id,
                    InstitutionAnalysisResearcher.researcher_id == Researcher.id,
                    Researcher.id.in_(filters.researcher_ids),
                    Researcher.status == "active",
                )
                .correlate(InstitutionAnalysis)
            )
        query = query.where(exists(offering))
    else:
        if filters.instrument_type_ids:
            query = query.where(
                exists().where(
                    InstitutionInstrument.institution_id == Institution.id,
                    InstitutionInstrument.instrument_type_id.in_(filters.instrument_type_ids),
                    InstitutionInstrument.status == "operational",
                )
            )
        if filters.researcher_ids:
            query = query.where(
                exists().where(
                    Researcher.institution_id == Institution.id,
                    Researcher.id.in_(filters.researcher_ids),
                    Researcher.status == "active",
                )
            )

    return query


def search_capabilities(
    db: Session,
    filters: CapabilityFilters,
    *,
    limit: int = 20,
    offset: int = 0,
) -> CapabilitySearchResponse:
    base = _base_query(filters)
    matching = base.subquery()
    institution_ids = list(db.scalars(select(matching.c.id).order_by(matching.c.name)))
    total = len(institution_ids)

    query = (
        base.options(*_capability_loads())
        .order_by(Institution.name)
        .limit(limit)
        .offset(offset)
    )
    institutions = db.scalars(query).unique().all()

    results = [_result_for(institution, filters) for institution in institutions]

    return CapabilitySearchResponse(
        items=results,
        total=total,
        limit=limit,
        offset=offset,
        institution_ids=institution_ids,
    )


def _capability_loads() -> list:
    return [
        selectinload(Institution.instruments).selectinload(
            InstitutionInstrument.instrument_type
        ),
        selectinload(Institution.analyses).selectinload(InstitutionAnalysis.analysis_type),
        selectinload(Institution.analyses)
        .selectinload(InstitutionAnalysis.instrument_links)
        .selectinload(InstitutionAnalysisInstrument.institution_instrument)
        .selectinload(InstitutionInstrument.instrument_type),
        selectinload(Institution.analyses)
        .selectinload(InstitutionAnalysis.target_links)
        .selectinload(InstitutionAnalysisTarget.microorganism),
        selectinload(Institution.analyses)
        .selectinload(InstitutionAnalysis.researcher_links)
        .selectinload(InstitutionAnalysisResearcher.researcher),
        selectinload(Institution.researchers),
    ]


def _result_for(institution: Institution, filters: CapabilityFilters) -> CapabilityResult:
    matched_inventory = [
        item
        for item in institution.instruments
        if item.status == "operational"
        and (
            not filters.instrument_type_ids
            or item.instrument_type_id in filters.instrument_type_ids
        )
    ]

    matched_staff = [
        person
        for person in institution.researchers
        if person.status == "active"
        and (not filters.researcher_ids or person.id in filters.researcher_ids)
    ]

    matched_analyses: list[AnalysisMatch] = []
    for offering in institution.analyses:
        if offering.availability not in {"available", "limited"}:
            continue
        if (
            filters.analysis_type_ids
            and offering.analysis_type_id not in filters.analysis_type_ids
        ):
            continue
        targets = [link.microorganism for link in offering.target_links]
        if filters.microorganism_ids and not any(
            target.id in filters.microorganism_ids for target in targets
        ):
            continue

        offering_instruments = [
            link.institution_instrument
            for link in offering.instrument_links
            if link.institution_instrument.status == "operational"
        ]
        if filters.instrument_type_ids:
            offering_instruments = [
                item
                for item in offering_instruments
                if item.instrument_type_id in filters.instrument_type_ids
            ]
            if not offering_instruments:
                continue

        offering_researchers = [
            (link.researcher, link.role)
            for link in offering.researcher_links
            if link.researcher.status == "active"
        ]
        if filters.researcher_ids:
            offering_researchers = [
                entry
                for entry in offering_researchers
                if entry[0].id in filters.researcher_ids
            ]
            if not offering_researchers:
                continue

        matched_analyses.append(
            AnalysisMatch(
                id=offering.id,
                analysis_type_id=offering.analysis_type_id,
                type_name=offering.analysis_type.name,
                public_name=offering.public_name,
                availability=offering.availability,
                turnaround_days=offering.turnaround_days,
                instruments=[_instrument_match(item) for item in offering_instruments],
                targets=[
                    TargetMatch(id=target.id, scientific_name=target.scientific_name)
                    for target in targets
                ],
                researchers=[
                    _researcher_match(person, role) for person, role in offering_researchers
                ],
            )
        )

    return CapabilityResult(
        institution=InstitutionSummary.model_validate(institution),
        matched_instruments=[_instrument_match(item) for item in matched_inventory],
        matched_analyses=matched_analyses,
        matched_researchers=[_researcher_match(person) for person in matched_staff],
    )


def link_analysis_instrument(
    db: Session,
    *,
    institution_analysis: InstitutionAnalysis,
    institution_instrument: InstitutionInstrument,
    usage: str = "required",
) -> InstitutionAnalysisInstrument:
    if institution_analysis.institution_id != institution_instrument.institution_id:
        raise ValueError("Analysis and instrument must belong to the same institution")
    link = InstitutionAnalysisInstrument(
        institution_analysis_id=institution_analysis.id,
        institution_instrument_id=institution_instrument.id,
        institution_id=institution_analysis.institution_id,
        usage=usage,
    )
    db.add(link)
    return link


def link_analysis_researcher(
    db: Session,
    *,
    institution_analysis: InstitutionAnalysis,
    researcher: Researcher,
    role: str = "contributor",
) -> InstitutionAnalysisResearcher:
    if institution_analysis.institution_id != researcher.institution_id:
        raise ValueError("Analysis and researcher must belong to the same institution")
    link = InstitutionAnalysisResearcher(
        institution_analysis_id=institution_analysis.id,
        researcher_id=researcher.id,
        institution_id=institution_analysis.institution_id,
        role=role,
    )
    db.add(link)
    return link


# Serbian Cyrillic to Serbian Latin, without diacritics. Both ђ and đ become
# "dj" (Unicode does not decompose đ), so the Cyrillic and Latin spellings of
# one name produce the same slug.
_CYRILLIC_TO_LATIN = str.maketrans(
    {
        "а": "a", "б": "b", "в": "v", "г": "g", "д": "d", "ђ": "dj", "е": "e",
        "ж": "z", "з": "z", "и": "i", "ј": "j", "к": "k", "л": "l", "љ": "lj",
        "м": "m", "н": "n", "њ": "nj", "о": "o", "п": "p", "р": "r", "с": "s",
        "т": "t", "ћ": "c", "у": "u", "ф": "f", "х": "h", "ц": "c", "ч": "c",
        "џ": "dz", "ш": "s", "đ": "dj",
    }
)  # fmt: skip


def slugify(value: str) -> str:
    """Derive an ASCII URL slug from a name in Latin or Serbian Cyrillic.

    Cyrillic is transliterated, Latin diacritics are stripped (Čačak -> cacak),
    and any other run of characters becomes a single hyphen. A name with
    nothing usable left falls back to "institution". Transliteration can
    lengthen text (љ -> lj), so the slug is cut to fit the column.
    """
    text = value.lower().translate(_CYRILLIC_TO_LATIN)
    text = unicodedata.normalize("NFKD", text).encode("ascii", "ignore").decode("ascii")
    slug = re.sub(r"[^a-z0-9]+", "-", text)[:INSTITUTION_SLUG_MAX_LENGTH].strip("-")
    return slug or "institution"


def _get_or_404(db: Session, model: type, record_id: int, label: str):
    record = db.get(model, record_id)
    if record is None:
        raise NotFoundError(f"{label} {record_id} does not exist")
    return record


def create_institution(
    db: Session,
    payload: InstitutionCreate,
    geocoder: Geocoder = no_geocoder,
) -> Institution:
    slug = payload.slug or slugify(payload.name)
    if db.scalar(select(Institution.id).where(Institution.slug == slug)) is not None:
        raise ConflictError(f"Institution slug '{slug}' is already taken")

    fields = payload.model_dump(exclude={"slug"})
    if fields["latitude"] is None:
        located = locate(payload, geocoder)
        if located is not None:
            fields["latitude"] = located.latitude
            fields["longitude"] = located.longitude

    institution = Institution(
        **fields, slug=slug, location_manual=payload.latitude is not None
    )
    db.add(institution)
    db.flush()
    return institution


def locate(payload: InstitutionCreate, geocoder: Geocoder):
    """Find coordinates for a written address. Returns None when it cannot be placed.

    An unavailable or busy geocoding service never fails the write: the
    institution is stored without coordinates, as for an unknown address.
    """
    query = address_query(payload.address, payload.city, payload.country)
    if not query:
        return None
    try:
        return geocoder(query)
    except GeocodingUnavailable:
        return None


def create_instrument_type(db: Session, name: str, description: str | None) -> InstrumentType:
    if db.scalar(select(InstrumentType.id).where(InstrumentType.name == name)) is not None:
        raise ConflictError(f"Instrument type '{name}' already exists")
    record = InstrumentType(name=name, description=description)
    db.add(record)
    db.flush()
    return record


def create_analysis_type(db: Session, name: str, description: str | None) -> AnalysisType:
    if db.scalar(select(AnalysisType.id).where(AnalysisType.name == name)) is not None:
        raise ConflictError(f"Analysis type '{name}' already exists")
    record = AnalysisType(name=name, description=description)
    db.add(record)
    db.flush()
    return record


def create_microorganism(db: Session, payload: MicroorganismCreate) -> Microorganism:
    existing = select(Microorganism.id).where(
        Microorganism.scientific_name == payload.scientific_name
    )
    if db.scalar(existing) is not None:
        raise ConflictError(f"Microorganism '{payload.scientific_name}' already exists")
    record = Microorganism(**payload.model_dump())
    db.add(record)
    db.flush()
    return record


def create_researcher(db: Session, payload: ResearcherCreate) -> Researcher:
    _get_or_404(db, Institution, payload.institution_id, "Institution")
    if payload.orcid and db.scalar(select(Researcher.id).where(Researcher.orcid == payload.orcid)):
        raise ConflictError(f"A researcher with ORCID '{payload.orcid}' already exists")
    record = Researcher(**payload.model_dump())
    db.add(record)
    db.flush()
    return record


def _instrument_key(value: str | None) -> str:
    return (value or "").strip().casefold()


def _check_instrument_duplicate(
    db: Session,
    institution_id: int,
    type_id: int,
    manufacturer: str | None,
    model: str | None,
    display_name: str | None,
    exclude: int | None = None,
) -> None:
    # Serialize inventory writes for this institution on PostgreSQL; two
    # concurrent requests cannot both pass the duplicate check.
    db.execute(
        select(Institution.id).where(Institution.id == institution_id)
        .with_for_update(key_share=True)
    )
    if not any(_instrument_key(v) for v in (manufacturer, model, display_name)):
        return
    candidates = db.scalars(
        select(InstitutionInstrument).where(
            InstitutionInstrument.institution_id == institution_id,
            InstitutionInstrument.instrument_type_id == type_id,
        )
    )
    if any(
        unit.id != exclude
        and _instrument_key(unit.manufacturer) == _instrument_key(manufacturer)
        and _instrument_key(unit.model) == _instrument_key(model)
        and _instrument_key(unit.display_name) == _instrument_key(display_name)
        for unit in candidates
    ):
        raise ConflictError("This institution already has that instrument")


def _remember_instrument(db: Session, unit: InstitutionInstrument) -> None:
    if not unit.manufacturer and not unit.model:
        return
    # Serialize catalog additions across institutions sharing an instrument type.
    db.execute(
        select(InstrumentType.id).where(
            InstrumentType.id == unit.instrument_type_id
        ).with_for_update(key_share=True)
    )
    manufacturer, model = unit.manufacturer or "", unit.model or ""
    entries = db.scalars(
        select(InstrumentCatalogEntry).where(
            InstrumentCatalogEntry.instrument_type_id == unit.instrument_type_id
        )
    )
    if not any(
        _instrument_key(entry.manufacturer) == _instrument_key(manufacturer)
        and _instrument_key(entry.model) == _instrument_key(model)
        for entry in entries
    ):
        db.add(InstrumentCatalogEntry(
            manufacturer=manufacturer, instrument_type_id=unit.instrument_type_id, model=model
        ))


def remove_instrument_catalog_entry(
    db: Session, type_id: int, manufacturer: str, model: str,
) -> int:
    _get_or_404(db, InstrumentType, type_id, "Instrument type")
    db.execute(
        select(InstrumentType.id).where(InstrumentType.id == type_id)
        .with_for_update(key_share=True)
    )
    key = (_instrument_key(manufacturer), _instrument_key(model))
    units = db.scalars(
        select(InstitutionInstrument).where(InstitutionInstrument.instrument_type_id == type_id)
    )
    if any((_instrument_key(u.manufacturer), _instrument_key(u.model)) == key for u in units):
        raise ConflictError("Catalog entry is still used by an instrument")
    entries = list(db.scalars(
        select(InstrumentCatalogEntry).where(InstrumentCatalogEntry.instrument_type_id == type_id)
    ))
    matched = [r for r in entries
               if (_instrument_key(r.manufacturer), _instrument_key(r.model)) == key]
    for entry in matched:
        db.delete(entry)
    db.flush()
    return len(matched)


def create_institution_instrument(
    db: Session, payload: InstitutionInstrumentCreate
) -> InstitutionInstrument:
    _get_or_404(db, Institution, payload.institution_id, "Institution")
    _get_or_404(db, InstrumentType, payload.instrument_type_id, "Instrument type")
    _check_instrument_duplicate(
        db, payload.institution_id, payload.instrument_type_id, payload.manufacturer,
        payload.model, payload.display_name
    )
    record = InstitutionInstrument(**payload.model_dump())
    db.add(record)
    _remember_instrument(db, record)
    db.flush()
    return record


def create_institution_analysis(
    db: Session, payload: InstitutionAnalysisCreate
) -> InstitutionAnalysis:
    _get_or_404(db, Institution, payload.institution_id, "Institution")
    _get_or_404(db, AnalysisType, payload.analysis_type_id, "Analysis type")
    duplicate = select(InstitutionAnalysis.id).where(
        InstitutionAnalysis.institution_id == payload.institution_id,
        InstitutionAnalysis.analysis_type_id == payload.analysis_type_id,
    )
    if db.scalar(duplicate) is not None:
        raise ConflictError("This institution already offers that analysis type")
    record = InstitutionAnalysis(**payload.model_dump())
    db.add(record)
    db.flush()
    return record


# --- Editing ----------------------------------------------------------------
# Only the fields sent are changed. What a record belongs to (its institution)
# never changes here, so every link it already has stays valid.

_ADDRESS_FIELDS = ("address", "city", "country")


def _apply(record, changes: dict) -> None:
    for name, value in changes.items():
        setattr(record, name, value)


def update_institution(
    db: Session,
    institution_id: int,
    payload: InstitutionUpdate,
    geocoder: Geocoder = no_geocoder,
) -> Institution:
    """Change an institution. Its slug stays, so links to it keep working.

    Coordinates sent with the change are a hand-placed pin: stored as they are
    and kept through later address changes, until ``relocate`` asks for the
    address to be looked up again. Otherwise a changed address is looked up:

    - found: the institution moves to the new position;
    - not found: the old coordinates are dropped rather than left pointing at
      the previous address;
    - lookup service busy or down: the old coordinates are kept. Losing a good
      pin to a passing outage would take the institution off the map with
      nothing to put it back. The answer says so (``location_stale``), so
      the editor can try again later.
    """
    institution = _get_or_404(db, Institution, institution_id, "Institution")
    changes = payload.model_dump(exclude_unset=True, exclude={"relocate"})
    pinned = "latitude" in changes
    moved = any(
        name in changes and changes[name] != getattr(institution, name)
        for name in _ADDRESS_FIELDS
    )
    _apply(institution, changes)
    stale = False
    if pinned:
        institution.location_manual = changes["latitude"] is not None
    elif payload.relocate or (moved and not institution.location_manual):
        stale = not _relocate(institution, geocoder)
        if not stale:
            institution.location_manual = False
    db.flush()
    # Not stored: it describes this write only.
    institution.location_stale = stale
    return institution


def _relocate(institution: Institution, geocoder: Geocoder) -> bool:
    """Place the institution at its current address. False when the lookup is unavailable."""
    query = address_query(institution.address, institution.city, institution.country)
    if not query:
        institution.latitude = institution.longitude = None
        return True
    try:
        located = geocoder(query)
    except GeocodingUnavailable:
        logger.info(
            "Kept the coordinates of institution %s: the address lookup is unavailable",
            institution.id,
        )
        return False
    institution.latitude = located.latitude if located else None
    institution.longitude = located.longitude if located else None
    return True


def update_microorganism(
    db: Session, microorganism_id: int, payload: MicroorganismUpdate
) -> Microorganism:
    record = _get_or_404(db, Microorganism, microorganism_id, "Microorganism")
    changes = payload.model_dump(exclude_unset=True)
    name = changes.get("scientific_name")
    if name and name != record.scientific_name:
        clash = select(Microorganism.id).where(
            Microorganism.scientific_name == name, Microorganism.id != microorganism_id
        )
        if db.scalar(clash) is not None:
            raise ConflictError(f"Microorganism '{name}' already exists")
    _apply(record, changes)
    db.flush()
    return record


def update_researcher(db: Session, researcher_id: int, payload: ResearcherUpdate) -> Researcher:
    record = _get_or_404(db, Researcher, researcher_id, "Researcher")
    changes = payload.model_dump(exclude_unset=True)
    orcid = changes.get("orcid")
    if orcid and orcid != record.orcid:
        clash = select(Researcher.id).where(
            Researcher.orcid == orcid, Researcher.id != researcher_id
        )
        if db.scalar(clash) is not None:
            raise ConflictError(f"A researcher with ORCID '{orcid}' already exists")
    _apply(record, changes)
    db.flush()
    return record


def update_institution_instrument(
    db: Session, instrument_id: int, payload: InstitutionInstrumentUpdate
) -> InstitutionInstrument:
    record = _get_or_404(db, InstitutionInstrument, instrument_id, "Institution instrument")
    changes = payload.model_dump(exclude_unset=True)
    if "instrument_type_id" in changes:
        _get_or_404(db, InstrumentType, changes["instrument_type_id"], "Instrument type")
    if any(k in changes for k in ("instrument_type_id", "manufacturer", "model", "display_name")):
        _check_instrument_duplicate(
            db, record.institution_id,
            changes.get("instrument_type_id", record.instrument_type_id),
            changes.get("manufacturer", record.manufacturer),
            changes.get("model", record.model), changes.get("display_name", record.display_name),
            record.id,
        )
    _apply(record, changes)
    if any(k in changes for k in ("instrument_type_id", "manufacturer", "model")):
        _remember_instrument(db, record)
    db.flush()
    return record


def update_institution_analysis(
    db: Session, analysis_id: int, payload: InstitutionAnalysisUpdate
) -> InstitutionAnalysis:
    record = _get_or_404(db, InstitutionAnalysis, analysis_id, "Institution analysis")
    changes = payload.model_dump(exclude_unset=True)
    type_id = changes.get("analysis_type_id")
    if type_id is not None and type_id != record.analysis_type_id:
        _get_or_404(db, AnalysisType, type_id, "Analysis type")
        duplicate = select(InstitutionAnalysis.id).where(
            InstitutionAnalysis.institution_id == record.institution_id,
            InstitutionAnalysis.analysis_type_id == type_id,
        )
        if db.scalar(duplicate) is not None:
            raise ConflictError("This institution already offers that analysis type")
    _apply(record, changes)
    db.flush()
    return record


def add_analysis_instrument(
    db: Session, analysis_id: int, instrument_id: int, usage: str
) -> InstitutionAnalysisInstrument:
    analysis = _get_or_404(db, InstitutionAnalysis, analysis_id, "Institution analysis")
    instrument = _get_or_404(db, InstitutionInstrument, instrument_id, "Institution instrument")
    if db.get(InstitutionAnalysisInstrument, (analysis_id, instrument_id)) is not None:
        raise ConflictError("That instrument is already linked to this analysis")
    try:
        link = link_analysis_instrument(
            db, institution_analysis=analysis, institution_instrument=instrument, usage=usage
        )
    except ValueError as error:
        raise DomainError(str(error)) from error
    db.flush()
    return link


def add_analysis_researcher(
    db: Session, analysis_id: int, researcher_id: int, role: str
) -> InstitutionAnalysisResearcher:
    analysis = _get_or_404(db, InstitutionAnalysis, analysis_id, "Institution analysis")
    researcher = _get_or_404(db, Researcher, researcher_id, "Researcher")
    if db.get(InstitutionAnalysisResearcher, (analysis_id, researcher_id)) is not None:
        raise ConflictError("That researcher is already linked to this analysis")
    try:
        link = link_analysis_researcher(
            db, institution_analysis=analysis, researcher=researcher, role=role
        )
    except ValueError as error:
        raise DomainError(str(error)) from error
    db.flush()
    return link


def add_analysis_target(
    db: Session, analysis_id: int, microorganism_id: int
) -> InstitutionAnalysisTarget:
    _get_or_404(db, InstitutionAnalysis, analysis_id, "Institution analysis")
    _get_or_404(db, Microorganism, microorganism_id, "Microorganism")
    if db.get(InstitutionAnalysisTarget, (analysis_id, microorganism_id)) is not None:
        raise ConflictError("That target organism is already linked to this analysis")
    link = InstitutionAnalysisTarget(
        institution_analysis_id=analysis_id, microorganism_id=microorganism_id
    )
    db.add(link)
    db.flush()
    return link


# --- Filter options ---------------------------------------------------------
# Each dropdown offers only values that still lead somewhere. Options for one
# category are computed with every *other* selection applied, so the category's
# own choice can still be changed while the rest stay consistent.
#
# The options are harvested from real search results rather than from separate
# queries, which guarantees that picking any offered value returns at least one
# institution. That costs one search per category, which is fine at this
# catalog's size but would need reworking into aggregate queries if the number
# of institutions grew large.


def _matching_results(db: Session, filters: CapabilityFilters) -> list[CapabilityResult]:
    query = _base_query(filters).options(*_capability_loads()).order_by(Institution.name)
    return [_result_for(institution, filters) for institution in db.scalars(query).unique()]


def _options(pairs: list[tuple[int, str]]) -> list[FilterOption]:
    found: dict[int, str] = {}
    for identifier, label in pairs:
        found.setdefault(identifier, label)
    return [
        FilterOption(id=identifier, label=label)
        for identifier, label in sorted(found.items(), key=lambda item: item[1].lower())
    ]


def _scoped_to_offerings(filters: CapabilityFilters) -> bool:
    """Whether matching runs through an analysis rather than the institution.

    With an analysis or organism filter, search demands that the instrument and
    the researcher be linked to the very offering that matched. Offering the
    institution's whole inventory and staff would then propose combinations the
    search cannot satisfy, so the options have to be drawn from the links too.
    """
    return bool(filters.analysis_type_ids or filters.microorganism_ids)


def _instrument_pairs(
    results: list[CapabilityResult], filters: CapabilityFilters
) -> list[tuple[int, str]]:
    if _scoped_to_offerings(filters):
        return [
            (instrument.instrument_type_id, instrument.type_name)
            for item in results
            for analysis in item.matched_analyses
            for instrument in analysis.instruments
        ]
    return [
        (instrument.instrument_type_id, instrument.type_name)
        for item in results
        for instrument in item.matched_instruments
    ]


def _researcher_pairs(
    results: list[CapabilityResult], filters: CapabilityFilters
) -> list[tuple[int, str]]:
    if _scoped_to_offerings(filters):
        return [
            (person.id, person.full_name)
            for item in results
            for analysis in item.matched_analyses
            for person in analysis.researchers
        ]
    return [
        (person.id, person.full_name)
        for item in results
        for person in item.matched_researchers
    ]


def filter_options(db: Session, filters: CapabilityFilters) -> FilterOptions:
    def without(**cleared: object) -> tuple[list[CapabilityResult], CapabilityFilters]:
        narrowed = replace(filters, **cleared)
        return _matching_results(db, narrowed), narrowed

    institutions, _ = without(institution_ids=[])
    instruments, instrument_filters = without(instrument_type_ids=[])
    analyses, _ = without(analysis_type_ids=[])
    organisms, _ = without(microorganism_ids=[])
    researchers, researcher_filters = without(researcher_ids=[])
    places, _ = without(city=None)
    organism_pairs = [
        (target.id, target.scientific_name)
        for item in organisms for analysis in item.matched_analyses for target in analysis.targets
    ]
    # Unlinked organisms are discoverable when no other facet is selected.
    if not (filters.institution_ids or filters.instrument_type_ids or filters.analysis_type_ids
            or filters.researcher_ids or filters.city or filters.country):
        organism_pairs = list(db.execute(select(Microorganism.id, Microorganism.scientific_name)))

    return FilterOptions(
        institutions=_options(
            [(item.institution.id, item.institution.name) for item in institutions]
        ),
        instrument_types=_options(_instrument_pairs(instruments, instrument_filters)),
        analysis_types=_options(
            [
                (analysis.analysis_type_id, analysis.type_name)
                for item in analyses
                for analysis in item.matched_analyses
            ]
        ),
        microorganisms=_options(organism_pairs),
        researchers=_options(_researcher_pairs(researchers, researcher_filters)),
        cities=_cities(item.institution.city for item in places),
    )


def _cities(names: Iterable[str]) -> list[str]:
    """Each city once, whatever its capitalisation, in alphabetical order."""
    found: dict[str, str] = {}
    for name in names:
        cleaned = name.strip()
        if cleaned:
            found.setdefault(cleaned.casefold(), cleaned)
    return sorted(found.values(), key=str.casefold)


# --- Removal ----------------------------------------------------------------
# Two different things, with different rules.
#
# Disconnecting removes a stated relationship and leaves both records standing:
# an analysis stops using an instrument, stops targeting an organism, or stops
# being performed by a researcher.
#
# Deleting removes a record. A record that others depend on cannot simply go:
# a catalog entry still in use is refused, and an institution takes its
# instruments, offerings and researchers with it, so that is refused too unless
# the caller says to cascade.
#
# Note that a researcher's institution is not a connection but the researcher's
# own field, so a researcher who has left is deleted or marked inactive rather
# than disconnected.


def _in_use(db: Session, statement) -> int:
    return db.scalar(select(func.count()).select_from(statement.subquery())) or 0


def undo_relationship(db: Session, model, analysis_id: int, entity_column, entity_id: int,
                      generation: str) -> None:
    """Delete only the exact instance created by the caller, atomically.

    A replacement relationship (including an identical role) has a different
    generation. Never fall back to an unconditional delete on mismatch.
    """
    result = db.execute(delete(model).where(
        model.institution_analysis_id == analysis_id,
        entity_column == entity_id,
        model.generation == generation,
    ))
    if result.rowcount != 1:
        raise ConflictError("Relationship changed; refresh before removing it")


def remove_analysis_instrument(
    db: Session, analysis_id: int, instrument_id: int
) -> InstitutionAnalysisInstrument:
    link = db.get(InstitutionAnalysisInstrument, (analysis_id, instrument_id))
    if link is None:
        raise NotFoundError(
            f"Analysis {analysis_id} does not use instrument {instrument_id}"
        )
    db.delete(link)
    db.flush()
    return link


def remove_analysis_target(
    db: Session, analysis_id: int, microorganism_id: int
) -> InstitutionAnalysisTarget:
    link = db.get(InstitutionAnalysisTarget, (analysis_id, microorganism_id))
    if link is None:
        raise NotFoundError(
            f"Analysis {analysis_id} does not target organism {microorganism_id}"
        )
    db.delete(link)
    db.flush()
    return link


def remove_analysis_researcher(
    db: Session, analysis_id: int, researcher_id: int
) -> InstitutionAnalysisResearcher:
    link = db.get(InstitutionAnalysisResearcher, (analysis_id, researcher_id))
    if link is None:
        raise NotFoundError(
            f"Analysis {analysis_id} is not performed by researcher {researcher_id}"
        )
    db.delete(link)
    db.flush()
    return link


def delete_institution(
    db: Session, institution_id: int, *, cascade: bool = False
) -> tuple[str, dict[str, int]]:
    institution = _get_or_404(db, Institution, institution_id, "Institution")
    held = {
        "instruments": len(institution.instruments),
        "analyses": len(institution.analyses),
        "researchers": len(institution.researchers),
    }
    carried = {name: count for name, count in held.items() if count}

    if carried and not cascade:
        listed = ", ".join(f"{count} {name}" for name, count in carried.items())
        raise ConflictError(
            f"'{institution.name}' still holds {listed}. "
            "Remove them first, or ask to cascade to delete them with it."
        )

    name = institution.name
    db.delete(institution)
    db.flush()
    return name, carried


def delete_instrument_type(db: Session, type_id: int) -> str:
    record = _get_or_404(db, InstrumentType, type_id, "Instrument type")
    used = _in_use(
        db,
        select(InstitutionInstrument.id).where(
            InstitutionInstrument.instrument_type_id == type_id
        ),
    )
    if used:
        raise ConflictError(
            f"'{record.name}' is still the type of {used} instrument(s). "
            "Delete those instruments first."
        )
    name = record.name
    db.delete(record)
    db.flush()
    return name


def delete_analysis_type(db: Session, type_id: int) -> str:
    record = _get_or_404(db, AnalysisType, type_id, "Analysis type")
    used = _in_use(
        db,
        select(InstitutionAnalysis.id).where(
            InstitutionAnalysis.analysis_type_id == type_id
        ),
    )
    if used:
        raise ConflictError(
            f"'{record.name}' is still offered by {used} institution(s). "
            "Delete those offerings first."
        )
    name = record.name
    db.delete(record)
    db.flush()
    return name


def delete_microorganism(db: Session, microorganism_id: int) -> str:
    record = _get_or_404(db, Microorganism, microorganism_id, "Microorganism")
    used = _in_use(
        db,
        select(InstitutionAnalysisTarget.institution_analysis_id).where(
            InstitutionAnalysisTarget.microorganism_id == microorganism_id
        ),
    )
    if used:
        raise ConflictError(
            f"'{record.scientific_name}' is still targeted by {used} analysis offering(s). "
            "Disconnect those first."
        )
    name = record.scientific_name
    db.delete(record)
    db.flush()
    return name


def delete_researcher(db: Session, researcher_id: int) -> tuple[str, dict[str, int]]:
    record = _get_or_404(db, Researcher, researcher_id, "Researcher")
    carried = {"analysis links": len(record.analysis_links)}
    name = record.full_name
    db.delete(record)
    db.flush()
    return name, {k: v for k, v in carried.items() if v}


def delete_institution_instrument(
    db: Session, instrument_id: int
) -> tuple[str, dict[str, int]]:
    record = _get_or_404(db, InstitutionInstrument, instrument_id, "Institution instrument")
    carried = {"analysis links": len(record.analysis_links)}
    name = record.display_name or record.instrument_type.name
    db.delete(record)
    db.flush()
    return name, {k: v for k, v in carried.items() if v}


def delete_institution_analysis(
    db: Session, analysis_id: int
) -> tuple[str, dict[str, int]]:
    record = _get_or_404(db, InstitutionAnalysis, analysis_id, "Institution analysis")
    carried = {
        "instrument links": len(record.instrument_links),
        "target links": len(record.target_links),
        "researcher links": len(record.researcher_links),
    }
    name = record.public_name or record.analysis_type.name
    db.delete(record)
    db.flush()
    return name, {k: v for k, v in carried.items() if v}
