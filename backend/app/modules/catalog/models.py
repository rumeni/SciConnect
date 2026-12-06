from __future__ import annotations

from datetime import datetime
from uuid import uuid4

from sqlalchemy import (
    JSON,
    Boolean,
    CheckConstraint,
    Computed,
    DateTime,
    Float,
    ForeignKey,
    ForeignKeyConstraint,
    Index,
    String,
    Text,
    UniqueConstraint,
    func,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship
from sqlalchemy.sql import false

from app.core.database import Base

# Shared by the column, the request schema and slugify() so they cannot drift.
INSTITUTION_SLUG_MAX_LENGTH = 220


class TimestampMixin:
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now(), nullable=False
    )


class Institution(TimestampMixin, Base):
    __tablename__ = "institutions"

    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String(200), nullable=False)
    slug: Mapped[str] = mapped_column(
        String(INSTITUTION_SLUG_MAX_LENGTH), nullable=False, unique=True
    )
    description: Mapped[str | None] = mapped_column(Text)
    address: Mapped[str | None] = mapped_column(String(300))
    city: Mapped[str] = mapped_column(String(120), nullable=False)
    country: Mapped[str] = mapped_column(String(120), nullable=False)
    website: Mapped[str | None] = mapped_column(String(500))
    contact_email: Mapped[str | None] = mapped_column(String(320))
    status: Mapped[str] = mapped_column(String(20), nullable=False, default="active")
    # Map position derived from the address when the institution is written.
    # Either both coordinates are present or neither is.
    latitude: Mapped[float | None] = mapped_column(Float)
    longitude: Mapped[float | None] = mapped_column(Float)
    # The pin was placed by hand. A later address change then leaves it where it
    # is, since the address lookup is often wrong where a person was right.
    location_manual: Mapped[bool] = mapped_column(
        Boolean, nullable=False, default=False, server_default=false()
    )

    instruments: Mapped[list[InstitutionInstrument]] = relationship(
        back_populates="institution", cascade="all, delete-orphan"
    )
    analyses: Mapped[list[InstitutionAnalysis]] = relationship(
        back_populates="institution", cascade="all, delete-orphan"
    )
    researchers: Mapped[list[Researcher]] = relationship(
        back_populates="institution", cascade="all, delete-orphan"
    )

    __table_args__ = (
        CheckConstraint("status IN ('draft', 'active', 'archived')", name="valid_status"),
        CheckConstraint(
            "(latitude IS NULL) = (longitude IS NULL)", name="coordinates_are_paired"
        ),
        CheckConstraint(
            "latitude IS NULL OR latitude BETWEEN -90 AND 90", name="latitude_in_range"
        ),
        CheckConstraint(
            "longitude IS NULL OR longitude BETWEEN -180 AND 180", name="longitude_in_range"
        ),
        Index("ix_institutions_country_city", "country", "city"),
    )


class InstrumentType(TimestampMixin, Base):
    __tablename__ = "instrument_types"

    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String(200), nullable=False, unique=True)
    description: Mapped[str | None] = mapped_column(Text)

    institution_instruments: Mapped[list[InstitutionInstrument]] = relationship(
        back_populates="instrument_type"
    )


class InstitutionInstrument(TimestampMixin, Base):
    __tablename__ = "institution_instruments"

    id: Mapped[int] = mapped_column(primary_key=True)
    institution_id: Mapped[int] = mapped_column(
        ForeignKey("institutions.id", ondelete="CASCADE"), nullable=False
    )
    instrument_type_id: Mapped[int] = mapped_column(
        ForeignKey("instrument_types.id", ondelete="RESTRICT"), nullable=False
    )
    display_name: Mapped[str | None] = mapped_column(String(200))
    manufacturer: Mapped[str | None] = mapped_column(String(160))
    model: Mapped[str | None] = mapped_column(String(160))
    status: Mapped[str] = mapped_column(String(20), nullable=False, default="operational")
    access_notes: Mapped[str | None] = mapped_column(Text)

    # Generated rather than writable: direct SQL/imports use the same identity.
    identity_manufacturer: Mapped[str | None] = mapped_column(
        String(160), Computed("lower(trim(coalesce(manufacturer, '')))", persisted=True)
    )
    identity_model: Mapped[str | None] = mapped_column(
        String(160), Computed("lower(trim(coalesce(model, '')))", persisted=True)
    )
    identity_name: Mapped[str | None] = mapped_column(
        String(200),
        Computed(
            "CASE WHEN trim(coalesce(manufacturer, '') || coalesce(model, '') "
            "|| coalesce(display_name, '')) = '' THEN NULL "
            "ELSE lower(trim(coalesce(display_name, ''))) END",
            persisted=True,
        ),
    )

    institution: Mapped[Institution] = relationship(back_populates="instruments")
    instrument_type: Mapped[InstrumentType] = relationship(
        back_populates="institution_instruments"
    )
    analysis_links: Mapped[list[InstitutionAnalysisInstrument]] = relationship(
        back_populates="institution_instrument",
        cascade="all, delete-orphan",
        overlaps="institution_analysis,instrument_links",
    )

    __table_args__ = (
        UniqueConstraint("id", "institution_id", name="uq_instrument_same_institution"),
        CheckConstraint(
            "status IN ('operational', 'maintenance', 'unavailable', 'archived')",
            name="valid_status",
        ),
        UniqueConstraint(
            "institution_id", "instrument_type_id", "identity_manufacturer",
            "identity_model", "identity_name", name="uq_instrument_identity",
        ),
        Index("ix_institution_instruments_type", "instrument_type_id", "institution_id"),
    )


class AnalysisType(TimestampMixin, Base):
    __tablename__ = "analysis_types"

    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String(200), nullable=False, unique=True)
    description: Mapped[str | None] = mapped_column(Text)

    institution_analyses: Mapped[list[InstitutionAnalysis]] = relationship(
        back_populates="analysis_type"
    )


class InstrumentCatalogEntry(Base):
    """Names retained independently of an institution's inventory."""

    __tablename__ = "instrument_catalog_entries"

    manufacturer: Mapped[str] = mapped_column(String(160), primary_key=True)
    instrument_type_id: Mapped[int] = mapped_column(
        ForeignKey("instrument_types.id", ondelete="CASCADE"), primary_key=True
    )
    model: Mapped[str] = mapped_column(String(160), primary_key=True, default="")


class InstitutionAnalysis(TimestampMixin, Base):
    __tablename__ = "institution_analyses"

    id: Mapped[int] = mapped_column(primary_key=True)
    institution_id: Mapped[int] = mapped_column(
        ForeignKey("institutions.id", ondelete="CASCADE"), nullable=False
    )
    analysis_type_id: Mapped[int] = mapped_column(
        ForeignKey("analysis_types.id", ondelete="RESTRICT"), nullable=False
    )
    public_name: Mapped[str | None] = mapped_column(String(240))
    description: Mapped[str | None] = mapped_column(Text)
    turnaround_days: Mapped[int | None]
    availability: Mapped[str] = mapped_column(String(20), nullable=False, default="available")

    institution: Mapped[Institution] = relationship(back_populates="analyses")
    analysis_type: Mapped[AnalysisType] = relationship(back_populates="institution_analyses")
    instrument_links: Mapped[list[InstitutionAnalysisInstrument]] = relationship(
        back_populates="institution_analysis",
        cascade="all, delete-orphan",
        overlaps="analysis_links,institution_instrument",
    )
    target_links: Mapped[list[InstitutionAnalysisTarget]] = relationship(
        back_populates="institution_analysis", cascade="all, delete-orphan"
    )
    researcher_links: Mapped[list[InstitutionAnalysisResearcher]] = relationship(
        back_populates="institution_analysis",
        cascade="all, delete-orphan",
        overlaps="analysis_links,researcher",
    )

    __table_args__ = (
        UniqueConstraint("id", "institution_id", name="uq_analysis_same_institution"),
        UniqueConstraint(
            "institution_id", "analysis_type_id", name="uq_institution_analysis_type"
        ),
        CheckConstraint("turnaround_days IS NULL OR turnaround_days > 0", name="positive_days"),
        CheckConstraint(
            "availability IN ('available', 'limited', 'unavailable', 'archived')",
            name="valid_availability",
        ),
        Index("ix_institution_analyses_type", "analysis_type_id", "institution_id"),
    )


class InstitutionAnalysisInstrument(Base):
    __tablename__ = "institution_analysis_instruments"

    # Each API-created relationship has its own immutable undo generation.
    # Legacy/imported rows may have no generation and cannot be conditionally undone.
    generation: Mapped[str | None] = mapped_column(String(32), default=lambda: uuid4().hex)

    institution_analysis_id: Mapped[int] = mapped_column(primary_key=True)
    institution_instrument_id: Mapped[int] = mapped_column(primary_key=True)
    institution_id: Mapped[int] = mapped_column(nullable=False)
    usage: Mapped[str] = mapped_column(String(20), nullable=False, default="required")

    institution_analysis: Mapped[InstitutionAnalysis] = relationship(
        back_populates="instrument_links",
        foreign_keys=[institution_analysis_id, institution_id],
        overlaps="analysis_links,institution_instrument",
    )
    institution_instrument: Mapped[InstitutionInstrument] = relationship(
        back_populates="analysis_links",
        foreign_keys=[institution_instrument_id, institution_id],
        overlaps="institution_analysis,instrument_links",
    )

    __table_args__ = (
        ForeignKeyConstraint(
            ["institution_analysis_id", "institution_id"],
            ["institution_analyses.id", "institution_analyses.institution_id"],
            ondelete="CASCADE",
        ),
        ForeignKeyConstraint(
            ["institution_instrument_id", "institution_id"],
            ["institution_instruments.id", "institution_instruments.institution_id"],
            ondelete="CASCADE",
        ),
        CheckConstraint("usage IN ('required', 'optional', 'alternative')", name="valid_usage"),
    )


class Microorganism(TimestampMixin, Base):
    __tablename__ = "microorganisms"

    id: Mapped[int] = mapped_column(primary_key=True)
    scientific_name: Mapped[str] = mapped_column(String(240), nullable=False, unique=True)
    common_name: Mapped[str | None] = mapped_column(String(240))
    description: Mapped[str | None] = mapped_column(Text)

    analysis_links: Mapped[list[InstitutionAnalysisTarget]] = relationship(
        back_populates="microorganism"
    )


class InstitutionAnalysisTarget(Base):
    __tablename__ = "institution_analysis_targets"

    # Each API-created relationship has its own immutable undo generation.
    # Legacy/imported rows may have no generation and cannot be conditionally undone.
    generation: Mapped[str | None] = mapped_column(String(32), default=lambda: uuid4().hex)

    institution_analysis_id: Mapped[int] = mapped_column(
        ForeignKey("institution_analyses.id", ondelete="CASCADE"), primary_key=True
    )
    microorganism_id: Mapped[int] = mapped_column(
        ForeignKey("microorganisms.id", ondelete="RESTRICT"), primary_key=True
    )

    institution_analysis: Mapped[InstitutionAnalysis] = relationship(
        back_populates="target_links"
    )
    microorganism: Mapped[Microorganism] = relationship(back_populates="analysis_links")


class Researcher(TimestampMixin, Base):
    __tablename__ = "researchers"

    id: Mapped[int] = mapped_column(primary_key=True)
    institution_id: Mapped[int] = mapped_column(
        ForeignKey("institutions.id", ondelete="CASCADE"), nullable=False
    )
    full_name: Mapped[str] = mapped_column(String(200), nullable=False)
    title: Mapped[str | None] = mapped_column(String(160))
    email: Mapped[str | None] = mapped_column(String(320))
    orcid: Mapped[str | None] = mapped_column(String(40), unique=True)
    expertise: Mapped[str | None] = mapped_column(Text)
    keywords: Mapped[list[str]] = mapped_column(
        JSON, nullable=False, default=list, server_default='[]'
    )
    status: Mapped[str] = mapped_column(String(20), nullable=False, default="active")

    institution: Mapped[Institution] = relationship(back_populates="researchers")
    analysis_links: Mapped[list[InstitutionAnalysisResearcher]] = relationship(
        back_populates="researcher",
        cascade="all, delete-orphan",
        overlaps="institution_analysis,researcher_links",
    )

    __table_args__ = (
        UniqueConstraint("id", "institution_id", name="uq_researcher_same_institution"),
        CheckConstraint("status IN ('active', 'inactive', 'archived')", name="valid_status"),
        Index("ix_researchers_institution", "institution_id"),
    )


class InstitutionAnalysisResearcher(Base):
    __tablename__ = "institution_analysis_researchers"

    # Each API-created relationship has its own immutable undo generation.
    # Legacy/imported rows may have no generation and cannot be conditionally undone.
    generation: Mapped[str | None] = mapped_column(String(32), default=lambda: uuid4().hex)

    institution_analysis_id: Mapped[int] = mapped_column(primary_key=True)
    researcher_id: Mapped[int] = mapped_column(primary_key=True)
    institution_id: Mapped[int] = mapped_column(nullable=False)
    role: Mapped[str] = mapped_column(String(20), nullable=False, default="contributor")

    institution_analysis: Mapped[InstitutionAnalysis] = relationship(
        back_populates="researcher_links",
        foreign_keys=[institution_analysis_id, institution_id],
        overlaps="analysis_links,researcher",
    )
    researcher: Mapped[Researcher] = relationship(
        back_populates="analysis_links",
        foreign_keys=[researcher_id, institution_id],
        overlaps="institution_analysis,researcher_links",
    )

    __table_args__ = (
        ForeignKeyConstraint(
            ["institution_analysis_id", "institution_id"],
            ["institution_analyses.id", "institution_analyses.institution_id"],
            ondelete="CASCADE",
        ),
        ForeignKeyConstraint(
            ["researcher_id", "institution_id"],
            ["researchers.id", "researchers.institution_id"],
            ondelete="CASCADE",
        ),
        CheckConstraint("role IN ('lead', 'contributor', 'contact')", name="valid_role"),
    )
