"""Failed synthesis must not turn a points snapshot into a stat citation."""
from agent.loop import AgentLoop


class FailedSynthesis:
    def classify_intent(self, question):
        return '查'

    def next_step(self, messages, specs):
        if any(message['role'] == 'tool' for message in messages):
            raise RuntimeError('offline synthesis failure')
        return {'type': 'tool_call', 'tool': 'get_datasheet',
                'args': {'name_or_id': '000002627'}}


def test_failed_synthesis_keeps_base_and_field_amendment_separate():
    base = {'name': 'Wahapedia', 'scope': 'datasheet_base', 'date': None, 'date_kind': None,
            'url': 'https://wahapedia.ru/wh40k10ed/factions/world-eaters/Khorne-Berzerkers'}
    amendment = {'name': 'Faction Pack: World Eaters', 'scope': 'stat_amendment',
                 'field': 'T', 'value': '5', 'version': '1.3', 'page': 7,
                 'date_kind': 'matched_play_start', 'date': '2026-09-30'}
    price = {'url': 'https://mfm.warhammer-community.com', 'fetched_at': '2026-11-29'}

    def lookup(name_or_id):
        assert name_or_id == '000002627'
        return {'found': True, 'body_sources': [base, amendment], 'official_sources': [price],
                'datasheet': {'name_en': 'Khorne Berzerkers', 'points_min': 170,
                              'models': [{'m': '8"', 't': '5'}]}}

    result = AgentLoop(FailedSynthesis(), tools={'get_datasheet': lookup}, max_steps=1).run('属性来源？')
    assert result.degraded and result.tool_calls == ['get_datasheet']
    assert all(result.sources.count(ref) == 1 for ref in (base, amendment, price))
    stats = next(line for line in result.answer.splitlines() if 'M 8" / T 5' in line)
    assert '底本：Wahapedia（日期未记录）' in stats
    assert 'T 5 修订：Faction Pack: World Eaters v1.3 p.7' in stats
    assert '匹配赛起始日 2026-09-30' in stats
    assert '2026-11-29' not in stats
    assert '修订' not in next(line for line in result.answer.splitlines() if '点数 170' in line)


def test_web_cites_bind_the_amendment_to_the_matching_field_not_the_mfm():
    from agent.loop import AgentResult
    from web_api.formatter import format_answer
    from web_api.trace import TraceRecorder

    mirror = {'name': 'Wahapedia', 'scope': 'datasheet_base', 'date': None,
              'url': 'https://wahapedia.ru/wh40k10ed/factions/world-eaters/Khorne-Berzerkers'}
    change = {'name': 'Faction Pack: World Eaters', 'scope': 'stat_amendment',
              'field': 'T', 'value': '5', 'version': '1.3', 'page': 7,
              'date_kind': 'matched_play_start', 'date': '2026-09-30'}
    price = {'url': 'https://mfm.warhammer-community.com', 'fetched_at': '2026-11-29'}
    recorder = TraceRecorder({})
    evidence = {'found': True, 'datasheet': {'name_en': 'Khorne Berzerkers', 'faction': 'WE',
                                            'models': [{'m': '8"', 't': '5'}]},
                'body_sources': [mirror, change], 'official_sources': [price]}
    recorder.last_result['get_datasheet'] = evidence
    result = AgentResult(answer='M 8" / T 5', intent='查', degraded=True,
                         sources=[mirror, change, {'name': 'Unrecorded', 'scope': 'stat_amendment'}])
    cites = format_answer('属性来源？', result, recorder).cites
    base, = [c for c in cites if c.book == 'Wahapedia']
    assert base.page is None and base.url == mirror['url'] and '日期未记录' in base.section
    amended, = [c for c in cites if c.book == change['name']]
    assert amended.page == 7 and 'T 5' in amended.section and 'v1.3' in amended.section
    assert '匹配赛起始日 2026-09-30' in amended.section and '2026-11-29' not in amended.section
    assert not any(c.book == 'Unrecorded' for c in cites)
    assert [c.section for c in cites if c.book == 'Munitorum Field Manual'] == ['官方当前点数']

    # Neither an old stat nor an unverified model source should acquire this amendment.
    evidence['datasheet']['models'] = [{'m': '8"', 't': '4'}]
    previous = format_answer('旧版出处？', result, recorder).cites
    assert not any(c.book == change['name'] for c in previous)
    evidence['body_sources'] = []
    assert not any(c.book == 'Wahapedia' for c in format_answer('出处？', result, recorder).cites)
