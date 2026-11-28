"""R8a: codex-base is a dated base layer, never asserted as officially current."""
import ast
from pathlib import Path
from types import SimpleNamespace

import pytest

import corpus_manifest
from agent.answer_notes import append_note, dated_source_note
from agent.llm_client import _NEXT_STEP_CONTRACT
from scripts import qa_bench

ROOT = Path(__file__).resolve().parents[1]
LEGALITY_CLAIMS = ("仍合法", "仍然合法")
LIMIT = "未核对完整的现行 Codex"

CODEX = {"book": "黑暗天使", "page": 14, "edition": "10", "layer": "codex-base",
         "text": "Datasheet."}
RULES = {"book": "Core Rules", "page": 12, "edition": "11", "layer": "rules",
         "effective_date": "2026-06-20", "text": "Rule."}


def _app_system_prompt() -> str:
    tree = ast.parse((ROOT / "app.py").read_text(encoding="utf-8"))
    for node in tree.body:
        if isinstance(node, ast.Assign) and any(
                getattr(t, "id", None) == "SYSTEM_PROMPT" for t in node.targets):
            return ast.literal_eval(node.value)
    raise AssertionError("SYSTEM_PROMPT not found")


@pytest.mark.parametrize("text", [
    _NEXT_STEP_CONTRACT, _app_system_prompt(), corpus_manifest.__doc__])
def test_no_unsupported_legality_claim_is_planted(text):
    assert not any(claim in text for claim in LEGALITY_CLAIMS)
    assert "Faction Pack 补丁的底稿" in text


@pytest.mark.parametrize("text", [_NEXT_STEP_CONTRACT, _app_system_prompt()])
def test_prompts_require_conditional_dated_source_disclosure(text):
    assert LIMIT in text
    # Conditional: rules/Faction Pack-only answers are told not to add it.
    assert "不加" in text or "不要加" in text


def test_cited_codex_base_book_is_named_with_edition_and_limit():
    note = dated_source_note("答案 [《黑暗天使》第14页]", [CODEX, RULES])
    assert "《黑暗天使》（10版资料）" in note
    assert LIMIT in note
    assert "Core Rules" not in note
    assert not any(claim in note for claim in LEGALITY_CLAIMS)


def test_effective_date_from_metadata_is_carried():
    dated = dict(CODEX, effective_date="2024-05-01")
    note = dated_source_note("见《黑暗天使》", [dated])
    assert "effective 2024-05-01" in note


def test_retrieved_but_uncited_codex_base_gets_no_note():
    assert dated_source_note("答案 [《Core Rules》第12页]", [CODEX, RULES]) == ""


def test_rules_only_answer_never_claims_codex_basis():
    assert dated_source_note("答案 [《Core Rules》第12页]", [RULES]) == ""


def test_append_note_is_verbatim_and_idempotent():
    body = "第一段。\n\n第一段。"
    once = append_note(body, "来源边界：X。")
    assert once == body + "\n\n来源边界：X。"
    assert append_note(once, "来源边界：X。") == once
    assert append_note(body, "") == body


def _classic(passages, reply):
    app = SimpleNamespace(SYSTEM_PROMPT="{context}", format_context=lambda p: "ctx",
                          hybrid_retrieve=lambda *a: passages)
    client = SimpleNamespace(chat=SimpleNamespace(completions=SimpleNamespace(
        create=lambda **kw: SimpleNamespace(choices=[SimpleNamespace(
            message=SimpleNamespace(content=reply))]))))
    return qa_bench.answer_classic(app, None, None, None, "p", "m", client, "q")


def test_bench_classic_answer_carries_codex_note_only_when_cited():
    answer, _ = _classic([CODEX, RULES], "T 为 4 [《黑暗天使》第14页]")
    assert answer.startswith("T 为 4 [《黑暗天使》第14页]")
    assert LIMIT in answer and "《黑暗天使》" in answer.split("\n\n")[-1]
    rules_only, _ = _classic([CODEX, RULES], "掩体规则 [《Core Rules》第12页]")
    assert rules_only == "掩体规则 [《Core Rules》第12页]"
