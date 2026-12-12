"""Spelling alternatives are not selectable point identities."""
import sqlite3
from contextlib import closing

import pytest

from agent.loop import _is_empty_result
from agent.tools import calc_points, entity_resolver, get_datasheet
from db_compile.build import build_database
from db_compile.entity_resolver import EntityResolver


@pytest.fixture
def resolver(tmp_path):
    db = tmp_path / 'units.sqlite'
    build_database(tmp_path, db)
    with closing(sqlite3.connect(db)) as conn, conn:
        conn.executemany('INSERT INTO units (id, name_en, faction_id) VALUES (?, ?, ?)', [
            ('000000001', 'Falcon Squad', 'AM'), ('000000002', 'Falcon Guard', 'DG'),
            ('000000003', 'Sentinel', 'AM'), ('000000004', 'Sentinel', 'DG'),
        ])
        conn.execute('INSERT INTO datasheets (id, name, faction_id) SELECT id, name_en, faction_id FROM units')
    return EntityResolver(db_path=db)


QUERY = 'Falcon Guad'


def test_spelling_guesses_do_not_invite_candidate_requery(resolver):
    result = entity_resolver(QUERY, resolver)
    assert set(result['suggestions']) == {'FALCON SQUAD', 'FALCON GUARD'}
    assert not result['candidates']
    assert '猜测' in result['note'] and '回填' not in result['note']
    sheet = get_datasheet(QUERY, resolver.db_path, resolver)
    assert sheet['reason'] == 'ambiguous' and not sheet.get('candidates')


@pytest.mark.parametrize('history', [False, True])
def test_guesses_alone_recover_without_prices(resolver, history):
    result = calc_points([QUERY], resolver.db_path, resolver, include_historical=history)
    row, = result['units']
    assert not row.get('same_name_other_factions') and not row.get('candidates')
    assert row['unresolved'] and row['points'] is None and len(row['suggestions']) == 2
    assert '猜测' in row['note'] and '查不到 ≠' in result['note']
    assert _is_empty_result('calc_points', result)


def test_real_homonyms_survive_alongside_guesses(resolver):
    result = calc_points([QUERY, 'Sentinel'], resolver.db_path, resolver)
    assert result['same_name_cross_faction'] == ['Sentinel']
    assert result['unresolved'] == [QUERY]
    assert {c['unit_id'] for c in result['units'][1]['same_name_other_factions']} == {
        '000000003', '000000004'}
    assert not _is_empty_result('calc_points', result)
