"""One private restored BUILD lifecycle with one final destination publication.

The caller coordinates a quiescent single writer from plan/freeze through
publication. Hash comparisons detect drift, but are not an interprocess lock.
No network, second authority pipeline, active asset promotion or private path
defaults live here. A staged caller invokes this once for its own trial DB.
"""
from __future__ import annotations

import dataclasses
import hashlib
import sqlite3
import sys
import uuid
from pathlib import Path
from typing import Any

from db_compile import retained_metadata as rm, source_coverage, source_reconcile
from db_compile.file_publish import replace_with_retry


_BOOTSTRAP_SHA256 = "29b0838504b1e5e1486646f6dcb4466c46d2c68513bcd06e963e4ed174ae34f7"


class MFMConvergenceError(ValueError):
    """An official price, marker, capture or ledger verification failed."""

    def __init__(self, message: str, *, build=None, restoration=None):
        super().__init__(message)
        self.build = build
        self.restoration = restoration


@dataclasses.dataclass
class RebuildResult:
    ok: bool
    published: bool
    build: Any
    restoration: Any
    verification: dict[str, Any]
    bundle_sha256: str | None
    plan_sha256: str


def _sha(value: Any) -> str:
    return hashlib.sha256(rm.bundle_bytes(value)).hexdigest()


def _config(cfg) -> dict[str, Any]:
    return {field.name: str(value.resolve()) if isinstance(value, Path)
            else list(value) if isinstance(value, tuple) else value
            for field in dataclasses.fields(cfg) for value in (getattr(cfg, field.name),)}


def _tree(path: Path, pattern: str) -> list[str]:
    return sorted(str(p.resolve()) for p in path.glob(pattern) if p.is_file())


def authority_code_paths(root: Path) -> set[Path]:
    """Bounded executable and policy closure for direct and staged rebuilds."""
    package = root / "db_compile"
    paths = {root / name for name in ("corpus_policy.py", "corpus_policy.json",
                                     "corpus_manifest.json", "engines/__init__.py")}
    paths.update(package.glob("*.json"))
    paths.update(p for p in package.glob("*.py") if p.name != "staged_update.py")
    for subdir in ("wiki_compile", "engines/simulator"):
        paths.update((root / subdir).glob("*.py"))
    return paths


def _input_contract(cfg, current_snapshot: Path) -> tuple[set[Path], dict[str, Any]]:
    """Explicit consumed filesystem membership, including optional absences."""
    files = authority_code_paths(Path(__file__).resolve().parent.parent)
    files.update({cfg.terms, cfg.mfm_json, cfg.fp_errata, cfg.fp_rules, cfg.official_zh_map,
                  cfg.blacklibrary_cache, cfg.blacklibrary_details,
                  cfg.blacklibrary_cache.with_name("aliases_history.json"),
                  cfg.blacklibrary_details.with_name("weapon_names_history.json")})
    for path in (cfg.source_reconcile_manifest, cfg.source_reconcile_bootstrap_manifest):
        if path is not None:
            files.add(path)
    files.add(source_reconcile.MANIFEST)
    history = cfg.historical_mfm_snapshot
    if history is None:
        from db_compile.mfm_history import DEFAULT_SNAPSHOT
        history = DEFAULT_SNAPSHOT.resolve()
    trees = {}
    for path, pattern in ((cfg.csv_dir, "*.csv"), (cfg.dsl_payloads, "*.json"),
                          (cfg.refined, "**/*.md"), (current_snapshot, "*"), (history, "*")):
        path = path.resolve()
        members = _tree(path, pattern)
        trees[str(path)] = {"pattern": pattern, "members": members}
        files.update(Path(p) for p in members)
    files.add(history / "manifest.json")
    files.add(history / "space-marines.html")
    return {p.resolve() for p in files}, trees


def _read(path: Path, fn):
    rm._quiescent(path)
    conn = sqlite3.connect(path.resolve().as_uri() + "?mode=ro", uri=True)
    try:
        rm._query(conn, "PRAGMA query_only=ON")
        rm._query(conn, "BEGIN")
        return fn(conn)
    finally:
        rm._close(conn)


def make_plan(cfg, *, retention: dict[str, Any] | None,
              current_snapshot: Path, extra_files: dict[str, str | None] | None = None) -> dict[str, Any]:
    """Prepare a portable explicit plan for caller review, without building.

    Independent retained table/prior pins are supplied by the caller; this does
    not infer missing historical inventories or issue new body declarations.
    Persist and review this observed input plan before a staged run. No D-private
    paths are inferred. Current raw receipts must equal the configured cache.
    """
    from db_compile.mfm_source import load_snapshot
    cfg = dataclasses.replace(cfg)
    snapshot = current_snapshot.resolve(strict=True)
    raw = load_snapshot(snapshot)
    cached = rm._json(cfg.mfm_json.read_text("utf-8")).get("source_snapshot")
    if cached != raw:
        raise ValueError("Configured current MFM cache differs from raw receipts")
    files, trees = _input_contract(cfg, snapshot)
    pins = {str(p): rm.file_digest(p) if p.is_file() else None for p in sorted(files, key=str)}
    if extra_files:
        for p, digest in extra_files.items():
            if not Path(p).is_absolute():
                raise ValueError("Explicit absolute input path required")
            pins[str(Path(p).resolve())] = digest
    bindings = {p: d for p, d in pins.items() if d is not None}
    body = localized = None
    bundle = None
    if retention is not None:
        bundle = rm.freeze_retained_metadata(retention)
        def capture(conn):
            return (rm.capture_body_witnesses(conn, bundle=bundle, plan=retention),
                    rm.capture_localized_witnesses(conn, bundle=bundle, plan=retention, bindings=bindings))
        body, localized = _read(Path(retention["prior_path"]), capture)
    return {"schema_version": 1, "config": _config(cfg), "files": pins, "trees": trees,
            "current_snapshot": str(snapshot), "retention": retention,
            "body_witnesses": body, "body_sha256": _sha(body) if body is not None else None,
            "localized_witnesses": localized,
            "localized_sha256": _sha(localized) if localized is not None else None,
            "bundle_sha256": _sha(bundle) if bundle is not None else None,
            "coverage_delta": None}


def retention_from_local_prior(path: Path) -> dict[str, Any]:
    """Bind the observed inventory of a quiescent local prior."""
    path = path.resolve(strict=True)
    digest = rm.file_digest(path)
    expected = _read(path, lambda c: {table: None if (image := rm._image(c, table)) is None
                                      else rm.table_digest(image) for table in rm.TABLE_COLUMNS})
    if rm.file_digest(path) != digest:
        raise ValueError("Retained prior changed while recording its inventory")
    return {"schema_version": 1, "prior_path": str(path), "prior_sha256": digest,
            "expected_tables": expected}


def default_plan(cfg) -> dict[str, Any] | None:
    """Return the local pinned plan, or None for a pre-snapshot MFM cache.

    Observed local inventory is not independent historical acceptance evidence.
    Current-format caches require matching raw receipts. A retained newer checkpoint
    requires the caller's selected explicit target rather than a silent downgrade.
    """
    cache = rm._json(cfg.mfm_json.read_text("utf-8"))
    if "source_snapshot" not in cache and isinstance(cache.get("factions"), dict) and "fetched_at" in cache:
        return None
    snapshot = cache.get("source_snapshot")
    if not snapshot:
        raise ValueError("Restored BUILD requires current raw MFM receipts; use --no-restore for raw import")
    # Snapshot metadata records its original downloaded directory in each page.
    # Callers without that portable hint supply an explicit --authority-plan.
    parent = cfg.mfm_json.parent / "snapshots"
    matches = []
    from db_compile.mfm_source import load_snapshot
    for manifest in parent.glob("*/manifest.json"):
        if rm._json(manifest.read_text("utf-8")).get("fetched_at") == snapshot["fetched_at"]:
            if load_snapshot(manifest.parent) == snapshot:
                matches.append(manifest.parent)
    if len(matches) != 1:
        raise ValueError("Unique current MFM raw snapshot required; supply an explicit authority plan")
    retention = retention_from_local_prior(cfg.db) if cfg.db.exists() else None
    return make_plan(cfg, retention=retention, current_snapshot=matches[0])


def config_from_plan(plan):
    """Decode the complete absolute BUILD configuration supplied by a plan."""
    from db_compile.update import UpdateConfig

    fields = dataclasses.fields(UpdateConfig)
    values = plan.get("config") if isinstance(plan, dict) else None
    rm._object(values, {field.name for field in fields}, "authority plan configuration")
    config = {}
    for field in fields:
        value = values[field.name]
        if field.type in ("Path", "Optional[Path]"):
            if field.type == "Optional[Path]" and value is None:
                continue
            if not isinstance(value, str) or not Path(value).is_absolute():
                raise ValueError(f"Authority plan {field.name} must be an absolute path")
            value = Path(value)
        elif field.name == "categories":
            if not isinstance(value, list) or any(not isinstance(item, str) for item in value):
                raise ValueError("Authority plan categories must be a list of strings")
            value = tuple(value)
        elif type(value) is not bool:
            raise ValueError(f"Authority plan {field.name} must be a boolean")
        config[field.name] = value
    return UpdateConfig(**config)


def _check_inputs(cfg, plan) -> None:
    rm._object(plan, {"schema_version", "config", "files", "trees", "current_snapshot", "retention",
        "body_witnesses", "body_sha256", "localized_witnesses", "localized_sha256",
        "bundle_sha256", "coverage_delta"}, "authority plan")
    if type(plan["schema_version"]) is not int or plan["schema_version"] != 1 or plan["config"] != _config(cfg):
        raise ValueError("Authority plan configuration mismatch")
    snapshot = Path(plan["current_snapshot"])
    if not snapshot.is_absolute():
        raise ValueError("Current MFM snapshot must be absolute")
    if not isinstance(plan["files"], dict):
        raise ValueError("Authority plan requires an input fingerprint map")
    required, trees = _input_contract(cfg, snapshot)
    if plan["trees"] != trees or not {str(p) for p in required} <= set(plan["files"]):
        raise ValueError("Unmentioned authority input/module membership")
    for text, expected in plan["files"].items():
        path = Path(text)
        if not path.is_absolute():
            raise ValueError("Authority inputs must be absolute")
        if expected is None:
            if path.exists():
                raise ValueError("Previously absent authority input appeared: " + text)
        else:
            rm._digest(expected)
            if not path.is_file() or rm.file_digest(path) != expected:
                raise ValueError("Authority input fingerprint changed: " + text)
    if plan["retention"] is not None:
        prior = rm._plan(plan["retention"])
        rm._quiescent(prior)
        if rm.file_digest(prior) != plan["retention"]["prior_sha256"]:
            raise ValueError("Retained prior changed")


def _manifests(cfg) -> list[dict]:
    selected = cfg.source_reconcile_manifest or source_reconcile.MANIFEST
    target = rm._json(selected.read_text("utf-8"))
    manifests = source_reconcile._ordered_manifests(target, None)
    source_reconcile._compile_rows(manifests)
    if cfg.source_reconcile_bootstrap_manifest is not None:
        raw = cfg.source_reconcile_bootstrap_manifest.read_bytes()
        if hashlib.sha256(raw).hexdigest() != _BOOTSTRAP_SHA256:
            raise ValueError("Reviewed September 14 bootstrap fingerprint changed")
        bootstrap = rm._json(raw.decode("utf-8"))
        if bootstrap != manifests[0] or len(manifests) < 2:
            raise ValueError("Explicit bootstrap must equal the selected envelope's first reviewed revision")
    return manifests


def _projection_patches(manifests, payload_dir):
    """Identify derived ability patches backed by the same guarded detachment edit."""
    from db_compile.dsl_apply import _fingerprint

    ability_ids = {patch["key"]["id"] for manifest in manifests for patch in manifest["patches"]
                   if patch["table"] == "abilities"}
    materialized = {}
    for path in sorted(payload_dir.glob("*.json")):
        for entry in rm._json(path.read_text("utf-8"))["entries"]:
            if entry["id"] in ability_ids and entry.get("materialize"):
                if entry["id"] in materialized:
                    raise ValueError(f"Duplicate projected source patch: {entry['id']}")
                materialized[entry["id"]] = entry
    derived = {}
    effective = []
    for manifest in manifests:
        detachments = {p["key"]["id"]: p for p in manifest["patches"] if p["table"] == "detachments"}
        patches = []
        for patch in manifest["patches"]:
            uid = patch["key"].get("id")
            entry = materialized.get(uid) if patch["table"] == "abilities" else None
            if entry is None:
                patches.append(patch)
                continue
            materialization = entry["materialize"]
            source_id = materialization.get("from_id")
            parent = detachments.get(source_id)
            if (materialization != {"from_table": "detachments", "from_id": source_id,
                                    "from_column": "rule_text"}
                    or parent is None or uid in derived
                    or any(patch[state] is None or parent[state] is None
                           or patch[state] != {"text_zh": parent[state].get("rule_text")}
                           for state in ("from", "to"))
                    or any(patch.get(key) != parent.get(key) for key in ("source", "additional_sources"))):
                raise ValueError(f"Projected source patch lacks an identical canonical guard: {uid}")
            text = patch["to"]["text_zh"]
            pin = entry.get("provenance", {}).get("text_sha256")
            # The DSL stage deletes this derivative when its effects describe the old text.
            derived[uid] = [] if entry["effects"] and pin and _fingerprint(text) != pin else [(text,)]
        effective.append({**manifest, "patches": patches})
    return effective, derived


def _prior_contract(conn) -> dict[str, Any]:
    # Exact identity/faction order and archive serialization, not body promotion.
    units = rm._query(conn, "SELECT id,name_en,faction_id,keywords_json FROM units ORDER BY rowid")
    identities = [[uid, name, faction, rm._json(raw).get("faction_keywords") if raw is not None else None]
                  for uid, name, faction, raw in units]
    archive = (rm._query(conn, "SELECT * FROM source_archived_units ORDER BY rowid")
               if source_coverage._exists(conn, "source_archived_units") else [])
    return {"identities": identities, "archive": [list(r) for r in archive]}


def _verify_final(conn, cfg, snapshot, manifests, build, prior_contract, *, derived=None) -> dict[str, Any]:
    from db_compile.mfm_source import verify_ledger
    from db_compile import mfm, mfm_sync, mfm_history
    rm.verify_source_rows(conn, manifests)
    for uid, expected in (derived or {}).items():
        rows = rm._query(conn, "SELECT owner_id,text_zh FROM abilities WHERE id=?", (uid,))
        actual = [(text,) for owner, text in rows if owner is None]
        if len(actual) != len(rows):
            raise ValueError(f"Derived detachment ability identity drift: {uid}")
        if actual != expected:
            raise ValueError(f"Derived detachment ability drift: {uid}")
    ledger = verify_ledger(cfg.db, snapshot, connection=conn)
    if not ledger["equal"] or ledger["source_rows"] == 0:
        raise MFMConvergenceError("Complete current MFM ledger/source/capture drift")
    factions = mfm_sync.operational_factions(snapshot)
    prices = mfm.check_points(cfg.db, factions, connection=conn, source_snapshot=snapshot)
    unexpected = [row for row in prices["context_unmatched"]
                  if not mfm_sync._reviewed_context_gap(conn, factions, row)]
    if (prices["diffs"] or prices["db_missing_tiers"] or prices["db_extra_tiers"]
            or prices["db_unparsed"] or prices["db_context_diffs"] or unexpected
            or prices["compared"] == 0):
        raise MFMConvergenceError("Current MFM projection did not converge")
    enhancement = mfm_sync._enhancements(conn, snapshot)
    if enhancement["changes"]:
        raise MFMConvergenceError("Current enhancement ledger projection drift")
    # Reuse the exact independently approved matcher, including chapter and
    # conditional price handling, to compute the complete current marker set.
    selected, _, _ = mfm._canonical_rows(conn, factions, snapshot)
    matched = {uid: rows for fid, name, uid, _, _, rows, _ in selected
               if mfm._base_prices(rows, f"{fid}/{name}")}
    for uid, raw in rm._query(conn, "SELECT id,points_json FROM units"):
        data = rm._json(raw)
        marker = data.get("mfm", {}).get("current")
        capture_key = "fetched_at" if uid in matched else "checked_at"
        if marker is not (uid in matched) or data.get("mfm", {}).get(capture_key) != snapshot["fetched_at"]:
            raise MFMConvergenceError("Current MFM marker/capture drift: " + uid)
        if uid in matched:
            tiers = [{"tier": tier, "models": models, "cost": cost} for tier, models, cost in matched[uid]]
            if data["mfm"].get("tiers") != tiers:
                raise MFMConvergenceError("Current MFM complete tiers drift: " + uid)
    bindings = rm._json(mfm_history.BINDINGS.read_text("utf-8"))
    historical = build.historical_prices
    reviewed = {binding["canonical"]["id"]: binding for binding in bindings["records"]}
    present = {uid for uid in reviewed if rm._query(conn, "SELECT id FROM units WHERE id=?", (uid,))}
    restored, newer = set(historical["restored"]), set(historical["newer_current"])
    if present:
        if mfm_history._verified_source(cfg.historical_mfm_snapshot or mfm_history.DEFAULT_SNAPSHOT, bindings) is None:
            suffix = (": historical snapshot not present at pin time"
                      if cfg.historical_mfm_snapshot is None else "")
            raise MFMConvergenceError("Historical MFM receipts unavailable" + suffix)
        if historical["status"] != "verified" or restored & newer or restored | newer != present:
            raise MFMConvergenceError("Historical MFM required restoration unavailable")
    elif restored or newer or historical["status"] != "not_applicable":
        raise MFMConvergenceError("Historical MFM report has no matching canonical rows")
    for uid in present:
        actual = mfm_history._identity(conn, reviewed[uid])
        if uid in newer:
            if uid not in matched:
                raise MFMConvergenceError("Historical MFM newer projection missing from current snapshot: " + uid)
        else:
            expected = mfm_history._historical_payload(reviewed[uid])
            expected["mfm"]["checked_at"] = snapshot["fetched_at"]
            if actual != expected:
                raise MFMConvergenceError("Historical price/identity projection drift: " + uid)
    if prior_contract is not None:
        actual = _prior_contract(conn)
        if actual != prior_contract:
            raise ValueError("Retained canonical identity/faction/archive changed")
    if rm._query(conn, "PRAGMA integrity_check") != [("ok",)]:
        raise ValueError("Candidate integrity check failed")
    return {"ledger": ledger, "compared": prices["compared"], "current_markers": len(matched),
            "historical": build.historical_prices, "context_unmatched": prices["context_unmatched"],
            "source_cells": sum(len(p["to"]) for m in manifests for p in m["patches"]) + len(derived or {}),
            "derived_source_projections": sorted(derived or {})}


def rebuild_with_authorities(cfg, *, plan, retained_bundle=None) -> RebuildResult:
    """Build privately, restore once, adopt guarded metadata, publish once.

    Ordinary failures raise without publication; required-stage report failures
    return ok=False. BaseException/KeyboardInterrupt preserve their original
    cause. Every owned handle closes before replace. The caller must serialize
    destination writers for the complete call, including final os.replace.
    """
    from db_compile.build import build_database
    from db_compile.update import restore_authority_layers
    from db_compile.mfm_source import load_snapshot
    cfg = dataclasses.replace(cfg)
    plan = rm._json(rm.bundle_bytes(plan).decode("utf-8"))
    _check_inputs(cfg, plan)
    target = cfg.db.resolve()
    rm._quiescent(target)
    original = rm.file_digest(target) if target.is_file() else None
    retention = plan["retention"]
    prior = Path(retention["prior_path"]) if retention is not None else None
    if retention is None and (original is not None or retained_bundle is not None):
        raise ValueError("Existing destination or retained bundle requires an explicit retention plan")
    bundle = rm.freeze_retained_metadata(retention) if retention is not None else None
    if retained_bundle is not None and rm.bundle_bytes(retained_bundle) != rm.bundle_bytes(bundle):
        raise ValueError("Retained bundle differs from the frozen prior")
    if bundle is not None and _sha(bundle) != plan["bundle_sha256"]:
        raise ValueError("Retained bundle external pin mismatch")
    prior_contract = _read(prior, _prior_contract) if prior is not None else None
    manifests = _manifests(cfg)
    effective, derived = (_projection_patches(manifests, cfg.dsl_payloads)
                          if cfg.source_reconcile_bootstrap_manifest is not None else (manifests, {}))
    snapshot = load_snapshot(Path(plan["current_snapshot"]))
    if rm._json(cfg.mfm_json.read_text("utf-8")).get("source_snapshot") != snapshot:
        raise ValueError("Current source receipts/cache changed")
    candidate = target.with_name("." + target.name + ".authority-" + uuid.uuid4().hex + ".sqlite")
    private = dataclasses.replace(cfg, db=candidate, offline=True)
    created_dirs = []
    published = False
    try:
        missing_dirs = []
        for directory in (target.parent, *target.parent.parents):
            if directory.is_dir():
                break
            missing_dirs.append(directory)
        for directory in reversed(missing_dirs):
            try:
                directory.mkdir()
            except FileExistsError:
                if not directory.is_dir():
                    raise
            else:
                created_dirs.append(directory)
        build = build_database(private.csv_dir, candidate, private.terms,
            historical_mfm_snapshot=private.historical_mfm_snapshot,
            **({"prior_db_path": prior} if prior is not None else {}))
        if not build.row_counts.get("units") or build.missing_csv or build.skipped or build.unreconciled():
            raise ValueError("Fresh CSV accounting failed")
        restoration = restore_authority_layers(private)
        if not restoration.ok:
            return RebuildResult(False, False, build, restoration, {}, _sha(bundle) if bundle else None, _sha(plan))
        conn = sqlite3.connect(candidate.as_uri() + "?mode=rw", uri=True)
        try:
            rm._query(conn, "BEGIN IMMEDIATE")
            verified = _verify_final(conn, private, snapshot, effective, build, prior_contract, derived=derived)
            if retention is not None:
                verified["adoption"] = rm.restore_retained_metadata(conn, bundle=bundle, plan=retention,
                    manifests=effective, body_witnesses=plan["body_witnesses"], body_sha256=plan["body_sha256"],
                    localized_witnesses=plan["localized_witnesses"], localized_sha256=plan["localized_sha256"],
                    bindings={p: d for p, d in plan["files"].items() if d is not None})
            if plan["coverage_delta"] is not None:
                delta = plan["coverage_delta"]
                rm._object(delta, {"manifest", "expected_records"}, "coverage delta")
                declared = source_coverage.validate_manifest(delta["manifest"])
                if any(r["body"]["scope"] or r["body"]["retained_snapshot"] is not None
                       for r in declared["records"]):
                    raise ValueError("New body declaration needs separately reviewed candidate/source witnesses")
                verified["coverage_delta"] = source_coverage.apply_coverage(
                    conn, declared, expected_records=delta["expected_records"])
            coverage_rows = {table: rm._rows(rm._image(conn, table), table) for table in source_coverage.METADATA_DDL}
            for record in rm._coverage(coverage_rows):
                source_coverage._check_identity(conn, record)
            _verify_final(conn, private, snapshot, effective, build, prior_contract, derived=derived)
            conn.commit()
        except MFMConvergenceError as error:
            error.build = build
            error.restoration = restoration
            raise
        finally:
            rm._close(conn)
        rm._quiescent(candidate)
        _check_inputs(cfg, plan)
        rm._quiescent(target)
        if (rm.file_digest(target) if target.is_file() else None) != original:
            raise ValueError("Destination changed during private BUILD")
        result = RebuildResult(True, True, build, restoration, verified,
                               _sha(bundle) if bundle is not None else None, _sha(plan))
        replace_with_retry(candidate, target)
        published = True
        return result
    finally:
        try:
            unwinding = sys.exception()
            for path in (candidate, candidate.with_suffix(".tmp.sqlite")):
                try:
                    path.unlink(missing_ok=True)
                except BaseException as exc:
                    if unwinding is not None:
                        unwinding.add_note("Private candidate cleanup failed: " + repr(exc))
                    else:
                        raise
        finally:
            if not published:
                unwinding = sys.exception()
                for directory in reversed(created_dirs):
                    try:
                        directory.rmdir()
                    except FileNotFoundError:
                        pass
                    except BaseException as exc:
                        if unwinding is not None:
                            unwinding.add_note("Private destination directory cleanup failed: " + repr(exc))
                        else:
                            raise
