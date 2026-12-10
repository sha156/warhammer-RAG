"""calc_points：从 wh40k.sqlite 查点数（spec agent/tools.py 的 calc_points 工具）。

points_json 现已导入（Wahapedia 档位 + 官方 MFM 覆写），仅极少数单位在源表中无点数。
返回值取「基准档最小 cost」（与 datasheet._parse_points 同语义），**不取顶层 points**——
顶层对未被 MFM 覆写的单位是「各档 cost 累加和」的错误语义，会给出虚高点数。
无点数记录时诚实返回缺失原因，不编造。
"""
from __future__ import annotations

import json
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import List, Optional

from db_compile.tool_provenance import canonical_points_source
from db_compile.lifecycle import Decision, Lifecycle, read_only

MISSING_COST_NOTE = "该单位在 Wahapedia 点数表中无记录，无法计算点数"
UNKNOWN_UNIT_NOTE = "未找到该 unit id"


def _min_points(points_json: Optional[str], *, historical: bool = False) -> Optional[int]:
    """取基准档最小 cost（与 datasheet._parse_points 一致）；无 items 时回退顶层 points。"""
    try:
        data = json.loads(points_json)
    except (json.JSONDecodeError, TypeError):
        return None
    if not isinstance(data, dict):
        return None
    if not historical and (data.get("mfm") or {}).get("current") is False:
        return None
    items = data.get("items") or []
    from db_compile.point_tiers import minimum_unit_cost
    official_min = minimum_unit_cost(items) if data.get("mfm") else None
    if data.get("mfm"):
        return official_min
    costs = [it.get("cost") for it in items if isinstance(it.get("cost"), int)]
    if costs:
        return min(costs)
    top = data.get("points")
    return top if isinstance(top, int) else None


@dataclass(frozen=True)
class UnitPoints:
    unit_id: str
    name_en: Optional[str]
    points: Optional[int]
    note: Optional[str]
    points_source: Optional[dict] = None
    lifecycle: Optional[Decision] = None
    historical_points: Optional[int] = None
    historical_points_source: Optional[dict] = None


def calc_points(db_path: Path, unit_ids: List[str], *,
                include_historical: bool = False) -> List[UnitPoints]:
    conn = read_only(db_path)
    try:
        cur = conn.cursor()
        policy = Lifecycle(conn)
        out: List[UnitPoints] = []
        for uid in unit_ids:
            cur.execute(
                "SELECT name_en, points_json FROM units WHERE id = ?", (uid,))
            row = cur.fetchone()
            if row is None:
                out.append(UnitPoints(uid, None, None, UNKNOWN_UNIT_NOTE))
                continue
            name_en, points_json = row
            decision = policy.unit_decision(conn, uid)
            if decision:
                prior = _min_points(points_json, historical=True) if include_historical and points_json else None
                provenance = None
                if include_historical:
                    provenance = {**(canonical_points_source(points_json, prior) or {}),
                                  "status": "historical", "lifecycle": asdict(decision)}
                out.append(UnitPoints(uid, name_en, None,
                                      "该单位已归档，点数不计入现行总分",
                                      lifecycle=decision, historical_points=prior,
                                      historical_points_source=provenance))
                continue
            pts = _min_points(points_json) if points_json is not None else None
            source = canonical_points_source(points_json, pts)
            if pts is None:
                retired = source and source["status"] == "historical"
                note = "该单位未匹配到最新官方 MFM；历史点数不作为当前点数" if retired else MISSING_COST_NOTE
                prior = _min_points(points_json, historical=True) if retired and include_historical else None
                out.append(UnitPoints(uid, name_en, None, note, source,
                                      historical_points=prior,
                                      historical_points_source=source if prior is not None else None))
            else:
                out.append(UnitPoints(uid, name_en, pts, None, source))
        return out
    finally:
        conn.close()
