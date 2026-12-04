"""Regression for missing rules coverage in hybrid retrieval: the F10 section lane."""
import os
from pathlib import Path

import pytest


@pytest.fixture(scope="module")
def retrieval_app():
    root = Path(__file__).resolve().parents[1]
    assets = Path(os.environ.get("WH40K_ASSETS", root))
    index = assets / "local_vector_store"
    required = [index / "index.faiss", index / "index.pkl", assets / "db/wh40k.sqlite"]
    missing = [path for path in required if not path.is_file()]
    if missing:
        pytest.skip(f"actual assets absent (set WH40K_ASSETS): {missing[0]}")

    import app

    with pytest.MonkeyPatch.context() as config:
        config.setenv("HF_HUB_OFFLINE", "1")
        config.setenv("TRANSFORMERS_OFFLINE", "1")
        config.setattr(app, "EMBED_MODEL_CACHE", str(assets / "opt"))
        config.setattr(app, "VECTOR_STORE_PATH", index)
        config.setattr(app, "_DB_PATH", assets / "db/wh40k.sqlite")
        if not Path(app.resolve_embed_model()).is_dir():
            pytest.skip(f"actual embedding model absent: {assets / 'opt'}")
        app.load_resources.clear()
        app._build_bm25.clear()
        try:
            yield app
        finally:
            app.load_resources.clear()
            app._build_bm25.clear()


_WIRE_CLAUSES = (
    "Select one enemy unit to be the target of that weapon",
    "RESOLVE ATTACKS 04.03",
    "Select one of the enemy units targeted by one or more weapons",
    "INFLICT DAMAGE 05.04",
    "any excess attacks are lost",
)

_G1 = "11版核心规则 射击阶段 选择目标 所有武器 同时声明 掷骰前 目标被消灭 剩余攻击 转移"
# 07b g6: no 射击 in the query, only 攻击序列.
_G6 = "11版核心规则 Making Attacks 攻击序列 选择目标 掷骰 目标被消灭 剩余攻击 不能转移"
_VERBATIM = (
    "请检索11版核心规则PDF原文：射击时所有武器的目标是否必须在掷骰前同时声明？"
    "如果某个武器的目标在前面的攻击中已被消灭，能否把剩余攻击转给另一个单位？请给规则书页码。"
)
_SPLIT_FIRE = (
    "11版里我的小队想分火。是先给全队选好枪和各自的目标再掷攻击骰，还是可以边打边选？"
    "打光一个敌方单位后，多出来的攻击能改打另一个吗？请给核心规则页码。"
)
_DELAYED_ALLOCATION = (
    "两个敌方单位都在射程内。我能不能等第一批射击的结果出来才决定其余武器打谁？"
    "如果先选的目标已经全灭，它还没处理的攻击骰怎么算？请引用11版核心规则的页码。"
)
_ENGLISH = (
    "Under the 11th edition Core Rules, do I declare targets for all selected ranged weapons before rolling, "
    "or can I pick as I go? If a targeted enemy unit is wiped out, can its pending attacks be reassigned "
    "to another unit? Please cite the rulebook pages."
)
_ORDINARY = "罗伯特·基里曼多少分"


def _excerpt_keys(passages):
    return [p["section_excerpt"] for p in passages if p.get("section_excerpt")]


def _wire(payload):
    from agent.llm_client import _render_loop_message
    return _render_loop_message({"role": "tool", "name": "rag_search", "content": payload})["content"]


@pytest.mark.parametrize("query", [_G1, _G6, _VERBATIM, _SPLIT_FIRE, _DELAYED_ALLOCATION, _ENGLISH],
                         ids=["g1", "g6", "verbatim", "split-fire", "delayed-allocation", "english"])
def test_reviewed_core_rules_clauses_reach_the_model_message(retrieval_app, query):
    """The rendered tool message, not just the payload, must carry every clause."""
    from agent.tools import rag_search

    payload = rag_search(query, app_module=retrieval_app)
    assert payload["found"] and not payload.get("error") and not payload.get("partial")
    assert len(payload["passages"]) == retrieval_app.RERANK_TOP_N
    keys = _excerpt_keys(payload["passages"])
    # Section excerpts lead, so they land inside the message budget.
    assert keys and all(p.get("section_excerpt") for p in payload["passages"][:len(keys)])
    assert {"04", "04.03", "05.04"} <= set(keys), keys
    wire = _wire(payload)
    missing = [clause for clause in _WIRE_CLAUSES if clause not in wire]
    assert not missing, missing


def test_first_core_rules_search_covers_both_parts_when_agent_query_omits_one(retrieval_app):
    from agent.loop import AgentLoop
    from agent.tools import rag_search

    class ScriptedLLM:
        def classify_intent(self, query):
            return "判"

        def next_step(self, messages, specs):
            if messages[-1]["role"] == "tool":
                wire = _wire(messages[-1]["content"])
                return {"type": "final", "content": wire, "sources": []}
            return {"type": "tool_call", "tool": "rag_search",
                    "args": {"query": "11版核心规则 分火 Split Fire 选择目标 攻击骰 射击阶段 顺序"}}

    def search(query):
        return rag_search(query, app_module=retrieval_app)

    result = AgentLoop(llm=ScriptedLLM(), tools={"rag_search": search}).run(_SPLIT_FIRE)
    assert result.tool_calls == ["rag_search"] and not result.degraded
    assert all(clause in result.answer for clause in _WIRE_CLAUSES)


def test_section_lane_serves_a_question_outside_the_attack_sequence(retrieval_app):
    _, vectorstore, reranker, _ = retrieval_app.load_resources()
    out = retrieval_app.hybrid_retrieve("11版 掩体 效果 是什么", vectorstore,
                                        retrieval_app.build_bm25(vectorstore), reranker)
    assert "13.08" in _excerpt_keys(out)


def test_ordinary_query_is_left_to_ranked_retrieval(retrieval_app, monkeypatch):
    _, vectorstore, reranker, _ = retrieval_app.load_resources()
    bm25 = retrieval_app.build_bm25(vectorstore)
    with_lane = retrieval_app.hybrid_retrieve(_ORDINARY, vectorstore, bm25, reranker)
    monkeypatch.setattr(retrieval_app._SECTION_LANE, "passages", lambda *a, **k: [])
    without_lane = retrieval_app.hybrid_retrieve(_ORDINARY, vectorstore, bm25, reranker)
    assert not _excerpt_keys(with_lane)
    assert with_lane == without_lane


def test_target_sequence_respects_explicit_book_scope(retrieval_app):
    _, vectorstore, reranker, _ = retrieval_app.load_resources()
    book = "Faction Pack Space-Marines"
    passages = retrieval_app.hybrid_retrieve(
        "核心规则中射击时需要先声明目标吗？", vectorstore,
        retrieval_app.build_bm25(vectorstore), reranker, filter_books=[book],
    )
    assert passages and {p["book"] for p in passages} == {book}
    assert not _excerpt_keys(passages)


# ── Synthetic rulebook: no real assets, no embedding model ──

_CORE_BOOK = "Core Rules - New 40K Core Rules"
_FLAVOUR = "Flavour paragraph. " * 60
_P34 = """## SHOOTING PHASE

### NORMAL SHOOTING 10.04
**ELIGIBLE IF**: Your unit is unengaged.

**EFFECT**: Your unit shoots as described in Making Attacks (04).

""" + _FLAVOUR
_P16 = """## 04

**SELECTING TARGETS**: When shooting or fighting, you can select different targets for each weapon.

### MAKING ATTACKS

**2. SELECT TARGETS**: For each weapon selected:
- WHILE SHOOTING: Select one enemy unit to be the target of that weapon.
- WHILE FIGHTING: Select one or more enemy units to be the targets of that weapon.
"""
_P17 = """## 3. RESOLVE ATTACKS 04.03

1. **Select Enemy Unit**: Select one of the enemy units targeted by one or more weapons.
2. **Resolve Attack Dice**: Resolve the attack sequence (05) for all of the attack dice.
"""
_P18 = """## 05

Whenever models make attacks, you will follow the sequence detailed in this section.

### 4. INFLICT DAMAGE 05.04
The opposing player resolves the following sequence, until all attacks are resolved or all models in the target unit are destroyed – in the latter case, any excess attacks are lost.
"""
_P40 = """## TERRAIN

### BENEFIT OF COVER 13.08
Each time a ranged attack targets a unit that has the Benefit of Cover, subtract 1 from the hit roll.
"""


class _FakeStore:
    """Docstore plus a fixed FAISS ranking; the rules floor finds nothing."""

    def __init__(self, docs, ranked):
        from types import SimpleNamespace
        self.docstore = SimpleNamespace(_dict={str(i): doc for i, doc in enumerate(docs)})
        self.index = SimpleNamespace(ntotal=len(docs))
        self._ranked = ranked

    def as_retriever(self, search_kwargs=None):
        ranked = self._ranked

        class Retriever:
            def invoke(self, query):
                return list(ranked)
        return Retriever()

    def similarity_search(self, query, k=None, fetch_k=None, filter=None):
        return []


def _store(*extra, rank_overview=True):
    from langchain_core.documents import Document
    core = [Document(page_content=text, metadata={"book": _CORE_BOOK, "source": "core.pdf", "page": page})
            for page, text in ((34, _P34), (16, _P16), (17, _P17), (18, _P18), (40, _P40), *extra)]
    filler = [Document(page_content=f"## 兵牌 {i}\n" + "数值 " * 700,
                       metadata={"book": f"Fake Codex {i}", "source": f"codex{i}.pdf",
                                 "page": i, "edition": "10", "layer": "codex-base"})
              for i in range(10)]
    # Like the real index: the overview ranks, the sections holding the answer do not.
    return _FakeStore(core + filler, [*filler, core[0]] if rank_overview else filler)


def _retrieve(query, store, **kwargs):
    pytest.importorskip("streamlit", reason="Full app retrieval stack is local-only")
    import app
    return app.hybrid_retrieve(query, store, bm25_retriever=None, reranker=None, **kwargs)


def test_section_excerpts_lead_and_fit_the_message_budget():
    import core_rules_sections as crs

    out = _retrieve(_G1, _store())
    assert len(out) == 8
    keys = _excerpt_keys(out)
    assert keys == ["10.04", "04", "04.03", "05", "05.04"]
    assert all(p.get("section_excerpt") for p in out[:len(keys)])
    excerpts = [p["text"] for p in out[:len(keys)]]
    assert all(len(text) <= crs.MAX_SECTION_CHARS for text in excerpts)
    assert sum(map(len, excerpts)) <= crs.MAX_TOTAL_CHARS
    # The overview chunk is superseded by its bounded excerpt, not repeated whole.
    assert not any("Flavour paragraph." in p["text"] for p in out)
    wire = _wire({"found": True, "passages": out})
    missing = [clause for clause in _WIRE_CLAUSES if clause not in wire]
    assert not missing, missing


def test_multipart_rule_query_uses_floor_hits_as_section_anchors():
    store = _store(rank_overview=False)
    overview = next(iter(store.docstore._dict.values()))
    store.similarity_search = lambda *args, **kwargs: [overview]

    out = _retrieve("When do I select a target? What happens to excess attacks? Cite the Core Rules.", store)

    wire = _wire({"found": True, "passages": out})
    assert all(clause in wire for clause in _WIRE_CLAUSES)


def test_multipart_datasheet_query_does_not_expand_section_floor():
    store = _store(rank_overview=False)
    overview = next(iter(store.docstore._dict.values()))
    store.similarity_search = lambda *args, **kwargs: [overview]

    out = _retrieve("这个单位的武器有几个攻击模式？分别是什么？", store)

    assert overview.page_content in [p["text"] for p in out]
    assert not _excerpt_keys(out)


def test_explicit_section_key_is_excerpted():
    out = _retrieve("13.08 规则 是什么", _store(rank_overview=False))
    assert _excerpt_keys(out) == ["13.08"]
    assert out[0]["text"].startswith("### BENEFIT OF COVER 13.08")


def test_explicit_ambiguous_section_key_fails_closed():
    duplicate = (50, "## 4. INFLICT DAMAGE 05.04\nThe same key printed for another section.")
    out = _retrieve("05.04 规则 " + _G1, _store(duplicate))
    assert out and not _excerpt_keys(out)


def test_section_lane_is_off_under_an_explicit_book_filter():
    out = _retrieve(_G1, _store(), filter_books=[_CORE_BOOK])
    assert not _excerpt_keys(out)


def test_query_without_a_rules_section_is_unchanged(monkeypatch):
    pytest.importorskip("streamlit", reason="Full app retrieval stack is local-only")
    import app

    store = _store(rank_overview=False)
    with_lane = _retrieve(_ORDINARY, store)
    monkeypatch.setattr(app._SECTION_LANE, "passages", lambda *a, **k: [])
    assert with_lane == _retrieve(_ORDINARY, store)
    assert not _excerpt_keys(with_lane)
