"""Real DB canaries against the local official MFM cache used by `mfm --check`."""
import hashlib
import json
import os
import shutil
from pathlib import Path

import pytest

from agent import tools
from db_compile import mfm
from db_compile.calc_points import calc_points
from db_compile.mfm_sync import operational_factions
from db_compile.mfm_source import verify_ledger
from engines.roster import Roster, RosterUnit, validate

ROOT = Path(__file__).resolve().parents[1]
# Runtime assets are gitignored. A checkout without them can point WH40K_ASSETS
# at one that has them (the main checkout); hosted CI has neither and skips.
ASSETS = Path(os.environ.get("WH40K_ASSETS", ROOT))
DB = ASSETS / "db/wh40k.sqlite"
MFM_CACHE = ASSETS / "db_sources/mfm/mfm_points.json"

# Frozen-baseline values (DB f6f90165..., MFM capture 2026-10-03). The cache
# comparisons only prove that the DB and the cache agree with each other; these
# literals catch both drifting together. A deliberate data refresh re-pins them.
TITAN_POINTS = {"战犬泰坦": 1100, "掠夺者泰坦": 2200, "天罚战争使者泰坦": 2600, "战将泰坦": 3500}
HELBRUTE_POINTS = {"CSM": 125, "DG": 105, "TS": 110, "WE": 120}
GUILLIMAN_POINTS = 415
# Black Templars chapter prices that differ from the generic Space Marines entry.
BT_CHAPTER = {"000002787": ("Gladiator Lancer", 165, "000002705", 160),
              "000002788": ("Gladiator Valiant", 145, "000001825", 165),
              "000002790": ("Repulsor Executioner", 265, "000002722", 260)}


@pytest.fixture(scope="module")
def official_cache():
    for path in (DB, MFM_CACHE):
        if not path.exists():
            pytest.skip(f"Official price canary needs the local asset {path} (set WH40K_ASSETS)")
    return json.loads(MFM_CACHE.read_text(encoding="utf-8"))


def base_price(cache, faction, name, models, tier_name="YOUR UNIT COSTS"):
    costs = [cost for unit, tier, count, cost in cache["factions"][faction]
             if unit.casefold() == name.casefold() and count == models and
             tier == tier_name]
    assert len(costs) == 1, (faction, name, models, costs)
    return costs[0]


def test_four_chinese_titan_names_resolve_to_official_points(official_cache):
    titans = {"战犬泰坦": "Warhound Titan", "掠夺者泰坦": "Reaver Titan",
              "天罚战争使者泰坦": "Warbringer Nemesis Titan", "战将泰坦": "Warlord Titan"}
    expected = {name: base_price(official_cache, "titan-legions", source, "1 model")
                for name, source in titans.items()}
    result = tools.calc_points(list(titans), db_path=DB)

    assert "unresolved" not in result
    assert len(result["units"]) == len(titans)
    assert all(row["unit_id"] for row in result["units"])
    assert {row["query"]: row["points"] for row in result["units"]} == expected
    assert expected == TITAN_POINTS


def test_helbrute_discloses_all_four_official_faction_prices(official_cache):
    factions = {"CSM": "chaos-space-marines", "DG": "death-guard",
                "TS": "thousand-sons", "WE": "world-eaters"}
    expected = {code: base_price(official_cache, slug, "Helbrute", "1 model")
                for code, slug in factions.items()}
    result = tools.get_datasheet("地狱兽", db_path=DB)

    assert result["found"] is True
    siblings = result["same_name_other_factions"]
    assert len(siblings) == len(factions)
    assert {row["faction"]: row["points"] for row in siblings} == expected
    assert expected == HELBRUTE_POINTS


def test_guilliman_canonical_lookup_agrees_with_official_points(official_cache):
    expected = base_price(official_cache, "space-marines", "Roboute Guilliman", "1 model")
    unit, = calc_points(DB, ["000000138"])
    assert unit.name_en == "Roboute Guilliman"
    assert unit.points == expected == GUILLIMAN_POINTS


def test_roster_totals_agree_with_official_model_tiers(official_cache):
    leader = base_price(official_cache, "space-marines", "Apothecary Biologis", "1 model")
    for models in (5, 10):
        squad = base_price(official_cache, "space-marines", "Intercessor Squad", f"{models} models")
        roster = Roster("SM", None, "strike_force", (
            RosterUnit("000000060", "Apothecary Biologis", 1, is_warlord=True),
            RosterUnit("000001157", "Intercessor Squad", models),
        ))
        report = validate(DB, roster)
        assert report.legal and report.issues == ()
        assert report.total_points == leader + squad, models


def test_retained_official_ledger_agrees_with_the_official_cache(official_cache):
    snapshot = official_cache["source_snapshot"]
    report = verify_ledger(DB, snapshot)
    assert report["source_rows"] > 0 and report["equal"], report

    manifests = sorted(MFM_CACHE.parent.glob("snapshots/*/manifest.json"))
    matching = [path for path in manifests
                if json.loads(path.read_text(encoding="utf-8"))["fetched_at"] == snapshot["fetched_at"]]
    # The raw capture is part of the same retained asset set as the DB and cache.
    assert matching, f"No retained raw MFM capture for {snapshot['fetched_at']}"
    for slug in ("space-marines", "black-templars"):
        raw = matching[0].with_name(f"{slug}.html")
        assert raw.exists(), raw
        assert hashlib.sha256(raw.read_bytes()).hexdigest() == snapshot["pages"][slug]["sha256"]


def test_black_templars_chapter_prices_project_onto_a_copy(official_cache, tmp_path):
    """The live DB holds generic prices; projecting the official chapter page sets them."""
    before = hashlib.sha256(DB.read_bytes()).hexdigest()
    for bt_id, (name, bt_points, generic_id, generic_points) in BT_CHAPTER.items():
        first = "YOUR 1ST TO 2ND UNITS COST"  # These vehicles cost more from the third copy.
        assert base_price(official_cache, "black-templars", name, "1 model", first) == bt_points
        assert base_price(official_cache, "space-marines", name, "1 model", first) == generic_points
    names = {name.casefold() for name, *_ in BT_CHAPTER.values()}
    snapshot = official_cache["source_snapshot"]
    factions = {slug: [row for row in rows if row[0].casefold() in names]
                for slug, rows in operational_factions(snapshot).items()
                if slug in ("space-marines", "black-templars")}
    assert all(factions[slug] for slug in ("space-marines", "black-templars"))
    copy = tmp_path / "copy.sqlite"
    shutil.copy2(DB, copy)
    mfm.apply_points(copy, factions, fetched_at=snapshot["fetched_at"])
    for bt_id, (name, bt_points, generic_id, generic_points) in BT_CHAPTER.items():
        assert calc_points(copy, [bt_id])[0].points == bt_points, name
        assert calc_points(copy, [generic_id])[0].points == generic_points, name
    assert hashlib.sha256(DB.read_bytes()).hexdigest() == before
