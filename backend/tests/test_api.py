"""End-to-end API test on a throw-away COPY of the seeded database.

Skipped when data/tk_repo.db has not been built (run scripts/ingest.py and scripts/seed.py).
"""
import os
import shutil
import tempfile
from pathlib import Path

import pytest

SRC = Path(__file__).resolve().parents[2] / "data" / "tk_repo.db"
pytestmark = pytest.mark.skipif(not SRC.exists(), reason="database not built")


@pytest.fixture(scope="module")
def client():
    tmp = Path(tempfile.mkdtemp()) / "test.db"
    shutil.copy(SRC, tmp)
    os.environ["TK_DB_PATH"] = str(tmp)
    from fastapi.testclient import TestClient

    from app.main import app
    with TestClient(app) as c:
        yield c


def login(client, username):
    r = client.post("/api/auth/login", json={"username": username, "password": "demo123"})
    assert r.status_code == 200, r.text
    return {"Authorization": f"Bearer {r.json()['token']}"}


def gond_id(client):
    return next(c["id"] for c in client.get("/api/communities").json() if c["name"] == "Gond")


def find(client, community, label, extra=""):
    r = client.get(f"/api/assets?community={community}&label={label}&page_size=100{extra}").json()
    assert r["items"], f"no assets with {label}"
    return r["items"]


def test_stats_and_facets(client):
    s = client.get("/api/stats").json()
    assert s["assets"] > 3000 and s["communities"] >= 40
    f = client.get("/api/facets").json()
    assert len(f["labels"]) == 20


def test_login_wrong_password(client):
    assert client.post("/api/auth/login", json={"username": "admin", "password": "x"}).status_code == 401


def test_secret_sacred_differs_by_person(client):
    g = gond_id(client)
    a = find(client, g, "tk-secret-sacred")[0]
    pub = client.get(f"/api/assets/{a['id']}").json()
    assert pub["access"]["decisions"]["view_media"]["decision"] == "deny"
    assert pub["redacted"]  # description / keywords / place withheld
    # media location must not leak
    assert "source_url" not in pub and "embed_url" not in pub
    assert client.post(f"/api/assets/{a['id']}/access", json={"action": "view_media"}).status_code == 403

    elder = login(client, "elder.gond.f")
    d = client.get(f"/api/assets/{a['id']}", headers=elder).json()
    assert d["access"]["decisions"]["view_media"]["decision"] == "allow"
    ok = client.post(f"/api/assets/{a['id']}/access", json={"action": "view_media"}, headers=elder)
    assert ok.status_code == 200 and ok.json()["source_url"].startswith("https://archive.org/details/")

    youth = login(client, "youth.gond")
    assert client.get(f"/api/assets/{a['id']}", headers=youth).json()["access"]["decisions"]["view_media"]["decision"] == "deny"
    res = login(client, "researcher")
    assert client.get(f"/api/assets/{a['id']}", headers=res).json()["access"]["decisions"]["view_media"]["decision"] == "deny"
    admin = login(client, "admin")
    assert client.get(f"/api/assets/{a['id']}", headers=admin).json()["access"]["decisions"]["view_media"]["decision"] == "deny"


def test_request_approval_flow_and_audit(client):
    g = gond_id(client)
    a = find(client, g, "tk-culturally-sensitive")[0]
    res = login(client, "researcher")
    steward = login(client, "steward.gond")
    d = client.get(f"/api/assets/{a['id']}", headers=res).json()
    assert d["access"]["decisions"]["view_media"]["decision"] == "require_approval"

    # too-short justification rejected
    assert client.post(f"/api/assets/{a['id']}/requests", headers=res,
                       json={"action": "view_media", "purpose": "research", "justification": "pls"}).status_code == 400
    r = client.post(f"/api/assets/{a['id']}/requests", headers=res, json={
        "action": "view_media", "purpose": "research",
        "justification": "Studying oral tradition documentation for my thesis."})
    assert r.status_code == 200
    rid = r.json()["id"]
    # duplicate pending request refused
    assert client.post(f"/api/assets/{a['id']}/requests", headers=res, json={
        "action": "view_media", "purpose": "research",
        "justification": "Studying oral tradition documentation again."}).status_code == 400

    # the researcher cannot decide their own request; admin cannot either
    assert client.post(f"/api/requests/{rid}/decision", headers=res, json={"approve": True}).status_code == 403
    assert client.post(f"/api/requests/{rid}/decision", headers=login(client, "admin"), json={"approve": True}).status_code == 403
    # another community's steward cannot
    assert client.post(f"/api/requests/{rid}/decision", headers=login(client, "steward.gaddi"), json={"approve": True}).status_code == 403

    pending = client.get("/api/requests/pending", headers=steward).json()
    assert any(p["id"] == rid for p in pending)
    assert client.post(f"/api/requests/{rid}/decision", headers=steward,
                       json={"approve": True, "note": "Please credit the Gond community."}).status_code == 200

    d2 = client.get(f"/api/assets/{a['id']}", headers=res).json()
    assert d2["access"]["decisions"]["view_media"]["decision"] == "allow"
    assert client.post(f"/api/assets/{a['id']}/access", json={"action": "view_media"}, headers=res).status_code == 200

    events = [e["event"] for e in client.get("/api/audit?limit=50", headers=steward).json()]
    assert "request:create" in events and "request:approve" in events and "access:view_media" in events


def test_steward_rule_changes_decision_and_simulation(client):
    g = gond_id(client)
    steward = login(client, "steward.gond")
    a = next(x for x in find(client, g, "tk-attribution") if x["view_media"] == "allow")
    res = login(client, "researcher")
    before = client.get(f"/api/assets/{a['id']}", headers=res).json()["access"]["decisions"]["view_media"]["decision"]
    assert before == "allow"
    rule = client.post(f"/api/communities/{g}/rules", headers=steward, json={
        "name": "Test: researchers need approval to view", "scope_type": "asset", "scope_value": str(a["id"]),
        "actions": ["view_media"], "effect": "require_approval", "conditions": {"roles": ["researcher"]},
        "priority": 20})
    assert rule.status_code == 200
    after = client.get(f"/api/assets/{a['id']}", headers=res).json()["access"]["decisions"]["view_media"]["decision"]
    assert after == "require_approval"
    sim = client.post(f"/api/communities/{g}/simulate", headers=steward,
                      json={"asset_id": a["id"], "username": "researcher"}).json()
    assert sim["access"]["decisions"]["view_media"]["decision"] == after
    # a researcher cannot create rules; another community's steward cannot either
    assert client.post(f"/api/communities/{g}/rules", headers=res, json={
        "name": "hack", "actions": ["view_media"], "effect": "allow"}).status_code == 403
    assert client.post(f"/api/communities/{g}/rules", headers=login(client, "steward.gaddi"), json={
        "name": "hack", "actions": ["view_media"], "effect": "allow"}).status_code == 403
    assert client.delete(f"/api/communities/{g}/rules/{rule.json()['id']}", headers=steward).status_code == 200


def test_label_management_and_claim(client):
    g = gond_id(client)
    steward = login(client, "steward.gond")
    a = find(client, g, "tk-attribution")[0]
    assert client.post(f"/api/assets/{a['id']}/labels", headers=login(client, "researcher"),
                       json={"code": "tk-secret-sacred"}).status_code == 403
    assert client.post(f"/api/assets/{a['id']}/labels", headers=steward,
                       json={"code": "tk-seasonal", "months": [10, 11], "custom_text": "Open after harvest."}).status_code == 200
    d = client.get(f"/api/assets/{a['id']}", headers=steward).json()
    lab = next(label for label in d["labels"] if label["code"] == "tk-seasonal")
    assert lab["custom_text"] == "Open after harvest." and lab["params"]["months"] == [10, 11]
    assert client.delete(f"/api/assets/{a['id']}/labels/tk-seasonal", headers=steward).status_code == 200

    # unclaimed asset: restricted by default, then claimed by a steward
    un = client.get("/api/assets?community=unassigned&page_size=1").json()["items"][0]
    assert un["view_media"] == "deny"
    assert client.post(f"/api/assets/{un['id']}/claim", headers=steward).status_code == 200
    assert client.get(f"/api/assets/{un['id']}").json()["community"]["name"] == "Gond"


def test_bulk_label_requires_a_filter(client):
    g = gond_id(client)
    steward = login(client, "steward.gond")
    assert client.post(f"/api/communities/{g}/bulk-label", headers=steward, json={"code": "tk-outreach"}).status_code == 400
    r = client.post(f"/api/communities/{g}/bulk-label", headers=steward,
                    json={"code": "tk-outreach", "asset_type": "narrative"})
    assert r.status_code == 200
