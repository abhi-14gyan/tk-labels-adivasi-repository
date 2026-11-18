# Adivasi Heritage Repository - a digital archive with Traditional Knowledge (TK) Labels

A repository for Indian tribal (Adivasi) heritage where **communities define granular, culturally safe access rules**
for narratives, oral histories and material-culture records, using Local Contexts-style TK Labels.

Stack: **React (Vite + TypeScript)** · **FastAPI** · **SQLite**

## What it does
- **20 TK Labels** (provenance, protocol, permission) from the Local Contexts taxonomy, each with a behaviour:
  e.g. *Secret/Sacred* limits media to initiated community members; *Women Restricted* to initiated women of the
  community; *Seasonal* opens only in the community's months; *Non-Commercial* blocks commercial purposes.
- **Community rules** written by a steward in a form-based rule builder: who (role, membership, gender, initiation),
  for what purpose, in which months, on which records (all / a kind / a label / a keyword / one record), for which
  action (see record, open media, download, re-use) → allow / ask first / deny. Deny always wins. Rules can tighten
  Labels freely; *relaxing* a Label needs an explicit override switch.
- **Explainable decisions**: every record page says why you can or can't do each action.
- **Request workflow**: "ask first" decisions become requests the community steward approves or declines.
- **Community authority**: the repository admin has *no* override on community-governed records. Unclaimed records
  are restricted until a community steward claims them.
- **Redaction**: description, keywords and place are withheld when sensitive Labels block access.
- **Audit trail** of every access attempt, label/rule change and request decision; **"Test as…"** simulator for stewards.
- Media links are returned only by an audited endpoint and only when the decision is *allow*.

## The data (real)
Catalogue metadata (3,322 records) from the **Internet Archive**, fetched by `backend/scripts/fetch_data.py`:

| Source | Records | Used as |
|---|---|---|
| Collection `IndiaTribal` - Ministry of Tribal Affairs portal / Tribal Research Institute publications | 1,854 | narratives, research & documentation, some artifact studies |
| `dni.ncaa.*` - IGRMS (Bhopal), IGNCA and other Indian Culture portal field recordings that mention tribal communities | 1,468 | oral histories & performance (audio/video), material-culture documentation |

Licences: IGRMS/IGNCA items are mostly CC BY-NC 4.0 (shown per record); the Ministry publications state no open licence.
Only metadata and links are stored; no media is copied.

## What is real and what is a demonstration
- **Real:** titles, descriptions, places, languages, dates, institutions, licences, source links.
- **Demonstration only:** the sources contain *no* information about what any community wants. These are illustrative:
  which community a record is routed to (keyword matching, ~30% of records matched; the rest are "awaiting community claim"),
  every Label marked *demo seed*, every rule, and every person (fictional personas). The community register
  (`data/communities.json`) is a curated seed list - verify against the Ministry of Tribal Affairs' ST lists.
- The original files remain publicly hosted on archive.org. The prototype hides the link unless allowed; a real
  deployment must host the media itself.
- Badge graphics are our own, **not** the official Local Contexts icons. Get official Labels from the Local Contexts Hub.
- There is no large open photographed catalogue of Indian tribal physical objects, so "artifacts" are documented
  material-culture records (crafts, rock art, habitat, textiles).

## Run it
Windows, Python 3.11+, Node 20+.

```powershell
# 1. backend
cd backend
python -m venv .venv
.\.venv\Scripts\python -m pip install -r requirements.txt
.\.venv\Scripts\python scripts\fetch_data.py     # ~1 min, downloads metadata (skip if data\raw exists)
.\.venv\Scripts\python scripts\ingest.py         # builds data\tk_repo.db (resets it)
.\.venv\Scripts\python scripts\seed.py           # labels, demo personas, illustrative labels/rules
.\.venv\Scripts\python -m uvicorn app.main:app --port 8000

# 2. frontend (second terminal)
cd frontend
npm install
npm run dev                                       # http://localhost:5173
```

Demo password for every persona: `demo123` (one-click buttons on the Log in page).

## Demo script (5 minutes)
1. **Browse** → filter *Community: Gond* and *TK Label: TK Secret / Sacred*; open a record as a public visitor: media is
   "Not permitted", details are withheld, reasons are listed.
2. Log in as `researcher`, `youth.gond` (not initiated), `elder.gond.f` (initiated), `steward.gond`: the same record
   gives different answers; the elder can open it.
3. Open a *Culturally Sensitive* Gond record as `researcher` → "Needs approval" → send a request → log in as
   `steward.gond` → **Steward desk → Requests** → approve → the researcher can now open it.
4. **Steward desk → Rules**: create a rule and watch the live English preview; **Test as…** checks the result for any persona and month
   (try a *Seasonal* record in June vs November).
5. **Audit** shows every step. The administrator (`admin`) cannot override the community.

## Tests
```powershell
cd backend; .\.venv\Scripts\python -m pytest tests     # 33 tests: policy engine + end-to-end API on a DB copy
cd frontend; npm run build                              # type-check + production build
```

## Layout
```
backend/app/policy.py       access decision engine (pure functions - read this first)
backend/app/routers/        assets/labels/requests, communities/rules/audit/auth
backend/scripts/            fetch_data.py → ingest.py → seed.py
data/tk_labels.json         label taxonomy      data/communities.json  community register
frontend/src/pages/         Browse, AssetDetail, Dashboard (steward), Communities, Login, About, Audit
```

## Credits
Catalogue data: Internet Archive collections `IndiaTribal` (Ministry of Tribal Affairs, Government of India) and
`dni.ncaa.*` (IGRMS, IGNCA, Indian Culture portal). TK Label taxonomy: [Local Contexts](https://localcontexts.org).

## Deployment (free tiers)
- **Frontend:** Vercel project `adivasi-heritage-repository` (`frontend/vercel.json` forwards `/api/*` to the backend, so the browser stays on one origin).
- **Backend:** Render web service `tk-labels-api` (`render.yaml`); the build runs `ingest.py` + `seed.py` to create the database from `data/raw`.
- Render's free tier sleeps after ~15 min idle (first request takes 30-60 s) and **resets to the demo data** on every wake or redeploy, because SQLite lives on its ephemeral disk.
