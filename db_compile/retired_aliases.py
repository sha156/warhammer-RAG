"""Restore reviewed lookup spellings after source retirement."""
from __future__ import annotations

import json
import sqlite3
from contextlib import closing
from pathlib import Path

SOURCE_PREFIX = "retired_identity:"

# Bind each alias group to the reviewed canonical IDs, factions and English
# names. A group is restored only if every target still has that identity.
_TARGETS = {
    "000000402": ("Commander In Coldstar Battlesuit", "TAU"),
    "000000445": ("R’varna Battlesuit", "TAU"),
    "000000631": ("Phantom Titan", "AE"),
    "000000680": ("Leman Russ Commander", "AM"),
    "000002683": ("Vigilant Squad", "AoI"),
    "000003892": ("Rogal Dorn Commander", "AM"),
}
_ALIASES = {
    "XV107": ("000000445",),
    "XV107燃雨战斗服": ("000000445",),
    "冷星战斗服指挥官": ("000000402",),
    "幻影泰坦": ("000000631",),
    # 警戒者小队 is the live Chinese name of the Agents Vigilant Squad (a
    # blackforum alias row already points there). R8 triage wrote 000000589 for
    # it; mapping it to the Aeldari unit would make a live name ambiguous, so it
    # keeps its single identity.
    "警戒者小队": ("000002683",),
    # Only spellings the retired sources supplied belong here. 守护者小队 and
    # 掠夺者小队 were never alias rows (R8 triage namecheck) and are named only by
    # benchmark gold; GW's official Chinese uses 掠夺者小队 for Space Marine
    # Reivers, not Drukhari Reavers. Do not add answer-key spellings.
    "坦克指挥官": ("000000680", "000003892"),
}

_HISTORICAL_SPELLINGS = Path(__file__).with_name("f6_reviewed_historical_spellings.json")


def apply_retired_identity_projection(db_path: Path) -> dict:
    """Reconcile owned alias rows and clean the reviewed display-name fields."""
    uri = Path(db_path).resolve().as_uri() + "?mode=rw"
    with closing(sqlite3.connect(uri, uri=True)) as conn, conn:
        conn.execute("BEGIN IMMEDIATE")
        identities = {cid: (name, faction) for cid, name, faction in conn.execute(
            "SELECT id, name_en, faction_id FROM units")}
        valid = {cid for cid, identity in _TARGETS.items() if identities.get(cid) == identity}
        desired = set()
        unmatched = []
        for alias, ids in _ALIASES.items():
            if valid.issuperset(ids):
                desired.update((alias, cid, SOURCE_PREFIX + cid) for cid in ids)
            else:
                unmatched.append(alias)
        for row in json.loads(_HISTORICAL_SPELLINGS.read_text("utf-8"))["aliases"]:
            cid, alias = row["canonical_id"], row["alias"]
            if identities.get(cid) == (row["name_en"], row["faction_id"]):
                desired.add((alias, cid, SOURCE_PREFIX + cid))
            elif cid in identities:
                unmatched.append(alias)
        existing = set(conn.execute(
            "SELECT alias, canonical_id, source FROM aliases "
            "WHERE lang = 'zh' AND source GLOB ?", (SOURCE_PREFIX + "*",)))
        removed, added = sorted(existing - desired), sorted(desired - existing)
        conn.executemany("DELETE FROM aliases WHERE alias = ? AND canonical_id = ? "
                         "AND source = ? AND lang = 'zh'", removed)
        conn.executemany("INSERT INTO aliases (alias, canonical_id, source, lang) "
                         "VALUES (?, ?, ?, 'zh')", added)

        name_changes = detail_name_changes = 0
        if "000000631" in valid:
            values = ("幻影泰坦", "000000631", "幻影泰坦（疑似删除）")
            name_changes = conn.execute(
                "UPDATE units SET name_zh = ? WHERE id = ? AND name_zh = ?", values).rowcount
            if conn.execute("SELECT 1 FROM sqlite_master "
                            "WHERE type = 'table' AND name = 'unit_zh_detail'").fetchone():
                detail_name_changes = conn.execute(
                    "UPDATE unit_zh_detail SET name_zh = ? WHERE canonical_id = ? AND name_zh = ?",
                    values).rowcount
        return {"deleted": len(removed), "inserted": len(added), "name_changes": name_changes,
                "detail_name_changes": detail_name_changes, "unmatched": unmatched}
