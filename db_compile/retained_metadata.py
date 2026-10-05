"""Read-only, hash-bound retained metadata bundles for authority rebuilds.

This first boundary authenticates metadata integrity, not canonical body coverage.
It does not adopt metadata, edit a database, commit, or publish a candidate. A later
recovery boundary must check final authority/category witnesses before adoption.
Callers must coordinate a single writer throughout freezing and publication.
"""
from __future__ import annotations

import hashlib
import json
import re
import sqlite3
import sys
from pathlib import Path
from typing import Any

from db_compile import source_coverage, source_reconcile


# Explicit allowlist: this is not a generic table backup or old-DB restoration.
TABLE_COLUMNS = {
    "official_unit_sources": ("unit_id", "sources_json"),
    "official_unit_source_revisions": ("unit_id", "source_date", "sources_json"),
    "official_rule_revisions": ("unit_id", "source_date"),
    "source_coverage_registry": ("identity_key", "record_json"),
    "source_coverage_history": ("identity_key", "record_sha256", "record_json"),
}
_PRIMARY_KEYS = {
    "official_unit_sources": (1, 0),
    "official_unit_source_revisions": (1, 2, 0),
    "official_rule_revisions": (1, 0),
    "source_coverage_registry": (1, 0),
    "source_coverage_history": (1, 2, 0),
}


def _object(value: Any, keys: set[str], label: str) -> None:
    if not isinstance(value, dict) or set(value) != keys:
        raise ValueError(f"Invalid {label} fields")


def _text(value: Any, label: str) -> None:
    if (not isinstance(value, str) or not value or value != value.strip()
            or any(ord(char) < 32 for char in value)):
        raise ValueError(f"Invalid {label}")


def _digest(value: Any) -> None:
    if not isinstance(value, str) or not re.fullmatch(r"[0-9a-f]{64}", value):
        raise ValueError("Invalid SHA-256")


def _pairs(pairs: list[tuple[str, Any]]) -> dict[str, Any]:
    result: dict[str, Any] = {}
    for key, value in pairs:
        if key in result:
            raise ValueError("Duplicate JSON member")
        result[key] = value
    return result


def _constant(value: str) -> None:
    raise ValueError(f"Non-finite JSON value: {value}")


def _json(raw: Any) -> Any:
    if not isinstance(raw, str):
        raise ValueError("Metadata JSON must be text")
    try:
        return json.loads(raw, object_pairs_hook=_pairs, parse_constant=_constant)
    except ValueError as exc:
        raise ValueError("Invalid metadata JSON") from exc


def bundle_bytes(value: dict[str, Any]) -> bytes:
    """Deterministic external encoding; embedded JSON strings remain untouched."""
    return json.dumps(value, ensure_ascii=False, sort_keys=True,
                      separators=(",", ":"), allow_nan=False).encode("utf-8")


def table_digest(image: dict[str, Any]) -> str:
    """Pin exact schema, raw payloads and rowid order, not just parsed records."""
    return hashlib.sha256(bundle_bytes(image)).hexdigest()


def file_digest(path: Path) -> str:
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def _plan(plan: dict[str, Any]) -> Path:
    _object(plan, {"schema_version", "prior_path", "prior_sha256", "expected_tables"}, "retention plan")
    if type(plan["schema_version"]) is not int or plan["schema_version"] != 1:
        raise ValueError("Unsupported retention plan version")
    _text(plan["prior_path"], "prior path")
    path = Path(plan["prior_path"])
    if not path.is_absolute():
        raise ValueError("Explicit absolute prior path is required")
    _digest(plan["prior_sha256"])
    _object(plan["expected_tables"], set(TABLE_COLUMNS), "expected table inventory")
    for value in plan["expected_tables"].values():
        if value is not None:
            _digest(value)
    return path


def _quiescent(path: Path) -> None:
    for suffix in ("-wal", "-shm", "-journal"):
        if Path(str(path) + suffix).exists():
            raise ValueError(f"Retained database has SQLite sidecar: {suffix}")


def _close(resource: Any) -> None:
    # Release all owned handles on cancellation too; preserve the original cause.
    unwinding = sys.exc_info()[0] is not None
    try:
        resource.close()
    except BaseException:
        if not unwinding:
            raise


def _query(conn: sqlite3.Connection, sql: str, args: tuple = ()) -> list[tuple]:
    cursor = conn.cursor()
    try:
        cursor.execute(sql, args)
        return cursor.fetchall()
    finally:
        _close(cursor)


def _image(conn: sqlite3.Connection, table: str) -> dict[str, Any] | None:
    rows = _query(conn, "SELECT sql FROM sqlite_master WHERE type='table' AND name=?", (table,))
    if not rows:
        return None
    return {"sql": rows[0][0],
            "columns": [list(row) for row in _query(conn, f"PRAGMA table_info({table})")],
            "rows": [list(row) for row in _query(conn, f"SELECT rowid,* FROM {table} ORDER BY rowid")]}


def _rows(image: dict[str, Any] | None, table: str) -> list[list]:
    if image is None:
        return []
    _object(image, {"sql", "columns", "rows"}, "table image")
    # SQLite retains multiline DDL verbatim; this is evidence, never executable
    # recovery SQL. Do not apply the single-line identity rule to it.
    if not isinstance(image["sql"], str) or not image["sql"].strip():
        raise ValueError("Invalid table SQL")
    columns = image["columns"]
    if not isinstance(columns, list) or len(columns) != len(TABLE_COLUMNS[table]):
        raise ValueError(f"Unsupported metadata schema: {table}")
    for index, (column, name, primary) in enumerate(zip(columns, TABLE_COLUMNS[table], _PRIMARY_KEYS[table])):
        if (not isinstance(column, list) or len(column) != 6 or column[:3] != [index, name, "TEXT"]
                or column[4] is not None or column[5] != primary
                or type(column[3]) is not int or column[3] not in (0, 1)):
            raise ValueError(f"Unsupported metadata schema: {table}")
    if not isinstance(image["rows"], list):
        raise ValueError("Invalid metadata rows")
    previous = None
    seen = set()
    for row in image["rows"]:
        if (not isinstance(row, list) or len(row) != len(columns) + 1
                or type(row[0]) is not int or (previous is not None and row[0] <= previous)):
            raise ValueError("Invalid metadata row order")
        previous = row[0]
        for value in row[1:]:
            if not isinstance(value, str):
                raise ValueError("Null/non-text retained metadata")
        key = tuple(row[index + 1] for index, primary in enumerate(_PRIMARY_KEYS[table]) if primary)
        if key in seen:
            raise ValueError("Duplicate retained metadata key")
        seen.add(key)
    return image["rows"]


def _sources(rows: dict[str, list[list]]) -> set[str]:
    current, histories = {}, {}
    for _, uid, raw in rows["official_unit_sources"]:
        _text(uid, "source unit ID")
        sources = _json(raw)
        source_reconcile._validate_sources(sources)
        current[uid] = sources
    for _, uid, day, raw in rows["official_unit_source_revisions"]:
        _text(uid, "history unit ID")
        source_reconcile._iso_date(day)
        sources = _json(raw)
        source_reconcile._validate_sources(sources)
        histories.setdefault(uid, {})[day] = sources
    if set(histories) != set(current):
        raise ValueError("Missing current/source history membership")
    for uid, history in histories.items():
        if current[uid] != history[max(history)]:
            raise ValueError("Current source checkpoint does not match latest history")
        source_reconcile._validate_source_chronology(sorted(history.items()))
    invalidations = set()
    for _, uid, day in rows["official_rule_revisions"]:
        _text(uid, "invalidation unit ID")
        source_reconcile._iso_date(day)
        # The existing engine accepts invalidation-only declarations. These are
        # not source checkpoints; authenticate their independent pinned inventory
        # and canonical target without manufacturing source-history membership.
        invalidations.add(uid)
    return set(current) | invalidations


def _coverage(rows: dict[str, list[list]]) -> list[dict[str, Any]]:
    current, identities, membership = {}, {}, set()
    for _, key, raw in rows["source_coverage_registry"]:
        record = _json(raw)
        source_coverage.validate_manifest({"schema_version": 1, "records": [record]})
        if source_coverage._key(record["identity"]) != key:
            raise ValueError("Coverage registry key mismatch")
        current[key] = (raw, record)
        identities[key] = record["identity"]
    for _, key, digest, raw in rows["source_coverage_history"]:
        _digest(digest)
        if hashlib.sha256(raw.encode("utf-8")).hexdigest() != digest:
            raise ValueError("Coverage history digest mismatch")
        record = _json(raw)
        source_coverage.validate_manifest({"schema_version": 1, "records": [record]})
        if (source_coverage._key(record["identity"]) != key
                or identities.get(key) != record["identity"]):
            raise ValueError("Coverage history identity mismatch")
        membership.add((key, digest, raw))
    for key, (raw, _) in current.items():
        if (key, hashlib.sha256(raw.encode("utf-8")).hexdigest(), raw) not in membership:
            raise ValueError("Current coverage record is missing exact history membership")
    return [record for _, record in current.values()]


def validate_retained_bundle(bundle: dict[str, Any], *, plan: dict[str, Any]) -> None:
    """Check every pinned record/history, including unmentioned declarations.

    This pure integrity check does not recertify historical bodies against today's
    ledger. Final candidate identities and category witnesses remain a separate gate.
    """
    _plan(plan)
    _object(bundle, {"schema_version", "purpose", "plan", "tables"}, "retained bundle")
    _plan(bundle["plan"])
    if (type(bundle["schema_version"]) is not int or bundle["schema_version"] != 1
            or bundle["purpose"] != "metadata_integrity_only" or bundle["plan"] != plan):
        raise ValueError("Unsupported or mismatched retained bundle contract")
    _object(bundle["tables"], set(TABLE_COLUMNS), "bundle tables")
    rows = {}
    for table, expected in plan["expected_tables"].items():
        image = bundle["tables"][table]
        actual = None if image is None else table_digest(image)
        if actual != expected:
            raise ValueError(f"Unexpected retained table inventory: {table}")
        rows[table] = _rows(image, table)
    for group in (("official_unit_sources", "official_unit_source_revisions", "official_rule_revisions"),
                  ("source_coverage_registry", "source_coverage_history")):
        presence = [bundle["tables"][table] is not None for table in group]
        if any(presence) and not all(presence):
            raise ValueError("Incomplete retained metadata table family")
    _sources(rows)
    _coverage(rows)


def freeze_retained_metadata(plan: dict[str, Any]) -> dict[str, Any]:
    """Freeze validated exact raw metadata without creating or mutating any DB.

    Expected table digests must come from the caller's reviewed inventory. This
    function never learns expectations from the same possibly corrupt input.
    """
    # Snapshot caller configuration before any DB access; subsequent caller-side
    # mutation must not change the expectation used during this run.
    plan = _json(bundle_bytes(plan).decode("utf-8"))
    path = _plan(plan).resolve(strict=True)
    _quiescent(path)
    if file_digest(path) != plan["prior_sha256"]:
        raise ValueError("Retained database hash mismatch")
    conn = sqlite3.connect(path.as_uri() + "?mode=ro", uri=True)
    try:
        _query(conn, "PRAGMA query_only=ON")
        _query(conn, "BEGIN")
        bundle = {"schema_version": 1, "purpose": "metadata_integrity_only",
                  "plan": _json(bundle_bytes(plan).decode("utf-8")),
                  "tables": {table: _image(conn, table) for table in TABLE_COLUMNS}}
        validate_retained_bundle(bundle, plan=plan)
        rows = {table: _rows(image, table) for table, image in bundle["tables"].items()}
        for uid in _sources(rows):
            identities = _query(conn, "SELECT id,name_en,faction_id FROM units WHERE id=?", (uid,))
            if len(identities) != 1:
                raise ValueError("Missing/ambiguous retained canonical source identity")
            for value in identities[0]:
                _text(value, "canonical source identity")
        # Only CURRENT declarations use today's identity/ledger. History has its
        # own authenticated provenance and is validated above without recertifying.
        for record in _coverage(rows):
            source_coverage._check_identity(conn, record)
    finally:
        _close(conn)
    _quiescent(path)
    if file_digest(path) != plan["prior_sha256"]:
        raise ValueError("Retained database changed during freeze")
    return bundle


def load_retained_bundle(path: Path, *, expected_sha256: str,
                         plan: dict[str, Any]) -> dict[str, Any]:
    """Load an externally pinned bundle, then validate its entire inventory."""
    _digest(expected_sha256)
    raw = Path(path).read_bytes()
    if hashlib.sha256(raw).hexdigest() != expected_sha256:
        raise ValueError("Retained bundle hash mismatch")
    bundle = _json(raw.decode("utf-8"))
    validate_retained_bundle(bundle, plan=plan)
    return bundle
