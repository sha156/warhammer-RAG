"""fp_errata：Faction Pack 兵牌级真漂移外科补丁层（S4 落账）。

**为什么这层很薄**：29 包 481 张重印数据表 × 17138 个属性/武器单元格全量 A/B 核对
后，库已 98.7%/99.9% 与官方 11 版重印一致——Wahapedia 早把 6 月 Faction Pack 勘误
并进了主数据集，我们 7 月初下载的 CSV 就是打过补丁的 11 版。所以**不做冗余整行覆盖**
（那会拿解析结果去改本已正确的数据，一旦解析有误反把对的改错）。只补两类真·漂移：

  1. stat_patches：库仍是十版值的少数格子。最大一类是 25 台飞机的移动值——Wahapedia
     没套用 11 版飞机固定移动重做，库仍是十版 `20+"`；外加 3 台 FW 单位真漂移
     （War Dog Moirax / Land Speeder / Venerable Dreadnought，均被 BSData 交叉校验佐证）。
  2. weapon_patches：库仍是错值的少数武器单元格。2026-07-12 经 BSData 交叉裁决的 2 格
     （Grot Mega-Tank 双管格罗炮 AP 0→-1、Captain Titus 爆弹手枪 BS 3→2，均属库沿用了
     通用武器 profile 的错值，Faction Pack 与 BSData 双源佐证）。
  3. new_units：11 版新增、Wahapedia 尚无的单位（3 个兽人：Bigboss/Bannernob/
     Big Mek Dakkarig）。纯插入，不动既有行。

**防误覆盖守卫**：每条 stat_patch 带落账时的库现值 `from`。apply 前校验库现值==from
才改；已等于 to 幂等跳过；既非 from 也非 to（说明库被上游改过）→ 跳过并告警，绝不盲覆盖。
这样将来 Wahapedia 若自己补了这些值，本层自动让路而非制造冲突。

与 mfm_apply 同理：build 重建整库会清掉本层，须在 build 之后重跑（已挂进
update.restore_authority_layers）。只改 models/weapons/units 结构表，不动检索层——
get_datasheet 直读库，无需重建 FAISS。
"""
from __future__ import annotations

import json
import sqlite3
from pathlib import Path
from typing import Dict, List

# 只允许补这些属性字段（防止 field 名拼进 SQL 造成注入/写错列）
_STAT_FIELDS = {"m", "t", "sv", "w", "ld", "oc"}
# 武器补丁允许的字段（weapons 表列白名单，同样防 SQL 注入/写错列）
_WEAPON_FIELDS = {"range", "a", "bs_ws", "s", "ap", "d"}


def _guard_norm(v) -> str:
    """守卫用归一化：只去引号/寸号/空白，**保留 + 和 -**。

    关键：不能沿用 datasheet._norm_stat（它会剥掉 '+'），否则 '20+"'(from) 与
    '20"'(to) 都归一成 '20' 而无法区分，飞机移动补丁的 from/to 守卫会失效。
    """
    if v is None:
        return ""
    s = str(v).strip().lower()
    for j in ('"', "”", "“", "″", "′", "'", "寸", "吋", " "):
        s = s.replace(j, "")
    return s


def load_patches(path) -> dict:
    return json.loads(Path(path).read_text(encoding="utf-8"))


def _apply_stat_patches(conn, patches: List[dict], report: Dict) -> None:
    for p in patches:
        field = p.get("field")
        uid = p.get("unit_id")
        if field not in _STAT_FIELDS or not uid:
            if p.get("strict"):
                raise ValueError(f"Invalid strict stat patch: {_slim(p)}")
            report["stat_invalid"].append(p)
            continue
        rows = conn.execute(
            f"SELECT rowid, {field} FROM models WHERE unit_id = ?", (uid,)).fetchall()
        if p.get("strict"):
            identity = conn.execute(
                "SELECT faction_id, name_en FROM units WHERE id = ?", (uid,)).fetchone()
            # Partial corpora can omit a unit. A present unit must match the
            # reviewed identity and have exactly one profile.
            if (identity is not None or rows) and (
                identity != (p["faction"], p["unit"]) or len(rows) != 1
            ):
                raise ValueError(f"Strict stat patch identity/profile mismatch: {uid}")
        if len(rows) != 1:
            # 单位不存在或多 model（本层只补单 model 单位）——不猜，记下来
            report["stat_skipped"].append(
                {**_slim(p), "reason": f"{len(rows)} model rows"})
            continue
        rowid, cur = rows[0]
        if p.get("strict"):
            gc, gf, gt = cur, p["from"], p["to"]
        else:
            gc, gf, gt = _guard_norm(cur), _guard_norm(p.get("from")), _guard_norm(p.get("to"))
        if gc == gt:
            report["stat_already"] += 1            # 幂等：已是目标值
            continue
        if gc != gf:
            if p.get("strict"):
                raise ValueError(f"Strict stat patch from-guard mismatch: {uid}.{field} "
                                 f"expected {p['from']!r} or {p['to']!r}, got {cur!r}")
            # 库现值既非 from 也非 to：上游动过，让路不盲覆盖
            report["stat_mismatch"].append(
                {**_slim(p), "db_now": cur})
            continue
        conn.execute(
            f"UPDATE models SET {field} = ? WHERE rowid = ?", (p["to"], rowid))
        report["stat_applied"] += 1
        change = {**_slim(p), "from": cur, "to": p["to"]}
        if p.get("strict"):
            change.update(unit_id=uid, source=p["src"], source_sha256=p["source_sha256"])
        report["stat_changes"].append(change)


def _apply_weapon_patches(conn, patches: List[dict], report: Dict, superseding) -> None:
    """武器级真漂移补丁（weapons 表）。与 stat 补丁同守卫：库现值==from 才改，
    已是 to 幂等跳过，既非 from 也非 to 则跳过告警；按 unit_id+name_en 精确定位，
    非唯一一行则不猜、记 skipped（同一单位同名武器多 profile 时须先在 patch 里消歧）。"""
    for p in patches:
        field = p.get("field")
        uid = p.get("unit_id")
        wname = p.get("weapon")
        if field not in _WEAPON_FIELDS or not uid or not wname:
            report["weapon_invalid"].append(p)
            continue
        rows = conn.execute(
            f"SELECT rowid, id, {field} FROM weapons "
            "WHERE unit_id = ? AND name_en = ? COLLATE NOCASE", (uid, wname)).fetchall()
        if len(rows) != 1:
            report["weapon_skipped"].append(
                {**_slim(p), "weapon": wname, "reason": f"{len(rows)} weapon rows"})
            continue
        rowid, weapon_id, cur = rows[0]
        newer = superseding.get(("weapons", weapon_id, field), {})
        if p.get("to") in newer and cur == newer[p["to"]]:
            report["weapon_superseded"] += 1
            continue
        gc, gf, gt = _guard_norm(cur), _guard_norm(p.get("from")), _guard_norm(p.get("to"))
        if gc == gt:
            report["weapon_already"] += 1
            continue
        if gc != gf:
            report["weapon_mismatch"].append({**_slim(p), "weapon": wname, "db_now": cur})
            continue
        conn.execute(
            f"UPDATE weapons SET {field} = ? WHERE rowid = ?", (p["to"], rowid))
        report["weapon_applied"] += 1
        report["weapon_changes"].append(
            {**_slim(p), "weapon": wname, "from": cur, "to": p["to"]})


def _slim(p: dict) -> dict:
    return {"unit": p.get("unit"), "faction": p.get("faction"), "field": p.get("field")}


def _apply_keyword_patches(conn, patches: List[dict], report: Dict) -> None:
    """关键词级真漂移补丁（units.keywords_json，P7-PR5；P7-PR8 扩 add_faction）。

    首例：FP World Eaters p7 Heldrake「Keywords: Remove 'AIRCRAFT'」——11 版取消
    飞行器模式后个别兵牌的关键词漂移，S4 的 25 飞机移动补丁没覆盖关键词面。
    守卫：①单位不存在→跳过告警；②remove 列表里的词库内已不存在→幂等；
    ③keywords 主列表只删不加（新增关键词属重印整表体裁，走 new_units/上游滚更，
    不在本层）。大小写不敏感匹配、保留库内原大小写与顺序。

    P7-PR8 追加 `add_faction`：faction_keywords 补缺（全库 1715 单位仅 4 张 DG
    兵牌为空 []，FP 明印 Faction Keywords 且 profile.py 把 faction_keywords 并进
    raw_keywords——空缺会让 DSL 关键词条件静默漏匹配）。只增不删、已含目标词幂等，
    绝不覆盖既有列表。
    """
    for p in patches:
        uid = p.get("unit_id")
        removes = p.get("remove") or []
        add_faction = p.get("add_faction") or []
        if (not uid or not isinstance(removes, list)
                or not isinstance(add_faction, list)
                or not (removes or add_faction)):
            report["kw_invalid"].append(_slim(p))
            continue
        row = conn.execute(
            "SELECT keywords_json FROM units WHERE id = ?", (uid,)).fetchone()
        if row is None:
            report["kw_skipped"].append({**_slim(p), "reason": "单位不存在"})
            continue
        data = json.loads(row[0] or "{}")
        changed = {}
        kws = data.get("keywords", [])
        drop = {r.casefold() for r in removes}
        kept = [k for k in kws if k.casefold() not in drop]
        if len(kept) != len(kws):
            data["keywords"] = kept
            changed["removed"] = [k for k in kws if k.casefold() in drop]
        fks = data.get("faction_keywords", [])
        have = {k.casefold() for k in fks}
        missing = [t for t in add_faction if t.casefold() not in have]
        if missing:
            data["faction_keywords"] = fks + missing
            changed["added_faction"] = missing
        if not changed:
            report["kw_already"] += 1               # 幂等：删的已不在 / 加的已在
            continue
        conn.execute(
            "UPDATE units SET keywords_json = ? WHERE id = ?",
            (json.dumps(data, ensure_ascii=False), uid))
        report["kw_applied"] += 1
        report["kw_changes"].append({**_slim(p), **changed})


def _insert_new_units(conn, units: List[dict], report: Dict) -> None:
    for u in units:
        fac, name = u.get("faction"), u.get("name")
        exists = conn.execute(
            "SELECT id FROM units WHERE faction_id = ? AND name_en = ? COLLATE NOCASE",
            (fac, name)).fetchone()
        if exists:
            report["units_exist"].append(f"{fac}:{name}")
            continue
        uid = u["unit_id"]
        # 存在性判据是 `(faction_id, name_en)`，写入却是固定 `unit_id` 的
        # INSERT OR REPLACE——两者不对称（审查 R2-L3）。上游哪天用同一个 id 建了
        # **不同名字**的单位，上面那个判据认不出（名字不同 ⇒ 判成"不存在"），
        # 这里的 REPLACE 就会把那行的 name_zh / points_json 一起抹成 NULL。
        # 所以落库前按 id 再查一次：被别的名字占着就跳过并报告，不硬写。
        occupied = conn.execute(
            "SELECT name_en FROM units WHERE id = ?", (uid,)).fetchone()
        if occupied and (occupied[0] or "").casefold() != (name or "").casefold():
            report["units_id_conflict"].append(
                f"{uid}: 已被 {occupied[0]!r} 占用，本次要插的是 {name!r}——已跳过"
                f"（硬写会 REPLACE 掉它的 name_zh/points_json）")
            continue
        kw_json = json.dumps(
            {"keywords": u.get("keywords", []),
             "faction_keywords": u.get("faction_keywords", [])},
            ensure_ascii=False)
        # datasheets（保真骨架行）
        conn.execute(
            """INSERT OR REPLACE INTO datasheets
               (id, name, faction_id, source_id, legend, role, loadout,
                transport, virtual, leader_head, leader_footer,
                damaged_w, damaged_description, link)
               VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?)""",
            (uid, name, fac, u.get("src"), None, None, None,
             None, None, None, None, None, None, None))
        # units（语义视图，标 version=11e-fp 便于溯源/回归）
        conn.execute(
            """INSERT OR REPLACE INTO units
               (id, faction_id, name_en, name_zh, points_json, keywords_json, version)
               VALUES (?, ?, ?, NULL, NULL, ?, ?)""",
            (uid, fac, name, kw_json, u.get("version", "11e-fp")))
        for m in u.get("models", []):
            conn.execute(
                """INSERT INTO models (unit_id, name, m, t, sv, invuln, w, ld, oc, base)
                   VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, NULL)""",
                (uid, m.get("name", name), m.get("m"), m.get("t"), m.get("sv"),
                 m.get("invuln") or None, m.get("w"), m.get("ld"), m.get("oc")))
        for i, w in enumerate(u.get("weapons", []), 1):
            conn.execute(
                """INSERT OR REPLACE INTO weapons
                   (id, unit_id, name_en, range, a, bs_ws, s, ap, d, keywords_json)
                   VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
                (f"{uid}_w{i}", uid, w.get("name"), w.get("range"), w.get("a"),
                 w.get("bs_ws"), w.get("s"), w.get("ap"), w.get("d"),
                 json.dumps(w.get("keywords", []), ensure_ascii=False)
                 if w.get("keywords") else None))
        report["units_inserted"].append(f"{fac}:{name}")


def apply_fp_errata(db_path, patches: dict, *, connection=None, superseding=None,
                    historical_snapshot=None) -> Dict:
    """Apply errata and historical prices within a caller-owned or local transaction."""
    report = {
        "stat_applied": 0, "stat_already": 0,
        "stat_changes": [], "stat_mismatch": [], "stat_skipped": [], "stat_invalid": [],
        "weapon_applied": 0, "weapon_already": 0, "weapon_superseded": 0,
        "weapon_changes": [], "weapon_mismatch": [], "weapon_skipped": [],
        "weapon_invalid": [],
        "kw_applied": 0, "kw_already": 0,
        "kw_changes": [], "kw_skipped": [], "kw_invalid": [],
        "units_inserted": [], "units_exist": [], "units_id_conflict": [],
    }
    conn = connection if connection is not None else sqlite3.connect(str(db_path))
    try:
        if connection is None:
            conn.execute("BEGIN IMMEDIATE")
        _apply_stat_patches(conn, patches.get("stat_patches", []), report)
        _apply_weapon_patches(conn, patches.get("weapon_patches", []), report, superseding or {})
        _apply_keyword_patches(conn, patches.get("keyword_patches", []), report)
        _insert_new_units(conn, patches.get("new_units", []), report)
        if patches.get("restore_historical_prices"):
            from db_compile.mfm_history import apply_historical_prices
            report["historical_prices"] = apply_historical_prices(conn, historical_snapshot)
        if connection is None:
            conn.commit()
    finally:
        if connection is None:
            conn.close()
    return report


def historical_price_warnings(report: dict) -> List[str]:
    history = report.get("historical_prices", {})
    warnings = []
    if history.get("status") == "unavailable":
        warnings.append(f"Historical MFM snapshot unavailable: {history['snapshot']}")
    if history.get("membership_blocked"):
        warnings.append("Historical prices left untouched without explicit mfm.current=false: "
                        + ", ".join(history["membership_blocked"]))
    return warnings


def apply_from_file(db_path, patches_path, **kwargs) -> Dict:
    return apply_fp_errata(db_path, load_patches(patches_path), **kwargs)
