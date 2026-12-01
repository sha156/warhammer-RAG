"""Replay the F3 review of Chinese names and alias rows."""
from __future__ import annotations

import json
import sqlite3
from contextlib import closing
from pathlib import Path

from db_compile.retired_aliases import SOURCE_PREFIX

_PROJECTION = Path(__file__).with_name("f3_reviewed_zh_projection.json")


def _unit_drift(unit, entry):
    if unit is None:
        return "missing_unit"
    name_en, faction, name_zh = unit
    if (name_en, faction) != (entry["name_en"], entry["faction_id"]):
        return "identity"
    if name_zh not in (entry["active_name_zh"], entry["candidate_name_zh"],
                       entry.get("projected_name_zh", entry["active_name_zh"])):
        return "name_zh"
    return None


def apply_reviewed_zh_projection(db_path: Path) -> dict:
    """Change compatible reviewed rows and report drift without retargeting aliases."""
    projection = json.loads(_PROJECTION.read_text(encoding="utf-8"))
    names = projection["names"]
    uri = Path(db_path).resolve().as_uri() + "?mode=rw"
    with closing(sqlite3.connect(uri, uri=True)) as conn, conn:
        conn.execute("BEGIN IMMEDIATE")
        units = {uid: (en, faction, zh) for uid, en, faction, zh in conn.execute(
            "SELECT id, name_en, faction_id, name_zh FROM units")}
        guards = projection["alias_targets"] | names
        reasons = {uid: _unit_drift(units.get(uid), entry) for uid, entry in guards.items()}
        existing = {(alias, lang, source): uid for alias, uid, lang, source in conn.execute(
            "SELECT alias, canonical_id, lang, source FROM aliases")}

        drift = []
        name_changes = inserted = deleted = 0
        for uid, entry in names.items():
            if reason := reasons[uid]:
                drift.append({"id": uid, "kind": "name", "reason": reason})
            elif units[uid][2] != entry["projected_name_zh"]:
                conn.execute("UPDATE units SET name_zh = ? WHERE id = ?",
                             (entry["projected_name_zh"], uid))
                name_changes += 1

        for entry in projection["aliases"]:
            row = entry["active"] or entry["candidate"]
            alias, uid, lang, source = (row[k] for k in ("alias", "canonical_id", "lang", "source"))
            if source.startswith(SOURCE_PREFIX):
                raise ValueError(f"F12 alias in F3 projection: {alias!r} ({uid})")
            current_uid = existing.get((alias, lang, source))
            reason = reasons[uid]
            if reason is None and current_uid not in (None, uid):
                reason = "alias_key"
            if reason:
                drift.append({"id": uid, "kind": "alias", "alias": alias, "reason": reason})
            elif entry["keep"] and current_uid is None:
                conn.execute("INSERT INTO aliases (alias, canonical_id, lang, source) VALUES (?,?,?,?)",
                             (alias, uid, lang, source))
                inserted += 1
            elif not entry["keep"] and current_uid == uid:
                conn.execute("DELETE FROM aliases WHERE alias = ? AND canonical_id = ? "
                             "AND lang = ? AND source = ?", (alias, uid, lang, source))
                deleted += 1

    return {"decisions_sha256": projection["decisions_sha256"], "name_changes": name_changes,
            "inserted": inserted, "deleted": deleted, "drift_count": len(drift), "drift": drift}
