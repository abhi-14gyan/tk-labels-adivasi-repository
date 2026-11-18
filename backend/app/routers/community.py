import json
from datetime import date, datetime, timezone

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy import func, select
from sqlalchemy.orm import Session, selectinload

from .. import policy, service
from ..auth import (create_token, optional_user, require_steward, require_user, subject_for,
                    verify_password)
from ..db import get_db
from ..models import (AccessRequest, AccessRule, Asset, AssetLabel, AuditLog, Community,
                      LabelDefinition, User, jloads)

router = APIRouter(prefix="/api", tags=["community"])

DEMO_PASSWORD_HINT = "demo123"


# ------------------------------------------------------------------ auth
class LoginBody(BaseModel):
    username: str
    password: str


def user_json(u: User, db: Session) -> dict:
    return {"id": u.id, "username": u.username, "display_name": u.display_name, "role": u.role,
            "community_id": u.community_id, "community": service.community_name(db, u.community_id)
            if u.community_id else None, "gender": u.gender, "initiated": u.initiated, "blurb": u.blurb}


@router.post("/auth/login")
def login(body: LoginBody, db: Session = Depends(get_db)):
    u = db.scalar(select(User).where(User.username == body.username.strip()))
    if not u or not verify_password(body.password, u.password_hash):
        raise HTTPException(401, "Wrong username or password")
    return {"token": create_token(u), "user": user_json(u, db)}


@router.get("/auth/me")
def me(user: User = Depends(require_user), db: Session = Depends(get_db)):
    return user_json(user, db)


@router.get("/auth/demo-users")
def demo_users(db: Session = Depends(get_db)):
    """Public list so the demo UI can offer a one-click user switcher. Demo data only."""
    users = db.scalars(select(User).order_by(User.role, User.id)).all()
    return {"password": DEMO_PASSWORD_HINT, "users": [user_json(u, db) for u in users]}


# ------------------------------------------------------------------ labels & communities
@router.get("/labels")
def labels(db: Session = Depends(get_db)):
    return [{"id": l.id, "code": l.code, "name": l.name, "category": l.category, "colour": l.colour,
             "description": l.description, "restrictive": l.restrictive}
            for l in db.scalars(select(LabelDefinition).order_by(LabelDefinition.category, LabelDefinition.name))]


@router.get("/communities")
def communities(db: Session = Depends(get_db)):
    counts = dict(db.execute(select(Asset.community_id, func.count()).group_by(Asset.community_id)).all())
    rows = db.scalars(select(Community).order_by(Community.name)).all()
    stewards = {u.community_id: u.display_name for u in db.scalars(select(User).where(User.role == "steward"))}
    return [{"id": c.id, "name": c.name, "states": c.states, "pvtg": c.pvtg, "description": c.description,
             "assets": counts.get(c.id, 0), "has_steward": c.id in stewards} for c in rows]


@router.get("/communities/{cid}")
def community(cid: int, db: Session = Depends(get_db)):
    c = db.get(Community, cid)
    if not c:
        raise HTTPException(404, "Community not found")
    types = dict(db.execute(select(Asset.asset_type, func.count()).where(Asset.community_id == cid)
                            .group_by(Asset.asset_type)).all())
    lab = db.execute(select(LabelDefinition.name, func.count()).join(AssetLabel)
                     .where(AssetLabel.community_id == cid).group_by(LabelDefinition.name)
                     .order_by(func.count().desc())).all()
    return {"id": c.id, "name": c.name, "states": c.states, "pvtg": c.pvtg, "description": c.description,
            "by_type": types, "labels": [{"name": n, "count": k} for n, k in lab],
            "pending_requests": db.scalar(select(func.count()).select_from(AccessRequest).join(Asset)
                                          .where(Asset.community_id == cid, AccessRequest.status == "pending"))}


def _own_community(user: User, cid: int) -> None:
    if user.role != "steward" or user.community_id != cid:
        raise HTTPException(403, "Only the steward of this community can do this")


# ------------------------------------------------------------------ bulk labelling
class BulkBody(BaseModel):
    code: str
    remove: bool = False
    asset_type: str = ""
    keyword: str = ""
    custom_text: str = ""
    months: list[int] | None = None


@router.post("/communities/{cid}/bulk-label")
def bulk_label(cid: int, body: BulkBody, db: Session = Depends(get_db), user: User = Depends(require_steward)):
    _own_community(user, cid)
    lb = db.scalar(select(LabelDefinition).where(LabelDefinition.code == body.code))
    if not lb:
        raise HTTPException(404, "Unknown label")
    if not body.asset_type and not body.keyword.strip():
        raise HTTPException(400, "Choose an asset type or a keyword so you don't label everything by accident.")
    stmt = select(Asset).where(Asset.community_id == cid).options(selectinload(Asset.labels))
    if body.asset_type:
        stmt = stmt.where(Asset.asset_type == body.asset_type)
    if body.keyword.strip():
        k = f"%{body.keyword.strip()}%"
        stmt = stmt.where(Asset.title.ilike(k) | Asset.keywords.ilike(k) | Asset.description.ilike(k))
    changed = 0
    params = json.dumps({"months": sorted(set(body.months))}) if body.months else "{}"
    for a in db.scalars(stmt):
        existing = next((al for al in a.labels if al.label_id == lb.id), None)
        if body.remove:
            if existing:
                a.labels.remove(existing)
                changed += 1
        elif existing:
            existing.custom_text, existing.params = body.custom_text, params
            existing.source, existing.applied_by = "community", user.username
            changed += 1
        else:
            a.labels.append(AssetLabel(label_id=lb.id, community_id=cid, custom_text=body.custom_text,
                                       params=params, source="community", applied_by=user.username))
            changed += 1
    service.log(db, user.username, "label:bulk-remove" if body.remove else "label:bulk-add", cid,
                detail={"label": body.code, "type": body.asset_type, "keyword": body.keyword, "assets": changed})
    db.commit()
    return {"changed": changed}


# ------------------------------------------------------------------ rules
class RuleBody(BaseModel):
    name: str = Field(min_length=3, max_length=160)
    scope_type: str = "all"
    scope_value: str = ""
    actions: list[str]
    effect: str
    conditions: dict = {}
    priority: int = 10
    active: bool = True
    override_labels: bool = False
    note: str = ""


def _validate_rule(b: RuleBody) -> None:
    if b.scope_type not in ("all", "asset", "label", "asset_type", "keyword"):
        raise HTTPException(400, "Bad scope type")
    if b.scope_type != "all" and not b.scope_value.strip():
        raise HTTPException(400, "Scope needs a value")
    if b.effect not in ("allow", "require_approval", "deny"):
        raise HTTPException(400, "Bad effect")
    if not b.actions or any(a not in policy.ACTIONS for a in b.actions):
        raise HTTPException(400, "Bad actions")
    allowed = {"roles", "membership", "gender", "initiated", "purposes", "months"}
    if set(b.conditions) - allowed:
        raise HTTPException(400, "Unknown condition")


def rule_json(r: AccessRule) -> dict:
    return {"id": r.id, "community_id": r.community_id, "name": r.name, "scope_type": r.scope_type,
            "scope_value": r.scope_value, "actions": [a for a in r.actions.split(",") if a],
            "effect": r.effect, "conditions": jloads(r.conditions, {}), "priority": r.priority,
            "active": r.active, "override_labels": r.override_labels, "note": r.note,
            "created_by": r.created_by}


@router.get("/communities/{cid}/rules")
def list_rules(cid: int, db: Session = Depends(get_db), user: User = Depends(require_steward)):
    _own_community(user, cid)
    rows = db.scalars(select(AccessRule).where(AccessRule.community_id == cid)
                      .order_by(AccessRule.priority.desc(), AccessRule.id))
    return [rule_json(r) for r in rows]


@router.post("/communities/{cid}/rules")
def create_rule(cid: int, body: RuleBody, db: Session = Depends(get_db), user: User = Depends(require_steward)):
    _own_community(user, cid)
    _validate_rule(body)
    r = AccessRule(community_id=cid, name=body.name, scope_type=body.scope_type,
                   scope_value=body.scope_value.strip(), actions=",".join(body.actions), effect=body.effect,
                   conditions=json.dumps(body.conditions), priority=body.priority, active=body.active,
                   override_labels=body.override_labels, note=body.note, created_by=user.username)
    db.add(r)
    db.flush()
    service.log(db, user.username, "rule:create", cid, detail={"rule": r.name, "effect": r.effect})
    db.commit()
    return rule_json(r)


@router.put("/communities/{cid}/rules/{rule_id}")
def update_rule(cid: int, rule_id: int, body: RuleBody, db: Session = Depends(get_db),
                user: User = Depends(require_steward)):
    _own_community(user, cid)
    _validate_rule(body)
    r = db.get(AccessRule, rule_id)
    if not r or r.community_id != cid:
        raise HTTPException(404, "Rule not found")
    r.name, r.scope_type, r.scope_value = body.name, body.scope_type, body.scope_value.strip()
    r.actions, r.effect = ",".join(body.actions), body.effect
    r.conditions, r.priority, r.active = json.dumps(body.conditions), body.priority, body.active
    r.override_labels, r.note = body.override_labels, body.note
    service.log(db, user.username, "rule:update", cid, detail={"rule": r.name, "effect": r.effect})
    db.commit()
    return rule_json(r)


@router.delete("/communities/{cid}/rules/{rule_id}")
def delete_rule(cid: int, rule_id: int, db: Session = Depends(get_db), user: User = Depends(require_steward)):
    _own_community(user, cid)
    r = db.get(AccessRule, rule_id)
    if not r or r.community_id != cid:
        raise HTTPException(404, "Rule not found")
    service.log(db, user.username, "rule:delete", cid, detail={"rule": r.name})
    db.delete(r)
    db.commit()
    return {"ok": True}


class SimBody(BaseModel):
    asset_id: int
    username: str = ""  # empty = anonymous visitor
    purpose: str = "research"
    month: int | None = None


@router.post("/communities/{cid}/simulate")
def simulate(cid: int, body: SimBody, db: Session = Depends(get_db), user: User = Depends(require_steward)):
    """'Test as': see exactly what another user would be allowed to do with an asset right now."""
    _own_community(user, cid)
    a = db.scalar(select(Asset).where(Asset.id == body.asset_id).options(
        selectinload(Asset.labels).selectinload(AssetLabel.label), selectinload(Asset.community)))
    if not a or a.community_id != cid:
        raise HTTPException(404, "Asset is not held by this community")
    target = db.scalar(select(User).where(User.username == body.username)) if body.username else None
    today = date(date.today().year, body.month, 15) if body.month and 1 <= body.month <= 12 else None
    access = service.evaluate(db, target, a, body.purpose, today, subject_for(target))
    return {"as": user_json(target, db) if target else {"display_name": "Anonymous visitor", "role": "anonymous"},
            "access": access}


# ------------------------------------------------------------------ access requests
def request_json(r: AccessRequest, db: Session) -> dict:
    return {"id": r.id, "asset": {"id": r.asset.id, "title": r.asset.title},
            "requester": {"username": r.user.username, "name": r.user.display_name, "role": r.user.role},
            "action": r.action, "purpose": r.purpose, "justification": r.justification, "status": r.status,
            "steward_note": r.steward_note, "decided_by": r.decided_by,
            "created_at": r.created_at.isoformat() if r.created_at else None,
            "decided_at": r.decided_at.isoformat() if r.decided_at else None}


@router.get("/requests/mine")
def my_requests(user: User = Depends(require_user), db: Session = Depends(get_db)):
    rows = db.scalars(select(AccessRequest).where(AccessRequest.user_id == user.id)
                      .options(selectinload(AccessRequest.asset), selectinload(AccessRequest.user))
                      .order_by(AccessRequest.id.desc()))
    return [request_json(r, db) for r in rows]


@router.get("/requests/pending")
def pending_requests(status: str = "pending", db: Session = Depends(get_db), user: User = Depends(require_steward)):
    """Requests this steward may decide: items of their community (admin: unclaimed items)."""
    stmt = select(AccessRequest).join(Asset).options(selectinload(AccessRequest.asset),
                                                     selectinload(AccessRequest.user))
    if user.role == "steward":
        stmt = stmt.where(Asset.community_id == user.community_id)
    else:
        stmt = stmt.where(Asset.community_id.is_(None))
    if status != "all":
        stmt = stmt.where(AccessRequest.status == status)
    return [request_json(r, db) for r in db.scalars(stmt.order_by(AccessRequest.id.desc()).limit(200))]


class DecisionBody(BaseModel):
    approve: bool
    note: str = ""


@router.post("/requests/{rid}/decision")
def decide_request(rid: int, body: DecisionBody, db: Session = Depends(get_db),
                   user: User = Depends(require_steward)):
    r = db.scalar(select(AccessRequest).where(AccessRequest.id == rid)
                  .options(selectinload(AccessRequest.asset)))
    if not r:
        raise HTTPException(404, "Request not found")
    if not service.can_manage(user, r.asset.community_id):
        raise HTTPException(403, "Only the custodian community's steward can decide this request")
    if r.status != "pending":
        raise HTTPException(400, "Already decided")
    r.status = "approved" if body.approve else "rejected"
    r.steward_note, r.decided_by = body.note.strip(), user.username
    r.decided_at = datetime.now(timezone.utc)
    service.log(db, user.username, "request:approve" if body.approve else "request:reject",
                r.asset.community_id, r.asset_id, r.status, {"request": r.id, "note": body.note})
    db.commit()
    return {"status": r.status}


# ------------------------------------------------------------------ audit
@router.get("/audit")
def audit(limit: int = 100, event: str = "", db: Session = Depends(get_db), user: User = Depends(require_steward)):
    stmt = select(AuditLog)
    if user.role == "steward":
        stmt = stmt.where(AuditLog.community_id == user.community_id)
    if event:
        stmt = stmt.where(AuditLog.event.like(f"{event}%"))
    rows = db.scalars(stmt.order_by(AuditLog.id.desc()).limit(min(limit, 500))).all()
    titles = {a.id: a.title for a in db.scalars(
        select(Asset).where(Asset.id.in_({r.asset_id for r in rows if r.asset_id})))}
    return [{"id": r.id, "at": r.at.isoformat(), "actor": r.actor, "event": r.event, "decision": r.decision,
             "asset_id": r.asset_id, "asset_title": titles.get(r.asset_id), "detail": jloads(r.detail, r.detail)}
            for r in rows]
