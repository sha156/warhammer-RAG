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


def test_target_sequence_respects_explicit_book_scope(retrieval_app):
    _, vectorstore, reranker, _ = retrieval_app.load_resources()
    book = "Faction Pack Space-Marines"
    passages = retrieval_app.hybrid_retrieve(
        "核心规则中射击时需要先声明目标吗？", vectorstore,
        retrieval_app.build_bm25(vectorstore), reranker, filter_books=[book],
    )
    assert passages and {p["book"] for p in passages} == {book}
