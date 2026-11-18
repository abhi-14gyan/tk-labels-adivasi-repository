"""Access decision engine.

Pure functions only (no database access) so the rules can be unit-tested and read in
one place. The API layer builds the small context objects below from ORM rows.

How a decision is made for one action (view_metadata / view_media / download / reuse):

1. Baseline - what the repository does with an asset that has no labels:
   * asset belongs to a community  -> open (reuse for commercial purpose needs approval)
   * asset has no community (unclaimed) -> media actions need approval, anonymous visitors denied
2. Label protocols - every TK Label on the asset contributes an effect. The most
   restrictive effect among labels wins (deny > require_approval > allow).
3. Community rules - rules written by the owning community's steward.
   * any matching `deny` rule wins outright (deny overrides allow);
   * otherwise the highest-priority matching `allow` / `require_approval` rule *replaces*
     the label/baseline result (the community can relax or tighten its own defaults).
4. The steward of the owning community is always allowed (unless a deny rule names them).
   The repository `admin` has NO override over community-governed assets.
5. An approved access request turns `require_approval` into `allow` for that user/action.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date

ACTIONS = ("view_metadata", "view_media", "download", "reuse")
MEDIA_ACTIONS = ("view_media", "download", "reuse")
PURPOSES = ("research", "education", "community", "commercial")
RANK = {"allow": 0, "require_approval": 1, "deny": 2}
SENSITIVE_LABELS = {
    "tk-secret-sacred", "tk-women-restricted", "tk-men-restricted",
    "tk-community-use-only", "tk-culturally-sensitive",
}
DEFAULT_SEASON = [6, 7, 8, 9]  # shown as a demo default (monsoon months)
MONTH_NAMES = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"]


@dataclass
class Subject:
    role: str = "anonymous"  # anonymous | researcher | member | steward | admin
    user_id: int | None = None
    community_id: int | None = None
    gender: str | None = None
    initiated: bool = False


@dataclass
class LabelCtx:
    code: str
    name: str = ""
    params: dict = field(default_factory=dict)
    custom_text: str = ""


@dataclass
class RuleCtx:
    id: int
    name: str
    scope_type: str = "all"
    scope_value: str = ""
    actions: list[str] = field(default_factory=lambda: list(MEDIA_ACTIONS))
    effect: str = "deny"
    conditions: dict = field(default_factory=dict)
    priority: int = 10
    active: bool = True
    # A rule may only tighten TK Label protocols unless the steward opts in to relaxing them.
    override_labels: bool = False


@dataclass
class AssetCtx:
    id: int
    community_id: int | None
    asset_type: str
    keywords: list[str] = field(default_factory=list)
    labels: list[LabelCtx] = field(default_factory=list)
    also_communities: list[int] = field(default_factory=list)


@dataclass
class Effect:
    effect: str
    reason: str
    source: str  # baseline | label:<code> | rule:<id>


def _is_member(s: Subject, a: AssetCtx) -> bool:
    ids = ([a.community_id] if a.community_id else []) + list(a.also_communities)
    return s.role in ("member", "steward") and s.community_id in ids and s.community_id is not None


def _is_owner_steward(s: Subject, a: AssetCtx) -> bool:
    return s.role == "steward" and a.community_id is not None and s.community_id == a.community_id


def _season_months(label: LabelCtx) -> list[int]:
    months = label.params.get("months") if label.params else None
    return [int(m) for m in months] if months else DEFAULT_SEASON


def _fmt_months(months: list[int]) -> str:
    return ", ".join(MONTH_NAMES[m - 1] for m in sorted(months))


# --------------------------------------------------------------------------- labels
def label_effects(label: LabelCtx, action: str, s: Subject, a: AssetCtx, purpose: str,
                  today: date) -> list[Effect]:
    """Effect(s) a single TK Label has on `action` for this requester."""
    c = label.code
    src = f"label:{c}"
    name = label.name or c
    member = _is_member(s, a)
    out: list[Effect] = []
    media = action in MEDIA_ACTIONS

    if c == "tk-secret-sacred" and media:
        if member and s.initiated:
            out.append(Effect("allow", f"{name}: you are an initiated member of this community.", src))
        else:
            out.append(Effect("deny", f"{name}: secret/sacred knowledge is available only to "
                                      "initiated members of the custodian community.", src))
    elif c == "tk-women-restricted" and media:
        if member and s.gender == "female" and s.initiated:
            out.append(Effect("allow", f"{name}: you are an initiated woman of this community.", src))
        else:
            out.append(Effect("deny", f"{name}: restricted by customary law to authorised "
                                      "(initiated) women of the community.", src))
    elif c == "tk-men-restricted" and media:
        if member and s.gender == "male" and s.initiated:
            out.append(Effect("allow", f"{name}: you are an initiated man of this community.", src))
        else:
            out.append(Effect("deny", f"{name}: restricted by customary law to authorised "
                                      "(initiated) men of the community.", src))
    elif c == "tk-community-use-only" and media:
        if member:
            out.append(Effect("allow", f"{name}: you are a member of the custodian community.", src))
        else:
            out.append(Effect("deny", f"{name}: this material is not circulated beyond the community.", src))
    elif c == "tk-culturally-sensitive" and media:
        if member:
            out.append(Effect("allow", f"{name}: community member.", src))
        elif action == "reuse":
            out.append(Effect("deny", f"{name}: re-use by outsiders is not permitted.", src))
        else:
            out.append(Effect("require_approval", f"{name}: outsiders need the community's approval first.", src))
    elif c == "tk-seasonal" and media:
        months = _season_months(label)
        if today.month in months or member:
            out.append(Effect("allow", f"{name}: open this season ({_fmt_months(months)}).", src))
        else:
            out.append(Effect("deny", f"{name}: only open in {_fmt_months(months)}; "
                                      f"today is {MONTH_NAMES[today.month - 1]}.", src))
    elif c == "tk-non-commercial" and action in ("download", "reuse"):
        if purpose == "commercial":
            out.append(Effect("deny", f"{name}: commercial use is not permitted.", src))
    elif c == "tk-outreach" and action in ("download", "reuse"):
        if purpose not in ("education", "community") and not member:
            out.append(Effect("require_approval", f"{name}: only educational outreach use is welcomed; "
                                                  "explain how you will use it.", src))
    elif c == "tk-open-to-collaboration" and action == "reuse" and not member:
        out.append(Effect("require_approval", f"{name}: contact the community to set up a collaboration.", src))
    elif c == "tk-clan" and action == "reuse" and not member:
        out.append(Effect("require_approval", f"{name}: clan conditions for circulation apply; ask the community.", src))
    elif c == "tk-family" and action == "reuse" and not member:
        out.append(Effect("require_approval", f"{name}: family conditions for circulation apply; ask the community.", src))
    elif c == "tk-open-to-commercialization" and action == "reuse" and purpose == "commercial":
        out.append(Effect("require_approval", f"{name}: commercial use is welcome with benefit-sharing "
                                              "agreed with the community.", src))
    return out


def label_advisories(labels: list[LabelCtx], s: Subject, a: AssetCtx) -> list[str]:
    """Non-blocking notices the user must still see (the 'notice' half of a TK Label)."""
    notes: list[str] = []
    member = _is_member(s, a)
    for lb in labels:
        n = lb.name or lb.code
        if lb.code == "tk-women-general" and not (member and s.gender == "female"):
            notes.append(f"{n}: traditionally shared among women of the community - please respect this protocol.")
        elif lb.code == "tk-men-general" and not (member and s.gender == "male"):
            notes.append(f"{n}: traditionally shared among men of the community - please respect this protocol.")
        elif lb.code == "tk-attribution":
            notes.append(f"{n}: credit the community custodians whenever you use this material.")
        elif lb.code == "tk-non-verified":
            notes.append(f"{n}: the community has not verified how this record describes the material.")
        elif lb.code == "tk-multiple-communities":
            notes.append(f"{n}: several communities are custodians - respect each one's protocols.")
        elif lb.code == "tk-community-voice":
            notes.append(f"{n}: community members are invited to add their own knowledge to this record.")
        elif lb.code == "tk-verified":
            notes.append(f"{n}: the community is satisfied with how this record is represented.")
    return notes


# --------------------------------------------------------------------------- rules
def rule_matches_asset(r: RuleCtx, a: AssetCtx) -> bool:
    if r.scope_type == "all":
        return True
    v = (r.scope_value or "").strip().lower()
    if r.scope_type == "asset":
        return v == str(a.id)
    if r.scope_type == "label":
        return any(lb.code == v for lb in a.labels)
    if r.scope_type == "asset_type":
        return a.asset_type == v
    if r.scope_type == "keyword":
        return any(v in k.lower() for k in a.keywords)
    return False


def rule_conditions_match(cond: dict, s: Subject, a: AssetCtx, purpose: str, today: date) -> bool:
    """All listed conditions must hold for the rule to apply to this requester."""
    roles = cond.get("roles")
    if roles and s.role not in roles:
        return False
    mem = cond.get("membership", "any")
    if mem == "member" and not _is_member(s, a):
        return False
    if mem == "non_member" and _is_member(s, a):
        return False
    g = cond.get("gender")
    if g and s.gender != g:
        return False
    if cond.get("initiated") is True and not s.initiated:
        return False
    if cond.get("initiated") is False and s.initiated:
        return False
    purposes = cond.get("purposes")
    if purposes and purpose not in purposes:
        return False
    months = cond.get("months")
    if months and today.month not in [int(m) for m in months]:
        return False
    return True


# --------------------------------------------------------------------------- baseline
def baseline(action: str, s: Subject, a: AssetCtx, purpose: str) -> Effect:
    if action == "view_metadata":
        return Effect("allow", "Catalogue records are always visible so communities and users know what exists.", "baseline")
    if a.community_id is None:
        if s.role == "anonymous":
            return Effect("deny", "This item has no community steward yet (awaiting community claim). "
                                  "Log in to request access.", "baseline")
        return Effect("require_approval", "This item has no community steward yet (awaiting community claim), "
                                          "so access needs approval.", "baseline")
    if action == "reuse" and purpose == "commercial":
        return Effect("require_approval", "Commercial re-use of community heritage needs community approval.", "baseline")
    if action in ("download", "reuse") and s.role == "anonymous":
        return Effect("deny", "Log in to download or re-use material.", "baseline")
    return Effect("allow", "No label or rule restricts this item.", "baseline")


# --------------------------------------------------------------------------- decide
def decide(action: str, s: Subject, a: AssetCtx, rules: list[RuleCtx], purpose: str = "research",
           today: date | None = None, approved_actions: set[str] | None = None) -> dict:
    today = today or date.today()
    approved_actions = approved_actions or set()
    reasons: list[str] = []
    matched: list[dict] = []

    # --- steward of the owning community: full authority over its own heritage
    if _is_owner_steward(s, a):
        denies = [r for r in rules if r.active and r.effect == "deny" and action in r.actions
                  and rule_matches_asset(r, a) and rule_conditions_match(r.conditions, s, a, purpose, today)]
        if not denies:
            return _result(action, "allow", ["You are the steward of the owning community."], matched, a)

    # --- baseline + labels
    base = baseline(action, s, a, purpose)
    label_effs: list[Effect] = []
    for lb in a.labels:
        label_effs.extend(label_effects(lb, action, s, a, purpose, today))
    effects = [base] + label_effs
    worst = max(effects, key=lambda e: RANK[e.effect])
    label_worst = max(label_effs, key=lambda e: RANK[e.effect]) if label_effs else None
    current = worst
    contributing = [e for e in effects if RANK[e.effect] == RANK[worst.effect] and e.source != "baseline"] or [worst]
    reasons.extend(e.reason for e in contributing)

    # --- community rules
    cand = [r for r in rules if r.active and action in r.actions and rule_matches_asset(r, a)
            and rule_conditions_match(r.conditions, s, a, purpose, today)]
    cand.sort(key=lambda r: -r.priority)
    deny_rules = [r for r in cand if r.effect == "deny"]
    other_rules = [r for r in cand if r.effect != "deny"]
    if deny_rules:
        r = deny_rules[0]
        current = Effect("deny", f"Community rule '{r.name}' denies this (deny rules always win).", f"rule:{r.id}")
        reasons = [current.reason]
        matched = [{"id": x.id, "name": x.name, "effect": x.effect} for x in deny_rules]
    elif other_rules:
        skipped: list[str] = []
        for r in other_rules:
            relaxes_label = (label_worst is not None and RANK[r.effect] < RANK[label_worst.effect])
            if relaxes_label and not r.override_labels:
                skipped.append(f"Rule '{r.name}' would relax a TK Label protocol, so it was not applied "
                               "(the steward must enable 'override label protocols').")
                continue
            verb = "grants access" if r.effect == "allow" else "requires approval"
            overridden = f" (replaces: {worst.reason})" if relaxes_label else ""
            current = Effect(r.effect, f"Community rule '{r.name}' {verb}.{overridden}", f"rule:{r.id}")
            reasons = [current.reason]
            matched = [{"id": r.id, "name": r.name, "effect": r.effect}]
            break
        else:
            reasons = reasons + skipped

    final = current.effect
    # --- approved request upgrades "require_approval"
    if final == "require_approval" and action in approved_actions:
        final = "allow"
        reasons = ["An access request you made was approved by the community steward."]

    return _result(action, final, reasons, matched, a)


def _result(action: str, decision: str, reasons: list[str], matched: list[dict], a: AssetCtx) -> dict:
    return {"action": action, "decision": decision, "reasons": reasons, "matched_rules": matched}


def decide_all(s: Subject, a: AssetCtx, rules: list[RuleCtx], purpose: str = "research",
               today: date | None = None, approved: dict[str, bool] | None = None) -> dict:
    """Decisions for every action plus advisories and redactions for this requester."""
    approved_actions = {k for k, v in (approved or {}).items() if v}
    decisions = {act: decide(act, s, a, rules, purpose, today, approved_actions) for act in ACTIONS}
    sensitive = [lb.code for lb in a.labels if lb.code in SENSITIVE_LABELS]
    redactions: list[str] = []
    if sensitive and decisions["view_media"]["decision"] != "allow":
        redactions = ["description", "keywords", "place"]
    return {
        "decisions": decisions,
        "advisories": label_advisories(a.labels, s, a),
        "redactions": redactions,
    }
