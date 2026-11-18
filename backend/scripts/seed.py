"""Seed TK Labels, demo users, ILLUSTRATIVE label assignments and demo community rules.

IMPORTANT: the source datasets contain no TK Label or consent information. Everything
this script creates (labels on assets, rules, users) is demo data so the access model can
be demonstrated. Seeded labels are tagged source='demo-seed' and shown as such in the UI.

Run after ingest.py:  python scripts/seed.py
"""
import json
import re
import sys
import zlib
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from sqlalchemy import select  # noqa: E402

from app.auth import hash_password  # noqa: E402
from app.db import SessionLocal  # noqa: E402
from app.models import (AccessRule, Asset, AssetLabel, Community,  # noqa: E402
                        LabelDefinition, User)

DATA = Path(__file__).resolve().parents[2] / "data"
DEMO_PASSWORD = "demo123"

R = lambda p: re.compile(p, re.I)  # noqa: E731
SECRET_RE = R(r"sacred grove|initiation|shaman|funeral|death rite|\bsecret|ancestor worship|witch|spirit")
SENSITIVE_RE = R(r"ritual|puja|worship|ceremon|deity|devta|bhopa|healing|medicine|herbal|offering|sacrifice|possession")
WOMEN_RESTR_RE = R(r"childbirth|pregnan|menstru|girl.?s? initiation|puberty")
WOMEN_GEN_RE = R(r"\bwomen\b|\bwoman\b|mahila|\bbride|wedding|marriage|midwi|\bgirls?\b")
MEN_RESTR_RE = R(r"morung|men'?s house|hunting rite|warrior initiation")
MEN_GEN_RE = R(r"\bhunting\b|warrior")
SEASON_MAP = [
    (R(r"sarhul|spring|vasant|holi\b"), [3, 4, 5]),
    (R(r"karma\b|monsoon|sowing|rain"), [6, 7, 8, 9]),
    (R(r"harvest|nuakhai|sohrai|bihu|pongal|makar|hornbill|sangken"), [10, 11, 12, 1]),
]


def h(source_id: str) -> int:
    return zlib.crc32(source_id.encode())


def main() -> None:
    with SessionLocal() as db:
        if db.scalar(select(LabelDefinition).limit(1)):
            sys.exit("Already seeded. Run scripts/ingest.py first (it resets the database).")

        # ---- label taxonomy
        labels = {}
        for lb in json.loads((DATA / "tk_labels.json").read_text(encoding="utf-8")):
            row = LabelDefinition(**lb)
            db.add(row)
            db.flush()
            labels[lb["code"]] = row.id

        # ---- top communities by asset count get stewards and members
        comms = db.execute(
            select(Community, Asset.community_id).join(Asset, Asset.community_id == Community.id)
        ).all()
        counts: dict[int, int] = {}
        for _c, cid in comms:
            counts[cid] = counts.get(cid, 0) + 1
        top = sorted(counts, key=lambda k: -counts[k])[:6]
        by_id = {c.id: c for c in db.scalars(select(Community))}

        def mk(username, name, role, cid=None, gender=None, initiated=False, blurb=""):
            u = User(username=username, display_name=name, role=role, community_id=cid, gender=gender,
                     initiated=initiated, blurb=blurb, password_hash=hash_password(DEMO_PASSWORD))
            db.add(u)

        mk("admin", "Repository Administrator", "admin",
           blurb="Runs the repository. Has NO override over community-governed material.")
        mk("researcher", "Dr. Anita Rao (researcher)", "researcher", gender="female",
           blurb="Outside academic. Must respect community protocols.")
        for i, cid in enumerate(top):
            c = by_id[cid]
            mk(f"steward.{c.slug}", f"{c.name} steward (demo)", "steward", cid,
               gender="female" if i % 2 == 0 else "male", initiated=True,
               blurb=f"Decides access rules and labels for {c.name} heritage.")
        for cid in top[:2]:
            c = by_id[cid]
            mk(f"elder.{c.slug}.f", f"{c.name} elder - woman (demo)", "member", cid, "female", True,
               "Initiated woman of the community.")
            mk(f"elder.{c.slug}.m", f"{c.name} elder - man (demo)", "member", cid, "male", True,
               "Initiated man of the community.")
            mk(f"youth.{c.slug}", f"{c.name} youth (demo)", "member", cid, "male", False,
               "Community member, not yet initiated.")
        db.flush()

        # ---- illustrative labels (clearly marked as demo seed)
        n_labels = 0

        def add(asset, code, text="", params=None):
            nonlocal n_labels
            if any(al.label_id == labels[code] for al in asset.labels):
                return
            asset.labels.append(AssetLabel(
                label_id=labels[code], community_id=asset.community_id, custom_text=text,
                params=json.dumps(params or {}), source="demo-seed", applied_by="seed"))
            n_labels += 1

        for a in db.scalars(select(Asset).where(Asset.community_id.is_not(None))):
            blob = " ".join([a.title, a.keywords, a.description])
            hv = h(a.source_id)
            add(a, "tk-attribution")
            add(a, "tk-verified" if hv % 20 == 0 else "tk-non-verified")
            if a.also_communities not in ("[]", ""):
                add(a, "tk-multiple-communities")
            if "CC BY-NC" in a.licence:
                add(a, "tk-non-commercial")
            # Protocol labels are demonstrated on oral, narrative and artifact records only;
            # published research reports are not where secret/sacred knowledge lives.
            if a.asset_type != "research":
                if SECRET_RE.search(blob):
                    add(a, "tk-secret-sacred")
                elif SENSITIVE_RE.search(blob):
                    add(a, "tk-culturally-sensitive")
                if WOMEN_RESTR_RE.search(blob):
                    add(a, "tk-women-restricted")
                elif WOMEN_GEN_RE.search(blob):
                    add(a, "tk-women-general")
                if MEN_RESTR_RE.search(blob):
                    add(a, "tk-men-restricted")
                elif MEN_GEN_RE.search(blob):
                    add(a, "tk-men-general")
                for rx, months in SEASON_MAP:
                    if rx.search(blob):
                        add(a, "tk-seasonal", params={"months": months})
                        break
            if a.asset_type == "oral_history" and hv % 10 == 0:
                add(a, "tk-community-use-only")
            if a.asset_type == "narrative" and hv % 2 == 0:
                add(a, "tk-community-voice")
            if a.asset_type == "narrative" and hv % 5 == 1:
                add(a, "tk-outreach")
            if a.asset_type in ("artifact", "research") and hv % 12 == 3:
                add(a, "tk-open-to-collaboration")

        # ---- demo community rules for the top communities
        n_rules = 0
        for cid in top:
            db.add(AccessRule(
                community_id=cid, name="Researchers need approval to download recordings",
                scope_type="asset_type", scope_value="oral_history", actions="download",
                effect="require_approval", conditions=json.dumps({"roles": ["researcher"]}),
                priority=10, note="Recordings contain living voices; we want to know who holds copies.",
                created_by="seed"))
            db.add(AccessRule(
                community_id=cid, name="No commercial use without a benefit-sharing agreement",
                scope_type="all", actions="download,reuse", effect="deny",
                conditions=json.dumps({"purposes": ["commercial"], "membership": "non_member"}),
                priority=50, note="Commercial users must first sign an agreement with the community.",
                created_by="seed"))
            n_rules += 2
        db.commit()
        print(f"Seeded {len(labels)} label definitions, {db.query(User).count()} users, "
              f"{n_labels} illustrative asset labels, {n_rules} demo rules.")
        print("Stewards/members for:", ", ".join(by_id[c].name for c in top))
        print(f"Demo password for all users: {DEMO_PASSWORD}")


if __name__ == "__main__":
    main()
