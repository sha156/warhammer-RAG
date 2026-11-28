"""Synthetic non-current prices must never become current card/picker prices."""
from __future__ import annotations

import json
import sqlite3
from dataclasses import asdict

import pytest

from db_compile.calc_points import calc_points
from db_compile.datasheet import _parse_points, lookup_datasheet
from db_compile.mfm_source import write_ledger
from db_compile.schema import ALL_DDL
from engines.roster import Roster, RosterUnit, validate
from engines.roster.points import recompute, unit_cost
from web_api.codex import list_units, unit_card
from web_api.entity_card import build_entity_card


ARMOUR = "999990155"  # Synthetic canonical ID; never loaded from production.
NAME = "Marneus Calgar in Armour of Antilochus"
OPTIONS = [{"line": "1", "desc": "1 model", "cost": 155}]
SOURCE = {
    "current": False,
    "fetched_at": "2026-09-14T12:00:00Z",
    "checked_at": "2026-09-30T12:00:00Z",
    "source_url": "https://example.invalid/synthetic-mfm",
    "source_sha256": "a" * 64,
    "tiers": [{"tier": "YOUR UNIT COSTS", "models": "1 model", "cost": 155}],
}


def fixture_database(tmp_path, payload):
    """Real schema and stored payloads, no production DB or source reads."""
    path = tmp_path / "synthetic.sqlite"
    with sqlite3.connect(str(path)) as conn:
        for ddl in ALL_DDL:
            conn.executescript(ddl)
        write_ledger(conn, {"fetched_at": "2026-09-14T12:00:00Z", "pages": {}})
        conn.execute("INSERT INTO factions (id,name) VALUES ('SM','Space Marines')")
        conn.execute("INSERT INTO datasheets (id,name,faction_id) VALUES (?,?,'SM')",
                     (ARMOUR, NAME))
        conn.execute(
            "INSERT INTO units (id,faction_id,name_en,points_json,keywords_json) "
            "VALUES (?,'SM',?,?,?)", (ARMOUR, NAME, json.dumps(payload), json.dumps({
                "keywords": ["CHARACTER", "EPIC HERO"],
                "faction_keywords": ["ADEPTUS ASTARTES", "ULTRAMARINES"],
            })))
        conn.execute(
            "INSERT INTO models (unit_id,name,m,t,sv,invuln,w,ld,oc) "
            "VALUES (?,?,'6','6','2+','4+','8','6+','3')", (ARMOUR, NAME))
    return path


def payload(source=SOURCE, options=OPTIONS):
    result = {"points": 155, "items": options}
    if source is not None:
        result["mfm"] = source
    return result


def text(rows):
    return " | ".join("".join(getattr(span, "s", "") for span in row) for row in rows)


def test_noncurrent_parser_never_returns_current_options():
    assert _parse_points(json.dumps(payload())) == (None, [])


def test_historical_evidence_retains_exact_variant_tiers_and_source(tmp_path):
    db = fixture_database(tmp_path, payload())
    before = db.read_bytes()
    ds = lookup_datasheet(db, ARMOUR)
    assert ds.unit_id == ARMOUR and ds.name_en == NAME and ds.faction == "Space Marines"
    assert ds.points_min is None and ds.points_options == []
    assert ds.historical_points == {
        "status": "historical", "points_options": OPTIONS, "source": SOURCE,
    }
    assert "155" in ds.source_note and "Historical" in ds.source_note
    assert "captured 2026-09-14" in ds.source_note
    assert "checked 2026-09-30" in ds.source_note
    assert "effective" not in ds.source_note.lower()
    assert "180" not in ds.source_note and "200" not in ds.source_note
    assert ds.models[0].name == NAME and ds.models[0].w == "8"
    assert db.read_bytes() == before


@pytest.mark.parametrize("lang", ["en", "zh"])
def test_direct_card_and_chat_payload_omit_historical_badge_and_composition(tmp_path, lang):
    db = fixture_database(tmp_path, payload())
    direct = unit_card(db, ARMOUR, lang=lang)
    result = {"found": True, "datasheet": asdict(lookup_datasheet(db, ARMOUR)),
              "lang": lang}
    chat = build_entity_card(result)
    # Even an injected community override cannot restore a retired current tier.
    overridden = build_entity_card(dict(result, zh_composition=["1 个模型，155分"]))
    for card in (direct, chat, overridden):
        assert card.pts == "—"
        assert "155" not in text(card.composition)
        assert "Historical" in card.src and "155" in card.src
    assert direct.faction_keywords == "ADEPTUS ASTARTES，ULTRAMARINES"


def test_unknown_capture_is_explicit_and_check_date_is_not_relabelled(tmp_path):
    source = {"current": False, "checked_at": "2026-09-30"}
    ds = lookup_datasheet(fixture_database(tmp_path, payload(source)), ARMOUR)
    assert "capture date unavailable" in ds.source_note
    assert "captured 2026-09-30" not in ds.source_note
    assert ds.historical_points["source"] == source


def test_historical_preview_does_not_claim_current_mfm(tmp_path, monkeypatch):
    monkeypatch.setattr("db_compile.source_reconcile.unit_sources", lambda *args: [{
        "kind": "official-preview-image", "published": "2026-09-14",
    }])
    ds = lookup_datasheet(fixture_database(tmp_path, payload()), ARMOUR)
    assert "Historical" in ds.source_note
    assert "released codex rules not verified" in ds.source_note
    assert "current MFM points" not in ds.source_note


def test_agent_datasheet_adapter_keeps_history_without_current_citation(tmp_path):
    from agent.tools import get_datasheet
    from db_compile.entity_resolver import EntityResolver

    db = fixture_database(tmp_path, payload())
    result = get_datasheet(ARMOUR, db_path=db, resolver=EntityResolver(db_path=db))
    assert result["found"] is True and result["datasheet"]["unit_id"] == ARMOUR
    assert result["datasheet"]["points_options"] == []
    assert result["datasheet"]["historical_points"]["source"] == SOURCE
    assert not result.get("official_sources")
    assert build_entity_card(result).pts == "—"


@pytest.mark.parametrize("source, expected_date", [(SOURCE, "2026-09-14"), (
    {"current": False, "checked_at": "2026-09-30T12:00:00Z"}, None,
)])
def test_agent_tools_label_historical_capture_and_later_check_separately(
        tmp_path, source, expected_date):
    from agent import tools

    db = fixture_database(tmp_path, payload(source))
    sheet = tools.get_datasheet(ARMOUR, db_path=db)
    points = tools.calc_points([ARMOUR], db_path=db)["units"][0]
    citation, = sheet["points_sources"]
    assert points["points_sources"] == [citation]
    assert citation["status"] == "historical"
    assert citation["date"] == expected_date
    assert citation["mfm_checked_at"] == "2026-09-30T12:00:00Z"
    if expected_date:
        assert citation["name"] == "Munitorum Field Manual (MFM)"
        assert citation["date_kind"] == "snapshot_capture"
    else:
        assert citation["date_note"] == "未记录可用的来源日期。"
    assert points["points"] is None


def test_mfm_record_without_current_marker_is_stored_provenance(tmp_path):
    from agent import tools

    source = {key: value for key, value in SOURCE.items() if key != "current"}
    db = fixture_database(tmp_path, payload(source))
    sheet = tools.get_datasheet(ARMOUR, db_path=db)
    point, = tools.calc_points([ARMOUR], db_path=db)["units"]
    citation, = sheet["points_sources"]
    assert point["points_sources"] == [citation]
    assert "未标记为当前" in citation["name"]
    assert citation["status"] == "stored_not_current"
    assert citation["date"] is None and citation["date_kind"] is None
    assert "official_sources" not in sheet


@pytest.mark.parametrize("problem, diagnostic", [
    ("malformed", "Malformed official sources JSON"),
    ("duplicate", "Ambiguous official provenance"),
    ("drift", "Official source provenance drift"),
])
def test_unreadable_official_provenance_does_not_drop_datasheet(tmp_path, caplog, problem, diagnostic):
    from agent import tools

    db = fixture_database(tmp_path, payload(dict(SOURCE, current=True)))
    source = {"url": "https://example.invalid/card.pdf", "sha256": "a" * 64, "page": 1}
    raw = "{broken" if problem == "malformed" else json.dumps([source])
    with sqlite3.connect(db) as conn:
        conn.execute("CREATE TABLE official_unit_sources(unit_id TEXT, sources_json TEXT)")
        conn.execute("INSERT INTO official_unit_sources VALUES (?, ?)", (ARMOUR, raw))
        if problem == "duplicate":
            conn.execute("INSERT INTO official_unit_sources VALUES (?, ?)", (ARMOUR, raw))
        if problem == "drift":
            conn.execute("CREATE TABLE official_unit_source_revisions("
                         "unit_id TEXT, source_date TEXT, sources_json TEXT)")
            older = json.dumps([dict(source, sha256="b" * 64)])
            conn.execute("INSERT INTO official_unit_source_revisions VALUES (?, ?, ?)",
                         (ARMOUR, "2026-09-13", older))

    sheet = tools.get_datasheet(ARMOUR, db_path=db)
    assert sheet["found"] and sheet["datasheet"]["unit_id"] == ARMOUR
    citation, = sheet["body_sources"]
    assert citation["provenance_status"] == "unreadable"
    assert citation["date"] is None and citation["date_kind"] is None
    assert "不可读取" in citation["provenance_note"]
    assert diagnostic in caplog.text


def test_agent_tools_keep_body_revision_separate_from_mfm_capture(tmp_path):
    from agent import tools
    from agent.llm_client import _render_loop_message

    db = fixture_database(tmp_path, payload(dict(SOURCE, current=True)))
    patch = [{"title": "Faction Pack: Space Marines", "page": 7,
              "url": "https://assets.warhammer-community.com/example.pdf", "sha256": "a" * 64}]
    with sqlite3.connect(str(db)) as conn:
        conn.execute("UPDATE datasheets SET source_id = '139', link = ? WHERE id = ?",
                     ("https://wahapedia.ru/wh40k10ed/factions/space-marines/Marneus-Calgar", ARMOUR))
        conn.execute("CREATE TABLE official_unit_sources(unit_id TEXT, sources_json TEXT)")
        conn.execute("CREATE TABLE official_unit_source_revisions("
                     "unit_id TEXT, source_date TEXT, sources_json TEXT)")
        conn.execute("INSERT INTO official_unit_sources VALUES (?, ?)", (ARMOUR, json.dumps(patch)))
        conn.execute("INSERT INTO official_unit_source_revisions VALUES (?, ?, ?)",
                     (ARMOUR, "2026-09-13", json.dumps(patch)))

    sheet = tools.get_datasheet(ARMOUR, db_path=db)
    base, overlay = sheet["body_sources"]
    assert base["name"] == "Wahapedia"
    assert base["scope"] == "datasheet_base" and base["source_id"] == "139"
    assert base["date"] is None and base["date_note"] == "未记录可用的来源日期。"
    assert overlay["name"] == patch[0]["title"]
    assert overlay["scope"] == "recorded_body_overlay"
    assert overlay["page"] == 7 and overlay["date"] == "2026-09-13"
    assert overlay["date_kind"] == "recorded_revision"
    citation, = sheet["points_sources"]
    assert citation["date"] == "2026-09-14" and citation["date_kind"] == "snapshot_capture"
    assert tools.calc_points([NAME], db_path=db)["units"][0]["points_sources"] == [citation]
    wire = _render_loop_message({"role": "tool", "name": "get_datasheet", "content": sheet})
    assert all(value in wire["content"] for value in (
        "Faction Pack: Space Marines", "2026-09-13", "Munitorum Field Manual", "2026-09-14"))


def test_datasheet_citations_do_not_displace_weapon_rows(tmp_path):
    from agent import tools
    from agent.llm_client import _render_loop_message

    db = fixture_database(tmp_path, payload(dict(SOURCE, current=True)))
    with sqlite3.connect(db) as conn:
        conn.executemany(
            "INSERT INTO weapons(id,unit_id,name_en,range,a,bs_ws,s,ap,d,keywords_json) "
            "VALUES (?,?,?,?,?,?,?,?,?,?)",
            [(f"wpn{i:02}", ARMOUR, f"Combi-weapon – profile {i:02}",
              "24", "3", "2+", "7", "-2", "3", '["Rapid Fire 1"]') for i in range(1, 19)],
        )
    sheet = tools.get_datasheet(ARMOUR, db_path=db)
    wire = _render_loop_message({"role": "tool", "name": "get_datasheet", "content": sheet})["content"]
    weapons = sheet["datasheet"]["weapons"]
    assert len(weapons) == 18
    assert all(json.dumps(row, ensure_ascii=False) in wire for row in weapons)
    assert "中间省略" not in wire
    assert sheet["source_scope"] in wire
    for key in ("body_sources", "points_sources"):
        assert json.dumps(sheet[key], ensure_ascii=False) in wire


def test_retired_prices_stay_unpriced_in_list_picker_and_roster(tmp_path):
    db = fixture_database(tmp_path, payload())
    assert list_units(db, "SM") == []
    # Simulator and roster pickers reuse this catalogue API, not card options.
    listed = list_units(db, "SM", include_legacy=True)
    assert listed[0]["legacy"] is True and listed[0]["pts"] is None
    assert calc_points(db, [ARMOUR])[0].points is None
    assert unit_cost(json.dumps(payload()), 1) is None
    roster = Roster("SM", None, "strike_force", (
        RosterUnit(ARMOUR, NAME, 1, is_warlord=True, points=155),))
    assert recompute(db, roster).units[0].points is None
    report = validate(db, roster)
    assert report.total_points == 0
    assert any(i.code == "unit_unpriced" and i.surfaced_only for i in report.issues)
    assert roster.units[0].points == 155  # No shared mutable comparison input.


@pytest.mark.parametrize("source", [None, {"fetched_at": "2026-09-14"},
                                    dict(SOURCE, current=True)])
def test_current_and_legacy_prices_keep_exact_tiers_and_card_behavior(tmp_path, source):
    options = OPTIONS + [{"line": "2", "desc": "2 models", "cost": 310}]
    if source and source.get("tiers"):
        source = dict(source, tiers=source["tiers"] + [
            {"tier": "YOUR UNIT COSTS", "models": "2 models", "cost": 310}])
    db = fixture_database(tmp_path, payload(source, options))
    ds = lookup_datasheet(db, ARMOUR)
    assert ds.points_min == 155 and ds.points_options == options
    assert getattr(ds, "historical_points", None) is None and ds.source_note is None
    assert unit_cost(json.dumps(payload(source, options)), 2) == 310
    assert list_units(db, "SM", include_legacy=True)[0]["pts"] == "155 分起"
    for lang, unit in (("en", "pts"), ("zh", "分")):
        card = unit_card(db, ARMOUR, lang=lang)
        assert card.pts == "155 / 310"
        assert "155 " + unit in text(card.composition)
        assert "310 " + unit in text(card.composition)
        assert card.src == "L3 结构库 · Space Marines"


def test_missing_price_is_unknown_without_inventing_history(tmp_path):
    ds = lookup_datasheet(fixture_database(tmp_path, {}), ARMOUR)
    assert ds.points_min is None and ds.points_options == []
    assert getattr(ds, "historical_points", None) is None and ds.source_note is None
    assert build_entity_card({"found": True, "datasheet": asdict(ds)}).pts == "—"
