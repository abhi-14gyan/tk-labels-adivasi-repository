import json
from datetime import datetime, timezone

from sqlalchemy import (Boolean, DateTime, ForeignKey, Integer, String, Text,
                        UniqueConstraint)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from .db import Base


def utcnow() -> datetime:
    return datetime.now(timezone.utc)


def jloads(s: str | None, default=None):
    if not s:
        return default
    try:
        return json.loads(s)
    except ValueError:
        return default


class Community(Base):
    __tablename__ = "communities"
    id: Mapped[int] = mapped_column(primary_key=True)
    slug: Mapped[str] = mapped_column(String(80), unique=True)
    name: Mapped[str] = mapped_column(String(120))
    states: Mapped[str] = mapped_column(String(300), default="")
    pvtg: Mapped[bool] = mapped_column(Boolean, default=False)
    description: Mapped[str] = mapped_column(Text, default="")
    match_regex: Mapped[str] = mapped_column(Text, default="")


class User(Base):
    __tablename__ = "users"
    id: Mapped[int] = mapped_column(primary_key=True)
    username: Mapped[str] = mapped_column(String(60), unique=True)
    display_name: Mapped[str] = mapped_column(String(120))
    password_hash: Mapped[str] = mapped_column(String(120))
    # admin | steward | member | researcher
    role: Mapped[str] = mapped_column(String(20))
    community_id: Mapped[int | None] = mapped_column(ForeignKey("communities.id"), nullable=True)
    gender: Mapped[str | None] = mapped_column(String(10), nullable=True)  # female | male | None
    initiated: Mapped[bool] = mapped_column(Boolean, default=False)
    blurb: Mapped[str] = mapped_column(String(300), default="")


class Asset(Base):
    __tablename__ = "assets"
    id: Mapped[int] = mapped_column(primary_key=True)
    source_id: Mapped[str] = mapped_column(String(200), unique=True)
    source_url: Mapped[str] = mapped_column(String(400))
    embed_url: Mapped[str | None] = mapped_column(String(400), nullable=True)
    institution: Mapped[str] = mapped_column(String(200), default="")
    # narrative | oral_history | artifact | research
    asset_type: Mapped[str] = mapped_column(String(20), index=True)
    media_type: Mapped[str] = mapped_column(String(10))  # text | audio | video
    title: Mapped[str] = mapped_column(String(500), index=True)
    creators: Mapped[str] = mapped_column(String(500), default="")
    year: Mapped[int | None] = mapped_column(Integer, nullable=True)
    language: Mapped[str] = mapped_column(String(200), default="")
    state: Mapped[str] = mapped_column(String(80), default="", index=True)
    place: Mapped[str] = mapped_column(String(300), default="")
    keywords: Mapped[str] = mapped_column(Text, default="[]")  # JSON list
    description: Mapped[str] = mapped_column(Text, default="")
    extent: Mapped[str] = mapped_column(String(60), default="")
    licence: Mapped[str] = mapped_column(String(300), default="")
    community_id: Mapped[int | None] = mapped_column(
        ForeignKey("communities.id"), nullable=True, index=True
    )
    also_communities: Mapped[str] = mapped_column(Text, default="[]")  # JSON list of ids

    community: Mapped[Community | None] = relationship()
    labels: Mapped[list["AssetLabel"]] = relationship(
        back_populates="asset", cascade="all, delete-orphan"
    )

    @property
    def keyword_list(self) -> list[str]:
        return jloads(self.keywords, [])


class LabelDefinition(Base):
    __tablename__ = "label_definitions"
    id: Mapped[int] = mapped_column(primary_key=True)
    code: Mapped[str] = mapped_column(String(40), unique=True)
    name: Mapped[str] = mapped_column(String(80))
    category: Mapped[str] = mapped_column(String(20))  # provenance | protocol | permission
    description: Mapped[str] = mapped_column(Text)
    colour: Mapped[str] = mapped_column(String(10), default="#6b4f2a")
    restrictive: Mapped[bool] = mapped_column(Boolean, default=False)


class AssetLabel(Base):
    __tablename__ = "asset_labels"
    __table_args__ = (UniqueConstraint("asset_id", "label_id"),)
    id: Mapped[int] = mapped_column(primary_key=True)
    asset_id: Mapped[int] = mapped_column(ForeignKey("assets.id", ondelete="CASCADE"), index=True)
    label_id: Mapped[int] = mapped_column(ForeignKey("label_definitions.id"))
    community_id: Mapped[int | None] = mapped_column(ForeignKey("communities.id"), nullable=True)
    custom_text: Mapped[str] = mapped_column(Text, default="")
    params: Mapped[str] = mapped_column(Text, default="{}")  # e.g. {"months":[6,7,8,9]}
    source: Mapped[str] = mapped_column(String(20), default="demo-seed")  # demo-seed | community
    applied_by: Mapped[str] = mapped_column(String(60), default="seed")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)

    asset: Mapped[Asset] = relationship(back_populates="labels")
    label: Mapped[LabelDefinition] = relationship()


class AccessRule(Base):
    __tablename__ = "access_rules"
    id: Mapped[int] = mapped_column(primary_key=True)
    community_id: Mapped[int] = mapped_column(ForeignKey("communities.id"), index=True)
    name: Mapped[str] = mapped_column(String(160))
    # all | asset | label | asset_type | keyword
    scope_type: Mapped[str] = mapped_column(String(20), default="all")
    scope_value: Mapped[str] = mapped_column(String(200), default="")
    actions: Mapped[str] = mapped_column(String(120), default="view_media,download,reuse")
    effect: Mapped[str] = mapped_column(String(20))  # allow | require_approval | deny
    conditions: Mapped[str] = mapped_column(Text, default="{}")
    priority: Mapped[int] = mapped_column(Integer, default=10)
    active: Mapped[bool] = mapped_column(Boolean, default=True)
    override_labels: Mapped[bool] = mapped_column(Boolean, default=False)
    note: Mapped[str] = mapped_column(Text, default="")
    created_by: Mapped[str] = mapped_column(String(60), default="seed")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


class AccessRequest(Base):
    __tablename__ = "access_requests"
    id: Mapped[int] = mapped_column(primary_key=True)
    asset_id: Mapped[int] = mapped_column(ForeignKey("assets.id"), index=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"), index=True)
    action: Mapped[str] = mapped_column(String(20))
    purpose: Mapped[str] = mapped_column(String(20))
    justification: Mapped[str] = mapped_column(Text, default="")
    status: Mapped[str] = mapped_column(String(20), default="pending")  # pending|approved|rejected
    steward_note: Mapped[str] = mapped_column(Text, default="")
    decided_by: Mapped[str] = mapped_column(String(60), default="")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    decided_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)

    asset: Mapped[Asset] = relationship()
    user: Mapped[User] = relationship()


class AuditLog(Base):
    __tablename__ = "audit_log"
    id: Mapped[int] = mapped_column(primary_key=True)
    at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, index=True)
    actor: Mapped[str] = mapped_column(String(60))
    community_id: Mapped[int | None] = mapped_column(ForeignKey("communities.id"), nullable=True, index=True)
    asset_id: Mapped[int | None] = mapped_column(ForeignKey("assets.id"), nullable=True)
    event: Mapped[str] = mapped_column(String(40))
    decision: Mapped[str] = mapped_column(String(20), default="")
    detail: Mapped[str] = mapped_column(Text, default="")
