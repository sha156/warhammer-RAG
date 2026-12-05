"""tests/test_web_api_stage3.py — Stage 3 结构化回答契约 + formatter 测试。

覆盖：richtext tokenizer（各 span 类型）、entityCard 映射（真 DB 的 Broadside）、
formatter 端到端（Fake LLM，断言 A 类槽位确定性正确 + B 类经 tokenizer 成 RichText）、
FastAPI 无 key 降级不崩、防目录穿越。
"""
from __future__ import annotations

from pathlib import Path

import pytest

from agent.loop import AgentLoop, AgentResult
from web_api.contract import Answer, InlineCite, InlineText
from web_api.entity_card import build_entity_card
from web_api.formatter import format_answer, run_and_format
from web_api.richtext import to_richtext
from web_api.trace import TraceRecorder

DB_PATH = Path(__file__).resolve().parent.parent / "db" / "wh40k.sqlite"


# ── richtext tokenizer ────────────────────────────────────────────

def _kinds(rt):
    return [(x.t, getattr(x, "s", None) if isinstance(x, InlineText) else x.n) for x in rt]


def test_tokenizer_num_kw_strong_cite():
    rt = to_richtext("【重型】未移动 +1 命中 → 3+ 命中（67%），**值得带** [2]")
    kinds = _kinds(rt)
    assert ("kw", "[重型]") in kinds
    assert ("num", "3+") in kinds
    assert ("num", "67%") in kinds
    assert ("strong", "值得带") in kinds
    assert ("cite", 2) in kinds


def test_tokenizer_cite_vs_keyword_disambiguation():
    rt = to_richtext("[2] 是引用，[毁灭伤害] 是关键词")
    types = [x.t for x in rt]
    assert "cite" in types
    assert any(x.t == "kw" and x.s == "[毁灭伤害]" for x in rt)


def test_tokenizer_stat_tokens():
    rt = to_richtext("S12 AP-4 D6+1 打出 5++ 无效")
    nums = [x.s for x in rt if isinstance(x, InlineText) and x.t == "num"]
    assert "S12" in nums and "AP-4" in nums and "D6+1" in nums and "5++" in nums


def test_tokenizer_empty():
    assert to_richtext("") == []


def test_tokenizer_no_number_leak_into_keyword():
    rt = to_richtext("【重型2】")
    # 关键词内部的数字不应被切成独立 num span
    assert len(rt) == 1 and rt[0].t == "kw" and rt[0].s == "[重型2]"


# ── entityCard 映射（真 DB）───────────────────────────────────────

@pytest.mark.skipif(not DB_PATH.exists(), reason="wh40k.sqlite 不存在")
def test_entity_card_from_real_datasheet():
    from agent.tools import get_datasheet
    res = get_datasheet("Broadside Battlesuits")
    assert res.get("found")
    card = build_entity_card(res, hot_weapon="rail")
    assert card is not None
    assert card.name_en == "Broadside Battlesuits"
    assert card.name_zh  # 中文名非空
    # 属性格顺序 M/T/SV/W/LD/OC
    assert [s.lab for s in card.stats][:6] == ["M", "T", "SV", "W", "LD", "OC"]
    # 点数由 points_options 拼接
    assert "/" in card.pts
    # 焦点武器 hot 命中 rail
    assert any(w.hot and "rail" in w.name.lower() for w in card.ranged)
    # 近战武器 range 本地化
    assert card.melee and card.melee[0].range == "近战"
    # 诚实：src 不含伪造页码，标结构库来源
    assert "L3 结构库" in card.src


def test_entity_card_not_found_returns_none():
    assert build_entity_card({"found": False}, None) is None
    assert build_entity_card({}, None) is None


# ── formatter 端到端（Fake LLM）───────────────────────────────────

class _FakeStructurer:
    """返回固定结构化槽位，验证 B 类槽位经 tokenizer 成 RichText。"""

    def structure(self, question, prose, evidence, cites):
        return {
            "verdict": {"label": "值得带", "labelEn": "Sanctioned",
                        "lede": "对帝国骑士每轮约 2.3 伤，**值得带**"},
            "calc": ["【重型】未移动 → 3+ 命中 [1]", "S12 对 T12 → 4+ 穿防"],
            "sensitivity": {"title": "◭ 敏感性", "text": "有【标记】时命中 2+"},
            "followups": ["换武器打步兵？", "对比铁手将军"],
        }


def _fake_agent_result(prose="散文答案", degraded=False, sources=None):
    return AgentResult(answer=prose, intent="判", tool_calls=["get_datasheet"],
                       degraded=degraded, sources=sources or [])


def test_formatter_derives_slots_and_richtext():
    rec = TraceRecorder({})
    # 手动塞一条 get_datasheet 证据模拟工具已跑
    rec.last_result["get_datasheet"] = {
        "found": True,
        "datasheet": {"name_en": "X", "name_zh": "测试单位", "faction": "钛帝国",
                      "points_options": [{"line": "1", "desc": "1 model", "cost": 80}],
                      "keywords": ["A"], "models": [{"m": "5\"", "t": "6", "sv": "2+",
                      "invuln": "-", "w": "8", "ld": "7+", "oc": "2"}],
                      "weapons": [{"name": "gun", "kind": "ranged", "range": "60",
                      "a": "2", "bs_ws": "4", "s": "12", "ap": "-4", "d": "D6+1",
                      "keywords": []}]},
    }
    ans = format_answer("测试问题", _fake_agent_result(), rec, _FakeStructurer())
    assert isinstance(ans, Answer)
    # A 类：entityCard 来自证据
    assert ans.entity_card is not None and ans.entity_card.name_zh == "测试单位"
    # B 类：verdict.lede 经 tokenizer 有 strong span
    assert any(isinstance(x, InlineText) and x.t == "strong" for x in ans.verdict.lede)
    # calc 步骤有 kw + cite span
    assert len(ans.calc) == 2
    flat = [x for step in ans.calc for x in step.text]
    assert any(isinstance(x, InlineCite) for x in flat)
    # sensitivity 有 kw span
    assert ans.sensitivity is not None
    assert any(isinstance(x, InlineText) and x.t == "kw" for x in ans.sensitivity.text)
    # followups
    assert ans.followups == ["换武器打步兵？", "对比铁手将军"]
    # summary 确定性
    assert "引用" in ans.summary


def test_formatter_keeps_evidence_page_cited_after_an_earlier_search():
    book = "Core Rules - New 40K Core Rules"
    sources = [{"book": book, "page": page, "text": "Earlier search passage"}
               for page in (16, 16, 17, 34, 40, 62, 81, 85)]
    sources.append({"book": book, "page": 18, "section_excerpt": "05.04",
                    "text": "Any excess attacks are lost."})
    result = _fake_agent_result(
        prose=f"剩余攻击作废 [《{book}》第18页]。另见《{book}》第99页。",
        sources=[*sources, {"book": book, "page": 99}],
    )
    recorder = TraceRecorder({})
    recorder.last_result["rag_search"] = {"found": True, "passages": sources}

    answer = format_answer("目标全灭后怎么处理？", result, recorder)

    assert [cite.page for cite in answer.cites] == [16, 17, 34, 40, 62, 18]
    cite = answer.cites[-1]
    assert (cite.book, cite.section) == (book, "05.04")
    assert [span.n for span in answer.verdict.lede if isinstance(span, InlineCite)] == [cite.n]


def test_formatter_keeps_inline_source_when_layout_replaces_its_citation():
    class WrongPageLayout:
        def structure(self, question, prose, evidence, cites):
            other_page = next(cite for cite in cites if cite["page"] == 17)
            return {"verdict": {"lede": f"剩余攻击作废 [{other_page['n']}]。"}}

    book = "Core Rules - New 40K Core Rules"
    sources = [{"book": book, "page": 17, "text": "Gather Attack Dice"},
               {"book": book, "page": 18, "text": "Any excess attacks are lost."}]
    result = _fake_agent_result(prose=f"剩余攻击作废 [《{book}》第18页]。", sources=sources)
    recorder = TraceRecorder({})
    recorder.last_result["rag_search"] = {"found": True, "passages": sources}

    answer = format_answer("目标全灭后怎么处理？", result, recorder, WrongPageLayout())

    page_by_number = {cite.n: cite.page for cite in answer.cites}
    assert [page_by_number[span.n] for span in answer.verdict.lede if isinstance(span, InlineCite)] == [18]


def test_formatter_fallback_without_structurer():
    """无结构化器：verdict.lede 退化为散文整段，calc 空。"""
    rec = TraceRecorder({})
    ans = format_answer("问题", _fake_agent_result(prose="档案缺失"), rec, None)
    assert ans.verdict.label == "参谋回复"
    assert ans.verdict.lede  # 散文进 lede
    assert ans.calc == []


def test_formatter_degraded_flows_through():
    rec = TraceRecorder({})
    ans = format_answer("问题", _fake_agent_result(degraded=True), rec, None)
    assert ans.degraded is True
    assert "已降级兜底" in ans.summary


def test_trace_recorder_records_status():
    """录制器把未建模工具标 degraded。"""
    def fake_tool(**kw):
        return {"ok": False, "modeled": False, "note": "未建模"}
    rec = TraceRecorder({"simulate_combat": fake_tool})
    wrapped = rec.wrapped_tools()
    wrapped["simulate_combat"](attacker="a", defender="b")
    assert len(rec.steps) == 1
    assert rec.steps[0].status == "degraded"
    assert rec.steps[0].fn == "simulate_combat"


# ── FastAPI 降级 + 安全 ───────────────────────────────────────────

def test_contract_json_roundtrip_camelcase():
    """Answer.model_dump(by_alias=True) 出 camelCase，与前端 answer.ts 对齐。"""
    rec = TraceRecorder({})
    ans = format_answer("q", _fake_agent_result(), rec, _FakeStructurer())
    d = ans.model_dump(by_alias=True)
    assert "traceWarn" in d  # camelCase 别名
    assert "labelEn" in d["verdict"]
    # entityCard 键名也是 camelCase
    # （本例无 entityCard，跳过）


@pytest.mark.skipif(not DB_PATH.exists(), reason="wh40k.sqlite 不存在")
def test_codex_factions_units_card():
    """图鉴端点：阵营列表 → 单位列表 → 兵牌，真 DB。"""
    from web_api import codex

    factions = codex.list_factions(DB_PATH)
    assert len(factions) >= 20  # 25 有单位阵营
    top = factions[0]
    assert top["count"] > 0 and top["name"]
    # curated 中文名正确（不用众数——GC 不该是星界军）
    gc = next((f for f in factions if f["id"] == "GC"), None)
    if gc:
        assert gc["nameZh"] == "基因窃取者教派"

    units = codex.list_units(DB_PATH, top["id"])
    assert len(units) == top["count"]
    assert all("id" in u and "nameEn" in u for u in units)

    card = codex.unit_card(DB_PATH, units[0]["id"])
    assert card is not None and card.name_en


@pytest.mark.skipif(not DB_PATH.exists(), reason="wh40k.sqlite 不存在")
def test_codex_card_has_complete_abilities_and_meta():
    """图鉴兵牌补全：能力从 abilities 表取（完整）+ 装备/阵营关键词。"""
    from web_api import codex

    # Broadside：黑图中文能力层为空，但 abilities 表有 3 条（旧版会显示 0）
    card = codex.unit_card(DB_PATH, "000000433")
    assert card is not None
    assert len(card.abilities) >= 3
    names = [a.name for a in card.abilities]
    assert any("Advanced Armour" in n for n in names)
    # zh 模式装备已翻译（武器名映射自黑图层）
    assert card.loadout and "重型磁轨枪" in card.loadout
    assert card.faction_keywords  # 阵营关键词非空
    # 无效保护格式化为 N+（Custodes 有 invuln）
    custodes = codex.unit_card(DB_PATH, "000000001")
    if custodes and custodes.invuln:
        assert custodes.invuln.endswith("+")

    _assert_captain_ability_evidence()


def _assert_captain_ability_evidence():
    from agent.llm_client import _render_loop_message
    from agent.tools import get_datasheet
    from web_api.codex import unit_card

    named = get_datasheet("Captain", db_path=DB_PATH)
    assert named["datasheet"]["unit_id"] == "000000073"
    result = get_datasheet("000000073", db_path=DB_PATH)
    assert result == named
    expected = ["Relic Shield", "Rites of Battle", "Finest Hour"]
    assert [a["name_en"] for a in result["abilities"]] == expected
    assert result["datasheet_zh"]["能力"] == []
    assert result["blacklibrary_faction_labels"] == ["破敌重誓"]

    wire = _render_loop_message({"role": "tool", "name": "get_datasheet", "content": result})["content"]
    assert all(ability["text"] in wire for ability in result["abilities"])
    assert "战斗之仪" not in wire
    chat = build_entity_card(result)
    zh = unit_card(DB_PATH, "000000073", lang="zh")
    en = unit_card(DB_PATH, "000000073", lang="en")
    assert [a.name for a in zh.abilities] == expected
    assert chat.abilities == zh.abilities == en.abilities
    assert chat.blacklibrary_faction_labels == zh.blacklibrary_faction_labels == ["破敌重誓"]
    assert en.blacklibrary_faction_labels is None


@pytest.mark.skipif(not DB_PATH.exists(), reason="wh40k.sqlite 不存在")
def test_codex_card_lang_toggle():
    """中英切换：zh 模式武器名本地化（黑图层）且数值仍英文权威；en 模式全英文。"""
    from web_api import codex

    zh = codex.unit_card(DB_PATH, "000000433", lang="zh")
    en = codex.unit_card(DB_PATH, "000000433", lang="en")
    assert zh and en
    # zh：武器名/关键词中文；en：英文
    assert zh.ranged[0].name == "重型磁轨枪"
    assert "重型" in [k.text for k in zh.ranged[0].kw]
    assert en.ranged[0].name == "Heavy rail rifle"
    # en 模式词条保持英文原文（库里就是小写，照实显示不改写），且与 zh 模式
    # 指向同一批词条——slug 是跨语言身份，两侧对不上就说明中英走了两套解析
    assert "heavy" in [k.text for k in en.ranged[0].kw]
    assert [k.slug for k in zh.ranged[0].kw] == [k.slug for k in en.ranged[0].kw]
    # 数值两种模式完全一致（英文权威表，黑图数值漂移不得渗入）
    for wz, we in zip(zh.ranged, en.ranged):
        assert (wz.a, wz.s, wz.ap, wz.d) == (we.a, we.s, we.ap, we.d)
    # 近战 range 本地化差异
    assert zh.melee[0].range == "近战" and en.melee[0].range == "Melee"
    # en 能力一律英文表
    assert all(not any("一" <= ch <= "鿿" for ch in a.name) for a in en.abilities)


def test_codex_card_zh_loadout_composition_legend(tmp_path):
    """Localize loadout, reject a stale community price and retain the English legend."""
    import json
    import sqlite3
    from contextlib import closing

    from tests.roster_fixtures import create_schema, insert_unit
    from web_api import codex

    db = tmp_path / "card.sqlite"
    uid = "940000001"
    intro = [{"type": "h3", "content": "单位构成"},
             {"type": "text", "content": [{"text": "1 艘浮空艇，95 分"}]}]
    with closing(sqlite3.connect(db)) as conn, conn:
        create_schema(conn)
        conn.execute("INSERT INTO factions(id,name) VALUES('NEC','Necrons')")
        insert_unit(conn, uid, "Fixture Barge", "NEC", (),
                    points={"items": [{"desc": "1 model", "cost": 105}]})
        conn.execute("UPDATE datasheets SET loadout=?, legend=? WHERE id=?", (
            "This model is equipped with: gauss cannon; turret.", "The barge patrols at dusk.", uid))
        conn.execute("INSERT INTO weapons(id,unit_id,name_en,name_zh,range,a,bs_ws,s,ap,d) "
                     "VALUES('gauss',?, 'Gauss cannon','高斯炮','24\"','2','3+','4','-1','1')", (uid,))
        conn.execute("""CREATE TABLE unit_zh_detail (
            canonical_id TEXT PRIMARY KEY, name_zh TEXT, faction_zh TEXT,
            stats_json TEXT, abilities_json TEXT, weapons_json TEXT, intro_json TEXT
        )""")
        conn.execute("INSERT INTO unit_zh_detail(canonical_id,name_zh,intro_json) VALUES (?,'浮空艇',?)",
                     (uid, json.dumps(intro)))
        assert codex._load_zh_composition(conn, uid, [{"desc": "1 model", "cost": 105}]) == []

    zh = codex.unit_card(db, uid, lang="zh")
    en = codex.unit_card(db, uid, lang="en")
    assert zh and en
    assert zh.name_en == en.name_en == "Fixture Barge"
    assert zh.pts == en.pts == "105"
    assert zh.loadout.startswith("本模型装备：")
    assert "高斯炮" in zh.loadout and "；" in zh.loadout
    assert "gauss" not in zh.loadout.lower()
    comp0 = "".join(getattr(x, "s", "") for x in zh.composition[0])
    assert comp0 == "1 个模型 — 105 分"
    assert "95" not in comp0 and "艘" not in comp0
    assert zh.legend is None
    assert en.legend == "The barge patrols at dusk."


def test_localize_loadout_unmapped_names_stay_english():
    """装备翻译：映射不到的武器名保英文（诚实，不猜译名）。"""
    from web_api.codex import _localize_loadout

    out = _localize_loadout(
        "This model is equipped with: gauss cannon; mystery gun.",
        {"gauss cannon": "高斯炮"},
    )
    assert out.startswith("本模型装备：")
    assert "高斯炮" in out and "mystery gun" in out
    assert out.endswith("。")


def test_localize_weapon_names_uses_persisted_column():
    """武器名只认落库的 name_zh：没有就保英文，绝不按位置猜。

    回归 2026-07-25 的错位 bug：旧实现按 kind 内位置把黑图中文列表贴到英文行上，
    只用"数量相等"当守卫——顺序不同就把「爆弹手枪」贴到了喷火手枪的数值上。
    现在配对在离线侧按数值指纹做（db_compile/zh_weapons），渲染层只读不猜。
    """
    from web_api.codex import _localize_weapon_names

    ds = {"weapons": [
        {"kind": "ranged", "name": "Gun A", "name_zh": "甲枪", "keywords": []},
        {"kind": "ranged", "name": "Gun B", "name_zh": None, "keywords": []},
    ]}
    # 传入的黑图中文层不再参与武器名决策（哪怕给了也不许影响）
    name_map = _localize_weapon_names(
        ds, {"武器": {"射击武器": [{"name": "错位甲"}, {"name": "错位乙"}]}})
    assert ds["weapons"][0]["name"] == "甲枪"      # 落库值
    assert ds["weapons"][1]["name"] == "Gun B"     # 没落库 → 保英文
    assert name_map == {"Gun A": "甲枪"}


@pytest.mark.skipif(not DB_PATH.exists(), reason="wh40k.sqlite 不存在")
def test_codex_unit_not_found():
    from web_api import codex
    assert codex.unit_card(DB_PATH, "999999999") is None
    assert codex.faction_exists(DB_PATH, "ZZZ") is False


def test_run_and_format_with_fake_loop_llm():
    """端到端：Fake 主循环 LLM 直接 final（查意图会先被门控 nudge，这里用闲聊绕过）。"""

    class _FakeLLM:
        def __init__(self):
            self.calls = 0

        def classify_intent(self, user_input):
            return "闲聊"  # 绕过零工具门控

        def next_step(self, messages, tool_specs):
            return {"type": "final", "content": "你好，我是规则参谋。", "sources": []}

    ans = run_and_format("在吗", _FakeLLM(), structurer=None, tools={})
    assert isinstance(ans, Answer)
    assert ans.verdict.lede


# ── 图鉴归档：现役 / 传承条目（2026-07-25）────────────────────────

@pytest.mark.skipif(not DB_PATH.exists(), reason="wh40k.sqlite 不存在")
def test_codex_lists_current_units_by_default():
    """默认只列现役单位；include_legacy 才带出 Legends/福基世界条目并标 legacy。"""
    from web_api import codex

    cur = codex.list_units(DB_PATH, "AE")
    allu = codex.list_units(DB_PATH, "AE", include_legacy=True)
    assert cur and len(cur) < len(allu)          # 艾尔达有大量福基世界条目
    assert all(u["legacy"] is False for u in cur)
    assert any(u["legacy"] for u in allu)
    # 归档不是删除：直链兵牌仍可访问
    legacy_id = next(u["id"] for u in allu if u["legacy"])
    assert codex.unit_card(DB_PATH, legacy_id) is not None


@pytest.mark.skipif(not DB_PATH.exists(), reason="wh40k.sqlite 不存在")
def test_codex_faction_counts_match_list_length():
    """阵营 count 与列表口径一致——数字对不上会让人以为列表漏了单位。"""
    from web_api import codex

    for include in (False, True):
        facs = codex.list_factions(DB_PATH, include_legacy=include)
        row = next(f for f in facs if f["id"] == "AE")
        units = codex.list_units(DB_PATH, "AE", include_legacy=include)
        assert row["count"] == len(units)
        assert row["legacyCount"] >= 0


@pytest.mark.skipif(not DB_PATH.exists(), reason="wh40k.sqlite 不存在")
def test_harlequins_not_archived_by_mfm_gap():
    """官方 MFM 页没有 Harlequins 那一组——只按 MFM 判会误归档 199 个在售单位。

    判据取 MFM ∪ 黑图收录，这里钉住：小丑单位必须留在现役列表里。
    """
    from web_api import codex

    names = {u["nameEn"] for u in codex.list_units(DB_PATH, "AE")}
    assert "Troupe" in names and "Solitaire" in names and "Death Jester" in names


def test_absent_invulnerable_save_and_preview_provenance():
    card = build_entity_card({"found": True, "datasheet": {
        "name_en": "Preview unit", "models": [{"invuln": None}],
        "source_note": "Official preview: released codex rules not verified.",
    }})
    assert card.invuln is None
    assert card.src == "Official preview: released codex rules not verified."
