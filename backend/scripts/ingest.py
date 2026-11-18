"""Normalise the raw Internet Archive metadata and load it into SQLite.

Run (after fetch_data.py):  python scripts/ingest.py
Drops and recreates ALL tables, so run seed.py afterwards.
"""
import html
import json
import re
import sys
from collections import Counter
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.db import Base, SessionLocal, engine  # noqa: E402
from app.models import Asset, Community  # noqa: E402

DATA = Path(__file__).resolve().parents[2] / "data"
RAW = DATA / "raw"

STATES = [
    "Andhra Pradesh", "Arunachal Pradesh", "Assam", "Bihar", "Chhattisgarh", "Goa", "Gujarat",
    "Haryana", "Himachal Pradesh", "Jharkhand", "Karnataka", "Kerala", "Madhya Pradesh",
    "Maharashtra", "Manipur", "Meghalaya", "Mizoram", "Nagaland", "Odisha", "Punjab", "Rajasthan",
    "Sikkim", "Tamil Nadu", "Telangana", "Tripura", "Uttar Pradesh", "Uttarakhand", "West Bengal",
    "Andaman and Nicobar Islands", "Ladakh", "Jammu and Kashmir", "Lakshadweep", "Puducherry",
    "Dadra and Nagar Haveli", "Daman and Diu", "Delhi",
]
STATE_ALIASES = {
    "orissa": "Odisha", "orrisa": "Odisha", "odisa": "Odisha", "uttaranchal": "Uttarakhand",
    "tamilnadu": "Tamil Nadu", "chattisgarh": "Chhattisgarh", "chhatisgarh": "Chhattisgarh",
    "chhatishgarh": "Chhattisgarh", "chhatisgarh.": "Chhattisgarh", "pondicherry": "Puducherry",
    "andaman": "Andaman and Nicobar Islands", "nicobar": "Andaman and Nicobar Islands",
    "nefa": "Arunachal Pradesh", "himachal": "Himachal Pradesh", "m.p.": "Madhya Pradesh",
    "bengal": "West Bengal", "jammu": "Jammu and Kashmir", "kashmir": "Jammu and Kashmir",
    "arunachal": "Arunachal Pradesh", "andhra": "Andhra Pradesh",
}
_STATE_RES = [(re.compile(r"\b" + re.escape(s.lower()) + r"\b"), s) for s in STATES] + [
    (re.compile(r"\b" + re.escape(a) + r"\b"), s) for a, s in STATE_ALIASES.items()
]

# ---- classification vocab
NARRATIVE_RE = re.compile(
    r"folk.?tales?|folklore|stories|story|storytelling|legends?|myths?|mythology|tales\b|katha\b|"
    r"kahani|poem|poetry|epic|narrat|oral literature|children literature|supplementary reader|reader\b",
    re.I)
ARTIFACT_RE = re.compile(
    r"craft|handicraft|painting|rock art|habitat|\bhuts?\b|dwelling|architecture|costume|ornament|jewel|"
    r"textile|weav|pottery|terracotta|dhokra|bamboo|\bcane\b|carving|\bmasks?\b|museum|exhibition|"
    r"\btools?\b|artefact|artifact|tribal arts?|folk art|embroider|\bdye|\btoys?\b|basket|thatch|"
    r"woodwork|metal ?work|bell metal|sculpture|\bart forms?\b|dress\b|attire|mural|house building", re.I)
ORAL_BOOK_RE = re.compile(r"\boral\b|folk songs?|\bsongs?\b|ballad|lore\b", re.I)

LICENCE_NAMES = {
    "http://creativecommons.org/licenses/by-nc/4.0/": "CC BY-NC 4.0",
    "http://creativecommons.org/licenses/by-nc-nd/3.0/": "CC BY-NC-ND 3.0",
    "http://creativecommons.org/licenses/by-nc-sa/4.0/": "CC BY-NC-SA 4.0",
    "http://creativecommons.org/licenses/by/4.0/": "CC BY 4.0",
}
INSTITUTION_FALLBACK = {
    "IGRMS": "Indira Gandhi Rashtriya Manav Sangrahalaya (IGRMS), Bhopal",
    "IGNCA": "Indira Gandhi National Centre for the Arts (IGNCA), New Delhi",
    "CVI": "Indian Culture portal (CVI collection)",
    "RS": "Indian Culture portal (RS collection)",
    "ICCR": "Indian Council for Cultural Relations (ICCR)",
    "CCRT": "Centre for Cultural Resources and Training (CCRT)",
    "SAK": "Sahitya Akademi",
    "SNA": "Sangeet Natak Akademi",
}
# order in which IGRMS-style description blobs list their fields
BLOB_LABELS = [
    "Administrative Source", "Identifier", "Title", "Alternative", "Medium", "ExtentOriginal",
    "Spatial", "Temporal", "Created", "Condition", "Relation", "Rights", "Descriptive Subject",
    "Keywords", "Description", "Creator", "Publisher", "Contributor", "Type", "Language", "Technical",
]


def as_list(v) -> list[str]:
    if v is None:
        return []
    if isinstance(v, str):
        return [v]
    return [str(x) for x in v if x]


def clean(text: str) -> str:
    text = html.unescape(re.sub(r"<[^>]+>", " ", text or ""))
    return re.sub(r"\s+", " ", text).strip()


def parse_blob(text: str) -> dict[str, str]:
    """Split 'Label value Label value ...' text using the known ordered labels."""
    text = clean(text)
    out: dict[str, str] = {}
    pos, found = 0, []
    for lab in BLOB_LABELS:
        m = re.compile(r"(?:^|\s)" + re.escape(lab) + r"(?=\s|$)").search(text, pos)
        if m:
            found.append((lab, m.start(), m.end()))
            pos = m.end()
    for i, (lab, _s, e) in enumerate(found):
        end = found[i + 1][1] if i + 1 < len(found) else len(text)
        out[lab] = text[e:end].strip(" ,;")
    return out


def find_state(*texts: str) -> str:
    for t in texts:
        low = (t or "").lower()
        for rx, state in _STATE_RES:
            if rx.search(low):
                return state
    return ""


def split_keywords(items: list[str], limit: int = 14) -> list[str]:
    out: list[str] = []
    seen = set()
    for it in items:
        for part in re.split(r"[;,]", it):
            p = part.strip(" .")
            if 2 < len(p) <= 60 and p.lower() not in seen:
                seen.add(p.lower())
                out.append(p)
    return out[:limit]


def year_from(rec: dict, created: str = "") -> int | None:
    for src in (rec.get("date") or "", created or ""):
        m = re.search(r"(1[89]\d\d|20[0-2]\d)", str(src))
        if m:
            return int(m.group(1))
    return None


def licence_for(rec: dict, is_gov: bool) -> str:
    url = rec.get("licenseurl")
    if isinstance(url, list):
        url = url[0] if url else None
    if url:
        return LICENCE_NAMES.get(url, url)
    if is_gov:
        return "Government of India publication (Ministry of Tribal Affairs portal); no open licence stated"
    return "Rights held by the originating institution; no open licence stated"


# ---------------------------------------------------------------- normalisers
def norm_indiatribal(rec: dict) -> dict | None:
    title = clean(" ".join(as_list(rec.get("title"))))
    if not title:
        return None
    subjects = as_list(rec.get("subject"))
    desc = clean(" ".join(as_list(rec.get("description"))))
    desc = re.sub(r"This document obtained from the portal of the Government of India Ministry of "
                  r"Tribal Affairs\.? Source URL is \S+", "", desc).strip()
    kws = split_keywords(subjects)
    subj_text = " ".join(subjects)
    if NARRATIVE_RE.search(subj_text) or NARRATIVE_RE.search(title):
        atype = "narrative"
    elif ARTIFACT_RE.search(title):
        atype = "artifact"
    else:
        atype = "research"
    return {
        "source_id": rec["identifier"],
        "source_url": f"https://archive.org/details/{rec['identifier']}",
        "embed_url": None,
        "institution": clean(" ".join(as_list(rec.get("publisher")))) or "Ministry of Tribal Affairs, Government of India (via Tribal Research Institutes)",
        "asset_type": atype, "media_type": "text", "title": title[:500],
        "creators": ", ".join(as_list(rec.get("creator")))[:500],
        "year": year_from(rec), "language": ", ".join(as_list(rec.get("language"))),
        "state": find_state(title, subj_text, desc[:700]), "place": "",
        "keywords": kws, "description": desc[:1600], "extent": "",
        "licence": licence_for(rec, True),
        "_match_text": (title, " ".join(kws), desc[:1600]),
    }


def norm_ncaa(rec: dict) -> dict | None:
    blob = parse_blob(" ".join(as_list(rec.get("description"))))
    title = clean(" ".join(as_list(rec.get("title")))) or blob.get("Title", "")
    if not title:
        return None
    kws = split_keywords([blob.get("Keywords", "")] + as_list(rec.get("subject")))
    subj = blob.get("Descriptive Subject", "") or " ".join(as_list(rec.get("subject")))
    desc = blob.get("Description") or clean(" ".join(as_list(rec.get("description"))))[:600]
    mt = rec.get("mediatype")
    ident = rec["identifier"]
    probe = " ".join([title, subj, " ".join(kws)])
    if mt == "audio":
        atype = "oral_history"
    elif ARTIFACT_RE.search(probe):
        atype = "artifact"
    elif NARRATIVE_RE.search(probe):
        atype = "narrative"
    else:
        atype = "oral_history"
    prefix = ident.split(".")[2].split("_")[0].split("-")[0] if ident.count(".") >= 2 else ""
    inst = clean(" ".join(as_list(rec.get("publisher")))) or INSTITUTION_FALLBACK.get(prefix, "Indian Culture portal")
    spatial = blob.get("Spatial", "")
    state = find_state(spatial, " ".join(kws), title)
    lang = ", ".join(as_list(rec.get("language"))) or blob.get("Language", "")
    return {
        "source_id": ident,
        "source_url": f"https://archive.org/details/{ident}",
        "embed_url": f"https://archive.org/embed/{ident}",
        "institution": inst[:200], "asset_type": atype,
        "media_type": "audio" if mt == "audio" else "video",
        "title": title[:500], "creators": (blob.get("Creator") or "")[:500],
        "year": year_from(rec, blob.get("Created", "")), "language": lang[:200],
        "state": state, "place": spatial[:300], "keywords": kws, "description": desc[:1600],
        "extent": blob.get("ExtentOriginal", "")[:60], "licence": licence_for(rec, False),
        "_match_text": (title, " ".join(kws) + " " + subj, desc),
    }


# ---------------------------------------------------------------- community routing
def compile_communities(comms: list[dict]):
    return [(c, re.compile(c["pattern"], re.I)) for c in comms]


def route(match_text: tuple[str, str, str], compiled) -> tuple[str | None, list[str]]:
    title, strong, desc = match_text
    scores: dict[str, int] = {}
    for c, rx in compiled:
        s = 3 * len(rx.findall(title)) + 2 * len(rx.findall(strong)) + len(rx.findall(desc))
        if s:
            scores[c["slug"]] = s
    strong_hits = {k: v for k, v in scores.items() if v >= 2}
    if not strong_hits:
        return None, []
    if len(strong_hits) >= 4:  # a general survey of many tribes: leave for the community claim process
        return None, []
    ranked = sorted(strong_hits.items(), key=lambda kv: -kv[1])
    best_slug, best = ranked[0]
    others = [slug for slug, sc in ranked[1:3] if sc >= max(2, best * 0.5)]
    return best_slug, others


def main() -> None:
    comms = json.loads((DATA / "communities.json").read_text(encoding="utf-8"))
    compiled = compile_communities(comms)
    records: list[dict] = []
    seen: set[str] = set()
    for fname, fn in (("indiatribal.json", norm_indiatribal), ("ncaa_tribal.json", norm_ncaa)):
        path = RAW / fname
        if not path.exists():
            sys.exit(f"Missing {path}. Run scripts/fetch_data.py first.")
        for rec in json.loads(path.read_text(encoding="utf-8")):
            if rec["identifier"] in seen:
                continue
            seen.add(rec["identifier"])
            n = fn(rec)
            if n:
                records.append(n)

    Base.metadata.drop_all(engine)
    Base.metadata.create_all(engine)
    with SessionLocal() as db:
        slug_to_id: dict[str, int] = {}
        for c in comms:
            row = Community(
                slug=c["slug"], name=c["name"], states=", ".join(c["states"]), pvtg=c["pvtg"],
                match_regex=c["pattern"],
                description=(f"{c['name']} is a Scheduled Tribe community of {', '.join(c['states'])}."
                             + (" Recognised as a Particularly Vulnerable Tribal Group (PVTG)." if c["pvtg"] else ""))
            )
            db.add(row)
            db.flush()
            slug_to_id[c["slug"]] = row.id
        stats = Counter()
        for n in records:
            best, others = route(n.pop("_match_text"), compiled)
            n["keywords"] = json.dumps(n["keywords"], ensure_ascii=False)
            n["community_id"] = slug_to_id.get(best) if best else None
            n["also_communities"] = json.dumps([slug_to_id[o] for o in others])
            db.add(Asset(**n))
            stats[(n["asset_type"], "assigned" if best else "unassigned")] += 1
        db.commit()

    total = len(records)
    print(f"Loaded {total} assets into {engine.url.database}")
    by_type = Counter(t for (t, _), v in stats.items() for _ in range(v))
    print("By type:", dict(by_type))
    assigned = sum(v for (_, k), v in stats.items() if k == "assigned")
    print(f"Routed to a community: {assigned} ({assigned * 100 // total}%); unassigned: {total - assigned}")


if __name__ == "__main__":
    main()
