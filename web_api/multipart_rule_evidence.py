"""Retain two sourced opening instructions for an explicitly asked rule sequence."""
from __future__ import annotations

import re
from dataclasses import dataclass

from core_rules_sections import EXCERPT_PAGE_VERIFIED, EXCERPT_TAG, parse_heading, question_parts


_BOOK = "Core Rules - New 40K Core Rules"
_DATED = re.compile(
    r"\b(?:as of|historical|previous edition|older edition|(?:prior|last) edition|10th edition|20\d{2})\b"
    r"|旧版|旧规则|上版|十版|10\s*版|之前的版本|历史|截至|当时|20\d{2}\s*年", re.I,
)
_ORDER = re.compile(r"\b(?:before|after|first|order|sequence|when do)\b|先|再|顺序|之前|之后|边.+边", re.I)
_SCOPES = {
    "shooting": r"\b(?:shoot\w*|ranged|guns?)\b|射击|远程|开火|枪",
    "fighting": r"\b(?:fight\w*|melee)\b|近战|格斗",
}
_TOPICS = {"target": r"目标|打谁|瞄准"}
_SCOPED_STEP = re.compile(
    r"^\*\*(\d+)\. ([A-Z][A-Z ]+)\*\*:\s*(For each [^\n.!?\[\]]{1,80}:)\n"
    r"((?:(?:- WHILE |  - )[^\n]+\n?|\n(?=- WHILE ))+)", re.M,
)
_SCOPE_LINE = re.compile(r"^- WHILE ([A-Z]+): ([^\n]+)", re.M)
_SUCCESSOR_TITLE = re.compile(r"^#{1,6} (\d+)\. (.+) \d{2}\.\d{2}$")
_FIRST_INSTRUCTION = re.compile(r"\A[^\n]+ sequence:\n\n1\. \*\*([^*\n]+)\*\*: ([^\n]+)", re.I)
_ASIDE = re.compile(r"^(?:\*\*)?(?:补充|顺带说明|另注|(?:aside|as an aside|note on)\b)", re.I)
_OPENING_SENTENCE = re.compile(r"^[^.!?\[\]]+\.(?=\s|$)")
_ELIGIBILITY_LEAD = re.compile(r"(?:Unless otherwise stated, )?(?:each|the) [a-z ]+ must be:", re.I)


@dataclass(frozen=True)
class RuleQuotation:
    book: str
    page: int
    heading: str
    sentence: str


@dataclass(frozen=True)
class ProcedureEvidence:
    quotes: tuple[RuleQuotation, RuleQuotation]
    scope: str
    other_scopes: tuple[str, ...]


def _scope_pattern(scope: str) -> str:
    return _SCOPES.get(scope.casefold(), rf"\b{re.escape(scope)}\b")


def _related(word: str, text: str) -> bool:
    # Compare the supplied heading's nouns to the question and the successor
    # instruction. Prefixes cover inflections such as destinations / targeted.
    stem = word.casefold().removesuffix("s")
    return bool(re.search(rf"\b{re.escape(stem)}\w*|{_TOPICS.get(stem, '(?!)')}", text, re.I))


def _refers_to_preselected_object(word: str, instruction: str) -> bool:
    stem = re.escape(word.casefold().removesuffix("s"))
    return bool(re.search(
        rf"\b(?:declared|selected|chosen|designated|prior) {stem}\w*\b"
        rf"|\b(?:one of|from) (?:the )?[^.!?]{{1,50}}\b{stem}(?:ed|ted) by\b",
        instruction, re.I,
    ))


def procedural_evidence(question: str, results: list) -> ProcedureEvidence | None:
    """A scoped selection and its adjacent numbered step from one current book.

    Both instructions must be present, ordered and about the question's subject.
    Reject conflicting copies and scopes rather than resolving them from prose.
    """
    parts = question_parts(question)
    if not parts or _DATED.search(question):
        return None

    by_section = {}
    for result in results:
        if not isinstance(result, dict) or not result.get("found") or result.get("error"):
            continue
        for passage in result.get("passages") or []:
            if not isinstance(passage, dict):
                continue
            text, key = passage.get("text"), passage.get(EXCERPT_TAG)
            page = passage.get("page")
            if (passage.get("book") != _BOOK or passage.get("layer") != "rules"
                    or passage.get("edition") != "11" or type(page) is not int or page <= 0
                    or passage.get("status") == "historical"
                    or passage.get(EXCERPT_PAGE_VERIFIED) is not True
                    or not isinstance(key, str) or not isinstance(text, str)):
                continue
            heading = parse_heading(text.partition("\n")[0])
            if heading and heading[1] == key and not heading[3]:
                by_section.setdefault(key, set()).add((page, text))

    matches = set()
    for chapter, excerpts in by_section.items():
        if "." in chapter or len(excerpts) != 1:
            continue
        (page, text), = excerpts
        for selection in _SCOPED_STEP.finditer(text):
            ordinal, heading, lead, body = selection.groups()
            topics = re.findall(r"[A-Z]{4,}", heading)
            topics = [word for word in topics if word not in {"SELECT", "CHOOSE"}]
            scoped = _SCOPE_LINE.findall(body)
            relevant = [scope for scope, _ in scoped if re.search(_scope_pattern(scope), question, re.I)]
            if len(relevant) != 1:
                continue
            scope, = relevant
            scope_pattern = _scope_pattern(scope)
            if re.search(rf"(?:\b(?:not|without|except)\s+|不(?:是|在)?|而非)(?:{scope_pattern})", question, re.I):
                continue
            if not any(_ORDER.search(part) and re.search(scope_pattern, part, re.I)
                       and any(_related(word, part) for word in topics) for part in parts):
                continue
            # Keep the opening sentence whole. A later sentence about other
            # eligibility conditions isn't necessary to show this instruction.
            line = next(line for label, line in scoped if label == scope)
            opening = _OPENING_SENTENCE.match(line)
            if not opening or len(opening[0]) > 200:
                continue
            tail = line[opening.end():].strip()
            if tail and not _ELIGIBILITY_LEAD.fullmatch(tail):
                continue

            for key, successors in by_section.items():
                if not key.startswith(chapter + ".") or len(successors) != 1:
                    continue
                (next_page, successor), = successors
                title, _, instructions = successor.partition("\n\n")
                step = _SUCCESSOR_TITLE.fullmatch(title)
                first = _FIRST_INSTRUCTION.match(instructions)
                if not step or not first or int(step[1]) != int(ordinal) + 1 or next_page < page:
                    continue
                label, instruction = first.groups()
                if (len(instruction) > 220 or not instruction.endswith(".") or "[…]" in instruction
                        or not any(_refers_to_preselected_object(word, instruction) for word in topics)):
                    continue
                quotes = (
                    RuleQuotation(_BOOK, page, f"{heading.title()} ({scope.lower()})", f"{lead} {opening[0]}"),
                    RuleQuotation(_BOOK, next_page, f"{step[2].title()} · {label}", instruction),
                )
                others = tuple(_scope_pattern(other) for other, _ in scoped if other != scope)
                matches.add(ProcedureEvidence(quotes, scope_pattern, others))

    return matches.pop() if len(matches) == 1 else None


def scoped_paragraphs(prose: str, procedure: ProcedureEvidence) -> list[str]:
    """Keep the answer text, including qualifications inside optional comparisons."""
    kept = []
    for part in re.split(r"\n\s*\n", prose.strip()):
        if not part:
            continue
        heading, _, body = part.partition("\n")
        # A comparison can return to the requested case without naming it in
        # every sentence. Never discard prose or detach its inline citations.
        # Drop only a standalone, off-scope aside heading when the text below
        # explicitly identifies both sides and can be read without the heading.
        if (body and heading.startswith("**") and heading.endswith("**")
                and _ASIDE.match(heading) and not re.search(procedure.scope, heading, re.I)
                and re.search(procedure.scope, body, re.I)
                and any(re.search(pattern, heading, re.I) and re.search(pattern, body, re.I)
                        for pattern in procedure.other_scopes)):
            kept.append(body)
        else:
            kept.append(part)
    return kept
