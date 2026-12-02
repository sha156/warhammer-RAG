import json
import sqlite3

from db_compile.blacklibrary import build_blacklibrary_docs, load_zh_detail
from db_compile.source_reconcile import apply_patches, stale_translation_ids
from db_compile.zh_weapons import build_zh_weapon_names
from wiki_engine.build_outputs import build_all_outputs, scan_wiki_pages
from wiki_engine.entity_pages import generate_all
from wiki_engine.lint import run_lint


SOURCE = {"url": "https://example.com/rules.pdf", "page": 7, "sha256": "a" * 64}


def _patch(table, key, before, after):
    return {"table": table, "key": key, "from": before, "to": after, "source": SOURCE}


def _weapon(source_name, strength):
    return {
        "name": source_name, "射程": "12", "攻击次数": "1", "命中": "3+",
        "造伤": strength, "破甲": "-1", "伤害": "1", "skill": ["手枪"],
    }


def test_weapon_stat_revision_uses_the_prior_pairing_input(tmp_path):
    db = tmp_path / "weapons.sqlite"
    with sqlite3.connect(db) as conn:
        conn.executescript("""
            CREATE TABLE units (id TEXT PRIMARY KEY, faction_id TEXT);
            INSERT INTO units VALUES ('unit','SM');
            CREATE TABLE weapons (id TEXT PRIMARY KEY,unit_id TEXT,name_en TEXT,name_zh TEXT,
              range TEXT,a TEXT,bs_ws TEXT,s TEXT,ap TEXT,d TEXT,keywords_json TEXT);
            INSERT INTO weapons VALUES ('bolt','unit','Bolt pistol',NULL,'12','1','3','4','-1','1','[]');
            INSERT INTO weapons VALUES ('las','unit','Laspistol',NULL,'12','1','3','5','-1','1','[]');
            CREATE TABLE unit_zh_detail(canonical_id TEXT, weapons_json TEXT);
        """)
        conn.execute("INSERT INTO unit_zh_detail VALUES ('unit',?)", (json.dumps({
            "射击武器": [_weapon("爆弹手枪", "4"), _weapon("激光手枪", "5")],
        }),))
    manifest = {"patches": [_patch("weapons", {"id": "bolt"}, {"s": "4"}, {"s": "5"}),
                            _patch("weapons", {"id": "las"}, {"s": "5"}, {"s": "4"})]}
    for _ in range(2):
        apply_patches(db, manifest)
        build_zh_weapon_names(db, history_path=tmp_path / "no-history.json")
        with sqlite3.connect(db) as conn:
            assert conn.execute("SELECT id,s,name_zh FROM weapons ORDER BY id").fetchall() == [
                ("bolt", "5", "爆弹手枪"), ("las", "4", "激光手枪"),
            ]


def test_profile_only_revision_keeps_unaffected_chinese_rules(tmp_path):
    db = tmp_path / "translation.sqlite"
    with sqlite3.connect(db) as conn:
        conn.executescript("""
            CREATE TABLE units(id TEXT PRIMARY KEY,name_en TEXT,faction_id TEXT);
            INSERT INTO units VALUES ('stats','Stats','SM'), ('rules','Rules','SM');
            CREATE TABLE models(unit_id TEXT, name TEXT, t TEXT);
            INSERT INTO models VALUES ('stats','Model','4');
            CREATE TABLE abilities(id TEXT PRIMARY KEY,owner_id TEXT,name_en TEXT,text_zh TEXT);
            INSERT INTO abilities VALUES ('ability','rules','Ability','Old effect');
            CREATE TABLE unit_zh_detail(canonical_id TEXT,name_zh TEXT,faction_zh TEXT,
              stats_json TEXT,abilities_json TEXT,weapons_json TEXT,source TEXT);
            CREATE TABLE blacklibrary_detail_identity(canonical_id TEXT,source_id TEXT,
              source_name_en TEXT,source_faction_zh TEXT,canonical_name_en TEXT,faction_id TEXT);
            INSERT INTO blacklibrary_detail_identity VALUES
              ('stats','1','Stats','阵营','Stats','SM'), ('rules','2','Rules','阵营','Rules','SM');
        """)
        for uid in ("stats", "rules"):
            conn.execute("INSERT INTO unit_zh_detail VALUES (?,?,'阵营',?,?,?,'blackforum')", (
                uid, uid, json.dumps([{"unitName": "模型", "t": "4"}]),
                json.dumps([{"name": "旧译文", "value": "译文正文"}]),
                json.dumps({"射击武器": [_weapon("爆弹手枪", "4")]}),
            ))
    before = {doc.metadata["canonical_id"]: doc for doc in build_blacklibrary_docs(db)}
    manifest = {
        "source_date": "2026-09-30", "invalidate_translation_for": ["rules"],
        "invalidate_profile_translation_for": {"stats": ["stats"]},
        "patches": [_patch("models", {"unit_id": "stats", "name": "Model"}, {"t": "4"}, {"t": "5"}),
                    _patch("abilities", {"id": "ability"}, {"text_zh": "Old effect"}, {"text_zh": "New effect"})],
    }
    apply_patches(db, manifest)
    detail = load_zh_detail(db, "stats")
    assert detail["属性"] == [] and detail["能力"] and detail["武器"]
    assert load_zh_detail(db, "rules")["能力"] is None
    after = {doc.metadata["canonical_id"]: doc for doc in build_blacklibrary_docs(db)}
    assert set(after) == {"stats"}
    body = after["stats"].page_content
    assert "旧译文" in body and "爆弹手枪" in body and "T4" not in body
    assert set(stale_translation_ids(db, before)) == {"stats", "rules"}
    assert stale_translation_ids(db, after) == []


def test_stratagem_rename_keeps_one_page_and_the_published_path(tmp_path):
    db = tmp_path / "entities.sqlite"
    wiki = tmp_path / "wiki"
    with sqlite3.connect(db) as conn:
        conn.executescript("""
            CREATE TABLE stratagems(id TEXT,faction TEXT,detachment TEXT,name_zh TEXT,
              name_en TEXT,cp_cost TEXT,phase TEXT,text_zh TEXT,type TEXT);
            INSERT INTO stratagems VALUES ('000009807002','CD','Test',NULL,
              'THIEVES OF PAIN','1','Any phase','<b>EFFECT:</b> Old effect','Strategic Ploy');
            CREATE TABLE enhancements (id TEXT,faction_id TEXT,detachment_name TEXT,
              name TEXT,cost INTEGER,description TEXT);
            CREATE TABLE detachments (id TEXT,faction TEXT,name_zh TEXT,name_en TEXT,
              rule_text TEXT,detachment_name TEXT);
        """)
    generate_all(db, wiki)
    with sqlite3.connect(db) as conn:
        conn.execute("UPDATE stratagems SET name_en='RAPTUROUS AGONY',text_zh='<b>EFFECT:</b> New effect'")
    for _ in range(2):
        generate_all(db, wiki)
        build_all_outputs(wiki)
        pages = [page for page in scan_wiki_pages(wiki) if page.fm.id == '000009807002']
        assert len(pages) == 1
        page = pages[0]
        assert page.source_rel.endswith('/thieves-of-pain.md')
        assert page.fm.name_en == 'RAPTUROUS AGONY' and 'THIEVES OF PAIN' in page.fm.aliases
        assert 'New effect' in page.body
        index = (wiki / 'index.md').read_text(encoding='utf-8')
        assert index.count('RAPTUROUS AGONY') == 1 and 'rapturous-agony.md' not in index


def test_lint_rejects_duplicate_canonical_ids(tmp_path):
    for path in ('one.md', 'two.md'):
        (tmp_path / path).write_text("---\nid: '000009807002'\ntype: stratagem\n---\n# Example\n", encoding='utf-8')
    (tmp_path / 'index.md').write_text('# Index\n', encoding='utf-8')
    issues = [issue for issue in run_lint(tmp_path).issues if issue.rule == 'duplicate-id']
    assert len(issues) == 1
    assert issues[0].severity == 'error'
    assert all(value in issues[0].message for value in ('000009807002', 'one.md', 'two.md'))
