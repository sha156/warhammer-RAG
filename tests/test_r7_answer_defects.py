"""R7 01/02/03/06 regressions, using retained captures and temporary DB copies."""
import json
from pathlib import Path
import shutil
import sqlite3

import pytest

from agent import tools
from agent.loop import AgentLoop, AgentResult, _evidence_qualifiers
from db_compile.entity_resolver import EntityResolver
from tests.test_agent_loop import ScriptedLLM
from web_api.formatter import format_answer
from web_api.trace import TraceRecorder

ROOT = Path(__file__).resolve().parents[1]
EVIDENCE = ROOT / "db_sources/release-check-20260930/host/finish/R7"
DB = ROOT / "db/wh40k.sqlite"
# Both are local assets (gitignored); the DB-less CI job must skip, not fail.
needs_evidence = pytest.mark.skipif(not EVIDENCE.exists(), reason="需要本地 R7 证据目录")


@pytest.fixture(scope="module")
def retained_db(tmp_path_factory):
    if not DB.exists():
        pytest.skip("需要 db/wh40k.sqlite")
    db = tmp_path_factory.mktemp("r7-captured-db") / "copy.sqlite"
    shutil.copyfile(ROOT / "db/wh40k.sqlite", db)
    return db


def resolver(db):
    return EntityResolver(db_path=db, terms_path=ROOT / "wiki/terms.json",
                          app_path=ROOT / "app.py")


@pytest.mark.parametrize("query", ["普通卡尔加", "Marneus Calgar", "卡尔加"])
@pytest.mark.parametrize("tool", ["get_datasheet", "get_entity", "calc_points"])
def test_archive_does_not_borrow_single_model_current_price(retained_db, tmp_path, query, tool):
    r = resolver(retained_db)
    if tool == "calc_points":
        row = tools.calc_points([query], db_path=retained_db, resolver=r)["units"][0]
    elif tool == "get_entity":
        row = tools.get_entity(query, wiki_root=tmp_path, resolver=r)
    else:
        row = tools.get_datasheet(query, db_path=retained_db, resolver=r)
    assert row.get("points") is None
    historical = row["historical_record"]
    assert historical["historical_points"] == 200 and not historical["is_current"]
    assert historical["identity_scope"]["model_counts"] == {"calgar": 1, "guard_models": 2}
    assert not row.get("points_only")


def test_calgar_archive_exposes_verified_armour_lookup_not_absence(retained_db):
    row = tools.get_datasheet("卡尔加", db_path=retained_db, resolver=resolver(retained_db))
    alternatives = row.get("related_variants", [])
    assert any(v["unit_id"] == "000004183" for v in alternatives)
    for variant in alternatives:
        found = tools.get_datasheet(variant["unit_id"], db_path=retained_db,
                                    resolver=resolver(retained_db))
        assert found["found"] and found["datasheet"]["unit_id"] == variant["unit_id"]
    assert "重查" in row.get("model_note", "")


@pytest.mark.parametrize("base", ["Priest", "Ministorum Priest"])
@pytest.mark.parametrize("faction,uid", [
    ("Agents of the Imperium", "000003812"), ("Imperial Agents", "000003812"),
    ("AoI", "000003812"), ("帝国特工", "000003812"),
    ("Adepta Sororitas", "000001553"), ("AS", "000001553"), ("修女会", "000001553"),
])
def test_priest_exact_faction_qualifiers_resolve_one_card(retained_db, base, faction, uid):
    query = f"{base} ({faction})"
    r = resolver(retained_db)
    resolved = r.resolve(query)
    assert resolved.confidence == "exact" and resolved.canonical_id == uid
    result = tools.get_datasheet(query, db_path=retained_db, resolver=r)
    assert result["found"] and result["datasheet"]["unit_id"] == uid


@pytest.mark.parametrize("query,uid", [
    ("牧师（修女会）", "000001553"), ("牧师（SM）", "000001174"),
    ("教廷牧师（修女会）", "000001553"), ("牧师", "000001174"),
    ("Land Raider Crusader (SM)", "000000066"),
])
def test_qualified_chinese_and_existing_short_code_identities(retained_db, query, uid):
    hit = resolver(retained_db).resolve(query)
    assert hit.confidence == "exact" and hit.canonical_id == uid


def test_parenthesized_literal_keeps_alias_and_fuzzy_paths(retained_db, tmp_path):
    aliases = tmp_path / "aliases.py"
    aliases.write_text('UNIT_ALIASES = {"nickname (variant)": "Ministorum Priest (AS)"}\n',
                       encoding="utf-8")
    r = EntityResolver(db_path=retained_db, app_path=aliases)
    exact = r.resolve("nickname (variant)")
    typo = r.resolve("Crusadxr Squad (Legendary)")
    assert exact.confidence == "exact" and exact.canonical_id == "000001553"
    assert typo.confidence == "fuzzy" and typo.canonical_id == "000004154"


@pytest.mark.parametrize("query", ["Priest (Unknown Faction)", "Flamestorm Drake (AoI)",
                                   "Invented Ministorum Priest (AoI)"])
def test_qualifier_never_turns_invented_name_into_a_card(retained_db, query):
    assert resolver(retained_db).resolve(query).canonical_id is None
    assert not tools.get_datasheet(query, db_path=retained_db,
                                   resolver=resolver(retained_db))["found"]


def test_faction_qualifier_with_two_matching_candidates_stays_ambiguous(retained_db, tmp_path):
    db = tmp_path / "twins.sqlite"
    shutil.copyfile(retained_db, db)
    with sqlite3.connect(db) as conn:
        conn.execute("INSERT INTO datasheets(id,name,faction_id) SELECT 'r7-duplicate',name,faction_id "
                     "FROM datasheets WHERE id='000003812'")
    result = resolver(db).resolve("Ministorum Priest (Agents of the Imperium)")
    assert result.confidence == "ambiguous" and result.canonical_id is None


def test_priest_unqualified_candidates_include_ministorum_and_retry_guidance(retained_db):
    result = tools.get_datasheet("Priest", db_path=retained_db, resolver=resolver(retained_db))
    assert result["reason"] == "ambiguous"
    assert "Ministorum Priest (AoI)" in result["candidates"]
    assert "Ministorum Priest (AS)" in result["candidates"]
    assert "原样" in result["note"] and "重查" in result["note"]
    miss = tools.get_datasheet("Priest (Unknown Faction)", db_path=retained_db,
                               resolver=resolver(retained_db))
    assert "候选" in miss["note"] and "重查" in miss["note"]


def test_identity_qualifiers_are_readable_and_subsumed_notes_appear_once(retained_db):
    result = tools.get_datasheet("卡尔加", db_path=retained_db, resolver=resolver(retained_db))
    notes = _evidence_qualifiers(result)
    assert not any("{'" in n or "retained_source_unit_composition" in n for n in notes)
    assert any("两" in n or "2" in n for n in notes)
    assert not any(a != b and a in b for a in notes for b in notes)


def visible(answer):
    return "\n".join(["".join(i.s if hasattr(i, "s") else "" for i in answer.verdict.lede),
                       *["".join(i.s if hasattr(i, "s") else "" for i in c.text)
                         for c in answer.calc],
                       "".join(i.s if hasattr(i, "s") else "" for i in answer.sensitivity.text)
                       if answer.sensitivity else ""])


@needs_evidence
@pytest.mark.parametrize("capture", ["01-calgar", "02-guilliman", "06-captain"])
def test_captured_correct_layout_keeps_structure_and_public_qualifications(capture, retained_db):
    saved = json.loads((EVIDENCE / f"worker/chat/{capture}.json").read_text(encoding="utf-8"))
    query = {"01-calgar": "卡尔加", "02-guilliman": "罗伯特·基里曼", "06-captain": "Captain"}[capture]
    rec = TraceRecorder({"get_datasheet": lambda: tools.get_datasheet(
        query, db_path=retained_db, resolver=resolver(retained_db))})
    result = rec.wrapped_tools()["get_datasheet"]()
    # Model notes deliberately remain available to the agent, never as required prose.
    result["note"] = tools._RESOLVER_AMBIGUOUS_NOTE
    public = "已查证的单位资料与来源范围如下。"
    class Layout:
        def structure(self, *args):
            return {"verdict": {"label": "规则如下", "labelEn": "Ruling", "lede": public},
                    "calc": [], "followups": []}
    answer = format_answer(saved["question"], AgentResult(
        answer=public, intent="查"), rec, Layout())
    assert not answer.degraded and not answer.trace_warn
    text = visible(answer)
    assert public in text
    assert "请把 candidates" not in text and "禁止据此输出" not in text
    assert "{'" not in text
    for note in _evidence_qualifiers(result):
        assert text.count(note) == 1


def test_loop_never_appends_tool_instructions_or_raw_identity(retained_db):
    payload = tools.get_datasheet("卡尔加", db_path=retained_db, resolver=resolver(retained_db))
    payload["note"] = tools._RESOLVER_AMBIGUOUS_NOTE
    steps = [{"type": "tool_call", "tool": "get_datasheet", "args": {"name_or_id": "卡尔加"}},
             {"type": "final", "content": "历史资料为200分，不能当现行点数。"}]
    result = AgentLoop(llm=ScriptedLLM("查", steps),
                       tools={"get_datasheet": lambda **kw: payload}).run("普通卡尔加")
    assert "请把 candidates" not in result.answer
    assert "{'" not in result.answer


def test_qualified_entity_lookup_keeps_retry_instructions_out_of_public_note(retained_db):
    result = tools.get_entity("Ministorum Priest (AoI)", resolver=resolver(retained_db))
    assert result["found"]
    assert "Ministorum Priest (AS)" in result["note"]
    assert "重查" not in result["note"]
    assert "重查" in result["model_note"]


def test_unknown_identity_qualification_stays_visible():
    from agent.answer_notes import public_note

    scope = {"evidence_kind": "unrendered_identity_scope"}
    marker = "该条带有未展开的限定条件"
    assert public_note(scope) == marker
    recorder = TraceRecorder({})
    recorder.last_result["get_datasheet"] = {"found": True, "identity_scope": scope}
    answer = format_answer("Q", AgentResult(answer="已查证。", intent="查"), recorder)
    assert marker in visible(answer)
    assert "unrendered_identity_scope" not in visible(answer)


def test_genuine_layout_failure_remains_visible():
    class Broken:
        def structure(self, *args):
            raise ValueError("captured layout failure")
    answer = format_answer("Q", AgentResult(answer="已查证的原文。", intent="查"),
                           TraceRecorder({}), Broken())
    assert answer.degraded and "回答排版失败" in answer.trace_warn
    assert "已查证的原文" in visible(answer)


@needs_evidence
def test_saved_python_identity_dict_is_rendered_as_evidence_not_code():
    from agent.answer_notes import clean_answer
    proof = json.loads((EVIDENCE / "diagnosis/final-proofs.json").read_text(encoding="utf-8"))
    raw = proof["human_qualifiers_only"]["qualifications_missing"][0]
    cleaned = clean_answer(raw)
    assert "{'" not in cleaned and "retained_source_unit_composition" not in cleaned
    assert "两" in cleaned and "安提洛" in cleaned
