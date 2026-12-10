"""Run with pytest tests/acceptance/f3_dated_sources.py and F3_ACCEPTANCE_ASSETS.

Supply the retained F3 wh40k.sqlite and the pre-amendment F12 f12.sqlite
in that directory. These evidence checks require both genuine snapshots.
"""

import hashlib
import json
import os
import shutil
from pathlib import Path

import pytest

from agent.llm_client import _render_loop_message
from agent.loop import _has_usable_evidence
from agent.tools import calc_points, entity_resolver, get_datasheet
from db_compile.community_aliases import populate_community_aliases
from db_compile.entity_resolver import EntityResolver


@pytest.fixture(scope="module")
def snapshots():
    directory = Path(os.environ["F3_ACCEPTANCE_ASSETS"])
    expected = {
        "wh40k.sqlite": "d676a56611e195e1b7075000e3b38ea3781fe136414c8d1a92057b0f3cda662b",
        "f12.sqlite": "ee24511401ce92bf6feebafb03de172a02a1b210ec38ea12e8332cd66ac0646d",
    }

    def hashes():
        return {name: hashlib.sha256((directory / name).read_bytes()).hexdigest()
                for name in expected}

    assert hashes() == expected
    yield directory
    assert hashes() == expected


@pytest.fixture(scope="module")
def db(snapshots):
    return snapshots / "wh40k.sqlite"


def _wire(result):
    message = _render_loop_message({"role": "tool", "name": "calc_points", "content": result})
    return json.loads(message["content"].split("\n", 1)[1])


@pytest.mark.parametrize(("name", "unit_id", "value"), [
    ("Marneus Calgar in Armour of Antilochus", "000004183", 155),
    ("身穿安提洛克斯战甲的马涅乌斯·卡尔加", "000004183", 155),
    ("000004183", "000004183", 155),
    ("Pedro Kantor", "000002713", 80),
    ("坎托战团长", "000002713", 80),
    ("000002713", "000002713", 80),
])
def test_exact_card_history_reaches_the_provider(db, name, unit_id, value):
    result = calc_points([name], db_path=db)
    wire = _wire(result)
    unit, = wire["units"]
    assert unit["unit_id"] == unit_id
    assert unit["points"] is None and not result.get("official_sources")
    assert unit["historical_points"] == value
    source = unit["historical_points_source"]
    assert source["date"] == "2026-09-14" and source["date_kind"] == "snapshot_capture"
    assert source["mfm_checked_at"].startswith("2026-11-29")
    assert source["status"] == "historical"
    assert source["tiers"] == [{"tier": "YOUR UNIT COSTS", "models": "1 model", "cost": value}]
    assert "Codex" in wire["source_scope"]
    assert _has_usable_evidence("calc_points", result)


@pytest.mark.parametrize("include_historical", [False, True])
def test_fuzzy_match_cannot_unlock_history(db, include_historical):
    result = calc_points(["Pedro Kanto", "Flamestorm Drake"], db_path=db,
                         include_historical=include_historical)
    typo, unknown = result["units"]
    assert typo["points"] is None and "historical_points" not in typo
    assert unknown["points"] is None and unknown["unresolved"]
    assert "historical_points" not in unknown


def test_ordinary_calgar_keeps_its_own_sources(db):
    archive, official = calc_points([
        "Marneus Calgar", "@mfm:space-marines:MARNEUS%20CALGAR",
    ], db_path=db)["units"]
    assert archive["points"] is None and archive["historical_points"] == 200
    assert archive["historical_record"]["provenance"]["date_kind"] == "file_mtime"
    assert official["points"] == 180 and "historical_points" not in official
    assert official["points_sources"][0]["date"] == "2026-11-29"


def test_current_price_wire_does_not_inherit_a_prior_capture_date(db):
    wire = _wire(calc_points(["Roboute Guilliman"], db_path=db))
    unit, = wire["units"]
    assert unit["points"] == 415 and "historical_points" not in unit
    assert unit["points_sources"][0]["date"] == "2026-11-29"
    assert "2026-09-30" not in json.dumps(wire)
    assert "Codex" in wire["source_scope"]


@pytest.mark.parametrize("name", ["Helbrute", "地狱兽"])
def test_all_faction_prices_survive_wire_budget(db, name):
    wire = _wire(calc_points([name], db_path=db))
    unit, = wire["units"]
    rows = unit.get("candidates") or unit["same_name_other_factions"]
    assert sorted(row["points"] for row in rows) == [105, 110, 120, 125]
    for row in rows:
        source, = row["points_sources"]
        assert (source["date"], source["date_kind"]) == ("2026-11-29", "snapshot_capture")
    assert "Codex" in wire.get("source_scope", "") or "完整兵牌" in unit.get("source_scope", "")


def test_reviewed_kharn_nickname_projection(db, tmp_path):
    projected = tmp_path / "wh40k.sqlite"
    shutil.copy2(db, projected)
    populate_community_aliases(projected)
    sheet = get_datasheet("卡恩", db_path=projected)
    model, = sheet["datasheet"]["models"]
    assert sheet["datasheet"]["unit_id"] == "000002622"
    assert (model["sv"], model["w"]) == ("3+", "5")
    assert sheet["body_sources"][0]["edition"] == "10"
    assert not get_datasheet("卡恩 (AE)", db_path=projected)["found"]


def test_approximate_datasheet_names_are_suggestions(db):
    sheet = get_datasheet("守护者小队", db_path=db)
    assert sheet["datasheet"] is None and not sheet.get("candidates")
    assert "警戒者小队" in sheet["suggestions"]
    for name in ("卫戍守护者", "风暴守护者"):
        exact = get_datasheet(name, db_path=db)
        assert {(m["m"], m["sv"]) for m in exact["datasheet"]["models"]} == {('7"', "4+")}
        assert exact["body_sources"][0]["date"] is None
    vigilant = get_datasheet("Vigilant Squad (AoI)", db_path=db)
    assert vigilant["datasheet"]["models"][0]["m"] == '6"'
    assert vigilant["body_sources"][0]["date"] is None


def test_named_ambiguities_remain_selectable(db):
    commanders = get_datasheet("坦克指挥官 (AM)", db_path=db)
    assert set(commanders["candidates"]) == {"Leman Russ Commander (AM)", "Rogal Dorn Commander (AM)"}
    assert not get_datasheet("Flamestorm Drake", db_path=db)["found"]

    resolver = EntityResolver(db_path=db)
    for name, candidates in {
        "反击者突击艇": {"Repulsor (Space Marines)": "000002721",
                   "Repulsor (Black Templars)": "000002791"},
        "打击小队": {"Strike Squad (GK)": "000000381", "Strike Team (TAU)": "000000411"},
    }.items():
        ambiguous = entity_resolver(name, resolver=resolver)
        assert ambiguous["confidence"] == "ambiguous"
        assert set(ambiguous["candidates"]) == set(candidates)
        for candidate, unit_id in candidates.items():
            exact = entity_resolver(candidate, resolver=resolver)
            assert exact["confidence"] == "exact" and exact["canonical_id"] == unit_id


def test_berzerkers_amendment_cites_only_toughness(db):
    sheet = get_datasheet("000002627", db_path=db)
    assert [(m["m"], m["t"]) for m in sheet["datasheet"]["models"]] == [('8"', "5")]
    dated, = [source for source in sheet["body_sources"] if source.get("scope") == "stat_amendment"]
    assert dated["name"] == "Faction Pack: World Eaters"
    assert (dated["date"], dated["date_kind"], dated["page"]) == ("2026-09-30", "matched_play_start", 7)
    assert (dated["field"], dated["value"]) == ("T", "5")
    assert sheet["body_sources"][0]["edition"] == "10" and sheet["body_sources"][0]["date"] is None
    assert not any(source.get("scope") == "stat_amendment"
                   for source in get_datasheet("000002622", db_path=db)["body_sources"])


def test_pre_amendment_stat_has_no_amendment_attribution(snapshots):
    sheet = get_datasheet("000002627", db_path=snapshots / "f12.sqlite")
    assert sheet["datasheet"]["models"][0]["t"] == "4"
    assert not any(source.get("scope") == "stat_amendment" for source in sheet["body_sources"])
