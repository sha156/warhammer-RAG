"""db_sources/wahapedia/*.csv → wh40k.sqlite（L3 核心表导入，蓝图 P2）。

支持全部 11 张 Wahapedia 导出 CSV（除 Wargear.csv 永 404 外，其余均可从官网获取）：
  Factions.csv + Datasheets.csv        → factions / datasheets / units (基本骨架)
  Datasheets_models.csv                → models (M/T/Sv/W/LD/OC 属性)
  Datasheets_models_cost.csv           → units.points_json (点数)
  Datasheets_wargear.csv              → weapons (武器数据，含 name+stats inline)
  Datasheets_abilities.csv             → abilities (单位→技能关联)
  Abilities.csv                        → abilities (通用技能主表)
  Stratagems.csv                       → stratagems
  Detachment_abilities.csv             → detachments
  Datasheets_keywords.csv              → units.keywords_json (关键词)
"""
from __future__ import annotations

import json
import os
import sqlite3
from collections import defaultdict
from dataclasses import dataclass, field
from pathlib import Path
from typing import Dict, List, Optional, Tuple

from wiki_compile.canonical import audit_wahapedia_csv, parse_wahapedia_csv

from db_compile.schema import ALL_DDL, ensure_columns
from db_compile.source_archive import preserve_archived_units
from db_compile.mfm_history import preserve_historical_prices

# Wahapedia 官方导出全集（spec 第四节「~20张关系表」的核心子集）。
# Wargear.csv 永 404——但 Datasheets_wargear.csv 已内联 name+stats，不影响武器导入。
EXPECTED_CSV = (
    "Factions.csv",
    "Datasheets.csv",
    "Datasheets_models.csv",
    "Datasheets_models_cost.csv",
    "Datasheets_wargear.csv",
    "Wargear.csv",
    "Datasheets_abilities.csv",
    "Abilities.csv",
    "Stratagems.csv",
    "Detachment_abilities.csv",
    "Datasheets_keywords.csv",
)

# Wargear.csv 已知永久 404，从警告列表排除
KNOWN_MISSING = {"Wargear.csv"}


@dataclass
class BuildReport:
    row_counts: Dict[str, int] = field(default_factory=dict)
    missing_csv: List[str] = field(default_factory=list)
    # 因缺 id 被跳过的行数（按表披露），如 {"factions": 2}——不静默丢
    skipped: Dict[str, int] = field(default_factory=dict)
    # 每个 CSV 的解析对账（文件名 → audit_wahapedia_csv 结果）。裸换行/格式漂移
    # 让解析行数与文件真实条目数对不上时，reconciled=False 必须吼出来——曾经
    # Stratagems.csv 一条裸换行就静默换来「多一条垃圾行、少一条真战略」。
    csv_audit: Dict[str, dict] = field(default_factory=dict)
    historical_prices: Dict = field(default_factory=dict)

    def unreconciled(self) -> Dict[str, dict]:
        return {k: v for k, v in self.csv_audit.items() if not v["reconciled"]}


def _read_csv(path: Path, report: Optional[BuildReport] = None) -> List[dict]:
    text = path.read_text(encoding="utf-8")
    if report is not None:
        report.csv_audit[path.name] = audit_wahapedia_csv(text)
    return parse_wahapedia_csv(text)


def _load_name_zh_by_id(terms_path: Optional[Path]) -> Dict[str, str]:
    """wiki/terms.json: canonical_id → name_zh（wiki_compile 已配对的中文名）。"""
    if terms_path is None or not terms_path.exists():
        return {}
    try:
        data = json.loads(terms_path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    if not isinstance(data, dict):
        return {}
    from corpus_policy import is_excluded_book
    return {p["canonical_id"]: p["zh"] for p in data.get("pairs", [])
            if isinstance(p, dict) and p.get("zh") and p.get("canonical_id")
            and not is_excluded_book(p.get("book", ""))}


def _insert_factions(cur, rows: List[dict]) -> Tuple[int, int]:
    """→ (写入行数, 缺 id 跳过行数)。缺 id 列/空 id 不崩、计数披露（防御风格同 _insert_abilities）。"""
    valid = [r for r in rows if r.get("id")]
    cur.executemany(
        "INSERT OR REPLACE INTO factions (id, name, link) VALUES (?, ?, ?)",
        [(r["id"], r.get("name", ""), r.get("link")) for r in valid])
    return len(valid), len(rows) - len(valid)


def _insert_datasheets(cur, rows: List[dict],
                       name_zh_by_id: Dict[str, str]) -> Tuple[int, int]:
    """→ (写入行数, 缺 id 跳过行数)。"""
    valid = [r for r in rows if r.get("id")]
    cur.executemany(
        """INSERT OR REPLACE INTO datasheets
           (id, name, faction_id, source_id, legend, role, loadout,
            transport, virtual, leader_head, leader_footer,
            damaged_w, damaged_description, link)
           VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?)""",
        [(r["id"], r.get("name", ""), r.get("faction_id"),
          r.get("source_id"), r.get("legend"), r.get("role"),
          r.get("loadout"), r.get("transport"), r.get("virtual"),
          r.get("leader_head"), r.get("leader_footer"),
          r.get("damaged_w"), r.get("damaged_description"),
          r.get("link"))
         for r in valid])
    # units 表同步
    cur.executemany(
        """INSERT OR REPLACE INTO units
           (id, faction_id, name_en, name_zh, points_json, keywords_json, version)
           VALUES (?, ?, ?, ?, NULL, NULL, NULL)""",
        [(r["id"], r.get("faction_id"), r.get("name", ""),
          name_zh_by_id.get(r["id"]))
         for r in valid])
    return len(valid), len(rows) - len(valid)


def _insert_models(cur, rows: List[dict]) -> int:
    cur.executemany(
        """INSERT OR REPLACE INTO models
           (unit_id, name, m, t, sv, invuln, w, ld, oc, base)
           VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
        [(r.get("datasheet_id"), r.get("name", ""),
          r.get("M"), r.get("T"), r.get("Sv"),
          r.get("inv_sv"), r.get("W"), r.get("Ld"), r.get("OC"),
          r.get("base_size"))
         for r in rows])
    return len(rows)


def _insert_points(cur, rows: List[dict]) -> int:
    """按 datasheet_id 分组累加点数，回写 units.points_json。

    用一个 datasheet 内所有模型/选项的 cost 之和作为总点数，
    同时保存明细用于验证。
    """
    groups: Dict[str, list] = defaultdict(list)
    for r in rows:
        ds_id = r.get("datasheet_id")
        if ds_id:
            groups[ds_id].append({
                "line": r.get("line"),
                "desc": r.get("description", ""),
                "cost": int(r.get("cost", 0)) if r.get("cost") else 0,
            })
    updated = 0
    for ds_id, items in groups.items():
        total = sum(item["cost"] for item in items)
        payload = json.dumps({"points": total, "items": items}, ensure_ascii=False)
        cur.execute(
            "UPDATE units SET points_json = ? WHERE id = ?",
            (payload, ds_id))
        if cur.rowcount > 0:
            updated += 1
    return updated


def _insert_weapons(cur, rows: List[dict]) -> int:
    """从 Datasheets_wargear.csv 导入武器数据。

    无单独 Wargear.csv 主表，武器名+属性已内联在此 CSV 中。
    武器 ID 用 {datasheet_id}_w{单位内序号}——不能用 CSV 的 line 列：大量行（如
    Chaos Lord 等 300 个 datasheet）line 为空，旧代码据此错误跳过 2007 行武器；
    且同一单位多把武器 line_in_wargear 常全为 1，单用任一列都会 id 冲突被折叠。
    """
    count = 0
    seq: dict = {}
    for r in rows:
        ds_id = r.get("datasheet_id")
        # 将 description 列（武器技能如 "anti-infantry 4+, devastating wounds"）
        # 序列化到 keywords_json
        kw = r.get("description", "").strip()
        name = r.get("name", "").strip()
        if not ds_id or not name:
            continue
        seq[ds_id] = seq.get(ds_id, 0) + 1
        weapon_id = f"{ds_id}_w{seq[ds_id]}"
        cur.execute(
            """INSERT OR REPLACE INTO weapons
               (id, unit_id, name_en, range, a, bs_ws, s, ap, d, keywords_json)
               VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
            (weapon_id, ds_id, name,
             r.get("range", ""), r.get("A", ""),
             r.get("BS_WS", ""), r.get("S", ""),
             r.get("AP", ""), r.get("D", ""),
             json.dumps([kw], ensure_ascii=False) if kw else None,
             ))
        count += 1
    return count


def _insert_abilities(cur, master_rows: List[dict],
                      link_rows: List[dict]) -> int:
    """导入技能：主表 Abilities.csv（全局技能）+ Datasheets_abilities.csv（单位链接）。

    Abilities.csv 中每条有一个唯一 id。Datasheets_abilities.csv 引用这个 id 并补充
    单位级上下文（scope/name/description）。两者合并到 abilities 表。
    """
    count = 0
    # 先把主表写入（owner_id=NULL）
    for r in master_rows:
        aid = r.get("id")
        if not aid:
            continue
        cur.execute(
            """INSERT OR REPLACE INTO abilities
               (id, name_en, text_zh, dsl_status)
               VALUES (?, ?, ?, 'not_modeled')""",
            (aid, r.get("name", ""), r.get("description", "")))
        count += 1

    # 再写单位链接（owner_id=datasheet_id，补充 scope、可能重载 name/description）。
    # 关键：链接行的主键必须每(单位,技能)对唯一，否则以 ability_id 为主键会被
    # INSERT OR REPLACE 折叠——一个技能被多个单位共享时只剩最后一个单位（7158 行→48 行，
    # 丢失约 3500 条单位→技能关联）。改用「单位内递增序号」做主键（同 weapons 的修法），
    # 并以 name 为准（不再要求 ability_id 非空，保住 3600+ 条无全局 id 的单位专属技能）。
    ab_seq: dict = {}
    for r in link_rows:
        ds_id = r.get("datasheet_id")
        name = (r.get("name") or "").strip()
        if not ds_id or not name:
            continue
        ab_seq[ds_id] = ab_seq.get(ds_id, 0) + 1
        row_id = f"{ds_id}_a{ab_seq[ds_id]}"
        scope = r.get("model", "")  # Core / Faction / Leader
        cur.execute(
            """INSERT OR REPLACE INTO abilities
               (id, owner_id, scope, name_en, text_zh, dsl_status)
               VALUES (?, ?, ?, ?, ?, 'not_modeled')""",
            (row_id, ds_id, scope, name, r.get("description", "")))
        count += 1
    return count


def _insert_stratagems(cur, rows: List[dict]) -> int:
    """Stratagems.csv → stratagems。

    type 是 CSV 原生的战略类别（"Eradication Cohort – Wargear Stratagem"），
    turn 是可用回合（"Your turn" / "Either player's turn"）——分队页按 type 分组、
    按 turn 标时机，旧实现两列都没存。
    """
    cur.executemany(
        """INSERT OR REPLACE INTO stratagems
           (id, faction, detachment, name_en, cp_cost, phase, text_zh,
            type, turn, dsl_status)
           VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, 'not_modeled')""",
        [(r.get("id"), r.get("faction_id"), r.get("detachment"),
          r.get("name"), r.get("cp_cost"), r.get("phase"),
          r.get("description"), r.get("type"), r.get("turn"))
         for r in rows if r.get("id")])
    return len(rows)


def _insert_detachments(cur, rows: List[dict]) -> int:
    """Detachment_abilities.csv → detachments。

    CSV 的 name 是**分队规则名**（Martial Mastery），detachment 才是玩家口中的
    **分队容器名**（Shield Host）——旧实现只存了规则名，容器名整列丢在门外，
    结果拿 enhancements.detachment_name 去撞 detachments.name_en 命中 0/323。
    也别想靠 id 邻接反推容器：分队能力 id 与容器 id 是两套独立编号（Pactbound
    Zealots 的容器 id 是 000000751，承载它的规则行 id 却是 000008362「Marks of
    Chaos」），邻接推出来的是别家的规则，渲染出去就是一条"自信的错误"。所以原样
    存 CSV 自带的 detachment / detachment_id 两列，不做任何推断。
    """
    cur.executemany(
        """INSERT OR REPLACE INTO detachments
           (id, faction, name_en, rule_text, detachment_name, detachment_id)
           VALUES (?, ?, ?, ?, ?, ?)""",
        [(r.get("id"), r.get("faction_id"),
          r.get("name"), r.get("description"),
          r.get("detachment"), r.get("detachment_id"))
         for r in rows if r.get("id")])
    return len(rows)


def _insert_enhancements(cur, rows: List[dict]) -> int:
    """Enhancements.csv → enhancements（P6 验表用；表由 ALL_DDL 建好，此处灌数据+索引）。"""
    from db_compile.enhancements import _cost_to_int
    cur.execute("CREATE INDEX IF NOT EXISTS idx_enh_detachment "
                "ON enhancements(detachment_id)")
    cur.executemany(
        """INSERT OR REPLACE INTO enhancements
           (id, faction_id, detachment_id, detachment_name, name, cost,
            legend, description)
           VALUES (?, ?, ?, ?, ?, ?, ?, ?)""",
        [(r.get("id"), r.get("faction_id"), r.get("detachment_id"),
          r.get("detachment"), r.get("name"), _cost_to_int(r.get("cost", "")),
          r.get("legend"), r.get("description"))
         for r in rows if r.get("id")])
    return len([r for r in rows if r.get("id")])


def _insert_keywords(cur, rows: List[dict]) -> int:
    """按 datasheet_id 分组，分别聚合 faction/non-faction keywords 到 JSON。

    Datasheets_keywords.csv 约 15877 行，对应约 1712 个 datasheet。
    """
    groups: Dict[str, Dict[str, list]] = defaultdict(
        lambda: {"keywords": [], "faction_keywords": []})
    for r in rows:
        ds_id = r.get("datasheet_id")
        kw = r.get("keyword", "").strip()
        if not ds_id or not kw:
            continue
        if r.get("is_faction_keyword", "").strip().lower() == "true":
            groups[ds_id]["faction_keywords"].append(kw)
        else:
            groups[ds_id]["keywords"].append(kw)

    updated = 0
    for ds_id, data in groups.items():
        payload = json.dumps(data, ensure_ascii=False)
        cur.execute(
            "UPDATE units SET keywords_json = ? WHERE id = ?",
            (payload, ds_id))
        if cur.rowcount > 0:
            updated += 1
    return updated


def build_database(csv_dir: Path, db_path: Path,
                    terms_path: Optional[Path] = None, *,
                    historical_mfm_snapshot: Optional[Path] = None,
                    prior_db_path: Optional[Path] = None) -> BuildReport:
    """建表并导入当前已有的 CSV。

    缺失的 CSV（Wargear.csv 除外）计入 missing_csv；已有数据的表如实导入行数；
    缺 id 被跳过的行计入 skipped 披露；每个 CSV 的解析对账进 csv_audit，
    `report.unreconciled()` 非空即「解析行数与文件真实条目数对不上」，须当故障处理。

    原子替换：先写 `<db>.tmp.sqlite`，全部导入成功 commit 后 os.replace 到 db_path；
    中途任何失败删临时文件、旧库保持原样（旧实现先 unlink 旧库，崩溃留残缺 db）。

    ``prior_db_path`` selects the read-only retained archive/MFM input when
    ``db_path`` is a private candidate. Omission keeps the existing destination
    as the prior, including first-build absence. An explicit prior must exist
    and must not be the scratch file this builder removes. The caller owns
    input hash validation and the outer authority/publication boundary.
    """
    csv_dir = Path(csv_dir)
    report = BuildReport(
        missing_csv=[name for name in EXPECTED_CSV
                     if name not in KNOWN_MISSING
                     and not (csv_dir / name).exists()])

    db_path = Path(db_path)
    tmp_path = db_path.with_suffix(".tmp.sqlite")
    prior_path = db_path if prior_db_path is None else Path(prior_db_path)
    if prior_db_path is not None:
        if prior_path.resolve() == tmp_path.resolve():
            raise ValueError("Explicit prior database must not be the build scratch file")
        if not prior_path.is_file():
            raise FileNotFoundError("Explicit prior database is missing: " + str(prior_path))
    db_path.parent.mkdir(parents=True, exist_ok=True)
    if tmp_path.exists():
        tmp_path.unlink()

    try:
        conn = sqlite3.connect(str(tmp_path))
        cur = None
        failed = True
        try:
            cur = conn.cursor()
            for ddl in ALL_DDL:
                cur.execute(ddl)
            # 新库由 ALL_DDL 自带全部列，这里是空跑；留着是因为它和 DDL 同源，
            # 将来再加列时只改 schema.LATE_COLUMNS 一处，新旧库都能覆盖
            ensure_columns(cur)

            name_zh_by_id = _load_name_zh_by_id(terms_path)

            # 1. Factions
            path = csv_dir / "Factions.csv"
            if path.exists():
                n, skipped = _insert_factions(cur, _read_csv(path, report))
                report.row_counts["factions"] = n
                if skipped:
                    report.skipped["factions"] = skipped

            # 2. Datasheets + Units
            path = csv_dir / "Datasheets.csv"
            if path.exists():
                n, skipped = _insert_datasheets(
                    cur, _read_csv(path, report), name_zh_by_id)
                report.row_counts["datasheets"] = n
                report.row_counts["units"] = n
                if skipped:
                    report.skipped["datasheets"] = skipped

            # 3. Models
            path = csv_dir / "Datasheets_models.csv"
            if path.exists():
                report.row_counts["models"] = _insert_models(
                    cur, _read_csv(path, report))

            # 4. Points (回写 units.points_json)
            path = csv_dir / "Datasheets_models_cost.csv"
            if path.exists():
                report.row_counts["points_updated"] = _insert_points(
                    cur, _read_csv(path, report))

            # 5. Weapons
            path = csv_dir / "Datasheets_wargear.csv"
            if path.exists():
                report.row_counts["weapons"] = _insert_weapons(
                    cur, _read_csv(path, report))

            # 6. Abilities (主表 + 单位链接)
            path_m = csv_dir / "Abilities.csv"
            path_l = csv_dir / "Datasheets_abilities.csv"
            if path_m.exists() or path_l.exists():
                master_rows = _read_csv(path_m, report) if path_m.exists() else []
                link_rows = _read_csv(path_l, report) if path_l.exists() else []
                n_total = _insert_abilities(cur, master_rows, link_rows)
                report.row_counts["abilities"] = n_total

            # 7. Stratagems
            path = csv_dir / "Stratagems.csv"
            if path.exists():
                report.row_counts["stratagems"] = _insert_stratagems(
                    cur, _read_csv(path, report))

            # 8. Detachments
            path = csv_dir / "Detachment_abilities.csv"
            if path.exists():
                report.row_counts["detachments"] = _insert_detachments(
                    cur, _read_csv(path, report))

            # 8b. Enhancements（P6 军表验表：按 detachment_id 查合法强化+点数）
            path = csv_dir / "Enhancements.csv"
            if path.exists():
                report.row_counts["enhancements"] = _insert_enhancements(
                    cur, _read_csv(path, report))

            # 9. Keywords (回写 units.keywords_json)
            path = csv_dir / "Datasheets_keywords.csv"
            if path.exists():
                report.row_counts["keywords_updated"] = _insert_keywords(
                    cur, _read_csv(path, report))

            report.historical_prices = preserve_historical_prices(
                prior_path, conn, historical_mfm_snapshot)
            # Deleted source cards may disappear from newer caches. Preserve their
            # verified archive without carrying old canonical tables into the rebuild.
            archived = preserve_archived_units(prior_path, conn)
            if archived:
                report.row_counts["source_archived_units"] = archived
            conn.commit()
            failed = False
        finally:
            # A live cursor can retain SQLite's file handle on Windows even after
            # connection.close(). Release both before replace/unlink, including
            # cursor creation failures, without masking the build's exception.
            close_error = None
            for resource in (cur, conn):
                if resource is None:
                    continue
                try:
                    resource.close()
                except BaseException as exc:
                    if close_error is None:
                        close_error = exc
            if close_error is not None and not failed:
                raise close_error
        # 全部成功才替换正式库（Windows 上 os.replace 同卷原子）
        os.replace(str(tmp_path), str(db_path))
    except BaseException:
        if tmp_path.exists():
            try:
                tmp_path.unlink()
            except OSError:
                pass  # 临时文件清理失败不掩盖原始异常
        raise
    return report
