"""Independent filesystem/SQLite controls for the staged input boundary."""
import hashlib
import json
import os
import sqlite3
import subprocess
from contextlib import closing
from pathlib import Path

import pytest

from db_compile.staged_update import SnapshotInput, pin_inputs


def hashes(root):
    return {p.relative_to(root).as_posix(): hashlib.sha256(p.read_bytes()).hexdigest()
            for p in root.rglob("*") if p.is_file()}


@pytest.fixture
def active(tmp_path):
    root = tmp_path / "active"
    (root / "db").mkdir(parents=True)
    with closing(sqlite3.connect(root / "db/wh40k.sqlite")) as conn, conn:
        conn.execute("CREATE TABLE units (id TEXT PRIMARY KEY, name_zh TEXT, points INTEGER)")
        conn.execute("INSERT INTO units VALUES ('fixture-unit', 'retained-name', 155)")
    (root / "db_sources/mfm/raw").mkdir(parents=True)
    (root / "db_sources/mfm/raw/source.html").write_text(
        '<h3>SPACE WOLVES</h3><p>third-plus; per Storm Shield; 5 pts</p>', encoding="utf-8")
    (root / "db_sources/mfm/cache.json").write_text(
        json.dumps({"captured_at": "2026-10-03T19:00:56Z", "effective_date": None}),
        encoding="utf-8")
    (root / "wiki").mkdir()
    (root / "wiki/page.md").write_text("retained live page", encoding="utf-8")
    return root


def inputs(root):
    return [SnapshotInput("db/wh40k.sqlite", root / "db/wh40k.sqlite"),
            SnapshotInput("mfm", root / "db_sources/mfm")]


def stage(root, name="run-1"):
    return root / "db_sources/staged-update-owned" / name


def verify_manifest(run):
    ledger = json.loads((run / "output-manifest.json").read_text(encoding="utf-8"))
    actual = hashes(run)
    del actual["output-manifest.json"]
    assert {entry["path"]: entry["sha256"] for entry in ledger["files"]} == actual
    assert ledger["file_count"] == len(actual)
    assert ledger["total_bytes"] == sum((run / p).stat().st_size for p in actual)


def test_real_sqlite_mutation_is_confined_and_manifest_binds_raw_inputs(active):
    before = hashes(active)
    run = pin_inputs(inputs(active), project_root=active, stage_dir=stage(active))
    verify_manifest(run)
    ledger = json.loads((run / "input-manifest.json").read_text(encoding="utf-8"))
    assert ledger["file_count"] == 3
    assert len(hashes(run / "baseline")) == len(hashes(run / "trial")) == 3
    for row in ledger["files"]:
        original = Path(row["source"])
        assert row["sha256"] == hashlib.sha256(original.read_bytes()).hexdigest()
        assert row["bytes"] == original.stat().st_size
    baseline = hashes(run / "baseline")
    with closing(sqlite3.connect(run / "trial/db/wh40k.sqlite")) as conn, conn:
        conn.execute("UPDATE units SET points=415, name_zh='pending-review'")
    with closing(sqlite3.connect(active / "db/wh40k.sqlite")) as conn:
        assert conn.execute("SELECT name_zh, points FROM units").fetchone() == ("retained-name", 155)
    assert hashes(run / "baseline") == baseline
    assert {p: hashes(active)[p] for p in before} == before
    status = json.loads((run / "run-status.json").read_text())
    assert status == {**status, "status": "inputs_pinned_pipeline_not_run",
                      "publication": False, "pipeline_run": False}


@pytest.mark.parametrize("failure", [OSError, KeyboardInterrupt, SystemExit])
def test_failed_and_interrupted_copy_keeps_partial_evidence(active, monkeypatch, failure):
    import db_compile.staged_update as module

    before = hashes(active)
    real_copy = module.shutil.copyfile
    calls = []

    def fail_second(src, dst):
        calls.append(dst)
        if len(calls) == 2:
            raise failure("do not record arbitrary credential-bearing text")
        return real_copy(src, dst)

    monkeypatch.setattr(module.shutil, "copyfile", fail_second)
    with pytest.raises(failure):
        pin_inputs(inputs(active), project_root=active, stage_dir=stage(active))
    run = stage(active)
    verify_manifest(run)
    assert (run / "baseline/db/wh40k.sqlite").exists()
    assert not (run / "trial/db/wh40k.sqlite").exists()
    status_text = (run / "run-status.json").read_text()
    assert json.loads(status_text)["status"] == "failed_incomplete"
    assert "credential-bearing" not in status_text
    assert {p: hashes(active)[p] for p in before} == before


def test_existing_run_cannot_be_overwritten(active):
    pin_inputs(inputs(active), project_root=active, stage_dir=stage(active))
    before = hashes(stage(active))
    with pytest.raises(FileExistsError):
        pin_inputs(inputs(active), project_root=active, stage_dir=stage(active))
    assert hashes(stage(active)) == before


def test_new_run_cannot_be_nested_inside_earlier_evidence(active):
    run = pin_inputs(inputs(active), project_root=active, stage_dir=stage(active))
    before = hashes(run)
    with pytest.raises(ValueError, match="earlier run evidence"):
        pin_inputs(inputs(active), project_root=active, stage_dir=run / "new-child")
    assert hashes(run) == before


@pytest.mark.parametrize("destination", ["../escape", "C:/escape", "/escape", ".",
                                        "CON", "same.", "same ", "stream:secret"])
def test_destination_escape_rejected_before_any_write(active, destination):
    before = hashes(active)
    with pytest.raises(ValueError):
        pin_inputs([SnapshotInput(destination, active / "db/wh40k.sqlite")],
                   project_root=active, stage_dir=stage(active))
    assert hashes(active) == before


@pytest.mark.parametrize("target", ["db", "db/child", "db_sources/mfm", "wiki",
                                   "db_sources/staged-update-owned", "."])
def test_active_and_unconfined_stage_paths_rejected(active, target):
    before = hashes(active)
    with pytest.raises(ValueError):
        pin_inputs(inputs(active), project_root=active, stage_dir=active / target)
    assert hashes(active) == before


def test_input_and_extra_protected_overlap_rejected(active):
    target = stage(active)
    with pytest.raises(ValueError, match="overlaps"):
        pin_inputs(inputs(active), project_root=active, stage_dir=target,
                   protected_paths=[target / "live-cache"])
    with pytest.raises(ValueError, match="overlaps"):
        pin_inputs([SnapshotInput("own-input", target.parent)], project_root=active,
                   stage_dir=target)
    assert not target.exists()


def test_destination_overlap_rejected(active):
    with pytest.raises(ValueError, match="Overlapping"):
        pin_inputs([SnapshotInput("same", active / "db_sources/mfm"),
                    SnapshotInput("same/child", active / "db/wh40k.sqlite")],
                   project_root=active, stage_dir=stage(active))
    assert not stage(active).exists()


@pytest.mark.parametrize("link_kind", ["destination", "input", "nested-input"])
def test_windows_junction_escape_rejected(active, link_kind):
    # Windows directory junctions work without symlink privileges. On other
    # systems use the equivalent directory symlink; neither branch skips.
    external = active.parent / "external"
    external.mkdir()
    (external / "keep.txt").write_text("unchanged", encoding="utf-8")
    if link_kind == "destination":
        link = active / "db_sources/staged-update-owned"
        chosen = inputs(active)
    elif link_kind == "input":
        link = active / "linked-input"
        chosen = [SnapshotInput("linked", link)]
    else:
        link = active / "db_sources/mfm/linked"
        chosen = inputs(active)
    if os.name == "nt":
        subprocess.run(["cmd", "/c", "mklink", "/J", str(link), str(external)],
                       check=True, capture_output=True)
    else:
        link.symlink_to(external, target_is_directory=True)
    try:
        with pytest.raises(ValueError, match="(Linked|Reparse)"):
            pin_inputs(chosen, project_root=active, stage_dir=stage(active))
        assert (external / "keep.txt").read_text() == "unchanged"
        assert sorted(p.name for p in external.iterdir()) == ["keep.txt"]
    finally:
        # Remove only the verified link, never recurse through its target.
        if os.name == "nt":
            os.rmdir(link)
        else:
            link.unlink()


def test_input_drift_is_failed_and_new_bytes_are_not_marked_pinned(active, monkeypatch):
    import db_compile.staged_update as module

    original_copy = module.shutil.copyfile
    source = active / "db_sources/mfm/cache.json"

    def drifting_copy(src, dst):
        result = original_copy(src, dst)
        if src == source:
            source.write_text("fixture-induced external drift", encoding="utf-8")
        return result

    monkeypatch.setattr(module.shutil, "copyfile", drifting_copy)
    with pytest.raises(ValueError, match="changed while copying"):
        pin_inputs(inputs(active), project_root=active, stage_dir=stage(active))
    verify_manifest(stage(active))
    assert json.loads((stage(active) / "run-status.json").read_text())["status"] == "failed_incomplete"


@pytest.mark.parametrize("missing", [False, True])
def test_missing_or_empty_required_input_leaves_incomplete_evidence(active, missing):
    source = active / "missing-input"
    if not missing:
        source.mkdir()
    with pytest.raises((ValueError, FileNotFoundError)):
        pin_inputs([SnapshotInput("required", source)], project_root=active,
                   stage_dir=stage(active))
    verify_manifest(stage(active))
    assert json.loads((stage(active) / "run-status.json").read_text())["status"] == "failed_incomplete"


def test_committed_wal_rows_cannot_be_silently_lost(active):
    source = active / "db/wh40k.sqlite"
    with closing(sqlite3.connect(source)) as conn, conn:
        assert conn.execute("PRAGMA journal_mode=WAL").fetchone()[0] == "wal"
        conn.execute("INSERT INTO units VALUES ('wal-unit', 'committed', 180)")
        conn.commit()
        before = hashes(active)
        with pytest.raises(ValueError, match="not quiescent"):
            pin_inputs(inputs(active), project_root=active, stage_dir=stage(active))
        assert {p: hashes(active)[p] for p in before} == before
        # Reading via SQLite can update WAL shared-memory reader marks. Assert
        # byte preservation before the independent logical-content query.
        assert conn.execute("SELECT points FROM units WHERE id='wal-unit'").fetchone() == (180,)
        assert not (stage(active) / "trial/db/wh40k.sqlite").exists()
        assert json.loads((stage(active) / "run-status.json").read_text())["status"] == "failed_incomplete"
        verify_manifest(stage(active))


def test_wal_appearing_during_copy_fails_closed(active, monkeypatch):
    import db_compile.staged_update as module

    source = active / "db/wh40k.sqlite"
    real_copy = module.shutil.copyfile
    before = source.read_bytes()

    def inject_sidecar(src, dst):
        result = real_copy(src, dst)
        source.with_name(source.name + "-wal").write_bytes(b"external fixture writer")
        return result

    monkeypatch.setattr(module.shutil, "copyfile", inject_sidecar)
    with pytest.raises(ValueError, match="not quiescent"):
        pin_inputs(inputs(active), project_root=active, stage_dir=stage(active))
    assert source.read_bytes() == before
    verify_manifest(stage(active))
    assert json.loads((stage(active) / "run-status.json").read_text())["status"] == "failed_incomplete"


def test_unwritable_manifest_and_failure_status_cannot_leave_pinned_status(active, monkeypatch):
    import db_compile.staged_update as module

    real_write = module._write_json

    def reject_finalization(path, payload):
        if path.name == "output-manifest.json" or payload.get("status") == "failed_incomplete":
            raise OSError("fixture disk failure")
        real_write(path, payload)

    monkeypatch.setattr(module, "_write_json", reject_finalization)
    with pytest.raises(OSError, match="fixture disk failure"):
        pin_inputs(inputs(active), project_root=active, stage_dir=stage(active))
    assert json.loads((stage(active) / "run-status.json").read_text())["status"] == "pinning_inputs"
    assert not (stage(active) / "output-manifest.json").exists()
