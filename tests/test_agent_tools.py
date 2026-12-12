# tests/test_agent_tools.py
"""agent/tools.py：已具备能力接真实实现的行为，未建模能力的诚实占位。"""
import json

import pytest

from agent import tools as agent_tools
from db_compile.build import build_database
from db_compile.entity_resolver import EntityResolver

FACTIONS_CSV = "﻿id|name|link|\nTAU|T'au Empire|https://x|\n"
DATASHEETS_CSV = (
    "﻿id|name|faction_id|source_id|legend|role|loadout|transport|virtual|"
    "leader_head|leader_footer|damaged_w|damaged_description|link|\n"
    "000000407|Commander Shadowsun|TAU|1|||||||||https://x|\n"
)

INDEX_MD = """# WH40K Wiki Index

### 钛帝国

| 类型 | 名称 | 摘要 | Updated |
|------|------|------|---------|
| unit | [影阳指挥官](factions/tau-empire/units/commander-shadowsun.md) | 钛帝国指挥官 | 2026-07-01 |
"""

ENTITY_PAGE = """---
id: tau-empire/units/commander-shadowsun
name_zh: 影阳指挥官
name_en: Commander Shadowsun
type: unit
faction: TAU
---

## 影阳指挥官

钛帝国的指挥官单位。
"""

TERMS_JSON = json.dumps({
    "source": "test",
    "pairs": [
        {"zh": "影阳指挥官", "en": "Commander Shadowsun",
         "canonical_id": "000000407", "faction_id": "TAU",
         "book": "test", "pages": [1], "confidence": "exact"},
    ],
})

FAKE_APP_PY = 'UNIT_ALIASES = {\n    "冷言": "影阳指挥官",\n}\n'

CORE_RULE_PAGE = """---
id: lethal-hits
name_zh: 致命一击
name_en: Lethal Hits
type: core-rule
---

## 致命一击 LETHAL HITS

本武器攻击时，命中暴击对目标自动造伤。
"""


def _write_wiki_fixture(tmp_path):
    wiki_root = tmp_path / "wiki"
    (wiki_root / "factions" / "tau-empire" / "units").mkdir(parents=True)
    (wiki_root / "index.md").write_text(INDEX_MD, encoding="utf-8")
    (wiki_root / "factions" / "tau-empire" / "units" / "commander-shadowsun.md").write_text(
        ENTITY_PAGE, encoding="utf-8")
    return wiki_root


def _write_core_rules_fixture(tmp_path):
    core_dir = tmp_path / "core-rules"
    core_dir.mkdir()
    (core_dir / "lethal-hits.md").write_text(CORE_RULE_PAGE, encoding="utf-8")
    return core_dir


def _write_ambiguous_resolver_fixture(tmp_path):
    """同名跨阵营（Helbrute×2）→ resolve() 报 ambiguous 并回填 `名字 (阵营)` 候选串。"""
    terms_path = tmp_path / "terms_ambiguous.json"
    terms_path.write_text(json.dumps({
        "source": "test",
        "pairs": [
            {"zh": "地狱魔像CSM", "en": "Helbrute", "canonical_id": "000000001",
             "faction_id": "CSM", "book": "test", "pages": [1], "confidence": "exact"},
            {"zh": "地狱魔像WE", "en": "Helbrute", "canonical_id": "000000002",
             "faction_id": "WE", "book": "test", "pages": [1], "confidence": "exact"},
        ],
    }), encoding="utf-8")
    app_path = tmp_path / "app_ambiguous.py"
    app_path.write_text("UNIT_ALIASES = {}\n", encoding="utf-8")
    return EntityResolver(terms_path=terms_path, app_path=app_path)


def _write_resolver_fixture(tmp_path):
    terms_path = tmp_path / "terms.json"
    terms_path.write_text(TERMS_JSON, encoding="utf-8")
    app_path = tmp_path / "app.py"
    app_path.write_text(FAKE_APP_PY, encoding="utf-8")
    return EntityResolver(terms_path=terms_path, app_path=app_path), app_path


class TestSearchWiki:
    def test_finds_entity_by_exact_zh_name(self, tmp_path):
        wiki_root = _write_wiki_fixture(tmp_path)

        result = agent_tools.search_wiki("影阳指挥官", wiki_root=wiki_root)

        assert result["found"] is True
        assert result["page"].fm.name_en == "Commander Shadowsun"

    def test_full_text_search_when_no_exact_match(self, tmp_path):
        wiki_root = _write_wiki_fixture(tmp_path)

        result = agent_tools.search_wiki("钛帝国", wiki_root=wiki_root)

        assert result["found"] is True
        assert result["page"] is None
        assert len(result["results"]) >= 1

    def test_empty_index_reports_not_found(self, tmp_path):
        wiki_root = tmp_path / "empty_wiki"
        wiki_root.mkdir()

        result = agent_tools.search_wiki("随便什么", wiki_root=wiki_root)

        assert result["found"] is False
        assert result["note"]

    def test_unknown_query_reports_not_found(self, tmp_path):
        wiki_root = _write_wiki_fixture(tmp_path)

        result = agent_tools.search_wiki("完全不存在的东西XYZ", wiki_root=wiki_root)

        assert result["found"] is False


class TestGetEntity:
    def test_direct_hit(self, tmp_path):
        wiki_root = _write_wiki_fixture(tmp_path)

        result = agent_tools.get_entity("影阳指挥官", wiki_root=wiki_root)

        assert result["found"] is True
        assert result["resolved_via"] is None

    def test_resolves_community_alias_via_entity_resolver(self, tmp_path):
        wiki_root = _write_wiki_fixture(tmp_path)
        resolver, app_path = _write_resolver_fixture(tmp_path)

        result = agent_tools.get_entity(
            "冷言", wiki_root=wiki_root, resolver=resolver, app_path=app_path)

        assert result["found"] is True
        assert result["resolved_via"] == {"alias_target": "影阳指挥官"}

    def test_unresolvable_name_reports_not_found(self, tmp_path):
        wiki_root = _write_wiki_fixture(tmp_path)
        resolver, app_path = _write_resolver_fixture(tmp_path)

        result = agent_tools.get_entity(
            "完全不存在的名字XYZ", wiki_root=wiki_root, resolver=resolver, app_path=app_path)

        assert result["found"] is False
        assert result["page"] is None

    def test_ambiguous_note_orders_recheck_not_bounce_to_user(self, tmp_path, monkeypatch):
        """ambiguous 被 loop 判为「非空」→ 经典链兜底不触发，此时 note 若让模型反问用户，
        这条路径就是「不降级也不作答」的死胡同（基准 #63：0 检索源、judge 判答非所问 ❌）。
        note 必须指挥模型逐个候选重查。"""
        wiki_root = _write_wiki_fixture(tmp_path)
        monkeypatch.setattr(agent_tools, "entity_resolver", lambda name, resolver=None: {
            "canonical_id": None, "name_en": None,
            "confidence": "ambiguous", "candidates": ["甲指挥官", "乙指挥官"]})

        result = agent_tools.get_entity("无匹配统帅ZZZ", wiki_root=wiki_root)

        assert result["found"] is False
        note = result["note"]
        assert "甲指挥官" in note and "乙指挥官" in note      # 候选一个不少地透出
        assert "重新调用 get_entity" in note                  # 指挥模型自己去查证
        # 反问用户只能是查证候选之后的兜底，不能是首选动作
        assert "需向用户反问确认" not in note
        assert note.index("重新调用 get_entity") < note.index("才反问用户")

    def test_ambiguous_still_counts_as_non_empty_for_loop(self, tmp_path, monkeypatch):
        """评审 #25 通道不能因上面的措辞调整而被改回「空结果 → 降级 classic」。"""
        from agent.loop import _is_empty_result

        wiki_root = _write_wiki_fixture(tmp_path)
        monkeypatch.setattr(agent_tools, "entity_resolver", lambda name, resolver=None: {
            "canonical_id": None, "name_en": None,
            "confidence": "ambiguous", "candidates": ["甲指挥官", "乙指挥官"]})

        result = agent_tools.get_entity("无匹配统帅ZZZ", wiki_root=wiki_root)

        assert _is_empty_result("get_entity", result) is False


BOYZ_PAGE = """---
id: '000000016'
name_zh: 小子
name_en: Boyz
type: unit
faction: 兽人
version:
  source: official-db
---

## 技能
- **【阵营技能】:WAAAGH!**
- **肌肉绿潮**：在近战阶段中，近战攻击拥有（致命一击）

## 武器
"""


def _official_abilities_db(tmp_path, rows):
    import sqlite3

    db = tmp_path / "wh40k.sqlite"
    conn = sqlite3.connect(str(db))
    conn.execute("CREATE TABLE abilities(id TEXT, owner_id TEXT, name_zh TEXT,"
                 " name_en TEXT, text_zh TEXT)")
    conn.executemany("INSERT INTO abilities VALUES(?,?,?,?,?)", rows)
    conn.commit()
    conn.close()
    return db


class TestEntityPageOfficialAbilities:
    """#41: a unit page's 技能 section can come wholly from the community layer
    (from_db's count-only guard) and omit official abilities; an exact
    get_entity hit must still hand the model the official rows."""

    ROWS = [("000000016_a1", "000000016", None, "Get Da Good Bitz", "Objective stays yours."),
            ("000000016_a2", "000000016", None, "BODYGUARD", "Attach up to two Leaders.")]

    def test_page_missing_official_abilities_discloses_them(self, tmp_path):
        from wiki_engine.models import WikiPage

        db = _official_abilities_db(tmp_path, self.ROWS)
        page = WikiPage.from_markdown(BOYZ_PAGE)

        out = agent_tools._entity_page_result(page, None, db)

        names = [row["name_en"] for row in out["official_abilities"]]
        assert names == ["Get Da Good Bitz", "BODYGUARD"]
        assert out["official_abilities"][1]["text"] == "Attach up to two Leaders."
        assert "official_abilities" in out["official_abilities_note"]
        assert "不得据此省略" in out["official_abilities_note"]
        # Appended after every pre-existing field so packing keeps them first.
        assert list(out)[-2:] == ["official_abilities_note", "official_abilities"]

    def test_page_naming_every_official_ability_is_unchanged(self, tmp_path):
        from wiki_engine.models import WikiPage

        db = _official_abilities_db(tmp_path, [
            ("000000016_a1", "000000016", "抢好东西去", "Get Da Good Bitz", "x"),
            ("000000016_a2", "000000016", None, "Bodyguard", "y")])
        page = WikiPage.from_markdown(BOYZ_PAGE.replace(
            "- **肌肉绿潮**", "- **抢好东西去**：x\n- **【官方英文】BODYGUARD**"))

        out = agent_tools._entity_page_result(page, None, db)

        assert "official_abilities" not in out
        assert "official_abilities_note" not in out

    def test_non_unit_and_missing_db_paths_are_unchanged(self, tmp_path):
        from wiki_engine.models import WikiPage

        page = WikiPage.from_markdown(BOYZ_PAGE)
        assert "official_abilities" not in agent_tools._entity_page_result(page, None, None)
        assert "official_abilities" not in agent_tools._entity_page_result(
            page, None, tmp_path / "absent.sqlite")


class TestGetKeywordDefinition:
    @pytest.mark.parametrize(("keyword", "expected"), [
        ("连击X", "sustained-hits"),
        ("连击 X", "sustained-hits"),
        ("连击", "sustained-hits"),
        ("持续命中D3", "sustained-hits"),
        ("Sustained Hits 2", "sustained-hits"),
        ("速射D6+3", "rapid-fire"),
        ("热熔2", "melta"),
        ("爆炸 X", "blast"),
        ("火力平台 2", "firing-deck"),
        ("Deadly Demise D3", "deadly-demise"),
        ("横扫X", "cleave"),
        ("劈砍 X", "cleave"),
        ("致命一击X", None),
        ("未知X", None),
        ("连击 X 的效果", None),
    ])
    def test_parameterized_keyword_identity(self, tmp_path, keyword, expected):
        core_dir = _write_core_rules_fixture(tmp_path)
        for rule_id, chinese, english, aliases in (
            ("sustained-hits", "连击", "Sustained Hits", ["持续命中"]),
            ("rapid-fire", "速射", "Rapid Fire", []),
            ("melta", "热熔", "Melta", []),
            ("blast", "爆炸", "Blast", []),
            ("firing-deck", "火力平台", "Firing Deck", []),
            ("deadly-demise", "致命破灭", "Deadly Demise", []),
            ("cleave", "劈砍", "Cleave", ["横扫X", "横扫"]),
        ):
            (core_dir / f"{rule_id}.md").write_text(
                f"---\nid: {rule_id}\nname_zh: {chinese}\nname_en: {english}\n"
                f"aliases: {json.dumps(aliases, ensure_ascii=False)}\n"
                f"type: core-rule\n---\n\n{english}\n", encoding="utf-8",
            )

        result = agent_tools.get_keyword_definition(keyword, core_rules_dir=core_dir)

        assert result["found"] is (expected is not None)
        if expected is not None:
            assert result["page"].fm.id == expected

    def test_matches_by_filename_slug(self, tmp_path):
        core_dir = _write_core_rules_fixture(tmp_path)

        result = agent_tools.get_keyword_definition("lethal-hits", core_rules_dir=core_dir)

        assert result["found"] is True
        assert result["page"].fm.name_zh == "致命一击"

    def test_matches_by_zh_name(self, tmp_path):
        core_dir = _write_core_rules_fixture(tmp_path)

        result = agent_tools.get_keyword_definition("致命一击", core_rules_dir=core_dir)

        assert result["found"] is True

    def test_matches_by_en_name_case_insensitive(self, tmp_path):
        core_dir = _write_core_rules_fixture(tmp_path)

        result = agent_tools.get_keyword_definition("lethal hits", core_rules_dir=core_dir)

        assert result["found"] is True

    def test_unknown_keyword_reports_not_found(self, tmp_path):
        core_dir = _write_core_rules_fixture(tmp_path)

        result = agent_tools.get_keyword_definition("完全没听过的技能", core_rules_dir=core_dir)

        assert result["found"] is False


class TestEntityResolverTool:
    def test_resolves_alias(self, tmp_path):
        resolver, _ = _write_resolver_fixture(tmp_path)

        result = agent_tools.entity_resolver("冷言", resolver=resolver)

        assert result["canonical_id"] == "000000407"
        assert result["confidence"] == "exact"

    def test_unknown_name_returns_none(self, tmp_path):
        resolver, _ = _write_resolver_fixture(tmp_path)

        result = agent_tools.entity_resolver("完全不存在XYZ", resolver=resolver)

        assert result["canonical_id"] is None


class TestEntityResolverEmptyPathHonesty:
    """空手返回必须把「这条名字映射没命中」和「这个东西不存在」的界线说穿（#63/#109 同型）。

    entity_resolver 此前是本通道里唯一一个空手时连 note 都没有的工具：ambiguous 被
    loop._EMPTY_CHECKS 判为非空（评审 #25）→ 不降级，模型拿到裸 dict 无任何下一步指引。
    """

    def test_unresolved_note_gives_next_step_and_forbids_negative_assertion(self, tmp_path):
        resolver, _ = _write_resolver_fixture(tmp_path)

        result = agent_tools.entity_resolver("完全不存在XYZ", resolver=resolver)

        note = result["note"]
        assert "≠" in note                                    # 界线说穿
        assert "禁止" in note and "不存在" in note             # 明令禁止否定性断言
        assert "get_datasheet" in note and "get_entity" in note  # 指出下一步换哪个工具

    def test_ambiguous_note_orders_recheck_not_bounce_to_user(self, tmp_path):
        resolver = _write_ambiguous_resolver_fixture(tmp_path)

        result = agent_tools.entity_resolver("Helbrute", resolver=resolver)

        assert result["canonical_id"] is None
        assert len(result["candidates"]) == 2
        note = result["note"]
        assert "原样" in note                                  # 候选串可回填重查
        assert "退回给用户" in note                            # 反问只能是查证后的兜底

    def test_note_does_not_change_loop_empty_verdicts(self, tmp_path):
        """加 note 不得动判空口径：ambiguous 仍非空（评审 #25），彻底解析失败仍判空降级。"""
        from agent.loop import _is_empty_result

        ambiguous = agent_tools.entity_resolver(
            "Helbrute", resolver=_write_ambiguous_resolver_fixture(tmp_path))
        resolver, _ = _write_resolver_fixture(tmp_path)
        miss = agent_tools.entity_resolver("完全不存在XYZ", resolver=resolver)

        assert _is_empty_result("entity_resolver", ambiguous) is False
        assert _is_empty_result("entity_resolver", miss) is True


FIRESTORM_INDEX_MD = """# WH40K Wiki Index

### 帝国

| 类型 | 名称 | 摘要 | Updated |
|------|------|------|---------|
| unit | [Firestorm Redoubt](factions/imperium/units/firestorm-redoubt.md) | 帝国防御工事 | 2026-07-01 |
"""

FIRESTORM_PAGE = """---
id: imperium/units/firestorm-redoubt
name_zh: 烈焰风暴堡垒
name_en: Firestorm Redoubt
type: unit
faction: IMP
sources:
  - book: Firestorm Test Datasheet
    page: 7
---

## 烈焰风暴堡垒

帝国的防御工事。
"""


def _write_firestorm_fixture(tmp_path):
    """`Flamestorm Drake`（不存在）↔ `Firestorm Redoubt`（真实）的病灶复现场。"""
    wiki_root = tmp_path / "wiki_fs"
    (wiki_root / "factions" / "imperium" / "units").mkdir(parents=True)
    (wiki_root / "index.md").write_text(FIRESTORM_INDEX_MD, encoding="utf-8")
    (wiki_root / "factions" / "imperium" / "units" / "firestorm-redoubt.md").write_text(
        FIRESTORM_PAGE, encoding="utf-8")
    terms_path = tmp_path / "terms_fs.json"
    terms_path.write_text(json.dumps({"source": "test", "pairs": [
        {"zh": "烈焰风暴堡垒", "en": "Firestorm Redoubt", "canonical_id": "000000918",
         "faction_id": "IMP", "book": "test", "pages": [1], "confidence": "exact"}]}),
        encoding="utf-8")
    app_path = tmp_path / "app_fs.py"
    app_path.write_text("UNIT_ALIASES = {}\n", encoding="utf-8")
    return wiki_root, EntityResolver(terms_path=terms_path), app_path


class TestFuzzySilentMismatchAtToolBoundary:
    """模糊匹配静默命中不相干单位（2026-07-27）——比 #63/#109/#118 都隐蔽的第四种错法。

    旧实现：`get_entity("Flamestorm Drake")` → found=True + Firestorm Redoubt 的完整
    实体页。found=True、数据真实、渲染正常，**每一层都是成功路径**——编造的名字换回了
    一张真实兵牌，只有懂 40K 的人才看得出这不是他问的东西。
    """

    def test_get_entity_near_miss_reports_not_found_with_labelled_guess(self, tmp_path):
        wiki_root, resolver, app_path = _write_firestorm_fixture(tmp_path)

        result = agent_tools.get_entity("Flamestorm Drake", wiki_root=wiki_root,
                                        resolver=resolver, app_path=app_path)

        # 旧实现在这里是 found=True + 一整页 Firestorm Redoubt
        assert result["found"] is False
        assert result["page"] is None
        assert result["suggestions"] == ["FIRESTORM REDOUBT"]
        note = result["note"]
        assert "猜测" in note                      # 近似名必须被标死为猜测
        assert "禁止" in note                      # 不许拿它冒充答案

    def test_get_entity_near_miss_is_not_treated_as_empty_by_loop(self, tmp_path):
        """判空会立刻降级经典链，模型就看不到「库里没有这个名字」这条信息，
        只能对着按相似词捞回来的片段自由发挥（与 #118 判空则丢消歧信息同型）。"""
        from agent.loop import _is_empty_result

        wiki_root, resolver, app_path = _write_firestorm_fixture(tmp_path)

        result = agent_tools.get_entity("Flamestorm Drake", wiki_root=wiki_root,
                                        resolver=resolver, app_path=app_path)

        assert _is_empty_result("get_entity", result) is False

    def test_entity_resolver_tool_passes_suggestions_and_forbids_using_them(self, tmp_path):
        _, resolver, _ = _write_firestorm_fixture(tmp_path)

        result = agent_tools.entity_resolver("Flamestorm Drake", resolver=resolver)

        assert result["canonical_id"] is None
        assert result["suggestions"] == ["FIRESTORM REDOUBT"]
        assert result["candidates"] == []          # 猜测不许混进可回填的候选
        assert "猜测" in result["note"]
        assert "rag_search" in result["note"]      # 也许根本不是单位名，给出下一步

    def test_accepted_fuzzy_hit_must_be_declared_as_fuzzy(self, tmp_path):
        """拼写小错仍照常纠错（不许一刀切），但**必须**声明这是模糊匹配的结果——
        模型不声明，用户就无从发现自己问的名字系统根本没有。"""
        wiki_root, resolver, app_path = _write_firestorm_fixture(tmp_path)

        result = agent_tools.get_entity("Firestorm Redout", wiki_root=wiki_root,
                                        resolver=resolver, app_path=app_path)

        assert result["found"] is True             # 纠错通道没被砍掉
        assert "模糊匹配" in result["note"]
        assert "Firestorm Redoubt" in result["note"]

    def test_get_datasheet_near_miss_labels_guess_but_still_degrades(self, tmp_path):
        """get_datasheet 与 entity_resolver 在这条路径上**故意不同**：

        返回体照样带上标死为猜测的近似名（web/军表侧直调看得到），但**仍判空降级经典链**——
        结构库 ≠ 全部语料。2026-07-27 实测过让近似名抑制降级：基准 #4（XV107 燃雨战斗服）
        与 #62（重武器小队）当场 ✅→❌，两者都是真实单位，答案本来靠经典链从 PDF 捞回来。
        """
        from agent.loop import _is_empty_result

        db = _mk_same_name_db(tmp_path)

        result = agent_tools.get_datasheet("Helbrute Drake", db_path=db,
                                           resolver=_resolver_for(db))

        assert result["found"] is False
        assert result["reason"] == "near_miss_only"
        assert result["suggestions"]
        assert "猜测" in result["note"]
        assert _is_empty_result("get_datasheet", result) is True

    @pytest.mark.parametrize("with_verified_page", [False, True])
    @pytest.mark.parametrize("entry_point", ["loop", "benchmark"])
    def test_datasheet_fallback_keeps_prior_tool_findings(
        self, tmp_path, tiny_pdf, monkeypatch, with_verified_page, entry_point,
    ):
        from functools import partial
        from types import SimpleNamespace

        import fitz

        from agent import llm_client
        from agent.loop import AgentLoop
        from scripts import qa_bench
        from tests.test_agent_loop import ScriptedLLM

        wiki_root, resolver, app_path = _write_firestorm_fixture(tmp_path)
        db = _mk_same_name_db(tmp_path)
        resolve = partial(agent_tools.entity_resolver, resolver=resolver)
        datasheet = partial(agent_tools.get_datasheet, db_path=db, resolver=resolver)
        name = "Flamestorm Drake"
        assert resolve(name)["suggestions"] == ["FIRESTORM REDOUBT"]
        assert datasheet(name)["reason"] == "near_miss_only"

        def search_pdf(query):
            with fitz.open(tiny_pdf) as pdf:
                text = pdf[0].get_text().strip()
            return {"found": True, "passages": [{"book": "PDF fixture", "page": 1, "text": text}]}

        steps = [{"type": "tool_call", "tool": "entity_resolver", "args": {"name": name}}]
        if with_verified_page:
            steps.append({"type": "tool_call", "tool": "get_entity",
                          "args": {"name_or_id": "Firestorm Redoubt"}})
        steps.append({"type": "tool_call", "tool": "get_datasheet", "args": {"name_or_id": name}})
        tools = {
            "entity_resolver": resolve,
            "get_entity": partial(agent_tools.get_entity, wiki_root=wiki_root,
                                  resolver=resolver, app_path=app_path),
            "get_datasheet": datasheet,
            "rag_search": search_pdf,
        }
        question = "核对 Flamestorm Drake 和 Firestorm Redoubt 的身份。"
        llm = ScriptedLLM("查", steps)
        if entry_point == "loop":
            result = AgentLoop(llm, tools=tools).run(question)
            answer, sources, calls = result.answer, result.sources, result.tool_calls
            assert result.degraded
        else:
            monkeypatch.setenv("DEEPSEEK_API_KEY", "unused-offline-test-value")
            monkeypatch.setattr(llm_client, "OpenAICompatLLMClient", lambda **kwargs: llm)
            app = SimpleNamespace(
                SYSTEM_PROMPT="{context}",
                format_context=lambda passages: passages[0]["text"],
                hybrid_retrieve=lambda query, *args: search_pdf(query)["passages"],
            )

            def generate(**kwargs):
                context = kwargs["messages"][0]["content"]
                assert "UNIT ALPHA M 6 T 4" in context
                assert "结构库未解析名称「Flamestorm Drake」" in context
                assert ("帝国的防御工事。" in context) is with_verified_page
                return SimpleNamespace(choices=[SimpleNamespace(message=SimpleNamespace(
                    content="PDF excerpt: UNIT ALPHA M 6 T 4."))])

            client = SimpleNamespace(chat=SimpleNamespace(completions=SimpleNamespace(create=generate)))
            answer, sources, meta = qa_bench.answer_agent(
                app, None, None, None, tools, "offline", "offline", client, question,
            )
            calls = meta["tool_calls"]
            assert meta["degraded"] and meta["fell_back_to_classic"]

        assert calls == [step["tool"] for step in steps] + ["rag_search"]
        assert "UNIT ALPHA M 6 T 4" in answer
        assert name in answer and "结构库" in answer and "未解析" in answer
        assert "单位不存在" not in answer
        assert ("帝国的防御工事。" in answer) is with_verified_page
        assert [(source["book"], source["page"]) for source in sources] == (
            ([("Firestorm Test Datasheet", 7)] if with_verified_page else []) + [("PDF fixture", 1)]
        )

    def test_calc_points_fuzzy_hit_declares_itself(self, tmp_path):
        """算分侧同型泄漏：模糊命中照样给出一个确定的点数，不声明用户就看不出
        这个数字属于**另一个名字**的单位。"""
        db = _mk_same_name_db(tmp_path)

        result = agent_tools.calc_points(["终结者小队x"], db_path=db,
                                          resolver=_resolver_for(db))

        unit = result["units"][0]
        assert unit["points"] == 180                      # 纠错通道保留
        assert unit["resolved_via"]["confidence"] == "fuzzy"
        assert "模糊匹配" in unit["note"]

    def test_calc_points_near_miss_labels_guess(self, tmp_path):
        db = _mk_same_name_db(tmp_path)

        result = agent_tools.calc_points(["Helbrute Drake"], db_path=db,
                                          resolver=_resolver_for(db))

        unit = result["units"][0]
        assert unit["unresolved"] is True
        assert unit["suggestions"]
        assert "猜测" in unit["note"]

    def test_get_datasheet_plain_miss_still_degrades_to_classic(self, tmp_path):
        """回归 7 题的防线：俗名/集合名一个近似名都没有时，仍须立即判空降级经典链。"""
        from agent.loop import _is_empty_result

        db = _mk_same_name_db(tmp_path)

        result = agent_tools.get_datasheet("完全不着边际的名字ZZZQQQ", db_path=db,
                                           resolver=_resolver_for(db))

        assert result["found"] is False
        assert "suggestions" not in result
        assert _is_empty_result("get_datasheet", result) is True


class TestCalcPoints:
    def test_wraps_db_compile_honestly_reports_missing_cost_csv(self, tmp_path):
        csv_dir = tmp_path / "wahapedia"
        csv_dir.mkdir()
        (csv_dir / "Factions.csv").write_text(FACTIONS_CSV, encoding="utf-8")
        (csv_dir / "Datasheets.csv").write_text(DATASHEETS_CSV, encoding="utf-8")
        db_path = tmp_path / "wh40k.sqlite"
        build_database(csv_dir, db_path)

        result = agent_tools.calc_points(["000000407"], db_path=db_path)

        assert result["found"] is True
        assert result["units"][0]["points"] is None
        assert "无法计算点数" in result["units"][0]["note"]

    def test_missing_db_reports_note_instead_of_crashing(self, tmp_path):
        result = agent_tools.calc_points(["000000407"], db_path=tmp_path / "no_such.sqlite")

        assert result["found"] is False
        assert result["units"] == []

    def test_string_unit_list_wrapped_not_split_per_char(self, tmp_path):
        # M#4：LLM 把 unit_list 传成单个字符串时包成 [str]，
        # 不再被逐字符拆成 9 个"单位"胡乱查询
        csv_dir = tmp_path / "wahapedia"
        csv_dir.mkdir()
        (csv_dir / "Factions.csv").write_text(FACTIONS_CSV, encoding="utf-8")
        (csv_dir / "Datasheets.csv").write_text(DATASHEETS_CSV, encoding="utf-8")
        db_path = tmp_path / "wh40k.sqlite"
        build_database(csv_dir, db_path)

        result = agent_tools.calc_points("000000407", db_path=db_path)

        assert result["found"] is True
        assert len(result["units"]) == 1  # 一个整体单位名，而非 9 个字符
        assert result["units"][0]["unit_id"] == "000000407"

    def test_non_list_unit_list_returns_param_error(self, tmp_path):
        # M#4：非列表也非字符串 → 明确参数错误，不裸崩也不硬查
        result = agent_tools.calc_points(12345, db_path=tmp_path / "no_such.sqlite")

        assert result["ok"] is False
        assert result["found"] is False
        assert result["units"] == []
        assert "unit_list" in result["note"]

    def _fixture_db(self, tmp_path):
        csv_dir = tmp_path / "wahapedia"
        csv_dir.mkdir()
        (csv_dir / "Factions.csv").write_text(FACTIONS_CSV, encoding="utf-8")
        (csv_dir / "Datasheets.csv").write_text(DATASHEETS_CSV, encoding="utf-8")
        db_path = tmp_path / "wh40k.sqlite"
        build_database(csv_dir, db_path)
        return db_path

    def test_chinese_name_is_resolved_to_id_not_reported_as_unknown(self, tmp_path):
        """基准 #109：底层是纯 id 查表，中文名一律「未找到该 unit id」。
        名字解析必须由这层包装补上，否则模型拿到的就是一次全空返回。"""
        db_path = self._fixture_db(tmp_path)
        resolver, _ = _write_resolver_fixture(tmp_path)

        result = agent_tools.calc_points(["冷言"], db_path=db_path, resolver=resolver)

        unit = result["units"][0]
        assert unit["unit_id"] == "000000407"          # 中文名真的查到了这一行
        assert unit.get("unresolved") is not True
        assert unit["resolved_via"]["canonical_id"] == "000000407"
        assert "unresolved" not in result

    def test_unknown_name_note_forbids_negative_assertion(self, tmp_path):
        """**工具查不到 ≠ 该单位不存在**。基准 #109 的硬错就是模型把这次查询失败
        升级成了「泰坦军团不是 40K 阵营、四个泰坦无官方点数」的否定性事实断言
        （而库=官网，四个点数都在）。note 必须当场把这条界线说穿并指路重查。"""
        db_path = self._fixture_db(tmp_path)
        resolver, _ = _write_resolver_fixture(tmp_path)

        result = agent_tools.calc_points(
            ["完全不存在XYZ"], db_path=db_path, resolver=resolver)

        assert result["units"][0]["unresolved"] is True
        assert result["unresolved"] == ["完全不存在XYZ"]
        for note in (result["note"], result["units"][0]["note"]):
            assert "查不到 ≠" in note                    # 明确否认「查不到=不存在」
            assert "否定性断言" in note                   # 明确禁止该输出形态
            assert "get_datasheet" in note               # 给出可执行的重查路径
            # 工具自己绝不能给出「不存在/无官方点数」的结论——只能说没解析到
            assert "该单位在库中不存在" not in note

    def test_all_names_unresolved_counts_as_empty_for_loop(self, tmp_path):
        """一个都没解析到 → 判空降级 rag_search 兜底，别把空手留给模型自由发挥。"""
        from agent.loop import _is_empty_result

        db_path = self._fixture_db(tmp_path)
        resolver, _ = _write_resolver_fixture(tmp_path)

        allmiss = agent_tools.calc_points(
            ["完全不存在XYZ", "也不存在ABC"], db_path=db_path, resolver=resolver)
        partial = agent_tools.calc_points(
            ["冷言", "完全不存在XYZ"], db_path=db_path, resolver=resolver)

        assert _is_empty_result("calc_points", allmiss) is True
        # 「查到了但库里没点数」是诚实答案，不该被兜底吞掉
        assert _is_empty_result("calc_points", partial) is False

    def test_resolver_failure_does_not_crash_the_whole_call(self, tmp_path):
        """解析器炸了只该让那一个名字变 unresolved，不能把整次算分带崩。"""
        db_path = self._fixture_db(tmp_path)

        class _Boom:
            def resolve(self, name):
                raise RuntimeError("resolver 挂了")

        result = agent_tools.calc_points(["随便什么名"], db_path=db_path, resolver=_Boom())

        assert result["found"] is True
        assert result["units"][0]["unresolved"] is True


def test_four_chinese_aliases_resolve_in_order_with_distinct_prices(tmp_path):
    """Benchmark #109's batched alias lookup works without a real price snapshot."""
    import sqlite3
    from contextlib import closing

    from tests.roster_fixtures import create_schema, insert_unit

    db = tmp_path / "titans.sqlite"
    units = [
        ("930000001", "Scout Titan", "侦察泰坦", 1250),
        ("930000002", "Siege Titan", "攻城泰坦", 2350),
        ("930000003", "Defender Titan", "防卫泰坦", 2750),
        ("930000004", "Commander Titan", "指挥泰坦", 3650),
    ]
    with closing(sqlite3.connect(db)) as conn, conn:
        create_schema(conn)
        conn.execute("INSERT INTO factions(id,name) VALUES('TL','Titan Legions')")
        for uid, name, alias, price in units:
            insert_unit(conn, uid, name, "TL", (),
                        points={"items": [{"desc": "1 model", "cost": price}]})
            conn.execute("INSERT INTO aliases VALUES(?,?,'zh','fixture')", (alias, uid))

    result = agent_tools.calc_points([alias for _, _, alias, _ in units], db_path=db)

    assert "unresolved" not in result
    assert [(row["query"], row["unit_id"], row["points"]) for row in result["units"]] == [
        ("侦察泰坦", "930000001", 1250), ("攻城泰坦", "930000002", 2350),
        ("防卫泰坦", "930000003", 2750), ("指挥泰坦", "930000004", 3650),
    ]


def _mk_same_name_db(tmp_path, zh_alias_target="000004"):
    """造一张「同名跨阵营」库：Helbrute × 4 阵营各一行 + 一个只指向其中一行的中文别名。

    这正是真库的形状——中文索引是「中文名 → 单个 cid」的扁平表，所以中文名查询会稳稳
    落到四选一里的某一张（基准 #118）。另加一个同阵营重复行的单位，钉住「重印不算歧义」。
    """
    import json
    import sqlite3

    db = tmp_path / "wh40k.sqlite"
    conn = sqlite3.connect(str(db))
    conn.executescript(
        "CREATE TABLE factions(id TEXT,name TEXT);"
        "CREATE TABLE datasheets(id TEXT,name TEXT,faction_id TEXT);"
        "CREATE TABLE units(id TEXT,faction_id TEXT,name_en TEXT,name_zh TEXT,"
        "points_json TEXT,keywords_json TEXT,version TEXT);"
        "CREATE TABLE models(unit_id TEXT,name TEXT,m TEXT,t TEXT,sv TEXT,"
        "invuln TEXT,w TEXT,ld TEXT,oc TEXT,base TEXT,count_options_json TEXT);"
        "CREATE TABLE weapons(id TEXT,unit_id TEXT,name_zh TEXT,name_en TEXT,"
        "range TEXT,a TEXT,bs_ws TEXT,s TEXT,ap TEXT,d TEXT,keywords_json TEXT);"
        "CREATE TABLE aliases(alias TEXT,canonical_id TEXT,lang TEXT);"
    )
    for fid, name in (("CSM", "Chaos Space Marines"), ("DG", "Death Guard"),
                      ("TS", "Thousand Sons"), ("WE", "World Eaters")):
        conn.execute("INSERT INTO factions VALUES(?,?)", (fid, name))
    rows = (("000001", "CSM", 130), ("000002", "DG", 110),
            ("000003", "TS", 110), ("000004", "WE", 120))
    for uid, fid, cost in rows:
        conn.execute("INSERT INTO datasheets VALUES(?,'Helbrute',?)", (uid, fid))
        conn.execute("INSERT INTO units VALUES(?,?,'Helbrute','地狱兽',?,NULL,NULL)",
                     (uid, fid, json.dumps({"points": cost, "items": [{"cost": cost}]})))
        conn.execute("INSERT INTO models VALUES(?,'Helbrute','6\"','9','2+','-','8','7','1','60mm',NULL)",
                     (uid,))
    # 同阵营重印（上游按「书」建模）——不是跨阵营歧义，不该触发消歧披露
    for uid in ("000010", "000011"):
        conn.execute("INSERT INTO datasheets VALUES(?,'Terminator Squad','CSM')", (uid,))
        conn.execute("INSERT INTO units VALUES(?,'CSM','Terminator Squad','终结者小队',?,NULL,NULL)",
                     (uid, json.dumps({"points": 180, "items": [{"cost": 180}]})))
    conn.execute("INSERT INTO aliases VALUES('地狱兽',?,'zh')", (zh_alias_target,))
    conn.execute("INSERT INTO aliases VALUES('终结者小队','000010','zh')")
    conn.commit()
    conn.close()
    return db


def _resolver_for(db):
    from db_compile.entity_resolver import EntityResolver

    return EntityResolver(db_path=db)


def test_guilliman_short_name_alias_restores_exact_points_lookup(tmp_path):
    import sqlite3
    from db_compile.community_aliases import populate_community_aliases

    db = _mk_same_name_db(tmp_path)
    with sqlite3.connect(str(db)) as conn:
        conn.execute("ALTER TABLE aliases ADD COLUMN source TEXT DEFAULT 'test'")
        conn.execute("INSERT INTO factions VALUES('SM','Space Marines')")
        conn.execute("INSERT INTO datasheets VALUES('000000138','Roboute Guilliman','SM')")
        conn.execute("INSERT INTO datasheets VALUES('ahriman','Ahriman','TS')")
        conn.execute("INSERT INTO units VALUES('000000138','SM','Roboute Guilliman',"
                     "'罗伯特.基里曼','{\"points\":355}',NULL,NULL)")
        conn.execute("INSERT INTO aliases VALUES('罗伯特.基里曼','000000138','zh','test')")
        conn.execute("INSERT INTO aliases VALUES('阿里曼','ahriman','zh','test')")
    conn.close()
    assert _resolver_for(db).resolve("基里曼").confidence == "ambiguous"
    # The normal restore stage must reproduce this curated alias, without
    # relaxing the numeric lookup's prohibition on fuzzy unit guesses.
    for _ in range(2):
        populate_community_aliases(db)
        resolver = _resolver_for(db)
        assert resolver.resolve("基里曼").confidence == "exact"
        result = agent_tools.get_datasheet("基里曼", db_path=db, resolver=resolver)
        assert result["datasheet"]["name_en"] == "Roboute Guilliman"
        assert result["datasheet"]["points_min"] == 355
        assert resolver.resolve("阿里曼").canonical_id == "ahriman"


def test_datasheet_resolver_ambiguity_keeps_candidates_for_agent_recovery(tmp_path):
    from agent.loop import _is_empty_result

    db = _mk_same_name_db(tmp_path)
    result = agent_tools.get_datasheet("Helbrutee", db_path=db, resolver=_resolver_for(db))
    assert result["found"] is False
    assert result["reason"] == "ambiguous"
    assert len(result["candidates"]) == 4
    assert _is_empty_result("get_datasheet", result) is False
    assert "重查" in result["note"]


class TestSameNameCrossFactionDisambiguation:
    """基准 #118：地狱兽 / Helbrute 在库里是 4 张各自独立的兵牌，点数并不相同。

    旧实现只把四选一里的那一张返回给模型（中文名索引是扁平表，四选一照报 exact），
    模型于是答「地狱兽当前点数为 120 分」——一个数字、不说阵营（gold 判错情形 ①）。
    修法必须同时躲开另两种判错：② 因歧义拒答/反问（#63 方向），③ 凭记忆补数（#109 方向），
    所以下面既断言「已查到的那个数值仍在」，也断言「四个阵营的点数全都给了模型」。
    """

    EXPECTED = {"Helbrute (CSM)": 130, "Helbrute (DG)": 110,
                "Helbrute (TS)": 110, "Helbrute (WE)": 120}

    def test_get_datasheet_zh_name_discloses_all_four_factions(self, tmp_path):
        db = _mk_same_name_db(tmp_path)

        result = agent_tools.get_datasheet("地狱兽", db_path=db,
                                           resolver=_resolver_for(db))

        # ② 反面：照常给出兵牌，不因歧义降级成 found=False
        assert result["found"] is True
        siblings = result["same_name_other_factions"]
        assert {s["candidate"]: s["points"] for s in siblings} == self.EXPECTED
        # ③ 反面：四个点数都由库给出，模型无需（也不许）凭记忆补
        assert all(s["points"] is not None for s in siblings)
        assert sum(s["is_the_one_answered_above"] for s in siblings) == 1
        assert "必须消歧" in result["note"]

    def test_calc_points_zh_name_keeps_value_and_adds_all_factions(self, tmp_path):
        db = _mk_same_name_db(tmp_path)

        result = agent_tools.calc_points(["地狱兽"], db_path=db,
                                          resolver=_resolver_for(db))

        unit = result["units"][0]
        assert unit["points"] == 120           # 已查到的数值不许因为消歧而消失
        assert {s["candidate"]: s["points"]
                for s in unit["same_name_other_factions"]} == self.EXPECTED
        assert result["same_name_cross_faction"] == ["地狱兽"]

    def test_calc_points_en_name_expands_candidates_into_points(self, tmp_path):
        """英文名多命中此前只回候选、一个点数都不给——模型只能反问或凭记忆填数。"""
        db = _mk_same_name_db(tmp_path)

        result = agent_tools.calc_points(["Helbrute"], db_path=db,
                                          resolver=_resolver_for(db))

        unit = result["units"][0]
        assert unit["ambiguous"] is True
        assert {s["candidate"]: s["points"]
                for s in unit["same_name_other_factions"]} == self.EXPECTED
        assert "unresolved" not in result      # 有数据可给，就不是「没查到」

    def test_same_faction_reprint_is_not_treated_as_ambiguous(self, tmp_path):
        """同 name_en 同阵营的重印行（duplicate-units-audit）不是跨阵营歧义，别误报。"""
        db = _mk_same_name_db(tmp_path)

        result = agent_tools.calc_points(["终结者小队"], db_path=db,
                                          resolver=_resolver_for(db))

        assert result["units"][0]["points"] == 180
        assert "same_name_other_factions" not in result["units"][0]
        assert "same_name_cross_faction" not in result

    def test_plain_canonical_id_keeps_points_and_reports_missing_source_date(self, tmp_path):
        """The agent adds provenance to the existing canonical-ID result."""
        db = _mk_same_name_db(tmp_path)

        result = agent_tools.calc_points(["000004"], db_path=db,
                                          resolver=_resolver_for(db))

        assert result == {"found": True, "units": [{
            "unit_id": "000004", "name_en": "Helbrute", "points": 120, "note": None,
            "points_sources": [{"name": "结构库点数（未记录价格来源）", "status": "stored",
                                "date": None, "date_kind": None,
                                "date_note": "未记录可用的来源日期。"}],
        }]}


class TestDefaultResolverSingletonThreadSafety:
    """M#7：无锁单例竞态——并发首调只允许构造一次 EntityResolver。"""

    def test_concurrent_first_call_constructs_once(self, monkeypatch):
        import threading
        import time

        constructed = []

        class SlowResolver:
            def __init__(self, **kwargs):
                constructed.append(1)
                time.sleep(0.05)  # 拉大竞态窗口

        monkeypatch.setattr(agent_tools, "EntityResolver", SlowResolver)
        monkeypatch.setattr(agent_tools, "_default_resolver", None)

        barrier = threading.Barrier(6)
        results = []

        def worker():
            barrier.wait()
            results.append(agent_tools._get_default_resolver())

        threads = [threading.Thread(target=worker) for _ in range(6)]
        for t in threads:
            t.start()
        for t in threads:
            t.join()

        assert len(constructed) == 1  # 双检锁：只构造一次
        assert all(r is results[0] for r in results)  # 拿到同一实例


class TestGetDatasheet:
    def test_missing_db_reports_note_instead_of_crashing(self, tmp_path):
        result = agent_tools.get_datasheet("Chaos Lord", db_path=tmp_path / "no_such.sqlite")

        assert result["found"] is False
        assert result["datasheet"] is None
        assert "wh40k.sqlite" in result["note"]

    def test_returns_statblock_for_known_unit(self, tmp_path):
        import json
        import sqlite3

        db = tmp_path / "wh40k.sqlite"
        conn = sqlite3.connect(str(db))
        conn.executescript(
            "CREATE TABLE factions(id TEXT,name TEXT);"
            "CREATE TABLE datasheets(id TEXT,name TEXT,faction_id TEXT);"
            "CREATE TABLE units(id TEXT,faction_id TEXT,name_en TEXT,name_zh TEXT,"
            "points_json TEXT,keywords_json TEXT,version TEXT);"
            "CREATE TABLE models(unit_id TEXT,name TEXT,m TEXT,t TEXT,sv TEXT,"
            "invuln TEXT,w TEXT,ld TEXT,oc TEXT,base TEXT,count_options_json TEXT);"
            "CREATE TABLE weapons(id TEXT,unit_id TEXT,name_zh TEXT,name_en TEXT,"
            "range TEXT,a TEXT,bs_ws TEXT,s TEXT,ap TEXT,d TEXT,keywords_json TEXT);"
        )
        conn.execute("INSERT INTO factions VALUES('CSM','Chaos Space Marines')")
        conn.execute("INSERT INTO datasheets VALUES('929','Chaos Lord','CSM')")
        conn.execute("INSERT INTO units VALUES('929','CSM','Chaos Lord',NULL,?,NULL,NULL)",
                     (json.dumps({"points": 85, "items": [{"cost": 85}]}),))
        conn.execute("INSERT INTO models VALUES('929','Chaos Lord','6\"','4','3+','4','4','6+','1','40mm',NULL)")
        conn.commit()
        conn.close()

        result = agent_tools.get_datasheet("Chaos Lord", db_path=db)

        assert result["found"] is True
        ds = result["datasheet"]
        assert ds["name_en"] == "Chaos Lord"
        assert ds["models"][0]["t"] == "4"
        assert ds["points_min"] == 85


class TestRagSearch:
    def test_wraps_existing_hybrid_retrieve_read_only(self):
        class FakeApp:
            @staticmethod
            def load_resources():
                return None, object(), None, None

            @staticmethod
            def build_bm25(_vectorstore):
                return None

            @staticmethod
            def hybrid_retrieve(query, vectorstore, bm25_retriever, reranker):
                return [{"text": "示例段落", "book": "测试书", "source": "x.pdf", "page": 3}]

        result = agent_tools.rag_search("任意问题", app_module=FakeApp)

        assert result["found"] is True
        assert result["passages"][0]["book"] == "测试书"

    def test_no_vectorstore_reports_not_built(self):
        class FakeApp:
            @staticmethod
            def load_resources():
                return None, None, None, None

        result = agent_tools.rag_search("任意问题", app_module=FakeApp)

        assert result["found"] is False
        assert "ingest.py" in result["note"]

    def test_exception_degrades_to_not_found(self):
        class FakeApp:
            @staticmethod
            def load_resources():
                raise RuntimeError("模拟资源加载失败")

        result = agent_tools.rag_search("任意问题", app_module=FakeApp)

        assert result["found"] is False
        assert "异常" in result["note"]


class TestRagSearchFailureStatesAreDistinguishable:
    """rag_search 是唯一一个空手结果一定会被模型看到的工具（loop 的降级分支显式排除了它），
    所以「检索管线坏了」和「语料里零命中」必须能被区分——否则工具故障会被写成
    「档案里没有这条规则」的否定性事实断言（#109 同型）。"""

    @staticmethod
    def _app_returning(passages):
        class FakeApp:
            @staticmethod
            def load_resources():
                return None, object(), None, None

            @staticmethod
            def build_bm25(_vectorstore):
                return None

            @staticmethod
            def hybrid_retrieve(query, vectorstore, bm25_retriever, reranker):
                return passages

        return FakeApp

    def test_zero_hit_note_forbids_negative_assertion_and_gives_next_step(self):
        result = agent_tools.rag_search("任意问题", app_module=self._app_returning([]))

        assert result["found"] is False
        assert not result.get("error")            # 检索跑通了，只是零命中
        note = result["note"]
        assert "≠" in note and "禁止" in note
        assert "get_datasheet" in note            # 指出下一步换哪个工具

    def test_pipeline_failure_is_flagged_as_error_not_as_missing_content(self):
        class FakeApp:
            @staticmethod
            def load_resources():
                raise RuntimeError("模拟资源加载失败")

        result = agent_tools.rag_search("任意问题", app_module=FakeApp)

        assert result["error"] is True
        assert "不是" in result["note"]           # 明说这不是「语料里没有」

    def test_unbuilt_store_is_flagged_as_error_too(self):
        class FakeApp:
            @staticmethod
            def load_resources():
                return None, None, None, None

        result = agent_tools.rag_search("任意问题", app_module=FakeApp)

        assert result["error"] is True
        assert "环境故障" in result["note"]

    def test_successful_hit_carries_no_error_flag(self):
        """负向成对：正常命中不许被打上 error，否则模型会把有效结果当故障丢掉。"""
        app = self._app_returning([{"text": "t", "book": "b", "source": "s", "page": 1}])

        result = agent_tools.rag_search("任意问题", app_module=app)

        assert result["found"] is True
        assert not result.get("error")


class TestUnmodeledToolsHonestPlaceholders:
    @pytest.mark.parametrize("fn, args", [
        # simulate_combat（P4-e）/ judge_fight_order（P5-e）已建模，移出未建模占位清单
        # （见 test_simulator_wiring 的 judge_fight_order 真实判定测试）
        (agent_tools.archive_answer, {"title": "t", "content": "c"}),
    ])
    def test_returns_explicit_not_modeled_placeholder(self, fn, args):
        result = fn(**args)

        assert result["ok"] is False
        assert result["modeled"] is False
        assert "未建模" in result["note"] or "未接线" in result["note"]

    @pytest.mark.parametrize("fn", [agent_tools.validate_roster,
                                    agent_tools.critique_roster])
    def test_incomplete_roster_is_not_reported_as_a_valid_full_list(self, fn, tmp_path, monkeypatch):
        import sqlite3
        from contextlib import closing
        from db_compile.schema import ALL_DDL

        # Exercise the real parser without relying on the ignored production DB.
        db = tmp_path / "roster.sqlite"
        with closing(sqlite3.connect(str(db))) as conn, conn:
            for ddl in ALL_DDL:
                conn.execute(ddl)
        monkeypatch.setattr(agent_tools, "DB_PATH", db)
        # gnhf 审查模块 5 M3：P6 已于 2026-07-14 上线，占位文案不许再说「计划于 P6」
        # ——要把用户引导到军表实验室页签，而非陈述过时假事实
        result = fn(roster_text="...")
        note = result["note"]
        assert "计划于" not in note
        assert result["modeled"] is True
        assert result["ok"] is False and result["complete"] is False
        assert result["issues"] and "report" not in result

    @pytest.mark.parametrize("fn", [agent_tools.validate_roster,
                                    agent_tools.critique_roster])
    def test_missing_roster_database_is_reported(self, fn, tmp_path, monkeypatch):
        monkeypatch.setattr(agent_tools, "DB_PATH", tmp_path / "missing.sqlite")
        result = fn(roster_text="...")
        assert result["ok"] is False
        assert "结构库未构建" in result["note"]
        assert "report" not in result


class TestToolRegistry:
    def test_registry_names_match_spec_signatures(self):
        expected = {
            "search_wiki", "get_entity", "get_keyword_definition",
            "judge_fight_order", "simulate_combat", "validate_roster",
            "critique_roster", "calc_points", "get_datasheet", "archive_answer",
            "rag_search", "entity_resolver", "list_faction_units", "get_weapon_profile",
        }
        assert set(agent_tools.TOOLS) == expected
