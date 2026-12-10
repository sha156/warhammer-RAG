"""Unit tests for the section-aware rules lane (F10), on synthetic rulebooks."""
from types import SimpleNamespace

from langchain_core.documents import Document

import core_rules_sections as crs

_BOOK = "Core Rules - New 40K Core Rules"

_OVERVIEW = """## SHOOTING PHASE

### NORMAL SHOOTING 10.04
**ELIGIBLE IF**: Your unit is unengaged.

**EFFECT**: Your unit shoots as described in Making Attacks (04).
"""
_P04 = """## 04

**SELECTING TARGETS**: When shooting or fighting, you can select different targets for each weapon.

### MAKING ATTACKS

**2. SELECT TARGETS**: For each weapon selected:
- WHILE SHOOTING: Select one enemy unit to be the target of that weapon.
"""
_P0403 = """## 3. RESOLVE ATTACKS 04.03

1. **Select Enemy Unit**: Select one of the enemy units targeted by one or more weapons.
3. **Resolve Attack Dice**: Resolve the attack sequence (05) for all of the attack dice.
"""
_P05 = """## 05

Whenever models make attacks, you will follow the sequence detailed in this section.

### 4. INFLICT DAMAGE 05.04
Until all models in the target unit are destroyed – in the latter case, any excess attacks are lost.
"""


def _doc(text, book=_BOOK, page=1):
    return Document(page_content=text, metadata={"book": book, "page": page})


def _store(docs):
    return SimpleNamespace(docstore=SimpleNamespace(_dict={str(i): d for i, d in enumerate(docs)}))


def _everything(_meta):
    return True


def _keys(results):
    return [excerpt.metadata[crs.EXCERPT_TAG] for excerpt, _ in results]


def _rulebook(*extra):
    return [_doc(_OVERVIEW, page=34), _doc(_P04, page=16), _doc(_P0403, page=17),
            _doc(_P05, page=18), *extra]


def test_heading_parser_reads_keys_and_ignores_unkeyed_bold_lines():
    assert crs.parse_heading("## 3. RESOLVE ATTACKS 04.03")[1:3] == ("04.03", "RESOLVE ATTACKS 04.03")
    assert crs.parse_heading("## 04")[1] == "04"
    assert crs.parse_heading("## ATTACK SEQUENCE（续）")[1:] == (None, "ATTACK SEQUENCE", True)
    assert crs.parse_heading("**COMMAND RE-ROLL 15.02 (1CP)**")[1] == "15.02"
    # A bold label is a heading only when it carries a dotted key.
    assert crs.parse_heading("**SEE ALSO**") is None
    assert crs.parse_heading("**06**") is None
    assert crs.parse_heading("plain text 13.08") is None


def test_index_counts_repeated_section_starts_but_not_continuations():
    docs = [(0, _doc("## 05\nfirst\n### HIT ROLLS 05.01\nhit")),
            (1, _doc("## 05（续）\nstill the same chapter")),
            (2, _doc("## 05\nprinted a second time"))]
    index = crs.build_index(docs)[_BOOK]
    assert index.sections["05"].starts == 2 and index.ambiguous("05")
    assert not index.ambiguous("05.01")
    # A chapter reference to an ambiguous chapter still reaches its unambiguous children.
    assert index.resolve("05") == ["05.01"]
    assert index.parent("05.01") == []


def test_walk_follows_cross_references_from_the_anchor_section():
    docs = _rulebook()
    lane = crs.SectionLane()
    out = lane.passages("射击 选择目标", _store(docs), _everything, [docs[0]], set())
    assert _keys(out) == ["10.04", "04", "04.03", "05", "05.04"]
    text = "\n".join(excerpt.page_content for excerpt, _ in out)
    for clause in ("Select one enemy unit to be the target of that weapon",
                   "Select one of the enemy units targeted by one or more weapons",
                   "INFLICT DAMAGE 05.04", "any excess attacks are lost"):
        assert clause in text
    # Each excerpt cites the chunks whose every section was selected; the chunk
    # holding both 05 and 05.04 is a source of both excerpts.
    assert [[s.metadata["page"] for s in sources] for _, sources in out] == [[34], [16], [17], [18], [18]]


def test_only_single_page_sections_attest_to_the_excerpt_page():
    docs = _rulebook()
    docs.insert(2, _doc("A continuation of the previous section.", page=17))
    lane = crs.SectionLane()
    out = lane.passages("04.03", _store(docs), _everything, docs, set())
    excerpts = {doc.metadata[crs.EXCERPT_TAG]: doc.metadata for doc, _ in out}
    assert excerpts["04.03"]["_single_page_excerpt"] is True
    assert "_single_page_excerpt" not in excerpts["04"]


def test_two_questions_each_get_rule_evidence_before_the_section_limit():
    docs = _rulebook(*[
        _doc(f"## Targeting example 10.{i:02}\nSelect targets before rolling, example {i}.")
        for i in range(11, 16)
    ])
    store = _store(docs)

    def embed(text):
        return [0.0, 1.0] if (
            "excess attacks are lost" in text or text.endswith("attack dice left over")
        ) else [1.0, 0.0]

    store.embedding_function = SimpleNamespace(
        embed_query=embed, embed_documents=lambda texts: [embed(text) for text in texts],
    )
    query = ("In the Core Rules, do I declare my targets before rolling? "
             "What happens when the target is gone with attack dice left over? Please cite the rules.")

    out = crs.SectionLane().passages(query, store, _everything, docs, set())

    assert "05.04" in _keys(out)
    assert any("any excess attacks are lost" in excerpt.page_content for excerpt, _ in out)


def test_excerpts_are_bounded_and_made_of_whole_source_lines():
    flavour = "".join(f"Flavour line {i} of a long section.\n\n" for i in range(200))
    docs = [_doc(_OVERVIEW + flavour, page=34), _doc(_P04 + flavour, page=16),
            _doc(_P0403 + flavour, page=17), _doc(_P05 + flavour, page=18)]
    out = crs.SectionLane().passages("射击", _store(docs), _everything, [docs[0]], set())
    assert out
    lengths = [len(excerpt.page_content) for excerpt, _ in out]
    assert all(n <= crs.MAX_SECTION_CHARS for n in lengths), lengths
    assert sum(lengths) <= crs.MAX_TOTAL_CHARS
    assert len(out) <= crs.MAX_SECTIONS
    source_lines = {line.strip() for doc in docs for line in doc.page_content.splitlines()}
    for excerpt, _ in out:
        for line in excerpt.page_content.splitlines():
            assert not line.strip() or line.strip() in source_lines | {crs.GAP_MARKER}, line
        assert crs.GAP_MARKER in excerpt.page_content
    # A chunk is superseded only when every section it holds was selected, even if
    # the excerpt is cut: that is how the long overview stops costing its full size.
    selected = set(_keys(out))
    index = crs.SectionLane().index_for(_store(docs), _everything)[_BOOK]
    position = {doc.page_content: i for i, doc in enumerate(docs)}
    for _, sources in out:
        for source in sources:
            assert set(index.chunk_sections[position[source.page_content]]) <= selected


def test_explicit_key_is_excerpted_first():
    docs = _rulebook(_doc("## TERRAIN\n### BENEFIT OF COVER 13.08\nSubtract 1 from the hit roll.", page=40))
    out = crs.SectionLane().passages("13.08 规则 是什么", _store(docs), _everything, [], set())
    assert _keys(out) == ["13.08"]


def test_explicit_ambiguous_key_fails_closed():
    docs = _rulebook(_doc("## 4. INFLICT DAMAGE 05.04\nA second section printed with the same key.", page=50))
    out = crs.SectionLane().passages("05.04 规则", _store(docs), _everything, [docs[0]], set())
    assert out == []


def test_explicit_key_present_in_two_books_fails_closed():
    docs = _rulebook(_doc("## OTHER 05.04\nSame key, different book.", book="Other Rules", page=3))
    out = crs.SectionLane().passages("05.04 规则", _store(docs), _everything, [docs[0]], set())
    assert out == []


def test_ambiguous_section_is_never_excerpted_from_anchors():
    docs = _rulebook(_doc("## 05\nThe chapter heading printed a second time.", page=60))
    out = crs.SectionLane().passages("射击", _store(docs), _everything, [docs[0]], set())
    assert "05" not in _keys(out)
    assert "05.04" in _keys(out)


def test_bare_chapter_number_is_not_an_explicit_key():
    out = crs.SectionLane().passages("05 章 规则", _store(_rulebook()), _everything, [], set())
    assert out == []


def test_no_rules_anchor_and_no_key_leaves_retrieval_alone():
    docs = _rulebook()
    filler = _doc("## 兵牌\n数值", book="Fake Codex", page=1)
    out = crs.SectionLane().passages("罗伯特·基里曼多少分", _store(docs + [filler]),
                                     lambda meta: meta["book"] == _BOOK, [filler], set())
    assert out == []


def test_sections_already_delivered_whole_are_skipped():
    docs = _rulebook()
    out = crs.SectionLane().passages("射击", _store(docs), _everything, [docs[0]],
                                     {docs[0].page_content, docs[1].page_content})
    assert "10.04" not in _keys(out) and "04" not in _keys(out)
    assert "04.03" in _keys(out)


def test_index_is_rebuilt_when_the_scope_changes():
    docs = _rulebook()
    lane = crs.SectionLane()
    store = _store(docs)
    assert "10.04" in lane.index_for(store, _everything, scope="a")[_BOOK].sections
    assert lane.index_for(store, lambda meta: False, scope="b") == {}
