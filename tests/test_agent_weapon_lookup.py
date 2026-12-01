"""Weapon lookup through the registered agent tool and a temporary SQLite DB."""
from contextlib import closing
import sqlite3

import pytest

from agent import tools
from agent.loop import AgentLoop
from db_compile.schema import ALL_DDL


@pytest.fixture
def weapon_db(tmp_path, monkeypatch):
    path = tmp_path / "weapons.sqlite"
    with closing(sqlite3.connect(path)) as db, db:
        for ddl in ALL_DDL:
            db.execute(ddl)
        db.executemany("INSERT INTO factions (id, name) VALUES (?, ?)", [
            ("TAU", "T’au Empire"), ("AM", "Astra Militarum"),
        ])
        db.executemany("INSERT INTO units (id, faction_id, name_en, name_zh) VALUES (?, ?, ?, ?)", [
            ("u1", "TAU", "Commander Shadowsun", "影阳指挥官"),
            ("u2", "TAU", "Test Battlesuit", None),
            ("u3", "AM", "Test Gunner", None),
        ])
        db.execute("INSERT INTO datasheets (id, name, source_id, link) VALUES (?, ?, ?, ?)", (
            "u1", "Commander Shadowsun", "Faction Pack T’au Empire/page_3", None,
        ))
        db.executemany(
            "INSERT INTO weapons VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)", [
                ("w1", "u1", "高能融合炮", "High-energy fusion blaster", "18", "1", "2", "10", "-4", "D6", '["melta 2"]'),
                ("w2", "u2", "加农·炮", "Test cannon", "24", "2", "4", "8", "-2", "D3", '["HEAVY, BLAST"]'),
                ("w3", "u3", "加农·炮", "Test cannon", "24", "2", "4", "9", "-2", "D3", '["blast", "heavy"]'),
                ("w4", "u3", "加农·炮", "Test cannon", "24", "2", "4", "8", "-2", "D3", '["blast", "heavy"]'),
                ("w5", "u2", "双联高能融合炮", "Twin high-energy fusion blaster", "18", "2", "2", "9", "-4", "D6", None),
            ],
        )
    monkeypatch.setattr(tools, "DB_PATH", path)
    return path


def lookup(**args):
    assert "get_weapon_profile" in tools.TOOLS
    return tools.TOOLS["get_weapon_profile"](**args)


@pytest.mark.parametrize("name", ["高能融合炮", "  HIGH ENERGY FUSION BLASTER  "])
def test_weapon_name_resolves_profile_and_carrier(weapon_db, name):
    result = lookup(name=name)
    assert result["found"] and not result["ambiguous"]
    match, = result["matches"]
    profile = match["profile"]
    assert (profile["range"], profile["a"], profile["bs_ws"]) == ("18", "1", "2")
    assert (profile["s"], profile["ap"], profile["d"], profile["keywords"]) == (
        "10", "-4", "D6", ["melta 2"],
    )
    assert match["unit"] == {
        "unit_id": "u1", "name_en": "Commander Shadowsun", "name_zh": "影阳指挥官",
        "faction_id": "TAU", "faction": "T’au Empire",
    }
    source, = result["sources"]
    assert (source["unit_id"], source["name"], source["page"], source["date"]) == (
        "u1", "Faction Pack T’au Empire", 3, None,
    )


def test_separator_variant_returns_every_carrier_and_marks_different_profiles(weapon_db):
    result = lookup(name="加农.炮")
    assert result["found"] and result["ambiguous"]
    assert result["profile_count"] == 2
    assert {(row["profile"]["s"], row["unit"]["faction_id"]) for row in result["matches"]} == {
        ("8", "TAU"), ("8", "AM"), ("9", "AM"),
    }


def test_pagination_retains_global_ambiguity(weapon_db):
    with closing(sqlite3.connect(weapon_db)) as db, db:
        db.executemany("INSERT INTO weapons SELECT ?, unit_id, name_zh, name_en, range, a, "
                       "bs_ws, s, ap, d, keywords_json FROM weapons WHERE id = 'w2'",
                       [(f"extra-{i}",) for i in range(3)])
    first = lookup(name="Test cannon")
    second = lookup(name="Test cannon", offset=first["next_offset"])
    assert first["total"] == second["total"] == 6
    assert first["ambiguous"] and second["ambiguous"]
    assert second["next_offset"] is None
    matches = first["matches"] + second["matches"]
    assert len(matches) == len({row["weapon_id"] for row in matches}) == 6


def test_miss_is_independent_of_partial_name_match(weapon_db):
    result = lookup(name="融合炮")
    assert result["found"] is False and result["matches"] == []
    assert "不代表" in result["note"] and "rag_search" in result["note"]


def test_missing_database_does_not_create_a_file(tmp_path):
    path = tmp_path / "absent.sqlite"
    result = lookup(name="Test cannon", db_path=path)
    assert result["found"] is False and result["reason"] == "db_unavailable"
    assert not path.exists()


def test_agent_receives_miss_and_can_then_request_corpus_search(weapon_db):
    class ScriptedLLM:
        def classify_intent(self, question):
            return "查"

        def next_step(self, messages, specs):
            observed = [m["name"] for m in messages if m["role"] == "tool"]
            if not observed:
                return {"type": "tool_call", "tool": "get_weapon_profile", "args": {"name": "融合炮"}}
            if observed == ["get_weapon_profile"]:
                assert messages[-1]["content"]["found"] is False
                return {"type": "tool_call", "tool": "rag_search", "args": {"query": "融合炮"}}
            return {"type": "final", "content": "补充检索结果"}

    def search(query):
        return {"found": True, "passages": [{"text": "融合炮", "book": "测试书", "page": 3}]}

    result = AgentLoop(ScriptedLLM(), tools={**tools.TOOLS, "rag_search": search}).run("融合炮的属性")
    assert not result.degraded
    assert result.tool_calls == ["get_weapon_profile", "rag_search"]


def test_late_miss_keeps_verified_weapon_profile(weapon_db):
    class ScriptedLLM:
        def classify_intent(self, question):
            return "查"

        def next_step(self, messages, specs):
            observed = [m["name"] for m in messages if m["role"] == "tool"]
            if not observed:
                return {"type": "tool_call", "tool": "get_weapon_profile", "args": {"name": "高能融合炮"}}
            if observed == ["get_weapon_profile"]:
                return {"type": "tool_call", "tool": "search_wiki", "args": {"query": "other profile"}}
            raise RuntimeError("synthetic synthesis failure")

    result = AgentLoop(ScriptedLLM(), tools={
        **tools.TOOLS, "search_wiki": lambda query: {"found": False},
        "rag_search": lambda query: {"found": False, "passages": []},
    }).run("高能融合炮的属性")
    assert result.degraded and result.tool_calls == ["get_weapon_profile", "search_wiki"]
    assert "Commander Shadowsun" in result.answer and "S 10" in result.answer
    assert any(source.get("page") == 3 for source in result.sources)


def test_web_answer_cites_each_carrier_once_and_never_a_miss(weapon_db):
    from agent.loop import AgentResult
    from web_api.formatter import _derive_cites
    from web_api.trace import TraceRecorder

    recorder = TraceRecorder(tools.TOOLS)
    recorded = recorder.wrapped_tools()["get_weapon_profile"]
    recorded(name="高能融合炮")
    recorded(name="加农·炮")
    recorded(name="不存在的武器")

    cites = _derive_cites(AgentResult(answer="S10", intent="查"), recorder)
    assert [(c.n, c.book, c.term, c.section, c.page) for c in cites] == [
        (1, "L3 结构库 · T’au Empire", "High-energy fusion blaster · Commander Shadowsun", "武器属性", None),
        (2, "L3 结构库 · Astra Militarum", "Test cannon · Test Gunner", "武器属性", None),
        (3, "L3 结构库 · T’au Empire", "Test cannon · Test Battlesuit", "武器属性", None),
    ]
