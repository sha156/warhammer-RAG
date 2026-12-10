# tests/test_llm_client.py
"""agent/llm_client.py：真实 LLMClient 的 JSON 协议解析与 fail-closed 行为。

不产生任何真实 API 调用——注入 FakeOpenAIClient 替换 .chat.completions.create。
"""
from types import SimpleNamespace
import json

import pytest

from agent.llm_client import (
    OpenAICompatLLMClient,
    _extract_json_object,
    _render_catalog,
    _render_loop_message,
)
from agent.context import SessionContext
from agent.loop import AgentLoop, DEFAULT_INTENT


class FakeOpenAIClient:
    """按预设脚本依次返回 content 的假 OpenAI 客户端。

    单个脚本项可以是字符串（正常返回）或 Exception 实例（抛出，模拟 API 故障）。
    暴露 .chat.completions.create，签名与真实 SDK 一致。
    """

    def __init__(self, outputs):
        self._outputs = list(outputs)
        self.calls = []
        self.chat = SimpleNamespace(
            completions=SimpleNamespace(create=self._create)
        )

    def _create(self, **kwargs):
        self.calls.append(kwargs)
        out = self._outputs.pop(0)
        if isinstance(out, Exception):
            raise out
        message = SimpleNamespace(content=out)
        return SimpleNamespace(choices=[SimpleNamespace(message=message)])


def _client(outputs, **kw):
    return OpenAICompatLLMClient(client=FakeOpenAIClient(outputs), **kw)


def test_flash_uses_non_thinking_mode_for_small_classification_budget():
    llm = _client(["查"])
    assert llm.classify_intent("Points?") == "查"
    call = llm.client.calls[0]
    assert call["model"] == "deepseek-flash"
    assert call["extra_body"] == {"thinking": {"type": "disabled"}}
    assert call["max_tokens"] == 8


def test_other_provider_does_not_receive_deepseek_thinking_parameter():
    llm = _client(["查"], provider="ZhipuAI (GLM-4)")
    llm.classify_intent("Points?")
    assert "extra_body" not in llm.client.calls[0]


def test_web_layout_also_uses_flash_without_thinking():
    from web_api.structurer import OpenAIStructuringLLM
    fake = FakeOpenAIClient(['{"verdict":{"lede":"Verified points"}}'])
    layout = OpenAIStructuringLLM(client=fake)
    assert layout.structure("Points?", "Verified points", "", [])["verdict"]["lede"]
    assert fake.calls[0]["model"] == "deepseek-flash"
    assert fake.calls[0]["extra_body"] == {"thinking": {"type": "disabled"}}
    system = fake.calls[0]["messages"][0]["content"]
    assert "缺少字段不是否定性证据" in system
    assert "不得引入" in system


# ── _extract_json_object 纯函数 ────────────────────────────────────

class TestExtractJsonObject:
    def test_parses_plain_json(self):
        obj = _extract_json_object('{"type": "final", "content": "答案"}')
        assert obj["type"] == "final"

    def test_strips_markdown_fence(self):
        raw = '```json\n{"type": "tool_call", "tool": "rag_search", "args": {"query": "x"}}\n```'
        obj = _extract_json_object(raw)
        assert obj["tool"] == "rag_search"

    def test_extracts_object_amid_noise(self):
        raw = '好的，我的决定是：{"type": "final", "content": "hi"} 以上。'
        assert _extract_json_object(raw)["content"] == "hi"

    def test_empty_raises(self):
        with pytest.raises(ValueError):
            _extract_json_object("   ")

    def test_no_json_raises(self):
        with pytest.raises(ValueError):
            _extract_json_object("这里根本没有 JSON")

    def test_missing_type_field_raises(self):
        with pytest.raises(ValueError):
            _extract_json_object('{"content": "缺 type"}')


# ── _render_catalog 带参数提示 ─────────────────────────────────────

def test_render_catalog_includes_arg_hints():
    specs = [{"name": "get_entity", "description": "读实体页"}]
    catalog = _render_catalog(specs)
    assert "get_entity" in catalog
    assert "name_or_id" in catalog  # arg 提示表命中


def test_render_catalog_judge_fight_order_full_ctx_hint():
    # H 项修复：ctx 示例须覆盖 agent/tools.py 真实读取的全部键，
    # 否则 LLM 不知道可以传冲锋/先攻后攻等场景要素
    catalog = _render_catalog([{"name": "judge_fight_order", "description": "先攻判定"}])
    for key in ("attacker_charged", "attacker_fights_first", "attacker_fights_last",
                "defender_fights_first", "defender_fights_last",
                "counter_offensive_by"):
        assert key in catalog, f"judge_fight_order 提示缺少 {key}"


def test_render_catalog_simulate_combat_full_options_hint():
    catalog = _render_catalog([{"name": "simulate_combat", "description": "模拟"}])
    for key in ("phase", "charge", "half_range", "cover", "stationary", "stealth",
                "loadout", "defender_loadout", "fnp", "damage_reduction",
                "attacker_models", "defender_models", "seed"):
        assert key in catalog, f"simulate_combat 提示缺少 {key}"


def test_next_step_system_prompt_carries_hints_and_policy():
    # hints 与「场景要素不得省略」策略必须真的渲染进发给模型的 system prompt
    fake = FakeOpenAIClient(['{"type": "final", "content": "ok"}'])
    llm = OpenAICompatLLMClient(client=fake)
    specs = [{"name": "simulate_combat", "description": "模拟"},
             {"name": "judge_fight_order", "description": "先攻判定"}]
    llm.next_step([{"role": "user", "content": "x"}], specs)
    system = fake.calls[0]["messages"][0]["content"]
    assert "defender_loadout" in system
    assert "attacker_fights_last" in system
    assert "不得省略" in system  # _NEXT_STEP_CONTRACT 新增策略条


_RESERVES_ZH = "按核心规则，预备队在什么时候进入？每回合可以部署几个？"
_RESERVES_EN = "Under the Core Rules, when do Reserves arrive? How many can deploy per turn?"


@pytest.mark.parametrize(
    "question, passages, answer",
    [
        (_RESERVES_ZH, [{"text": "Deploy up to one reserve unit at the end of the phase.",
                        "book": "Test Rules", "page": 40}],
         "阶段结束时至多部署一个单位 [《Test Rules》第40页]。"),
        (_RESERVES_EN, [{"text": "Deploy reserve units at the end of the phase.",
                        "book": "Test Rules", "page": 40}],
         "阶段结束时部署 [《Test Rules》第40页]。本次无法确认数量上限。"),
        (_RESERVES_EN, [], "本次未检索到可以确认时间或数量上限的原文。"),
    ],
    ids=["zh-evidence", "en-partial-evidence", "en-no-evidence"],
)
def test_multipart_rule_synthesis_checks_steps_and_limits_after_search(question, passages, answer):
    payload = {"found": bool(passages), "passages": passages}
    llm = _client(["判", '{"type":"tool_call","tool":"rag_search","args":{"query":"reserves"}}',
                   json.dumps({"type": "final", "content": answer})])
    # Exercise the existing synthesis-only turn at the budget boundary.
    result = AgentLoop(llm, {"rag_search": lambda query: payload}, max_steps=1 if passages else 2).run(question)

    assert result.answer == answer
    assert result.sources == passages
    assert result.tool_calls == ["rag_search"] and not result.degraded
    _, search, synthesis = llm.client.calls
    assert search["messages"][-1] == {"role": "user", "content": question}
    tool_message = _render_loop_message({"role": "tool", "name": "rag_search", "content": payload})
    wire = synthesis["messages"]
    assert tool_message in wire
    reminder = wire[-1]["content"]
    assert "逐项回答" in reminder and "此前步骤" in reminder and "数量限制" in reminder
    assert "相应结论旁" in reminder and "未核实" in reminder


@pytest.mark.parametrize("question, prior_question", [
    ("核心规则里预备队什么时候进入？", None),
    ("What is the unit's cost? What weapons does it have?", None),
    ("请简要重复时间。", _RESERVES_ZH),
])
def test_multipart_rule_synthesis_leaves_other_turns_alone(question, prior_question):
    session = SessionContext()
    if prior_question:
        session.append_turn("user", prior_question)
        session.append_turn("assistant", "阶段结束时部署。")
    payload = {"found": True, "passages": [{"text": "Deploy at the end of the phase."}]}
    llm = _client(["查", '{"type":"tool_call","tool":"rag_search","args":{"query":"reserves"}}',
                   '{"type":"final","content":"阶段结束时部署。"}'])
    result = AgentLoop(llm, {"rag_search": lambda query: payload}).run(question, session)

    assert result.answer == "阶段结束时部署。" and not result.degraded
    assert len(llm.client.calls) == 3
    assert llm.client.calls[-1]["messages"][-1] == _render_loop_message(
        {"role": "tool", "name": "rag_search", "content": payload}
    )


def test_next_step_system_prompt_bans_negative_assertions_on_lookup_miss():
    """基准 #109：calc_points 四个中文名全查空后，模型编出「泰坦军团不是 40K 阵营、
    四个泰坦无官方点数」——把**查询失败**说成了**事实不存在**（库=官网，点数都在）。
    这条铁律是工具侧 note 之外的通用防线：任何工具查空都不得升级成否定性断言。"""
    fake = FakeOpenAIClient(['{"type": "final", "content": "ok"}'])
    llm = OpenAICompatLLMClient(client=fake)
    llm.next_step([{"role": "user", "content": "x"}],
                  [{"name": "calc_points", "description": "精确算分"}])
    system = fake.calls[0]["messages"][0]["content"]
    assert "查不到 ≠ 该事物不存在" in system
    assert "否定性事实断言" in system
    assert "绝不允许" in system
    # 一次问多个单位时要一次性全查、逐个作答（#109 的另一半：漏项）
    assert "unit_list" in system
    assert "未返回 historical_points" in system
    assert "未出现的" in system
    assert "historical_record.identity_scope" in system
    assert "不得反称缓存没有区分" in system


# ── classify_intent ───────────────────────────────────────────────

class TestClassifyIntent:
    def test_returns_recognized_intent(self):
        llm = _client(["查"])
        assert llm.classify_intent("影阳指挥官的 T 是多少？") == "查"

    def test_intent_embedded_in_noise_still_extracted(self):
        llm = _client(["意图是：算"])
        assert llm.classify_intent("这套军表多少分？") == "算"

    def test_unrecognized_output_falls_back_to_default(self):
        llm = _client(["火星"])
        assert llm.classify_intent("随便问") == DEFAULT_INTENT

    def test_api_exception_falls_back_to_default(self):
        llm = _client([RuntimeError("api down")])
        assert llm.classify_intent("问题") == DEFAULT_INTENT


# ── next_step ──────────────────────────────────────────────────────

class TestNextStep:
    def test_parses_tool_call_step(self):
        llm = _client(['{"type": "tool_call", "tool": "search_wiki", "args": {"query": "先锋战士"}}'])
        step = llm.next_step([{"role": "user", "content": "先锋战士"}], [])
        assert step["type"] == "tool_call"
        assert step["tool"] == "search_wiki"
        assert step["args"]["query"] == "先锋战士"

    def test_parses_final_step_with_sources(self):
        llm = _client(['{"type": "final", "content": "答案", "sources": [{"book": "钛帝国", "page": 17}]}'])
        step = llm.next_step([{"role": "user", "content": "x"}], [])
        assert step["type"] == "final"
        assert step["sources"][0]["page"] == 17

    def test_serializes_dict_tool_result_into_prompt(self):
        fake = FakeOpenAIClient(['{"type": "final", "content": "done"}'])
        llm = OpenAICompatLLMClient(client=fake)
        messages = [
            {"role": "user", "content": "问题"},
            {"role": "tool", "name": "get_entity", "content": {"found": True, "page": {"x": 1}}},
        ]
        llm.next_step(messages, [])
        sent = fake.calls[0]["messages"]
        # 工具 dict 结果被序列化进某条 user 消息
        assert any("get_entity" in m["content"] and "found" in m["content"] for m in sent)

    def test_serializes_nonjson_dataclass_tool_result(self):
        """工具返回内嵌 WikiPage 之类非 JSON 对象时，用 to_markdown/asdict 兜底，
        绝不因序列化崩溃（回归：Object of type WikiPage is not JSON serializable）。"""
        import dataclasses

        @dataclasses.dataclass
        class _FakePage:
            def to_markdown(self):
                return "## 影阳指挥官\n| M | T |\n| 10 | 4 |"

        fake = FakeOpenAIClient(['{"type": "final", "content": "ok"}'])
        llm = OpenAICompatLLMClient(client=fake)
        messages = [
            {"role": "user", "content": "影阳指挥官"},
            {"role": "tool", "name": "get_entity", "content": {"found": True, "page": _FakePage()}},
        ]
        llm.next_step(messages, [])  # 不抛异常即通过
        sent = fake.calls[0]["messages"]
        assert any("影阳指挥官" in m["content"] for m in sent)

    def test_packs_retrieved_passages_as_complete_records(self):
        passages = [
            {"book": "Core Rules", "page": index, "text": letter * 1400}
            for index, letter in enumerate(("A", "B", "C"), 1)
        ]
        wire = _render_loop_message({
            "role": "tool", "name": "rag_search",
            "content": {"found": True, "passages": passages},
        })["content"]
        for passage in passages[:2]:
            assert json.dumps(passage, ensure_ascii=False) in wire
        assert json.dumps(passages[2], ensure_ascii=False) not in wire

    def test_unparseable_output_raises_after_one_retry(self):
        # L 项新语义：内容解析失败先重试一次，连续两次不可解析才抛 ValueError
        fake = FakeOpenAIClient(["模型今天不听话", "还是不听话"])
        llm = OpenAICompatLLMClient(client=fake)
        with pytest.raises(ValueError):
            llm.next_step([{"role": "user", "content": "x"}], [])
        assert len(fake.calls) == 2  # 恰好重试了一次，不多打

    def test_json_parse_failure_retries_once_then_succeeds(self):
        fake = FakeOpenAIClient([
            "这不是 JSON",
            '{"type": "final", "content": "重试一次拿到了合法 JSON"}',
        ])
        llm = OpenAICompatLLMClient(client=fake)
        step = llm.next_step([{"role": "user", "content": "x"}], [])
        assert step["content"] == "重试一次拿到了合法 JSON"
        assert len(fake.calls) == 2

    def test_falls_back_when_response_format_param_rejected(self):
        # 供应商/SDK 不认 response_format 参数（TypeError/BadRequest）→ 退回普通模式
        fake = FakeOpenAIClient([
            TypeError("create() got an unexpected keyword argument 'response_format'"),
            '{"type": "final", "content": "退回普通模式也能答"}',
        ])
        llm = OpenAICompatLLMClient(client=fake)
        step = llm.next_step([{"role": "user", "content": "x"}], [])
        assert step["content"] == "退回普通模式也能答"

    def test_network_error_propagates_without_blind_retry(self):
        # L 项：网络/API 异常不再无差别重打——直接抛给上层（loop 降级），只调用一次
        fake = FakeOpenAIClient([RuntimeError("connection reset")])
        llm = OpenAICompatLLMClient(client=fake)
        with pytest.raises(RuntimeError):
            llm.next_step([{"role": "user", "content": "x"}], [])
        assert len(fake.calls) == 1  # 未盲重试放大调用量


# ── 与 AgentLoop 端到端（用假 client 驱动真实 loop）──────────────────

class TestEndToEndWithAgentLoop:
    def test_tool_call_then_final_drives_loop(self):
        llm = _client([
            "查",  # classify_intent
            '{"type": "tool_call", "tool": "get_entity", "args": {"name_or_id": "影阳指挥官"}}',
            '{"type": "final", "content": "影阳指挥官已找到 [《钛帝国》第17页]。", "sources": []}',
        ])
        tools = {"get_entity": lambda name_or_id: {"found": True, "page": {"name_zh": name_or_id}}}
        loop = AgentLoop(llm=llm, tools=tools)

        result = loop.run("影阳指挥官是什么？")

        assert result.intent == "查"
        assert result.degraded is False
        assert result.tool_calls == ["get_entity"]
        assert "影阳指挥官" in result.answer

    def test_bad_json_midloop_degrades_to_rag_search(self):
        llm = _client([
            "查",             # classify_intent
            "彻底不是 JSON",   # 内容解析失败 → 重试一次
            "重试还不是 JSON",  # 仍失败 → next_step 抛 ValueError → loop.run 降级
        ])
        tools = {
            "rag_search": lambda query: {
                "found": True,
                "passages": [{"text": "兜底段落", "book": "测试书", "page": 3}],
            }
        }
        loop = AgentLoop(llm=llm, tools=tools)

        result = loop.run("触发解析失败")

        assert result.degraded is True
        assert "rag_search" in result.tool_calls
        assert "测试书" in result.answer


def test_unknown_provider_without_overrides_raises():
    with pytest.raises(ValueError):
        OpenAICompatLLMClient(provider="不存在的供应商", client=object())


def test_multiturn_recall_keeps_assistant_history_in_json_protocol():
    """Reproduce the live provider's blank JSON response after plain prose history."""
    from agent.context import SessionContext

    class JsonHistoryClient(FakeOpenAIClient):
        def _create(self, **kwargs):
            if kwargs.get("response_format"):
                for message in kwargs["messages"]:
                    if message["role"] == "assistant":
                        try:
                            previous = json.loads(message["content"])
                            assert previous["type"] == "final"
                        except (ValueError, TypeError, KeyError, AssertionError):
                            self.calls.append(kwargs)
                            return SimpleNamespace(choices=[SimpleNamespace(
                                message=SimpleNamespace(content="   "))])
            return super()._create(**kwargs)

    original = 'Tau Empire / Copper "Lantern" 742\n钛帝国'
    fake = JsonHistoryClient([
        "闲聊", json.dumps({"type": "final", "content": original}),
        "闲聊", json.dumps({"type": "final", "content": original}),
    ])
    session = SessionContext()
    loop = AgentLoop(OpenAICompatLLMClient(client=fake), {})
    loop.run("Remember my army and nickname", session)
    result = loop.run("What army and nickname did I tell you?", session)
    assert not result.degraded
    assert result.answer == original
    assert result.tool_calls == []
    assert len(fake.calls) == 4
    sent = fake.calls[-1]["messages"]
    prior = next(m for m in sent if m["role"] == "assistant")
    assert json.loads(prior["content"])["content"] == original
    assert session.history[1]["content"] == original


# R7 provider captures, copied verbatim from native-first-step.json.
_DSML_CAPTURES = ['\n\n                \n                                      \n                                               {"name_or_id": "Helbrute"}</｜｜DSML｜｜ parameter>\n<｜｜DSML｜｜ parameter name="tool" string="true">get_datasheet</｜｜DSML｜｜ parameter>\n</｜｜DSML｜｜ invoke>\n</｜｜DSML｜｜ calls>', '\n\n                \n                                      \n                                               {"name_or_id": "Helbrute"}</｜｜DSML｜｜ parameter>\n<｜｜DSML｜｜ parameter name="tool" string="true">get_datasheet</｜｜DSML｜｜ parameter>\n</｜｜DSML｜｜ invoke>\n</｜｜DSML｜｜ calls>', '\n\n                \n                                      \n{"name_or_id": "Intercessor Squad"}\n</｜｜DSML｜｜ invoke>\n<｜｜DSML｜｜ invoke name="calc_points">\n{"unit_list": ["Intercessor Squad"]}\n</｜｜DSML｜｜ invoke>\n</｜｜DSML｜｜ calls>', '\n\n                \n                                               {"name_or_id": "Intercessor Squad"}}</｜｜DSML｜｜ parameter>\n</｜｜DSML｜｜ invoke>\n</｜｜DSML｜｜ calls>']

_DSML_TOOLS = [{"name": name, "description": name} for name in (
    "get_datasheet", "calc_points", "search_wiki",
)]


@pytest.mark.parametrize("index", range(4))
def test_dsml_captured_first_steps(index):
    raw = _DSML_CAPTURES[index]
    llm = _client([raw, raw])
    if index == 3:
        # This truncated retry has no tool identity; arguments cannot identify it.
        from agent.public_errors import public_failure
        with pytest.raises(ValueError) as caught:
            llm.next_step([], _DSML_TOOLS)
        assert public_failure(caught.value).category == "invalid_response"
        assert len(llm.client.calls) == 2
    else:
        expected = ({"type": "tool_call", "tool": "get_datasheet",
                     "args": {"name_or_id": "Helbrute"}} if index < 2 else
                    {"type": "tool_call", "tool": "calc_points",
                     "args": {"unit_list": ["Intercessor Squad"]}})
        assert llm.next_step([], _DSML_TOOLS) == expected
        assert len(llm.client.calls) == 1


@pytest.mark.parametrize("body, expected", [
    ('{"query": "a } quoted brace"}', {"query": "a } quoted brace"}),
    ('<｜｜DSML｜｜ parameter name="query" string="true">123</｜｜DSML｜｜ parameter>'
     '<｜｜DSML｜｜ parameter name="limit">5</｜｜DSML｜｜ parameter>'
     '<｜｜DSML｜｜ parameter name="flags">[true, null]</｜｜DSML｜｜ parameter>',
     {"query": "123", "limit": 5, "flags": [True, None]}),
])
def test_dsml_registered_invoke_decodes_arguments(body, expected):
    raw = '<｜｜DSML｜｜ invoke name="search_wiki">' + body + '</｜｜DSML｜｜ invoke>'
    assert _client([raw]).next_step([], _DSML_TOOLS) == {
        "type": "tool_call", "tool": "search_wiki", "args": expected,
    }


def test_dsml_explicit_tool_and_json_args_parameters():
    raw = ('<｜｜DSML｜｜ invoke name="tool_call">'
           '<｜｜DSML｜｜ parameter name="tool">"get_datasheet"</｜｜DSML｜｜ parameter>'
           '<｜｜DSML｜｜ parameter name="args">{"name_or_id":"Helbrute"}</｜｜DSML｜｜ parameter>'
           '</｜｜DSML｜｜ invoke>')
    assert _client([raw]).next_step([], _DSML_TOOLS) == {
        "type": "tool_call", "tool": "get_datasheet", "args": {"name_or_id": "Helbrute"},
    }


@pytest.mark.parametrize("raw", [
    '<｜｜DSML｜｜ invoke name="unknown">{"name_or_id":"Helbrute"}</｜｜DSML｜｜ invoke>',
    '<｜｜DSML｜｜ invoke>{"name_or_id":"Helbrute"}</｜｜DSML｜｜ invoke>',
    '<｜｜DSML｜｜ invoke name="get_datasheet">'
    '<｜｜DSML｜｜ parameter name="tool" string="true">calc_points</｜｜DSML｜｜ parameter>'
    '<｜｜DSML｜｜ parameter name="args">{}</｜｜DSML｜｜ parameter></｜｜DSML｜｜ invoke>',
    '<｜｜DSML｜｜ invoke name="get_datasheet">{"name_or_id":</｜｜DSML｜｜ invoke>',
    '<｜｜DSML｜｜ invoke name="get_datasheet">[]</｜｜DSML｜｜ invoke>',
    '<｜｜DSML｜｜ invoke name="search_wiki">'
    '<｜｜DSML｜｜ parameter name="query">not JSON</｜｜DSML｜｜ parameter></｜｜DSML｜｜ invoke>',
    '<｜｜DSML｜｜ invoke name="search_wiki">'
    '<｜｜DSML｜｜ parameter name="query" string="true">a</｜｜DSML｜｜ parameter>'
    '<｜｜DSML｜｜ parameter name="query" string="true">b</｜｜DSML｜｜ parameter></｜｜DSML｜｜ invoke>',
])
def test_dsml_unrecoverable_is_invalid_response(raw):
    from agent.public_errors import public_failure
    llm = _client([raw, raw])
    with pytest.raises(ValueError) as caught:
        llm.next_step([], _DSML_TOOLS)
    failure = public_failure(caught.value)
    assert failure.category == "invalid_response"
    assert failure.retryable is False


def test_dsml_multiple_invokes_use_first_recoverable_step_only():
    raw = ('<｜｜DSML｜｜ invoke name="get_datasheet">{"name_or_id":"Helbrute"}</｜｜DSML｜｜ invoke>'
           '<｜｜DSML｜｜ invoke name="calc_points">{"unit_list":["Intercessor Squad"]}</｜｜DSML｜｜ invoke>')
    assert _client([raw]).next_step([], _DSML_TOOLS) == {
        "type": "tool_call", "tool": "get_datasheet", "args": {"name_or_id": "Helbrute"},
    }


@pytest.mark.parametrize("step", [
    {"type": "tool_call", "tool": "get_datasheet", "args": {"name_or_id": "Helbrute"}},
    {"type": "final", "content": "No markup conversion", "sources": [{"book": "test", "page": 1}]},
])
def test_dsml_change_preserves_normal_json_steps(step):
    assert _client([json.dumps(step)]).next_step([], _DSML_TOOLS) == step


def test_unrecoverable_dsml_retry_is_corrective_and_does_not_mutate_history():
    raw = _DSML_CAPTURES[3]
    expected = {"type": "tool_call", "tool": "get_datasheet", "args": {"name_or_id": "Intercessor Squad"}}
    llm = _client([raw, json.dumps(expected)])
    history = [{"role": "user", "content": "Intercessor Squad?"}]
    assert llm.next_step(history, _DSML_TOOLS) == expected
    first, retry = llm.client.calls
    assert retry["messages"][:-1] == first["messages"]
    assert retry["messages"][-1] == {
        "role": "user", "content": "请只输出一个 JSON 步骤对象，不要输出工具调用标记。",
    }
    assert history == [{"role": "user", "content": "Intercessor Squad?"}]


# ── F10: oversized tool results are cut at line boundaries, never silently ──

def _wire_payload(name, payload):
    wire = _render_loop_message({"role": "tool", "name": name, "content": payload})["content"]
    head, body = wire.split("\n", 1)
    assert head == f"[工具 {name} 返回]"
    return wire, json.loads(body)


def test_oversized_mapping_field_is_cut_at_a_line_boundary_with_a_note():
    from agent.llm_client import _TOOL_MESSAGE_LIMIT

    lines = [f"Rule line {n:03d}: the effect continues here." for n in range(300)]
    payload = {"found": True, "page": "\n".join(lines), "source_scope": "official card"}
    wire, packed = _wire_payload("get_entity", payload)
    assert len(wire) <= _TOOL_MESSAGE_LIMIT + 40
    assert packed["source_scope"] == "official card"
    kept = packed["page"].split("\n")
    assert kept and kept == lines[:len(kept)] and len(kept) < len(lines)
    note = packed["_truncated_fields"]["page"]
    assert note["omitted_lines"] == len(lines) - len(kept)
    assert note["omitted_chars"] == len(payload["page"]) - len(packed["page"])
    assert "get_entity" in note["requery"]
    assert "_omitted_fields" not in packed


def test_oversized_mapping_list_keeps_whole_leading_items_with_a_note():
    rows = [{"name": f"Unit {n}", "text": "x" * 180} for n in range(60)]
    _, packed = _wire_payload("search_wiki", {"found": True, "results": rows})
    kept = packed["results"]
    assert kept == rows[:len(kept)] and 0 < len(kept) < len(rows)
    assert packed["_truncated_fields"]["results"]["omitted_items"] == len(rows) - len(kept)


def test_oversized_single_passage_is_bounded_with_a_note():
    from agent.llm_client import _TOOL_MESSAGE_LIMIT

    lines = [f"Section text line {n:03d} of a very long rule passage." for n in range(200)]
    passage = {"book": "Core Rules", "page": 7, "text": "\n".join(lines)}
    wire, packed = _wire_payload("rag_search", {"found": True, "passages": [passage]})
    assert len(wire) <= _TOOL_MESSAGE_LIMIT + 40
    [kept] = packed["passages"]
    assert kept["book"] == "Core Rules" and kept["page"] == 7
    kept_lines = kept["text"].split("\n")
    assert kept_lines == lines[:len(kept_lines)] and len(kept_lines) < len(lines)
    note = packed["_truncated_passage"]
    assert note["index"] == 0
    assert note["omitted_lines"] == len(lines) - len(kept_lines)
    assert note["omitted_chars"] == len(passage["text"]) - len(kept["text"])
    assert "rag_search" in note["requery"]


def test_datasheet_packing_discloses_every_dropped_field():
    weapons = [{"name": f"Gun {n}", "profile": "A2 BS3+ S5 AP-1 D1 " * 4} for n in range(40)]
    payload = {
        "found": True,
        "datasheet": {"unit_id": "1", "name_en": "Unit", "faction": "SM", "models": [],
                      "keywords": ["INFANTRY"] * 200, "points": [{"models": 5, "cost": 90}],
                      "weapons": weapons},
        "datasheet_zh": {"名称": "单位", "说明": "长" * 3000},
    }
    _, packed = _wire_payload("get_datasheet", payload)
    dropped = set(packed.get("_omitted_fields", []))
    card = packed["datasheet"]
    for key in ("keywords", "points"):
        assert key in card or f"datasheet.{key}" in dropped, key
    assert "datasheet_zh" in packed or "datasheet_zh" in dropped
    assert packed["_omitted_weapon_rows"] == len(weapons) - len(card["weapons"])
