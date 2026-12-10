"""Export reviewed F5 inputs for an explicit, offline authority restore."""

import argparse
import hashlib
import json
from pathlib import Path

from db_compile.source_coverage import validate_manifest
from db_compile.source_reconcile import compile_revision_chain, default_manifest


_OVERLAYS = Path(__file__).with_name("f5_overlays")


def _load(path: Path):
    return json.loads(path.read_bytes())


def _encode(data, *, indent=2) -> bytes:
    return (json.dumps(data, ensure_ascii=False, indent=indent) + "\n").encode("utf-8")


def stage_reviewed_f5(destination: Path, default_dsl: Path = Path("dsl_payloads")) -> None:
    """Write a new input directory. The manifest is written after the DSL files."""
    bootstrap, preview = default_manifest()["revisions"]
    revisions = [
        bootstrap,
        _load(_OVERLAYS / "source_reconcile_f5_september.json"),
        _load(_OVERLAYS / "source_reconcile_f5_october.json"),
        preview,
    ]
    compile_revision_chain(revisions)
    coverage = _load(_OVERLAYS / "aquila_coverage_delta.json")
    validate_manifest(coverage["manifest"])

    payloads = {path.name: path.read_bytes() for path in sorted(default_dsl.glob("*.json"))}
    for name, changes in _load(_OVERLAYS / "dsl_revisions.json").items():
        payload = json.loads(payloads[name])
        for change in changes:
            matches = [
                entry for entry in payload["entries"]
                if (entry["table"], entry["id"]) == (change["table"], change["id"])
            ]
            if len(matches) != 1 or "reviewed_revision" in matches[0]:
                raise ValueError(f"Unexpected default DSL entry for {name}: {change['id']}")
            entry = matches[0]
            canonical = json.dumps(entry, sort_keys=True, separators=(",", ":")).encode("ascii")
            if hashlib.sha256(canonical).hexdigest() != change["base_entry_sha256"]:
                raise ValueError(f"Default DSL entry has drifted for {name}: {change['id']}")
            entry["reviewed_revision"] = change["reviewed_revision"]
        payloads[name] = _encode(payload, indent=1)

    destination.mkdir()
    dsl_output = destination / "dsl_payloads"
    dsl_output.mkdir()
    for name, data in payloads.items():
        (dsl_output / name).write_bytes(data)
    (destination / "coverage-delta.json").write_bytes(_encode(coverage))
    (destination / "source-reconcile.json").write_bytes(_encode({"revisions": revisions}))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("destination", type=Path, help="New directory for the staged inputs")
    args = parser.parse_args()
    stage_reviewed_f5(args.destination)


if __name__ == "__main__":
    main()
