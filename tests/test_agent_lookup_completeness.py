"""Identity and inventory lookups must preserve faction and coverage boundaries."""
import json
import sqlite3

import pytest

from agent import tools
from db_compile.entity_resolver import EntityResolver


def test_resolved_candidate_opens_canonical_page_not_same_name_sibling(tmp_path):
    wiki = tmp_path / "wiki"
    wiki.mkdir()
    (wiki / "index.md").write_text(
        "### Alpha\n| unit | [Commander](wrong.md) | | - |\n"
        "### Beta\n| unit | [Translated commander](right.md) | | - |\n",
        encoding="utf-8",
    )
    for filename, uid, faction in [("wrong.md", "101", "A"), ("right.md", "202", "B")]:
        (wiki / filename).write_text(
            f"---\nid: '{uid}'\nname_en: Commander\nfaction: {faction}\ntype: unit\n---\n\n{faction} rules",
            encoding="utf-8",
        )
    terms = tmp_path / "terms.json"
    terms.write_text(json.dumps({"pairs": [
        {"zh": "Old title", "en": "Commander", "canonical_id": "202", "faction_id": "B"},
        {"zh": "Other title", "en": "Commander", "canonical_id": "101", "faction_id": "A"},
    ]}), encoding="utf-8")
    app = tmp_path / "app.py"
    app.write_text("UNIT_ALIASES = {}", encoding="utf-8")
    resolver = EntityResolver(terms_path=terms, app_path=app)
    result = tools.get_entity("Commander (B)", wiki_root=wiki, resolver=resolver, app_path=app)
    assert result["found"]
    assert result["page"].fm.id == "202"
    assert result["page"].fm.faction == "B"
    # Canonical IDs must work too; the documented argument permits them.
    assert tools.get_entity("202", wiki_root=wiki, resolver=resolver, app_path=app)["page"].fm.id == "202"
    # Once the matching page is absent, do not substitute the other faction.
    (wiki / "right.md").unlink()
    missing = tools.get_entity("Commander (B)", wiki_root=wiki, resolver=resolver, app_path=app)
    assert not missing["found"] and missing["page"] is None


@pytest.fixture
def catalogue(tmp_path):
    path = tmp_path / "units.sqlite"
    with sqlite3.connect(path) as conn:
        conn.executescript("""
            CREATE TABLE factions(id TEXT, name TEXT);
            CREATE TABLE units(id TEXT, faction_id TEXT, name_en TEXT, name_zh TEXT, points_json TEXT);
            CREATE TABLE official_mfm_points(faction_slug TEXT, kind TEXT, unit_name TEXT,
                source_url TEXT, fetched_at TEXT);
            INSERT INTO factions VALUES ('TL', 'Adeptus Titanicus'), ('ORK', 'Orks');
        """)
        for uid, name, current in [("1", "Warhound Titan", True), ("2", "Reaver Titan", True), ("3", "Old Titan", False)]:
            conn.execute("INSERT INTO units VALUES (?, 'TL', ?, NULL, ?)",
                         (uid, name, json.dumps({"mfm": {"current": current}})))
        for slug, kind, name in [("titan-legions", "unit", "WARHOUND TITAN"),
                                 ("titan-legions", "unit", "WARHOUND TITAN"),
                                 ("titan-legions", "unit", "REAVER TITAN"),
                                 ("titan-legions", "unit", "SOURCE ONLY TITAN"),
                                 ("titan-legions", "enhancement", "Example upgrade")]:
            conn.execute("INSERT INTO official_mfm_points VALUES (?,?,?,?,?)",
                         (slug, kind, name, "https://example.invalid/points", "2026-09-14"))
    return path


def test_inventory_counts_all_current_rows_but_not_tiers_or_missing_datasheets(catalogue):
    result = tools.list_faction_units("Adeptus Titanicus", db_path=catalogue, limit=1)
    assert result["found"]
    assert result["database_count"] == 2
    assert result["returned"] == 1 and result["next_offset"] == 1
    assert result["official_pages"][0]["unit_count"] == 3
    assert "SOURCE ONLY TITAN" in result["official_pages"][0]["unit_names"]
    assert result["scope"] == "current_database_datasheets"
    shared = result["shared_datasheets"]
    assert shared["aliases"]["chaos warlord titan"] == "warlord titan"
    assert shared["source"]["page"] == 2
    assert "published points" in shared["source"]["rule"]
    second = tools.list_faction_units("泰坦军团", db_path=catalogue, offset=1, limit=1)
    assert second["database_count"] == 2 and second["next_offset"] is None
    assert second["units"][0]["id"] != result["units"][0]["id"]


def test_inventory_unknown_faction_and_missing_db_do_not_claim_zero(catalogue, tmp_path):
    assert not tools.list_faction_units("Invented Army", db_path=catalogue)["found"]
    missing = tmp_path / "absent.sqlite"
    assert not tools.list_faction_units("TL", db_path=missing)["found"]
    assert not missing.exists()


@pytest.mark.parametrize("kwargs", [{"offset": -1}, {"limit": 51}, {"limit": True}, {"offset": "0"}])
def test_inventory_rejects_invalid_pagination(catalogue, kwargs):
    assert tools.list_faction_units("TL", db_path=catalogue, **kwargs)["param_error"]


def test_inventory_wire_result_keeps_every_returned_row():
    from agent.llm_client import _render_loop_message
    rows = [{"id": str(n), "name_en": "Long unit name " * 12} for n in range(50)]
    result = {"database_count": 70, "returned": 50, "next_offset": 50, "units": rows}
    wire = _render_loop_message({"role": "tool", "name": "list_faction_units", "content": result})
    assert len(wire["content"]) > 4000
    assert json.loads(wire["content"].split("\n", 1)[1]) == result


def test_duplicate_canonical_ids_fail_closed(tmp_path):
    from wiki_engine.operations.query_op import find_entity_by_id, load_index
    (tmp_path / "index.md").write_text(
        "| unit | [One](one.md) | | - |\n| unit | [Two](two.md) | | - |\n", encoding="utf-8")
    for filename in ["one.md", "two.md"]:
        (tmp_path / filename).write_text("---\nid: '202'\ntype: unit\n---\n\nExample", encoding="utf-8")
    assert find_entity_by_id("202", load_index(tmp_path), tmp_path) is None


def test_merged_card_source_scope_survives_wire_packing(tmp_path):
    from agent.llm_client import _render_loop_message

    (tmp_path / "index.md").write_text(
        "| unit | [Commander](commander.md) | | - |\n", encoding="utf-8")
    (tmp_path / "commander.md").write_text(
        "---\nid: '202'\nname_en: Commander\ntype: unit\n"
        "version:\n  source: official-db\nsources:\n"
        "- book: Keyword patch\n  pages: [23]\n---\n\n" + "Weapon rows\n" * 800,
        encoding="utf-8")
    # The generic fixture name can match real commander variants in the native DB.
    result = tools.get_entity("Commander", wiki_root=tmp_path, resolver=EntityResolver())
    assert result["page"].fm.sources[0]["pages"] == [23]
    wire = _render_loop_message({"role": "tool", "name": "get_entity", "content": result})
    assert "中间省略" not in wire["content"]
    assert result["source_scope"] in wire["content"]
    # The oversized page is cut at a line boundary and the cut is disclosed, not dropped.
    body = json.loads(wire["content"].split("\n", 1)[1])
    note = body["_truncated_fields"]["page"]
    assert note["omitted_lines"] > 0 and "get_entity" in note["requery"]
    assert body["page"].startswith("---\nid: '202'") and "_omitted_fields" not in body
    assert "不是逐字段出处" in result["source_scope"]


def test_canonical_lookup_observes_regeneration_and_rejects_outside_paths(tmp_path):
    from wiki_engine.operations.query_op import find_entity_by_id, load_index

    root = tmp_path / "wiki"
    root.mkdir()
    (root / "index.md").write_text(
        "| unit | [One](one) | | - |\n| unit | [Outside](../outside.md) | | - |\n"
        "| unit | [Missing](absent/page.md) | | - |\n", encoding="utf-8")
    page = "---\nid: '202'\ntype: unit\n---\n\n"
    (root / "one.md").write_text(page + "Before", encoding="utf-8")
    (tmp_path / "outside.md").write_text(page + "Outside", encoding="utf-8")
    index = load_index(root)
    assert "Before" in find_entity_by_id("202", index, root).to_markdown()
    (root / "one.md").write_text(page + "After", encoding="utf-8")
    assert "After" in find_entity_by_id("202", index, root).to_markdown()
    (root / "one.md").unlink()
    assert find_entity_by_id("202", index, root) is None


def test_canonical_lookup_rejects_symlink_escape(tmp_path):
    from wiki_engine.operations.query_op import find_entity_by_id, load_index

    root = tmp_path / "wiki"
    root.mkdir()
    outside = tmp_path / "outside.md"
    outside.write_text("---\nid: '202'\ntype: unit\n---\n\nOutside", encoding="utf-8")
    try:
        (root / "link.md").symlink_to(outside)
    except OSError:
        pytest.skip("Creating symlinks requires host permission")
    (root / "index.md").write_text(
        "| unit | [Linked](link) | | - |\n", encoding="utf-8")
    assert find_entity_by_id("202", load_index(root), root) is None


def test_exact_resolver_hit_precedes_a_distinct_wiki_title_substring(tmp_path):
    (tmp_path / 'index.md').write_text(
        '| unit | [Commander Veteran](veteran.md) | | - |\n'
        '| unit | [指挥官](commander.md) | | - |\n', encoding='utf-8')
    for filename, uid, title in [('veteran.md', '101', 'Commander Veteran'),
                                 ('commander.md', '202', 'Commander')]:
        (tmp_path / filename).write_text(
            f"---\nid: '{uid}'\nname_en: {title}\ntype: unit\n---\n\nAbilities.",
            encoding='utf-8')
    terms = tmp_path / 'terms.json'
    terms.write_text(json.dumps({'pairs': [{'en': 'Commander', 'zh': '指挥官',
                                            'canonical_id': '202', 'faction_id': 'A'}]}),
                     encoding='utf-8')
    resolver = EntityResolver(terms_path=terms, app_path=tmp_path / 'absent.py')
    result = tools.get_entity('Commander', wiki_root=tmp_path, resolver=resolver)
    assert result['page'].fm.id == '202'


def _title_fixture(tmp_path, rows):
    lines = []
    for filename, uid, title, kind in rows:
        lines.append(f'| {kind} | [{title}]({filename}) | | - |')
        (tmp_path / filename).write_text(
            f"---\nid: '{uid}'\ntype: {kind}\n---\n\nBody.", encoding='utf-8')
    (tmp_path / 'index.md').write_text('\n'.join(lines) + '\n', encoding='utf-8')
    terms = tmp_path / 'terms.json'
    terms.write_text(json.dumps({'pairs': []}), encoding='utf-8')
    return EntityResolver(terms_path=terms, app_path=tmp_path / 'absent.py')


def test_unique_title_substring_is_found_and_declared(tmp_path):
    resolver = _title_fixture(tmp_path, [('s.md', 'strat-1', '沸血术', 'stratagem'),
                                         ('o.md', 'strat-2', '铁壁', 'stratagem')])
    result = tools.get_entity('沸血', wiki_root=tmp_path, resolver=resolver)
    assert result['found'] is True
    assert result['page'].fm.id == 'strat-1'
    assert result['resolved_via']['match'] == 'unique_title_substring'
    assert tools._FUZZY_DECLARE_NOTE in result['note']


def test_several_containing_titles_are_reported_not_picked(tmp_path):
    resolver = _title_fixture(tmp_path, [('a.md', 'u1', 'Captain Tycho', 'unit'),
                                         ('b.md', 'u2', 'Captain Sicarius', 'unit')])
    result = tools.get_entity('Captain', wiki_root=tmp_path, resolver=resolver)
    assert result['found'] is False and result['page'] is None
    assert 'Captain Tycho' in result['note'] and 'Captain Sicarius' in result['note']


@pytest.mark.parametrize(('query', 'title'), [
    ('Blast', 'Kustom Boosta-blasta'),
    ('Pulse', 'Repulse'),
    ('TL-4', 'TL-4Ø9'),
    ('增援', '撤退并增援'),
])
def test_unique_title_requires_word_boundaries_and_coverage(tmp_path, query, title):
    resolver = _title_fixture(tmp_path, [('s.md', 'strat-1', title, 'stratagem')])
    result = tools.get_entity(query, wiki_root=tmp_path, resolver=resolver)
    assert result['found'] is False and result['page'] is None


@pytest.mark.parametrize(('query', 'title', 'kind'), [
    ('Bosses', 'Brute Bosses', 'detachment'),
    ('水虎鱼', '(TX4)水虎鱼', 'unit'),
])
def test_useful_unique_title_substrings_still_resolve(tmp_path, query, title, kind):
    resolver = _title_fixture(tmp_path, [('page.md', 'target', title, kind)])
    result = tools.get_entity(query, wiki_root=tmp_path, resolver=resolver)
    assert result['page'].fm.id == 'target'
    assert result['resolved_via']['match'] == 'unique_title_substring'


@pytest.mark.parametrize(('query', 'title'), [
    (' close-quarters ', 'Close-Quarters Barrage'),
    ('近距离', '近距离轰击'),
])
def test_weapon_keyword_names_do_not_select_containing_titles(tmp_path, query, title):
    resolver = _title_fixture(tmp_path, [('s.md', 'strat-1', title, 'stratagem')])
    (tmp_path / 'indexes').mkdir()
    (tmp_path / 'indexes' / 'keywords.json').write_text(json.dumps({'items': [
        {'base': 'CLOSE-QUARTERS', 'nameZh': '近距离', 'params': []},
    ]}), encoding='utf-8')
    result = tools.get_entity(query, wiki_root=tmp_path, resolver=resolver)
    assert result['found'] is False and result['page'] is None
    assert tools.get_entity(title, wiki_root=tmp_path, resolver=resolver)['found'] is True


def test_core_rule_alias_does_not_select_containing_title(tmp_path):
    resolver = _title_fixture(tmp_path, [('s.md', 'strat-1', '支援炮击', 'stratagem')])
    (tmp_path / 'core-rules').mkdir()
    (tmp_path / 'core-rules' / 'support.md').write_text(
        '---\nid: support\nname_zh: 辅助\nname_en: Support\naliases: [支援]\n'
        'type: core-rule\n---\n\nRule text.', encoding='utf-8')
    result = tools.get_entity('支援', wiki_root=tmp_path, resolver=resolver)
    assert result['found'] is False and result['page'] is None


def test_translated_page_with_exact_english_name_blocks_fragment(tmp_path):
    resolver = _title_fixture(tmp_path, [
        ('blind-grenades.md', 'strat-1', '致盲手雷', 'stratagem'),
        ('rigged-blind-grenades.md', 'enh-1', 'Rigged Blind Grenades', 'enhancement'),
    ])
    (tmp_path / 'blind-grenades.md').write_text(
        '---\nid: strat-1\nname_en: Blind Grenades\nname_zh: 致盲手雷\n'
        'type: stratagem\n---\n\nRule text.', encoding='utf-8')
    result = tools.get_entity('Blind Grenades', wiki_root=tmp_path, resolver=resolver)
    assert result['found'] is False and result['page'] is None


def test_multiple_title_hint_survives_resolver_near_miss(tmp_path):
    _title_fixture(tmp_path, [('a.md', 'strat-1', 'Green Tide', 'stratagem'),
                              ('b.md', 'strat-2', 'Rising Tide', 'stratagem')])
    terms = tmp_path / 'terms.json'
    terms.write_text(json.dumps({'pairs': [
        {'en': 'Raider', 'zh': '劫掠者', 'canonical_id': '202', 'faction_id': 'A'},
    ]}), encoding='utf-8')
    resolver = EntityResolver(terms_path=terms, app_path=tmp_path / 'absent.py')
    result = tools.get_entity('Tide', wiki_root=tmp_path, resolver=resolver)
    assert result['found'] is False and result['page'] is None
    assert result['suggestions'] == ['RAIDER']
    assert tools._RESOLVER_NEAR_MISS_NOTE in result['note']
    assert 'Green Tide' in result['note'] and 'Rising Tide' in result['note']
