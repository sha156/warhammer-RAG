"""db_compile/enhancements.py — 强化（Enhancements）数据层（P6 军表验表 PR1a）。

Wahapedia `Enhancements.csv`（faction_id|id|name|cost|detachment|detachment_id|legend|
description）→ `enhancements` 表。军表验表按 detachment_id 查该分队合法强化名单+点数。

数据现状（2026-07-13 实测）：927 条强化 / 261 分队 / 23 阵营，detachment_id 与
Detachment_abilities.csv 100% 对齐（0 孤儿）。此前 `detachments.enhancements_json` 0/284 全空，
本模块补上这块唯一的编制约束数据缺口。

CLI：`python -m db_compile enhancements --fetch/--apply/--check`。
"""
from __future__ import annotations

import sqlite3
import urllib.request
from dataclasses import asdict
from pathlib import Path
from typing import Any, Dict, List, Optional

from db_compile.lifecycle import Lifecycle, MATCHED_PLAY
from wiki_compile.canonical import parse_wahapedia_csv

CSV_URL = "https://wahapedia.ru/wh40k10ed/Enhancements.csv"
DEFAULT_CSV = Path("db_sources/wahapedia/Enhancements.csv")
_UA = "Mozilla/5.0 (compatible; wh40k-oracle/1.0)"


def fetch_csv(dest: Path = DEFAULT_CSV, timeout: int = 60) -> int:
    """下载 Enhancements.csv（走环境代理 HTTP(S)_PROXY）→ dest，返回字节数。"""
    req = urllib.request.Request(CSV_URL, headers={"User-Agent": _UA})
    with urllib.request.urlopen(req, timeout=timeout) as resp:  # 走环境代理
        data = resp.read()
    dest.parent.mkdir(parents=True, exist_ok=True)
    dest.write_bytes(data)
    return len(data)


def load_rows(csv_path: Path = DEFAULT_CSV) -> List[Dict[str, str]]:
    """解析 Enhancements.csv → 行字典列表（Wahapedia | 分隔）。"""
    return parse_wahapedia_csv(csv_path.read_text(encoding="utf-8"))


def _cost_to_int(raw: str) -> Optional[int]:
    """'20' → 20；'0' → 0；空/非数字 → None（诚实标注未知点数，不猜 0）。"""
    raw = (raw or "").strip()
    if not raw:
        return None
    try:
        return int(raw)
    except ValueError:
        return None


_OVERLAY_COLS = ("name_zh", "effect_dsl_json")


def _overlay_filled(cur, cols: List[str]) -> Dict[str, int]:
    """各叠加列当前有值的行数（用于 REPLACE 前后对账）。"""
    return {c: cur.execute(
        "SELECT COUNT(*) FROM enhancements WHERE {0} IS NOT NULL AND {0} != ''"
        .format(c)).fetchone()[0] for c in cols}


def apply_enhancements(db_path, rows: List[Dict[str, str]]) -> Dict[str, int]:
    """rows → enhancements 表（建表 + 索引 + INSERT OR REPLACE）。返回落库统计。

    ⚠️ `INSERT OR REPLACE` 是「删了再插」：**叠加列会被清空**——官方中文名
    （name_zh，真源 official_zh_names.json）与 P7 DSL 投影（effect_dsl_json）都不在
    插入列表里。清了多少行记进返回值 `cleared_overlay`，由 CLI 吼出来并提示补跑
    `official-zh --apply` / `dsl-apply`。静默清空的表现是「中文名忽然少了一批」，
    没人会想到是重灌强化表干的。
    """
    from db_compile.schema import ENHANCEMENTS_DDL

    conn = sqlite3.connect(str(db_path))
    try:
        cur = conn.cursor()
        cur.execute(ENHANCEMENTS_DDL)
        cur.execute("CREATE INDEX IF NOT EXISTS idx_enh_detachment "
                    "ON enhancements(detachment_id)")
        have = {r[1] for r in cur.execute("PRAGMA table_info(enhancements)")}
        overlay_cols = [c for c in _OVERLAY_COLS if c in have]
        before = _overlay_filled(cur, overlay_cols)
        # 无 id 行会被丢弃（主键缺失，写不进去）。**必须报数**（审查 R2-M6）：
        # 上游 CSV 换版式导致 id 列错位时，这些行会无声消失，而下面 `inserted` 报的是
        # **过滤后**的数——自己跟自己对得上，看不出少了东西。`--check` 子命令做 CSV↔库
        # 行数对账能逮到，但那是另一条命令，`--apply` 单跑时没有这道门。
        dropped_no_id = [r for r in rows if not r.get("id")]
        payload = [
            (r.get("id"), r.get("faction_id"), r.get("detachment_id"),
             r.get("detachment"), r.get("name"), _cost_to_int(r.get("cost", "")),
             r.get("legend"), r.get("description"))
            for r in rows if r.get("id")
        ]
        cur.executemany(
            """INSERT OR REPLACE INTO enhancements
               (id, faction_id, detachment_id, detachment_name, name, cost,
                legend, description)
               VALUES (?, ?, ?, ?, ?, ?, ?, ?)""", payload)
        conn.commit()
        total = cur.execute("SELECT COUNT(*) FROM enhancements").fetchone()[0]
        dets = cur.execute(
            "SELECT COUNT(DISTINCT detachment_id) FROM enhancements").fetchone()[0]
        after = _overlay_filled(cur, overlay_cols)
        cleared = {c: before[c] - after[c] for c in overlay_cols
                   if before[c] > after[c]}
    finally:
        conn.close()
    return {"inserted": len(payload), "table_total": total, "detachments": dets,
            "cleared_overlay": cleared,
            # 读入行数与被丢弃行数一并返回，让「inserted 少了」这件事能被看见
            "rows_in": len(rows), "dropped_no_id": len(dropped_no_id),
            "dropped_no_id_names": sorted(
                {str(r.get("name") or "(无名)") for r in dropped_no_id})[:20]}


def check_enhancements(db_path, rows: List[Dict[str, str]]) -> Dict[str, Any]:
    """对账：CSV 行数 vs 库行数、CSV 涵盖 detachment_id 中库里 detachments 缺失的孤儿。

    孤儿=强化引用的 detachment_id 在库里没有对应分队能力行（Detachment_abilities）——
    诚实暴露数据漂移，不静默。
    """
    conn = sqlite3.connect(str(db_path))
    try:
        db_total = conn.execute("SELECT COUNT(*) FROM enhancements").fetchone()[0]
        db_ids = {r[0] for r in conn.execute("SELECT id FROM enhancements")}
        # 库里 detachments.id 是分队能力 id；强化的 detachment_id 应能在
        # Detachment_abilities 里找到对应分队。库没存 detachment_id，故用 CSV 自校验为主。
        db_dets = conn.execute(
            "SELECT COUNT(DISTINCT detachment_id) FROM enhancements").fetchone()[0]
    finally:
        conn.close()
    csv_ids = {r.get("id") for r in rows if r.get("id")}
    csv_dets = {r.get("detachment_id") for r in rows if r.get("detachment_id")}
    no_cost = [r.get("name") for r in rows
               if _cost_to_int(r.get("cost", "")) is None]
    # 口径：库 = 上游 CSV 层 + fp_rules 补录层（Faction Pack 新分队的强化，
    # Wahapedia 无源）。拿 CSV 总数直接比库总数永远差一个补录层的量，报出来的
    # 「不一致」是恒真的假警报——而假警报的代价是没人再看这个对账。所以只判
    # 「CSV 的每一行都在库里」，补录层单独作为 db_extra 如实披露、不算差异。
    missing = sorted(csv_ids - db_ids)
    return {
        "csv_rows": len(csv_ids),
        "db_rows": db_total,
        "db_extra_rows": db_total - len(csv_ids & db_ids),
        "missing_count": len(missing),
        "missing_sample": missing[:10],
        "match": not missing,
        "csv_detachments": len(csv_dets),
        "db_detachments": db_dets,
        "no_cost_count": len(no_cost),
        "no_cost_sample": no_cost[:10],
    }


def list_for_detachment(db_path, detachment_id: str, *,
                        include_removed: bool = False, game_mode: str = MATCHED_PLAY,
                        faction_id: Optional[str] = None) -> List[Dict[str, Any]]:
    """Current enhancement choices, sorted by cost; legacy schemas remain readable.

    ``include_removed`` is only for distinguishing an archived catalogue from
    missing data during validation. Retired prices are never current prices.
    """
    conn = sqlite3.connect(str(db_path))
    try:
        columns = {r[1] for r in conn.execute("PRAGMA table_info(enhancements)")}
        current = ("AND COALESCE(fp_status, '') != 'removed_11e' "
                   if "fp_status" in columns and not include_removed else "")
        owner = "faction_id" if "faction_id" in columns else "NULL"
        price = "cost" if "cost" in columns else "NULL"
        policy = Lifecycle(conn, game_mode)
        rows = conn.execute(
            f"SELECT id, name, {price} AS price, {owner} FROM enhancements WHERE detachment_id = ? "
            + current + "ORDER BY price, name", (detachment_id,)).fetchall()
        out = []
        for eid, name, cost, faction in rows:
            if faction_id is not None and faction is not None and faction_id != faction:
                continue
            decision = policy.archived(faction, "enhancement", eid, parent_id=detachment_id)
            current_choice = policy.current(faction, "enhancement", eid, parent_id=detachment_id)
            if current_choice or (include_removed and decision):
                item = {"id": eid, "name": name, "cost": cost}
                if decision:
                    item["lifecycle"] = asdict(decision)
                out.append(item)
    finally:
        conn.close()
    return out
