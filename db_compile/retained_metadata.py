"""Read-only, hash-bound retained metadata bundles for authority rebuilds.

These boundaries authenticate metadata integrity and detect canonical body drift,
without new canonical body certification. Guarded recovery uses the caller's
explicit transaction; it never commits, closes that connection, or publishes.
Callers must coordinate a single writer throughout freezing and publication.
"""
from __future__ import annotations

import hashlib
import json
import math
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


# Versioned consumer dependency map, not a semantic interpretation of rules.
# text_zh in abilities contains the imported ENGLISH rule body. Composition
# consumers use points_json.items; retaining the whole input is deliberately
# conservative, including price/provenance changes, rather than guessing which
# descriptors encode model counts. Localization remains part of consumed rows.
BODY_CATEGORY_INPUTS = {
    "models": (
        ("models", "unit_id,name,m,t,sv,invuln,w,ld,oc,base,count_options_json", "unit_id", "rowid"),
        ("datasheets", "damaged_w,damaged_description", "id", "rowid"),
    ),
    "weapons": (
        ("weapons", "id,unit_id,name_zh,name_en,range,a,bs_ws,s,ap,d,keywords_json", "unit_id", "rowid"),
    ),
    "abilities": (
        ("abilities", "id,owner_id,scope,condition_json,name_zh,name_en,text_zh,effect_dsl_json,dsl_status",
         "owner_id", "rowid"),
    ),
    "equipment": (
        ("datasheets", "loadout,transport,leader_head,leader_footer", "id", "rowid"),
        # The weapon option pool and Leader/other rule restrictions are consumed
        # alongside the equipment text. Do not infer which prose is a restriction.
        ("weapons", "id,unit_id,name_zh,name_en,range,a,bs_ws,s,ap,d,keywords_json", "unit_id", "rowid"),
        ("abilities", "id,owner_id,scope,condition_json,name_zh,name_en,text_zh,effect_dsl_json,dsl_status",
         "owner_id", "rowid"),
    ),
    "composition": (
        ("units", "points_json", "id", "rowid"),
        ("models", "name,count_options_json", "unit_id", "rowid"),
        ("datasheets", "loadout,role,legend,virtual", "id", "rowid"),
    ),
    "keywords": (("units", "keywords_json", "id", "rowid"),),
}


def _cell(value: Any) -> list:
    """Encode SQLite storage types without null/empty/numeric coercion."""
    if value is None:
        return ["null"]
    if type(value) is str:
        return ["text", value]
    if type(value) is int:
        return ["integer", str(value)]
    if type(value) is float and math.isfinite(value):
        return ["real", repr(value)]
    if type(value) is bytes:
        return ["blob", value.hex()]
    raise ValueError("Unsupported/non-finite body witness storage value")


def _body_rows(conn: sqlite3.Connection, table: str, columns: str,
               predicate: str, args: tuple, order: str) -> dict[str, Any]:
    # Every SQL identifier comes from the fixed map above or the DSL allowlist.
    rows = _query(conn, f"SELECT {columns} FROM {table} WHERE {predicate} ORDER BY {order}", args)
    return {"table": table, "columns": columns.split(","),
            "rows": [[_cell(value) for value in row] for row in rows]}


def _body_identity(conn: sqlite3.Connection, identity: dict[str, Any]) -> None:
    if len(_query(conn, "SELECT id FROM factions WHERE id=?", (identity["faction_id"],))) != 1:
        raise ValueError("Body witness canonical faction mismatch")
    uid = identity["unit_id"]
    if uid is None:
        if _query(conn, "SELECT id FROM units WHERE faction_id=? AND lower(name_en)=lower(?)",
                  (identity["faction_id"], identity["name_en"])):
            raise ValueError("Source-only identity gained a canonical body")
        return
    rows = _query(conn, "SELECT name_en,faction_id,keywords_json FROM units WHERE id=?", (uid,))
    if len(rows) != 1 or list(rows[0][:2]) != [identity["name_en"], identity["faction_id"]]:
        raise ValueError("Body witness canonical identity mismatch")
    keywords = _json(rows[0][2])
    if not isinstance(keywords, dict) or keywords.get("faction_keywords") != identity["faction_keywords"]:
        raise ValueError("Body witness ordered faction keywords mismatch")
    sheets = _query(conn, "SELECT name,faction_id FROM datasheets WHERE id=?", (uid,))
    if len(sheets) != 1 or list(sheets[0]) != [identity["name_en"], identity["faction_id"]]:
        raise ValueError("Body witness datasheet identity mismatch")


def capture_body_witnesses(conn: sqlite3.Connection, *, bundle: dict[str, Any],
                           plan: dict[str, Any]) -> dict[str, Any]:
    """Read declared canonical English categories on a caller-owned connection.

    This is a drift witness for already accepted declarations, never a new body
    certification. The caller must separately authenticate raw sources, current
    ledger/markers, historical receipts and the external witness digest before
    metadata recovery. Localized unit_zh_detail/glossary and guarded ability
    projections require a separate witness before full-body metadata adoption;
    this map alone is NOT a complete card/wiki consumer-category boundary.
    No SQL writes, commit, connection close or publication.
    Historical coverage history is integrity-checked but is not re-certified as
    today's body. The caller owns a stable read/candidate transaction.
    """
    bundle = _json(bundle_bytes(bundle).decode("utf-8"))
    plan = _json(bundle_bytes(plan).decode("utf-8"))
    validate_retained_bundle(bundle, plan=plan)
    images = {table: _rows(image, table) for table, image in bundle["tables"].items()}
    records = _coverage(images)
    witnesses = []
    for record, (_, key, raw) in zip(records, images["source_coverage_registry"]):
        identity = record["identity"]
        _body_identity(conn, identity)
        body = record["body"]
        if body["scope"] == ["full_body"] or body["retained_snapshot"] is not None:
            scope = list(BODY_CATEGORY_INPUTS)
        else:
            scope = body["scope"]
        categories = {}
        for category in scope:
            categories[category] = [
                _body_rows(conn, table, columns, f"{column}=?", (identity["unit_id"],), order)
                for table, columns, column, order in BODY_CATEGORY_INPUTS[category]]
            if category == "abilities":
                # profile.load_unit_dsl validates EVERY non-null payload before
                # filtering its faction. Bind that whole validation dependency,
                # including shared stratagem/enhancement DSL, not just owned rows.
                from engines.simulator.dsl import parse_db_payload
                for table in ("abilities", "stratagems", "enhancements"):
                    image = _body_rows(conn, table, "id,effect_dsl_json,dsl_status",
                                       "effect_dsl_json IS NOT NULL", (), "rowid")
                    for row in image["rows"]:
                        if row[1][0] != "text":
                            raise ValueError("Consumed DSL payload must be text")
                        parse_db_payload(row[1][1])
                    categories[category].append(image)
        if body["scope"] == ["full_body"] or body["retained_snapshot"] is not None:
            if not categories["models"][0]["rows"]:
                raise ValueError("Full/retained body witness requires model rows")
        witnesses.append({"identity_key": key, "record_sha256": hashlib.sha256(raw.encode("utf-8")).hexdigest(),
                          "identity": identity, "categories": categories})
    # Detach all caller-owned objects, preserving raw strings inside witnesses.
    return _json(bundle_bytes({"schema_version": 1, "purpose": "accepted_body_drift_only",
                               "records": witnesses}).decode("utf-8"))


def validate_body_witnesses(conn: sqlite3.Connection, *, bundle: dict[str, Any],
                            plan: dict[str, Any], witnesses: dict[str, Any],
                            expected_sha256: str) -> None:
    """Reject any certified category/identity drift; never refresh its witness."""
    _digest(expected_sha256)
    expected = bundle_bytes(witnesses)
    if hashlib.sha256(expected).hexdigest() != expected_sha256:
        raise ValueError("External body witness digest mismatch")
    # Revalidates ALL retained inventory/history before an equal-body shortcut.
    actual = capture_body_witnesses(conn, bundle=bundle, plan=plan)
    if bundle_bytes(actual) != expected:
        raise ValueError("Accepted body category/identity witness changed; reviewed replacement required")


def capture_localized_witnesses(conn: sqlite3.Connection, *, bundle: dict[str, Any],
                                plan: dict[str, Any], bindings: dict[str, str]) -> dict[str, Any]:
    """Bind localized projections separately; no new Chinese semantic claim.

    Nonempty declared body scopes conservatively require the complete localized
    consumer closure, including explicit absent detail rows and row ordering.
    Bindings authenticate executable projection code and its source policy;
    the outer caller also pins Chinese caches, overrides and alias histories.
    """
    from db_compile import ability_localization, blacklibrary
    bindings = dict(bindings)
    required = {str(Path(ability_localization.__file__).resolve()),
                str(ability_localization.POLICY.resolve()),
                str(Path(blacklibrary.__file__).resolve()),
                str(Path(__file__).with_name("blacklibrary_identity.py").resolve()),
                str(Path(__file__).with_name("blacklibrary_identity_bindings.json").resolve())}
    if not required <= set(bindings):
        raise ValueError("Missing required localized projection bindings")
    for path in required:
        _digest(bindings[path])
        if file_digest(Path(path)) != bindings[path]:
            raise ValueError("Localized projection binding changed")
    validate_retained_bundle(bundle, plan=plan)
    rows = {t: _rows(i, t) for t, i in bundle["tables"].items()}
    witnesses = []
    for record in _coverage(rows):
        if not record["body"]["scope"] and record["body"]["retained_snapshot"] is None:
            continue
        uid = record["identity"]["unit_id"]
        _body_identity(conn, record["identity"])
        def optional_rows(table, columns, predicate, args):
            if not source_coverage._exists(conn, table):
                return None
            return _body_rows(conn, table, columns, predicate, args, "rowid")

        detail = optional_rows("unit_zh_detail",
            "canonical_id,name_zh,faction_zh,score,stats_json,abilities_json,weapons_json,intro_json,source",
            "canonical_id=?", (uid,))
        identity = optional_rows("blacklibrary_detail_identity",
            "canonical_id,source_id,source_name_en,source_faction_zh,canonical_name_en,faction_id",
            "canonical_id=?", (uid,))
        names = _body_rows(conn, "units", "id,name_en,faction_id,name_zh", "id=?", (uid,), "rowid")
        glossary = optional_rows("zh_keyword_glossary", "term_en,term_zh,obs", "1=1", ())
        invalidation = optional_rows("official_rule_revisions", "unit_id,source_date", "unit_id=?", (uid,))
        raw = (_query(conn, "SELECT abilities_json FROM unit_zh_detail WHERE canonical_id=?", (uid,))
               if detail is not None else [])
        identity_rows = identity["rows"] if identity is not None else []
        if len(raw) > 1 or len(identity_rows) != len(raw):
            raise ValueError("Localized source identity/presence mismatch")
        if identity_rows:
            actual = identity_rows[0]
            if actual[-2:] != names["rows"][0][1:3]:
                raise ValueError("Localized canonical source identity changed")
        projected = blacklibrary.reviewed_abilities(conn, uid, _json(raw[0][0]) if raw else [])
        witnesses.append({"identity": record["identity"], "detail": detail,
            "source_identity": identity, "names": names, "glossary": glossary,
            "invalidation": invalidation,
            "requires_current_english": source_reconcile.requires_current_english(conn, uid),
            "reviewed_abilities": projected})
    return {"schema_version": 1, "purpose": "localized_drift_only",
            "bindings": bindings, "records": witnesses}


def validate_localized_witnesses(conn: sqlite3.Connection, *, bundle: dict[str, Any],
                                 plan: dict[str, Any], witnesses: dict[str, Any],
                                 expected_sha256: str, bindings: dict[str, str]) -> None:
    _digest(expected_sha256)
    if hashlib.sha256(bundle_bytes(witnesses)).hexdigest() != expected_sha256:
        raise ValueError("External localized witness digest mismatch")
    if bundle_bytes(capture_localized_witnesses(conn, bundle=bundle, plan=plan,
                                               bindings=bindings)) != bundle_bytes(witnesses):
        raise ValueError("Accepted localized category/identity witness changed")


_RECOVERY_DDL = {
    **source_reconcile.METADATA_DDL,
    **source_coverage.METADATA_DDL,
}


def _keyed(image: dict[str, Any] | None, table: str) -> dict[tuple, list]:
    return {tuple(row[i + 1] for i, primary in enumerate(_PRIMARY_KEYS[table]) if primary): row
            for row in _rows(image, table)}


def planned_source_rows(bundle: dict[str, Any], manifests: list[dict]) -> dict[str, list[list]]:
    """Reviewed source delta over exact retained rows; preserve unmentioned bytes.

    A newer retained checkpoint outside the selected manifest is never downgraded
    to an older build. Same-date conflicts reject before any metadata writes.
    """
    tables = {t: _keyed(bundle["tables"][t], t) for t in list(TABLE_COLUMNS)[:3]}

    def adopt(table, values):
        key = tuple(values[i] for i, primary in enumerate(_PRIMARY_KEYS[table]) if primary)
        existing = tables[table].get(key)
        if existing and table == "official_unit_source_revisions" and _json(existing[-1]) != _json(values[-1]):
            raise ValueError("Retained same-date source conflict")
        if existing and (existing[1:] == values or table != "official_rule_revisions"
                         and _json(existing[-1]) == _json(values[-1])):
            return
        rowid = existing[0] if existing else max((r[0] for r in tables[table].values()), default=0) + 1
        tables[table][key] = [rowid, *values]

    final = {}
    for manifest in manifests:
        day = manifest.get("source_date")
        for uid, sources in manifest.get("unit_sources", {}).items():
            raw = json.dumps(sources, ensure_ascii=False)
            adopt("official_unit_source_revisions", [uid, day, raw])
            final[uid] = (day, raw)
    revisions, withdrawals = source_reconcile._translation_revision_changes(manifests)
    rule_rows = tables["official_rule_revisions"]
    final_invalidations = set(manifests[-1].get("invalidate_translation_for", [])) if manifests else set()
    for uid in dict.fromkeys([*revisions, *withdrawals]):
        existing = rule_rows.get((uid,))
        stored = existing[-1] if existing else None
        day = revisions.get(uid)
        withdrawn = stored in withdrawals.get(uid, ())
        if withdrawn and day is None:
            del rule_rows[(uid,)]
        elif day is not None:
            if stored is not None and stored > day and uid in final_invalidations:
                raise ValueError("Retained invalidation is newer than selected target")
            if withdrawn or stored is None or stored <= day:
                adopt("official_rule_revisions", [uid, day])
    for uid, (day, raw) in final.items():
        if any(key[0] == uid and key[1] > day for key in tables["official_unit_source_revisions"]):
            raise ValueError("Retained source checkpoint is newer than selected target")
        adopt("official_unit_sources", [uid, raw])
    result = {t: sorted(values.values(), key=lambda row: row[0]) for t, values in tables.items()}
    _sources(result)
    return result


def verify_source_rows(conn: sqlite3.Connection, manifests: list[dict]) -> None:
    """Read every final guarded cell after all authorities; no replay/writes."""
    for chain in source_reconcile._compile_rows(manifests):
        key = dict(chain.key)
        rows = _query(conn, f"SELECT {','.join(chain.fields)} FROM {chain.table} WHERE "
                      + " AND ".join(f"{column} IS ?" for column in key), tuple(key.values()))
        expected = tuple(chain.states[-1][field] for field in chain.fields)
        if rows != [expected]:
            raise ValueError(f"Final source row/identity drift: {chain.table}/{key}")


def restore_retained_metadata(conn: sqlite3.Connection, *, bundle: dict[str, Any],
                              plan: dict[str, Any], manifests: list[dict],
                              body_witnesses: dict[str, Any], body_sha256: str,
                              localized_witnesses: dict[str, Any], localized_sha256: str,
                              bindings: dict[str, str]) -> dict[str, int]:
    """Guarded metadata adoption inside a caller transaction, never publication.

    Fixed five-table recovery only. Verify all inventory/history, final guarded
    source cells and accepted English/localized witnesses before a savepoint.
    Exact retained rowids/raw payloads survive; only reviewed source deltas may
    differ. Unexpected candidate keys or contradictory records fail closed.
    """
    if not conn.in_transaction:
        raise ValueError("Metadata adoption requires a caller-owned transaction")
    validate_retained_bundle(bundle, plan=plan)
    verify_source_rows(conn, manifests)
    validate_body_witnesses(conn, bundle=bundle, plan=plan, witnesses=body_witnesses,
                            expected_sha256=body_sha256)
    validate_localized_witnesses(conn, bundle=bundle, plan=plan, witnesses=localized_witnesses,
        expected_sha256=localized_sha256, bindings=bindings)
    expected = planned_source_rows(bundle, manifests)
    for table in list(TABLE_COLUMNS)[3:]:
        expected[table] = _rows(bundle["tables"][table], table)
    images = {t: _image(conn, t) for t in TABLE_COLUMNS}
    # Validate candidate source/coverage histories as entire families, before
    # equality or merging. Missing unmentioned retained rows can be recovered;
    # candidate contradictions or new unconfigured records cannot.
    parsed = {t: _rows(i, t) for t, i in images.items()}
    _sources(parsed)
    _coverage(parsed)
    for uid in _sources(expected):
        if _query(conn, "SELECT id FROM units WHERE id=?", (uid,)) != [(uid,)]:
            raise ValueError("Missing or ambiguous recovered source identity: " + uid)
    for record in _coverage(expected):
        source_coverage._check_identity(conn, record)
    for table, image in images.items():
        wanted = {tuple(r[i + 1] for i, p in enumerate(_PRIMARY_KEYS[table]) if p): r
                  for r in expected[table]}
        for key, row in _keyed(image, table).items():
            target = wanted.get(key)
            if target is None or (row[1:] != target[1:] and
                    (table == "official_rule_revisions" or _json(row[-1]) != _json(target[-1]))):
                raise ValueError("Unexpected candidate metadata/history: " + table)
    expected_present = {table for table, rows in expected.items()
                        if bundle["tables"][table] is not None or rows}
    changed = {}
    _query(conn, "SAVEPOINT retained_adoption")
    try:
        for table, rows in expected.items():
            image = images[table]
            if table not in expected_present:
                if image is not None:
                    _query(conn, f"DROP TABLE {table}")
                    changed[table] = 0
                continue
            if image is None:
                _query(conn, _RECOVERY_DDL[table])
            if image is not None and image["rows"] == rows:
                continue
            _query(conn, f"DELETE FROM {table}")
            for row in rows:
                _query(conn, f"INSERT INTO {table}(rowid,{','.join(TABLE_COLUMNS[table])}) "
                       f"VALUES ({','.join('?' for _ in row)})", tuple(row))
            changed[table] = len(rows)
        final = {t: _image(conn, t) for t in TABLE_COLUMNS}
        for table in TABLE_COLUMNS:
            if (final[table] is not None) != (table in expected_present):
                raise ValueError("Recovered metadata table presence mismatch: " + table)
            if _rows(final[table], table) != expected[table]:
                raise ValueError("Recovered raw metadata/order mismatch")
            retained = bundle["tables"][table]
            if retained is not None and any(final[table][key] != retained[key] for key in ("sql", "columns")):
                raise ValueError("Recovered metadata schema differs from retained schema: " + table)
        _sources({t: _rows(i, t) for t, i in final.items()})
        _coverage({t: _rows(i, t) for t, i in final.items()})
        _query(conn, "RELEASE retained_adoption")
    except BaseException as original:
        try:
            _query(conn, "ROLLBACK TO retained_adoption")
            _query(conn, "RELEASE retained_adoption")
        except BaseException as cleanup:
            original.add_note("Metadata rollback failed: " + repr(cleanup))
        raise
    return changed
