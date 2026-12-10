from contextlib import closing
import sqlite3

import pytest

from db_compile.lifecycle import Lifecycle, MATCHED_PLAY
from db_compile.schema import ALL_DDL
from db_compile.update import UpdateConfig
from wiki_engine.lifecycle import mark_page
from wiki_engine.models import WikiPage, WikiPageFrontmatter


HISTORY = {
    '000000883': 'Venerable Contemptor Dreadnought',
    '000000884': 'Venerable Land Raider',
    '000001558': 'Aquilon Custodians',
    '000001559': 'Custodian Guard With Adrasite And Pyrithite Spears',
    '000001560': 'Agamatus Custodians',
    '000001561': 'Venatari Custodians',
    '000001563': 'Sagittarum Custodians',
    '000002088': 'Aleya',
    '000002519': 'Valerian',
}


@pytest.fixture
def history_db(tmp_path):
    path = tmp_path / 'custodes.sqlite'
    with closing(sqlite3.connect(path)) as conn, conn:
        for ddl in ALL_DDL:
            conn.execute(ddl)
        conn.execute("INSERT INTO factions(id,name) VALUES ('AC','Adeptus Custodes')")
        conn.executemany("INSERT INTO datasheets(id,faction_id,name) VALUES (?,'AC',?)", HISTORY.items())
        conn.executemany("INSERT INTO units(id,faction_id,name_en) VALUES (?,'AC',?)", HISTORY.items())
    return path


def test_restore_records_legends_and_unproven_successors_on_existing_identities(history_db):
    from db_compile.update import _RESTORE_STAGES

    stage = next((fn for _, fn in _RESTORE_STAGES if fn.__name__ == 'stage_f4_custodes_history'), None)
    assert stage is not None, 'Custodes history must be restored after a database rebuild'
    for _ in range(2):
        assert stage(UpdateConfig(db=history_db)).ok

    with closing(sqlite3.connect(history_db)) as conn:
        policy = Lifecycle(conn)
        assert dict(conn.execute('SELECT id,name_en FROM units')) == HISTORY
        assert conn.execute('SELECT * FROM aliases').fetchall() == []
        assert policy.archived_unit_ids(conn) == set(HISTORY)
        legends = {'000000883', '000000884', '000002088', '000002519'}
        for uid, name in HISTORY.items():
            page = WikiPage(fm=WikiPageFrontmatter(id=uid, name_en=name, type='unit'), body='')
            mark_page(page, policy, faction='AC')
            record = page.fm.lifecycle
            assert record['game_mode'] == MATCHED_PLAY
            assert record['successor_id'] is None
            assert ('Legends' if uid in legends else 'successor unproven') in record['reason']


def test_unproven_card_and_its_existing_alias_only_resolve_as_history(history_db, tmp_path):
    from agent.loop import _is_empty_result
    from agent.tools import calc_points, entity_resolver, get_datasheet, get_entity
    from db_compile.entity_resolver import EntityResolver
    from db_compile.update import stage_f4_custodes_history

    with closing(sqlite3.connect(history_db)) as conn, conn:
        conn.execute(
            "INSERT INTO aliases VALUES (?, ?, 'zh', 'blackforum')",
            ('阿伽马图斯枪骑士', '000001560'),
        )
        conn.execute("UPDATE units SET points_json=? WHERE id='000001560'", ('{"points": 150}',))
    assert stage_f4_custodes_history(UpdateConfig(db=history_db)).ok
    resolver = EntityResolver(db_path=history_db)
    for name in ('Agamatus Custodians', '阿伽马图斯枪骑士'):
        resolved = entity_resolver(name, resolver)
        assert resolved['confidence'] == 'historical'
        assert resolved['canonical_id'] is None
        assert resolved['lifecycle']['successor_id'] is None
        assert not _is_empty_result('entity_resolver', resolved)
        current = get_entity(name, tmp_path, resolver)
        assert not current['found'] and not _is_empty_result('get_entity', current)
        assert get_entity(name, tmp_path, resolver, include_historical=True)['historical_record']['id'] == '000001560'
        datasheet = get_datasheet(name, db_path=history_db, resolver=resolver)
        assert datasheet['reason'] == 'unit_retired' and not _is_empty_result('get_datasheet', datasheet)
        current_points = calc_points([name], db_path=history_db, resolver=resolver)['units'][0]
        assert current_points['points'] is None and 'historical_points' not in current_points
        historical = calc_points([name], db_path=history_db, resolver=resolver, include_historical=True)
        assert historical['units'][0]['historical_points'] == 150
        assert historical['units'][0]['historical_points_source']['status'] == 'historical'
    near = entity_resolver('Agamatus Custodian', resolver)
    assert near['canonical_id'] is None and near['suggestions'] == ['Agamatus Custodians']


def test_generate_only_the_requested_historical_unit_page(history_db, tmp_path):
    from db_compile.blacklibrary import populate_zh_details
    from db_compile.update import stage_f4_custodes_history
    from wiki_engine.from_db import generate_all

    populate_zh_details(history_db, [])
    with closing(sqlite3.connect(history_db)) as conn, conn:
        conn.execute('UPDATE units SET keywords_json=? WHERE id=?',
                     ('{"keywords": ["Walker"]}', '000000883'))
    assert stage_f4_custodes_history(UpdateConfig(db=history_db)).ok
    wiki = tmp_path / 'wiki'
    report = generate_all(history_db, wiki, only='AC', unit_ids={'000000883'})
    assert report[0]['written'] == 1
    pages = list(wiki.rglob('*.md'))
    assert len(pages) == 1
    page = WikiPage.from_markdown(pages[0].read_text(encoding='utf-8'))
    assert page.fm.id == '000000883'
    assert page.fm.current_play is False
    assert 'Moved to Legends' in page.body
    assert 'core-rules/' in page.body and '|Walker]]' in page.body


@pytest.mark.parametrize(('query', 'uid'), [
    ('Agamatus Custodians (AC)', '000001560'),
    ('Aleya (AC)', '000002088'),
    ('阿伽马图斯·枪骑士', '000001560'),
])
@pytest.mark.parametrize('include_historical', [False, True])
def test_exact_resolver_spelling_uses_existing_history_path(
    history_db, tmp_path, query, uid, include_historical,
):
    from agent.loop import _is_empty_result
    from agent.tools import entity_resolver, get_entity
    from db_compile.entity_resolver import EntityResolver
    from db_compile.f4_custodes_history import apply_history

    with closing(sqlite3.connect(history_db)) as conn, conn:
        conn.execute("UPDATE units SET name_zh='阿伽马图斯枪骑士' WHERE id='000001560'")
    apply_history(history_db)
    units = tmp_path / 'factions' / '帝皇卫队' / 'units'
    units.mkdir(parents=True)
    page = WikiPage(WikiPageFrontmatter(id=uid, name_en=HISTORY[uid], type='unit', faction='AC'),
                    'Archived card.')
    (units / 'card.md').write_text(page.to_markdown(), encoding='utf-8')
    resolver = EntityResolver(db_path=history_db)
    assert entity_resolver(query, resolver)['lifecycle']['entity_id'] == uid

    result = get_entity(query, tmp_path, resolver, include_historical=include_historical)
    if include_historical:
        assert result['found'] and result['historical_record']['id'] == uid
        assert result['page'].fm.id == uid
    else:
        assert not result['found'] and result['reason'] == 'historical_only'
    assert not _is_empty_result('get_entity', result)


def test_history_rejects_competing_identities_and_nonexact_spellings(history_db, tmp_path):
    from agent.loop import _is_empty_result
    from agent.tools import entity_resolver, get_entity
    from db_compile.entity_resolver import EntityResolver
    from db_compile.f4_custodes_history import apply_history

    apply_history(history_db)
    with closing(sqlite3.connect(history_db)) as conn, conn:
        conn.executescript("""
            INSERT INTO factions(id,name) VALUES ('GK','Grey Knights');
            INSERT INTO datasheets(id,faction_id,name) VALUES ('990','AC','Agamatus Custodians');
            INSERT INTO units(id,faction_id,name_en) VALUES ('990','AC','Agamatus Custodians');
        """)
    resolver = EntityResolver(db_path=history_db)
    for include_historical in (False, True):
        result = get_entity('Agamatus Custodians (AC)', tmp_path, resolver,
                            include_historical=include_historical)
        assert not result['found'] and result['ambiguous']
        assert {c['id'] for c in result['candidates']} == {'000001560', '990'}
        assert not _is_empty_result('get_entity', result)
        for query in ('Aleya (GK)', 'Agamatus Custodian'):
            assert entity_resolver(query, resolver)['confidence'] != 'historical'
            result = get_entity(query, tmp_path, resolver, include_historical=include_historical)
            assert not result['found'] and 'historical_record' not in result
    numeric = get_entity('000001560', tmp_path, resolver)
    assert numeric['historical_record']['id'] == '000001560'


def test_current_same_faction_reprint_keeps_exact_current_lookup(history_db, tmp_path):
    from agent.tools import get_entity
    from db_compile.entity_resolver import EntityResolver
    from db_compile.f4_custodes_history import apply_history
    from db_compile.mfm_source import write_ledger

    apply_history(history_db)
    with closing(sqlite3.connect(history_db)) as conn, conn:
        write_ledger(conn, {'pages': {}})
        conn.executescript("""
            INSERT INTO datasheets(id,faction_id,name) VALUES ('990','AC','Aleya');
            INSERT INTO units(id,faction_id,name_en,points_json)
                VALUES ('990','AC','Aleya','{"mfm":{"current":true}}');
            INSERT INTO aliases VALUES ('艾雷雅', '000002088', 'zh', 'blackforum');
        """)
    (tmp_path / 'index.md').write_text('| unit | [艾雷雅](current.md) | | - |', encoding='utf-8')
    card = WikiPage(WikiPageFrontmatter(id='990', name_en='Aleya', type='unit', faction='AC'),
                    'Current card.')
    (tmp_path / 'current.md').write_text(card.to_markdown(), encoding='utf-8')
    resolver = EntityResolver(db_path=history_db)
    assert get_entity('艾雷雅', tmp_path, resolver)['page'].fm.id == '990'
    assert get_entity('艾雷雅', tmp_path, resolver, include_historical=True)['page'].fm.id == '990'


@pytest.mark.parametrize('column, value', [
    ('name_en', 'Other Agamatus'),
    ('points_json', '{"mfm": {"current": true}}'),
])
def test_restore_rolls_back_when_an_exact_historical_identity_has_drifted(history_db, column, value):
    from db_compile.update import _RESTORE_STAGES

    stage = next((fn for _, fn in _RESTORE_STAGES if fn.__name__ == 'stage_f4_custodes_history'), None)
    assert stage is not None, 'Custodes history must be restored after a database rebuild'
    with closing(sqlite3.connect(history_db)) as conn, conn:
        conn.execute(f"UPDATE units SET {column}=? WHERE id='000001560'", (value,))
    with pytest.raises(ValueError, match='000001560'):
        stage(UpdateConfig(db=history_db))
    with closing(sqlite3.connect(history_db)) as conn:
        assert conn.execute('SELECT * FROM entity_lifecycle').fetchall() == []
