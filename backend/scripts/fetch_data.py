"""Download real metadata about Indian tribal heritage from the Internet Archive.

Sources (all public, no API key):
  1. Collection `IndiaTribal`  - Ministry of Tribal Affairs / Tribal Research Institute publications
  2. `dni.ncaa.*` items        - IGRMS, IGNCA and other Indian Culture portal field recordings
                                 whose text mentions tribal / adivasi / tribe / named communities

Output: data/raw/indiatribal.json, data/raw/ncaa_tribal.json
Run:    python scripts/fetch_data.py
"""
import json
import sys
import time
from pathlib import Path

import httpx

RAW = Path(__file__).resolve().parents[2] / "data" / "raw"
RAW.mkdir(parents=True, exist_ok=True)

SEARCH = "https://archive.org/advancedsearch.php"
UA = {"User-Agent": "tk-labels-student-project/0.1 (educational research)"}
FIELDS = [
    "identifier", "title", "mediatype", "subject", "creator", "date", "language",
    "description", "licenseurl", "collection", "publisher", "coverage",
]
PAGE = 500

NCAA_QUERY = (
    "identifier:dni.ncaa* AND (tribal OR tribe OR tribes OR adivasi OR indigenous OR "
    "gond OR santhal OR santal OR bhil OR warli OR baiga OR naga OR toda OR gaddi OR munda OR "
    "oraon OR khasi OR bodo OR kurumba OR banjara OR saora OR kondh OR lepcha OR irula OR "
    "mishing OR apatani OR nishi OR garo OR mizo OR kuki OR bhutia OR siddi OR bonda OR "
    "dongria OR korku OR kol OR halba OR muria OR maria)"
)
QUERIES = {
    "indiatribal.json": "collection:IndiaTribal",
    "ncaa_tribal.json": NCAA_QUERY,
}


def fetch_all(client: httpx.Client, query: str) -> list[dict]:
    docs: list[dict] = []
    page = 1
    while True:
        # a stable sort is essential: without it IA's paging returns overlapping pages
        params = [("q", query), ("rows", PAGE), ("page", page), ("output", "json"),
                  ("sort[]", "identifier asc")]
        params += [("fl[]", f) for f in FIELDS]
        for attempt in range(4):
            try:
                r = client.get(SEARCH, params=params, timeout=120)
                r.raise_for_status()
                break
            except Exception as exc:  # noqa: BLE001
                print(f"  retry {attempt + 1} after error: {exc}", file=sys.stderr)
                time.sleep(3 * (attempt + 1))
        else:
            raise RuntimeError("Internet Archive unreachable")
        resp = r.json()["response"]
        batch = resp["docs"]
        docs.extend(batch)
        print(f"  page {page}: +{len(batch)} (total {len(docs)} of {resp['numFound']})")
        if len(docs) >= resp["numFound"] or not batch:
            return docs
        page += 1
        time.sleep(2)


def main() -> None:
    with httpx.Client(headers=UA, follow_redirects=True) as client:
        for fname, query in QUERIES.items():
            print(f"Fetching {fname}")
            docs = fetch_all(client, query)
            (RAW / fname).write_text(json.dumps(docs, ensure_ascii=False), encoding="utf-8")
            print(f"  saved {len(docs)} records -> {RAW / fname}")


if __name__ == "__main__":
    main()
