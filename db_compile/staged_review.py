"""Read-only promotion preflight for completed stage-only evidence."""
from __future__ import annotations

import hashlib
import json
from pathlib import Path

from db_compile.staged_update import (
    ACTIVE_ASSETS, _absolute, _files, _fingerprint, _require_quiescent_sqlite,
)


_DIRECTORIES = (
    "db_sources/wahapedia", "db_sources/bsdata", "db_sources/mfm/raw",
    "authority-inputs/historical-mfm", "dsl_payloads", "data_refined",
)


def _check_input_membership(sources: dict[str, Path]) -> None:
    for prefix in _DIRECTORIES:
        entries = {Path(name).relative_to(prefix): source for name, source in sources.items()
                   if name.startswith(prefix + "/")}
        if not entries:  # Historical snapshot is optional and fresh captures have no pinned raw.
            continue
        first, source = next(iter(entries.items()))
        folder = source.parents[len(first.parts) - 1]
        if prefix == "db_sources/bsdata":
            actual = {_absolute(path) for path in folder.glob("*.cat")}
        else:
            actual = set(_files(folder))
        if actual != set(entries.values()) or any(
            source != folder / relative for relative, source in entries.items()
        ):
            raise ValueError(f"Input file inventory changed: {folder}")


def verify_staged_update(*, project_root: Path, stage_dir: Path,
                         approved_manifest_sha256: str) -> None:
    """Check recorded evidence and live asset bindings before any manual swap."""
    root = _absolute(project_root)
    stage = _absolute(stage_dir)
    if not any(root / "db_sources" / folder in stage.parents
               for folder in ("staged-updates", "staged-update-owned")):
        raise ValueError("Stage directory must be below an ignored staged-update root")

    manifest_path = _absolute(stage / "output-manifest.json")
    manifest_bytes = manifest_path.read_bytes()
    if hashlib.sha256(manifest_bytes).hexdigest() != approved_manifest_sha256.lower():
        raise ValueError("Approved manifest changed")
    output_rows = json.loads(manifest_bytes)["files"]
    output = {row["path"]: row for row in output_rows}
    actual = {path.relative_to(stage).as_posix(): path for path in _files(stage)
              if path != manifest_path}
    if len(output) != len(output_rows) or actual.keys() != output.keys():
        raise ValueError("Stage file inventory changed")
    decision_files = ("run-status.json", "pipeline-result.json", "input-manifest.json")
    decision_bytes = {}
    for name, path in actual.items():
        if name in decision_files:
            data = path.read_bytes()
            decision_bytes[name] = data
            fingerprint = {"bytes": len(data), "sha256": hashlib.sha256(data).hexdigest()}
        else:
            fingerprint = _fingerprint(path)
        if fingerprint != {key: output[name][key] for key in ("sha256", "bytes")}:
            raise ValueError(f"Evidence or active asset changed: {path}")

    status = json.loads(decision_bytes["run-status.json"])
    result = json.loads(decision_bytes["pipeline-result.json"])
    if (status.get("status") != "complete_pending_review"
            or any(status.get(key) is not True for key in (
                "promotable", "original_inputs_preserved", "output_manifest_complete"))
            or status.get("publication") is not False
            or result.get("ok") is not True or result.get("promotable") is not True
            or result.get("publication") is not False):
        raise ValueError("Stage blocked")

    input_rows = json.loads(decision_bytes["input-manifest.json"])["files"]
    inputs = {row["path"]: row for row in input_rows}
    if len(inputs) != len(input_rows):
        raise ValueError("Duplicate input manifest destination")
    sources = {}
    for name, row in inputs.items():
        source = Path(row["source"])
        if not source.is_absolute():
            raise ValueError(f"Input manifest source is not absolute: {name}")
        sources[name] = _absolute(source)
    for name in ACTIVE_ASSETS.values():
        active = _absolute(root / name)
        if sources.get(name) != active:
            raise ValueError(f"Input manifest does not bind active destination: {name}")
        _require_quiescent_sqlite(active)
        _require_quiescent_sqlite(actual[f"trial/{name}"])
    if {f"baseline/{name}" for name in inputs} != {
        name for name in actual if name.startswith("baseline/")
    }:
        raise ValueError("Retained baseline membership drift")
    for name, path in sources.items():
        expected = {key: inputs[name][key] for key in ("sha256", "bytes")}
        retained = output[f"baseline/{name}"]
        if expected != {key: retained[key] for key in expected} or _fingerprint(path) != expected:
            raise ValueError(f"Evidence or active asset changed: {path}")
    _check_input_membership(sources)
