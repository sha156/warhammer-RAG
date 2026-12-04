"""Apply reviewed official corrections atomically, with exact prior-value guards.

The manifest is curated from cited source pages. This module deliberately does
not interpret PDF prose or infer an entity's rules from its points value.
"""
from __future__ import annotations

import argparse
import copy
import json
import math
import re
import sqlite3
from contextlib import closing, nullcontext
from dataclasses import dataclass
from datetime import date
from pathlib import Path
from urllib.parse import urlsplit


_BOOTSTRAP_MANIFEST = Path(__file__).with_name("source_reconcile_patches.json")
MANIFEST = _BOOTSTRAP_MANIFEST
FIELDS = {
    "units": {"id", "faction_id", "name_en", "keywords_json", "version"},
    "models": {"unit_id", "name", "m", "t", "sv", "invuln", "w", "ld", "oc", "count_options_json"},
    "weapons": {"id", "unit_id", "name_en", "range", "a", "bs_ws", "s", "ap", "d", "keywords_json"},
    "abilities": {"id", "owner_id", "scope", "name_en", "text_zh"},
    "stratagems": {"id", "name_en", "faction", "detachment", "phase", "text_zh", "cp_cost"},
    "detachments": {"id", "name_en", "faction", "detachment_name", "rule_text"},
    "enhancements": {"id", "faction_id", "detachment_id", "detachment_name", "name", "description", "cost"},
    "datasheets": {"id", "name", "faction_id", "source_id", "loadout", "transport", "leader_head", "leader_footer"},
}
IDENTITY = {table: {"id"} for table in FIELDS}
IDENTITY["models"] = {"unit_id", "name"}
WEAPON_PAIR_FIELDS = ("unit_id", "name_en", "range", "a", "bs_ws", "s", "ap", "d", "keywords_json")
PROFILE_SECTIONS = frozenset({"stats", "weapons"})
METADATA_DDL = {
    "official_rule_revisions": "CREATE TABLE IF NOT EXISTS official_rule_revisions "
        "(unit_id TEXT PRIMARY KEY, source_date TEXT NOT NULL)",
    "official_unit_sources": "CREATE TABLE IF NOT EXISTS official_unit_sources "
        "(unit_id TEXT PRIMARY KEY, sources_json TEXT NOT NULL)",
    "official_unit_source_revisions": "CREATE TABLE IF NOT EXISTS official_unit_source_revisions "
        "(unit_id TEXT NOT NULL, source_date TEXT NOT NULL, sources_json TEXT NOT NULL, "
        "PRIMARY KEY(unit_id,source_date))",
}


def _iso_date(value):
    if not isinstance(value, str) or not re.fullmatch(r"\d{4}-\d{2}-\d{2}", value):
        raise ValueError("An ISO source date is required")
    try:
        date.fromisoformat(value)
    except ValueError as exc:
        raise ValueError("Invalid source date") from exc
    return value


def _https_url(value):
    if not isinstance(value, str) or any(ch.isspace() for ch in value):
        raise ValueError("A valid HTTPS source URL is required")
    try:
        parsed = urlsplit(value)
        port = parsed.port
    except ValueError as exc:
        raise ValueError("Invalid source URL") from exc
    if (parsed.scheme != "https" or not parsed.hostname or parsed.username is not None
            or parsed.password is not None or port == 0):
        raise ValueError("A valid HTTPS source URL is required")


def _validate_source(src):
    if not isinstance(src, dict):
        raise ValueError("An official source must be an object")
    allowed = {"url", "sha256", "page", "title", "kind", "published", "article",
               "source_date", "date", "version"}
    if not set(src) <= allowed:
        raise ValueError("Unsupported official source metadata")
    _https_url(src.get("url"))
    if not isinstance(src.get("sha256"), str) or not re.fullmatch(r"[0-9a-f]{64}", src["sha256"]):
        raise ValueError("A source SHA-256 is required")
    if type(src.get("page")) is not int or src["page"] < 1:
        raise ValueError("A one-based source page is required")
    for name in ("title", "kind", "version"):
        if name in src and (not isinstance(src[name], str) or not src[name].strip()):
            raise ValueError(f"Invalid source {name}")
    for name in ("published", "source_date", "date"):
        if name in src:
            _iso_date(src[name])
    if "article" in src:
        _https_url(src["article"])


def _validate_sources(sources):
    if not isinstance(sources, list) or not sources:
        raise ValueError("A nonempty official sources list is required")
    identities, documents = set(), {}
    for src in sources:
        _validate_source(src)
        identity = (src["url"], src["page"])
        if identity in identities:
            raise ValueError("Duplicate or conflicting official source identity")
        identities.add(identity)
        # Distinct cited pages of one document must agree on its bytes and
        # optional publication/version declarations, not only its URL.
        document = tuple((name, src.get(name)) for name in
                         ("sha256", "published", "source_date", "date", "version"))
        if src["url"] in documents and documents[src["url"]] != document:
            raise ValueError("Conflicting official source document")
        documents[src["url"]] = document


def _validate_metadata(manifest):
    ids = manifest.get("invalidate_translation_for", [])
    sources = manifest.get("unit_sources", {})
    withdrawals = manifest.get("withdraw_translation_for", [])
    for targets in (ids, withdrawals):
        if (not isinstance(targets, list)
                or any(not isinstance(uid, str) or not uid.strip() for uid in targets)
                or len(set(targets)) != len(targets)):
            raise ValueError("Unique canonical translation-invalidation IDs are required")
    if set(ids).intersection(withdrawals):
        raise ValueError("A revision cannot simultaneously set and withdraw a translation guard")
    if not isinstance(sources, dict) or any(not isinstance(uid, str) or not uid.strip() for uid in sources):
        raise ValueError("Official unit_sources requires canonical IDs and source lists")
    profiles = manifest.get("invalidate_profile_translation_for", {})
    if (not isinstance(profiles, dict) or not set(profiles) <= PROFILE_SECTIONS
            or any(not isinstance(values, list)
                   or any(not isinstance(uid, str) or not uid.strip() for uid in values)
                   or len(set(values)) != len(values) for values in profiles.values())):
        raise ValueError("Unique canonical profile-invalidation IDs are required by section")
    if ids or sources or profiles or withdrawals or "source_date" in manifest:
        _iso_date(manifest.get("source_date"))
    for value in sources.values():
        _validate_sources(value)
    if any(isinstance(name, str) and "coverage" in name for name in manifest):
        raise ValueError("Coverage metadata is not supported by this restoration contract")


def _validate_source_chronology(snapshots):
    """Exact snapshot and document continuity, without guessing version ranks."""
    seen, previous, documents, artifacts = [], None, {}, {}
    for _day, sources in snapshots:
        if sources != previous and sources in seen:
            raise ValueError("Revisited official source provenance")
        seen.append(sources)
        previous = sources
        for src in sources:
            url, digest = src["url"], src["sha256"]
            artifact = (url, digest)
            known = artifact in artifacts
            if known:
                for name in ("published", "source_date", "date", "version"):
                    prior = artifacts[artifact].get(name)
                    if prior is not None and src.get(name) != prior:
                        raise ValueError("Conflicting immutable official source metadata")
            artifacts[artifact] = src
            if url in documents and documents[url]["sha256"] != digest:
                if known:
                    raise ValueError("Revisited official source document")
                for name in ("published", "source_date", "date"):
                    prior = documents[url].get(name)
                    if prior is not None and (name not in src or src[name] < prior):
                        raise ValueError("Official source date would downgrade")
            documents[url] = src


def _validate(patch):
    if not isinstance(patch, dict):
        raise ValueError("An official patch must be an object")
    table = patch.get("table")
    if not isinstance(table, str) or table not in FIELDS:
        raise ValueError("Unsupported reconciliation table")
    key = patch.get("key", {})
    if not isinstance(key, dict) or set(key) != IDENTITY[table] or any(
            not isinstance(value, str) or
            (not value and not (table == "models" and name == "name"))
            for name, value in key.items()):
        raise ValueError("A complete canonical identity is required")
    if table == "models" and not key["unit_id"].strip():
        raise ValueError("A complete canonical model owner identity is required")
    values = patch.get("to", {})
    if (not isinstance(values, dict) or not values or
            not set(values) <= FIELDS[table] - IDENTITY[table]):
        raise ValueError("Invalid reconciliation fields")
    if "from" not in patch:
        raise ValueError("An explicit prior value or absent state is required")
    prior = patch["from"]
    if prior is not None and (not isinstance(prior, dict) or set(prior) != set(values)):
        raise ValueError("Every changed field requires a prior value")
    if "zh_weapon_capture_sha256" in patch:
        digest = patch["zh_weapon_capture_sha256"]
        if (table != "weapons" or prior is None or prior == values
                or not isinstance(digest, str) or not re.fullmatch(r"[0-9a-f]{64}", digest)):
            raise ValueError("A reviewed Chinese weapon capture SHA-256 requires a weapon amendment")
    for value in list(values.values()) + (list(prior.values()) if prior is not None else []):
        if value is not None and (type(value) not in (str, int, float) or
                                  isinstance(value, float) and not math.isfinite(value)):
            raise ValueError("Reconciliation values must be finite SQLite scalars")
    _validate_source(patch.get("source"))
    additional = patch.get("additional_sources", [])
    if not isinstance(additional, list):
        raise ValueError("Additional sources must be a list")
    if additional:
        _validate_sources([patch["source"], *additional])


@dataclass(frozen=True)
class RowChain:
    """Complete reviewed states for one table and complete canonical identity."""

    table: str
    key: tuple
    fields: tuple
    states: tuple
    transitions: tuple


def default_manifest(load_json=json.loads):
    selected = load_json(MANIFEST.read_text(encoding="utf-8"))
    if MANIFEST != _BOOTSTRAP_MANIFEST:
        return selected
    # Keep the pinned September bootstrap byte-identical; F6 is a later review.
    preview = MANIFEST.with_name("source_reconcile_dreadherder.json")
    return {"revisions": [selected, load_json(preview.read_text(encoding="utf-8"))]}


def reviewed_f5_manifest():
    """Assemble the F5 candidate for an explicitly selected authority restore."""
    bootstrap, preview = default_manifest()["revisions"]
    overlays = [
        json.loads(_BOOTSTRAP_MANIFEST.with_name(name).read_text(encoding="utf-8"))
        for name in ("source_reconcile_f5_september.json", "source_reconcile_f5_october.json")
    ]
    revisions = [bootstrap, *overlays, preview]
    compile_revision_chain(revisions)
    return {"revisions": revisions}


def _ordered_manifests(manifest, manifests):
    if manifest is not None and manifests is not None:
        raise ValueError("Supply a legacy manifest or ordered manifests, not both")
    ordered = True
    if manifests is None:
        manifest = manifest if manifest is not None else default_manifest()
        if not isinstance(manifest, dict):
            raise ValueError("An official manifest must be an object")
        if "revisions" in manifest:
            if set(manifest) != {"revisions"}:
                raise ValueError("A revision envelope cannot contain a separate manifest")
            manifests = manifest["revisions"]
        else:
            manifests = [manifest]
            ordered = False
    if not isinstance(manifests, (list, tuple)) or not manifests:
        raise ValueError("At least one reviewed revision manifest is required")
    previous = None
    for item in manifests:
        if not isinstance(item, dict) or not isinstance(item.get("patches"), list):
            raise ValueError("Each revision requires a patches list")
        _validate_metadata(item)
        declared = item.get("source_date")
        if declared is not None or ordered:
            _iso_date(declared)
            if previous is not None and declared <= previous:
                raise ValueError("Revision dates must be strictly increasing and unique")
            previous = declared
    source_states = {}
    for item in manifests:
        for uid, sources in item.get("unit_sources", {}).items():
            source_states.setdefault(uid, []).append((item["source_date"], sources))
    for snapshots in source_states.values():
        _validate_source_chronology(snapshots)
    return copy.deepcopy(manifests)


def compile_revision_chain(manifests):
    """Validate and compile dated reviewed manifests without opening SQLite.

    Dates are strictly increasing, never sorted or guessed. Later first-touch
    guards fill earlier states because those fields were previously unchanged.
    """
    return _compile_rows(_ordered_manifests(None, manifests))


def _compile_rows(manifests):
    """Also support legacy flat transitions in their explicit patch order."""
    grouped = {}
    for manifest in manifests:
        citations = [src for sources in manifest.get("unit_sources", {}).values() for src in sources]
        for patch in manifest["patches"]:
            _validate(patch)
            citations.extend([patch["source"], *patch.get("additional_sources", [])])
            identity = (patch["table"], tuple(sorted(patch["key"].items())))
            grouped.setdefault(identity, []).append((manifest, patch))
        documents = {}
        for src in citations:
            known = documents.setdefault(src["url"], {})
            for field in ("sha256", "published", "source_date", "date", "version"):
                if field in src:
                    if field in known and known[field] != src[field]:
                        raise ValueError("Conflicting source declarations within a reviewed revision")
                    known[field] = src[field]
    chains = []
    for (table, key), declarations in grouped.items():
        patches = [patch for _, patch in declarations]
        initial = {}
        for patch in patches:
            for field in patch["to"]:
                if field not in initial:
                    initial[field] = (patch["from"] if patch["from"] is not None else patch["to"])[field]
        current = None if patches[0]["from"] is None else initial
        states = [current]
        for index, patch in enumerate(patches):
            if index and "zh_weapon_capture_sha256" in patch:
                raise ValueError("The capture for a weapon revision chain must bind its first transition")
            prior = patch["from"]
            if prior is None:
                if index != 0:
                    raise ValueError(f"Conflicting absent-state declaration: {table}/{dict(key)}")
                updated = {**initial, **patch["to"]}
            else:
                if {field: current[field] for field in prior} != prior:
                    raise ValueError(f"Contradictory revision continuity: {table}/{dict(key)}")
                updated = {**current, **patch["to"]}
            # A dated unit reversal needs independently declared source anchors;
            # repeated field values alone cannot identify its current position.
            if updated in states and not (len(patches) == 1 and updated == current):
                if updated == current or table != "units":
                    raise ValueError(f"Ambiguous or duplicate reviewed state: {table}/{dict(key)}")
                _unit_checkpoints(dict(key)["id"], declarations)
            states.append(updated)
            current = updated
        chains.append(RowChain(table, key, tuple(sorted(initial)), tuple(states), tuple(patches)))
    return tuple(chains)


def _unit_checkpoints(uid, declarations):
    """Bind every transition to an explicit dated unit source declaration."""
    checkpoints, previous = [], None
    for manifest, patch in declarations:
        day = _iso_date(manifest.get("source_date"))
        sources = manifest.get("unit_sources", {}).get(uid)
        if not sources or previous is not None and day <= previous:
            raise ValueError(f"Dated unit reversal requires explicit source checkpoints: {uid}")
        if any(src.get("source_date", day) != day for src in sources):
            raise ValueError(f"Unit source checkpoint date does not bind revision: {uid}")
        for citation in [patch["source"], *patch.get("additional_sources", [])]:
            if not any(all(src.get(name) == value for name, value in citation.items())
                       for src in sources):
                raise ValueError(f"Unit source checkpoint does not bind patch evidence: {uid}")
        checkpoints.append((day, sources))
        previous = day
    _validate_source_chronology(checkpoints)
    return checkpoints


def _select_position(conn, chain, manifests, matches):
    """Use preexisting authority and the entire guarded row, before any writes."""
    declarations = [(item, patch) for item in manifests for patch in item["patches"]
                    if patch["table"] == chain.table
                    and tuple(sorted(patch["key"].items())) == chain.key]
    key = dict(chain.key)
    uid = key.get("id") if chain.table == "units" else key.get("unit_id")
    repeated = any(state in chain.states[:index] for index, state in enumerate(chain.states)
                   if index > 0)
    legacy_noop = len(chain.transitions) == 1 and chain.states[0] == chain.states[1]
    if uid is None:
        return matches[-1]
    current, history = _read_source_history(conn, uid)
    # Validate incoming conflicts before allowing a checkpoint to select rows.
    combined = dict(history)
    for item in manifests:
        sources = item.get("unit_sources", {}).get(uid)
        if sources is not None:
            day = item["source_date"]
            if day in combined and combined[day] != sources:
                raise ValueError(f"Conflicting official source identity: {uid}/{day}")
            combined[day] = sources
    _validate_source_chronology([(day, combined[day]) for day in sorted(combined)])
    if repeated and not legacy_noop:
        checkpoints = _unit_checkpoints(uid, declarations)
        if not history:
            raise ValueError(f"Dated unit reversal requires preexisting source history: {uid}")
        latest = max(history)
        positions = [index + 1 for index, (day, sources) in enumerate(checkpoints)
                     if day == latest and sources == current and index + 1 in matches]
        if len(positions) != 1:
            raise ValueError(f"Official source checkpoint and guarded row disagree: {uid}")
        return positions[0]
    position = matches[-1]
    if position < len(chain.transitions) and history:
        last_day = declarations[-1][0].get("source_date")
        if last_day is None or max(history) > last_day:
            raise ValueError(f"Older official revision cannot change newer checkpoint: {uid}")
    return position


def _single_metadata_row(conn, table, columns, uid):
    rows = conn.execute(f"SELECT {columns} FROM {table} WHERE unit_id=?", (uid,)).fetchall()
    if len(rows) > 1:
        raise ValueError(f"Ambiguous official provenance: {table}/{uid}")
    return rows[0] if rows else None


def _decode_sources(raw):
    try:
        sources = json.loads(raw)
    except (ValueError, TypeError) as exc:
        raise ValueError("Malformed official sources JSON") from exc
    _validate_sources(sources)
    return sources


def _read_source_history(conn, uid):
    """Validate only preexisting provenance, without writes or date adoption.

    Missing tables are empty history, not authority to guess a checkpoint.
    An undated current list remains separate from the dated history. Callers
    must not use incoming declarations to manufacture preexisting authority.
    """
    tables = {row[0] for row in conn.execute(
        "SELECT name FROM sqlite_master WHERE type='table' AND name IN "
        "('official_unit_sources','official_unit_source_revisions')")}
    row = (_single_metadata_row(conn, "official_unit_sources", "sources_json", uid)
           if "official_unit_sources" in tables else None)
    current = _decode_sources(row[0]) if row else None
    history = {}
    if "official_unit_source_revisions" in tables:
        for day, raw in conn.execute(
                "SELECT source_date,sources_json FROM official_unit_source_revisions WHERE unit_id=?", (uid,)):
            _iso_date(day)
            if day in history:
                raise ValueError(f"Ambiguous official source chronology: {uid}/{day}")
            history[day] = _decode_sources(raw)
    if history:
        if current != history[sorted(history)[-1]]:
            raise ValueError(f"Official source provenance drift: {uid}")
        _validate_source_chronology([(day, history[day]) for day in sorted(history)])
    return current, history


def _restore_sources(conn, uid, incoming):
    """Merge exact dated snapshots; an unrecognized current list is drift.

    Legacy lists can be anchored only to an exactly matching declaration.
    Never infer their date from a unit's rule date or from PDF URL spelling.
    """
    current, history = _read_source_history(conn, uid)
    if not history and current is not None and not any(current == value for _, value in incoming):
        raise ValueError(f"Unrecognized legacy official source provenance: {uid}")
    combined = dict(history)
    for day, sources in incoming:
        if day in combined and combined[day] != sources:
            raise ValueError(f"Conflicting official source identity: {uid}/{day}")
        combined[day] = sources
    ordered = sorted(combined)
    _validate_source_chronology([(day, combined[day]) for day in ordered])
    final = combined[ordered[-1]]
    for day, sources in incoming:
        if day not in history:
            conn.execute("INSERT INTO official_unit_source_revisions VALUES (?,?,?)",
                         (uid, day, json.dumps(sources, ensure_ascii=False)))
    if current is None:
        conn.execute("INSERT INTO official_unit_sources VALUES (?,?)",
                     (uid, json.dumps(final, ensure_ascii=False)))
    elif current != final:
        conn.execute("UPDATE official_unit_sources SET sources_json=? WHERE unit_id=?",
                     (json.dumps(final, ensure_ascii=False), uid))


def _translation_revision_changes(manifests):
    """A withdrawal applies only to the broad guard stamped on that revision's date."""
    revisions, withdrawals = {}, {}
    for item in manifests:
        for uid in item.get("invalidate_translation_for", []):
            revisions[uid] = item["source_date"]
        for uid in item.get("withdraw_translation_for", []):
            withdrawals.setdefault(uid, set()).add(item["source_date"])
    return revisions, withdrawals


def _restore_metadata(conn, manifests):
    for ddl in METADATA_DDL.values():
        conn.execute(ddl)
    revisions, withdrawals = _translation_revision_changes(manifests)
    sources, profiles = {}, {}
    for item in manifests:
        for uid, value in item.get("unit_sources", {}).items():
            sources.setdefault(uid, []).append((item["source_date"], value))
        for section, ids in item.get("invalidate_profile_translation_for", {}).items():
            for uid in ids:
                profiles.setdefault(uid, {})[section] = item["source_date"]
    if profiles:
        conn.execute("CREATE TABLE IF NOT EXISTS official_profile_revisions "
                     "(unit_id TEXT NOT NULL, section TEXT NOT NULL, source_date TEXT NOT NULL, "
                     "PRIMARY KEY(unit_id,section))")
    for uid in dict.fromkeys([*revisions, *withdrawals, *sources, *profiles]):
        targets = conn.execute("SELECT id FROM units WHERE id=?", (uid,)).fetchall()
        if len(targets) != 1:
            raise ValueError(f"{'Missing' if not targets else 'Ambiguous'} official metadata target: {uid}")
        # Validate existing rule metadata even when only sources are declared.
        row = _single_metadata_row(conn, "official_rule_revisions", "source_date", uid)
        stored = _iso_date(row[0]) if row else None
        day = revisions.get(uid)
        withdrawn = stored in withdrawals.get(uid, ())
        if withdrawn and day is None:
            conn.execute("DELETE FROM official_rule_revisions WHERE unit_id=? AND source_date=?",
                         (uid, stored))
        elif day is not None:
            if stored is None:
                conn.execute("INSERT INTO official_rule_revisions VALUES (?,?)", (uid, day))
            elif withdrawn or day > stored:
                conn.execute("UPDATE official_rule_revisions SET source_date=? WHERE unit_id=? AND source_date=?",
                             (day, uid, stored))
        if uid in sources:
            _restore_sources(conn, uid, sources[uid])
        for section, day in profiles.get(uid, {}).items():
            conn.execute("INSERT INTO official_profile_revisions VALUES (?,?,?) "
                         "ON CONFLICT(unit_id,section) DO UPDATE SET source_date=excluded.source_date "
                         "WHERE excluded.source_date > official_profile_revisions.source_date",
                         (uid, section, day))


def _weapon_reference_columns(conn, chains):
    if not any(chain.table == "weapons" and chain.states[0] is not None for chain in chains):
        return ()
    columns = {row[1] for row in conn.execute("PRAGMA table_info(weapons)")}
    return WEAPON_PAIR_FIELDS if set(WEAPON_PAIR_FIELDS) <= columns else ()


def _record_weapon_reference(conn, chain, row_id, prior_row, final_row):
    """Remember the prior English profile and only bind explicitly reviewed Chinese bytes."""
    conn.execute("CREATE TABLE IF NOT EXISTS official_weapon_pairing_references "
                 "(weapon_id TEXT PRIMARY KEY, prior_json TEXT NOT NULL, current_json TEXT NOT NULL, "
                 "zh_capture_sha256 TEXT)")
    columns = {row[1] for row in conn.execute("PRAGMA table_info(official_weapon_pairing_references)")}
    if "zh_capture_sha256" not in columns:
        conn.execute("ALTER TABLE official_weapon_pairing_references ADD COLUMN zh_capture_sha256 TEXT")
    originating = chain.states[0]
    original = [originating.get(field, value) for field, value in zip(WEAPON_PAIR_FIELDS, prior_row)]
    capture = chain.transitions[0].get("zh_weapon_capture_sha256")
    existing = conn.execute("SELECT prior_json,current_json,zh_capture_sha256 "
                            "FROM official_weapon_pairing_references "
                            "WHERE weapon_id=?", (row_id,)).fetchone()
    if existing:
        if tuple(json.loads(existing[1])) not in (prior_row, final_row):
            return  # A separate writer broke the reference; the projector falls back.
        prior = existing[0]
        if json.loads(prior) != original:
            capture = existing[2]  # A later transition cannot bind a different prior profile.
        elif existing[2] is not None:
            if capture is not None and capture != existing[2]:
                raise ValueError(f"Conflicting reviewed Chinese weapon capture: {row_id}")
            capture = existing[2]
    else:
        prior = json.dumps(original)
    current = json.dumps(final_row)
    conn.execute("INSERT INTO official_weapon_pairing_references "
                 "(weapon_id,prior_json,current_json,zh_capture_sha256) VALUES (?,?,?,?) "
                 "ON CONFLICT(weapon_id) DO UPDATE SET zh_capture_sha256=excluded.zh_capture_sha256, "
                 "current_json=excluded.current_json WHERE prior_json <> excluded.prior_json "
                 "OR current_json <> excluded.current_json OR zh_capture_sha256 IS NOT excluded.zh_capture_sha256",
                 (row_id, prior, current, capture))


def _validate_empty_model_target(conn, key):
    """The retained schema has no unique index: require one actual exact row.

    An empty string is a stored model key, never permission to insert a model
    or match every model of an owner. Do not rely on column affinity/collation
    to coerce a reviewed identity into a different stored value.
    """
    columns = {row[1]: row[2].upper() for row in conn.execute("PRAGMA table_info(models)")}
    if any(columns.get(name) != "TEXT" for name in ("unit_id", "name")):
        raise ValueError("Unsupported empty model identity schema")
    owners = conn.execute("SELECT id FROM units WHERE id COLLATE BINARY=?", (key["unit_id"],)).fetchall()
    if owners != [(key["unit_id"],)]:
        raise ValueError(f"Missing or Ambiguous exact model owner: {key['unit_id']}")
    rows = conn.execute("SELECT unit_id,name FROM models WHERE unit_id COLLATE BINARY=? "
                        "AND name COLLATE BINARY=?", (key["unit_id"], key["name"])).fetchall()
    if rows != [(key["unit_id"], "")]:
        raise ValueError(f"Missing or Ambiguous exact empty model target: {key}")


def superseding_cells(conn, manifest):
    """Protect later reviewed values from legacy corrections in this transaction."""
    cells = {}
    for chain in _compile_rows(_ordered_manifests(manifest, None)):
        if chain.table not in {"abilities", "detachments", "stratagems", "weapons", "enhancements"}:
            continue
        row_id = dict(chain.key)["id"]
        rows = conn.execute(f"SELECT {','.join(chain.fields)} FROM {chain.table} WHERE id=?",
                            (row_id,)).fetchall()
        if len(rows) != 1:
            continue
        actual = dict(zip(chain.fields, rows[0]))
        position = chain.states.index(actual) if actual in chain.states else None
        for index, transition in enumerate(chain.transitions):
            # On drift, keep later reviewed cells intact so a legacy write
            # cannot turn a mixed row into an acceptable earlier checkpoint.
            # Only apply_patches may accept a checkpoint and advance the row.
            if position is None:
                checkpoints = chain.states[index + 1:]
            elif index < position:
                checkpoints = (actual,)
            else:
                continue
            for field, prior in (transition["from"] or {}).items():
                current = actual[field]
                if current != prior and any(state[field] == current for state in checkpoints):
                    cells.setdefault((chain.table, row_id, field), {})[prior] = current
    return cells


def apply_patches(db_path, manifest=None, *, manifests=None, connection=None):
    """Advance only an exact reviewed suffix; roll back every row on failure.

    Legacy callers pass one manifest. Ordered callers use ``manifests=[...]``
    or a JSON ``{"revisions": [...]}`` envelope. Rows and exact dated provenance
    snapshots share one transaction. Legacy provenance must match a declared
    source list before adoption; unknown lists and same-date conflicts fail.
    Source syntax validation does not verify the actual promoted PDF bytes.
    When a connection is supplied, the caller owns the transaction for all
    writes, including weapon pairing references and translation metadata.
    """
    declared = _ordered_manifests(manifest, manifests)
    chains = _compile_rows(declared)
    report = {"applied": 0, "already": 0, "inserted": 0,
              "total": sum(len(item["patches"]) for item in declared)}
    with (closing(sqlite3.connect(str(db_path))) if connection is None else nullcontext(connection)) as conn, (
            conn if connection is None else nullcontext()):
        if connection is None:
            conn.execute("BEGIN IMMEDIATE")
        weapon_fields = _weapon_reference_columns(conn, chains)
        for chain in chains:
            table, key, fields = chain.table, dict(chain.key), chain.fields
            empty_model = table == "models" and key["name"] == ""
            if empty_model:
                _validate_empty_model_target(conn, key)
            where = " AND ".join(f"{name}{' COLLATE BINARY' if empty_model else ''}=?" for name in key)
            rows = conn.execute(f"SELECT {','.join(fields)} FROM {table} WHERE {where}", tuple(key.values())).fetchall()
            if len(rows) > 1:
                raise ValueError(f"Ambiguous official patch: {table}/{key}")
            actual = dict(zip(fields, rows[0])) if rows else None
            matches = [index for index, state in enumerate(chain.states) if actual == state]
            if not matches:
                if actual is None:
                    raise ValueError(f"Missing official patch target: {table}/{key}")
                raise ValueError(f"Official patch prior-value mismatch: {table}/{key}")
            position = _select_position(conn, chain, declared, matches)
            pair_changed = (table == "weapons" and weapon_fields and chain.states[0] is not None
                            and any(chain.states[0].get(field) != chain.states[-1].get(field)
                                    for field in weapon_fields))
            if pair_changed:
                weapon_sql = f"SELECT {','.join(weapon_fields)} FROM weapons WHERE id=?"
                row_id = key["id"]
                prior_weapon = conn.execute(weapon_sql, (row_id,)).fetchone()
            report["already"] += position
            for index in range(position, len(chain.transitions)):
                if chain.states[index] is None:
                    combined = {**key, **chain.states[index + 1]}
                    conn.execute(f"INSERT INTO {table} ({','.join(combined)}) VALUES ({','.join('?' for _ in combined)})", tuple(combined.values()))
                    report["inserted"] += 1
                else:
                    values = chain.transitions[index]["to"]
                    conn.execute(f"UPDATE {table} SET {','.join(f'{field}=?' for field in values)} WHERE {where}", tuple(values.values()) + tuple(key.values()))
                    report["applied"] += 1
            if pair_changed:
                final_weapon = conn.execute(weapon_sql, (row_id,)).fetchone()
                _record_weapon_reference(conn, chain, row_id, prior_weapon, final_weapon)
        _restore_metadata(conn, declared)
    return report


def requires_current_english(conn, unit_id):
    """Old translations cannot override a newer reviewed official rule."""
    if not conn.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='official_rule_revisions'").fetchone():
        return False
    return conn.execute("SELECT 1 FROM official_rule_revisions WHERE unit_id=?", (unit_id,)).fetchone() is not None


def profile_translation_revisions(conn, unit_id=None):
    """Read which raw community profile sections a reviewed revision supersedes."""
    if not conn.execute("SELECT 1 FROM sqlite_master WHERE name='official_profile_revisions'").fetchone():
        return {}
    query = "SELECT unit_id,section FROM official_profile_revisions"
    rows = conn.execute(query) if unit_id is None else conn.execute(query + " WHERE unit_id=?", (unit_id,))
    result = {}
    for uid, section in rows:
        result.setdefault(uid, set()).add(section)
    return result


def unit_sources(conn, unit_id):
    if not conn.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='official_unit_sources'").fetchone():
        return []
    row = conn.execute("SELECT sources_json FROM official_unit_sources WHERE unit_id=?", (unit_id,)).fetchone()
    return json.loads(row[0]) if row else []


def stale_translation_ids(db_path, documents):
    """Identify obsolete Chinese chunks without touching official PDF chunks."""
    with closing(sqlite3.connect(f"file:{Path(db_path).as_posix()}?mode=ro", uri=True)) as conn:
        profiles = profile_translation_revisions(conn)
        rule_ids = set()
        if conn.execute("SELECT 1 FROM sqlite_master WHERE name='official_rule_revisions'").fetchone():
            rule_ids = {uid for (uid,) in conn.execute("SELECT unit_id FROM official_rule_revisions")}
        if not (rule_ids or profiles):
            return []
        # Historical chunks may lack a canonical ID. A name only identifies
        # possible stale units, so remove a legacy chunk if any candidate is stale.
        by_name = {}
        for uid, name in conn.execute("SELECT canonical_id,name_zh FROM unit_zh_detail"):
            if uid in rule_ids or uid in profiles:
                by_name.setdefault(name, set()).add(uid)
    stale = []
    for key, doc in documents.items():
        meta = doc.metadata
        if meta.get("source") != "blacklibrary":
            continue
        uid = meta.get("canonical_id")
        candidates = {uid} if uid else by_name.get(meta.get("unit"), set())
        omitted = set(meta.get("omitted_profile_sections") or ())
        if candidates & rule_ids or any(profiles.get(unit, set()) - omitted for unit in candidates):
            stale.append(key)
    return stale


def prune_index(db_path, index_path):
    """Prune a trusted local FAISS asset, retaining an exact pre-change backup."""
    import shutil
    import tempfile
    from langchain_community.vectorstores import FAISS
    from langchain_core.embeddings import Embeddings

    class NoEmbedding(Embeddings):
        def embed_documents(self, texts):
            raise RuntimeError("Pruning must not generate embeddings")

        def embed_query(self, text):
            raise RuntimeError("Pruning must not generate embeddings")

    store = FAISS.load_local(str(index_path), NoEmbedding(), allow_dangerous_deserialization=True)
    ids = stale_translation_ids(db_path, store.docstore._dict)
    before = store.index.ntotal
    backup = None
    if ids:
        backup = Path(tempfile.mkdtemp(prefix="wh40k-before-translation-prune-"))
        for name in ("index.faiss", "index.pkl"):
            shutil.copy2(Path(index_path) / name, backup / name)
        store.delete(ids)
        store.save_local(str(index_path))
    return {"before": before, "removed": len(ids), "after": store.index.ntotal,
            "backup": str(backup) if backup else None}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--db", type=Path)
    parser.add_argument("--prune-index", type=Path,
                        help="Remove obsolete translations from this trusted local FAISS index")
    parser.add_argument("--export-reviewed-f5", action="store_true",
                        help="Print the ordered F5 manifest for a staged authority restore")
    args = parser.parse_args()
    if args.export_reviewed_f5:
        if args.db is not None or args.prune_index is not None:
            parser.error("--export-reviewed-f5 cannot be combined with --db or --prune-index")
        print(json.dumps(reviewed_f5_manifest(), indent=2))
        return
    args.db = args.db or Path("db/wh40k.sqlite")
    print(json.dumps(apply_patches(args.db), indent=2))
    if args.prune_index:
        print(json.dumps(prune_index(args.db, args.prune_index), indent=2))


if __name__ == "__main__":
    main()
