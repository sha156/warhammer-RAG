"""Disposable pipeline/CLI regressions; every source declaration is synthetic."""
from contextlib import closing
import json
import sqlite3
import subprocess
import sys
from pathlib import Path

import pytest

from db_compile import source_reconcile, update


def _fixture(tmp_path, bad=False):
    db = tmp_path / "trial.sqlite"
    # The transaction context does not close SQLite's target handle; release it
    # before the CLI child atomically replaces this file on Windows.
    with closing(sqlite3.connect(db)) as conn, conn:
        conn.execute("CREATE TABLE abilities(id TEXT PRIMARY KEY, text_zh TEXT)")
        conn.executemany("INSERT INTO abilities VALUES (?, ?)",
                         [("one", "old"), ("two", "drift" if bad else "old")])
    manifest = tmp_path / "synthetic.json"
    manifest.write_text(json.dumps({"patches": [
        {"table": "abilities", "key": {"id": uid},
         "from": {"text_zh": "old"}, "to": {"text_zh": "new"},
         "source": {"url": "https://example.com/synthetic.pdf",
                    "sha256": "a" * 64, "page": 1}}
        for uid in ("one", "two")]}), encoding="utf-8")
    return db, manifest


def _spy_pipeline(monkeypatch, calls, source_result=None, failing_stage=None):
    """Keep the real ordering and critical flags, replace unrelated asset work."""
    pipeline = []
    for title, original, critical in update._PIPELINE:
        if original is update.stage_source_reconcile and source_result is None:
            fn = original
        else:
            def fn(cfg, original=original):
                calls.append((original.__name__, cfg.offline))
                if original is update.stage_source_reconcile:
                    return source_result
                if original is update.stage_fp_rules:
                    return update.StageResult("fp_rules", failing_stage != "fp_rules",
                                              "synthetic rules stage", warning="retained warning")
                if original is update.stage_mfm_apply and failing_stage == "mfm_apply":
                    return update.StageResult("mfm_apply", False, "synthetic optional failure")
                return update.StageResult(original.__name__, True, "asset stage spy")
            fn.__name__ = original.__name__
            fn.writes_db = getattr(original, "writes_db", False)
        pipeline.append((title, fn, critical))
    monkeypatch.setattr(update, "_PIPELINE", pipeline)
    monkeypatch.setattr(update, "_RESTORE_STAGES",
                        [(title, fn) for title, fn, _ in pipeline
                         if getattr(fn, "writes_db", False)])


@pytest.mark.parametrize("entry", [update.restore_authority_layers, update.run_update])
def test_actual_reconcile_drift_stops_every_downstream_stage(tmp_path, monkeypatch, entry):
    db, manifest = _fixture(tmp_path, bad=True)
    calls = []
    _spy_pipeline(monkeypatch, calls)
    report = entry(update.UpdateConfig(db=db, source_reconcile_manifest=manifest))
    assert not report.ok
    assert report.aborted_at == "stage_source_reconcile"
    assert "prior-value mismatch" in report.stages[-1].summary
    assert report.stages[-2].warning == "retained warning"
    expected = ["stage_fp_errata", "stage_fp_rules"]
    if entry is update.run_update:
        expected = ["stage_bsdata_pull", "stage_mfm_fetch", "stage_build"] + expected
    assert [name for name, _ in calls] == expected
    if entry is update.restore_authority_layers:
        assert all(offline for _, offline in calls)
    with sqlite3.connect(db) as conn:
        assert conn.execute("SELECT * FROM abilities ORDER BY id").fetchall() == [
            ("one", "old"), ("two", "drift")]
        assert not conn.execute("SELECT name FROM sqlite_master WHERE name LIKE 'official_%'").fetchall()


@pytest.mark.parametrize("entry", [update.restore_authority_layers, update.run_update])
def test_revision_union_drift_stops_real_pipeline(tmp_path, monkeypatch, entry):
    db, manifest = _fixture(tmp_path)
    with sqlite3.connect(db) as conn:
        conn.execute("CREATE TABLE models(unit_id TEXT,name TEXT,t INTEGER,m INTEGER)")
        conn.execute("INSERT INTO models VALUES ('model','Synthetic',6,6)")
    source = {"url": "https://example.com/synthetic.pdf", "sha256": "a" * 64, "page": 1}
    # This mixed row has an already-current later t value but stale m. It must
    # never be accepted as C, nor trigger any downstream authority projections.
    manifest.write_text(json.dumps({"revisions": [
        {"source_date": "2026-01-01", "patches": [{"table": "models",
         "key": {"unit_id": "model", "name": "Synthetic"}, "from": {"t": 4},
         "to": {"t": 5}, "source": source}]},
        {"source_date": "2026-02-01", "patches": [{"table": "models",
         "key": {"unit_id": "model", "name": "Synthetic"}, "from": {"t": 5, "m": 6},
         "to": {"t": 6, "m": 8}, "source": source}]}]}), encoding="utf-8")
    calls = []
    _spy_pipeline(monkeypatch, calls)
    report = entry(update.UpdateConfig(db=db, source_reconcile_manifest=manifest))
    assert not report.ok and report.aborted_at == "stage_source_reconcile"
    assert "prior-value mismatch" in report.stages[-1].summary
    expected = ["stage_fp_errata", "stage_fp_rules"]
    if entry is update.run_update:
        expected = ["stage_bsdata_pull", "stage_mfm_fetch", "stage_build"] + expected
    assert [name for name, _ in calls] == expected
    with sqlite3.connect(db) as conn:
        assert conn.execute("SELECT t,m FROM models").fetchone() == (6, 6)


@pytest.mark.parametrize("entry", [update.restore_authority_layers, update.run_update])
def test_explicit_critical_failure_stops_downstream(tmp_path, monkeypatch, entry):
    db, _ = _fixture(tmp_path)
    calls = []
    _spy_pipeline(monkeypatch, calls, source_result=update.StageResult(
        "source_reconcile", False, "synthetic required failure", warning="failure warning"))
    report = entry(update.UpdateConfig(db=db))
    assert not report.ok and report.aborted_at == "source_reconcile"
    assert report.stages[-1].warning == "failure warning"
    assert calls[-1][0] == "stage_source_reconcile"
    assert "stage_mfm_apply" not in [name for name, _ in calls]


@pytest.mark.parametrize("entry", [update.restore_authority_layers, update.run_update])
@pytest.mark.parametrize("failing_stage", [None, "fp_rules", "mfm_apply"],
                         ids=["warning-only", "legacy-write-fails", "later-optional-fails"])
def test_restore_aborts_on_legacy_write_failure_only(tmp_path, monkeypatch, entry, failing_stage):
    db, manifest = _fixture(tmp_path)
    monkeypatch.setattr(source_reconcile, "MANIFEST", manifest)
    calls = []
    _spy_pipeline(monkeypatch, calls, failing_stage=failing_stage)
    report = entry(update.UpdateConfig(db=db, offline=True))
    assert report.ok is (failing_stage is None)
    assert next(s for s in report.stages if s.name == "fp_rules").warning == "retained warning"
    if failing_stage == "fp_rules":
        assert report.aborted_at == "fp_rules"
        assert calls[-1][0] == "stage_fp_rules"
    else:
        assert report.aborted_at is None
        assert "stage_mfm_apply" in [name for name, _ in calls]
        assert "stage_zh_weapons" in [name for name, _ in calls]
        if failing_stage == "mfm_apply":
            assert not next(s for s in report.stages if s.name == "mfm_apply").ok
    expected = "old" if failing_stage == "fp_rules" else "new"
    with closing(sqlite3.connect(db)) as conn:
        assert conn.execute("SELECT text_zh FROM abilities ORDER BY id").fetchall() == [(expected,), (expected,)]


def test_plain_build_cli_restores_legacy_mfm_cache(tmp_path, monkeypatch):
    from db_compile.__main__ import main
    from tests.test_authority_rebuild import minimal_authority

    cfg, _ = minimal_authority(tmp_path)
    cache = tmp_path / update.UpdateConfig().mfm_json
    cache.parent.mkdir(parents=True)
    cache.write_text(json.dumps({
        "fetched_at": "2026-09-14",
        "factions": {"orks": [["GORKANAUT", "YOUR UNIT COSTS", "1 model", 325]]},
    }), encoding="utf-8")
    details = tmp_path / update.UpdateConfig().blacklibrary_details
    details.parent.mkdir(parents=True)
    details.write_bytes(cfg.blacklibrary_details.read_bytes())
    monkeypatch.chdir(tmp_path)
    monkeypatch.setattr(source_reconcile, "MANIFEST", cfg.source_reconcile_manifest)
    monkeypatch.setattr(sys, "argv", ["db_compile", "build", "--db", str(cfg.db),
                                     "--csv-dir", str(cfg.csv_dir), "--terms", str(cfg.terms)])

    main()
    with closing(sqlite3.connect(cfg.db)) as conn:
        price = json.loads(conn.execute("SELECT points_json FROM units WHERE id='one'").fetchone()[0])
        assert price["points"] == 325
        assert price["mfm"]["fetched_at"] == "2026-09-14"


# Invoke the actual CLI against a complete local miniature source fixture.
def _run_build_cli(tmp_path, manifest, csv_overrides, *, no_restore=False):
    from db_compile import authority_rebuild, retained_metadata
    from db_compile.build import build_database
    from tests.test_authority_rebuild import minimal_authority, prior_plan

    cfg, raw = minimal_authority(tmp_path, manifest, csv_overrides=csv_overrides)
    build_database(cfg.csv_dir, cfg.db, cfg.terms, historical_mfm_snapshot=cfg.historical_mfm_snapshot)
    before = cfg.db.read_bytes()
    if no_restore:
        options = ["--no-restore", "--db", str(cfg.db), "--csv-dir", str(cfg.csv_dir), "--terms", str(cfg.terms)]
    else:
        plan = authority_rebuild.make_plan(cfg, retention=prior_plan(cfg.db), current_snapshot=raw)
        plan_path = tmp_path / "plan.json"
        plan_path.write_bytes(retained_metadata.bundle_bytes(plan))
        options = ["--authority-plan", str(plan_path)]
    result = subprocess.run(
        [sys.executable, "-X", "utf8", "-m", "db_compile", "build", *options],
        cwd=str(Path(__file__).resolve().parents[1]), capture_output=True,
        encoding="utf-8", timeout=60)
    return cfg.db, before, result


@pytest.mark.parametrize("bad,no_restore,expected", [(True, False, 1), (False, False, 0), (True, True, 0)])
def test_build_cli_process_status(tmp_path, bad, no_restore, expected):
    _, manifest_path = _fixture(tmp_path, bad=bad)
    manifest = json.loads(manifest_path.read_bytes())
    db, before, result = _run_build_cli(tmp_path, manifest, {
        "Abilities.csv": "id|name|description|\none|Synthetic one|old|\ntwo|Synthetic two|"
                         + ("drift" if bad else "old") + "|\n",
    }, no_restore=no_restore)
    assert "'abilities': 2" in result.stdout
    assert result.returncode == expected, result.stdout + result.stderr
    if bad and not no_restore:
        assert "prior-value mismatch" in result.stdout
        assert "Required restoration failed" in result.stdout
        assert "[4/11]" not in result.stdout
        assert db.read_bytes() == before
    with closing(sqlite3.connect(db)) as conn:
        rows = conn.execute("SELECT id, text_zh FROM abilities ORDER BY id").fetchall()
        assert rows == ([("one", "old"), ("two", "drift")] if bad
                        else [("one", "new"), ("two", "new")])
        assert conn.execute("SELECT name_en FROM abilities WHERE id='one'").fetchone() == ("Synthetic one",)


@pytest.mark.parametrize("entry", [update.restore_authority_layers, update.run_update])
def test_dated_reversal_checkpoint_conflict_aborts_real_pipeline(tmp_path, monkeypatch, entry):
    from tests.test_official_dated_reversals import database, revisions

    db = database(tmp_path, state="A", checkpoint=0)
    manifest = tmp_path / "synthetic-reversal.json"
    manifest.write_text(json.dumps({"revisions": revisions()}), encoding="utf-8")
    before = db.read_bytes()
    calls = []
    _spy_pipeline(monkeypatch, calls)
    report = entry(update.UpdateConfig(db=db, source_reconcile_manifest=manifest))
    assert not report.ok and report.aborted_at == "stage_source_reconcile"
    assert "checkpoint and guarded row disagree" in report.stages[-1].summary
    assert not any(name in ("stage_mfm_apply", "stage_zh_weapons") for name, _ in calls)
    assert db.read_bytes() == before


def test_dated_reversal_fresh_csv_cli_fails_without_manufacturing_history(tmp_path):
    from tests.test_official_dated_reversals import revisions

    declared = revisions()
    for item in declared:
        patch = item["patches"][0]
        for values in (patch["from"], patch["to"]):
            values["keywords_json"] = json.dumps({"keywords": [values["keywords_json"]],
                                                 "faction_keywords": []})
            if "version" in values:
                values["version"] = None
    db, before, result = _run_build_cli(tmp_path, {"revisions": declared}, {
        "Datasheets_keywords.csv": "datasheet_id|keyword|is_faction_keyword|\none|A|false|\n",
    })
    assert result.returncode == 1, result.stdout + result.stderr
    assert "Required restoration failed" in result.stdout
    assert "requires preexisting source history" in result.stdout
    assert db.read_bytes() == before
    with closing(sqlite3.connect(db)) as conn:
        assert not conn.execute("SELECT name FROM sqlite_master WHERE name LIKE 'official_%'").fetchall()
        assert conn.execute("SELECT keywords_json,version FROM units WHERE id='one'").fetchone() == (
            declared[0]["patches"][0]["from"]["keywords_json"], None)


@pytest.mark.parametrize("entry", [update.restore_authority_layers, update.run_update])
def test_empty_model_duplicate_aborts_real_pipeline(tmp_path, monkeypatch, entry):
    from tests.test_official_empty_model_keys import database, patch

    db = database(tmp_path)
    with closing(sqlite3.connect(db)) as conn, conn:
        conn.execute("INSERT INTO models VALUES ('one','','4','2')")
    manifest = tmp_path / "empty-model.json"
    manifest.write_text(json.dumps({"patches": [patch()]}), encoding="utf-8")
    before = db.read_bytes()
    calls = []
    _spy_pipeline(monkeypatch, calls)
    report = entry(update.UpdateConfig(db=db, source_reconcile_manifest=manifest))
    assert not report.ok and report.aborted_at == "stage_source_reconcile"
    assert "Ambiguous exact empty model target" in report.stages[-1].summary
    assert not any(name in ("stage_mfm_apply", "stage_zh_weapons") for name, _ in calls)
    assert db.read_bytes() == before


@pytest.mark.parametrize("duplicate,expected", [(False, 0), (True, 1)])
def test_actual_csv_empty_model_cli_restoration_status(tmp_path, duplicate, expected):
    from tests.test_official_empty_model_keys import patch

    db, before, result = _run_build_cli(tmp_path, {"patches": [patch()]}, {
        "Datasheets_models.csv": "datasheet_id|name|T|\n" + "one||4|\n" * (2 if duplicate else 1),
    })
    assert result.returncode == expected, result.stdout + result.stderr
    if duplicate:
        assert "Required restoration failed" in result.stdout
        assert "Ambiguous exact empty model target" in result.stdout
        assert "[4/11]" not in result.stdout
        assert db.read_bytes() == before
    with closing(sqlite3.connect(db)) as conn:
        assert conn.execute("SELECT unit_id,name,t FROM models").fetchall() == (
            [("one", "", "4"), ("one", "", "4")] if duplicate else [("one", "", "5")])
