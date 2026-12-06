import re
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

from app.modules.catalog.models import INSTITUTION_SLUG_MAX_LENGTH


def _blank_to_none(value: Any) -> Any:
    """A text field left empty is absent, not an empty string.

    It matters for unique columns: two records sent with orcid="" are two
    identical values, while two records with no ORCID are simply unrelated.
    """
    if isinstance(value, str) and not value.strip():
        return None
    return value.strip() if isinstance(value, str) else value


def _canonical_orcid(value: Any) -> Any:
    """Validate new writes only; reading or unrelated PATCHes preserve legacy values."""
    if value is None or (isinstance(value, str) and not value.strip()):
        return None
    if not isinstance(value, str):
        raise ValueError("ORCID must be an identifier or ORCID URL")
    match = re.fullmatch(
        r"(?:(?:https?://)?(?:www\.)?orcid\.org/)?([0-9]{4}-[0-9]{4}-[0-9]{4}-[0-9]{3}[0-9Xx])/?",
        value.strip(), re.IGNORECASE,
    )
    if not match:
        raise ValueError("ORCID must be a valid identifier or ORCID URL")
    identifier = match.group(1).upper()
    digits = identifier.replace("-", "")
    total = 0
    for digit in digits[:-1]:
        total = (total + int(digit)) * 2
    check = (12 - total % 11) % 11
    if digits[-1] != ("X" if check == 10 else str(check)):
        raise ValueError("Invalid ORCID checksum")
    return identifier

class ORMModel(BaseModel):
    model_config = ConfigDict(from_attributes=True)


class InstitutionSummary(ORMModel):
    id: int
    name: str
    slug: str
    city: str
    country: str


class AdminInstitutionSummary(InstitutionSummary):
    """Admin-only listing includes publication status for safe selection."""

    status: Literal["draft", "active", "archived"]


class InstrumentMatch(BaseModel):
    id: int
    instrument_type_id: int
    type_name: str
    display_name: str | None
    manufacturer: str | None
    model: str | None
    status: str


class TargetMatch(BaseModel):
    id: int
    scientific_name: str


class ResearcherMatch(BaseModel):
    id: int
    full_name: str
    title: str | None
    email: str | None
    orcid: str | None
    expertise: str | None
    keywords: list[str] = Field(default_factory=list)
    status: str
    role: str | None = None


class AnalysisMatch(BaseModel):
    id: int
    analysis_type_id: int
    type_name: str
    public_name: str | None
    availability: str
    turnaround_days: int | None
    instruments: list[InstrumentMatch]
    targets: list[TargetMatch]
    researchers: list[ResearcherMatch]


class CapabilityResult(BaseModel):
    institution: InstitutionSummary
    matched_instruments: list[InstrumentMatch]
    matched_analyses: list[AnalysisMatch]
    matched_researchers: list[ResearcherMatch]


class CapabilitySearchResponse(BaseModel):
    items: list[CapabilityResult]
    total: int
    limit: int
    offset: int
    # Every matching institution, not just this page, so a map can mark them all.
    institution_ids: list[int] = []


class InstitutionMapPoint(ORMModel):
    """An institution that can be drawn on a map."""

    id: int
    name: str
    address: str | None
    city: str
    country: str
    latitude: float
    longitude: float


class GeocodeResult(BaseModel):
    latitude: float
    longitude: float
    label: str


class DeleteAck(BaseModel):
    """What a removal actually removed."""

    kind: str
    id: int
    label: str
    detail: str
    also_removed: dict[str, int] = Field(default_factory=dict)


class DisconnectAck(BaseModel):
    institution_analysis_id: int
    unlinked_id: int
    detail: str


class EntityMatch(BaseModel):
    """One record whose name contains what was typed."""

    kind: str
    id: int
    label: str
    note: str | None


class EntitySearchResponse(BaseModel):
    query: str
    items: list[EntityMatch]
    truncated: bool


class FilterOption(BaseModel):
    id: int
    label: str


class FilterOptions(BaseModel):
    """The values still worth offering in each filter, given the current choices."""

    institutions: list[FilterOption]
    instrument_types: list[FilterOption]
    analysis_types: list[FilterOption]
    microorganisms: list[FilterOption]
    researchers: list[FilterOption]
    cities: list[str] = []


class InstrumentCatalogItem(ORMModel):
    manufacturer: str
    instrument_type_id: int
    model: str


class CatalogItem(ORMModel):
    id: int
    name: str


class MicroorganismItem(ORMModel):
    id: int
    scientific_name: str
    common_name: str | None
    description: str | None = None


class ResearcherItem(ORMModel):
    id: int
    institution_id: int
    full_name: str
    title: str | None
    email: str | None
    orcid: str | None
    expertise: str | None
    keywords: list[str] = Field(default_factory=list)
    status: str


class InstitutionInstrumentItem(ORMModel):
    id: int
    institution_id: int
    instrument_type_id: int
    display_name: str | None
    manufacturer: str | None
    model: str | None
    status: str


class InstitutionAnalysisItem(ORMModel):
    id: int
    institution_id: int
    analysis_type_id: int
    public_name: str | None
    description: str | None
    turnaround_days: int | None
    availability: str


class InstitutionDetail(InstitutionSummary):
    description: str | None
    address: str | None
    website: str | None
    contact_email: str | None
    status: str
    latitude: float | None
    longitude: float | None
    location_manual: bool = False
    # Set only in the answer to an edit: the address changed, but the lookup
    # service was unavailable, so the pin still marks the previous address.
    location_stale: bool = False


class InstitutionCreate(BaseModel):
    name: str = Field(min_length=1, max_length=200)
    slug: str | None = Field(default=None, max_length=INSTITUTION_SLUG_MAX_LENGTH)
    description: str | None = None
    # The street address is looked up to place the institution on a map.
    # Explicit coordinates, when given, are used as-is and skip the lookup.
    address: str | None = Field(default=None, max_length=300)
    city: str = Field(min_length=1, max_length=120)
    country: str = Field(min_length=1, max_length=120)
    website: str | None = Field(default=None, max_length=500)
    contact_email: str | None = Field(default=None, max_length=320)
    status: Literal["draft", "active", "archived"] = "active"
    latitude: float | None = Field(default=None, ge=-90, le=90)
    longitude: float | None = Field(default=None, ge=-180, le=180)

    @model_validator(mode="after")
    def coordinates_are_paired(self) -> "InstitutionCreate":
        if (self.latitude is None) != (self.longitude is None):
            raise ValueError("latitude and longitude must be given together")
        return self

    _tidy_text = field_validator("*", mode="before")(_blank_to_none)


class CatalogTypeCreate(BaseModel):
    name: str = Field(min_length=1, max_length=200)
    description: str | None = None

    _tidy_text = field_validator("*", mode="before")(_blank_to_none)


class MicroorganismCreate(BaseModel):
    scientific_name: str = Field(min_length=1, max_length=240)
    common_name: str | None = Field(default=None, max_length=240)
    description: str | None = None

    _tidy_text = field_validator("*", mode="before")(_blank_to_none)


class ResearcherCreate(BaseModel):
    institution_id: int
    full_name: str = Field(min_length=1, max_length=200)
    title: str | None = Field(default=None, max_length=160)
    email: str | None = Field(default=None, max_length=320)
    orcid: str | None = Field(default=None, max_length=40)
    expertise: str | None = None
    keywords: list[str] = Field(default_factory=list, max_length=10)

    _normalize_orcid = field_validator("orcid", mode="before")(_canonical_orcid)

    @field_validator("keywords")
    @classmethod
    def validate_keywords(cls, values: list[str]) -> list[str]:
        cleaned = [v.strip() for v in values]
        if (
            any(not v or len(v) > 100 for v in cleaned)
            or len({v.casefold() for v in cleaned}) != len(cleaned)
        ):
            raise ValueError("Keywords must be unique, nonempty and at most 100 characters")
        return cleaned
    status: Literal["active", "inactive", "archived"] = "active"

    _tidy_text = field_validator("*", mode="before")(_blank_to_none)


class InstitutionInstrumentCreate(BaseModel):
    institution_id: int
    instrument_type_id: int
    display_name: str | None = Field(default=None, max_length=200)
    manufacturer: str | None = Field(default=None, max_length=160)
    model: str | None = Field(default=None, max_length=160)
    access_notes: str | None = None
    status: Literal["operational", "maintenance", "unavailable", "archived"] = "operational"

    _tidy_text = field_validator("*", mode="before")(_blank_to_none)


class InstitutionAnalysisCreate(BaseModel):
    institution_id: int
    analysis_type_id: int
    public_name: str | None = Field(default=None, max_length=240)
    description: str | None = None
    turnaround_days: int | None = Field(default=None, gt=0)
    availability: Literal["available", "limited", "unavailable", "archived"] = "available"

    _tidy_text = field_validator("*", mode="before")(_blank_to_none)


class _PartialUpdate(BaseModel):
    """A change to an existing record: only the fields sent are touched.

    A field the record cannot be without may be left out, but not cleared.
    """

    _required: tuple[str, ...] = ()

    @model_validator(mode="after")
    def required_fields_stay_filled(self):
        cleared = [
            name
            for name in self._required
            if name in self.model_fields_set and getattr(self, name) is None
        ]
        if cleared:
            raise ValueError(f"{', '.join(cleared)} cannot be empty")
        return self

    _tidy_text = field_validator("*", mode="before")(_blank_to_none)


class InstitutionUpdate(_PartialUpdate):
    _required = ("name", "city", "country", "status")

    name: str | None = Field(default=None, min_length=1, max_length=200)
    description: str | None = None
    address: str | None = Field(default=None, max_length=300)
    city: str | None = Field(default=None, min_length=1, max_length=120)
    country: str | None = Field(default=None, min_length=1, max_length=120)
    website: str | None = Field(default=None, max_length=500)
    contact_email: str | None = Field(default=None, max_length=320)
    status: Literal["draft", "active", "archived"] | None = None
    # A hand-placed pin. Sent, it is stored as-is, the address is not looked
    # up, and later address changes leave it alone; sent as two nulls, it takes
    # the institution off the map.
    latitude: float | None = Field(default=None, ge=-90, le=90)
    longitude: float | None = Field(default=None, ge=-180, le=180)
    # Look the current address up again now, replacing a hand-placed pin too.
    relocate: bool = False

    @model_validator(mode="after")
    def coordinates_are_paired(self) -> "InstitutionUpdate":
        sent = {"latitude", "longitude"} & self.model_fields_set
        if sent and (len(sent) == 1 or (self.latitude is None) != (self.longitude is None)):
            raise ValueError("latitude and longitude must be given together")
        if sent and self.relocate:
            raise ValueError("send either coordinates or relocate, not both")
        return self


class MicroorganismUpdate(_PartialUpdate):
    _required = ("scientific_name",)

    scientific_name: str | None = Field(default=None, min_length=1, max_length=240)
    common_name: str | None = Field(default=None, max_length=240)
    description: str | None = None


class ResearcherUpdate(_PartialUpdate):
    _required = ("full_name", "status", "keywords")

    full_name: str | None = Field(default=None, min_length=1, max_length=200)
    title: str | None = Field(default=None, max_length=160)
    email: str | None = Field(default=None, max_length=320)
    orcid: str | None = Field(default=None, max_length=40)
    expertise: str | None = None
    keywords: list[str] = Field(default_factory=list, max_length=10)

    _normalize_orcid = field_validator("orcid", mode="before")(_canonical_orcid)

    @field_validator("keywords")
    @classmethod
    def validate_keywords(cls, values: list[str]) -> list[str]:
        cleaned = [v.strip() for v in values]
        if (
            any(not v or len(v) > 100 for v in cleaned)
            or len({v.casefold() for v in cleaned}) != len(cleaned)
        ):
            raise ValueError("Keywords must be unique, nonempty and at most 100 characters")
        return cleaned
    status: Literal["active", "inactive", "archived"] | None = None


class InstitutionInstrumentUpdate(_PartialUpdate):
    _required = ("instrument_type_id", "status")

    instrument_type_id: int | None = None
    display_name: str | None = Field(default=None, max_length=200)
    manufacturer: str | None = Field(default=None, max_length=160)
    model: str | None = Field(default=None, max_length=160)
    access_notes: str | None = None
    status: Literal["operational", "maintenance", "unavailable", "archived"] | None = None


class InstitutionAnalysisUpdate(_PartialUpdate):
    _required = ("analysis_type_id", "availability")

    analysis_type_id: int | None = None
    public_name: str | None = Field(default=None, max_length=240)
    description: str | None = None
    turnaround_days: int | None = Field(default=None, gt=0)
    availability: Literal["available", "limited", "unavailable", "archived"] | None = None


class AnalysisInstrumentLinkCreate(BaseModel):
    institution_instrument_id: int
    usage: Literal["required", "optional", "alternative"] = "required"


class AnalysisTargetLinkCreate(BaseModel):
    microorganism_id: int


class AnalysisResearcherLinkCreate(BaseModel):
    researcher_id: int
    role: Literal["lead", "contributor", "contact"] = "contributor"


class LinkAck(BaseModel):
    generation: str
    institution_analysis_id: int
    linked_id: int
    detail: str


# --- Detail views -----------------------------------------------------------
# Each entity that a search result can display has a detail endpoint. Related
# records are returned as small references so the UI can link deeper.


class InstitutionRef(ORMModel):
    id: int
    name: str
    city: str
    country: str
    status: str


class TypeRef(ORMModel):
    id: int
    name: str
    description: str | None


class InstrumentRef(BaseModel):
    id: int
    display_name: str | None
    type_name: str
    manufacturer: str | None
    model: str | None
    status: str
    usage: str | None = None


class AnalysisRef(BaseModel):
    id: int
    public_name: str | None
    type_name: str
    availability: str
    turnaround_days: int | None
    role: str | None = None
    usage: str | None = None
    institution: InstitutionRef | None = None
    # Listed under its institution, for an editor only: why searches miss it.
    # "unavailable": no search shows it; "instrument" / "target": a search by
    # instrument / by organism does not, until one is connected.
    missing: list[Literal["unavailable", "instrument", "target"]] | None = None


class TargetRef(ORMModel):
    id: int
    scientific_name: str
    common_name: str | None


class PersonRef(BaseModel):
    id: int
    full_name: str
    title: str | None
    status: str
    role: str | None = None
    institution: InstitutionRef | None = None


class InstitutionDetailView(BaseModel):
    id: int
    name: str
    slug: str
    description: str | None
    address: str | None
    city: str
    country: str
    website: str | None
    contact_email: str | None
    status: str
    latitude: float | None
    longitude: float | None
    location_manual: bool
    instruments: list[InstrumentRef]
    analyses: list[AnalysisRef]
    researchers: list[PersonRef]


class ResearcherDetailView(BaseModel):
    id: int
    full_name: str
    title: str | None
    email: str | None
    orcid: str | None
    expertise: str | None
    keywords: list[str] = Field(default_factory=list)
    status: str
    institution: InstitutionRef
    analyses: list[AnalysisRef]


class InstrumentDetailView(BaseModel):
    id: int
    display_name: str | None
    manufacturer: str | None
    model: str | None
    status: str
    access_notes: str | None
    instrument_type: TypeRef
    institution: InstitutionRef
    analyses: list[AnalysisRef]


class AnalysisDetailView(BaseModel):
    id: int
    public_name: str | None
    description: str | None
    turnaround_days: int | None
    availability: str
    analysis_type: TypeRef
    institution: InstitutionRef
    instruments: list[InstrumentRef]
    targets: list[TargetRef]
    researchers: list[PersonRef]


class MicroorganismDetailView(BaseModel):
    id: int
    scientific_name: str
    common_name: str | None
    description: str | None
    analyses: list[AnalysisRef]


class InstrumentTypeDetailView(BaseModel):
    id: int
    name: str
    description: str | None
    instruments: list[InstrumentRef]
    institutions: list[InstitutionRef]


class AnalysisTypeDetailView(BaseModel):
    id: int
    name: str
    description: str | None
    analyses: list[AnalysisRef]
    institutions: list[InstitutionRef]
