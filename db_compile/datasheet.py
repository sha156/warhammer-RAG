"""datasheet：unit_id → 完整英文属性块（数值题查表的核心，绕开 PDF 检索）。

分层评测证明：数值/属性题在 PDF 里检索会被译名/拍扁坑（详见 crosscheck 记忆），
而 L3 库里每个单位的 M/T/Sv/W + 武器 A/S/AP/D 都是结构化的干净真值。本模块把它们
组装成一个属性块，供 agent 的 get_datasheet 工具直接回答「瘟疫战士的T是多少」这类问题。

只读，不改库。英文是权威真值；中文（name_zh）可缺，缺了不影响英文属性可查。
"""
from __future__ import annotations

import json
import logging
import sqlite3
from contextlib import closing
from dataclasses import dataclass, field
from pathlib import Path
from typing import List, Optional, Tuple

from db_compile.entity_resolver import _sep_normalized
from db_compile.tool_provenance import body_sources, canonical_points_source


_log = logging.getLogger(__name__)


@dataclass
class ModelProfile:
    name: str
    m: str
    t: str
    sv: str
    invuln: str
    w: str
    ld: str
    oc: str
    base: Optional[str] = None   # 底盘尺寸（Wahapedia base_size，如 '40mm'；旧库/未知为 None）


@dataclass
class Weapon:
    name: str
    kind: str  # "ranged" | "melee"
    range: str
    a: str
    bs_ws: str
    s: str
    ap: str
    d: str
    keywords: List[str] = field(default_factory=list)
    # 中文武器名：db_compile/zh_weapons.py 按数值指纹离线配好落库的投影，可为 None。
    # 渲染层直接取用，**不要**再在渲染时按位置去猜（那正是错位 bug 的来源）
    name_zh: Optional[str] = None


@dataclass
class Datasheet:
    unit_id: str
    name_en: str
    name_zh: Optional[str]
    faction: Optional[str]
    points_min: Optional[int]
    points_options: List[dict]
    keywords: List[str]
    models: List[ModelProfile]
    weapons: List[Weapon]
    source_note: Optional[str] = None
    # Non-current MFM tiers are evidence, never selectable current price options.
    # Keep the original provenance dates; a capture is not an effective date.
    historical_points: Optional[dict] = None
    points_source: Optional[dict] = None


def _parse_points(points_json: Optional[str]) -> tuple:
    if not points_json:
        return None, []
    try:
        data = json.loads(points_json)
    except (json.JSONDecodeError, TypeError):
        return None, []
    items = data.get("items") or []
    if (data.get("mfm") or {}).get("current") is False:
        return None, []
    if data.get("mfm"):
        from db_compile.calc_points import _min_points
        return _min_points(points_json), items
    costs = [it.get("cost") for it in items if isinstance(it.get("cost"), int)]
    top = data.get("points")
    minimum = min(costs) if costs else (top if isinstance(top, int) else None)
    return minimum, items


def _historical_points(points_json: Optional[str]) -> Optional[dict]:
    """Retain unmatched price evidence without asserting retirement/body scope."""
    try:
        data = json.loads(points_json or "{}")
    except (json.JSONDecodeError, TypeError):
        return None
    if not isinstance(data, dict):
        return None
    source = data.get("mfm")
    if not isinstance(source, dict) or source.get("current") is not False:
        return None
    return {"status": "historical", "points_options": data.get("items") or [],
            "source": source}


def _historical_price_note(history: dict) -> str:
    source = history["source"]
    captured = source.get("fetched_at")
    dates = "captured " + str(captured) if captured else "capture date unavailable"
    if source.get("checked_at"):
        dates += "; latest MFM checked " + str(source["checked_at"])
    tiers = ["{} — {} pts".format(o.get("desc") or o.get("line") or "tier", o["cost"])
             for o in history["points_options"] if o.get("cost") is not None]
    evidence = ": " + " / ".join(tiers) if tiers else ": no stored price tiers"
    return "Historical price tiers (" + dates + ")" + evidence + ". Not current prices."


def _parse_keywords(keywords_json: Optional[str]) -> List[str]:
    if not keywords_json:
        return []
    try:
        return list(json.loads(keywords_json).get("keywords") or [])
    except (json.JSONDecodeError, TypeError, AttributeError):
        return []


def _weapon_kind(range_val: str) -> str:
    return "melee" if (range_val or "").strip().lower() == "melee" else "ranged"


def _parse_weapon_keywords(keywords_json: Optional[str]) -> List[str]:
    if not keywords_json:
        return []
    try:
        raw = json.loads(keywords_json)
    except (json.JSONDecodeError, TypeError):
        return []
    if isinstance(raw, list):
        return [str(x) for x in raw if x]
    return []


def lookup_weapon_profiles(db_path: Path, name: str, offset: int, limit: int) -> dict:
    """Read whole-name matches with their carrying datasheets and recorded sources."""
    uri = db_path.resolve().as_uri() + "?mode=ro"
    with closing(sqlite3.connect(uri, uri=True)) as conn:
        conn.row_factory = sqlite3.Row
        conn.create_function("weapon_name_key", 1, lambda value: _sep_normalized(value or ""))
        conn.execute("BEGIN")  # Keep profile rows and citations in one snapshot.
        rows = conn.execute(
            "SELECT w.id AS weapon_id, w.name_en, w.name_zh, w.range, w.a, w.bs_ws, "
            "w.s, w.ap, w.d, w.keywords_json, u.id AS unit_id, u.name_en AS unit_en, "
            "u.name_zh AS unit_zh, u.faction_id, f.name AS faction "
            "FROM weapons w JOIN units u ON u.id = w.unit_id "
            "LEFT JOIN factions f ON f.id = u.faction_id "
            "WHERE NULLIF(?, '') IN (weapon_name_key(w.name_zh), weapon_name_key(w.name_en)) "
            "ORDER BY u.faction_id, u.name_en, u.id, w.id", (_sep_normalized(name),),
        ).fetchall()
        profile_fields = ("range", "a", "bs_ws", "s", "ap", "d")
        profiles = set()
        matches = []
        sources_by_unit = {}
        for index, row in enumerate(rows):
            keywords = [part.strip() for item in _parse_weapon_keywords(row["keywords_json"])
                        for part in item.split(",") if part.strip()]
            stats = tuple(row[field] for field in profile_fields)
            profiles.add((*stats, frozenset(keyword.casefold() for keyword in keywords)))
            if not offset <= index < offset + limit:
                continue
            unit_id = row["unit_id"]
            matches.append({
                "weapon_id": row["weapon_id"],
                "name_en": row["name_en"],
                "name_zh": row["name_zh"],
                "profile": {**dict(zip(profile_fields, stats)), "kind": _weapon_kind(row["range"]),
                            "keywords": keywords},
                "unit": {"unit_id": unit_id, "name_en": row["unit_en"], "name_zh": row["unit_zh"],
                         "faction_id": row["faction_id"], "faction": row["faction"]},
            })
            if unit_id not in sources_by_unit:
                sources_by_unit[unit_id] = [dict(source, unit_id=unit_id)
                                            for source in body_sources(conn, unit_id)]
        return {
            "total": len(rows), "offset": offset, "profile_count": len(profiles),
            "next_offset": offset + limit if offset + limit < len(rows) else None,
            "matches": matches, "sources": [source for items in sources_by_unit.values() for source in items],
        }


def load_abilities(conn: sqlite3.Connection, unit_id: str) -> List[dict]:
    """Read canonical ability rows in source order with any mapped Chinese names."""
    try:
        rows = conn.execute(
            "SELECT name_en, name_zh, text_zh FROM abilities WHERE owner_id = ? "
            "ORDER BY rowid", (unit_id,),
        ).fetchall()
    except sqlite3.OperationalError as exc:
        if "no such table: abilities" not in str(exc):
            raise
        return []
    return [{"name_en": en or zh, "text": text or "", **({"name_zh": zh} if en and zh else {})}
            for en, zh, text in rows if en or zh]


def lookup_datasheet(db_path, unit_id: str) -> Optional[Datasheet]:
    """按 canonical unit_id 组装完整属性块；查不到返回 None（诚实报缺，不编造）。"""
    conn = sqlite3.connect(str(db_path))
    try:
        from db_compile.coverage_notes import coverage_note
        # Validate an explicit declaration before parsing any legacy rows or
        # returning an absent body. Neither path may hide a broken identity.
        reviewed_note = coverage_note(conn, unit_id=unit_id)
        row = conn.execute(
            "SELECT u.name_en, u.name_zh, u.points_json, u.keywords_json, f.name "
            "FROM units u LEFT JOIN factions f ON f.id = u.faction_id "
            "WHERE u.id = ?", (unit_id,)
        ).fetchone()
        if row is None:
            return None
        name_en, name_zh, points_json, keywords_json, faction = row
        points_min, points_options = _parse_points(points_json)
        historical_points = _historical_points(points_json)

        models = [
            ModelProfile(name=m[0], m=m[1], t=m[2], sv=m[3], invuln=m[4],
                         w=m[5], ld=m[6], oc=m[7], base=m[8])
            for m in conn.execute(
                "SELECT name, m, t, sv, invuln, w, ld, oc, base FROM models "
                "WHERE unit_id = ?", (unit_id,))
        ]
        weapons = [
            Weapon(name=w[0], kind=_weapon_kind(w[1]), range=w[1], a=w[2],
                   bs_ws=w[3], s=w[4], ap=w[5], d=w[6],
                   keywords=_parse_weapon_keywords(w[7]),
                   name_zh=(w[8] or None))
            for w in conn.execute(
                "SELECT name_en, range, a, bs_ws, s, ap, d, keywords_json, name_zh "
                "FROM weapons WHERE unit_id = ? ORDER BY id", (unit_id,))
        ]
        from db_compile.source_reconcile import unit_sources
        try:
            sources = unit_sources(conn, unit_id)
            if not isinstance(sources, list) or any(not isinstance(source, dict) for source in sources):
                raise ValueError("Official unit sources must be a list of objects")
        except (TypeError, ValueError) as exc:
            _log.warning("Unable to read datasheet preview metadata for %s: %s", unit_id, exc)
            sources = []
        previews = [source for source in sources if source.get("kind") == "official-preview-image"]
        source_note = ("Official preview " + previews[0].get("published", "") +
                       ": current MFM points; released codex rules not verified.") if previews else None
        if historical_points is not None:
            source_note = _historical_price_note(historical_points)
            if previews:
                source_note += (" Official preview " + previews[0].get("published", "") +
                                ": released codex rules not verified.")
        if reviewed_note is not None:
            source_note = ((source_note + " ") if source_note else "") + reviewed_note
        return Datasheet(
            unit_id=unit_id, name_en=name_en, name_zh=name_zh, faction=faction,
            points_min=points_min, points_options=points_options,
            keywords=_parse_keywords(keywords_json), models=models, weapons=weapons,
            source_note=source_note, historical_points=historical_points,
            points_source=canonical_points_source(points_json, points_min))
    finally:
        conn.close()


def _norm_stat(v) -> str:
    """把属性值归一化到可比对形式：去移动单位/救护 + 号，只留核心 token。"""
    if v is None:
        return ""
    s = str(v).strip().lower()
    for junk in ('"', "”", "“", "″", "′", "'", "寸", "吋", "+", " "):
        s = s.replace(junk, "")
    return s


def diff_core_stats(ds: "Datasheet", zh: Optional[dict]) -> List[dict]:
    """比较 Wahapedia(权威) 与黑图书馆中文层同一单位的 M/T/SV/W，返回冲突字段清单。

    动机：get_datasheet 把官方英文属性块与黑图中文层合并进同一响应，实测约 29/919 个
    单位两源数值不一致（War Dog Moirax T9≠10、Land Speeder W9≠6 等）。不检测就可能在
    一次回答里同时给出两个矛盾数值。仅在两边各恰好一个 model 时比较（多 model 对齐易误判）。
    返回 [{"field","official","blackforum"}, ...]，空列表表示一致或无法比较。
    """
    zh_stats = (zh or {}).get("属性") or []
    if len(ds.models) != 1 or len(zh_stats) != 1:
        return []
    wm, zm = ds.models[0], zh_stats[0]
    if not isinstance(zm, dict):
        return []
    conflicts = []
    for field_name, off_val, zh_key in (
        ("M", wm.m, "m"), ("T", wm.t, "t"), ("SV", wm.sv, "sv"), ("W", wm.w, "w"),
        ("BASE", wm.base, "unitBase"),   # 底盘尺寸：官方 base_size vs 黑图书馆 unitBase
    ):
        zh_val = zm.get(zh_key)
        if zh_val in (None, "", "?", "-"):
            continue
        if off_val in (None, "", "?", "-"):
            # 任一侧缺值只是数据缺失（如官方 base_size 留空），不算数值矛盾
            continue
        if _norm_stat(off_val) != _norm_stat(zh_val):
            conflicts.append({"field": field_name,
                              "official": off_val, "blackforum": zh_val})
    return conflicts


def same_name_factions(db_path, unit_id: str) -> List[Tuple[str, str, Optional[str]]]:
    """同名跨阵营兄弟行：同一 name_en 在多个阵营各有独立兵牌时，返回全部
    `(id, name_en, faction_id)`（含传入的这一行本身）；不构成跨阵营歧义时返回空列表。

    只读。为什么需要它：`find_datasheet` 只在**英文名**直查多命中时抛 AmbiguousUnitName，
    而中文名走 `EntityResolver.resolve` —— 中文索引 `_zh_to_id` 是「中文名 → 单个 cid」的
    扁平表（碰撞在建索引时就被上游折叠掉了），所以 `地狱兽` 会以 confidence=exact 稳稳
    落到 4 张 Helbrute 兵牌里的某一张，调用方完全看不出自己拿的是四选一（基准 #118：
    只报「120 分」不说是吞世者的那张）。这里按解析结果反查兄弟行，把歧义**补报**回去。

    同阵营内的重复行（上游 Wahapedia 按「书」建模的重印，见 duplicate-units-audit）不是
    跨阵营歧义，故仅在**阵营数 > 1** 时才返回，否则返回空列表。
    """
    conn = sqlite3.connect(str(db_path))
    try:
        rows = conn.execute(
            "SELECT id, name_en, faction_id FROM units WHERE name_en = "
            "(SELECT name_en FROM units WHERE id = ?) COLLATE NOCASE",
            (unit_id,)
        ).fetchall()
    finally:
        conn.close()
    if len({fac for _, _, fac in rows}) <= 1:
        return []
    return [(r[0], r[1], r[2]) for r in rows]


class AmbiguousUnitName(LookupError):
    """同一 name_en 存在于多个阵营（评审 #25：4 个阵营各有 Helbrute，旧 LIMIT 1
    静默取任意一行）。调用方须把 candidates 抛给用户/LLM 指明阵营，绝不静默取一。
    candidates 形如 `Helbrute (WE)`，可原样回填 find_datasheet 精确重查。"""

    def __init__(self, name: str, candidates, hits=None):
        super().__init__(name)
        self.name = name
        self.candidates = list(candidates)
        self.hits = list(hits or [])   # [(unit_id, name_en, faction_id)]，供调用方做候选预览


def find_datasheet(db_path, name: str,
                   resolver=None) -> Optional[Datasheet]:
    """中文/英文/俗名 → 解析 canonical id → 属性块。英文名直查优先，兜底走 entity_resolver。

    同名跨阵营多命中时抛 AmbiguousUnitName（含阵营限定候选），不静默取一。

    canonical id（纯数字串）直查 units.id——Agent 按提示词先 entity_resolver 拿 id
    再传进来，无此分支时 id 恒查空 → 被判空降级（gnhf 审查模块 5 M4）。
    """
    if name.strip().isdigit():
        ds = lookup_datasheet(db_path, name.strip())
        if ds is not None:
            return ds
    conn = sqlite3.connect(str(db_path))
    try:
        hits = conn.execute(
            "SELECT id, name_en, faction_id FROM units WHERE name_en = ? COLLATE NOCASE",
            (name,)
        ).fetchall()
    finally:
        conn.close()
    if len(hits) == 1:
        return lookup_datasheet(db_path, hits[0][0])
    if len(hits) > 1:
        raise AmbiguousUnitName(
            name, ["{} ({})".format(n, fac or "?") for _, n, fac in hits],
            hits=hits)

    from db_compile.entity_resolver import EntityResolver

    r = resolver or EntityResolver(db_path=Path(db_path))
    resolved = r.resolve(name)
    # 只信 exact（别名表精确命中/UNIT_ALIASES 链/`名字 (阵营)` 消歧串）。fuzzy 会返回
    # confident 错单位（如 机械教游侠→Tech-priest Dominus），数值权威路径宁可诚实报缺
    # 也不给错答案。
    if resolved.canonical_id and resolved.confidence == "exact":
        return lookup_datasheet(db_path, resolved.canonical_id)
    return None
