"""Real DB canaries against the local official MFM cache used by `mfm --check`."""
import hashlib
import json
from pathlib import Path

import pytest

from agent import tools
from db_compile.calc_points import calc_points
from db_compile.mfm_source import verify_ledger
from engines.roster import Roster, RosterUnit, validate

ROOT = Path(__file__).resolve().parents[1]
DB = ROOT / "db/wh40k.sqlite"
MFM_CACHE = ROOT / "db_sources/mfm/mfm_points.json"


@pytest.fixture(scope="module")
def official_cache():
    for path in (DB, MFM_CACHE):
        if not path.exists():
            pytest.skip(f"Official price canary needs the local asset {path.relative_to(ROOT)}")
    return json.loads(MFM_CACHE.read_text(encoding="utf-8"))


def base_price(cache, faction, name, models):
    costs = [cost for unit, tier, count, cost in cache["factions"][faction]
             if unit.casefold() == name.casefold() and count == models and
             tier == "YOUR UNIT COSTS"]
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


def test_guilliman_canonical_lookup_agrees_with_official_points(official_cache):
    expected = base_price(official_cache, "space-marines", "Roboute Guilliman", "1 model")
    unit, = calc_points(DB, ["000000138"])
    assert unit.name_en == "Roboute Guilliman"
    assert unit.points == expected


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
    if not matching:
        pytest.skip(f"No retained raw MFM capture for {snapshot['fetched_at']}")
    for slug in ("space-marines", "black-templars"):
        raw = matching[0].with_name(f"{slug}.html")
        if not raw.exists():
            pytest.skip(f"Missing raw MFM source page {raw.relative_to(ROOT)}")
        assert hashlib.sha256(raw.read_bytes()).hexdigest() == snapshot["pages"][slug]["sha256"]
