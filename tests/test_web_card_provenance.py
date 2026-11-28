"""The web formatting boundary must preserve merged-card provenance."""
import pytest

from agent.loop import AgentResult
from agent.tools import _entity_page_result
from web_api.formatter import format_answer
from web_api.trace import TraceRecorder
from wiki_engine.models import WikiPage


def test_merged_card_has_its_own_citation_and_keeps_scope_in_digest():
    page = WikiPage.from_markdown(
        "---\nid: '202'\nname_en: Commander\nfaction: Alpha\ntype: unit\n"
        "version:\n  source: official-db\nsources:\n"
        "- book: Keyword patch\n  pages: [23]\n---\n\n"
        + "Weapon profile rows\n" * 800
        + "Two orders, command range 12 inches."
    )
    card = _entity_page_result(page, {"canonical_id": "202"})
    recorder = TraceRecorder({})
    recorder.last_result["rag_search"] = {"passages": ["General orders " * 600]}
    recorder.last_result["get_entity"] = card
    captured = {}

    class Capture:
        def structure(self, question, prose, evidence, cites):
            captured.update(evidence=evidence, cites=cites)
            return {"verdict": {"lede": prose}}

    answer = format_answer(
        "What are this commander's orders?",
        AgentResult(answer="Two orders from the merged card; effects from Core Rules.",
                    intent="查", sources=[{"book": "Core Rules", "page": 1}]),
        recorder, Capture(),
    )
    structured = next(c for c in answer.cites if c.book == "L3 结构库 · Alpha")
    assert structured.term == "Commander"
    assert structured.page is None
    assert structured.section == "合并兵牌"
    assert any(c.book == "Core Rules" and c.page == 1 for c in answer.cites)
    assert not any(c.book == "Keyword patch" for c in answer.cites)
    assert card["source_scope"] in captured["evidence"]
    assert "Commander" in captured["evidence"]
    assert len(captured["evidence"]) <= 2000


def test_failed_entity_lookup_does_not_create_a_card_citation():
    recorder = TraceRecorder({})
    recorder.last_result["get_entity"] = {"found": False, "page": None}
    answer = format_answer("Unknown", AgentResult(answer="Not found", intent="查"), recorder)
    assert answer.cites == []


def test_valid_json_cannot_silently_drop_the_answer_table():
    prose = "Order effects:\n| Order | Effect |\n|---|---|\n| Advance | M+3 |\n| Aim | BS+1 |"

    class Lossy:
        def structure(self, *args):
            return {"verdict": {"lede": "Orders last one round."},
                    "calc": ["Issued in the command phase."]}

    answer = format_answer("Order effects?", AgentResult(answer=prose, intent="查"),
                           TraceRecorder({}), Lossy())
    assert answer.degraded
    assert answer.trace_warn
    visible = "".join(getattr(span, "s", "") for span in answer.verdict.lede)
    for value in ("Advance", "M+3", "Aim", "BS+1"):
        assert value in visible


def test_named_table_rows_can_be_reformatted_as_steps():
    from web_api.formatter import _missing_table_labels
    prose = "| Order | Effect |\n| :--- | ---: |\n| **快快快！** | M+3 |\n| 瞄准！ | BS+1 |"
    assert _missing_table_labels(prose, {
        "verdict": {"lede": "命令如下"},
        "calc": ["【快快快】M+3", "【瞄准】BS+1"],
    }) == []


def test_unique_dotted_chinese_names_can_use_natural_short_forms():
    from web_api.formatter import _missing_table_labels
    prose = (
        "| 单位 | 点数 |\n|---|---|\n"
        "| 马涅乌斯·卡尔加（含 2 名护卫） | 200 |\n"
        "| 罗伯特·基里曼 | 355 |"
    )
    assert _missing_table_labels(prose, {
        "verdict": {"lede": "普通卡尔加（含 2 名护卫）是 200 分。"},
        "calc": ["基里曼是 355 分。"],
    }) == []


def test_shared_dotted_chinese_short_name_does_not_hide_a_dropped_row():
    from web_api.formatter import _missing_table_labels
    prose = (
        "| 单位 | 点数 |\n|---|---|\n"
        "| 阿尔法·基里曼 | 100 |\n"
        "| 贝塔·基里曼 | 200 |"
    )
    assert _missing_table_labels(prose, {
        "verdict": {"lede": "基里曼是 100 分。"},
        "calc": [],
    }) == ["阿尔法基里曼", "贝塔基里曼"]


def test_dotted_short_name_collision_with_another_full_row_stays_lossy():
    from web_api.formatter import _missing_table_labels
    prose = (
        "| 单位 | 点数 |\n|---|---|\n"
        "| 马涅乌斯·卡尔加（普通版） | 200 |\n"
        "| 卡尔加（安提洛库斯之铠版） | 155 |"
    )
    assert _missing_table_labels(prose, {
        "verdict": {"lede": "卡尔加（安提洛库斯之铠版）是 155 分。"},
        "calc": [],
    }) == ["马涅乌斯卡尔加普通版"]


@pytest.mark.parametrize("last_missing", [False, True])
def test_comparison_keeps_each_successful_card_source(last_missing):
    def get_entity(name):
        if name == "Missing":
            return {"found": False, "page": None}
        page = WikiPage.from_markdown(
            "---\nid: '{}-id'\nname_en: {}\nfaction: Alpha\ntype: unit\n"
            "version:\n  source: official-db\n---\nTwo orders.".format(name, name)
        )
        return _entity_page_result(page, {"canonical_id": page.fm.id})

    recorder = TraceRecorder({"get_entity": get_entity})
    lookup = recorder.wrapped_tools()["get_entity"]
    lookup("Commander A")
    lookup("Commander B")
    if last_missing:
        lookup("Missing")
    captured = {}

    class Capture:
        def structure(self, question, prose, evidence, cites):
            captured.update(evidence=evidence)
            return {"verdict": {"lede": prose}}

    answer = format_answer("Compare commanders", AgentResult(answer="Comparison", intent="查"),
                           recorder, Capture())
    assert {c.term for c in answer.cites} == {"Commander A", "Commander B"}
    assert "Commander A" in captured["evidence"]
    assert "Commander B" in captured["evidence"]
    assert not any(c.page for c in answer.cites)


@pytest.mark.parametrize("malformed", [
    {"verdict": {"lede": "Short answer", "calc": ["Hidden rule effect"]}},
    {"verdict": {"lede": "Short answer"}, "calc": "Lost rule effect"},
    {"verdict": {"lede": "Short answer"}, "calc": [{"text": "Wrong shape"}]},
])
def test_malformed_layout_keeps_prose_and_discloses_degradation(malformed):
    class Malformed:
        def structure(self, *args):
            return malformed

    answer = format_answer("Rule?", AgentResult(answer="Complete verified rule effect", intent="查"),
                           TraceRecorder({}), Malformed())
    assert answer.degraded
    assert answer.trace_warn
    assert "Complete verified rule effect" in "".join(
        getattr(span, "s", "") for span in answer.verdict.lede)


def test_layout_cannot_invent_an_unseen_named_variant():
    class InventedVariant:
        def structure(self, *args):
            return {
                "verdict": {"lede": "普通卡尔加只有历史记录。"},
                "calc": ["相对于卡尔加·无畏机甲等版本，当前条目不明确。"],
                "followups": ["卡尔加·无畏机甲现在多少分？"],
            }

    prose = "普通卡尔加只检索到历史记录 200 分，不能当作当前点数。"
    answer = format_answer("普通卡尔加多少分？", AgentResult(
        answer=prose, intent="算"), TraceRecorder({}), InventedVariant())
    visible = "".join(getattr(span, "s", "") for span in answer.verdict.lede)

    assert answer.degraded and answer.trace_warn
    assert prose in visible
    assert "无畏机甲" not in visible
    assert answer.followups == []


def test_layout_cannot_turn_missing_history_field_into_nonexistence():
    class InventedAbsence:
        def structure(self, *args):
            return {
                "verdict": {"lede": "基里曼当前官方点数 355 分。"},
                "calc": ["基里曼无历史缓存点数。"],
                "followups": [],
            }

    prose = "基里曼当前官方点数是 355 分；本次只检索了当前点数。"
    answer = format_answer("基里曼多少分？", AgentResult(
        answer=prose, intent="算"), TraceRecorder({}), InventedAbsence())
    visible = "".join(getattr(span, "s", "") for span in answer.verdict.lede)

    assert answer.degraded and answer.trace_warn
    assert prose in visible
    assert "无历史缓存点数" not in visible


def test_unsupported_variant_is_dropped_from_followups_without_losing_layout():
    class FollowupOnly:
        def structure(self, *args):
            return {
                "verdict": {"lede": "普通卡尔加只有历史记录 200 分。"},
                "calc": [],
                "followups": ["卡尔加·无畏机甲现在多少分？"],
            }

    answer = format_answer("普通卡尔加多少分？", AgentResult(
        answer="普通卡尔加只有历史记录 200 分。", intent="算"),
        TraceRecorder({}), FollowupOnly())

    assert not answer.degraded
    assert answer.followups == []


def test_grounded_middle_dot_name_can_be_followed_by_chinese_grammar():
    class Paraphrase:
        def structure(self, *args):
            return {
                "verdict": {"lede": "罗伯特·基里曼当前是 355 分。"},
                "calc": [], "followups": [],
            }

    answer = format_answer("基里曼多少分？", AgentResult(
        answer="罗伯特·基里曼：355 分。", intent="算"),
        TraceRecorder({}), Paraphrase())

    assert not answer.degraded
    assert "罗伯特·基里曼" in "".join(
        getattr(span, "s", "") for span in answer.verdict.lede)


def test_shared_dotted_name_prefix_does_not_authorize_another_variant():
    class OtherVariant:
        def structure(self, *args):
            return {
                "verdict": {"lede": "卡尔加·无畏机甲当前点数不明。"},
                "calc": [], "followups": [],
            }

    answer = format_answer("卡尔加多少分？", AgentResult(
        answer="卡尔加·安提洛库斯版本为 155 分。", intent="算"),
        TraceRecorder({}), OtherVariant())

    assert answer.degraded and answer.trace_warn


def test_historical_absence_caution_is_not_treated_as_an_absence_fact():
    class Caution:
        def structure(self, *args):
            return {
                "verdict": {"lede": "本次只检索了当前点数。"},
                "calc": ["不能据此断言没有历史记录。"], "followups": [],
            }

    answer = format_answer("基里曼多少分？", AgentResult(
        answer="基里曼当前 355 分；本次只检索了当前点数。", intent="算"),
        TraceRecorder({}), Caution())

    assert not answer.degraded


def test_other_units_absence_does_not_ground_a_new_subject():
    class WrongSubject:
        def structure(self, *args):
            return {
                "verdict": {"lede": "基里曼当前 355 分。"},
                "calc": ["基里曼无历史缓存点数。"], "followups": [],
            }

    answer = format_answer("比较两者", AgentResult(
        answer="卡尔加没有历史缓存点数；基里曼当前 355 分。", intent="算"),
        TraceRecorder({}), WrongSubject())

    assert answer.degraded and answer.trace_warn


def test_colon_labeled_absence_remains_scoped_to_its_subject():
    class WrongColonSubject:
        def structure(self, *args):
            return {
                "verdict": {"lede": "基里曼当前 355 分。"},
                "calc": ["基里曼：无历史缓存点数。"], "followups": [],
            }

    answer = format_answer("比较两者", AgentResult(
        answer="卡尔加：没有历史缓存点数；基里曼当前 355 分。", intent="算"),
        TraceRecorder({}), WrongColonSubject())

    assert answer.degraded and answer.trace_warn


def test_repeated_datasheet_and_points_calls_keep_all_sources_and_latest_result():
    def datasheet(name):
        return {"found": True, "datasheet": {"name_en": name, "faction": "Alpha"}}

    def points(url):
        return {"official_sources": [{"url": url}]}

    recorder = TraceRecorder({"get_datasheet": datasheet, "calc_points": points})
    tools = recorder.wrapped_tools()
    tools["get_datasheet"]("A")
    tools["get_datasheet"]("B")
    tools["calc_points"]("https://example.org/alpha")
    tools["calc_points"]("https://example.org/beta")
    tools["calc_points"]("https://example.org/alpha")
    answer = format_answer("Compare", AgentResult(answer="Comparison", intent="查"), recorder)
    assert {c.term for c in answer.cites if c.book.startswith("L3")} == {"A", "B"}
    assert {c.url for c in answer.cites if c.url} == {
        "https://example.org/alpha", "https://example.org/beta"}
    assert len(answer.cites) == 4
    assert recorder.get_result("get_datasheet")["datasheet"]["name_en"] == "B"
    assert TraceRecorder({}).get_results("get_datasheet") == []


@pytest.mark.parametrize("sources", [{"book": "Book", "page": 1}, 12, "Book",
                                    [None, 5, {"book": "Book", "page": []}],
                                    [{"book": "Book", "page": "²"}]])
def test_malformed_model_source_shape_keeps_verified_answer(sources):
    recorder = TraceRecorder({})
    recorder.last_result["get_datasheet"] = {
        "found": True, "datasheet": {"name_en": "Verified unit", "faction": "SM"}}
    answer = format_answer("Question", AgentResult(
        answer="Complete verified reply", intent="查", sources=sources), recorder)
    assert any(c.term == "Verified unit" for c in answer.cites)
    assert "Complete verified reply" in "".join(getattr(span, "s", "") for span in answer.verdict.lede)


def test_normalized_note_is_displayed_once_across_body_and_sensitivity():
    note = '本地缓存标注“已删除”。这是第三方历史资料。'
    recorder = TraceRecorder({})
    recorder.last_result['get_entity'] = {'source_scope': note}

    class Layout:
        def structure(self, *args):
            return {
                'verdict': {'lede': '这笔价格有独立记录。'},
                'calc': [note],
                'sensitivity': {'text': '本地缓存标注「已删除」。这是第三方历史资料。另有独立的版本限制。'},
            }

    answer = format_answer('价格？', AgentResult(answer='价格已查证。', intent='查'),
                           recorder, Layout())
    sensitivity = ''.join(span.s for span in answer.sensitivity.text if hasattr(span, 's'))
    assert '已删除' not in sensitivity
    assert '另有独立的版本限制' in sensitivity
    assert len(answer.calc) == 1


def test_mfm_scope_keeps_unique_prose_without_repeating_the_scope():
    from agent.answer_notes import qualify_answer

    note = ('MFM 溯源只证明点数同步。兵牌属性和技能来自既有结构库，'
            '尚未逐字段复核全部最新补丁，不能据此认证全部现行规则。')
    prose = ('100 分。\n\n来源边界：点数同步只证明 MFM 口径；兵牌属性与技能来自既有结构库，'
             '未逐字段复核全部最新补丁，实战前建议对照最新 Faction Pack [1]。')
    visible = qualify_answer(prose, [note])
    assert '100 分' in visible and '建议对照最新 Faction Pack [1]' in visible
    assert visible.count('既有结构库') == 1
    assert visible.count('逐字段复核') == 1
    assert '不能据此认证全部现行规则' in visible


def test_normalized_tool_note_dedup_keeps_numeric_distinctions():
    from agent.answer_notes import distinct_notes, qualify_answer

    first = '缓存标注“已删除”。'
    alternate = '缓存标注「已删除」！'
    assert distinct_notes([first, alternate]) == [first]
    assert qualify_answer(alternate, [first]) == alternate
    prices = ['旧价 1.5 分。', '旧价 15 分。']
    assert distinct_notes(prices) == prices


def test_formatter_accepts_unique_local_language_table_labels():
    prose = ('Points by faction:\n| Faction | Points |\n|---|---|\n'
             '| 炎之军（Army of Flame） | 125 |\n| 冰之军（Army of Ice） | 105 |')

    class Layout:
        def structure(self, *args):
            return {'verdict': {'lede': '炎之军 125 分。'}, 'calc': ['冰之军 105 分。']}

    answer = format_answer('How much?', AgentResult(answer=prose, intent='查'),
                           TraceRecorder({}), Layout())
    assert not answer.degraded


def test_formatter_does_not_use_shared_bilingual_label_to_cover_two_rows():
    from web_api.formatter import _missing_table_labels

    prose = ('| Faction | Points |\n|---|---|\n'
             '| 炎之军（Army of Flame） | 125 |\n| 炎之军（Flame Legion） | 105 |')
    missing = _missing_table_labels(prose, {'verdict': {'lede': '炎之军 125 分。'}})
    assert len(missing) == 2


def test_formatter_logs_failure_stage_without_provider_message(caplog):
    class BrokenProvider:
        def structure(self, *args):
            raise TimeoutError('private provider detail')

    answer = format_answer('Question', AgentResult(answer='Verified facts', intent='查'),
                           TraceRecorder({}), BrokenProvider())
    assert answer.degraded
    assert 'provider' in caplog.text and 'TimeoutError' in caplog.text
    assert 'private provider detail' not in caplog.text


def test_note_dedup_removes_paraphrased_archive_clause_without_a_fragment():
    from agent.answer_notes import qualify_answer

    note = '本地缓存标注“已删除”。这是第三方历史资料，不是官方现行兵牌。'
    prose = '查得旧点数。\n\n本地缓存标注「已删除」，属于第三方历史资料，不是官方现行兵牌。'
    assert qualify_answer(prose, [note]) == '查得旧点数。\n\n' + note


def test_note_dedup_removes_punctuationless_structurer_fragment():
    from agent.answer_notes import qualify_answer

    note = ('黑图书馆本地缓存的历史记录，原始名称明确标注“已删除”。这是第三方历史资料，'
            '不是官方现行兵牌。')
    prose = '完整正文。\n\n' + note
    sensitivity = '黑图书馆本地缓存的历史记录原始名称明确标注「已删除」。'
    visible = qualify_answer(prose + '\n\n' + sensitivity, [note])
    assert visible == '完整正文。\n\n' + note


def test_note_dedup_recognizes_source_scope_without_removing_distinct_citations():
    from agent.answer_notes import qualify_answer

    note = ('MFM 溯源只证明点数同步。兵牌属性和技能来自既有结构库，'
            '尚未逐字段复核全部最新补丁，不能据此认证全部现行规则。')
    prose = ('注意：兵牌属性与技能来自结构库，点数已与官方 MFM 同步 [1]，'
             '但技能文本尚未逐字段对照最新 Faction Pack 复核；实战前请核对发布页 [2]。'
             'MFM 溯源只证明点数同步，兵牌属性和技能来自既有结构库，'
             '尚未逐字段复核全部最新补丁，不能据此认证全部现行规则。')
    visible = qualify_answer(prose, [note])
    assert visible.count('技能来自') == 1
    assert visible.count('逐字段') == 1
    assert '点数已与官方 MFM 同步 [1]' in visible
    assert '实战前请核对发布页 [2]。' in visible


def test_note_dedup_never_leaves_a_trailing_comma_after_removing_a_clause():
    from agent.answer_notes import qualify_answer

    note = '这是第三方历史资料。'
    prose = '来源日期可核对 [1]，属于第三方历史资料。\n\n' + note
    assert qualify_answer(prose, [note]) == '来源日期可核对 [1]。\n\n' + note
