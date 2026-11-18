"""Glue between ORM rows and the pure policy engine, plus shared serialisers."""
from __future__ import annotations

import json
from datetime import date

from sqlalchemy import select
from sqlalchemy.orm import Session

from . import policy
from .models import (AccessRequest, AccessRule, Asset, AuditLog, Community, User, jloads)

TYPE_LABELS = {
    "narrative": "Narrative / story",
    "oral_history": "Oral history & performance",
    "artifact": "Artifact & material culture",
    "research": "Research & documentation",
}
REDACTED_TEXT = "Withheld under the community's TK Label protocols."


def asset_ctx(a: Asset) -> policy.AssetCtx:
    return policy.AssetCtx(
        id=a.id, community_id=a.community_id, asset_type=a.asset_type,
        keywords=a.keyword_list + [a.title],
        also_communities=jloads(a.also_communities, []),
        labels=[policy.LabelCtx(code=al.label.code, name=al.label.name,
                                params=jloads(al.params, {}), custom_text=al.custom_text)
                for al in a.labels],
    )


def rule_ctx(r: AccessRule) -> policy.RuleCtx:
    return policy.RuleCtx(
        id=r.id, name=r.name, scope_type=r.scope_type, scope_value=r.scope_value,
        actions=[x for x in r.actions.split(",") if x], effect=r.effect,
        conditions=jloads(r.conditions, {}), priority=r.priority, active=r.active,
        override_labels=r.override_labels,
    )


def rules_for(db: Session, community_id: int | None) -> list[policy.RuleCtx]:
    if community_id is None:
        return []
    rows = db.scalars(select(AccessRule).where(AccessRule.community_id == community_id,
                                               AccessRule.active.is_(True)))
    return [rule_ctx(r) for r in rows]


def approved_actions(db: Session, user: User | None, asset_id: int) -> dict[str, bool]:
    if user is None:
        return {}
    rows = db.scalars(select(AccessRequest).where(
        AccessRequest.asset_id == asset_id, AccessRequest.user_id == user.id,
        AccessRequest.status == "approved"))
    return {r.action: True for r in rows}


def evaluate(db: Session, user: User | None, a: Asset, purpose: str = "research",
             today: date | None = None, subject: policy.Subject | None = None) -> dict:
    from .auth import subject_for
    s = subject or subject_for(user)
    return policy.decide_all(s, asset_ctx(a), rules_for(db, a.community_id), purpose, today,
                             approved_actions(db, user, a.id))


def label_json(al) -> dict:
    lb = al.label
    return {
        "id": al.id, "code": lb.code, "name": lb.name, "category": lb.category, "colour": lb.colour,
        "restrictive": lb.restrictive, "description": lb.description,
        "custom_text": al.custom_text, "params": jloads(al.params, {}), "source": al.source,
        "applied_by": al.applied_by,
    }


def asset_json(a: Asset, access: dict | None = None, detail: bool = False) -> dict:
    redact = set(access["redactions"]) if access else set()
    out = {
        "id": a.id, "title": a.title, "asset_type": a.asset_type,
        "asset_type_label": TYPE_LABELS.get(a.asset_type, a.asset_type), "media_type": a.media_type,
        "institution": a.institution, "creators": a.creators, "year": a.year, "language": a.language,
        "state": a.state, "licence": a.licence, "extent": a.extent,
        "community": {"id": a.community.id, "name": a.community.name} if a.community else None,
        "labels": [label_json(al) for al in a.labels],
    }
    kws = a.keyword_list
    desc = a.description
    place = a.place
    if "keywords" in redact:
        kws = []
    if "description" in redact:
        desc = REDACTED_TEXT
    if "place" in redact:
        place = ""
    out["keywords"] = kws
    out["description"] = desc if detail else (desc[:220] + ("…" if len(desc) > 220 else ""))
    if detail:
        out["place"] = place
        out["redacted"] = sorted(redact)
    if access:
        out["view_media"] = access["decisions"]["view_media"]["decision"]
        if detail:
            out["access"] = access
    return out


def log(db: Session, actor: str, event: str, community_id: int | None = None,
        asset_id: int | None = None, decision: str = "", detail: str | dict = "") -> None:
    if isinstance(detail, dict):
        detail = json.dumps(detail, ensure_ascii=False)
    db.add(AuditLog(actor=actor, event=event, community_id=community_id, asset_id=asset_id,
                    decision=decision, detail=detail))


def can_manage(user: User | None, community_id: int | None) -> bool:
    """Stewards manage their own community's heritage; admin only manages unclaimed items."""
    if user is None:
        return False
    if user.role == "steward":
        return community_id is not None and user.community_id == community_id
    if user.role == "admin":
        return community_id is None
    return False


def community_name(db: Session, cid: int | None) -> str:
    if cid is None:
        return "Unassigned"
    c = db.get(Community, cid)
    return c.name if c else "?"
