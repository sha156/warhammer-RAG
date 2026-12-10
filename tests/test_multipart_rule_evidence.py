import json
from pathlib import Path

import pytest

from agent.loop import AgentResult
from web_api.formatter import format_answer
from web_api.main import _stream_answer
from web_api.trace import TraceRecorder


_CASES = json.loads((Path(__file__).parent / "fixtures/f10_multipart_synthesis.json").read_text(encoding="utf-8"))
_BOOK = _CASES[0]["passages"][0]["book"]


def _render(question, prose, passages, *, structurer=None, degraded=False):
    recorder = TraceRecorder({"rag_search": lambda query: {"found": bool(passages), "passages": passages}})
    recorder.wrapped_tools()["rag_search"](question)
    result = AgentResult(answer=prose, intent="判", tool_calls=["rag_search"], degraded=degraded)
    answer = format_answer(question, result, recorder, structurer)
    return {"answer": answer, "events": [json.loads(frame.split("\n")[1][6:]) for frame in _stream_answer(answer)]}


def _plain(spans):
    return "".join(span.s if hasattr(span, "s") else f"[{span.n}]" for span in spans)


def _body(answer):
    return "\n".join([_plain(answer.verdict.lede), *(_plain(step.text) for step in answer.calc)])


@pytest.mark.parametrize("trial, quote, source_index", [
    (0, "Select one of the enemy units targeted by one or more weapons.", 1),
    (1, "Select one enemy unit to be the target of that weapon.", 0),
])
def test_saved_misses_preserve_decisive_official_sentence_in_visible_sse(trial, quote, source_index):
    row = _CASES[trial]
    # Simulate a layout that retains the original citations but omits the substance.
    class LossyLayout:
        def structure(self, question, prose, evidence, cites):
            refs = " ".join(f"[{cite['n']}]" for cite in cites)
            return {"verdict": {"lede": f"先选好目标。{refs}"}}

    rendered = _render(row["question"], row["answer"], row["passages"], structurer=LossyLayout())
    answer = rendered["answer"]
    source_page = row["passages"][source_index]["page"]
    cite = next(c for c in answer.cites if c.page == source_page)
    assert any(quote in _plain(step.text) and _plain(step.text).endswith(f"[{cite.n}]") for step in answer.calc)
    if source_index == 0:
        assert f"For each weapon selected: {quote}" in _body(answer)
    assert "打光目标后多出的攻击作废" in _body(answer)
    assert "any excess attacks are lost" in _body(answer)
    assert not answer.degraded and rendered["events"][-1] == {"ok": True}
    assert quote in json.dumps(rendered["events"], ensure_ascii=False)


def _movement():
    return [
        dict(_CASES[0]["passages"][0], page=93, section_excerpt="31", text=(
            "## MOVEMENT 31\n\n**2. SELECT DESTINATIONS**: For each model selected:\n"
            "- WHILE WALKING: Select one legal destination for that model.\n"
            "- WHILE FLYING: Select one or more destinations for that model."
        )),
        dict(_CASES[0]["passages"][1], page=95, section_excerpt="31.03", text=(
            "## 3. RESOLVE MOVEMENT 31.03\n\nResolve movement using the following sequence:\n\n"
            "1. **Place Model**: Place the model at one of the declared destinations.\n\n"
            "2. **Update Markers**: Replace all markers."
        )),
    ]


def test_unseen_procedure_selects_only_requested_scope_and_first_linked_step():
    question = "Core Rules: While walking, choose destinations before placing models? Can I premeasure?"
    prose = f"Choose destinations first [《{_BOOK}》第93页]。The retrieved passage leaves premeasuring unknown."
    answer = _render(question, prose, _movement()[::-1])["answer"]
    body = _body(answer)
    assert body.index("one legal destination") < body.index("one of the declared destinations")
    assert "one or more destinations" not in body and "Replace all markers" not in body
    assert "premeasuring unknown" in body
    assert {c.page for c in answer.cites if f"[{c.n}]" in body} == {93, 95}


def test_misleading_off_topic_aside_is_removed_without_losing_the_answer():
    row = _CASES[0]
    prose = (row["answer"] + "\n\n**补充：分火只适用于近战武器**\n"
             "只有近战武器可以选择多个目标。射击可以把其他武器分给另一个目标。")
    body = _body(_render(row["question"], prose, row["passages"])["answer"])
    assert "分火只适用于近战武器" not in body
    assert "不同武器可以指向不同敌方单位" in body
    assert "射击可以把其他武器分给另一个目标。" in body


@pytest.mark.parametrize("aside", [
    "**补充：近战的选目标规则不同**\n{caveat}",
    "补充：近战有另一个选目标步骤。{caveat}",
])
def test_mixed_aside_keeps_supported_target_conditions_in_visible_output(aside):
    row = _CASES[0]
    caveat = "若要分火，每件武器的目标仍须对持有该武器的模型可见、在射程内且未处于交战状态。"
    prose = "先声明全队目标，再结算。\n\n" + aside.format(caveat=caveat)
    rendered = _render(row["question"], prose, row["passages"])
    assert caveat in _body(rendered["answer"])
    assert caveat in json.dumps(rendered["events"], ensure_ascii=False)


@pytest.mark.parametrize("case", [
    "single", "unrelated", "historical", "dated", "both scopes", "negated scope", "no successor", "gap",
    "unrelated successor", "same topic but new choice", "truncated source", "scope exception",
    "wrong source", "unknown page attribution", "conflicting quote", "degraded",
])
def test_uncertain_procedures_keep_existing_rendering(case):
    row = _CASES[0]
    question = row["question"]
    prose = "The retrieved passages leave the ruling unknown."
    parent, child, _ = row["passages"]
    passages = [parent, child]
    degraded = case == "degraded"
    if case == "single":
        question = "核心规则中射击时先声明目标还是先掷骰？"
    elif case == "unrelated":
        question = "核心规则中射击武器的目标距离是多少？哪本书？"
    elif case == "historical":
        question += "请比较旧版和现行版。"
    elif case == "dated":
        question += "以 2026-05-01 的版本为准。"
    elif case == "both scopes":
        question += "近战如何处理？"
    elif case == "negated scope":
        question = "Core Rules: I am not shooting. Do I pick targets first? Can I premeasure?"
    elif case == "no successor":
        passages = [parent]
    elif case == "gap":
        passages[1] = dict(child, text=child["text"].replace("sequence:\n\n1.", "sequence:\n\n[…]\n\n1."))
    elif case == "unrelated successor":
        passages[1] = dict(child, text=child["text"].replace(
            "Select one of the enemy units targeted by one or more weapons.", "Mark every unengaged unit."
        ))
    elif case == "same topic but new choice":
        passages[1] = dict(child, text=child["text"].replace(
            "Select one of the enemy units targeted by one or more weapons.",
            "Choose a new target even if you selected no units earlier."
        ))
    elif case == "truncated source":
        passages[0] = dict(parent, text=parent["text"].replace("of that weapon.", "of that weapon […]"))
    elif case == "scope exception":
        passages[0] = dict(parent, text=parent["text"].replace(
            "Unless otherwise stated, each target must be:", "If using Hazardous weapons, choose two targets."
        ))
    elif case == "wrong source":
        passages[1] = dict(child, layer="overlay")
    elif case == "unknown page attribution":
        passages[1] = {k: v for k, v in child.items() if k != "_single_page_excerpt"}
    elif case == "conflicting quote":
        passages.append(dict(parent, text=parent["text"].replace("Select one enemy", "Select two enemy")))
    answer = _render(question, prose, passages, degraded=degraded)["answer"]
    assert _body(answer) == prose
    assert answer.degraded is degraded


def test_current_model_sources_alone_cannot_supply_excerpts():
    row = _CASES[0]
    result = AgentResult(answer="No retrieved source found.", intent="查", sources=row["passages"])
    answer = format_answer(row["question"], result, TraceRecorder({}))
    assert _body(answer) == "No retrieved source found."


def test_preserved_prose_keeps_grouped_verified_citations_as_links():
    row = _CASES[0]
    answer = _render(row["question"], (
        f"先选目标 [《{_BOOK}》第16页]。\n\n"
        f"之前选定目标。多余的攻击在造成伤害时失去。[《{_BOOK}》第17页、第18页]"
    ), row["passages"])["answer"]
    damage = next(_plain(step.text) for step in answer.calc if "多余的攻击" in _plain(step.text))
    assert "《" not in damage
    assert {cite.page for cite in answer.cites if f"[{cite.n}]" in damage} == {17, 18}


def test_page_verification_metadata_does_not_change_the_tool_message():
    from agent.llm_client import _render_loop_message

    passages = _CASES[0]["passages"]
    older_passages = [{k: v for k, v in p.items() if k != "_single_page_excerpt"} for p in passages]
    def message(rows):
        return _render_loop_message({"role": "tool", "name": "rag_search",
                                     "content": {"found": True, "passages": rows}})

    assert message(passages) == message(older_passages)
