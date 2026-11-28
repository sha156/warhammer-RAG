"""web_api/entity_card.py — get_datasheet 返回 dict → EntityCard（E6，确定性映射）。

数据全部来自 L3 结构库（英文权威真值 + 可选黑图中文层），零 LLM。诚实红线：
- datasheet 不含 book/page → `src` 如实标「L3 结构库 · <阵营>」，绝不编造页码。
- 能力文本黑图中文层常为空 → abilities 留空数组，不编能力描述。
"""
from __future__ import annotations

import html
import re
from typing import Any, Dict, List, Optional

from db_compile.ability_localization import localized_ability_name, matched_ability_entries
from web_api.contract import Ability, DamagedProfile, EntityCard, Stat, WeaponRow
from web_api.keyword_refs import (KW_CLOSE, KW_OPEN, ability_spans, resolve_all,
                                  strip_markers)
from web_api.richtext import to_richtext


def _strip_html(s: Optional[str]) -> str:
    """去 HTML 标签 + 反转义实体，压缩空白。官方字段（loadout/能力文本）常带 <b>/<span>。"""
    if not s:
        return ""
    text = re.sub(r"<[^>]+>", "", str(s))
    text = html.unescape(text)
    return re.sub(r"\s+", " ", text).strip()


# 英文 abilities 表把关键词包在 `<span class="kwb">…</span>` 里（实测 1202 行）。
# 标签在 `_strip_html` 里会被整个剥掉、只剩裸词，位置就再也找不回来了——所以剥之前
# 先换成哨兵。class 属性写法不止一种（`kwb` / `tt kwbu`），按**词边界**匹配 kwb，
# 顺带不误吃 `kwbu`（那是同一批文本里另一个类名，实测确实与 kwb 混用）。
_KWB_SPAN = re.compile(r'<span\b[^>]*\bclass="[^"]*\bkwb\b[^"]*"[^>]*>(.*?)</span>',
                       re.IGNORECASE | re.DOTALL)


def _ability(tag: Optional[str], name: str, raw_html: Optional[str],
             fallback: str = "") -> Ability:
    """一条技能：正文里内嵌的词条切成 `rich` 段，`text` 仍是逐字纯文本。

    切段与显示用的是**同一串字**（`text == 各段显示串拼接`），不是各算各的：
    两套规则打架时页面上只会少半句话，不报错。
    """
    marked = _KWB_SPAN.sub(KW_OPEN + r"\1" + KW_CLOSE, str(raw_html or ""))
    body = _strip_html(marked) or fallback
    if not body:
        return Ability(tag=tag, name=name)
    spans = ability_spans(body)
    return Ability(tag=tag, name=name, text=strip_markers(body), rich=spans)


def _fmt_range(val: str, lang: str = "zh") -> str:
    """'60' → '60\"'；'Melee' → zh 模式译「近战」、en 模式原样；其余原样。"""
    v = (val or "").strip()
    if v.isdigit():
        return v + '"'
    if v.lower() == "melee":
        return "近战" if lang == "zh" else "Melee"
    return v


def _fmt_skill(bs_ws: str) -> str:
    """'4' → '4+'；已带 + 或非数字则原样（近战武器 WS 同理）。"""
    v = (bs_ws or "").strip()
    if v.isdigit():
        return v + "+"
    return v


def _weapon_row(w: Dict[str, Any], hot_weapon: Optional[str], lang: str = "zh") -> WeaponRow:
    name = str(w.get("name", ""))
    hot = bool(hot_weapon) and hot_weapon.lower() in name.lower()
    return WeaponRow(
        name=name,
        # 拆开后**不再拼回字符串**：拼回去前端就只能整串印出来，逐条挂不了解释。
        # 解析与解释统一走 keyword_refs（技能正文里的内嵌词条也走它，只准一处实现）。
        kw=resolve_all(w.get("keywords", [])),
        range=_fmt_range(str(w.get("range", "")), lang),
        a=str(w.get("a", "")),
        skill=_fmt_skill(str(w.get("bs_ws", ""))),
        s=str(w.get("s", "")),
        ap=str(w.get("ap", "")),
        d=str(w.get("d", "")),
        hot=hot,
    )


def _points_str(ds: Dict[str, Any]) -> str:
    """points_options 的 cost 列 → '75 / 150 / 240'；缺则退 points_min。"""
    opts = ds.get("points_options") or []
    costs = [str(o.get("cost")) for o in opts if o.get("cost") is not None]
    if costs:
        return " / ".join(costs)
    pmin = ds.get("points_min")
    return str(pmin) if pmin is not None else "—"


def _composition(ds: Dict[str, Any], lang: str = "zh"):
    """points_options → 每行 RichText（'1 个模型 — 75 分' / '1 model — 75 pts'）。"""
    unit = "分" if lang == "zh" else "pts"
    rows = []
    for o in ds.get("points_options") or []:
        desc = str(o.get("desc", "")).strip()
        cost = o.get("cost")
        line = desc if desc else str(o.get("line", ""))
        if cost is not None:
            line = "{} — {} {}".format(line, cost, unit)
        rows.append(to_richtext(line))
    return rows


def _split_tag(name: str):
    """『【阵营技能】：破敌重誓』→ (tag='阵营技能', name='破敌重誓')；无标签则 (None, name)。"""
    m = re.match(r"^【(?P<tag>[^】]+)】[:：]?\s*(?P<rest>.*)$", name.strip())
    if m:
        return m.group("tag"), (m.group("rest").strip() or m.group("tag"))
    return None, name.strip()


def _zh_ability(item: Any) -> Optional[Ability]:
    if not isinstance(item, dict) or not localized_ability_name(item):
        return None
    tag, name = _split_tag(localized_ability_name(item))
    if item.get("source") == "official-db":
        tag = tag or "官方英文"
    ability = _ability(tag, name, item.get("contentHtml"), _flatten_content(item.get("content")))
    return ability if ability.text else None


def _flatten_content(content: Any) -> str:
    """黑图 content 嵌套结构 → 纯文本（兜底，contentHtml 缺时用）。"""
    if not isinstance(content, list):
        return ""
    parts: List[str] = []
    for block in content:
        if isinstance(block, dict):
            inner = block.get("content")
            if isinstance(inner, list):
                for span in inner:
                    if isinstance(span, dict) and span.get("text"):
                        parts.append(str(span["text"]))
    return " ".join(parts).strip()


def _eng_abilities(raw: Any) -> List[Ability]:
    """abilities 表条目 [{name_en/name, text/text_zh}] → Ability 列表（英文，完整覆盖）。"""
    if not isinstance(raw, list):
        return []
    out: List[Ability] = []
    for item in raw:
        if not isinstance(item, dict):
            continue
        nm = str(item.get("name_en") or item.get("name") or "").strip()
        if not nm:
            continue
        out.append(_ability(None, nm, item.get("text") or item.get("text_zh")))
    return out


def _abilities(zh: Optional[Dict[str, Any]], eng: Any) -> List[Ability]:
    """Keep canonical ability order and use only identity-matched translations."""
    zh = zh or {}
    raw = zh.get("能力") or zh.get("abilities") or []
    official = _eng_abilities(eng)
    if not official:
        if not isinstance(raw, list):
            return []
        return [ability for item in raw if (ability := _zh_ability(item))]
    mapped = matched_ability_entries(raw, [item for item in eng if isinstance(item, dict)])
    return [_zh_ability(mapped.get(ability.name)) or ability for ability in official]


_STAT_LABELS = [("m", "M"), ("t", "T"), ("sv", "SV"), ("w", "W"), ("ld", "LD"), ("oc", "OC")]


def _wiki_path(faction: Optional[str], unit_id: str, name_en: str) -> str:
    """构造 wiki 路径（best-effort，不保证页存在，前端点击才校验）。"""
    if not faction:
        return ""
    slug = re.sub(r"[^a-z0-9]+", "-", (name_en or "").lower()).strip("-")
    fac = re.sub(r"[^a-z0-9]+", "-", faction.lower()).strip("-")
    return "factions/{}/units/{}".format(fac, slug) if slug else ""


def build_entity_card(
    tool_result: Dict[str, Any], hot_weapon: Optional[str] = None,
) -> Optional[EntityCard]:
    """get_datasheet 的完整返回 dict → EntityCard；未命中返回 None。"""
    if not tool_result or not tool_result.get("found"):
        return None
    ds = tool_result.get("datasheet") or {}
    if not ds:
        return None
    zh = tool_result.get("datasheet_zh")

    models = ds.get("models") or []
    m0 = models[0] if models else {}
    stats = [Stat(lab=lab, val=str(m0.get(key, "—"))) for key, lab in _STAT_LABELS]
    invuln = str(m0.get("invuln") or "-").strip()
    if invuln and invuln not in ("-", "—", ""):
        invuln_val = invuln + "+" if invuln.isdigit() else invuln
    else:
        invuln_val = None

    lang = str(tool_result.get("lang") or "zh")
    weapons = ds.get("weapons") or []
    ranged = [_weapon_row(w, hot_weapon, lang) for w in weapons if w.get("kind") == "ranged"]
    melee = [_weapon_row(w, hot_weapon, lang) for w in weapons if w.get("kind") == "melee"]

    faction = ds.get("faction")
    name_zh = ds.get("name_zh") or (zh or {}).get("name_zh") or ds.get("name_en") or ""
    keywords = "，".join(str(k) for k in (ds.get("keywords") or []))

    # 官方元信息（codex 装配时提供；chat 的 get_datasheet 无则留空，向后兼容）
    meta = tool_result.get("meta") or {}
    _role_raw = _strip_html(meta.get("role"))
    role = _role_raw if _role_raw and _role_raw.lower() != "other" else None
    loadout = _strip_html(meta.get("loadout")) or None
    legend = _strip_html(meta.get("legend")) or None
    leads = _strip_html(meta.get("leader_footer")) or None
    dmg_w = str(meta.get("damaged_w") or "").strip()
    dmg_text = _strip_html(meta.get("damaged_description"))
    damaged = DamagedProfile(w=dmg_w, text=dmg_text) if (dmg_w and dmg_text) else None
    fkw = tool_result.get("faction_keywords") or []
    faction_keywords = "，".join(str(k) for k in fkw) or None

    return EntityCard(
        nameZh=str(name_zh),
        nameEn=str(ds.get("name_en") or ""),
        pts=_points_str(ds),
        role=role,
        stats=stats,
        invuln=invuln_val,
        ranged=ranged,
        melee=melee,
        abilities=_abilities(zh, tool_result.get("abilities")),
        loadout=loadout,
        damaged=damaged,
        leads=leads,
        composition=(
            [to_richtext(line) for line in tool_result["zh_composition"]]
            if tool_result.get("zh_composition") and not ds.get("historical_points")
            else _composition(ds, lang)
        ),
        keywords=keywords,
        factionKeywords=faction_keywords,
        legend=legend,
        faction="阵营: " + str(faction) if faction else "阵营: 未知",
        src=ds.get("source_note") or "L3 结构库 · " + str(faction or "未知阵营"),
        wiki=_wiki_path(faction, str(ds.get("unit_id", "")), str(ds.get("name_en") or "")),
    )
