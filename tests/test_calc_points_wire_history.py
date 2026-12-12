"""Provider packing must not trade current faction prices for repeated history."""
import json
from copy import deepcopy

from agent.llm_client import _render_loop_message


def _wire(payload):
    original = deepcopy(payload)
    msg = _render_loop_message({'role': 'tool', 'name': 'calc_points', 'content': payload})
    text = msg['content'].split('\n', 1)[1]
    assert len(text) <= 4000
    assert payload == original
    return json.loads(text)


def _history(name, cost):
    source = {'name': 'Munitorum Field Manual (MFM)', 'date': '2026-09-14',
              'date_kind': 'snapshot_capture', 'status': 'historical',
              'url': 'https://mfm.warhammer-community.com/en/space-marines',
              'mfm_checked_at': '2026-11-29T06:06:25.031440+00:00',
              'tiers': [{'tier': 'YOUR UNIT COSTS', 'models': '1 model', 'cost': cost}]}
    return {'query': name, 'points': None, 'historical_points': cost,
            'note': '历史点数不作为当前点数', 'historical_points_source': source,
            'points_sources': [source.copy()]}


def test_duplicate_history_does_not_displace_four_dated_faction_prices():
    siblings = []
    for faction, cost in [('CSM', 125), ('DG', 105), ('TS', 110), ('WE', 120)]:
        source = {'name': 'Munitorum Field Manual (MFM)', 'date': '2026-11-29',
                  'date_kind': 'snapshot_capture', 'status': 'published_snapshot',
                  'url': 'https://mfm.warhammer-community.com/en/' + faction,
                  'fetched_at': '2026-11-29T06:06:25.031440+00:00'}
        siblings.append({'candidate': f'Helbrute ({faction})', 'faction': faction,
                         'points': cost, 'points_sources': [source],
                         'is_the_one_answered_above': faction == 'WE'})
    group = {'query': '地狱兽', 'points': 120, 'points_sources': siblings[-1]['points_sources'],
             'same_name_other_factions': siblings}
    payload = {'source_scope': '抓取日，不是生效日', 'units': [
        _history('Pedro Kantor', 80), _history('Marneus Calgar in Armour of Antilochus', 155), group]}
    # Leave room for the complete response except for the repeated citations.
    group['note'] = '消歧' * ((4400 - len(json.dumps(payload, ensure_ascii=False))) // 2)
    wire = _wire(payload)
    assert len(wire['units']) == 3
    assert wire['units'][2] == group
    assert wire['source_scope'] == payload['source_scope']
    for actual, original in zip(wire['units'][:2], payload['units']):
        assert actual == {k: v for k, v in original.items() if k != 'points_sources'}


def test_overflow_keeps_distinct_citations_and_reports_whole_missing_units():
    unit = _history('Earlier listing', 95)
    unit['points_sources'][0]['date'] = '2026-08-01'
    wire = _wire({'units': [unit] * 12})
    note = wire['_truncated_fields']['units']
    assert 0 < note['kept_items'] < 12
    assert note['omitted_items'] == 12 - note['kept_items']
    assert note['requery']
    assert wire['units'] == [unit] * note['kept_items']
