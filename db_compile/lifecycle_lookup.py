"""Exact historical lookups over canonical rows retained by lifecycle policy."""
from dataclasses import asdict

from db_compile.lifecycle import ENTITY_TABLES


def historical_candidates(conn, policy, query, *, by_id=False):
    """Find exact canonical identities, including current siblings for ambiguity."""
    if not policy.decisions:
        return []
    key = query.strip().casefold()
    out = []

    def add(kind, faction, eid, names, row, **parent):
        if (eid == query.strip() if by_id else key in {n.casefold() for n in names if n}):
            decision = policy.archived(faction, kind, eid, **parent)
            out.append({
                "entity_type": kind, "id": eid, "faction_id": faction,
                "record": row, "lifecycle": asdict(decision) if decision else None,
            })

    aliases = set()
    if not by_id and conn.execute("SELECT 1 FROM sqlite_master WHERE name='aliases'").fetchone():
        aliases = {uid for alias, uid in conn.execute("SELECT alias,canonical_id FROM aliases")
                   if alias.casefold() == key}

    for kind, (table, owner, parent_id, parent_name) in ENTITY_TABLES.items():
        if not policy.has_decisions(kind) and not (
                parent_name and policy.has_decisions("detachment")):
            continue
        if not conn.execute("SELECT 1 FROM sqlite_master WHERE name=?", (table,)).fetchone():
            continue
        cursor = conn.execute(f"SELECT * FROM {table}" + (" WHERE id=?" if by_id else ""),
                              (query.strip(),) if by_id else ())
        columns = [column[0] for column in cursor.description]
        for values in cursor:
            row = dict(zip(columns, values))
            eid = row["id"]
            names = [row.get("name_en"), row.get("name_zh"), row.get("name")]
            if kind == "unit" and eid in aliases:
                names.append(query.strip())
            add(kind, row.get(owner), eid, names, row,
                parent_id=row.get(parent_id), parent_name=row.get(parent_name))

    if policy.has_decisions("detachment"):
        for faction, did, name in policy.detachment_catalogue(conn, include_unavailable=True):
            add("detachment", faction, did, [name], {"id": did, "name_en": name})
    return out
