"""Version-controlled 4-Layer System Prompt Registry ORM model."""

import uuid
from datetime import datetime
from typing import Any, List, Optional

from app.database.models.base import Base, TimestampMixin
from app.database.models.tenant import GUID
from sqlalchemy import (
    JSON,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    String,
    Text,
    UniqueConstraint,
)
from sqlalchemy.orm import Mapped, mapped_column


class PromptVersion(Base, TimestampMixin):
    """Immutable-once-approved prompt version across Platform, Service, Niche, and Tenant layers."""

    __tablename__ = "prompt_versions"

    id: Mapped[uuid.UUID] = mapped_column(GUID(), primary_key=True, default=uuid.uuid4)
    scope_layer: Mapped[str] = mapped_column(String(24), nullable=False, index=True)  # platform|service|niche|tenant
    service_key: Mapped[str] = mapped_column(String(48), nullable=False, default="all", index=True)
    niche_key: Mapped[str] = mapped_column(String(48), nullable=False, default="all", index=True)
    tenant_id: Mapped[Optional[uuid.UUID]] = mapped_column(
        GUID(), ForeignKey("tenants.id", ondelete="CASCADE"), nullable=True, index=True
    )
    name: Mapped[str] = mapped_column(String(160), nullable=False)
    version: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
    status: Mapped[str] = mapped_column(
        String(24), nullable=False, default="draft", index=True
    )  # draft|testing|approved|production|archived
    template_text: Mapped[str] = mapped_column(Text, nullable=False)
    variables: Mapped[List[str]] = mapped_column(JSON, nullable=False, default=list)
    notes: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    created_by: Mapped[Optional[uuid.UUID]] = mapped_column(GUID(), nullable=True)
    approved_by: Mapped[Optional[uuid.UUID]] = mapped_column(GUID(), nullable=True)
    approved_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    activated_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)

    __table_args__ = (
        UniqueConstraint(
            "scope_layer",
            "service_key",
            "niche_key",
            "tenant_id",
            "version",
            name="uq_prompt_versions_slot_version",
        ),
        Index("ix_prompt_versions_lookup", "scope_layer", "service_key", "niche_key", "status"),
    )
