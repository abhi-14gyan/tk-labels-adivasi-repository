from datetime import date

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel
from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session, selectinload

from .. import policy, service
from ..auth import optional_user, require_steward, require_user, subject_for
from ..db import get_db
from ..models import (AccessRequest, Asset, AssetLabel, Community, LabelDefinition, User, jloads)

router = APIRouter(prefix="/api", tags=["assets"])


def _load(db: Session, asset_id: int) -> Asset:
    a = db.scalar(select(Asset).where(Asset.id == asset_id).options(
        selectinload(Asset.labels).selectinload(AssetLabel.label), selectinload(Asset.community)))
    if not a:
        raise HTTPException(404, "Asset not found")
    return a


@router.get("/assets")
def list_assets(
    q: str = "", type: str = "", community: str = "", state: str = "", label: str = "",
    media: str = "", sort: str = "title", page: int = Query(1, ge=1), page_size: int = Query(24, ge=1, le=100),
    purpose: str = "research", db: Session = Depends(get_db), user: User | None = Depends(optional_user),
):
    stmt = select(Asset)
    if q.strip():
        for term in q.strip().split()[:6]:
            like = f"%{term}%"
            stmt = stmt.where(or_(Asset.title.ilike(like), Asset.keywords.ilike(like),
                                  Asset.description.ilike(like), Asset.creators.ilike(like),
                                  Asset.state.ilike(like)))
    if type:
        stmt = stmt.where(Asset.asset_type == type)
    if media:
        stmt = stmt.where(Asset.media_type == media)
    if state:
        stmt = stmt.where(Asset.state == state)
    if community == "unassigned":
        stmt = stmt.where(Asset.community_id.is_(None))
    elif community:
        stmt = stmt.where(Asset.community_id == int(community))
    if label:
        stmt = stmt.where(Asset.id.in_(
            select(AssetLabel.asset_id).join(LabelDefinition).where(LabelDefinition.code == label)))
    total = db.scalar(select(func.count()).select_from(stmt.subquery()))
    order = {"title": Asset.title.asc(), "newest": Asset.year.desc().nulls_last(),
             "oldest": Asset.year.asc().nulls_last()}.get(sort, Asset.title.asc())
    rows = db.scalars(stmt.order_by(order, Asset.id).offset((page - 1) * page_size).limit(page_size)
                      .options(selectinload(Asset.labels).selectinload(AssetLabel.label),
                               selectinload(Asset.community))).all()
    items = []
    rules_cache: dict = {}
    s = subject_for(user)
    approved = {}
    if user:
        for r in db.scalars(select(AccessRequest).where(AccessRequest.user_id == user.id,
                                                       AccessRequest.status == "approved")):
            approved.setdefault(r.asset_id, {})[r.action] = True
    for a in rows:
        if a.community_id not in rules_cache:
            rules_cache[a.community_id] = service.rules_for(db, a.community_id)
        access = policy.decide_all(s, service.asset_ctx(a), rules_cache[a.community_id], purpose,
                                   None, approved.get(a.id))
        items.append(service.asset_json(a, access))
    return {"items": items, "total": total, "page": page, "page_size": page_size}


@router.get("/facets")
def facets(db: Session = Depends(get_db)):
    def grp(col, where=None):
        stmt = select(col, func.count()).group_by(col).order_by(func.count().desc())
        if where is not None:
            stmt = stmt.where(where)
        return [{"value": v, "count": c} for v, c in db.execute(stmt) if v not in (None, "")]

    comm_rows = db.execute(
        select(Community.id, Community.name, func.count(Asset.id))
        .join(Asset, Asset.community_id == Community.id).group_by(Community.id)
        .order_by(func.count(Asset.id).desc())).all()
    unassigned = db.scalar(select(func.count()).where(Asset.community_id.is_(None)))
    labels = db.execute(
        select(LabelDefinition.code, LabelDefinition.name, LabelDefinition.category, func.count(AssetLabel.id))
        .join(AssetLabel, AssetLabel.label_id == LabelDefinition.id, isouter=True)
        .group_by(LabelDefinition.id).order_by(LabelDefinition.category, LabelDefinition.name)).all()
    return {
        "types": [{"value": v, "label": service.TYPE_LABELS.get(v, v), "count": c}
                  for v, c in db.execute(select(Asset.asset_type, func.count()).group_by(Asset.asset_type))],
        "states": grp(Asset.state),
        "media": grp(Asset.media_type),
        "communities": [{"id": i, "name": n, "count": c} for i, n, c in comm_rows],
        "unassigned": unassigned,
        "labels": [{"code": c, "name": n, "category": cat, "count": k} for c, n, cat, k in labels],
    }


@router.get("/stats")
def stats(db: Session = Depends(get_db)):
    total = db.scalar(select(func.count()).select_from(Asset))
    assigned = db.scalar(select(func.count()).where(Asset.community_id.is_not(None)))
    return {
        "assets": total, "assigned": assigned, "unassigned": total - assigned,
        "communities": db.scalar(select(func.count()).select_from(Community)),
        "labels_applied": db.scalar(select(func.count()).select_from(AssetLabel)),
        "by_type": {v: c for v, c in db.execute(select(Asset.asset_type, func.count()).group_by(Asset.asset_type))},
    }


@router.get("/assets/{asset_id}")
def asset_detail(asset_id: int, purpose: str = "research", month: int | None = None,
                 db: Session = Depends(get_db), user: User | None = Depends(optional_user)):
    if purpose not in policy.PURPOSES:
        raise HTTPException(400, "Unknown purpose")
    a = _load(db, asset_id)
    today = date(date.today().year, month, 15) if month and 1 <= month <= 12 else None
    access = service.evaluate(db, user, a, purpose, today)
    out = service.asset_json(a, access, detail=True)
    also = [service.community_name(db, i) for i in jloads(a.also_communities, [])]
    out["also_communities"] = also
    out["can_manage"] = service.can_manage(user, a.community_id)
    out["my_requests"] = [
        {"id": r.id, "action": r.action, "status": r.status, "steward_note": r.steward_note}
        for r in db.scalars(select(AccessRequest).where(AccessRequest.asset_id == a.id,
                                                       AccessRequest.user_id == (user.id if user else -1)))
    ]
    return out


class AccessBody(BaseModel):
    action: str
    purpose: str = "research"


@router.post("/assets/{asset_id}/access")
def use_asset(asset_id: int, body: AccessBody, db: Session = Depends(get_db),
              user: User | None = Depends(optional_user)):
    """The only route that returns media locations. Every attempt is written to the audit log."""
    if body.action not in ("view_media", "download", "reuse"):
        raise HTTPException(400, "Unknown action")
    if body.purpose not in policy.PURPOSES:
        raise HTTPException(400, "Unknown purpose")
    a = _load(db, asset_id)
    access = service.evaluate(db, user, a, body.purpose)
    d = access["decisions"][body.action]
    service.log(db, user.username if user else "anonymous", f"access:{body.action}",
                a.community_id, a.id, d["decision"], {"purpose": body.purpose, "reasons": d["reasons"]})
    db.commit()
    if d["decision"] != "allow":
        raise HTTPException(403, {"decision": d["decision"], "reasons": d["reasons"]})
    return {"decision": "allow", "reasons": d["reasons"], "advisories": access["advisories"],
            "source_url": a.source_url, "embed_url": a.embed_url if body.action == "view_media" else None,
            "licence": a.licence, "attribution": f"{a.title} - {a.institution}. Custodian community: "
                                                 f"{a.community.name if a.community else 'not yet claimed'}."}


# ----------------------------------------------------------------- labels on one asset
class LabelBody(BaseModel):
    code: str
    custom_text: str = ""
    months: list[int] | None = None


def _steward_for(a: Asset, user: User) -> None:
    if not service.can_manage(user, a.community_id):
        raise HTTPException(403, "Only the steward of the custodian community can change labels "
                                 "(unclaimed items are managed by the repository admin).")


@router.post("/assets/{asset_id}/labels")
def add_label(asset_id: int, body: LabelBody, db: Session = Depends(get_db),
              user: User = Depends(require_steward)):
    a = _load(db, asset_id)
    _steward_for(a, user)
    lb = db.scalar(select(LabelDefinition).where(LabelDefinition.code == body.code))
    if not lb:
        raise HTTPException(404, "Unknown label")
    existing = next((al for al in a.labels if al.label_id == lb.id), None)
    import json
    params = json.dumps({"months": sorted(set(body.months))}) if body.months else "{}"
    if existing:
        existing.custom_text, existing.params = body.custom_text, params
        existing.source, existing.applied_by = "community", user.username
    else:
        a.labels.append(AssetLabel(label_id=lb.id, community_id=a.community_id, custom_text=body.custom_text,
                                   params=params, source="community", applied_by=user.username))
    service.log(db, user.username, "label:add", a.community_id, a.id, detail={"label": lb.code})
    db.commit()
    return {"ok": True}


@router.delete("/assets/{asset_id}/labels/{code}")
def remove_label(asset_id: int, code: str, db: Session = Depends(get_db), user: User = Depends(require_steward)):
    a = _load(db, asset_id)
    _steward_for(a, user)
    al = next((x for x in a.labels if x.label.code == code), None)
    if not al:
        raise HTTPException(404, "Label not on this asset")
    a.labels.remove(al)
    service.log(db, user.username, "label:remove", a.community_id, a.id, detail={"label": code})
    db.commit()
    return {"ok": True}


@router.post("/assets/{asset_id}/claim")
def claim_asset(asset_id: int, db: Session = Depends(get_db), user: User = Depends(require_steward)):
    """A community steward claims custodianship of an unclaimed item."""
    a = _load(db, asset_id)
    if a.community_id is not None:
        raise HTTPException(400, "Already claimed by a community")
    if user.role != "steward" or not user.community_id:
        raise HTTPException(403, "Only a community steward can claim an item")
    a.community_id = user.community_id
    service.log(db, user.username, "asset:claim", user.community_id, a.id,
                detail={"community": service.community_name(db, user.community_id)})
    db.commit()
    return {"ok": True}


# ----------------------------------------------------------------- access requests
class RequestBody(BaseModel):
    action: str
    purpose: str
    justification: str


@router.post("/assets/{asset_id}/requests")
def create_request(asset_id: int, body: RequestBody, db: Session = Depends(get_db),
                   user: User = Depends(require_user)):
    if body.action not in ("view_media", "download", "reuse") or body.purpose not in policy.PURPOSES:
        raise HTTPException(400, "Invalid action or purpose")
    if len(body.justification.strip()) < 15:
        raise HTTPException(400, "Please explain your intended use (at least a sentence).")
    a = _load(db, asset_id)
    access = service.evaluate(db, user, a, body.purpose)
    d = access["decisions"][body.action]["decision"]
    if d == "allow":
        raise HTTPException(400, "You already have access - no request needed.")
    if d == "deny":
        raise HTTPException(403, "The community's protocols do not allow this to be requested.")
    dup = db.scalar(select(AccessRequest).where(
        AccessRequest.asset_id == a.id, AccessRequest.user_id == user.id,
        AccessRequest.action == body.action, AccessRequest.status == "pending"))
    if dup:
        raise HTTPException(400, "You already have a pending request for this.")
    r = AccessRequest(asset_id=a.id, user_id=user.id, action=body.action, purpose=body.purpose,
                      justification=body.justification.strip())
    db.add(r)
    service.log(db, user.username, "request:create", a.community_id, a.id, "require_approval",
                {"action": body.action, "purpose": body.purpose})
    db.commit()
    return {"id": r.id, "status": r.status}
