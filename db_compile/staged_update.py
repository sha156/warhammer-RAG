"""Confined pending-review update trials, with no publication entry point.

Both the retained baseline and the mutable trial are independent copies; their
ledger records original paths and bytes. The optional copied build rehearsal
does not restore authority layers, fetch sources or publish. List preparation
can separately capture one sanitized inventory. None of these boundaries is a
successful complete update trial. ``run_staged_update`` separately executes
the full retained offline authority pipeline on independent private copies.
"""
from __future__ import annotations

import hashlib
import json
import os
import shutil
import sqlite3
import stat
import subprocess
import sys
from contextlib import closing
from dataclasses import asdict, dataclass, fields
from datetime import datetime, timezone
from pathlib import Path, PureWindowsPath
from typing import Any, Iterable, Protocol


ACTIVE_ASSETS = {
    "db": "db/wh40k.sqlite",
    "mfm_json": "db_sources/mfm/mfm_points.json",
    "blacklibrary_cache": "db_sources/blacklibrary/units.json",
}


@dataclass(frozen=True)
class SnapshotInput:
    """One required file or narrowly selected input directory."""

    destination: str
    source: Path


def _reject_links(path: Path) -> None:
    # Path.resolve() alone hides symlinks/junctions, including linked ancestors.
    for part in (path, *path.parents):
        if part.is_symlink():
            raise ValueError(f"Linked path is not allowed: {part}")
        if part.exists():
            info = part.lstat()
            if getattr(info, "st_file_attributes", 0) & stat.FILE_ATTRIBUTE_REPARSE_POINT:
                raise ValueError(f"Reparse path is not allowed: {part}")


def _absolute(path: Path) -> Path:
    result = Path(os.path.abspath(path))
    _reject_links(result)
    return result.resolve()


def _overlap(left: Path, right: Path) -> bool:
    return left == right or left in right.parents or right in left.parents


def _fingerprint(path: Path) -> dict:
    digest = hashlib.sha256()
    size = 0
    with path.open("rb") as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(block)
            size += len(block)
    return {"bytes": size, "sha256": digest.hexdigest()}


def _require_quiescent_sqlite(path: Path) -> None:
    # A hash-identical main file is not a complete DB when committed rows still
    # live in WAL. Pinning requires a quiescent input, never an online backup.
    with path.open("rb") as stream:
        is_sqlite = stream.read(16) == b"SQLite format 3\x00"
    if is_sqlite:
        for suffix in ("-wal", "-shm", "-journal"):
            sidecar = path.with_name(path.name + suffix)
            if sidecar.exists() or sidecar.is_symlink():
                raise ValueError(f"SQLite input is not quiescent: {sidecar}")


def _files(path: Path) -> list[Path]:
    _reject_links(path)
    if path.is_file():
        return [path]
    if not path.is_dir():
        raise FileNotFoundError(path)
    result = []
    for directory, folders, files in os.walk(path, followlinks=False):
        for name in sorted(folders + files):
            item = Path(directory) / name
            _reject_links(item)
            if item.is_file():
                result.append(item)
            elif not item.is_dir():
                raise ValueError(f"Nonregular input is not allowed: {item}")
    return sorted(result)


def _json_bytes(payload: dict) -> bytes:
    return (json.dumps(payload, ensure_ascii=False, indent=2) + "\n").encode("utf-8")


def _write_json(path: Path, payload: dict) -> None:
    path.write_bytes(_json_bytes(payload))


def _output_manifest(stage: Path, final_status: dict | None = None) -> dict:
    entries = [{"path": p.relative_to(stage).as_posix(), **_fingerprint(p)}
               for p in _files(stage) if p != stage / "output-manifest.json"]
    if final_status is not None:
        # Bind the final status bytes, but persist the manifest *before* that
        # status. Failed manifest writes can never leave a pinned status behind.
        data = _json_bytes(final_status)
        for entry in entries:
            if entry["path"] == "run-status.json":
                entry.update(bytes=len(data), sha256=hashlib.sha256(data).hexdigest())
    return {"files": entries, "file_count": len(entries),
            "total_bytes": sum(p["bytes"] for p in entries),
            "excluded_paths": ["output-manifest.json"]}


def pin_inputs(
    inputs: Iterable[SnapshotInput], *, project_root: Path, stage_dir: Path,
    protected_paths: Iterable[Path] = (),
    pending_pipeline: bool = False,
) -> Path:
    """Create a fresh ignored workspace or fail with recoverable evidence.

    ``project_root`` identifies the active checkout being protected. Explicit
    stages must be below its ignored db_sources/staged-updates or
    db_sources/staged-update-owned roots. Additional active paths can be guarded
    without copying them. No previously existing run directory is reused.
    """
    project = _absolute(project_root)
    stage = _absolute(stage_dir)
    allowed = [project / "db_sources" / name
               for name in ("staged-updates", "staged-update-owned")]
    if not any(root in stage.parents for root in allowed):
        raise ValueError("Stage directory must be below an ignored staged-update root")
    for parent in stage.parents:
        if parent in allowed:
            break
        if any((parent / marker).exists() for marker in (
                "run-status.json", "input-manifest.json", "output-manifest.json")):
            raise ValueError("Stage directory is inside earlier run evidence")
    protected = [project / name for name in (
        "db", "data", "data_refined", "data_blacklibrary", "wiki", "wiki_build",
        "local_vector_store", "opt", "archive", "db_compile", "dsl_payloads",
        "db_sources/mfm", "db_sources/blacklibrary", "db_sources/downloads",
        "db_sources/wahapedia", "db_sources/bsdata", "db_sources/release-check-20260930",
    )]
    protected.extend(_absolute(p) for p in protected_paths)
    plan = []
    destinations = []
    for item in inputs:
        relative = Path(item.destination)
        if (not relative.parts or relative.is_absolute() or relative.drive or relative.root
                or any(p in (".", "..") for p in relative.parts)
                or ":" in item.destination
                or any(p.endswith((".", " ")) or PureWindowsPath(p).is_reserved()
                       for p in relative.parts)):
            raise ValueError(f"Unsafe input destination: {item.destination}")
        destination = stage / "baseline" / relative
        if any(_overlap(destination, other) for other in destinations):
            raise ValueError(f"Overlapping input destination: {item.destination}")
        destinations.append(destination)
        source = _absolute(item.source)
        protected.append(source)
        plan.append((relative, source))
    if not plan:
        raise ValueError("A staged snapshot requires explicit inputs")
    if any(_overlap(stage, _absolute(p)) for p in protected):
        raise ValueError("Stage directory overlaps a protected input or output")
    stage.parent.mkdir(parents=True, exist_ok=True)
    _reject_links(stage.parent)
    stage.mkdir(exist_ok=False)
    status = {"status": "failed_incomplete" if pending_pipeline else "pinning_inputs",
              "phase": "pinning_inputs", "publication": False,
              "pipeline_run": False, "started_at": datetime.now(timezone.utc).isoformat()}
    if pending_pipeline:
        status["promotable"] = False
    entries = []
    try:
        _write_json(stage / "run-status.json", status)
        for relative, source in plan:
            files = _files(source)
            if not files:
                raise ValueError(f"Required input directory is empty: {source}")
            for path in files:
                _require_quiescent_sqlite(path)
                target = relative / path.relative_to(source) if source.is_dir() else relative
                entries.append({"source": str(path), "path": target.as_posix(),
                                **_fingerprint(path)})
        _write_json(stage / "input-manifest.json", {
            "files": entries, "file_count": len(entries),
            "total_bytes": sum(e["bytes"] for e in entries),
            "freshness": "Retained local inputs; no new source verification",
        })
        for entry in entries:
            source = Path(entry["source"])
            expected = {key: entry[key] for key in ("bytes", "sha256")}
            for area in ("baseline", "trial"):
                destination = stage / area / entry["path"]
                _reject_links(destination)
                destination.parent.mkdir(parents=True, exist_ok=True)
                _reject_links(source)
                _require_quiescent_sqlite(source)
                _reject_links(destination)
                shutil.copyfile(source, destination)
                if _fingerprint(destination) != expected:
                    raise ValueError(f"Input changed while copying: {source}")
        # Check the whole input set after pinning, not only each individual copy.
        for entry in entries:
            source = Path(entry["source"])
            _reject_links(source)
            _require_quiescent_sqlite(source)
            if _fingerprint(source) != {k: entry[k] for k in ("bytes", "sha256")}:
                raise ValueError(f"Input drift during pinning: {source}")
        if sorted(str(p) for _, src in plan for p in _files(src)) != sorted(
                e["source"] for e in entries):
            raise ValueError("Input file inventory changed during pinning")
        status["status"] = "failed_incomplete" if pending_pipeline else "inputs_pinned_pipeline_not_run"
        status["phase"] = "inputs_pinned_pipeline_not_run"
        _write_json(stage / "output-manifest.json", _output_manifest(stage, status))
        _write_json(stage / "run-status.json", status)
    except BaseException as error:
        # Preserve partial copies even for KeyboardInterrupt/SystemExit. Avoid
        # recording arbitrary exception text, which can contain HTTP credentials.
        status.update(status="failed_incomplete", error_type=type(error).__name__)
        try:
            _write_json(stage / "run-status.json", status)
            _write_json(stage / "output-manifest.json", _output_manifest(stage))
        except BaseException:
            # Do not mask the original error; the initial pinning status remains
            # incomplete if the filesystem cannot accept failure evidence.
            pass
        raise
    return stage


def _verify_retained(stage: Path, selected: list[SnapshotInput]) -> None:
    ledger = json.loads((stage / "input-manifest.json").read_text(encoding="utf-8"))
    for row in ledger["files"]:
        expected = {k: row[k] for k in ("bytes", "sha256")}
        for path in (Path(row["source"]), stage / "baseline" / row["path"]):
            _reject_links(path)
            _require_quiescent_sqlite(path)
            if _fingerprint(path) != expected:
                raise ValueError("Original input or retained baseline drift")
    actual = sorted(str(p) for item in selected for p in _files(_absolute(item.source)))
    if actual != sorted(row["source"] for row in ledger["files"]):
        raise ValueError("Original input membership drift")
    baseline = sorted(p.relative_to(stage / "baseline").as_posix()
                      for p in _files(stage / "baseline"))
    if baseline != sorted(row["path"] for row in ledger["files"]):
        raise ValueError("Retained baseline membership drift")


def _demote_pipeline_result(stage: Path, reason: str) -> None:
    path = stage / "pipeline-result.json"
    if not path.exists():
        return
    result = json.loads(path.read_text(encoding="utf-8"))
    result.update(ok=False, promotable=False, failure_reason=reason,
                  publication=False, pending_review=True)
    _write_json(path, result)


def _database_rows(path: Path) -> dict:
    """Read every actual table/column/row, including tables without a PK."""
    result = {}
    with closing(sqlite3.connect(path.as_uri() + "?mode=ro", uri=True)) as conn:
        if conn.execute("PRAGMA integrity_check").fetchall() != [("ok",)]:
            raise ValueError("Copied SQLite integrity failed")
        for (table,) in conn.execute(
                "SELECT name FROM sqlite_master WHERE type='table' ORDER BY name"):
            quoted = '"' + table.replace('"', '""') + '"'
            columns = [row[1] for row in conn.execute(f"PRAGMA table_info({quoted})")]
            # A multiset retains duplicates and does not invent row identity.
            rows = [dict(zip(columns, row)) for row in conn.execute(f"SELECT * FROM {quoted}")]
            rows.sort(key=lambda r: json.dumps(r, sort_keys=True, ensure_ascii=False))
            result[table] = {"columns": columns, "rows": rows}
    return result


def _review_diff(before: dict, after: dict) -> dict:
    from collections import Counter

    tables = {}
    for name in sorted(before.keys() | after.keys()):
        old, new = before.get(name, {}), after.get(name, {})
        encode = lambda r: json.dumps(r, sort_keys=True, ensure_ascii=False)
        a = Counter(encode(r) for r in old.get("rows", []))
        b = Counter(encode(r) for r in new.get("rows", []))
        removed = [json.loads(r) for r in sorted((a - b).elements())]
        added = [json.loads(r) for r in sorted((b - a).elements())]
        tables[name] = {"before_count": sum(a.values()), "after_count": sum(b.values()),
                        "before_columns": old.get("columns", []),
                        "after_columns": new.get("columns", []),
                        "removed_rows": removed, "added_rows": added}
    # Full old/new rows above are the exact audit, these projections are for
    # review navigation; a price-only ledger row is never a canonical model.
    groups = {
        "identity": ("units", "datasheets", "models", "factions"),
        "price": ("units", "enhancements", "official_mfm_points", "official_mfm_detachments"),
        "Chinese": ("units", "unit_zh_detail", "weapons", "aliases", "detachment_names_zh"),
        "body": ("abilities", "detachments", "stratagems", "enhancements", "unit_zh_detail"),
        "source_history": ("source_archived_units", "official_unit_sources",
                           "official_rule_revisions", "official_unit_source_revisions"),
    }
    return {"tables": tables, "review_groups": groups, "publication": False,
            "pending_review": True, "body_certification": False}


def _authority_worker(stage: Path) -> None:
    """Run only within the copied interpreter import root (called by -I child)."""
    from db_compile import authority_rebuild, retained_metadata, update
    from db_compile.mfm_source import load_snapshot
    from db_compile.mfm_sync import operational_factions
    from db_compile.downloads import DocEntry, diff_category

    trial = stage / "trial"
    spec = json.loads((stage / "trial-config.json").read_text(encoding="utf-8"))
    cfg = update.UpdateConfig(**{
        k: trial / v if k in spec["path_fields"] else v
        for k, v in spec["config"].items()
    })
    results = []
    failure_reason = "Copied offline authority pipeline failed; inspect retained stage evidence"
    aborted_at = None
    try:
        capture = json.loads((stage / "capture-result.json").read_text(encoding="utf-8"))
        # Parse raw bytes again, rather than trusting the captured cache's
        # embedded rows; verify complete raw/cache/operational binding.
        raw = trial / "db_sources/mfm/raw"
        raw_manifest = json.loads((raw / "manifest.json").read_text(encoding="utf-8"))
        import re
        if not raw_manifest.get("pages") or any(
                not re.fullmatch(r"[a-z0-9-]+", slug) for slug in raw_manifest["pages"]):
            raise ValueError("Invalid MFM raw page identity")
        if {p.name for p in raw.glob("*.html")} != {
                slug + ".html" for slug in raw_manifest["pages"]}:
            raise ValueError("MFM raw page membership differs from manifest")
        snapshot = load_snapshot(raw)
        cache = json.loads(cfg.mfm_json.read_text(encoding="utf-8"))
        for slug, meta in raw_manifest["pages"].items():
            if _fingerprint(raw / (slug + ".html")) != {
                    k: meta[k] for k in ("bytes", "sha256")}:
                raise ValueError("Raw MFM byte binding failed")
        if (snapshot != cache.get("source_snapshot") or cache.get("failed")
                or cache.get("parse_broken") or cache.get("fetched_at") != snapshot["fetched_at"]
                or cache["factions"] != json.loads(json.dumps(operational_factions(snapshot)))):
            raise ValueError("Complete MFM raw/cache binding failed")
        _write_json(stage / "mfm-binding.json", {
            "raw_snapshot": _fingerprint(raw / "manifest.json"),
            "cache": _fingerprint(cfg.mfm_json), "pages": len(snapshot["pages"]),
            "rows": sum(len(p["rows"]) for p in snapshot["pages"].values()),
            "captured_at": snapshot["fetched_at"], "effective_date": None,
            "new_capture": capture["new_capture"], "publication": False})
        prior = stage / "baseline/db/wh40k.sqlite"
        before = _database_rows(prior)
        bundle = None
        if spec["retained_bundle"] is None:
            retention = authority_rebuild.retention_from_local_prior(prior)
        else:
            failure_reason = "Retained authority bundle does not match the staged baseline"
            bundle = retained_metadata._json((trial / spec["retained_bundle"]).read_text(encoding="utf-8"))
            retained_metadata.validate_retained_bundle(bundle, plan=bundle["plan"])
            # The source bundle may refer to a prior on another filesystem.
            # Keep its database and table hashes and bind them to our copied prior.
            retention = {**bundle["plan"], "prior_path": str(prior)}
            bundle = {**bundle, "plan": retention}
        plan = authority_rebuild.make_plan(cfg, retention=retention, current_snapshot=raw)
        failure_reason = "Copied private authority rebuild failed; inspect retained stage evidence"
        rebuild = authority_rebuild.rebuild_with_authorities(cfg, plan=plan, retained_bundle=bundle)
        results.append(asdict(update.build_stage_result(cfg, rebuild.build)))
        results.extend(asdict(r) for r in rebuild.restoration.stages)
        aborted_at = rebuild.restoration.aborted_at
        _write_json(stage / "pipeline-progress.json", {"stages": results, "aborted_at": aborted_at})
        if any(not row["ok"] and row["name"] in ("mfm_apply", "stage_mfm_apply") for row in results):
            failure_reason = "mfm_apply failed or rolled back; the staged database cannot be promoted"
            raise RuntimeError(failure_reason)
        if not rebuild.ok or not rebuild.published:
            raise RuntimeError("Copied authority restoration failed")
        failure_reason = "Copied BSData or freshness review failed; inspect retained stage evidence"
        crosscheck = update.stage_crosscheck(cfg)
        results.append(asdict(crosscheck))
        if not crosscheck.ok or crosscheck.detail.get("skipped_files"):
            raise RuntimeError("Copied BSData check failed")
        # Keep the legacy warning for review. The shared rebuild already checks
        # complete ledger, chapter-aware tiers, markers and context convergence.
        results.append(asdict(update.stage_mfm_check(cfg)))
        after = _database_rows(cfg.db)
        _write_json(stage / "database-diff.json", _review_diff(before, after))
        # Retained observation, stage-local baseline; this is not a new fetch
        # and an unchanged filename does not certify the current full body.
        catalogue = json.loads((trial / "db_sources/downloads/catalogue.json").read_text(encoding="utf-8"))
        baseline = json.loads(cfg.manifest.read_text(encoding="utf-8"))["categories"]
        if not isinstance(catalogue.get("documents"), list) or not catalogue["documents"]:
            raise ValueError("No retained freshness observation")
        if len(cfg.categories) != 1:
            raise ValueError("Catalogue must bind exactly one configured category")
        documents = catalogue["documents"]
        if len({d["title"] for d in documents}) != len(documents):
            raise ValueError("Duplicate freshness document identity")
        category = cfg.categories[0]
        freshness = diff_category(category, baseline[category], [DocEntry(**d) for d in documents])
        _write_json(stage / "freshness-review.json", {
            "diff": asdict(freshness), "observed_at": catalogue.get("fetched_at"),
            "new_capture": capture["new_capture"], "baseline_promoted": False,
            "full_current_sources": "Missing current full bodies require separate source review",
            "unbound_current_bodies": [{"title": d["title"], "filename": d["filename"],
                                        "url": d["url"],
                                        "reason": "This trial binds catalogue metadata, not current PDF bytes"}
                                       for d in documents],
            "body_certification": False, "publication": False, "pending_review": True})
        _write_json(stage / "pipeline-result.json", {
            "ok": True, "stages": results, "publication": False, "pending_review": True,
            "promotable": True, "restoration_run": True, "freshness_run": True,
            "authority_verification": rebuild.verification, "authority_plan_sha256": rebuild.plan_sha256,
            "retained_bundle_sha256": rebuild.bundle_sha256})
    except BaseException as error:
        if isinstance(error, authority_rebuild.MFMConvergenceError):
            if error.build is not None:
                results.append(asdict(update.build_stage_result(cfg, error.build)))
            if error.restoration is not None:
                results.extend(asdict(r) for r in error.restoration.stages)
                aborted_at = error.restoration.aborted_at
            _write_json(stage / "pipeline-progress.json", {
                "stages": results, "aborted_at": aborted_at})
            failure_reason = str(error)
        _write_json(stage / "pipeline-result.json", {
            "ok": False, "stages": results, "aborted_at": aborted_at, "error_type": type(error).__name__,
            "failure_reason": failure_reason, "promotable": False,
            "publication": False, "pending_review": True})
        raise


_AUTHORITY_WORKER = r'''
import json, os, sys
from pathlib import Path
sys.stdout.reconfigure(encoding="utf-8")
sys.stderr.reconfigure(encoding="utf-8")
stage = Path(__file__).resolve().parent
trial = stage / "trial"
sys.path.insert(0, str(trial))
reads, writes, denied = set(), set(), set()
runtime = [Path(sys.prefix).resolve(), Path(sys.base_prefix).resolve()]

def confined(value, write=False):
    if isinstance(value, int):
        return
    value = os.fsdecode(value)
    if value.startswith("file:"):
        from urllib.parse import unquote, urlsplit
        value = unquote(urlsplit(value).path)
        if os.name == "nt" and value.startswith("/"):
            value = value[1:]
    path = Path(value).absolute()
    import stat
    for part in (path, *path.parents):
        if part.is_symlink() or (part.exists() and getattr(part.lstat(), "st_file_attributes", 0)
                                 & stat.FILE_ATTRIBUTE_REPARSE_POINT):
            raise RuntimeError("Linked worker path is forbidden")
    path = path.resolve()
    if path == stage or stage in path.parents:
        if write and (path == stage / "baseline" or stage / "baseline" in path.parents):
            raise RuntimeError("Worker may not mutate retained baseline")
        (writes if write else reads).add(str(path))
        return
    if not write and any(path == root or root in path.parents for root in runtime):
        return
    denied.add(str(path))
    raise RuntimeError("Copied pipeline attempted an unconfined path")

def audit(event, args):
    if event in ("socket.connect", "socket.getaddrinfo", "socket.bind", "subprocess.Popen",
                 "os.system", "os.chdir", "os.link", "os.symlink"):
        raise RuntimeError("Network/process/path escape disabled for offline authority trial")
    if event == "open":
        flags = args[2] or 0
        confined(args[0], bool(flags & (os.O_WRONLY | os.O_RDWR | os.O_CREAT | os.O_TRUNC | os.O_APPEND)))
    elif event == "sqlite3.connect":
        confined(args[0], "?mode=ro" not in str(args[0]))
    elif event in ("os.remove", "os.rmdir", "os.mkdir", "os.chmod", "os.truncate", "os.utime", "os.chown"):
        confined(args[0], True)
    elif event in ("os.rename",):
        confined(args[0], True); confined(args[1], True)
    elif event in ("os.listdir", "os.scandir"):
        confined(args[0])

sys.addaudithook(audit)
code = 1
try:
    from db_compile.staged_update import _authority_worker
    _authority_worker(stage)
    code = 0
except BaseException as error:
    # Do not print arbitrary exception text (HTTP paths may contain credentials).
    print(type(error).__name__, flush=True)
finally:
    modules = {name: str(Path(module.__file__).resolve()) for name, module in list(sys.modules.items())
               if getattr(module, "__file__", None) and
               (name == "corpus_policy" or name.startswith(("db_compile", "wiki_compile", "engines", "scripts.fetch_blacklibrary")))}
    if any(trial not in Path(p).parents for p in modules.values()):
        code = 1
    (stage / "access-trace.json").write_text(json.dumps({
        "reads": sorted(reads), "writes": sorted(writes), "project_modules": modules,
        "denied_paths": sorted(denied), "network_allowed": False}, indent=2) + "\n", encoding="utf-8")
sys.exit(code)
'''


_RENDERED_CATALOGUE = "captures/downloads/category.html"


class CatalogueRenderError(RuntimeError):
    """The parent could not render the official downloads page."""


def _catalogue_category(categories: Iterable[str]) -> str:
    categories = tuple(categories)
    if categories != ("warhammer-40000",):
        raise ValueError("Fresh catalogue requires the reviewed 40K category")
    return categories[0]


def _capture_sources(stage: Path) -> None:
    """Capture prices/list and parse the parent-rendered catalogue in the audited child."""
    from urllib.parse import urlsplit
    from db_compile import downloads, mfm_sync
    from db_compile.mfm_source import _Tree
    from scripts.fetch_blacklibrary_snapshot import Snapshot
    import requests

    trial = stage / "trial"
    cache = trial / "db_sources/mfm/mfm_points.json"
    mfm_sync.fetch_cache(cache)
    snapshots = list((cache.parent / "snapshots").iterdir())
    if len(snapshots) != 1:
        raise ValueError("Fresh MFM capture did not produce exactly one snapshot")
    shutil.copytree(snapshots[0], cache.parent / "raw")
    with requests.Session() as session:
        snapshot = Snapshot(stage / "captures/blacklibrary-list", session=session, retries=1)
        units = snapshot.fetch_units()
        if not units:
            raise ValueError("Fresh list is empty")
        snapshot.manifest.update(status="unit_list_only_complete", details_refetched=False)
        snapshot.checkpoint()
        _write_json(trial / "db_sources/blacklibrary/units.json", units)

    spec = json.loads((stage / "trial-config.json").read_text(encoding="utf-8"))
    category = _catalogue_category(spec["config"]["categories"])
    url = downloads.CAT_URL.format(slug=category)
    raw = (stage / _RENDERED_CATALOGUE).read_bytes()
    fingerprint = {"bytes": len(raw), "sha256": hashlib.sha256(raw).hexdigest()}
    if fingerprint != spec["rendered_catalogue"]["raw"]:
        raise ValueError("Rendered catalogue fingerprint mismatch")
    documents, seen = [], set()
    for node in _Tree(raw.decode("utf-8")).root.walk():
        href = node.attrs.get("href", "")
        if node.tag != "a" or not urlsplit(href).path.lower().endswith(".pdf"):
            continue
        parsed = urlsplit(href)
        if (parsed.scheme != "https" or parsed.netloc != "assets.warhammer-community.com"
                or parsed.query or parsed.fragment or parsed.username or parsed.password):
            raise ValueError("Unreviewed catalogue asset URL")
        if href in seen:
            continue
        seen.add(href)
        documents.append(asdict(downloads.DocEntry(
            title=node.text() or downloads._filename_of(href),
            filename=downloads._filename_of(href), url=href)))
    if not documents or len({d["title"] for d in documents}) != len(documents):
        raise ValueError("Fresh catalogue is empty or has duplicate document identities")
    observed_at = spec["rendered_catalogue"]["observed_at"]
    _write_json(trial / "db_sources/downloads/catalogue.json", {
        "fetched_at": observed_at, "documents": documents})
    _write_json(stage / "capture-result.json", {
        "new_capture": True, "fallback_used": False, "details_refetched": False,
        "bsdata_pulled": False, "body_certification": False,
        "downloads": {"url": url, "observed_at": observed_at, "raw": fingerprint,
                      "records": len(documents),
                      "scope": "Browser-rendered catalogue PDF anchors only; no HEAD or PDF bodies"},
        "list": {"records": len(units), "sanitized": True},
        "publication": False, "pending_review": True})


# Identical file/process/link audit to the offline worker, with network enabled
# solely for this separate capture phase. Imported project defaults resolve to
# the copied trial; even reads of active project inputs are rejected.
_CAPTURE_WORKER = (_AUTHORITY_WORKER
    .replace('"socket.connect", "socket.getaddrinfo", "socket.bind", "subprocess.Popen",',
             '"socket.bind", "subprocess.Popen",')
    .replace("from db_compile.staged_update import _authority_worker",
             "from db_compile.staged_update import _capture_sources")
    .replace("    _authority_worker(stage)", "    _capture_sources(stage)")
    .replace('"access-trace.json"', '"capture-access-trace.json"')
    .replace('"network_allowed": False', '"network_allowed": True'))


def run_staged_update(
    cfg, *, project_root: Path, stage_dir: Path, mfm_raw: Path | None = None,
    downloads_catalogue: Path | None = None, protected_paths: Iterable[Path] = (),
    retained_bundle: Path | None = None, candidate_mfm_json: Path | None = None,
    candidate_blacklibrary_cache: Path | None = None,
) -> Path:
    """Rebuild, restore and review retained inputs in an offline private copy.

    Fresh mode renders the catalogue before the audited copied child captures
    prices/list and parses the rendered HTML. Offline mode requires explicit
    retained raw/catalogue inputs. No live update,
    source promotion, BSData pull, detail fetch or model call occurs.
    All warnings remain reviewable. Success means a complete pending-review
    copied trial, never permission to publish or full current-source coverage.
    """
    if cfg.offline and (mfm_raw is None or downloads_catalogue is None):
        raise ValueError("Offline staged update requires raw MFM and catalogue inputs")
    if not cfg.offline and (mfm_raw is not None or downloads_catalogue is not None):
        raise ValueError("Fresh staged update cannot substitute retained capture inputs")
    candidate_caches = {}
    for field, path in (("mfm_json", candidate_mfm_json),
                        ("blacklibrary_cache", candidate_blacklibrary_cache)):
        if path is not None:
            candidate_caches[ACTIVE_ASSETS[field]] = _absolute(path)
    if candidate_caches:
        if not cfg.offline:
            raise ValueError("Candidate caches require an offline staged update")
        root = _absolute(project_root)
        for field, relative in ACTIVE_ASSETS.items():
            if _absolute(getattr(cfg, field)) != root / relative:
                raise ValueError(f"Candidate caches require an active baseline at {root / relative}")
        for path in candidate_caches.values():
            if not path.is_file():
                raise ValueError(f"Candidate cache must be a file: {path}")
    from db_compile.authority_rebuild import authority_code_paths
    from db_compile.mfm_history import DEFAULT_SNAPSHOT

    code_root = Path(__file__).resolve().parents[1]
    path_fields = {
        "db": ACTIVE_ASSETS["db"], "csv_dir": "db_sources/wahapedia",
        "terms": "wiki/terms.json", "mfm_json": ACTIVE_ASSETS["mfm_json"],
        "fp_errata": "db_compile/fp_errata_patches.json",
        "fp_rules": "db_compile/fp_rules_patches.json",
        "official_zh_map": "db_compile/official_zh_names.json",
        "dsl_payloads": "dsl_payloads", "refined": "data_refined",
        "blacklibrary_cache": ACTIVE_ASSETS["blacklibrary_cache"],
        "blacklibrary_details": "db_sources/blacklibrary/details.json",
        "manifest": "db_sources/downloads/manifest.json",
    }
    selected = [SnapshotInput(destination, getattr(cfg, name))
                for name, destination in path_fields.items()]
    candidate_paths = {relative: f"authority-inputs/candidate-caches/{relative}"
                       for relative in candidate_caches}
    selected.extend(SnapshotInput(destination, candidate_caches[relative])
                    for relative, destination in candidate_paths.items())
    for name, filename in (("source_reconcile_manifest", "source-reconcile.json"),
                           ("source_reconcile_bootstrap_manifest", "source-bootstrap.json")):
        path = getattr(cfg, name)
        if path is not None:
            destination = f"authority-inputs/{filename}"
            path_fields[name] = destination
            selected.append(SnapshotInput(destination, path))
    history_root = "authority-inputs/historical-mfm"
    history = cfg.historical_mfm_snapshot
    if history is None:
        candidate = project_root / DEFAULT_SNAPSHOT
        history = candidate if candidate.exists() or candidate.is_symlink() else None
    history_evidence = ({"path": history_root, "status": "pinned"}
                       if history is not None else
                       {"path": None, "status": "historical snapshot not present at pin time"})
    if history is not None:
        selected.append(SnapshotInput(history_root, history))
        path_fields["historical_mfm_snapshot"] = history_root
    bundle_destination = None
    if retained_bundle is not None:
        bundle_destination = "authority-inputs/retained-bundle.json"
        selected.append(SnapshotInput(bundle_destination, retained_bundle))
    bsdata = _absolute(cfg.bsdata)
    catalogue_paths = sorted(bsdata.glob("*.cat"))
    selected.extend(SnapshotInput(f"db_sources/bsdata/{p.name}", p) for p in catalogue_paths)
    if not any(i.destination.startswith("db_sources/bsdata/") for i in selected):
        raise ValueError("An offline BSData catalogue is required")
    if cfg.offline:
        selected.extend([
            SnapshotInput("db_sources/mfm/raw", mfm_raw),
            SnapshotInput("db_sources/downloads/catalogue.json", downloads_catalogue),
        ])
    selected.extend([
        SnapshotInput("db_sources/blacklibrary/weapon_names_history.json",
                      cfg.blacklibrary_details.with_name("weapon_names_history.json")),
        SnapshotInput("db_sources/blacklibrary/aliases_history.json",
                      cfg.blacklibrary_cache.with_name("aliases_history.json")),
    ])
    code = authority_code_paths(code_root) | {
        code_root / "db_compile/staged_update.py", code_root / "scripts/fetch_blacklibrary_snapshot.py"}
    bound = {i.destination for i in selected}
    for path in sorted(code):
        name = path.relative_to(code_root).as_posix()
        if name not in bound:
            selected.append(SnapshotInput(name, path))
    stage = pin_inputs(selected, project_root=project_root, stage_dir=stage_dir,
                       protected_paths=protected_paths, pending_pipeline=True)
    status = json.loads((stage / "run-status.json").read_text(encoding="utf-8"))
    status["historical_snapshot"] = history_evidence
    # An OS kill cannot execute a Python finally block. Keep every transient
    # whole-pipeline status failed/incomplete until final evidence is bound;
    # phase provides progress without certifying a killed caller as success.
    status.update(status="failed_incomplete", phase="running_offline_authority_trial",
                  pipeline_run=True, publication=False, pending_review=True,
                  output_manifest_complete=False)
    process = None
    try:
        _write_json(stage / "run-status.json", status)
        if candidate_paths:
            trial = stage / "trial"
            manifest = json.loads((stage / "input-manifest.json").read_bytes())
            pinned = {row["path"]: row for row in manifest["files"]}
            for relative, candidate in candidate_paths.items():
                source, target = trial / candidate, trial / relative
                _reject_links(source)
                _reject_links(target)
                source.replace(target)
                _reject_links(target)
                if _fingerprint(target) != {key: pinned[candidate][key] for key in ("bytes", "sha256")}:
                    raise ValueError(f"Candidate cache changed before the trial: {target}")
        # History's established fallback uses the source file's mtime. A copy
        # timestamp is not a newly captured historical/body source timestamp.
        details_stamp = _absolute(cfg.blacklibrary_details).stat()
        details_copy = stage / "trial/db_sources/blacklibrary/details.json"
        os.utime(details_copy, ns=(details_stamp.st_atime_ns, details_stamp.st_mtime_ns))
        _write_json(stage / "retained-details-timestamp.json", {
            "original": str(_absolute(cfg.blacklibrary_details)),
            "mtime_ns": details_stamp.st_mtime_ns, "kind": "retained_file_mtime",
            "new_capture": False})
        # Existing strict sanitizer/identity validator, reused once locally;
        # neither the alias stage nor the detail stage is allowed to refetch.
        cache = stage / "trial/db_sources/blacklibrary/units.json"
        units = _retained_blacklibrary_units(cache)
        cache.write_text(json.dumps(units, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        config = {f.name: getattr(cfg, f.name) for f in fields(cfg)}
        config.update(path_fields)
        config.update(bsdata="db_sources/bsdata", offline=True, fetch_mfm=False, check_downloads=False)
        spec = {"config": config, "path_fields": list(path_fields) + ["bsdata"],
                "retained_bundle": bundle_destination, "historical_snapshot": history_evidence}
        if not cfg.offline:
            from db_compile import downloads

            category = _catalogue_category(cfg.categories)
            status.update(phase="rendering_private_catalogue", pipeline_run=False)
            _write_json(stage / "run-status.json", status)
            try:
                rendered = downloads.render_category_html(category)
            except Exception as error:
                reason = f"Official downloads catalogue render failed for {category}"
                status["failure_reason"] = f"{reason}. Check SCRAPLING_PYTHON and browser connectivity."
                raise CatalogueRenderError(reason) from error
            html_path = stage / _RENDERED_CATALOGUE
            html_path.parent.mkdir(parents=True)
            html_path.write_bytes(rendered)
            spec["rendered_catalogue"] = {
                "observed_at": datetime.now(timezone.utc).isoformat(),
                "raw": _fingerprint(html_path),
            }
        _write_json(stage / "trial-config.json", spec)
        if not cfg.offline:
            status.update(phase="capturing_private_sources", pipeline_run=False)
            _write_json(stage / "run-status.json", status)
            capture_worker = stage / "capture-worker.py"
            capture_worker.write_text(_CAPTURE_WORKER, encoding="utf-8")
            with (stage / "capture-worker.log").open("wb") as log:
                process = subprocess.Popen(
                    [sys.executable, "-I", "-B", "-X", "utf8", str(capture_worker)],
                    cwd=stage / "trial", stdout=log, stderr=subprocess.STDOUT)
                status["capture_exit_code"] = process.wait()
            if status["capture_exit_code"] != 0:
                raise RuntimeError("Private source capture failed; inspect retained stage evidence")
        else:
            _write_json(stage / "capture-result.json", {
                "new_capture": False, "fallback_used": False, "details_refetched": False,
                "bsdata_pulled": False, "publication": False, "pending_review": True})
        status.update(phase="running_offline_authority_trial", pipeline_run=True)
        _write_json(stage / "run-status.json", status)
        worker = stage / "authority-worker.py"
        worker.write_text(_AUTHORITY_WORKER, encoding="utf-8")
        environment = dict(os.environ, PYTHONIOENCODING="utf-8", PYTHONUTF8="1")
        with (stage / "authority-worker.log").open("wb") as log:
            process = subprocess.Popen([sys.executable, "-I", "-B", "-X", "utf8", str(worker)],
                                       cwd=stage / "trial", env=environment,
                                       stdout=log, stderr=subprocess.STDOUT)
            status["worker_exit_code"] = process.wait()
        trace_path = stage / "access-trace.json"
        if status["worker_exit_code"] == 0 or trace_path.exists():
            trace = json.loads(trace_path.read_text(encoding="utf-8"))
            if trace["denied_paths"]:
                reason = "Copied offline authority pipeline reported denied paths in access-trace.json"
                status["failure_reason"] = reason
                _demote_pipeline_result(stage, reason)
                raise RuntimeError(reason)
        if status["worker_exit_code"] != 0:
            path = stage / "pipeline-result.json"
            if path.exists():
                failure = json.loads(path.read_text(encoding="utf-8"))
                if not failure.get("ok"):
                    status["failure_reason"] = failure.get(
                        "failure_reason", "Copied offline authority pipeline failed")
                else:
                    reason = ("Copied offline authority worker exited after a successful report; "
                              "publication is blocked")
                    status["failure_reason"] = reason
                    _demote_pipeline_result(stage, reason)
            else:
                status["failure_reason"] = "Copied offline authority pipeline failed"
            raise RuntimeError("Copied offline authority pipeline failed; inspect retained stage evidence")
        result = json.loads((stage / "pipeline-result.json").read_text(encoding="utf-8"))
        status["warnings"] = [{"stage": row["name"], "warning": row["warning"]}
                              for row in result["stages"] if row["warning"]]
        if not result["ok"] or not result["promotable"]:
            raise ValueError("Incomplete copied authority result")
        _verify_retained(stage, selected)
        if sorted(bsdata.glob("*.cat")) != catalogue_paths:
            raise ValueError("BSData catalogue membership drift")
        source_diffs = []
        manifest = json.loads((stage / "input-manifest.json").read_text(encoding="utf-8"))
        for row in manifest["files"]:
            if row["path"].startswith(("db_sources/", "data_refined/", "wiki/")):
                path = stage / "trial" / row["path"]
                after = _fingerprint(path) if path.exists() else None
                source_diffs.append({"path": row["path"], "original": row["source"],
                                     "before": {k: row[k] for k in ("bytes", "sha256")}, "after": after})
        bound = {row["path"] for row in manifest["files"]}
        for path in _files(stage / "trial/db_sources"):
            relative = path.relative_to(stage / "trial").as_posix()
            if relative not in bound:
                source_diffs.append({"path": relative, "original": None,
                                     "before": None, "after": _fingerprint(path)})
        _write_json(stage / "source-diff.json", {"files": source_diffs, "new_capture": not cfg.offline,
                                                "publication": False, "pending_review": True})
        status.update(status="complete_pending_review", restoration_run=True, freshness_run=True,
                      original_inputs_preserved=True, new_capture=not cfg.offline,
                      phase="finalized", output_manifest_complete=True, promotable=True)
        _write_json(stage / "output-manifest.json", _output_manifest(stage, status))
        _write_json(stage / "run-status.json", status)
    except BaseException as error:
        if process is not None and process.poll() is None:
            process.kill()
            process.wait()
        status.update(status="failed_incomplete", error_type=type(error).__name__)
        status.update(phase="failed", output_manifest_complete=False, promotable=False)
        try:
            _verify_retained(stage, selected)
            if sorted(bsdata.glob("*.cat")) != catalogue_paths:
                raise ValueError("BSData catalogue membership drift")
            status["original_inputs_preserved"] = True
        except BaseException as preservation_error:
            status["preservation_error_type"] = type(preservation_error).__name__
        try:
            _write_json(stage / "run-status.json", status)
            _write_json(stage / "output-manifest.json", _output_manifest(stage))
        except BaseException:
            pass
        raise
    return stage


# Only the reviewed build stage and its local import/policy dependencies. Do not
# copy the full repository, assets, archives, models or a second environment.
_BUILD_CODE = (
    "db_compile/__init__.py", "db_compile/update.py", "db_compile/build.py",
    "db_compile/schema.py", "db_compile/lifecycle.py", "db_compile/source_archive.py",
    "db_compile/blacklibrary.py", "db_compile/blacklibrary_identity.py",
    "db_compile/blacklibrary_identity_bindings.json",
    "db_compile/enhancements.py", "db_compile/mfm.py", "db_compile/mfm_source.py",
    "db_compile/point_tiers.py", "db_compile/mfm_history.py", "db_compile/mfm_history_bindings.json",
    "wiki_compile/__init__.py", "wiki_compile/canonical.py",
    "corpus_policy.py", "corpus_policy.json",
)

_BUILD_WORKER = '''"""Private copied build worker; never a publication entry point."""
import json
import sys
from dataclasses import asdict
from pathlib import Path

stage = Path(__file__).resolve().parent
trial = stage / "trial"
# -I ignores PYTHONPATH and the caller's checkout. Every project module and
# __file__-derived policy read belongs to the pinned code in this private trial.
sys.path.insert(0, str(trial))

def deny_network(event, args):
    if event in ("socket.connect", "socket.getaddrinfo", "socket.bind"):
        raise RuntimeError("Network is disabled for the copied build rehearsal")

sys.addaudithook(deny_network)
try:
    from db_compile.update import UpdateConfig, stage_build
    (stage / "build-dispatch.json").write_text(
        json.dumps({"stage": "build", "restoration_run": False, "publication": False})
        + "\\n", encoding="utf-8")
    result = stage_build(UpdateConfig(
        db=trial / "db/wh40k.sqlite",
        csv_dir=trial / "db_sources/wahapedia",
        terms=trial / "wiki/terms.json", offline=True))
    payload = asdict(result)
    code = 0 if result.ok and not result.detail.get("csv_unreconciled") else 1
except BaseException as error:
    # Retain the type, never potentially credential-bearing exception text.
    payload = {"ok": False, "error_type": type(error).__name__}
    code = 1
(stage / "build-result.json").write_text(
    json.dumps(payload, ensure_ascii=False, indent=2) + "\\n", encoding="utf-8")
sys.exit(code)
'''


def rehearse_build(
    *, project_root: Path, stage_dir: Path, db: Path, csv_dir: Path, terms: Path,
    protected_paths: Iterable[Path] = (),
) -> Path:
    """Pin inputs and execute the actual build stage only on the private DB.

    Code/policy imports are pinned too: no process-global monkeypatching, cwd
    changes or production defaults are used to redirect mutable inputs. The
    copied subprocess cannot access network endpoints. Missing CSV warnings
    remain visible; unreconciled parsing or a failed build fails this rehearsal.
    Restoration and a full pending-review trial verdict remain separate work.
    """
    code_root = Path(__file__).resolve().parents[1]
    selected = [SnapshotInput("db/wh40k.sqlite", db),
                SnapshotInput("db_sources/wahapedia", csv_dir),
                SnapshotInput("wiki/terms.json", terms)]
    selected.extend(SnapshotInput(name, code_root / name) for name in _BUILD_CODE)
    stage = pin_inputs(selected, project_root=project_root, stage_dir=stage_dir,
                       protected_paths=protected_paths)
    status = json.loads((stage / "run-status.json").read_text(encoding="utf-8"))
    status.update(status="rehearsing_copied_build", build_run=True, restoration_run=False)
    process = None
    try:
        _write_json(stage / "run-status.json", status)
        worker = stage / "build-worker.py"
        worker.write_text(_BUILD_WORKER, encoding="utf-8")
        with (stage / "build-worker.log").open("wb") as log:
            process = subprocess.Popen([sys.executable, "-I", "-B", str(worker)],
                                       cwd=stage / "trial", stdout=log,
                                       stderr=subprocess.STDOUT)
            exit_code = process.wait()
        status["worker_exit_code"] = exit_code
        if exit_code != 0:
            raise RuntimeError("Copied build failed; see sanitized build-result.json")
        result = json.loads((stage / "build-result.json").read_text(encoding="utf-8"))
        if not result.get("ok") or result.get("detail", {}).get("csv_unreconciled"):
            raise RuntimeError("Copied build failed its CSV accounting")
        # Reconcile retained originals/baseline after the destructive build too.
        inputs = json.loads((stage / "input-manifest.json").read_text(encoding="utf-8"))
        for row in inputs["files"]:
            expected = {key: row[key] for key in ("bytes", "sha256")}
            for path in (Path(row["source"]), stage / "baseline" / row["path"]):
                _reject_links(path)
                _require_quiescent_sqlite(path)
                if _fingerprint(path) != expected:
                    raise ValueError("Input or retained baseline drift during copied build")
        if sorted(str(p) for item in selected for p in _files(_absolute(item.source))) != sorted(
                row["source"] for row in inputs["files"]):
            raise ValueError("Input file inventory changed during copied build")
        status["status"] = "build_rehearsed_restoration_not_run"
        _write_json(stage / "output-manifest.json", _output_manifest(stage, status))
        _write_json(stage / "run-status.json", status)
    except BaseException as error:
        if process is not None and process.poll() is None:
            # Reap a worker before exposing final evidence or releasing the caller.
            process.kill()
            process.wait()
        status.update(status="failed_incomplete", error_type=type(error).__name__)
        try:
            _write_json(stage / "run-status.json", status)
            _write_json(stage / "output-manifest.json", _output_manifest(stage))
        except BaseException:
            pass
        raise
    return stage


class BlackLibraryListResponse(Protocol):
    def raise_for_status(self) -> None: ...
    def json(self) -> Any: ...


class BlackLibraryListSession(Protocol):
    """The list-only HTTP interface; injected sessions remain caller-owned."""
    trust_env: bool

    def post(self, url: str, *, json: dict, timeout: int) -> BlackLibraryListResponse: ...


def _retained_blacklibrary_units(cache: Path) -> list[dict]:
    from scripts.fetch_blacklibrary_snapshot import sanitize, source_id

    units = sanitize(json.loads(cache.read_text(encoding="utf-8")))
    if not isinstance(units, list) or not units:
        raise ValueError("Retained Black Library list must be nonempty")
    identities = []
    for unit in units:
        if (not isinstance(unit, dict) or unit.get("gameId") != 2
                or not isinstance(unit.get("topName"), str)
                or not unit["topName"].strip()):
            raise ValueError("Retained Black Library list has an invalid identity")
        identities.append(source_id(unit))
    if len(identities) != len(set(identities)):
        raise ValueError("Retained Black Library list has duplicate identities")
    return units


def prepare_blacklibrary_list(
    *, project_root: Path, stage_dir: Path, retained_units: Path,
    retained_details: Path, offline: bool = True,
    session: BlackLibraryListSession | None = None,
    protected_paths: Iterable[Path] = (),
) -> Path:
    """Prepare one sanitized list for later offline copied-stage consumers.

    Online mode uses the existing strict snapshot pagination/parser exactly
    once, with one attempt per page and no cache fallback. Offline mode retains
    and sanitizes a retained list without constructing a network session. Details
    are always a dated retained input; this never fetches detail/body endpoints.
    This is a source-preparation boundary, not a complete staged update verdict.
    """
    from scripts.fetch_blacklibrary_snapshot import Snapshot

    code_root = Path(__file__).resolve().parents[1]
    selected = [
        SnapshotInput("db_sources/blacklibrary/units.json", retained_units),
        SnapshotInput("db_sources/blacklibrary/details.json", retained_details),
        SnapshotInput("scripts/fetch_blacklibrary_snapshot.py",
                      code_root / "scripts/fetch_blacklibrary_snapshot.py"),
        SnapshotInput("db_compile/blacklibrary_scope.py",
                      code_root / "db_compile/blacklibrary_scope.py"),
        SnapshotInput("db_compile/file_publish.py", code_root / "db_compile/file_publish.py"),
    ]
    stage = pin_inputs(selected, project_root=project_root, stage_dir=stage_dir,
                       protected_paths=protected_paths)
    status = json.loads((stage / "run-status.json").read_text(encoding="utf-8"))
    status.update(status="preparing_blacklibrary_list", list_capture_run=False,
                  details_refetched=False, restoration_run=False)
    owned_session = None
    try:
        _write_json(stage / "run-status.json", status)
        cache = stage / "trial/db_sources/blacklibrary/units.json"
        # Existing production list caches can include account metadata. Retain
        # their original bytes in baseline, but never feed that metadata into
        # the new list capture/report or the trial's mutable cache.
        units = _retained_blacklibrary_units(cache)
        _write_json(cache, units)
        source = "retained_sanitized_input_not_refetched"
        if not offline:
            if session is None:
                import requests
                owned_session = requests.Session()
                session = owned_session
            status["list_capture_run"] = True
            _write_json(stage / "run-status.json", status)
            snapshot = Snapshot(stage / "captures/blacklibrary-list", session=session,
                                retries=1)
            units = snapshot.fetch_units()
            if not units:
                raise ValueError("New Black Library list is empty; review required")
            snapshot.manifest.update(status="unit_list_only_complete",
                                     details_refetched=False)
            snapshot.checkpoint()
            _write_json(cache, units)
            source = "single_sanitized_list_capture_pending_review"
        if owned_session is not None:
            owned_session.close()
            owned_session = None
        # Complete binding includes the reviewed parser and original retained
        # files, even though only the trial list is allowed to change.
        inputs = json.loads((stage / "input-manifest.json").read_text(encoding="utf-8"))
        for row in inputs["files"]:
            expected = {key: row[key] for key in ("bytes", "sha256")}
            for path in (Path(row["source"]), stage / "baseline" / row["path"]):
                _reject_links(path)
                if _fingerprint(path) != expected:
                    raise ValueError("Input or baseline drift during list preparation")
        _write_json(stage / "blacklibrary-list-result.json", {
            "source": source, "records": len(units),
            "cache": {"path": "trial/db_sources/blacklibrary/units.json",
                      **_fingerprint(cache)},
            "retained_details": {"path": "baseline/db_sources/blacklibrary/details.json",
                                 **_fingerprint(stage / "baseline/db_sources/blacklibrary/details.json")},
            "details_freshness": "Retained dated input; no new detail/body verification",
            "publication": False, "pending_review": True,
        })
        status.update(status="blacklibrary_list_prepared_pipeline_not_run",
                      list_source=source, pending_review=True)
        _write_json(stage / "output-manifest.json", _output_manifest(stage, status))
        _write_json(stage / "run-status.json", status)
    except BaseException as error:
        status.update(status="failed_incomplete", error_type=type(error).__name__)
        try:
            _write_json(stage / "run-status.json", status)
            _write_json(stage / "output-manifest.json", _output_manifest(stage))
        except BaseException:
            pass
        raise
    finally:
        if owned_session is not None:
            owned_session.close()
    return stage
