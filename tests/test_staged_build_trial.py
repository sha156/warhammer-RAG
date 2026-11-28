"""Paired real CSV/SQLite controls for a copied build-stage rehearsal."""
import hashlib
import json
import sqlite3
from contextlib import closing
from pathlib import Path

import pytest

from db_compile.staged_update import rehearse_build
from db_compile.update import UpdateConfig, stage_build


def inventory(root, exclude=()):
    root = root.resolve()
    excluded = tuple(Path(path).resolve() for path in exclude)
    return {
        path.relative_to(root).as_posix(): hashlib.sha256(path.read_bytes()).hexdigest()
        for path in root.rglob("*")
        if path.is_file()
        and not any(path == item or item in path.parents for item in excluded)
    }


def assert_outside_stage_unchanged(root, stage, before):
    assert inventory(root, exclude=(stage,)) == before


def test_outside_stage_inventory_catches_added_file(source):
    stage = source / "db_sources/staged-update-owned/build-1"
    before = inventory(source)
    (source / "unexpected-outside-stage.txt").write_text("unexpected", encoding="utf-8")
    with pytest.raises(AssertionError):
        assert_outside_stage_unchanged(source, stage, before)


@pytest.fixture
def source(tmp_path):
    root = tmp_path / "active"
    (root / "db").mkdir(parents=True)
    with closing(sqlite3.connect(root / "db/current.sqlite")) as conn, conn:
        conn.execute("CREATE TABLE units (id TEXT PRIMARY KEY, name_en TEXT)")
        conn.execute("INSERT INTO units VALUES ('retained', 'Existing reviewed unit')")
    csv = root / "db_sources/wahapedia"
    csv.mkdir(parents=True)
    (csv / "Factions.csv").write_text("id|name|link|\nSM|Space Marines||\n")
    (csv / "Datasheets.csv").write_text("id|name|faction_id|\nnew|New mirror unit|SM|\n")
    (csv / "Datasheets_models_cost.csv").write_text(
        "datasheet_id|line|description|cost|\nnew|1|1 model|180|\n")
    (csv / "Enhancements.csv").write_text(
        "id|faction_id|name|cost|detachment_id|\nE1|SM|Reviewed enhancement|20|D1|\n")
    (root / "wiki").mkdir()
    (root / "wiki/terms.json").write_text(json.dumps({"pairs": [
        {"canonical_id": "new", "zh": "New source name", "book": "fixture"}]}))
    (root / "wiki/live.md").write_text("Existing production page")
    return root


def run(source, name="build-1"):
    return rehearse_build(
        project_root=source,
        stage_dir=source / "db_sources/staged-update-owned" / name,
        db=source / "db/current.sqlite", csv_dir=source / "db_sources/wahapedia",
        terms=source / "wiki/terms.json")


def verify_outputs(stage):
    ledger = json.loads((stage / "output-manifest.json").read_text(encoding="utf-8"))
    actual = inventory(stage)
    del actual["output-manifest.json"]
    assert {r["path"]: r["sha256"] for r in ledger["files"]} == actual
    assert ledger["file_count"] == len(actual)
    assert ledger["total_bytes"] == sum((stage / p).stat().st_size for p in actual)


def test_actual_parent_build_replaces_target_but_candidate_only_replaces_copy(source, tmp_path):
    parent = tmp_path / "parent.sqlite"
    parent.write_bytes((source / "db/current.sqlite").read_bytes())
    original = parent.read_bytes()
    control = stage_build(UpdateConfig(db=parent, csv_dir=source / "db_sources/wahapedia",
                                       terms=source / "wiki/terms.json", offline=True))
    assert control.ok and parent.read_bytes() != original
    before = inventory(source)
    stage = run(source)
    assert_outside_stage_unchanged(source, stage, before)
    assert (stage / "baseline/db/wh40k.sqlite").read_bytes() == original
    with closing(sqlite3.connect(stage / "trial/db/wh40k.sqlite")) as conn:
        assert conn.execute("SELECT id, name_zh FROM units").fetchall() == [("new", "New source name")]
        assert json.loads(conn.execute("SELECT points_json FROM units").fetchone()[0])["points"] == 180
        assert conn.execute("SELECT id, cost FROM enhancements").fetchall() == [("E1", 20)]
    result = json.loads((stage / "build-result.json").read_text(encoding="utf-8"))
    assert result["detail"] == control.detail
    assert result["warning"] == control.warning
    assert result["detail"]["missing_csv"]  # Missing miniature inputs remain visible.
    status = json.loads((stage / "run-status.json").read_text(encoding="utf-8"))
    assert status["status"] == "build_rehearsed_restoration_not_run"
    assert not status["publication"] and not status["pipeline_run"] and not status["restoration_run"]
    verify_outputs(stage)


def test_real_csv_parse_failure_keeps_active_and_original_copy_recoverable(source):
    (source / "db_sources/wahapedia/Datasheets_models_cost.csv").write_text(
        "datasheet_id|cost|\nnew|not-a-price|\n")
    stage = source / "db_sources/staged-update-owned/build-1"
    before = inventory(source)
    with pytest.raises(RuntimeError, match="Copied build failed"):
        run(source)
    assert_outside_stage_unchanged(source, stage, before)
    assert (stage / "trial/db/wh40k.sqlite").read_bytes() == (source / "db/current.sqlite").read_bytes()
    status = json.loads((stage / "run-status.json").read_text(encoding="utf-8"))
    assert status["status"] == "failed_incomplete"
    assert json.loads((stage / "build-result.json").read_text(encoding="utf-8"))["error_type"] == "ValueError"
    verify_outputs(stage)


def test_parent_interruption_reaps_worker_and_keeps_failed_evidence(source, monkeypatch):
    import db_compile.staged_update as module

    stage = source / "db_sources/staged-update-owned/build-1"
    before = inventory(source)
    real_wait = module.subprocess.Popen.wait
    processes = []

    def interrupt(process, *args, **kwargs):
        if not processes:
            processes.append(process)
            raise KeyboardInterrupt("private interruption")
        return real_wait(process, *args, **kwargs)

    monkeypatch.setattr(module.subprocess.Popen, "wait", interrupt)
    with pytest.raises(KeyboardInterrupt):
        run(source)
    assert processes[0].poll() is not None
    assert_outside_stage_unchanged(source, stage, before)
    assert json.loads((stage / "run-status.json").read_text(encoding="utf-8"))["status"] == "failed_incomplete"
    verify_outputs(stage)


def test_report_failure_cannot_leave_build_success_status(source, monkeypatch):
    import db_compile.staged_update as module

    write = module._write_json
    stage = source / "db_sources/staged-update-owned/build-1"
    before = inventory(source)

    def reject_report(path, payload):
        if payload.get("status") == "build_rehearsed_restoration_not_run":
            raise OSError("private finalization failure")
        return write(path, payload)

    monkeypatch.setattr(module, "_write_json", reject_report)
    with pytest.raises(OSError, match="private finalization failure"):
        run(source)
    assert_outside_stage_unchanged(source, stage, before)
    assert json.loads((stage / "run-status.json").read_text(encoding="utf-8"))["status"] == "failed_incomplete"
    verify_outputs(stage)


def test_new_csv_source_drift_after_worker_is_visible(source, monkeypatch):
    import db_compile.staged_update as module

    before = inventory(source)
    stage = source / "db_sources/staged-update-owned/build-1"
    real_wait = module.subprocess.Popen.wait

    def introduce_source(process, *args, **kwargs):
        code = real_wait(process, *args, **kwargs)
        (source / "db_sources/wahapedia/Abilities.csv").write_text(
            "id|name|description|\nA1|External source addition|body|\n")
        return code

    monkeypatch.setattr(module.subprocess.Popen, "wait", introduce_source)
    with pytest.raises(ValueError, match="inventory changed"):
        run(source)
    expected = dict(before)
    expected["db_sources/wahapedia/Abilities.csv"] = hashlib.sha256(
        (source / "db_sources/wahapedia/Abilities.csv").read_bytes()).hexdigest()
    assert inventory(source, exclude=(stage,)) == expected
    assert json.loads((stage / "run-status.json").read_text(encoding="utf-8"))["status"] == "failed_incomplete"
    verify_outputs(stage)
