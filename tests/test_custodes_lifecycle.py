import json
import sqlite3
from contextlib import closing
from pathlib import Path

import pytest

from agent import tools
from db_compile.calc_points import calc_points
from db_compile.enhancements import list_for_detachment
from db_compile.entity_resolver import EntityResolver
from db_compile.mfm_source import write_ledger
from db_compile.schema import ALL_DDL
from engines.roster import Roster, RosterUnit, validate
from engines.simulator.profile import load_unit_dsl, load_unit_header, load_weapon_pool
from web_api.codex import list_units, unit_card
from web_api.roster import list_detachments
from wiki_engine._io import save_gen_hashes, text_sha256
from wiki_engine.build_outputs import build_all_outputs
from wiki_engine.crosslinks import inject_all, load_link_targets
from wiki_engine.entity_pages import generate_all
from wiki_engine.models import WikiPage, WikiPageFrontmatter


@pytest.fixture
def lifecycle_db(tmp_path):
    db = tmp_path / "custodes.sqlite"
    with closing(sqlite3.connect(db)) as conn, conn:
        for ddl in ALL_DDL:
            conn.execute(ddl)
        conn.executescript("""
            CREATE TABLE IF NOT EXISTS entity_lifecycle (
                faction_id TEXT, game_mode TEXT, entity_type TEXT, entity_id TEXT,
                status TEXT, source TEXT, revision TEXT, reason TEXT, successor_id TEXT
            );
            CREATE TABLE IF NOT EXISTS detachment_catalogue (
                faction_id TEXT, game_mode TEXT, detachment_id TEXT, name TEXT
            );
            INSERT INTO factions(id,name) VALUES ('AC','Custodes'), ('ORK','Orks');
            INSERT INTO detachment_catalogue VALUES
                ('AC','matched_play','100','Sunset Host'),
                ('AC','matched_play','200','Current Host'),
                ('AC','matched_play','300','Empty Host'),
                ('AC','boarding_actions','400','Boarding Host');
            INSERT INTO entity_lifecycle VALUES
                ('AC','matched_play','unit','01','superseded','Review','rev 1','New identity','02'),
                ('AC','matched_play','detachment','100','retired','Review','rev 1','Sunset',NULL),
                ('AC','matched_play','enhancement','202','retired','Review','rev 1','Retired',NULL);
            INSERT INTO aliases VALUES ('Ancient Guard','01','en','fixture');
            INSERT INTO enhancements(id,faction_id,detachment_id,detachment_name,name,cost) VALUES
                ('101','AC','100','Sunset Host','Inherited',25),
                ('201','AC','200','Current Host','Current',10),
                ('202','AC','200','Current Host','Retired',15),
                ('401','AC','400','Boarding Host','Boarding',20),
                ('501','ORK','500','Ork Host','Ork',5);
            INSERT INTO stratagems(id,faction,detachment,name_en,text_zh) VALUES
                ('105','AC','Sunset Host','Old Stratagem','Old text'),
                ('205','AC','Current Host','Current Stratagem','Current text');
            INSERT INTO detachments(id,faction,detachment_id,detachment_name,name_en,rule_text)
                VALUES ('109','AC','100','Sunset Host','Old Rule','Old rules');
            INSERT INTO weapons(id,unit_id,name_en,range,a,bs_ws,s,ap,d)
                VALUES ('w1','01','Blade','Melee','2','3+','4','-1','1');
        """)
        for uid, faction, name in [('01', 'AC', 'Old Guard'), ('02', 'AC', 'New Guard'),
                                   ('03', 'ORK', 'Ork Guard')]:
            conn.execute("INSERT INTO datasheets(id,name,faction_id) VALUES (?,?,?)",
                         (uid, name, faction))
            conn.execute("INSERT INTO units(id,faction_id,name_en,points_json,keywords_json) "
                         "VALUES (?,?,?,?,?)", (uid, faction, name, json.dumps({
                             'mfm': {'current': True}, 'items': [{'desc': '1 model', 'cost': 100}],
                         }), '{"keywords":["CHARACTER"]}'))
            conn.execute("INSERT INTO models(unit_id,name,m,t,sv,w) VALUES (?,?,'6','5','2+','4')",
                         (uid, name))
        write_ledger(conn, {"fetched_at": "2026-10-03", "pages": {"adeptus-custodes": {
            "url": "https://example.com/mfm", "sha256": "a" * 64,
            "rows": [{"kind": "unit", "section": "UNITS", "unit": name, "tier": "base",
                      "models": "1 model", "cost": 100}
                     for name in ("Old Guard", "New Guard")],
        }}})
    return db


def test_roster_catalogue_excludes_retired_and_boarding_and_keeps_empty(lifecycle_db):
    assert [row['id'] for row in list_detachments(lifecycle_db, 'AC')] == ['200', '300']
    assert [row['id'] for row in list_for_detachment(lifecycle_db, '200')] == ['201']
    assert list_for_detachment(lifecycle_db, '100') == []
    assert list_for_detachment(lifecycle_db, '400') == []
    assert [row['id'] for row in list_detachments(lifecycle_db, 'ORK')] == ['500']


def test_saved_roster_excludes_archived_points(lifecycle_db):
    roster = Roster('AC', '100', 'strike_force', (
        RosterUnit('01', 'Old Guard', 1, is_warlord=True, enhancement='Inherited'),
        RosterUnit('02', 'New Guard', 1),
    ))
    report = validate(lifecycle_db, roster)
    assert report.total_points == 100
    assert not report.legal
    assert {'unit_retired', 'detachment_retired', 'enh_retired'} <= {i.code for i in report.issues}


def test_default_points_do_not_price_archived_id(lifecycle_db):
    assert [point.points for point in calc_points(lifecycle_db, ['01', '02', '03'])] == [None, 100, 100]


def test_current_codex_excludes_archived_id(lifecycle_db):
    assert [row['id'] for row in list_units(lifecycle_db, 'AC')] == ['02']
    assert unit_card(lifecycle_db, '01') is None
    assert unit_card(lifecycle_db, '01', include_legacy=True).lifecycle['source'] == 'Review'


def test_simulator_rejects_archived_id(lifecycle_db):
    assert load_unit_header(lifecycle_db, '01') is None
    assert load_weapon_pool(lifecycle_db, '01') == []
    assert load_unit_header(lifecycle_db, '02') is not None


def test_simulator_rejects_unavailable_selection_before_loading_body(lifecycle_db):
    current = {'canonical_id': '02', 'name_en': 'New Guard'}
    for options, reason in [
        ({'detachment': 'Sunset Host'}, 'detachment_unavailable'),
        ({'defender_detachment': 'Boarding Host'}, 'detachment_unavailable'),
        ({'enhancements': ['202']}, 'enhancement_unavailable'),
    ]:
        result = tools.simulate_combat_resolved(current, current, options, lifecycle_db)
        assert not result['ok'] and result['reason'] == reason


def test_points_history_is_labelled_and_escapes_no_current_selector(lifecycle_db):
    points = tools.calc_points(['01', '@mfm:adeptus-custodes:Old%20Guard'], db_path=lifecycle_db)
    assert [entry['points'] for entry in points['units']] == [None, None]
    assert 'historical_points' not in points['units'][0]
    historical = tools.calc_points(['01'], db_path=lifecycle_db, include_historical=True)['units'][0]
    assert historical['points'] is None
    assert historical['historical_points'] == 100
    assert historical['historical_points_source']['status'] == 'historical'
    assert historical['lifecycle']['revision'] == 'rev 1'


def test_exact_history_lookup_and_default_alias_filter(lifecycle_db, tmp_path):
    resolver = EntityResolver(db_path=lifecycle_db)
    archived = tools.get_entity('01', tmp_path, resolver)
    assert archived['lifecycle']['successor_id'] == '02'
    assert not tools.get_entity('Ancient Guard', tmp_path, resolver)['found']
    aliased = tools.get_entity('Ancient Guard', tmp_path, resolver, include_historical=True)
    assert aliased['historical_record']['id'] == '01'
    for entity_id, name in [('100', 'Sunset Host'), ('101', 'Inherited'),
                            ('105', 'Old Stratagem'), ('109', 'Old Rule')]:
        assert not tools.get_entity(name, tmp_path, resolver)['found']
        historical = tools.get_entity(entity_id, tmp_path, resolver)
        assert historical['lifecycle']['entity_id'] == '100'


def test_historical_name_collision_requires_an_exact_id(lifecycle_db, tmp_path):
    with closing(sqlite3.connect(lifecycle_db)) as conn, conn:
        conn.execute("UPDATE enhancements SET name='Inherited' WHERE id='201'")
    result = tools.get_entity('Inherited', tmp_path, EntityResolver(db_path=lifecycle_db),
                              include_historical=True)
    assert result['ambiguous']
    assert {candidate['id'] for candidate in result['candidates']} == {'101', '201'}


@pytest.mark.parametrize('tool', ['get_entity', 'search_wiki'])
def test_large_stale_wiki_reads_only_candidate_bodies(lifecycle_db, tmp_path, monkeypatch, tool):
    rows = []

    def add(uid, title, *, kind='unit', summary='', **fields):
        filename = f'{uid}.md'
        fm = WikiPageFrontmatter(id=uid, name_en=title, faction='帝皇卫队', type=kind, **fields)
        (tmp_path / filename).write_text(WikiPage(fm, 'Rules.').to_markdown(), encoding='utf-8')
        rows.append(f'| {kind} | [{title}]({filename}) | {summary} | - |')

    add('01', 'Old Guard', summary='signal')  # Retired by DB only.
    add('flag', 'Page flag', current_play=False, summary='signal')
    add('metadata', 'Page lifecycle', lifecycle={'status': 'retired'}, summary='signal')
    add('105', 'Old Stratagem', kind='stratagem', detachment='Sunset Host', summary='signal')
    add('401', 'Boarding', kind='enhancement', detachment_id='400', summary='signal')
    add('109', 'Sunset Host', kind='detachment', summary='signal')  # Legacy rule ID.
    add('206', 'Rising Tide', kind='stratagem')
    add('207', 'Green Tide', kind='stratagem')
    add('205', 'Current Stratagem', kind='stratagem', detachment='Current Host', summary='signal')
    add('02', 'Translated Guard', summary='signal')
    for n in range(1024):
        add(f'filler-{n}', f'Other Title {n}')
    (tmp_path / 'index.md').write_text('\n'.join(rows), encoding='utf-8')

    resolver = EntityResolver(db_path=lifecycle_db)
    monkeypatch.setattr(tools, 'DB_PATH', lifecycle_db)
    monkeypatch.setattr(tools, '_default_resolver', resolver)
    body_reads, parses, page_opens = [], [], []
    open_file, read_text, parse = Path.open, Path.read_text, WikiPage.from_markdown

    def count_open(path, *args, **kwargs):
        if path.parent == tmp_path and path.suffix == '.md' and path.name != 'index.md':
            page_opens.append(path.name)
        return open_file(path, *args, **kwargs)

    def count_read(path, *args, **kwargs):
        if path.parent == tmp_path and path.suffix == '.md' and path.name != 'index.md':
            body_reads.append(path.name)
        return read_text(path, *args, **kwargs)

    def count_parse(text):
        parses.append(text)
        return parse(text)

    monkeypatch.setattr(Path, 'open', count_open)
    monkeypatch.setattr(Path, 'read_text', count_read)
    monkeypatch.setattr(WikiPage, 'from_markdown', staticmethod(count_parse))
    for _ in range(2):
        body_reads.clear()
        parses.clear()
        page_opens.clear()
        if tool == 'get_entity':
            assert tools.get_entity('02', tmp_path, resolver)['page'].fm.id == '02'
            assert len(body_reads) <= 1 and len(parses) == 1, (len(body_reads), len(parses))
            assert len(page_opens) <= len(rows) + 1
        else:
            result = tools.search_wiki('signal', tmp_path)
            assert [entry.path for entry in result['results']] == ['205.md', '02.md']
            assert not body_reads and not parses, (len(body_reads), len(parses))
            assert len(page_opens) <= 8

    if tool == 'get_entity':
        assert not tools.get_entity('Tide', tmp_path, resolver)['found']
        return

    for title in ('Old Guard', 'Page flag', 'Page lifecycle', 'Old Stratagem', 'Boarding', 'Sunset Host'):
        assert not tools.search_wiki(title, tmp_path)['found']
        assert not tools.get_entity(title, tmp_path, resolver)['found']
    # A page edit must take effect even when the stale navigation file is identical.
    page = parse(read_text(tmp_path / '205.md', encoding='utf-8'))
    page.fm.current_play = False
    (tmp_path / '205.md').write_text(page.to_markdown(), encoding='utf-8')
    assert [entry.path for entry in tools.search_wiki('signal', tmp_path)['results']] == ['02.md']


def test_current_empty_detachment_and_separate_boarding_catalogue(lifecycle_db):
    roster = Roster('AC', '300', 'strike_force', (
        RosterUnit('02', 'New Guard', 1, is_warlord=True),
    ))
    assert validate(lifecycle_db, roster).issues == ()
    assert list_detachments(lifecycle_db, 'AC', game_mode='boarding_actions') == [
        {'id': '400', 'name': 'Boarding Host'},
    ]
    assert list_for_detachment(lifecycle_db, '400', game_mode='boarding_actions')[0]['id'] == '401'


def test_legacy_schema_without_lifecycle_preserves_choices(lifecycle_db):
    with closing(sqlite3.connect(lifecycle_db)) as conn, conn:
        conn.execute("DROP TABLE entity_lifecycle")
        conn.execute("DROP TABLE detachment_catalogue")
    assert {row['id'] for row in list_detachments(lifecycle_db, 'AC')} == {'100', '200', '400'}
    assert calc_points(lifecycle_db, ['01'])[0].points == 100
    assert {row['id'] for row in list_units(lifecycle_db, 'AC')} == {'01', '02'}


def test_archived_children_stay_on_disk_and_out_of_wiki_navigation(lifecycle_db, tmp_path):
    wiki_root = tmp_path / 'wiki'
    generate_all(lifecycle_db, wiki_root)
    build_all_outputs(wiki_root)
    index = (wiki_root / 'index.md').read_text(encoding='utf-8')
    assert '[Current Host]' in index and '[Empty Host]' in index
    assert all(name not in index for name in ('Sunset Host', 'Old Stratagem', 'Boarding Host'))
    assert {'Sunset Host', 'Inherited', 'Old Stratagem'}.isdisjoint(load_link_targets(wiki_root))
    result = tools.get_entity('105', wiki_root, EntityResolver(db_path=lifecycle_db))
    assert result['page'].fm.name_en == 'Old Stratagem'
    assert result['page'].fm.lifecycle['revision'] == 'rev 1'


def test_crosslink_refresh_preserves_hand_edited_content(lifecycle_db, tmp_path):
    generate_all(lifecycle_db, tmp_path)
    current = next(tmp_path.rglob('current-stratagem.md'))
    protected = next(tmp_path.rglob('current.md'))
    archived = next(tmp_path.rglob('old-stratagem.md')).relative_to(tmp_path).as_posix()
    link = f'[[{archived}\\|Old Stratagem]]'
    for path in (current, protected):
        with path.open('a', encoding='utf-8') as output:
            output.write(f'\n{link}\n')
    save_gen_hashes(tmp_path, {
        current.relative_to(tmp_path).as_posix(): text_sha256(current.read_text(encoding='utf-8')),
        protected.relative_to(tmp_path).as_posix(): text_sha256('Before the hand edit'),
    })
    inject_all(tmp_path)
    assert link not in current.read_text(encoding='utf-8')
    assert link in protected.read_text(encoding='utf-8')


def test_archived_rule_and_inherited_stratagem_never_load_dsl(lifecycle_db):
    with closing(sqlite3.connect(lifecycle_db)) as conn, conn:
        for table, row_id, materialize in [
            ('stratagems', '105', None), ('stratagems', '205', None),
            ('abilities', 'rule-109', {'from_table': 'detachments', 'from_id': '109'}),
        ]:
            payload = {'table': table, 'id': row_id, 'faction': 'AC', 'dsl_version': 1,
                       'side': 'attacker', 'status': 'not_modeled',
                       'not_modeled_notes_zh': ['Synthetic absent effect']}
            if materialize:
                payload['materialize'] = materialize
                conn.execute("INSERT INTO abilities(id,effect_dsl_json) VALUES (?,?)",
                             (row_id, json.dumps(payload)))
            else:
                conn.execute("UPDATE stratagems SET effect_dsl_json=? WHERE id=?",
                             (json.dumps(payload), row_id))
    assert [entry.row_id for entry in load_unit_dsl(lifecycle_db, '02')] == ['205']
    assert load_unit_dsl(lifecycle_db, '01') == ()


def test_retrieval_filters_already_indexed_archived_chunk(lifecycle_db, monkeypatch):
    pytest.importorskip('streamlit')
    from langchain_community.retrievers import BM25Retriever
    from langchain_community.vectorstores import FAISS
    from langchain_core.embeddings import Embeddings
    import app

    class QueryEmbedding(Embeddings):
        def embed_query(self, text):
            return [0.0]

        def embed_documents(self, texts):
            raise AssertionError('Prebuilt test vectors must be reused')

    monkeypatch.setattr(app, '_DB_PATH', lifecycle_db)
    rows = [('needle from an archived unit', [0.0]), ('needle from a current unit', [1.0])]
    metadata = [{'source': 'blacklibrary', 'book': 'fixture', 'page': 0, 'canonical_id': uid}
                for uid in ('01', '02')]
    index = FAISS.from_embeddings(rows, QueryEmbedding(), metadatas=metadata)
    bm25 = BM25Retriever.from_documents(list(index.docstore._dict.values()))
    result = app.hybrid_retrieve('needle', index, bm25, None)
    assert [row['text'] for row in result] == [rows[1][0]]


def test_reviewed_materialization_is_atomic_and_repeatable(lifecycle_db):
    from db_compile.lifecycle import Decision, Detachment, materialize_lifecycle

    old_rule = Decision('AC', 'matched_play', 'detachment_rule', '109',
                        'retired', 'Review', 'rev 1', 'Rules superseded', None)
    new_container = Detachment('AC', 'matched_play', '600', 'New Host')
    wrong_owner = Decision('ORK', 'matched_play', 'unit', '01',
                           'retired', 'Review', 'rev 1', 'Owner mismatch', None)
    with closing(sqlite3.connect(lifecycle_db)) as conn:
        with pytest.raises(ValueError, match='Unbound lifecycle identity'):
            materialize_lifecycle(conn, detachments=[new_container],
                                  decisions=[old_rule, wrong_owner])
        assert conn.execute("SELECT COUNT(*) FROM entity_lifecycle").fetchone()[0] == 3
        assert not conn.execute("SELECT 1 FROM detachment_catalogue WHERE detachment_id='600'").fetchone()
        for _ in range(2):
            materialize_lifecycle(conn, detachments=[new_container], decisions=[old_rule])
        assert conn.execute("SELECT COUNT(*) FROM entity_lifecycle").fetchone()[0] == 4
        assert conn.execute("SELECT rule_text FROM detachments WHERE id='109'").fetchone()[0] == 'Old rules'
