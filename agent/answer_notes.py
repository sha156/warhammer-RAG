"""Public evidence qualifications, separate from model-facing tool guidance."""
from __future__ import annotations

import ast
import re
import unicodedata
from typing import Any, Iterable, List


def public_note(value: Any) -> str:
    """Render supported identity metadata; never stringify a Python object."""
    if isinstance(value, str) and value.strip().startswith("{"):
        try:
            parsed = ast.literal_eval(value.strip())
        except (ValueError, SyntaxError):
            pass
        else:
            if isinstance(parsed, dict) and parsed.get("evidence_kind") == "retained_source_unit_composition":
                value = parsed
    if isinstance(value, dict):
        if value.get("composition_evidence") or value.get("variant_boundary"):
            return "；".join(str(value[key]) for key in (
                "composition_evidence", "variant_boundary") if value.get(key))
        return "该条带有未展开的限定条件"
    if not isinstance(value, str):
        return ""
    # These constants are still supplied verbatim to the model. Only their
    # factual meaning belongs in an answer or the user-visible trace.
    from agent import tools
    replacements = {
        tools._RESOLVER_AMBIGUOUS_NOTE: "名称匹配到多个候选，尚未确定唯一单位；有歧义不等于单位不存在。",
        tools._RESOLVER_NEAR_MISS_NOTE: "未找到完全同名的条目；近似名称仅供核对，不能视为所问单位。",
        tools._RESOLVER_MISS_NOTE: "本次名称映射未命中；这不能证明单位、阵营或其规则与点数不存在。",
        tools._FUZZY_DECLARE_NOTE: "库里没有完全同名的条目，本结果按拼写近似或简称匹配，身份仍需核对。",
        tools._CALC_POINTS_UNRESOLVED_NOTE: "本次点数名称查询未命中；这不能证明单位、阵营或其官方点数不存在。",
        tools._SAME_NAME_CROSS_FACTION_NOTE: "同名单位分属不同阵营，各有独立兵牌，点数与属性可能不同。",
        tools._RAG_EMPTY_NOTE: "本次检索没有命中相关段落；未命中不等于规则或单位不存在。",
        tools._RAG_UNAVAILABLE_HINT: "本次检索发生环境故障；这不能证明相关规则或单位不存在。",
        tools._RAG_PARTIAL_NOTE: "本次检索部分召回通道故障，返回内容不完整，不能据此判断全库覆盖。",
    }
    for internal, public in replacements.items():
        value = value.replace(internal, public)
    value = value.replace(
        "尚未逐字段复核全部最新补丁；问当前规则效果时请同时检索最新 Faction Pack。",
        "尚未逐字段复核全部最新补丁，不能据此认证全部现行规则。")
    value = re.sub(
        r" 历史记录的已验证单位编成与版本边界见 historical_record\.identity_scope；不得反称缓存未区分这些版本。",
        "", value)
    value = value.replace(" 历史缓存另列于 historical_record；historical_points 不是现行点数。",
                          " 历史缓存中的点数不是现行点数。")
    # Retry/dispatch directions are not factual limitations. Keep surrounding
    # descriptive clauses, including historical/preview/coverage restrictions.
    value = re.sub(r"(?:请把 candidates|请用 candidates\.query|请按问题上下文|请改用|请把候选串|"
                   r"若有 candidates，请把候选串|引用具体技能时，优先用|禁止据此输出)[^。]*。?", "", value)
    return value.strip()


def _note_key(text: str) -> str:
    text = unicodedata.normalize("NFKC", text).casefold()
    text = re.sub(r"\[\d+\]|\*\*|[“”‘’「」『』\"'`。!?;:]", "", text)
    # Decimal, time and interval punctuation can carry meaning in a qualifier.
    text = re.sub(r"(?<!\d)[.,]|[.,](?!\d)", "", text)
    return re.sub(r"(?<![a-z0-9])\s+|\s+(?![a-z0-9])", "", text).strip()


def distinct_notes(notes: Iterable[str]) -> List[str]:
    """Keep the first spelling of each whole qualification and subsume suffixes."""
    values: dict[str, str] = {}
    for note in notes:
        if note:
            values.setdefault(_note_key(note), note)
    return [note for key, note in values.items()
            if not key or not any(key != other and key in other for other in values)]


def clean_answer(text: str) -> str:
    """Remove tool-instruction echoes and duplicate paragraphs."""
    return "\n\n".join(distinct_notes(public_note(part).strip() for part in text.split("\n\n")))


_CLAUSE_BREAK = re.compile(r"([。！？；，;]+|(?<!\d),(?!\d)|\.(?=\s|$)|\n+)")


def _clause_key(text: str) -> str:
    key = _note_key(text)
    key = re.sub(r"^(?:来源边界|来源范围|数据边界|注意|注|但)", "", key)
    if key in {"是第三方历史资料", "这是第三方历史资料", "属于第三方历史资料"}:
        return "第三方历史资料"
    if key in {"点数同步只证明mfm口径", "mfm溯源只证明点数同步"}:
        return "mfm仅证明点数同步"
    if re.fullmatch(r"兵牌属性[和与]技能来自(?:既有)?结构库", key):
        return "兵牌属性和技能来自结构库"
    if re.fullmatch(r"(?:技能文本)?(?:尚)?未逐字段(?:复核(?:全部)?最新(?:补丁|faction ?pack补丁)|"
                    r"对照最新faction ?pack复核)", key):
        return "未逐字段复核最新补丁"
    return key


def _complete_note_span(parts: List[str], key: str) -> range:
    """Find which clauses form the intact note inside a longer paragraph."""
    normalized = [_note_key(part) for part in parts[::2]]
    for start, first in enumerate(normalized):
        if not first or not key.startswith(first):
            continue
        value = ""
        for end in range(start, len(normalized)):
            value = _note_key("".join(parts[2 * start:2 * end + 1]))
            if value == key:
                return range(start, end + 1)
            if not key.startswith(value):
                break
    # Preserve intact notes embedded in emergency facts with a subject prefix.
    return range(len(normalized))


def qualify_sections(sections: List[str], notes: Iterable[str]) -> tuple[List[str], List[str]]:
    """Keep a complete note once across visible sections and retain unique clauses."""
    paragraphs = [section.split("\n\n") for section in sections]
    slots = {(i, j): _note_key(part) for i, section in enumerate(paragraphs)
             for j, part in enumerate(section)}
    protected: dict[tuple[int, int], set[int]] = {}
    duplicate_keys: set[str] = set()
    missing = []
    for note in distinct_notes(notes):
        key = _note_key(note)
        if not key:
            continue
        note_clauses = [_clause_key(part) for part in _CLAUSE_BREAK.split(note)[::2]]
        duplicate_keys.update(note_clauses)
        # Structurers sometimes remove punctuation while merging adjacent
        # qualifications. Treat those merged spans as the same clauses.
        for width in range(2, min(5, len(note_clauses) + 1)):
            duplicate_keys.update("".join(note_clauses[i:i + width])
                                  for i in range(len(note_clauses) - width + 1))
        keep = next((slot for slot, text in slots.items() if text == key), None)
        if keep is None:
            keep = next((slot for slot, text in slots.items() if key in text), None)
        if keep is None:
            missing.append(note)
        else:
            i, j = keep
            segments = _CLAUSE_BREAK.split(paragraphs[i][j])
            protected.setdefault(keep, set()).update(_complete_note_span(segments, key))

    duplicate_keys.discard("")
    for (i, j) in slots:
        segments = _CLAUSE_BREAK.split(paragraphs[i][j])
        keep = protected.get((i, j), set())
        parts = [segments[k] + (segments[k + 1] if k + 1 < len(segments) else "")
                 for k in range(0, len(segments), 2)
                 if k // 2 in keep or _clause_key(segments[k]) not in duplicate_keys]
        if len(parts) != (len(segments) + 1) // 2:
            text = "".join(parts).strip()
            paragraphs[i][j] = re.sub(r"[，；]+$", "。", text)
    return ["\n\n".join(part for part in section if part) for section in paragraphs], missing


def dated_source_note(answer: str, passages: Iterable[dict]) -> str:
    """Disclose codex-base books the answer actually cites, from layer metadata.

    Retrieval alone is not reliance: only books cited by name in the answer
    count, so rules/Faction Pack-only answers never get a codex claim.
    """
    books: dict[str, list[str]] = {}
    for p in passages:
        book = p.get("book") if isinstance(p, dict) else None
        if not book or p.get("layer") != "codex-base" or f"《{book}》" not in (answer or ""):
            continue
        dates = books.setdefault(book, [])
        label = f"{p['edition']}版资料" if p.get("edition") else ""
        if p.get("effective_date"):
            label += f"，effective {p['effective_date']}"
        if label and label not in dates:
            dates.append(label)
    if not books:
        return ""
    cited = "、".join(f"《{b}》" + (f"（{'；'.join(d)}）" if d else "") for b, d in books.items())
    return (f"来源边界：本回答引用的{cited}属十版 codex 兵牌基底，作为 11 版 Faction Pack 补丁的底稿；"
            "本次未核对完整的现行 Codex，相关兵牌内容可能已被更新。")


def append_note(answer: str, note: str) -> str:
    """Append one note verbatim without rewriting the answer body."""
    if not note or note in (answer or ""):
        return answer
    return f"{(answer or '').rstrip()}\n\n{note}"


def qualify_answer(text: str, notes: Iterable[str]) -> str:
    sections, missing = qualify_sections([clean_answer(text)], notes)
    return "\n\n".join(part for part in [*sections, *missing] if part)
