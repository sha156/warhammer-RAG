"""Public evidence qualifications, separate from model-facing tool guidance."""
from __future__ import annotations

import ast
import re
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


def distinct_notes(notes: Iterable[str]) -> List[str]:
    """Keep whole qualifications, once; a longer one subsumes its own suffix."""
    values = list(dict.fromkeys(n for n in notes if n))
    return [n for n in values if not any(n != other and n in other for other in values)]


def clean_answer(text: str) -> str:
    """Remove exact tool-instruction echoes without interpreting rule prose."""
    return "\n\n".join(distinct_notes(public_note(part).strip() for part in text.split("\n\n")))


def qualify_answer(text: str, notes: Iterable[str]) -> str:
    text = clean_answer(text)
    for note in distinct_notes(notes):
        if note not in text:
            text += ("\n\n" if text else "") + note
    return text
