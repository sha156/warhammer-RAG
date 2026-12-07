import json
import sqlite3
from contextlib import closing

import pytest

from agent import tools
from db_compile.aliases import load_alias_expansions
from db_compile.entity_resolver import EntityResolver
from db_compile.schema import ALL_DDL
from db_compile.update import UpdateConfig, stage_aliases_blackforum


@pytest.fixture
def rebuilt_aliases(tmp_path):
    db = tmp_path / "aliases.sqlite"
    cards = [
        ("000002721", "Repulsor", "SM", "反击者突击艇"),
        ("000002791", "Repulsor", "SM", "反击者突击艇"),
        ("000002790", "Repulsor Executioner", "SM", "处刑者突击艇"),
        ("000000381", "Strike Squad", "GK", "打击者⼩队"),
        ("000000411", "Strike Team", "TAU", "打击小队"),
    ]
    with closing(sqlite3.connect(db)) as conn, conn:
        for ddl in ALL_DDL:
            conn.executescript(ddl)
        conn.executemany("INSERT INTO factions (id, name) VALUES (?, ?)", [
            ("SM", "Space Marines"), ("GK", "Grey Knights"), ("TAU", "T’au Empire"),
        ])
        for cid, en, faction, zh in cards:
            conn.execute("INSERT INTO datasheets (id, name, faction_id) VALUES (?, ?, ?)",
                         (cid, en, faction))
            conn.execute("INSERT INTO units (id, name_en, faction_id, name_zh, points_json) "
                         "VALUES (?, ?, ?, ?, ?)", (cid, en, faction, zh, '{"points": 100}'))
    cache = tmp_path / "units.json"
    cache.write_text(json.dumps([
        {"unitEnglishName": "Repulsor", "unitName": "反击者突击艇"},
        {"unitEnglishName": "Repulsor Executioner", "unitName": "反击者突击艇"},
        {"unitEnglishName": "Strike Team", "unitName": "打击小队"},
        {"unitEnglishName": "Strike Squad", "unitName": "打击小队"},
        {"unitEnglishName": "Strike Squad", "unitName": "打击者⼩队"},
    ], ensure_ascii=False), encoding="utf-8")
    assert stage_aliases_blackforum(UpdateConfig(db=db, blacklibrary_cache=cache, offline=True)).ok
    return db


@pytest.mark.parametrize("alias, candidates", [
    ("反击者突击艇", {"Repulsor (Space Marines)": "000002721", "Repulsor (Black Templars)": "000002791"}),
    ("打击小队", {"Strike Squad (GK)": "000000381", "Strike Team (TAU)": "000000411"}),
])
def test_reviewed_aliases_list_requeryable_cards_after_alias_rebuild(rebuilt_aliases, tmp_path, alias, candidates):
    resolver = EntityResolver(db_path=rebuilt_aliases)
    result = resolver.resolve(alias)
    assert (result.confidence, result.canonical_id) == ("ambiguous", None)
    assert set(result.candidates) == candidates.keys()
    assert {name: resolver.resolve(name).canonical_id for name in result.candidates} == candidates

    page = tools.get_entity(alias, wiki_root=tmp_path, resolver=resolver)
    assert page["page"] is None
    assert set(page["resolved_via"]["candidates"]) == candidates.keys()
    sheet = tools.get_datasheet(alias, db_path=rebuilt_aliases, resolver=resolver)
    assert sheet["reason"] == "ambiguous" and sheet["datasheet"] is None
    assert set(sheet["candidates"]) == candidates.keys()
    points = tools.calc_points([alias], db_path=rebuilt_aliases, resolver=resolver)["units"][0]
    assert points["ambiguous"] and points["points"] is None
    assert {row["unit_id"] for row in points["same_name_other_factions"]} == set(candidates.values())


@pytest.mark.parametrize("query, cid", [
    ("反击者突击艇（黑色圣堂）", "000002791"),
    ("反击者突击艇 (SM)", "000002721"),
    ("反击者突击艇（星际战士）", "000002721"),
    ("黑色圣堂反击者突击艇", "000002791"),
    ("打击小队（灰骑士）", "000000381"),
    ("灰骑士打击小队", "000000381"),
    ("Grey Knights Strike Squad", "000000381"),
    ("打击小队 (GK)", "000000381"),
    ("打击小队 (TAU)", "000000411"),
    ("T'au Empire 打击小队", "000000411"),
    ("打击小队（钛帝国）", "000000411"),
])
def test_faction_context_selects_exact_datasheet(rebuilt_aliases, query, cid):
    resolver = EntityResolver(db_path=rebuilt_aliases)
    result = resolver.resolve(query)
    assert (result.confidence, result.canonical_id) == ("exact", cid)
    sheet = tools.get_datasheet(query, db_path=rebuilt_aliases, resolver=resolver)
    assert sheet["datasheet"]["unit_id"] == cid
    points = tools.calc_points([query], db_path=rebuilt_aliases, resolver=resolver)["units"][0]
    assert points["unit_id"] == cid


def test_fuzzy_match_on_reviewed_alias_keeps_both_cards(rebuilt_aliases, tmp_path):
    resolver = EntityResolver(db_path=rebuilt_aliases)
    result = tools.get_entity("打击小隊", wiki_root=tmp_path, resolver=resolver)
    assert result["page"] is None
    assert result["resolved_via"]["confidence"] == "ambiguous"
    assert result["resolved_via"]["candidates"] == ["Strike Squad (GK)", "Strike Team (TAU)"]


def test_reviewed_aliases_do_not_expand_to_one_card_in_classic_search(rebuilt_aliases):
    expansions = load_alias_expansions(rebuilt_aliases)
    assert "反击者突击艇" not in expansions
    assert "打击小队" not in expansions
    assert expansions["打击者⼩队"] == "Strike Squad"
