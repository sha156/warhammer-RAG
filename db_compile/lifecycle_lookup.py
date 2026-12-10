"""Exact historical lookups over canonical rows retained by lifecycle policy."""
from dataclasses import asdict

from db_compile.entity_resolver import _sep_normalized
from db_compile.lifecycle import ENTITY_TABLES


def historical_candidates(conn, policy, query, *, by_id=False, normalized_units=False):
    """Find exact canonical identities, including current siblings for ambiguity."""
    if not policy.decisions:
        return []
    query = query.strip()
    name_key = _sep_normalized if normalized_units else str.casefold
    key = name_key(query)
    if not key:
        return []
    out = []

    def add(kind, faction, eid, names, row, **parent):
        if (eid == query if by_id else any(n and name_key(n) == key for n in names)):
            decision = policy.archived(faction, kind, eid, **parent)
            out.append({
                "entity_type": kind, "id": eid, "faction_id": faction,
                "record": row, "lifecycle": asdict(decision) if decision else None,
            })

    aliases = set()
    if not by_id and conn.execute("SELECT 1 FROM sqlite_master WHERE name='aliases'").fetchone():
        aliases = {uid for alias, uid in conn.execute("SELECT alias,canonical_id FROM aliases")
                   if name_key(alias) == key}

    for kind, (table, owner, parent_id, parent_name) in ENTITY_TABLES.items():
        if normalized_units and kind != "unit":
            continue
        if not policy.has_decisions(kind) and not (
                parent_name and policy.has_decisions("detachment")):
            continue
        if not conn.execute("SELECT 1 FROM sqlite_master WHERE name=?", (table,)).fetchone():
            continue
        cursor = conn.execute(f"SELECT * FROM {table}" + (" WHERE id=?" if by_id else ""),
                              (query,) if by_id else ())
        columns = [column[0] for column in cursor.description]
        for values in cursor:
            row = dict(zip(columns, values))
            eid = row["id"]
            names = [row.get("name_en"), row.get("name_zh"), row.get("name")]
            if kind == "unit" and eid in aliases:
                names.append(query)
            add(kind, row.get(owner), eid, names, row,
                parent_id=row.get(parent_id), parent_name=row.get(parent_name))

    if not normalized_units and policy.has_decisions("detachment"):
        for faction, did, name in policy.detachment_catalogue(conn, include_unavailable=True):
            add("detachment", faction, did, [name], {"id": did, "name_en": name})
    return out
