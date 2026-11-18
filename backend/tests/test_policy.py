from datetime import date

from app.policy import (AssetCtx, LabelCtx, RuleCtx, Subject, decide, decide_all)

JUNE = date(2026, 6, 15)
DEC = date(2026, 12, 15)

PUBLIC = Subject()
RESEARCHER = Subject(role="researcher", user_id=1)
MEMBER_M = Subject(role="member", user_id=2, community_id=7, gender="male", initiated=False)
ELDER_F = Subject(role="member", user_id=3, community_id=7, gender="female", initiated=True)
ELDER_M = Subject(role="member", user_id=4, community_id=7, gender="male", initiated=True)
STEWARD = Subject(role="steward", user_id=5, community_id=7, gender="female", initiated=True)
OTHER_STEWARD = Subject(role="steward", user_id=6, community_id=9)
ADMIN = Subject(role="admin", user_id=8)


def asset(*codes, community=7, **kw):
    return AssetCtx(id=100, community_id=community, asset_type=kw.get("asset_type", "oral_history"),
                    keywords=kw.get("keywords", []), labels=[LabelCtx(c, c) for c in codes])


def d(action, s, a, rules=(), purpose="research", today=JUNE, approved=()):
    return decide(action, s, a, list(rules), purpose, today, set(approved))["decision"]


def test_unlabelled_community_asset_is_open_but_download_needs_login():
    a = asset()
    assert d("view_media", PUBLIC, a) == "allow"
    assert d("download", PUBLIC, a) == "deny"
    assert d("download", RESEARCHER, a) == "allow"


def test_commercial_reuse_of_unlabelled_asset_needs_approval():
    assert d("reuse", RESEARCHER, asset(), purpose="commercial") == "require_approval"


def test_metadata_always_visible():
    a = asset("tk-secret-sacred")
    assert d("view_metadata", PUBLIC, a) == "allow"


def test_secret_sacred_blocks_public_researcher_and_uninitiated():
    a = asset("tk-secret-sacred")
    for s in (PUBLIC, RESEARCHER, MEMBER_M):
        assert d("view_media", s, a) == "deny"
        assert d("download", s, a) == "deny"


def test_secret_sacred_allows_initiated_member_and_steward():
    a = asset("tk-secret-sacred")
    assert d("view_media", ELDER_F, a) == "allow"
    assert d("view_media", STEWARD, a) == "allow"


def test_admin_has_no_override_on_community_assets():
    assert d("view_media", ADMIN, asset("tk-secret-sacred")) == "deny"


def test_other_communitys_steward_is_an_outsider():
    assert d("view_media", OTHER_STEWARD, asset("tk-community-use-only")) == "deny"


def test_women_restricted_only_initiated_women_of_the_community():
    a = asset("tk-women-restricted")
    assert d("view_media", ELDER_F, a) == "allow"
    assert d("view_media", ELDER_M, a) == "deny"
    assert d("view_media", RESEARCHER, a) == "deny"
    # a woman who is not a member of the community is also an outsider
    outsider_f = Subject(role="researcher", user_id=11, gender="female", initiated=True)
    assert d("view_media", outsider_f, a) == "deny"


def test_men_restricted_mirror():
    a = asset("tk-men-restricted")
    assert d("view_media", ELDER_M, a) == "allow"
    assert d("view_media", ELDER_F, a) == "deny"


def test_seasonal_blocks_outsiders_outside_window_but_not_members():
    a = asset("tk-seasonal")
    assert d("view_media", RESEARCHER, a, today=JUNE) == "allow"
    assert d("view_media", RESEARCHER, a, today=DEC) == "deny"
    assert d("view_media", MEMBER_M, a, today=DEC) == "allow"


def test_seasonal_custom_months_from_label_params():
    a = AssetCtx(id=1, community_id=7, asset_type="oral_history",
                 labels=[LabelCtx("tk-seasonal", "TK Seasonal", {"months": [12, 1, 2]})])
    assert d("view_media", RESEARCHER, a, today=DEC) == "allow"
    assert d("view_media", RESEARCHER, a, today=JUNE) == "deny"


def test_non_commercial_blocks_commercial_but_not_research():
    a = asset("tk-non-commercial")
    assert d("download", RESEARCHER, a, purpose="research") == "allow"
    assert d("download", RESEARCHER, a, purpose="commercial") == "deny"


def test_culturally_sensitive_outsiders_need_approval_and_reuse_denied():
    a = asset("tk-culturally-sensitive")
    assert d("view_media", RESEARCHER, a) == "require_approval"
    assert d("reuse", RESEARCHER, a) == "deny"
    assert d("view_media", MEMBER_M, a) == "allow"


def test_approved_request_upgrades_require_approval_only():
    a = asset("tk-culturally-sensitive")
    assert d("view_media", RESEARCHER, a, approved={"view_media"}) == "allow"
    # an approval can never lift a hard deny
    assert d("reuse", RESEARCHER, a, approved={"reuse"}) == "deny"
    assert d("view_media", RESEARCHER, asset("tk-secret-sacred"), approved={"view_media"}) == "deny"


def test_most_restrictive_label_wins():
    a = asset("tk-non-commercial", "tk-secret-sacred")
    assert d("download", RESEARCHER, a) == "deny"


def test_deny_rule_overrides_everything_including_allow_rules():
    deny = RuleCtx(1, "No outsiders", effect="deny", conditions={"membership": "non_member"}, priority=1)
    allow = RuleCtx(2, "Researchers ok", effect="allow", conditions={"roles": ["researcher"]}, priority=99)
    assert d("view_media", RESEARCHER, asset(), [deny, allow]) == "deny"
    assert d("view_media", MEMBER_M, asset(), [deny, allow]) == "allow"


def test_steward_allow_rule_overrides_label_default():
    a = asset("tk-secret-sacred")
    rule = RuleCtx(3, "Elders may share with doctoral researchers",
                   effect="require_approval", actions=["view_media"],
                   conditions={"roles": ["researcher"], "purposes": ["research"]},
                   override_labels=True)
    assert d("view_media", RESEARCHER, a, [rule]) == "require_approval"
    assert d("view_media", RESEARCHER, a, [rule], approved={"view_media"}) == "allow"
    # rule does not apply to commercial purpose -> label default (deny) stays
    assert d("view_media", RESEARCHER, a, [rule], purpose="commercial") == "deny"


def test_rule_cannot_relax_a_label_unless_override_is_enabled():
    a = asset("tk-secret-sacred")
    safe = RuleCtx(30, "Researchers welcome", effect="allow", actions=["view_media"],
                   conditions={"roles": ["researcher"]})
    res = decide("view_media", RESEARCHER, a, [safe], "research", JUNE, set())
    assert res["decision"] == "deny"
    assert any("would relax a TK Label protocol" in r for r in res["reasons"])
    safe.override_labels = True
    assert d("view_media", RESEARCHER, a, [safe]) == "allow"


def test_rule_can_tighten_without_override_and_relax_baseline():
    tighten = RuleCtx(31, "Approval for researchers", effect="require_approval", actions=["view_media"],
                      conditions={"roles": ["researcher"]})
    assert d("view_media", RESEARCHER, asset("tk-attribution"), [tighten]) == "require_approval"
    # an allow rule may relax the *baseline* (anonymous download login wall) without override
    open_dl = RuleCtx(32, "Open downloads", effect="allow", actions=["download"])
    assert d("download", PUBLIC, asset(), [open_dl]) == "allow"


def test_rule_scopes():
    song = asset(asset_type="oral_history", keywords=["Harvest Song", "Karma"])
    art = asset(asset_type="artifact")
    r_type = RuleCtx(4, "Oral histories need approval", scope_type="asset_type", scope_value="oral_history",
                     effect="require_approval", actions=["download"])
    r_kw = RuleCtx(5, "Karma ritual", scope_type="keyword", scope_value="karma",
                   effect="deny", actions=["download"])
    assert d("download", RESEARCHER, art, [r_type, r_kw]) == "allow"
    assert d("download", RESEARCHER, asset(asset_type="oral_history"), [r_type, r_kw]) == "require_approval"
    assert d("download", RESEARCHER, song, [r_type, r_kw]) == "deny"


def test_rule_season_and_gender_conditions():
    rule = RuleCtx(6, "Women only in winter", effect="deny", actions=["view_media"],
                   conditions={"gender": "male", "months": [12, 1, 2]})
    assert d("view_media", ELDER_M, asset(), [rule], today=DEC) == "deny"
    assert d("view_media", ELDER_M, asset(), [rule], today=JUNE) == "allow"
    assert d("view_media", ELDER_F, asset(), [rule], today=DEC) == "allow"


def test_inactive_rule_is_ignored():
    rule = RuleCtx(7, "off", effect="deny", active=False)
    assert d("view_media", PUBLIC, asset(), [rule]) == "allow"


def test_unclaimed_asset_is_restricted_by_default():
    a = asset(community=None)
    assert d("view_metadata", PUBLIC, a) == "allow"
    assert d("view_media", PUBLIC, a) == "deny"
    assert d("view_media", RESEARCHER, a) == "require_approval"
    assert d("view_media", ADMIN, a) == "require_approval"


def test_secondary_community_members_count_as_custodians():
    a = AssetCtx(id=1, community_id=9, asset_type="narrative", also_communities=[7],
                 labels=[LabelCtx("tk-community-use-only", "TK Community Use Only")])
    assert d("view_media", MEMBER_M, a) == "allow"


def test_redaction_and_advisories():
    a = asset("tk-secret-sacred", "tk-attribution", "tk-women-general")
    out = decide_all(PUBLIC, a, [], today=JUNE)
    assert out["redactions"] == ["description", "keywords", "place"]
    assert len(out["advisories"]) == 2
    open_view = decide_all(ELDER_F, a, [], today=JUNE)
    assert open_view["redactions"] == []


def test_reasons_are_human_readable():
    res = decide("view_media", PUBLIC, asset("tk-secret-sacred"), [], "research", JUNE, set())
    assert res["decision"] == "deny"
    assert "initiated members" in res["reasons"][0]
