from copy import deepcopy

import pytest

from agent import tools as agent_tools
from agent.context import SessionContext
from agent.llm_client import _render_loop_message
from agent.loop import AgentLoop
from wiki_engine.models import WikiPage, WikiPageFrontmatter


class ScriptedLLM:
    def __init__(self, *steps):
        self.steps = iter(steps)
        self.messages = []

    def classify_intent(self, user_input):
        return "查"

    def next_step(self, messages, tool_specs):
        self.messages.append(deepcopy(messages))
        return next(self.steps)


def _tool(tool, **args):
    return {"type": "tool_call", "tool": tool, "args": args}


FINAL = {"type": "final", "content": "Scripted response"}


@pytest.fixture
def glossary(tmp_path, monkeypatch):
    monkeypatch.setattr(agent_tools, "CORE_RULES_DIR", tmp_path)
    pages = {}
    for rule_id, english, chinese, aliases, page_number in (
        ("infiltrators", "Infiltrators", "渗透者", ["渗透"], 82),
        ("scouts", "Scouts", "斥候", [], 83),
    ):
        page = WikiPage(WikiPageFrontmatter(
            id=rule_id, name_en=english, name_zh=chinese, aliases=aliases,
            type="core-rule", sources=[{"book": "Fixture Rules", "pages": [page_number]}],
        ), body=f"Fixture definition of {english}.")
        (tmp_path / f"{rule_id}.md").write_text(page.to_markdown(), encoding="utf-8")
        pages[rule_id] = page
    return pages


@pytest.fixture
def registered_tools():
    entity_inputs = []

    def get_entity(name_or_id):
        entity_inputs.append(name_or_id)
        if name_or_id == "渗透者":
            return {"found": False, "resolved_via": {
                "confidence": "ambiguous", "candidates": ["渗透者小队", "虚空渗透者"]}}
        return {"found": True, "page": {"fm": {"type": "unit"}, "body": name_or_id}}

    return entity_inputs, {
        "get_entity": get_entity,
        "get_keyword_definition": agent_tools.get_keyword_definition,
        "rag_search": lambda query: {"found": True, "passages": [{"text": query}]},
        "calc_points": lambda unit_list: {"found": True, "units": [{"points": 100}]},
    }


def test_saved_semantic_path_receives_glossary_before_following_unit_candidates(glossary, registered_tools):
    entity_inputs, tools = registered_tools
    llm = ScriptedLLM(
        _tool("get_entity", name="渗透者"),
        _tool("get_entity", name_or_id="渗透者"),
        _tool("get_entity", name_or_id="渗透者小队"),
        _tool("rag_search", query="星际战士 渗透者小队 Omni-scramblers Helix Gauntlet Infiltrator Comms Array 技能效果"),
        FINAL,
    )

    result = AgentLoop(llm, tools=tools, max_steps=5).run("渗透者技能的效果是什么？")

    assert "name_or_id" in llm.messages[1][-1]["content"]
    message = _render_loop_message(llm.messages[2][-1])["content"]
    assert "[工具 get_keyword_definition 返回]" in message
    assert glossary["infiltrators"].body in message
    assert "Fixture Rules" in message
    assert glossary["infiltrators"].fm.sources[0] in result.sources
    assert entity_inputs == ["渗透者小队"]
    assert result.tool_calls == ["get_keyword_definition", "get_entity", "rag_search"]
    assert not result.degraded
    assert len(llm.messages) == 5


@pytest.mark.parametrize(("question", "name", "rule"), [
    ("「渗透者」这个通用技能是什么意思？", "渗透者", "infiltrators"),
    ("渗透规则的定义是什么？", "渗透", "infiltrators"),
    ("What does the Scouts ability do?", "scouts", "scouts"),
    ('What does the "Infiltrators" rule do?', "INFILTRATORS", "infiltrators"),
])
def test_explicit_glossary_definition_routes_exact_label(glossary, registered_tools, question, name, rule):
    entity_inputs, tools = registered_tools
    llm = ScriptedLLM(_tool("get_entity", name_or_id=name), FINAL)

    result = AgentLoop(llm, tools=tools, max_steps=2).run(question)

    assert result.tool_calls == ["get_keyword_definition"]
    assert result.sources == glossary[rule].fm.sources
    assert entity_inputs == []
    assert not result.degraded


@pytest.mark.parametrize(("question", "name"), [
    ("渗透者小队技能的效果是什么？", "渗透者"),
    ("星际战士的渗透者技能的效果是什么？", "渗透者"),
    ("渗透者 (SM) 技能的效果是什么？", "渗透者 (SM)"),
    ("渗透者技能的效果是什么？", "渗透者小队"),
    ("渗透者现在多少点？", "渗透者"),
    ("渗透者是什么？", "渗透者"),
    ("What is Scouts?", "Scouts"),
    ("渗透者技能的效果是什么？小队又有多少点？", "渗透者"),
    ("无匹配规则的效果是什么？", "无匹配"),
    ("infiltrators-技能的效果是什么？", "infiltrators-"),
])
def test_non_definition_or_unattested_lookup_stays_with_entity(glossary, registered_tools, question, name):
    entity_inputs, tools = registered_tools
    llm = ScriptedLLM(_tool("get_entity", name_or_id=name), FINAL)

    result = AgentLoop(llm, tools=tools).run(question)

    assert entity_inputs == [name]
    assert result.tool_calls == ["get_entity"]
    assert not result.degraded


def test_ambiguous_glossary_alias_stays_with_entity(glossary, registered_tools):
    core_dir = agent_tools.CORE_RULES_DIR
    other = glossary["scouts"]
    other.fm.aliases.append("渗透者")
    (core_dir / "scouts.md").write_text(other.to_markdown(), encoding="utf-8")
    entity_inputs, tools = registered_tools
    llm = ScriptedLLM(_tool("get_entity", name_or_id="渗透者"), FINAL)

    result = AgentLoop(llm, tools=tools).run("渗透者技能的效果是什么？")

    assert result.tool_calls == ["get_entity"]
    assert entity_inputs == ["渗透者"]


def test_unsourced_glossary_hit_stays_with_entity(glossary, registered_tools):
    page = glossary["infiltrators"]
    page.fm.sources = []
    (agent_tools.CORE_RULES_DIR / "infiltrators.md").write_text(page.to_markdown(), encoding="utf-8")
    entity_inputs, tools = registered_tools
    llm = ScriptedLLM(_tool("get_entity", name_or_id="渗透者"), FINAL)

    result = AgentLoop(llm, tools=tools).run("渗透者技能的效果是什么？")

    assert result.tool_calls == ["get_entity"]
    assert entity_inputs == ["渗透者"]


def test_prior_unit_context_keeps_entity_lookup(glossary, registered_tools):
    entity_inputs, tools = registered_tools
    session = SessionContext()
    session.append_turn("user", "告诉我星际战士渗透者小队的信息")
    llm = ScriptedLLM(_tool("get_entity", name_or_id="渗透者"), FINAL)

    result = AgentLoop(llm, tools=tools).run("渗透者技能的效果是什么？", session)

    assert result.tool_calls == ["get_entity"]
    assert entity_inputs == ["渗透者"]


def test_explicit_points_tool_remains_available(glossary, registered_tools):
    _, tools = registered_tools
    llm = ScriptedLLM(_tool("calc_points", unit_list=["渗透者"]), FINAL)

    result = AgentLoop(llm, tools=tools).run("渗透者现在多少点？")

    assert result.tool_calls == ["calc_points"]
    assert not result.degraded
