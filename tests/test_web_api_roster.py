"""tests/test_web_api_roster.py — 军表实验室后端（Stage 4 / P6-PR3）。

覆盖：loadout 收敛（纯）、detachments/enhancements/weapons 查询、validate（camelCase 契约、
合法/非法）、critique（装配评估 + 未装配 surface、camelCase）、未知单位 404。
"""
from __future__ import annotations

import pytest

from web_api.contract import RosterIn
from web_api.roster import _to_loadout

from tests.roster_fixtures import DETACHMENT, ENHANCEMENT, LEADER, SQUAD, roster_db


# ── 纯逻辑：loadout 收敛 ───────────────────────────────────────────

def test_to_loadout_coercion():
    assert _to_loadout([["Bolt rifle", 5]]) == (("Bolt rifle", 5),)
    assert _to_loadout([["Gun", "3"]]) == (("Gun", 3),)     # 字符串数字收敛
    assert _to_loadout([]) == ()
    assert _to_loadout([["Gun", 0]]) == ()                  # 非正 → 整体拒收
    assert _to_loadout([["Gun"]]) == ()                     # 半份 → 拒收
    assert _to_loadout([["", 2]]) == ()                     # 空名 → 拒收
    # 同名武器合并求和（防客户端追加行 → 引擎双计伤害）
    assert _to_loadout([["Bolt rifle", 1], ["Bolt rifle", 2]]) == (("Bolt rifle", 3),)


def test_to_loadout_caps_dos_levers():
    # gnhf 审查模块 7 HIGH：点评的蒙特卡洛数组宽度随武器数扩张，无上限即 DoS 面
    assert _to_loadout([["Gun", 10**9]]) == ()               # 单件数量超限 → 拒收
    assert _to_loadout([[f"g{i}", 1] for i in range(41)]) == ()   # 行数超限 → 拒收
    # 合并后总量超限同样拒收（防拆行绕过单件上限）
    assert _to_loadout([["Gun", 300], ["Gun", 300]]) == ()
    # 负向成对：合法装配不受影响
    assert _to_loadout([["Gun", 60], ["Blade", 2]]) == (("Gun", 60), ("Blade", 2))


@pytest.mark.parametrize("count", [float("inf"), float("-inf"), float("nan")])
def test_to_loadout_rejects_nonfinite_counts_as_a_whole(count):
    assert _to_loadout([["Valid gun", 2], ["Invalid gun", count]]) == ()


@pytest.mark.parametrize("route", ["validate", "critique"])
@pytest.mark.parametrize("count_json", ["1e999", "-1e999"])
def test_roster_endpoints_reject_overflowing_loadout_without_crashing(
        route, count_json, tmp_path, monkeypatch):
    from engines import roster as engine
    from engines.roster.contracts import ValidationReport
    from engines.roster.critique import CritiqueReport, UnitAssessment
    from web_api import main

    db = tmp_path / "roster.sqlite"
    db.touch()
    monkeypatch.setattr(main, "DB_PATH", db)

    def validate(_db, roster):
        assert roster.units[0].loadout == ()
        return ValidationReport(100, 2000, True)

    def critique(_db, roster, n):
        unit = roster.units[0]
        assert unit.loadout == ()
        return CritiqueReport(100, (UnitAssessment(
            unit.canonical_id, unit.name_en, 100, False,
            note="需装配，未指定 loadout"),))

    monkeypatch.setattr(engine, "validate", validate)
    monkeypatch.setattr(engine, "critique", critique)
    # These are valid JSON numbers; the decoder represents them as infinities.
    body = ('{"factionId":"SM","units":[{"canonicalId":"test",'
            '"nameEn":"Test unit","loadout":[["Gun",' + count_json + ']]}]}')
    response = _client().post("/roster/" + route, content=body,
                              headers={"Content-Type": "application/json"})
    assert response.status_code == 200
    if route == "critique":
        assessment = response.json()["assessments"][0]
        assert assessment["assessed"] is False
        assert "丢弃" in assessment["note"]
        assert "未指定" not in assessment["note"]


def test_roster_contract_caps():
    # 契约层边界：models 超上限 / units 超上限 → 422 拒收（不静默钳）
    import pydantic
    from web_api.contract import RosterUnitIn
    with pytest.raises(pydantic.ValidationError):
        RosterUnitIn(canonicalId="000000001", models=10**9)
    with pytest.raises(pydantic.ValidationError):
        RosterIn(factionId="SM", units=[
            RosterUnitIn(canonicalId=f"{i:09d}") for i in range(61)])
    # 负向成对：合法规模通过
    assert RosterUnitIn(canonicalId="000000001", models=20).models == 20
    assert len(RosterIn(factionId="SM", units=[
        RosterUnitIn(canonicalId=f"{i:09d}") for i in range(40)]).units) == 40


def _client():
    from fastapi.testclient import TestClient
    from web_api.main import app
    return TestClient(app)


@pytest.fixture
def roster_client(roster_db, monkeypatch):
    from web_api import main

    monkeypatch.setattr(main, "DB_PATH", roster_db)
    client = _client()
    try:
        yield client
    finally:
        client.close()


# ── 查询端点 ──────────────────────────────────────────────────────

def test_detachments_and_enhancements(roster_client):
    c = roster_client
    r = c.get("/roster/detachments", params={"faction": "SM"})
    assert r.status_code == 200
    assert r.json()["detachments"] == [
        {"id": "fixture-bastion", "name": "Bastion"},
        {"id": DETACHMENT, "name": "Vanguard"},
    ]
    e = c.get("/roster/enhancements", params={"detachment": DETACHMENT})
    assert e.status_code == 200
    assert e.json()["enhancements"] == [
        {"id": "scanner", "name": ENHANCEMENT, "cost": 15},
        {"id": "armour", "name": "Reinforced Armour", "cost": 25},
    ]


def test_weapons_endpoint_and_404(roster_client):
    c = roster_client
    assert c.get(f"/roster/units/{SQUAD}/weapons").json()["weaponPool"] == ["Bolt rifle"]
    assert c.get("/roster/units/999999999/weapons").status_code == 404


# ── validate ──────────────────────────────────────────────────────

def test_validate_legal_and_camelcase(roster_client):
    c = roster_client
    r = c.post("/roster/validate", json={
        "factionId": "SM", "detachmentId": DETACHMENT, "size": "strike_force",
        "units": [
            {"canonicalId": LEADER, "nameEn": "Field Medic",
             "models": 1, "isWarlord": True, "enhancement": ENHANCEMENT},
            {"canonicalId": SQUAD, "nameEn": "Line Squad", "models": 5},
        ]})
    b = r.json()
    assert r.status_code == 200 and b["legal"] is True
    assert b["totalPoints"] == 175 and b["issues"] == []


def test_validate_illegal_surfaces_issues(roster_client):
    c = roster_client
    # 0 warlord + 错强化
    r = c.post("/roster/validate", json={
        "factionId": "SM", "detachmentId": DETACHMENT,
        "units": [{"canonicalId": LEADER, "nameEn": "Field Medic", "models": 1,
                   "enhancement": "NotReal"}]})
    b = r.json()
    assert b["legal"] is False
    codes = {i["code"] for i in b["issues"]}
    assert "warlord_count" in codes and "enh_wrong_detachment" in codes
    # camelCase 契约
    assert "surfacedOnly" in b["issues"][0]


# ── critique ──────────────────────────────────────────────────────

def test_critique_assessed_and_surfaced(roster_client):
    c = roster_client
    r = c.post("/roster/critique", json={
        "factionId": "SM", "detachmentId": DETACHMENT,
        "units": [
            {"canonicalId": SQUAD, "nameEn": "Line Squad",
             "models": 5, "loadout": [["Bolt rifle", 5]]},
            {"canonicalId": LEADER, "nameEn": "Field Medic",
             "models": 1, "isWarlord": True},          # 无 loadout
        ]})
    b = r.json()
    assert r.status_code == 200 and b["totalPoints"] == 160
    by_name = {a["nameEn"]: a for a in b["assessments"]}
    assert by_name["Line Squad"]["assessed"] is True
    assert len(by_name["Line Squad"]["scores"]) == 4
    assert "damagePer100" in by_name["Line Squad"]["scores"][0]  # camelCase
    assert by_name["Field Medic"]["assessed"] is False
    assert "notModeled" in b and len(b["notModeled"]) > 0


def test_critique_discarded_loadout_note_not_misattributed(roster_client):
    # gnhf 审查模块 3 F5：非法 loadout 被整体丢弃后，note 不许说「未指定」——
    # 用户明明填了，归因要如实说「非法已丢弃」
    c = roster_client
    r = c.post("/roster/critique", json={
        "factionId": "SM", "detachmentId": DETACHMENT,
        "units": [
            {"canonicalId": SQUAD, "nameEn": "Bad Loadout",
             "models": 5, "loadout": [["Bolt rifle", 0]]},   # 非正数 → 整体丢弃
            {"canonicalId": LEADER, "nameEn": "No Loadout",
             "models": 1, "isWarlord": True},                # 真·未提供（负向成对）
        ]})
    by_name = {a["nameEn"]: a for a in r.json()["assessments"]}
    bad, none = by_name["Bad Loadout"], by_name["No Loadout"]
    assert bad["assessed"] is False and "丢弃" in bad["note"]
    assert "未指定" not in bad["note"]
    assert none["assessed"] is False and "未指定" in none["note"]
