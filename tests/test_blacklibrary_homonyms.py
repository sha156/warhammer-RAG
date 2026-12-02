import json
import sqlite3
from contextlib import closing

import pytest

from agent import tools
from db_compile.entity_resolver import EntityResolver
from db_compile.schema import ALL_DDL
from db_compile.update import UpdateConfig, stage_aliases_blackforum, stage_zh_details
from wiki_engine.models import WikiPage, WikiPageFrontmatter


_VEHICLES = (
    ("000002640", "000002723", "Rhino", "犀牛装甲车", "犀牛装甲车"),
    ("000002637", "000002714", "Predator Annihilator", "歼灭者型猎食者坦克", "歼灭者型掠食者坦克"),
    ("000002636", "000002715", "Predator Destructor", "破坏者型猎食者坦克", "破坏者型掠食者坦克"),
)
_SISTERS = "战斗修女小队"
_SISTERS_CARDS = {("000000903", "AS"), ("000003818", "AoI")}


@pytest.fixture
def compilation(tmp_path):
    db = tmp_path / "copy.sqlite"
    inventory = []
    with closing(sqlite3.connect(db)) as conn, conn:
        for ddl in ALL_DDL:
            conn.executescript(ddl)
        conn.executemany("INSERT INTO factions (id, name) VALUES (?, ?)", [
            ("AS", "Adepta Sororitas"), ("AoI", "Imperial Agents"),
            ("SM", "Space Marines"), ("WE", "World Eaters"), ("CSM", "Chaos Space Marines"),
        ])

        def add_card(cid, faction, en, zh):
            conn.execute("INSERT INTO datasheets (id, faction_id, name) VALUES (?, ?, ?)",
                         (cid, faction, en))
            conn.execute("INSERT INTO units (id, faction_id, name_en, points_json) VALUES (?, ?, ?, ?)",
                         (cid, faction, en, '{"points": 100}'))
            inventory.append({"unitEnglishName": en, "unitName": zh})

        for we, sm, en, bare, source in _VEHICLES:
            # The generic Chaos name appears before the Space Marines spelling.
            add_card(we, "WE", "Chaos " + en, bare)
            add_card(sm, "SM", en, bare)
            inventory.append({"unitEnglishName": "World Eaters " + en, "unitName": "吞世者" + source})
        add_card("000000956", "CSM", "Chaos Rhino", "犀牛装甲车")
        add_card("000000903", "AS", "Battle Sisters Squad", _SISTERS)
        add_card("000003818", "AoI", "Sisters of Battle Squad", _SISTERS)
        add_card("000002791", "SM", "Repulsor", "反击者突击艇")
        add_card("000002790", "SM", "Repulsor Executioner", "反击者突击艇")
    cache = tmp_path / "units.json"
    cache.write_text(json.dumps(inventory, ensure_ascii=False), encoding="utf-8")
    cfg = UpdateConfig(db=db, blacklibrary_cache=cache,
                       blacklibrary_details=tmp_path / "details.json", offline=True)
    assert stage_aliases_blackforum(cfg).ok
    assert stage_zh_details(cfg).ok
    return cfg


@pytest.mark.parametrize("we, sm, en, bare, source", _VEHICLES)
def test_world_eaters_and_space_marines_have_distinct_names(compilation, we, sm, en, bare, source):
    db = compilation.db
    resolver = EntityResolver(db_path=db)
    for name, cid in (("吞世者" + source, we), ("吞世者" + bare, we), (bare, sm), (source, sm)):
        result = resolver.resolve(name)
        assert (result.canonical_id, result.confidence) == (cid, "exact")
    with closing(sqlite3.connect(db)) as conn:
        assert conn.execute("SELECT name_zh FROM units WHERE id=?", (we,)).fetchone() == ("吞世者" + source,)
        if en == "Rhino":
            assert conn.execute("SELECT name_zh FROM units WHERE id='000000956'").fetchone() == (bare,)


@pytest.mark.parametrize("we, sm, en, bare, source", _VEHICLES)
def test_get_entity_uses_canonical_vehicle_id_with_colliding_wiki_titles(
    compilation, tmp_path, monkeypatch, we, sm, en, bare, source,
):
    wiki = tmp_path / "wiki"
    wiki.mkdir()
    index = []
    # Put the rival page first and reuse the stale bare title for World Eaters.
    for cid, faction, name in (("000001022", "千子", "Chaos " + en),
                               (sm, "星际战士", en), (we, "吞世者", "Chaos " + en)):
        page = WikiPage(
            fm=WikiPageFrontmatter(id=cid, type="unit", faction=faction, name_en=name, name_zh=bare),
            body=bare,
        )
        filename = f"{cid}.md"
        (wiki / filename).write_text(page.to_markdown(), encoding="utf-8")
        index.extend((f"### {faction}", f"| unit | [{bare}]({filename}) | - | - |"))
    (wiki / "index.md").write_text("\n".join(index), encoding="utf-8")

    resolver = EntityResolver(db_path=compilation.db)
    monkeypatch.setattr(tools, "_get_default_resolver", lambda: resolver)
    for query, expected_id in ((bare, sm), ("吞世者" + source, we), ("吞世者" + bare, we)):
        result = tools.get_entity(query, wiki_root=wiki, resolver=resolver)
        assert result["found"] is True
        assert result["page"].fm.id == expected_id
        assert tools.search_wiki(query, wiki_root=wiki)["page"].fm.id == expected_id

    (wiki / f"{sm}.md").unlink()
    assert tools.get_entity(bare, wiki_root=wiki, resolver=resolver)["page"] is None
    assert tools.search_wiki(bare, wiki_root=wiki)["page"] is None


def test_sisters_bare_query_discloses_both_identities(compilation, tmp_path, monkeypatch):
    db = compilation.db
    resolver = EntityResolver(db_path=db)
    assert resolver.resolve(_SISTERS).canonical_id == "000000903"
    resolved = tools.entity_resolver(_SISTERS, resolver=resolver)
    assert resolved["confidence"] == "ambiguous" and resolved["canonical_id"] is None
    sheet = tools.get_datasheet(_SISTERS, db_path=db, resolver=resolver)
    assert sheet["reason"] == "ambiguous" and sheet["datasheet"] is None
    page = tools.get_entity(_SISTERS, wiki_root=tmp_path, resolver=resolver)
    assert page["resolved_via"]["confidence"] == "ambiguous" and page["page"] is None
    monkeypatch.setattr(tools, "_get_default_resolver", lambda: resolver)
    search = tools.search_wiki(_SISTERS, wiki_root=tmp_path)
    assert search["resolved_via"]["confidence"] == "ambiguous" and search["page"] is None
    points = tools.calc_points([_SISTERS], db_path=db, resolver=resolver)["units"][0]
    assert points["ambiguous"] and points["points"] is None
    for candidates in (resolved["candidates_preview"], sheet["candidates_preview"],
                       page["resolved_via"]["candidates_preview"],
                       search["resolved_via"]["candidates_preview"], points["same_name_other_factions"]):
        assert {(row["unit_id"], row["faction"]) for row in candidates} == _SISTERS_CARDS


@pytest.mark.parametrize("qualifier, cid", [
    ("AS", "000000903"), ("AoI", "000003818"),
    ("Adepta Sororitas", "000000903"), ("Imperial Agents", "000003818"),
])
def test_sisters_faction_qualified_query_resolves_exactly(compilation, qualifier, cid):
    db = compilation.db
    resolver = EntityResolver(db_path=db)
    query = f"{_SISTERS}（{qualifier}）"
    result = tools.entity_resolver(query, resolver=resolver)
    assert (result["canonical_id"], result["confidence"]) == (cid, "exact")
    assert tools.get_datasheet(query, db_path=db, resolver=resolver)["datasheet"]["unit_id"] == cid


def test_contained_same_faction_collision_keeps_its_first_match(compilation):
    result = EntityResolver(db_path=compilation.db).resolve("反击者突击艇")
    assert (result.canonical_id, result.confidence) == ("000002791", "exact")
