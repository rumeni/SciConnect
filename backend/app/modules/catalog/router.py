import logging
import math
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Query, Request, status
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.config import settings
from app.core.database import get_db
from app.core.security import request_is_admin
from app.modules.catalog import details, lookup, service
from app.modules.catalog.geocoding import Geocoder, GeocodingUnavailable, default_geocoder
from app.modules.catalog.models import (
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
    AdminInstitutionSummary,
    AnalysisDetailView,
    AnalysisInstrumentLinkCreate,
    AnalysisResearcherLinkCreate,
    AnalysisTargetLinkCreate,
    AnalysisTypeDetailView,
    CapabilitySearchResponse,
    CatalogItem,
    CatalogTypeCreate,
    DeleteAck,
    DisconnectAck,
    EntitySearchResponse,
    FilterOptions,
    GeocodeResult,
    InstitutionAnalysisCreate,
    InstitutionAnalysisItem,
    InstitutionAnalysisUpdate,
    InstitutionCreate,
    InstitutionDetail,
    InstitutionDetailView,
    InstitutionInstrumentCreate,
    InstitutionInstrumentItem,
    InstitutionInstrumentUpdate,
    InstitutionMapPoint,
    InstitutionSummary,
    InstitutionUpdate,
    InstrumentCatalogItem,
    InstrumentDetailView,
    InstrumentTypeDetailView,
    LinkAck,
    MicroorganismCreate,
    MicroorganismDetailView,
    MicroorganismItem,
    MicroorganismUpdate,
    ResearcherCreate,
    ResearcherDetailView,
    ResearcherItem,
    ResearcherUpdate,
)
from app.modules.catalog.service import (
    CapabilityFilters,
    filter_options,
    search_capabilities,
)

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/api/v1")
DbSession = Annotated[Session, Depends(get_db)]


def _is_guest(request: Request) -> bool:
    return not request_is_admin(request)


# True for a visitor without the admin key: drafts and archived records are
# answered as if they did not exist.
Guest = Annotated[bool, Depends(_is_guest)]
# Injected so tests, and offline deployments, can swap the address lookup out.
AddressLookup = Annotated[Geocoder, Depends(default_geocoder)]


def _commit(db: Session, work):
    """Run a write, translating domain errors into HTTP responses.

    The service checks for a clash before writing, but that check and the write
    are not atomic, and not every constraint has one. A constraint the database
    rejects is still the caller's conflict, not a server fault, so it is caught
    here and the session rolled back to leave it usable.
    """
    try:
        result = work()
        db.commit()
    except service.NotFoundError as error:
        db.rollback()
        raise HTTPException(status.HTTP_404_NOT_FOUND, str(error)) from error
    except service.ConflictError as error:
        db.rollback()
        raise HTTPException(status.HTTP_409_CONFLICT, str(error)) from error
    except service.DomainError as error:
        db.rollback()
        raise HTTPException(status.HTTP_400_BAD_REQUEST, str(error)) from error
    except IntegrityError as error:
        db.rollback()
        logger.info("Write rejected by a database constraint: %s", error)
        constraint = getattr(getattr(error.orig, "diag", None), "constraint_name", None)
        message = {
            "uq_instrument_identity": "This institution already has that instrument",
            "uq_institution_analysis_type": "This institution already offers that analysis type",
        }.get(constraint, "That record conflicts with one that already exists.")
        raise HTTPException(status.HTTP_409_CONFLICT, message) from error
    return result


@router.get("/catalog/institutions", response_model=list[InstitutionSummary])
def list_institutions(db: DbSession) -> list[Institution]:
    query = (
        select(Institution)
        .where(Institution.status == "active")
        .order_by(Institution.name)
    )
    return list(db.scalars(query))


@router.get("/admin/catalog/institutions", response_model=list[AdminInstitutionSummary])
def list_admin_institutions(db: DbSession, guest: Guest) -> list[Institution]:
    """All institutions for admin dropdowns; never expose drafts to guests."""
    if guest:
        raise HTTPException(
            status.HTTP_401_UNAUTHORIZED,
            "A valid admin token is required",
            headers={"WWW-Authenticate": f'Bearer realm="{settings.app_name}"'},
        )
    return list(db.scalars(select(Institution).order_by(Institution.name)))


def selected_filters(
    institution_ids: Annotated[list[int] | None, Query()] = None,
    instrument_type_ids: Annotated[list[int] | None, Query()] = None,
    analysis_type_ids: Annotated[list[int] | None, Query()] = None,
    microorganism_ids: Annotated[list[int] | None, Query()] = None,
    researcher_ids: Annotated[list[int] | None, Query()] = None,
    country: str | None = None,
    city: str | None = None,
) -> CapabilityFilters:
    return CapabilityFilters(
        institution_ids=institution_ids or [],
        instrument_type_ids=instrument_type_ids or [],
        analysis_type_ids=analysis_type_ids or [],
        microorganism_ids=microorganism_ids or [],
        researcher_ids=researcher_ids or [],
        country=country,
        city=city,
    )


Filters = Annotated[CapabilityFilters, Depends(selected_filters)]


@router.get("/capabilities/search", response_model=CapabilitySearchResponse)
def capability_search(
    db: DbSession,
    filters: Filters,
    limit: Annotated[int, Query(ge=1, le=100)] = 20,
    offset: Annotated[int, Query(ge=0)] = 0,
) -> CapabilitySearchResponse:
    return search_capabilities(db, filters, limit=limit, offset=offset)


@router.get("/capabilities/filter-options", response_model=FilterOptions)
def capability_filter_options(db: DbSession, filters: Filters) -> FilterOptions:
    """The values each filter can still usefully offer, given the other choices."""
    return filter_options(db, filters)


@router.get("/search", response_model=EntitySearchResponse)
def entity_search(
    db: DbSession,
    guest: Guest,
    q: Annotated[str, Query(min_length=1, max_length=100)],
    limit: Annotated[int, Query(ge=1, le=50)] = 20,
) -> EntitySearchResponse:
    """Every record whose own name contains `q`, for jumping straight to it."""
    return lookup.find_entities(db, q, limit=limit, guest=guest)


@router.get("/map/institutions", response_model=list[InstitutionMapPoint])
def institutions_on_map(db: DbSession) -> list[Institution]:
    """Every active institution that has a position, for drawing on a map."""
    query = (
        select(Institution)
        .where(
            Institution.status == "active",
            Institution.latitude.is_not(None),
            Institution.longitude.is_not(None),
        )
        .order_by(Institution.name)
    )
    return list(db.scalars(query))


@router.get("/geocode", response_model=GeocodeResult)
def geocode(
    geocoder: AddressLookup,
    q: Annotated[str, Query(min_length=3, max_length=300)],
) -> GeocodeResult:
    """Place a written address, so a visitor can search around somewhere they name."""
    try:
        located = geocoder(q)
    except GeocodingUnavailable as error:
        raise HTTPException(
            status.HTTP_503_SERVICE_UNAVAILABLE,
            "Address lookup is busy right now. Try again shortly.",
            headers={"Retry-After": str(max(1, math.ceil(error.retry_after)))},
        ) from error
    if located is None:
        raise HTTPException(
            status.HTTP_404_NOT_FOUND, f"Could not find a location for '{q}'"
        )
    return GeocodeResult(
        latitude=located.latitude, longitude=located.longitude, label=located.label
    )


@router.get("/catalog/instrument-catalog", response_model=list[InstrumentCatalogItem])
def list_instrument_catalog(db: DbSession, guest: Guest) -> list[InstrumentCatalogEntry]:
    if guest:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Admin key required")
    entries = db.scalars(select(InstrumentCatalogEntry).order_by(
        InstrumentCatalogEntry.manufacturer, InstrumentCatalogEntry.instrument_type_id,
        InstrumentCatalogEntry.model,
    ))
    unique = {}
    for row in entries:
        key = (row.manufacturer.strip().casefold(), row.instrument_type_id,
               row.model.strip().casefold())
        unique.setdefault(key, row)
    return list(unique.values())


@router.delete("/catalog/instrument-catalog")
def remove_instrument_catalog_entry(
    db: DbSession, instrument_type_id: int, manufacturer: str = "", model: str = "",
) -> dict[str, int]:
    return {"removed": _commit(db, lambda: service.remove_instrument_catalog_entry(
        db, instrument_type_id, manufacturer, model
    ))}


@router.get("/admin/catalog/researcher-keywords", response_model=list[str])
def list_researcher_keywords(db: DbSession, guest: Guest) -> list[str]:
    if guest:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Admin key required")
    unique = {}
    for keywords in db.scalars(select(Researcher.keywords)):
        for keyword in keywords:
            unique.setdefault(keyword.casefold(), keyword)
    return sorted(unique.values(), key=str.casefold)


@router.get("/catalog/instrument-types", response_model=list[CatalogItem])
def list_instrument_types(db: DbSession) -> list[InstrumentType]:
    return list(db.scalars(select(InstrumentType).order_by(InstrumentType.name)))


@router.get("/catalog/analysis-types", response_model=list[CatalogItem])
def list_analysis_types(db: DbSession) -> list[AnalysisType]:
    return list(db.scalars(select(AnalysisType).order_by(AnalysisType.name)))


@router.get("/catalog/microorganisms", response_model=list[MicroorganismItem])
def list_microorganisms(db: DbSession) -> list[Microorganism]:
    return list(db.scalars(select(Microorganism).order_by(Microorganism.scientific_name)))


@router.get("/catalog/researchers", response_model=list[ResearcherItem])
def list_researchers(db: DbSession, institution_id: int | None = None) -> list[Researcher]:
    query = select(Researcher).where(Researcher.status == "active")
    if institution_id is not None:
        query = query.where(Researcher.institution_id == institution_id)
    return list(db.scalars(query.order_by(Researcher.full_name)))


@router.get("/catalog/institution-instruments", response_model=list[InstitutionInstrumentItem])
def list_institution_instruments(
    db: DbSession, institution_id: int | None = None
) -> list[InstitutionInstrument]:
    query = select(InstitutionInstrument)
    if institution_id is not None:
        query = query.where(InstitutionInstrument.institution_id == institution_id)
    return list(db.scalars(query.order_by(InstitutionInstrument.id)))


@router.get("/catalog/institution-analyses", response_model=list[InstitutionAnalysisItem])
def list_institution_analyses(
    db: DbSession, institution_id: int | None = None
) -> list[InstitutionAnalysis]:
    query = select(InstitutionAnalysis)
    if institution_id is not None:
        query = query.where(InstitutionAnalysis.institution_id == institution_id)
    return list(db.scalars(query.order_by(InstitutionAnalysis.id)))


# --- Detail views -----------------------------------------------------------
# Every entity a search result displays can be opened on its own, with the
# records it is connected to. An admin sees drafts and archived records with
# their status; a guest gets 404 for them, the same answer as for an id that
# does not exist, so counting through ids reveals nothing.


def _detail(work):
    try:
        return work()
    except service.NotFoundError as error:
        raise HTTPException(status.HTTP_404_NOT_FOUND, str(error)) from error


@router.get("/catalog/institutions/{institution_id}", response_model=InstitutionDetailView)
def institution_detail(db: DbSession, guest: Guest, institution_id: int) -> InstitutionDetailView:
    return _detail(lambda: details.institution_detail(db, institution_id, guest=guest))


@router.get("/catalog/researchers/{researcher_id}", response_model=ResearcherDetailView)
def researcher_detail(db: DbSession, guest: Guest, researcher_id: int) -> ResearcherDetailView:
    return _detail(lambda: details.researcher_detail(db, researcher_id, guest=guest))


@router.get(
    "/catalog/institution-instruments/{instrument_id}", response_model=InstrumentDetailView
)
def instrument_detail(db: DbSession, guest: Guest, instrument_id: int) -> InstrumentDetailView:
    return _detail(lambda: details.instrument_detail(db, instrument_id, guest=guest))


@router.get("/catalog/institution-analyses/{analysis_id}", response_model=AnalysisDetailView)
def analysis_detail(db: DbSession, guest: Guest, analysis_id: int) -> AnalysisDetailView:
    return _detail(lambda: details.analysis_detail(db, analysis_id, guest=guest))


@router.get(
    "/catalog/microorganisms/{microorganism_id}", response_model=MicroorganismDetailView
)
def microorganism_detail(db: DbSession, microorganism_id: int) -> MicroorganismDetailView:
    return _detail(lambda: details.microorganism_detail(db, microorganism_id))


@router.get("/catalog/instrument-types/{type_id}", response_model=InstrumentTypeDetailView)
def instrument_type_detail(db: DbSession, type_id: int) -> InstrumentTypeDetailView:
    return _detail(lambda: details.instrument_type_detail(db, type_id))


@router.get("/catalog/analysis-types/{type_id}", response_model=AnalysisTypeDetailView)
def analysis_type_detail(db: DbSession, type_id: int) -> AnalysisTypeDetailView:
    return _detail(lambda: details.analysis_type_detail(db, type_id))


@router.post(
    "/catalog/institutions",
    response_model=InstitutionDetail,
    status_code=status.HTTP_201_CREATED,
)
def create_institution(
    db: DbSession, payload: InstitutionCreate, geocoder: AddressLookup
) -> Institution:
    return _commit(db, lambda: service.create_institution(db, payload, geocoder))


@router.post(
    "/catalog/instrument-types",
    response_model=CatalogItem,
    status_code=status.HTTP_201_CREATED,
)
def create_instrument_type(db: DbSession, payload: CatalogTypeCreate) -> InstrumentType:
    return _commit(
        db, lambda: service.create_instrument_type(db, payload.name, payload.description)
    )


@router.post(
    "/catalog/analysis-types",
    response_model=CatalogItem,
    status_code=status.HTTP_201_CREATED,
)
def create_analysis_type(db: DbSession, payload: CatalogTypeCreate) -> AnalysisType:
    return _commit(
        db, lambda: service.create_analysis_type(db, payload.name, payload.description)
    )


@router.post(
    "/catalog/microorganisms",
    response_model=MicroorganismItem,
    status_code=status.HTTP_201_CREATED,
)
def create_microorganism(db: DbSession, payload: MicroorganismCreate) -> Microorganism:
    return _commit(db, lambda: service.create_microorganism(db, payload))


@router.post(
    "/catalog/researchers",
    response_model=ResearcherItem,
    status_code=status.HTTP_201_CREATED,
)
def create_researcher(db: DbSession, payload: ResearcherCreate) -> Researcher:
    return _commit(db, lambda: service.create_researcher(db, payload))


@router.post(
    "/catalog/institution-instruments",
    response_model=InstitutionInstrumentItem,
    status_code=status.HTTP_201_CREATED,
)
def create_institution_instrument(
    db: DbSession, payload: InstitutionInstrumentCreate
) -> InstitutionInstrument:
    return _commit(db, lambda: service.create_institution_instrument(db, payload))


@router.post(
    "/catalog/institution-analyses",
    response_model=InstitutionAnalysisItem,
    status_code=status.HTTP_201_CREATED,
)
def create_institution_analysis(
    db: DbSession, payload: InstitutionAnalysisCreate
) -> InstitutionAnalysis:
    return _commit(db, lambda: service.create_institution_analysis(db, payload))


@router.post(
    "/institution-analyses/{analysis_id}/instruments",
    response_model=LinkAck,
    status_code=status.HTTP_201_CREATED,
)
def link_instrument(
    db: DbSession, analysis_id: int, payload: AnalysisInstrumentLinkCreate
) -> LinkAck:
    generation = _commit(
        db,
        lambda: service.add_analysis_instrument(
            db, analysis_id, payload.institution_instrument_id, payload.usage
        ).generation,
    )
    return LinkAck(
        generation=generation,
        institution_analysis_id=analysis_id,
        linked_id=payload.institution_instrument_id,
        detail=f"Instrument linked as {payload.usage}",
    )


@router.post(
    "/institution-analyses/{analysis_id}/targets",
    response_model=LinkAck,
    status_code=status.HTTP_201_CREATED,
)
def link_target(db: DbSession, analysis_id: int, payload: AnalysisTargetLinkCreate) -> LinkAck:
    generation = _commit(
        db,
        lambda: service.add_analysis_target(
            db, analysis_id, payload.microorganism_id
        ).generation,
    )
    return LinkAck(
        generation=generation,
        institution_analysis_id=analysis_id,
        linked_id=payload.microorganism_id,
        detail="Target organism linked",
    )


@router.post(
    "/institution-analyses/{analysis_id}/researchers",
    response_model=LinkAck,
    status_code=status.HTTP_201_CREATED,
)
def link_researcher(
    db: DbSession, analysis_id: int, payload: AnalysisResearcherLinkCreate
) -> LinkAck:
    generation = _commit(
        db,
        lambda: service.add_analysis_researcher(
            db, analysis_id, payload.researcher_id, payload.role
        ).generation,
    )
    return LinkAck(
        generation=generation,
        institution_analysis_id=analysis_id,
        linked_id=payload.researcher_id,
        detail=f"Researcher linked as {payload.role}",
    )


# --- Editing ----------------------------------------------------------------
# PATCH changes only the fields sent. What a record belongs to is not editable.


@router.patch("/catalog/institutions/{institution_id}", response_model=InstitutionDetail)
def update_institution(
    db: DbSession, institution_id: int, payload: InstitutionUpdate, geocoder: AddressLookup
) -> Institution:
    return _commit(
        db, lambda: service.update_institution(db, institution_id, payload, geocoder)
    )


@router.patch("/catalog/microorganisms/{microorganism_id}", response_model=MicroorganismItem)
def update_microorganism(
    db: DbSession, microorganism_id: int, payload: MicroorganismUpdate
) -> Microorganism:
    return _commit(db, lambda: service.update_microorganism(db, microorganism_id, payload))


@router.patch("/catalog/researchers/{researcher_id}", response_model=ResearcherItem)
def update_researcher(db: DbSession, researcher_id: int, payload: ResearcherUpdate) -> Researcher:
    return _commit(db, lambda: service.update_researcher(db, researcher_id, payload))


@router.patch(
    "/catalog/institution-instruments/{instrument_id}",
    response_model=InstitutionInstrumentItem,
)
def update_institution_instrument(
    db: DbSession, instrument_id: int, payload: InstitutionInstrumentUpdate
) -> InstitutionInstrument:
    return _commit(
        db, lambda: service.update_institution_instrument(db, instrument_id, payload)
    )


@router.patch(
    "/catalog/institution-analyses/{analysis_id}", response_model=InstitutionAnalysisItem
)
def update_institution_analysis(
    db: DbSession, analysis_id: int, payload: InstitutionAnalysisUpdate
) -> InstitutionAnalysis:
    return _commit(db, lambda: service.update_institution_analysis(db, analysis_id, payload))


# --- Removal ----------------------------------------------------------------
# Disconnecting drops a stated relationship and leaves both records standing.
# Deleting drops a record: one still depended on answers 409 saying what holds
# it, and an institution only takes its contents with it when asked to cascade.


def _deleted(kind: str, record_id: int, label: str, also: dict[str, int]) -> DeleteAck:
    carried = (
        " Also removed: " + ", ".join(f"{count} {name}" for name, count in also.items())
        if also
        else ""
    )
    return DeleteAck(
        kind=kind,
        id=record_id,
        label=label,
        detail=f"Deleted {label}.{carried}",
        also_removed=also,
    )


@router.delete("/institution-analyses/{analysis_id}/instruments/{instrument_id}")
def unlink_instrument(
    db: DbSession, analysis_id: int, instrument_id: int,
    generation: Annotated[str | None, Query(pattern=r"^[0-9a-f]{32}$")] = None,
) -> DisconnectAck:
    if generation is None:
        _commit(db, lambda: service.remove_analysis_instrument(db, analysis_id, instrument_id))
    else:
        _commit(db, lambda: service.undo_relationship(
            db, InstitutionAnalysisInstrument, analysis_id,
            InstitutionAnalysisInstrument.institution_instrument_id, instrument_id, generation,
        ))
    return DisconnectAck(
        institution_analysis_id=analysis_id,
        unlinked_id=instrument_id,
        detail="This analysis no longer uses that instrument",
    )


@router.delete("/institution-analyses/{analysis_id}/targets/{microorganism_id}")
def unlink_target(
    db: DbSession, analysis_id: int, microorganism_id: int,
    generation: Annotated[str | None, Query(pattern=r"^[0-9a-f]{32}$")] = None,
) -> DisconnectAck:
    if generation is None:
        _commit(db, lambda: service.remove_analysis_target(db, analysis_id, microorganism_id))
    else:
        _commit(db, lambda: service.undo_relationship(
            db, InstitutionAnalysisTarget, analysis_id,
            InstitutionAnalysisTarget.microorganism_id, microorganism_id, generation,
        ))
    return DisconnectAck(
        institution_analysis_id=analysis_id,
        unlinked_id=microorganism_id,
        detail="This analysis no longer targets that organism",
    )


@router.delete("/institution-analyses/{analysis_id}/researchers/{researcher_id}")
def unlink_researcher(
    db: DbSession, analysis_id: int, researcher_id: int,
    generation: Annotated[str | None, Query(pattern=r"^[0-9a-f]{32}$")] = None,
) -> DisconnectAck:
    if generation is None:
        _commit(db, lambda: service.remove_analysis_researcher(db, analysis_id, researcher_id))
    else:
        _commit(db, lambda: service.undo_relationship(
            db, InstitutionAnalysisResearcher, analysis_id,
            InstitutionAnalysisResearcher.researcher_id, researcher_id, generation,
        ))
    return DisconnectAck(
        institution_analysis_id=analysis_id,
        unlinked_id=researcher_id,
        detail="That researcher no longer performs this analysis",
    )


@router.delete("/catalog/institutions/{institution_id}", response_model=DeleteAck)
def delete_institution(
    db: DbSession,
    institution_id: int,
    cascade: Annotated[bool, Query()] = False,
) -> DeleteAck:
    """Deleting an institution takes everything it owns, so it must be asked for."""
    name, carried = _commit(
        db, lambda: service.delete_institution(db, institution_id, cascade=cascade)
    )
    return _deleted("institution", institution_id, name, carried)


@router.delete("/catalog/instrument-types/{type_id}", response_model=DeleteAck)
def delete_instrument_type(db: DbSession, type_id: int) -> DeleteAck:
    name = _commit(db, lambda: service.delete_instrument_type(db, type_id))
    return _deleted("instrument-type", type_id, name, {})


@router.delete("/catalog/analysis-types/{type_id}", response_model=DeleteAck)
def delete_analysis_type(db: DbSession, type_id: int) -> DeleteAck:
    name = _commit(db, lambda: service.delete_analysis_type(db, type_id))
    return _deleted("analysis-type", type_id, name, {})


@router.delete("/catalog/microorganisms/{microorganism_id}", response_model=DeleteAck)
def delete_microorganism(db: DbSession, microorganism_id: int) -> DeleteAck:
    name = _commit(db, lambda: service.delete_microorganism(db, microorganism_id))
    return _deleted("microorganism", microorganism_id, name, {})


@router.delete("/catalog/researchers/{researcher_id}", response_model=DeleteAck)
def delete_researcher(db: DbSession, researcher_id: int) -> DeleteAck:
    """A researcher's institution is their own field, so leaving means being deleted."""
    name, carried = _commit(db, lambda: service.delete_researcher(db, researcher_id))
    return _deleted("researcher", researcher_id, name, carried)


@router.delete(
    "/catalog/institution-instruments/{instrument_id}", response_model=DeleteAck
)
def delete_institution_instrument(db: DbSession, instrument_id: int) -> DeleteAck:
    name, carried = _commit(
        db, lambda: service.delete_institution_instrument(db, instrument_id)
    )
    return _deleted("instrument", instrument_id, name, carried)


@router.delete("/catalog/institution-analyses/{analysis_id}", response_model=DeleteAck)
def delete_institution_analysis(db: DbSession, analysis_id: int) -> DeleteAck:
    name, carried = _commit(
        db, lambda: service.delete_institution_analysis(db, analysis_id)
    )
    return _deleted("analysis", analysis_id, name, carried)
