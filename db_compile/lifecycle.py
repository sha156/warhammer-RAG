"""Reviewed lifecycle decisions read from an optional, game-mode scoped ledger."""
from __future__ import annotations

import sqlite3
from contextlib import closing
from dataclasses import astuple, dataclass
from pathlib import Path

MATCHED_PLAY = "matched_play"
BOARDING_ACTIONS = "boarding_actions"

CATALOGUE_DDL = """
CREATE TABLE IF NOT EXISTS detachment_catalogue (
    faction_id TEXT NOT NULL,
    game_mode TEXT NOT NULL CHECK (game_mode IN ('matched_play', 'boarding_actions')),
    detachment_id TEXT NOT NULL CHECK (trim(detachment_id) <> ''),
    name TEXT NOT NULL CHECK (trim(name) <> '' AND name = trim(name)),
    PRIMARY KEY (faction_id, game_mode, detachment_id),
    UNIQUE (faction_id, game_mode, name COLLATE NOCASE)
)
"""

LIFECYCLE_DDL = """
CREATE TABLE IF NOT EXISTS entity_lifecycle (
    faction_id TEXT NOT NULL,
    game_mode TEXT NOT NULL CHECK (game_mode IN ('matched_play', 'boarding_actions')),
    entity_type TEXT NOT NULL CHECK (entity_type IN (
        'unit', 'detachment', 'detachment_rule', 'stratagem', 'enhancement'
    )),
    entity_id TEXT NOT NULL CHECK (trim(entity_id) <> ''),
    status TEXT NOT NULL CHECK (status IN ('retired', 'superseded')),
    source TEXT NOT NULL CHECK (trim(source) <> ''),
    revision TEXT NOT NULL CHECK (trim(revision) <> ''),
    reason TEXT NOT NULL CHECK (trim(reason) <> ''),
    successor_id TEXT CHECK (successor_id <> entity_id),
    PRIMARY KEY (faction_id, game_mode, entity_type, entity_id)
)
"""


@dataclass(frozen=True)
class Decision:
    faction_id: str
    game_mode: str
    entity_type: str
    entity_id: str
    status: str
    source: str
    revision: str
    reason: str
    successor_id: str | None


@dataclass(frozen=True)
class Detachment:
    faction_id: str
    game_mode: str
    detachment_id: str
    name: str


# Canonical tables keep their existing rows and primary keys.
ENTITY_TABLES = {
    "unit": ("units", "faction_id", None, None),
    "detachment_rule": ("detachments", "faction", "detachment_id", "detachment_name"),
    "stratagem": ("stratagems", "faction", None, "detachment"),
    "enhancement": ("enhancements", "faction_id", "detachment_id", "detachment_name"),
}


def _bound_identity(conn, policy, faction, kind, eid):
    if kind == "detachment":
        return policy.game_mode in policy.containers.get((faction, eid), {})
    if kind not in ENTITY_TABLES:
        return False
    table, owner, parent_id, parent_name = ENTITY_TABLES[kind]
    if not conn.execute("SELECT 1 FROM sqlite_master WHERE name=?", (table,)).fetchone():
        return False
    row = conn.execute(
        f"SELECT {parent_id or 'NULL'},{parent_name or 'NULL'} FROM {table} "
        f"WHERE id=? AND {owner}=?", (eid, faction),
    ).fetchone()
    return row is not None and policy.in_scope(faction, kind, eid, parent_id=row[0], parent_name=row[1])


def materialize_lifecycle(conn, *, detachments=(), decisions=()):
    """Materialize reviewed rows atomically on a staging connection.

    A caller can use its own outer transaction. Replaying an identical row is
    idempotent. A conflicting decision or identity mismatch aborts the batch.
    """
    conn.execute("SAVEPOINT lifecycle_batch")
    try:
        conn.execute(CATALOGUE_DDL)
        conn.execute(LIFECYCLE_DDL)
        for det in detachments:
            if not conn.execute("SELECT 1 FROM factions WHERE id=?", (det.faction_id,)).fetchone():
                raise ValueError(f"Unknown detachment faction: {det.faction_id}")
            conn.execute("INSERT INTO detachment_catalogue VALUES (?,?,?,?) "
                         "ON CONFLICT(faction_id,game_mode,detachment_id) DO NOTHING", astuple(det))
            row = conn.execute(
                "SELECT name FROM detachment_catalogue "
                "WHERE faction_id=? AND game_mode=? AND detachment_id=?", astuple(det)[:3],
            ).fetchone()
            if row[0] != det.name:
                raise ValueError(f"Conflicting detachment catalogue entry: {det.detachment_id}")
        policies = {}
        for decision in decisions:
            mode = decision.game_mode
            if mode not in policies:
                policies[mode] = Lifecycle(conn, mode)
            policy = policies[mode]
            identity = (decision.faction_id, decision.entity_type)
            if not _bound_identity(conn, policy, *identity, decision.entity_id):
                raise ValueError(f"Unbound lifecycle identity: {identity}/{decision.entity_id}")
            if decision.successor_id and not _bound_identity(conn, policy, *identity, decision.successor_id):
                raise ValueError(f"Unbound successor identity: {identity}/{decision.successor_id}")
            row = conn.execute(
                "SELECT status,source,revision,reason,successor_id FROM entity_lifecycle "
                "WHERE faction_id=? AND game_mode=? AND entity_type=? AND entity_id=?",
                astuple(decision)[:4],
            ).fetchone()
            if row is None:
                conn.execute("INSERT INTO entity_lifecycle VALUES (?,?,?,?,?,?,?,?,?)", astuple(decision))
            elif tuple(row) != astuple(decision)[4:]:
                raise ValueError(f"Conflicting lifecycle decision: {identity}/{decision.entity_id}")
    except BaseException:
        conn.execute("ROLLBACK TO lifecycle_batch")
        raise
    finally:
        conn.execute("RELEASE lifecycle_batch")


def read_only(db_path) -> sqlite3.Connection:
    return sqlite3.connect(Path(db_path).resolve().as_uri() + "?mode=ro", uri=True)


class Lifecycle:
    """A read snapshot of policy tables, with legacy fallback for unreviewed rows.

    Child IDs are exact. Enhancements and rules carry a stable container ID.
    Stratagems in the mirror only carry the container name, so bind that name
    within the owning faction and mode through the catalogue.
    """

    def __init__(self, conn: sqlite3.Connection, game_mode: str = MATCHED_PLAY):
        self.game_mode = game_mode
        tables = {row[0] for row in conn.execute(
            "SELECT name FROM sqlite_master WHERE type='table' "
            "AND name IN ('entity_lifecycle', 'detachment_catalogue')")}
        self.decisions = {}
        if "entity_lifecycle" in tables:
            for row in conn.execute(
                "SELECT faction_id,game_mode,entity_type,entity_id,status,source,"
                "revision,reason,successor_id FROM entity_lifecycle WHERE game_mode=?",
                (game_mode,),
            ):
                decision = Decision(*row)
                self.decisions[(decision.faction_id, decision.entity_type, decision.entity_id)] = decision
        self.containers = {}
        self.names = {}
        if "detachment_catalogue" in tables:
            for faction, mode, did, name in conn.execute(
                "SELECT faction_id,game_mode,detachment_id,name FROM detachment_catalogue"
            ):
                self.containers.setdefault((faction, did), {})[mode] = name
                self.names.setdefault((faction, name.strip().casefold()), {})[mode] = did

    def archived(self, faction, kind, entity_id, *, parent_id=None, parent_name=None):
        decision = self.decisions.get((faction, kind, entity_id))
        if decision is not None:
            return decision
        parent = parent_id
        if not parent and parent_name:
            parent = self.detachment_id_for_name(faction, parent_name)
        return self.decisions.get((faction, "detachment", parent))

    def detachment_id_for_name(self, faction, name):
        modes = self.names.get((faction, name.strip().casefold()), {})
        return modes.get(self.game_mode) if len(set(modes.values())) == 1 else None

    def current(self, faction, kind, entity_id, *, parent_id=None, parent_name=None):
        if self.archived(faction, kind, entity_id, parent_id=parent_id, parent_name=parent_name):
            return False
        return self.in_scope(faction, kind, entity_id, parent_id=parent_id, parent_name=parent_name)

    def in_scope(self, faction, kind, entity_id, *, parent_id=None, parent_name=None):
        if kind == "detachment":
            parent_id = entity_id or parent_id
        if parent_id:
            modes = self.containers.get((faction, parent_id))
        elif parent_name:
            modes = self.names.get((faction, parent_name.strip().casefold()))
            if modes and len(set(modes.values())) > 1:
                return False  # A name-only child cannot be bound across distinct IDs.
        else:
            modes = None
        return self.game_mode in modes if modes else (
            self.game_mode == MATCHED_PLAY or kind == "unit")

    def unit_decision(self, conn, unit_id):
        if not self.has_decisions("unit"):
            return None
        row = conn.execute("SELECT faction_id FROM units WHERE id=?", (unit_id,)).fetchone()
        return self.archived(row[0], "unit", unit_id) if row else None

    def has_decisions(self, entity_type):
        return any(kind == entity_type for _, kind, _ in self.decisions)

    def archived_unit_ids(self, conn):
        if not self.has_decisions("unit"):
            return set()
        return {uid for uid, faction in conn.execute("SELECT id,faction_id FROM units")
                if self.archived(faction, "unit", uid)}

    @classmethod
    def from_path(cls, db_path):
        if db_path is None or not Path(db_path).is_file():
            return None
        with closing(read_only(db_path)) as conn:
            return cls(conn)

    def detachment_catalogue(self, conn, *, faction_id=None, detachment_id=None,
                             include_unavailable=False):
        """Return (faction, container ID, name) rows, keeping the legacy catalogue."""
        rows = {
            (faction, did, modes.get(self.game_mode) or next(iter(modes.values())))
            for (faction, did), modes in self.containers.items()
            if (faction_id is None or faction_id == faction)
            and (detachment_id is None or detachment_id == did)
        }
        if self.game_mode == MATCHED_PLAY and conn.execute(
            "SELECT 1 FROM sqlite_master WHERE name='enhancements' AND type='table'"
        ).fetchone():
            columns = {r[1] for r in conn.execute("PRAGMA table_info(enhancements)")}
            if {"faction_id", "detachment_id"}.issubset(columns):
                name = "detachment_name" if "detachment_name" in columns else "NULL"
                where, args = [], []
                if faction_id is not None:
                    where.append("faction_id=?")
                    args.append(faction_id)
                if detachment_id is not None:
                    where.append("detachment_id=?")
                    args.append(detachment_id)
                suffix = " WHERE " + " AND ".join(where) if where else ""
                rows.update((faction, did, label) for faction, did, label in conn.execute(
                    f"SELECT DISTINCT faction_id,detachment_id,{name} FROM enhancements" + suffix,
                    args,
                ) if did and (faction, did) not in self.containers)
        return sorted(
            (row for row in rows if include_unavailable or self.current(row[0], "detachment", row[1])),
            key=lambda row: (row[2] or "", row[1], row[0] or ""),
        )
