"""Actual-asset regression for missing rules coverage in hybrid retrieval."""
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
        if not Path(app.resolve_embed_model()).is_dir():
            pytest.skip(f"actual embedding model absent: {assets / 'opt'}")
        app.load_resources.clear()
        app._build_bm25.clear()
        try:
            yield app
        finally:
            app.load_resources.clear()
            app._build_bm25.clear()


def test_shooting_overview_does_not_displace_target_selection(retrieval_app):
    from agent.tools import rag_search

    payload = rag_search(
        "11版核心规则 射击阶段 选择目标 所有武器 同时声明 掷骰前 目标被消灭 剩余攻击 转移",
        app_module=retrieval_app,
    )
    assert payload["found"] and not payload.get("error") and not payload.get("partial")
    assert len(payload["passages"]) == 8
    official = [p for p in payload["passages"] if p["layer"] == "rules" and p["edition"] == "11"]
    assert sum(p["page"] == 34 and p["text"].startswith("## SHOOTING PHASE\n") for p in official) == 1
    assert any(p["page"] == 16 and "Select one enemy unit to be the target of that weapon" in p["text"]
               for p in official)
    assert any(p["page"] == 17 and "RESOLVE ATTACKS 04.03" in p["text"]
               for p in official)
    assert any(p["page"] == 18 and "INFLICT DAMAGE 05.04" in p["text"]
               for p in official)


_WIRE_CLAUSES = (
    "Select one enemy unit to be the target of that weapon",
    "RESOLVE ATTACKS 04.03",
    "Select one of the enemy units targeted by one or more weapons",
    "INFLICT DAMAGE 05.04",
    "any excess attacks are lost",
)


@pytest.mark.parametrize("query", [
    "11版核心规则 射击阶段 选择目标 所有武器 同时声明 掷骰前 目标被消灭 剩余攻击 转移",
    # 07b g6: no 射击 in the query, only 攻击序列.
    "11版核心规则 Making Attacks 攻击序列 选择目标 掷骰 目标被消灭 剩余攻击 不能转移",
])
def test_reviewed_core_rules_clauses_reach_the_model_message(retrieval_app, query):
    """The rendered tool message, not just the payload, must carry every clause."""
    from agent.llm_client import _render_loop_message
    from agent.tools import rag_search

    payload = rag_search(query, app_module=retrieval_app)
    assert payload["found"] and not payload.get("error")
    leading = payload["passages"][:3]
    assert [p["page"] for p in leading] == [16, 17, 18]
    assert all(p.get("reviewed_excerpt") for p in leading)
    wire = _render_loop_message({"role": "tool", "name": "rag_search", "content": payload})["content"]
    missing = [clause for clause in _WIRE_CLAUSES if clause not in wire]
    assert not missing, missing


_CORE_BOOK = "Core Rules - New 40K Core Rules"
_P16 = """## 04

**MODELS WITHOUT RANGED/MELEE WEAPONS**: A model that does not have any ranged weapons cannot make ranged attacks.

**SELECTING TARGETS**: When shooting or fighting, you can select different targets for each weapon.

**SIDEARMS**: Some models are equipped with [CLOSE-QUARTERS] weapons in addition to other firearms.

### MAKING ATTACKS

Each time a unit shoots or fights, the active player follows these steps:
1. SELECT WEAPONS
2. SELECT TARGETS
3. RESOLVE ATTACKS

**1. SELECT WEAPONS**: For each model in the attacking unit, select which weapons that model will make attacks with.

**2. SELECT TARGETS**: For each weapon selected:
- WHILE SHOOTING: Select one enemy unit to be the target of that weapon.
- WHILE FIGHTING: Select one or more enemy units to be the targets of that weapon.

> ++ AN ALIEN MIND CANNOT ACCEPT THE EMPEROR'S BLESSING ++

""" + "Flavour paragraph. " * 60
_P17 = """## 3. RESOLVE ATTACKS 04.03

1. **Select Enemy Unit**: Select one of the enemy units targeted by one or more weapons.
2. **Gather Attack Dice**: Select one weapon targeting that unit.

**SEE ALSO**

""" + "- cross reference\n" * 60
_P18 = """## ATTACK SEQUENCE（续）
### 4. INFLICT DAMAGE 05.04
The opposing player resolves the following sequence, until all attacks are resolved or all models in the target unit are destroyed – in the latter case, any excess attacks are lost.

1. **Select Model**: Select one model in the current allocation group.
""" + "| row | cell |\n" * 60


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


def _store(p17=_P17):
    from langchain_core.documents import Document
    core = [Document(page_content=text, metadata={"book": _CORE_BOOK, "source": "core.pdf", "page": page})
            for page, text in ((16, _P16), (17, p17), (18, _P18))]
    filler = [Document(page_content=f"## 兵牌 {i}\n" + "数值 " * 700,
                       metadata={"book": f"Fake Codex {i}", "source": f"codex{i}.pdf",
                                 "page": i, "edition": "10", "layer": "codex-base"})
              for i in range(10)]
    # The full p16 chunk is also ranked, as on the real index.
    return _FakeStore(core + filler, [*filler, core[0]])


_QUERY = "11版核心规则 射击阶段 选择目标 所有武器 同时声明 掷骰前 目标被消灭 剩余攻击 转移"


def test_target_intent_accepts_attack_sequence_wording():
    pytest.importorskip("streamlit", reason="Full app retrieval stack is local-only")
    import app
    assert app._core_rules_target_intent(
        "11版核心规则 Making Attacks 攻击序列 选择目标 掷骰 目标被消灭 剩余攻击 不能转移")
    assert not app._core_rules_target_intent("核心规则 冲锋 距离 目标")


def test_reviewed_excerpts_lead_and_fit_the_message_budget():
    pytest.importorskip("streamlit", reason="Full app retrieval stack is local-only")
    import app
    from agent.llm_client import _render_loop_message

    out = app.hybrid_retrieve(_QUERY, _store(), bm25_retriever=None, reranker=None)
    assert len(out) == app.RERANK_TOP_N
    assert [p.get("reviewed_excerpt") is not None for p in out[:3]] == [True, True, True]
    assert [p["page"] for p in out[:3]] == [16, 17, 18]
    # The whole source chunk is superseded by its excerpt, not duplicated.
    assert not any("**SIDEARMS**" in p["text"] for p in out)
    assert not any("cross reference" in p["text"] for p in out)
    wire = _render_loop_message({"role": "tool", "name": "rag_search",
                                 "content": {"found": True, "passages": out}})["content"]
    missing = [clause for clause in _WIRE_CLAUSES if clause not in wire]
    assert not missing, missing


def test_excerpt_lane_fails_closed_when_a_reviewed_marker_is_missing():
    pytest.importorskip("streamlit", reason="Full app retrieval stack is local-only")
    import app

    out = app.hybrid_retrieve(_QUERY, _store(p17=_P17.replace("**SEE ALSO**", "SEE")),
                              bm25_retriever=None, reranker=None)
    assert out and not any(p.get("reviewed_excerpt") for p in out)


def test_target_sequence_respects_explicit_book_scope(retrieval_app):
    _, vectorstore, reranker, _ = retrieval_app.load_resources()
    book = "Faction Pack Space-Marines"
    passages = retrieval_app.hybrid_retrieve(
        "核心规则中射击时需要先声明目标吗？", vectorstore,
        retrieval_app.build_bm25(vectorstore), reranker, filter_books=[book],
    )
    assert passages and {p["book"] for p in passages} == {book}
