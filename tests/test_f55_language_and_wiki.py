import hashlib
import json
import sqlite3
from contextlib import closing

import pytest

from db_compile import update
from db_compile.blacklibrary import build_blacklibrary_docs, load_zh_detail
from db_compile.source_reconcile import apply_patches, stale_translation_ids
from db_compile.zh_weapons import build_zh_weapon_names
from wiki_engine._io import load_gen_hashes, save_gen_hashes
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


@pytest.fixture
def pistol_revision(tmp_path):
    db = tmp_path / "weapons.sqlite"
    raw = json.dumps({"射击武器": [_weapon("爆弹手枪", "4"), _weapon("激光手枪", "5")]})
    with closing(sqlite3.connect(db)) as conn, conn:
        conn.executescript("""
            CREATE TABLE units (id TEXT PRIMARY KEY, faction_id TEXT);
            INSERT INTO units VALUES ('unit','SM');
            CREATE TABLE weapons (id TEXT PRIMARY KEY,unit_id TEXT,name_en TEXT,name_zh TEXT,
              range TEXT,a TEXT,bs_ws TEXT,s TEXT,ap TEXT,d TEXT,keywords_json TEXT);
            INSERT INTO weapons VALUES ('bolt','unit','Bolt pistol',NULL,'12','1','3','4','-1','1','[]');
            INSERT INTO weapons VALUES ('las','unit','Laspistol',NULL,'12','1','3','5','-1','1','[]');
            CREATE TABLE unit_zh_detail(canonical_id TEXT, weapons_json TEXT);
        """)
        conn.execute("INSERT INTO unit_zh_detail VALUES ('unit',?)", (raw,))
    manifest = {"patches": [_patch("weapons", {"id": "bolt"}, {"s": "4"}, {"s": "5"}),
                            _patch("weapons", {"id": "las"}, {"s": "5"}, {"s": "4"})]}
    for patch in manifest["patches"]:
        patch["zh_weapon_capture_sha256"] = hashlib.sha256(raw.encode("utf-8")).hexdigest()
    return db, manifest


def _pistol_names(db):
    with closing(sqlite3.connect(db)) as conn:
        return conn.execute("SELECT id,s,name_zh FROM weapons ORDER BY id").fetchall()


def test_weapon_stat_revision_uses_the_prior_pairing_input(tmp_path, pistol_revision):
    db, manifest = pistol_revision
    for _ in range(2):
        apply_patches(db, manifest)
        build_zh_weapon_names(db, history_path=tmp_path / "no-history.json")
        assert _pistol_names(db) == [("bolt", "5", "爆弹手枪"), ("las", "4", "激光手枪")]


@pytest.mark.parametrize("entry", [update.restore_authority_layers, update.run_update])
def test_weapon_reference_write_failure_rolls_back_official_restore(
        tmp_path, monkeypatch, pistol_revision, entry):
    db, manifest = pistol_revision
    with closing(sqlite3.connect(db)) as conn, conn:
        conn.executescript("""
            CREATE TABLE abilities (id TEXT PRIMARY KEY, text_zh TEXT);
            INSERT INTO abilities VALUES ('legacy', 'Original wording');
            CREATE TABLE official_weapon_pairing_references (
                weapon_id TEXT PRIMARY KEY, prior_json TEXT NOT NULL, current_json TEXT NOT NULL);
            CREATE TRIGGER reject_las_reference BEFORE INSERT ON official_weapon_pairing_references
            WHEN NEW.weapon_id = 'las' BEGIN
                SELECT RAISE(ABORT, 'weapon reference write failed');
            END;
        """)
    source_manifest = tmp_path / "source.json"
    source_manifest.write_text(json.dumps(manifest), encoding="utf-8")
    fp_rules = tmp_path / "fp-rules.json"
    fp_rules.write_text(json.dumps({"text_patches": [
        {"table": "abilities", "id": "legacy", "column": "text_zh",
         "from_text": "Original wording", "to_text": "Corrected wording"}
    ]}), encoding="utf-8")
    if entry is update.run_update:
        # Start after the network and CSV rebuild stages, using the fixture database.
        monkeypatch.setattr(update, "_PIPELINE", update._PIPELINE[3:])
    before = db.read_bytes()

    report = entry(update.UpdateConfig(db=db, fp_errata=tmp_path / "no-errata.json",
                                       fp_rules=fp_rules, source_reconcile_manifest=source_manifest))

    assert report.aborted_at == "stage_source_reconcile"
    assert report.stages[-2].detail["text_applied"] == 1
    assert "weapon reference write failed" in report.stages[-1].summary
    # The earlier official rule, both weapon edits, the first reference write,
    # and the reference column migration must all be rolled back.
    assert db.read_bytes() == before


@pytest.mark.parametrize("refresh_before_first_apply", [False, True])
def test_refreshed_chinese_capture_cannot_reuse_prior_weapon_profiles(
        tmp_path, pistol_revision, refresh_before_first_apply):
    db, manifest = pistol_revision
    history = tmp_path / "no-history.json"
    if not refresh_before_first_apply:
        apply_patches(db, manifest)
        build_zh_weapon_names(db, history_path=history)
        assert _pistol_names(db) == [("bolt", "5", "爆弹手枪"), ("las", "4", "激光手枪")]
    fresh = json.dumps({"射击武器": [_weapon("爆弹手枪", "5"), _weapon("激光手枪", "4")]})
    with closing(sqlite3.connect(db)) as conn, conn:
        conn.execute("UPDATE unit_zh_detail SET weapons_json=?", (fresh,))
    apply_patches(db, manifest)
    assert apply_patches(db, manifest)["already"] == 2
    report = build_zh_weapon_names(db, history_path=history)
    assert _pistol_names(db) == [("bolt", "5", None), ("las", "4", None)]
    assert report["reviewed_weapon_profiles_english"] == ["bolt", "las"]


def test_reviewed_capture_cannot_override_official_row_drift(tmp_path, pistol_revision):
    db, manifest = pistol_revision
    apply_patches(db, manifest)
    with closing(sqlite3.connect(db)) as conn, conn:
        conn.execute("UPDATE weapons SET s='6' WHERE id='bolt'")
    build_zh_weapon_names(db, history_path=tmp_path / "no-history.json")
    assert _pistol_names(db) == [("bolt", "6", None), ("las", "4", None)]


def test_unbound_weapon_reference_needs_explicit_review_to_be_adopted(tmp_path, pistol_revision):
    db, manifest = pistol_revision
    legacy = {"patches": [{k: v for k, v in patch.items() if k != "zh_weapon_capture_sha256"}
                          for patch in manifest["patches"]]}
    history = tmp_path / "no-history.json"
    apply_patches(db, legacy)
    build_zh_weapon_names(db, history_path=history)
    assert _pistol_names(db) == [("bolt", "5", None), ("las", "4", None)]
    assert apply_patches(db, manifest)["already"] == 2
    build_zh_weapon_names(db, history_path=history)
    assert _pistol_names(db) == [("bolt", "5", "爆弹手枪"), ("las", "4", "激光手枪")]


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


def test_reviewed_withdrawal_only_changes_exact_broad_guard(tmp_path):
    db = tmp_path / "guard.sqlite"
    with closing(sqlite3.connect(db)) as conn, conn:
        conn.executescript("""
            CREATE TABLE units(id TEXT PRIMARY KEY);
            INSERT INTO units VALUES ('obsolete'), ('earlier'), ('independent'), ('later'), ('kept');
            CREATE TABLE official_rule_revisions(unit_id TEXT PRIMARY KEY, source_date TEXT);
            INSERT INTO official_rule_revisions VALUES ('independent','2026-08-31'), ('later','2026-10-01');
        """)
    earlier = {"source_date": "2026-09-14", "patches": [], "invalidate_translation_for": ["earlier"]}
    broad = {"source_date": "2026-09-30", "patches": [],
             "invalidate_translation_for": ["obsolete", "earlier", "kept"]}
    apply_patches(db, manifests=[earlier, broad])
    narrow = {**broad, "invalidate_translation_for": ["kept"],
              "withdraw_translation_for": ["obsolete", "earlier", "independent", "later"]}
    for _ in range(2):
        apply_patches(db, manifests=[earlier, narrow])
        with closing(sqlite3.connect(db)) as conn:
            assert dict(conn.execute("SELECT unit_id,source_date FROM official_rule_revisions")) == {
                "earlier": "2026-09-14", "independent": "2026-08-31",
                "later": "2026-10-01", "kept": "2026-09-30",
            }


@pytest.fixture
def stratagem_wiki(tmp_path):
    db = tmp_path / "entities.sqlite"
    wiki = tmp_path / "wiki"
    with closing(sqlite3.connect(db)) as conn, conn:
        conn.executescript("""
            CREATE TABLE stratagems(id TEXT,faction TEXT,detachment TEXT,name_zh TEXT,
              name_en TEXT,cp_cost TEXT,phase TEXT,text_zh TEXT,type TEXT);
            INSERT INTO stratagems VALUES ('000009807002','CD','Test',NULL,
              'THIEVES OF PAIN','1','Any phase','<b>EFFECT:</b> Old effect','Strategic Ploy');
            CREATE TABLE enhancements (id TEXT,faction_id TEXT,detachment_name TEXT,
              name TEXT,cost INTEGER,description TEXT,detachment_id TEXT);
            CREATE TABLE detachments (id TEXT,faction TEXT,name_zh TEXT,name_en TEXT,
              rule_text TEXT,detachment_name TEXT);
        """)
    generate_all(db, wiki)
    return db, wiki


def test_stratagem_rename_keeps_one_page_and_the_published_path(stratagem_wiki):
    db, wiki = stratagem_wiki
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


def _stratagem_paths(wiki):
    return {page.fm.id: page.source_rel for page in scan_wiki_pages(wiki)
            if page.fm.type == "stratagem"}


def test_reused_title_does_not_move_the_existing_path_owner(stratagem_wiki):
    db, wiki = stratagem_wiki
    with closing(sqlite3.connect(db)) as conn, conn:
        conn.execute("UPDATE stratagems SET id='1', name_en='ALPHA'")
        conn.execute("INSERT INTO stratagems VALUES "
                     "('2','CD','Test',NULL,'BETA','1','Any phase','Rule','Strategic Ploy')")
    # Start with only the two published identities used in the reproduction.
    wiki = wiki.with_name("title-reuse")
    generate_all(db, wiki)
    original = _stratagem_paths(wiki)
    with closing(sqlite3.connect(db)) as conn, conn:
        conn.execute("UPDATE stratagems SET name_en=CASE id WHEN '1' THEN 'BETA' ELSE 'GAMMA' END")
    for _ in range(2):
        assert generate_all(db, wiki)["conflicts"] == []
        assert _stratagem_paths(wiki) == original


def test_unregistered_identity_does_not_gain_a_duplicate_on_rename(stratagem_wiki):
    db, wiki = stratagem_wiki
    old = _stratagem_paths(wiki)["000009807002"]
    original = (wiki / old).read_bytes()
    hashes = load_gen_hashes(wiki)
    del hashes[old]
    save_gen_hashes(wiki, hashes)
    with closing(sqlite3.connect(db)) as conn, conn:
        conn.execute("UPDATE stratagems SET name_en='GAMMA'")
    report = generate_all(db, wiki)
    assert [p.source_rel for p in scan_wiki_pages(wiki) if p.fm.id == "000009807002"] == [old]
    assert report["conflicts"] == [old]
    assert (wiki / old).read_bytes() == original
    assert old not in load_gen_hashes(wiki)


@pytest.mark.parametrize("frontmatter", ["---\nid: '4'\ntype: stratagem\nname_en: HAND\n---\n", ""])
def test_unregistered_occupied_slug_is_preserved_and_reported(stratagem_wiki, frontmatter):
    db, wiki = stratagem_wiki
    parent = (wiki / _stratagem_paths(wiki)["000009807002"]).parent
    hand = parent / "delta.md"
    hand.write_text(frontmatter + "# Custom content\n", encoding="utf-8")
    original = hand.read_bytes()
    with closing(sqlite3.connect(db)) as conn, conn:
        conn.execute("INSERT INTO stratagems VALUES "
                     "('3','CD','Test',NULL,'DELTA','1','Any phase','Rule','Strategic Ploy')")
    report = generate_all(db, wiki)
    assert hand.read_bytes() == original
    assert report["conflicts"] == [hand.relative_to(wiki).as_posix()]
    assert _stratagem_paths(wiki)["3"].endswith("/delta-2.md")


def test_lint_accepts_same_named_fallback_detachments_across_factions(stratagem_wiki):
    db, wiki = stratagem_wiki
    with closing(sqlite3.connect(db)) as conn, conn:
        conn.execute("INSERT INTO stratagems VALUES "
                     "('2','SM','Test',NULL,'BETA','1','Any phase','Rule','Strategic Ploy')")
    generate_all(db, wiki)
    build_all_outputs(wiki)

    pages = {page.source_rel: page.fm.id for page in scan_wiki_pages(wiki)
             if page.fm.type == 'detachment'}
    assert pages == {
        'factions/混沌恶魔/detachments/test.md': 'container-test',
        'factions/星际战士/detachments/test.md': 'container-test',
    }
    errors = [issue for issue in run_lint(wiki, auto_fix=False).issues
              if issue.severity == 'error']
    assert errors == []


def test_renamed_enhancement_keeps_its_slug_alias_on_regeneration(stratagem_wiki):
    db, wiki = stratagem_wiki
    with closing(sqlite3.connect(db)) as conn, conn:
        conn.executemany("INSERT INTO enhancements VALUES (?, ?, ?, ?, ?, ?, NULL)", [
            ('000010364004', 'GK', 'Augurium Task Force', 'One Foot in the Future', 15, 'Rule'),
            ('000010449001', 'AE', 'Fateful Performance', 'A Foot in the Future', 15, 'Rule'),
        ])

    canonical = 'factions/灰骑士/enhancements/one-foot-in-the-future.md'
    aeldari = 'factions/艾达灵族/enhancements/a-foot-in-the-future.md'
    for _ in range(2):
        assert generate_all(db, wiki)['conflicts'] == []
        enhancements = {p.source_rel: p.fm.aliases for p in scan_wiki_pages(wiki)
                        if p.fm.type == 'enhancement'}
        assert enhancements == {canonical: ['a-foot-in-the-future'], aeldari: []}
        assert canonical in load_gen_hashes(wiki)


def test_lint_rejects_duplicate_canonical_ids(tmp_path):
    for path in ('one.md', 'two.md'):
        (tmp_path / path).write_text("---\nid: '000009807002'\ntype: stratagem\n---\n# Example\n", encoding='utf-8')
    (tmp_path / 'index.md').write_text('# Index\n', encoding='utf-8')
    issues = [issue for issue in run_lint(tmp_path).issues if issue.rule == 'duplicate-id']
    assert len(issues) == 1
    assert issues[0].severity == 'error'
    assert all(value in issues[0].message for value in ('000009807002', 'one.md', 'two.md'))
