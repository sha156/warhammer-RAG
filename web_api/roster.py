"""web_api/roster.py — 军表实验室后端（BUILD-PLAN Stage 4 / P6-PR3）。

图鉴 canonical id 搭军表 → engines/roster 验表（实时，零 LLM）/ 点评（蒙特卡洛）。
RosterIn（camelCase）→ 引擎 Roster → 报告 → *Out 镜像（契约真源 web/src/lib/roster.ts）。
分队目录/强化清单从 enhancements 表派生（PR1a）；武器池复用模拟器装配层。
"""
from __future__ import annotations

import sqlite3
from collections import OrderedDict
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

from db_compile.lifecycle import Lifecycle, MATCHED_PLAY
from web_api.contract import (CritiqueReportOut, RosterIn, TargetScoreOut,
                              UnitAssessmentOut, ValidationIssueOut,
                              ValidationReportOut)
from web_api.simulate import LOADOUT_ITEMS_MAX, WEAPON_COUNT_MAX


def _to_loadout(raw: List[List[Any]]) -> Tuple[Tuple[str, int], ...]:
    """[[武器名,数量],...] → ((str,int),...)；非法项整体丢弃（不猜半份装配）。

    同名武器合并求和（防客户端追加而非替换 loadout 行 → 引擎按 flat list 迭代双计伤害）。
    数量/行数超上限同样整体丢弃——点评的蒙特卡洛数组宽度随武器数扩张，无上限即 DoS 面
    （上限常量与模拟器边界共用，见 web_api/simulate.py）。
    """
    if raw and len(raw) > LOADOUT_ITEMS_MAX:
        return ()
    merged: "OrderedDict[str, int]" = OrderedDict()
    for item in raw or []:
        if not (isinstance(item, (list, tuple)) and len(item) == 2):
            return ()
        name, cnt = item
        try:
            c = int(cnt)
        except (TypeError, ValueError, OverflowError):
            return ()
        if not isinstance(name, str) or not name.strip() or c <= 0 or c > WEAPON_COUNT_MAX:
            return ()
        key = name.strip()
        merged[key] = merged.get(key, 0) + c
    if any(c > WEAPON_COUNT_MAX for c in merged.values()):
        return ()
    return tuple(merged.items())


def _to_engine_roster(req: RosterIn):
    """RosterIn → engines.roster.Roster。"""
    from engines.roster import Roster, RosterUnit
    units = tuple(
        RosterUnit(
            canonical_id=u.canonical_id, name_en=u.name_en, models=u.models,
            is_warlord=u.is_warlord, enhancement=u.enhancement,
            loadout=_to_loadout(u.loadout))
        for u in req.units)
    return Roster(faction_id=req.faction_id, detachment_id=req.detachment_id,
                  size=req.size, units=units)


def validate_roster(db_path: Path, req: RosterIn) -> ValidationReportOut:
    from engines.roster import validate
    rep = validate(db_path, _to_engine_roster(req))
    return ValidationReportOut(
        total_points=rep.total_points, limit=rep.limit, legal=rep.legal,
        issues=[ValidationIssueOut(code=i.code, severity=i.severity,
                                   message=i.message, anchor=i.anchor,
                                   surfaced_only=i.surfaced_only)
                for i in rep.issues])


def critique_roster(db_path: Path, req: RosterIn, n: int = 1000) -> CritiqueReportOut:
    from engines.roster import critique
    roster = _to_engine_roster(req)
    rep = critique(db_path, roster, n=n)
    # 归因修正（gnhf 审查模块 3 F5）：入参 loadout 非空但被 _to_loadout 整体丢弃
    # （非法项/超上限）时，引擎只见到空 loadout、note 会说「未指定」——用户明明填了，
    # 归因被带偏。此处按输入侧事实改写文案（引擎契约不动）。
    discarded = [bool(u_in.loadout) and not u_eng.loadout
                 for u_in, u_eng in zip(req.units, roster.units)]
    return CritiqueReportOut(
        total_points=rep.total_points,
        assessments=[
            UnitAssessmentOut(
                canonical_id=a.canonical_id, name_en=a.name_en, points=a.points,
                assessed=a.assessed, phase=a.phase,
                note=("loadout 含非法项或超出上限，已整体丢弃（不猜半份装配）→ 未评估，"
                      "请修正装配后重试"
                      if (not a.assessed and i < len(discarded) and discarded[i])
                      else a.note),
                scores=[TargetScoreOut(key=s.key, label=s.label,
                                       expected_damage=s.expected_damage,
                                       damage_per_100=s.damage_per_100)
                        for s in a.scores])
            for i, a in enumerate(rep.assessments)],
        summary=list(rep.summary), not_modeled=list(rep.not_modeled))


def list_detachments(db_path: Path, faction_id: str, *,
                     game_mode: str = MATCHED_PLAY) -> List[Dict[str, Any]]:
    """Current detachment containers for the faction and game mode."""
    conn = sqlite3.connect(str(db_path))
    try:
        rows = Lifecycle(conn, game_mode).detachment_catalogue(conn, faction_id=faction_id)
    finally:
        conn.close()
    return [{"id": did, "name": name} for _, did, name in rows]


def list_enhancements(db_path: Path, detachment_id: str, *, game_mode: str = MATCHED_PLAY,
                      faction_id: Optional[str] = None) -> List[Dict[str, Any]]:
    """某分队合法强化清单（强化下拉用）：[{id,name,cost}]，按点数排序。"""
    from db_compile.enhancements import list_for_detachment
    return list_for_detachment(db_path, detachment_id, game_mode=game_mode, faction_id=faction_id)


def unit_weapon_pool(db_path: Path, unit_id: str) -> Optional[List[str]]:
    """单位武器选项池（英文权威名，装配面板用）；单位不存在返回 None。"""
    from engines.simulator.profile import load_unit_header, load_weapon_pool
    if load_unit_header(db_path, unit_id) is None:
        return None
    return [w.name_en for w in load_weapon_pool(db_path, unit_id)]
