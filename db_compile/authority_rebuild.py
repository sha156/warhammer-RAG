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

from db_compile import retained_metadata as rm, source_reconcile
from db_compile.file_publish import replace_with_retry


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


def _input_contract(cfg, current_snapshot: Path) -> tuple[set[Path], dict[str, Any]]:
    """Explicit consumed filesystem membership, including optional absences.

    The bounded module/JSON package closure is intentionally conservative. It
    includes executable authority/parser dependencies without editing the staged
    updater; the staged caller may supply a tighter separately reviewed closure.
    """
    root = Path(__file__).resolve().parent.parent
    package = root / "db_compile"
    files = {cfg.terms, cfg.mfm_json, cfg.fp_errata, cfg.fp_rules, cfg.official_zh_map,
             cfg.blacklibrary_cache, cfg.blacklibrary_details,
             cfg.blacklibrary_cache.with_name("aliases_history.json"),
             cfg.blacklibrary_details.with_name("weapon_names_history.json"),
             root / "corpus_policy.py", root / "corpus_policy.json", root / "corpus_manifest.json"}
    files.update(package.glob("*.json"))
    files.update(p for p in package.glob("*.py") if p.name != "staged_update.py")
    for subdir in ("wiki_compile", "engines/simulator"):
        files.update((root / subdir).glob("*.py"))
    files.add(root / "engines/__init__.py")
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


def default_plan(cfg) -> dict[str, Any]:
    """Local old390-compatible BUILD plan; explicit plans govern staged claims.

    Observed local inventory is not independent historical acceptance evidence.
    Missing/corrupt current history still rejects. A retained newer checkpoint
    requires the caller's selected explicit target rather than a silent downgrade.
    """
    cache = rm._json(cfg.mfm_json.read_text("utf-8"))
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
    retention = None
    if cfg.db.exists():
        expected = _read(cfg.db, lambda c: {t: None if (i := rm._image(c, t)) is None
                                            else rm.table_digest(i) for t in rm.TABLE_COLUMNS})
        retention = {"schema_version": 1, "prior_path": str(cfg.db.resolve()),
                     "prior_sha256": rm.file_digest(cfg.db), "expected_tables": expected}
    return make_plan(cfg, retention=retention, current_snapshot=matches[0])


def _check_inputs(cfg, plan) -> None:
    rm._object(plan, {"schema_version", "config", "files", "trees", "current_snapshot", "retention",
        "body_witnesses", "body_sha256", "localized_witnesses", "localized_sha256",
        "bundle_sha256", "coverage_delta"}, "authority plan")
    if type(plan["schema_version"]) is not int or plan["schema_version"] != 1 or plan["config"] != _config(cfg):
        raise ValueError("Authority plan configuration mismatch")
    required, trees = _input_contract(cfg, Path(plan["current_snapshot"]))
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
        bootstrap = rm._json(cfg.source_reconcile_bootstrap_manifest.read_text("utf-8"))
        if bootstrap != manifests[0] or len(manifests) < 2:
            raise ValueError("Explicit bootstrap must equal the selected envelope's first reviewed revision")
    return manifests


def _prior_contract(conn) -> dict[str, Any]:
    # Exact identity/faction order and archive serialization, not body promotion.
    units = rm._query(conn, "SELECT id,name_en,faction_id,keywords_json FROM units ORDER BY rowid")
    identities = [[uid, name, faction, rm._json(raw)["faction_keywords"]] for uid, name, faction, raw in units]
    archive = rm._query(conn, "SELECT * FROM source_archived_units ORDER BY rowid")
    return {"identities": identities, "archive": [list(r) for r in archive]}


def _verify_final(conn, cfg, snapshot, manifests, build, prior_contract) -> dict[str, Any]:
    from db_compile.mfm_source import verify_ledger
    from db_compile import mfm, mfm_sync, mfm_history
    rm.verify_source_rows(conn, manifests)
    ledger = verify_ledger(cfg.db, snapshot, connection=conn)
    if not ledger["equal"] or ledger["source_rows"] == 0:
        raise ValueError("Complete current MFM ledger/source/capture drift")
    factions = mfm_sync.operational_factions(snapshot)
    prices = mfm.check_points(cfg.db, factions, connection=conn, source_snapshot=snapshot)
    unexpected = [row for row in prices["context_unmatched"]
                  if not mfm_sync._reviewed_context_gap(conn, factions, row)]
    if (prices["diffs"] or prices["db_missing_tiers"] or prices["db_extra_tiers"]
            or prices["db_unparsed"] or prices["db_context_diffs"] or unexpected
            or prices["compared"] == 0):
        raise ValueError("Current MFM projection did not converge")
    enhancement = mfm_sync._enhancements(conn, snapshot)
    if enhancement["changes"]:
        raise ValueError("Current enhancement ledger projection drift")
    # Reuse the exact independently approved matcher, including chapter and
    # conditional price handling, to compute the complete current marker set.
    selected, _, _ = mfm._canonical_rows(conn, factions, snapshot)
    matched = {uid for fid, name, uid, _, _, rows, _ in selected
               if mfm._base_prices(rows, f"{fid}/{name}")}
    for uid, raw in rm._query(conn, "SELECT id,points_json FROM units"):
        data = rm._json(raw)
        marker = data.get("mfm", {}).get("current")
        capture_key = "fetched_at" if uid in matched else "checked_at"
        if marker is not (uid in matched) or data.get("mfm", {}).get(capture_key) != snapshot["fetched_at"]:
            raise ValueError("Current MFM marker/capture drift: " + uid)
    bindings = rm._json(mfm_history.BINDINGS.read_text("utf-8"))
    if mfm_history._verified_source(cfg.historical_mfm_snapshot or mfm_history.DEFAULT_SNAPSHOT, bindings) is None:
        raise ValueError("Historical MFM receipts unavailable")
    if build.historical_prices.get("status") == "unavailable":
        raise ValueError("Historical MFM required restoration unavailable")
    for binding in bindings["records"]:
        uid = binding["canonical"]["id"]
        if uid not in build.historical_prices.get("restored", []):
            continue
        actual = mfm_history._identity(conn, binding)
        expected = mfm_history._historical_payload(binding)
        expected["mfm"]["checked_at"] = snapshot["fetched_at"]
        if actual != expected:
            raise ValueError("Historical price/identity projection drift: " + uid)
    if prior_contract is not None:
        actual = _prior_contract(conn)
        if actual != prior_contract:
            raise ValueError("Retained canonical identity/faction/archive changed")
    if rm._query(conn, "PRAGMA integrity_check") != [("ok",)]:
        raise ValueError("Candidate integrity check failed")
    return {"ledger": ledger, "compared": prices["compared"], "current_markers": len(matched),
            "historical": build.historical_prices, "context_unmatched": prices["context_unmatched"],
            "source_cells": sum(len(p["to"]) for m in manifests for p in m["patches"])}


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
    bundle = (rm.freeze_retained_metadata(retention) if retained_bundle is None and retention is not None
              else retained_bundle)
    if retention is not None:
        rm.validate_retained_bundle(bundle, plan=retention)
        if _sha(bundle) != plan["bundle_sha256"]:
            raise ValueError("Retained bundle external pin mismatch")
    elif bundle is not None:
        raise ValueError("Retained bundle requires explicit retention plan")
    prior_contract = _read(prior, _prior_contract) if prior is not None else None
    manifests = _manifests(cfg)
    snapshot = load_snapshot(Path(plan["current_snapshot"]))
    if rm._json(cfg.mfm_json.read_text("utf-8")).get("source_snapshot") != snapshot:
        raise ValueError("Current source receipts/cache changed")
    candidate = target.with_name("." + target.name + ".authority-" + uuid.uuid4().hex + ".sqlite")
    private = dataclasses.replace(cfg, db=candidate, offline=True)
    target.parent.mkdir(parents=True, exist_ok=True)
    try:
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
            verified = _verify_final(conn, private, snapshot, manifests, build, prior_contract)
            if retention is not None:
                verified["adoption"] = rm.restore_retained_metadata(conn, bundle=bundle, plan=retention,
                    manifests=manifests, body_witnesses=plan["body_witnesses"], body_sha256=plan["body_sha256"],
                    localized_witnesses=plan["localized_witnesses"], localized_sha256=plan["localized_sha256"],
                    bindings={p: d for p, d in plan["files"].items() if d is not None})
            if plan["coverage_delta"] is not None:
                from db_compile.source_coverage import apply_coverage
                delta = plan["coverage_delta"]
                rm._object(delta, {"manifest", "expected_records"}, "coverage delta")
                if any(r["body"]["scope"] or r["body"]["retained_snapshot"] is not None
                       for r in delta["manifest"]["records"]):
                    raise ValueError("New body declaration needs separately reviewed candidate/source witnesses")
                verified["coverage_delta"] = apply_coverage(conn, delta["manifest"], expected_records=delta["expected_records"])
            _verify_final(conn, private, snapshot, manifests, build, prior_contract)
            conn.commit()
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
        return result
    finally:
        unwinding = sys.exception()
        for path in (candidate, candidate.with_suffix(".tmp.sqlite")):
            try:
                if path.exists():
                    path.unlink()
            except BaseException as exc:
                if unwinding is not None:
                    unwinding.add_note("Private candidate cleanup failed: " + repr(exc))
                else:
                    raise
