"""Actual copied offline authority dispatch on independent SQLite/CSV sources."""
import hashlib
import json
import os
from pathlib import Path
import shutil
import sqlite3
from contextlib import closing
from dataclasses import replace

import pytest

from db_compile.staged_update import run_staged_update
from db_compile.update import UpdateConfig, restore_authority_layers, stage_build
from db_compile.mfm_source import load_snapshot
from db_compile.mfm_sync import operational_factions
from tests.test_staged_build_trial import inventory, source, verify_outputs, assert_outside_stage_unchanged
from tests.test_mfm_sync import card, source_card


def write(path, data):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")
    return path


@pytest.fixture
def inputs(source):
    raw = source / "raw"
    raw.mkdir()
    html = '<h3>UNITS</h3>' + source_card(card("NEW MIRROR UNIT", 190))
    html += source_card(card("PRICE ONLY RECORD", 60))
    html += source_card(card("CONDITIONAL RECORD", 5, models="per Storm Shield").replace(
        "YOUR UNIT COSTS", "YOUR 3RD + UNIT COSTS"))
    (raw / "space-marines.html").write_text(html, encoding="utf-8")
    data = (raw / "space-marines.html").read_bytes()
    write(raw / "manifest.json", {"fetched_at": "2026-10-03T19:00:00+00:00", "pages": {
        "space-marines": {"url": "https://example.com/mfm/space-marines",
                          "sha256": hashlib.sha256(data).hexdigest(), "bytes": len(data)}}})
    snapshot = load_snapshot(raw)
    (source / "db_sources/wahapedia/Datasheets_keywords.csv").write_text(
        "datasheet_id|keyword|model|is_faction_keyword|\nnew|Adeptus Astartes||true|\n",
        encoding="utf-8",
    )
    cfg = UpdateConfig(
        db=source / "db/current.sqlite", csv_dir=source / "db_sources/wahapedia",
        terms=source / "wiki/terms.json", offline=True,
        bsdata=source / "bsdata", refined=source / "data_refined",
        mfm_json=write(source / "inputs/mfm.json", {
            "fetched_at": snapshot["fetched_at"], "source_snapshot": snapshot,
            "factions": operational_factions(snapshot), "failed": [], "parse_broken": []}),
        fp_errata=write(source / "inputs/errata.json", {}),
        fp_rules=write(source / "inputs/rules.json", {}),
        source_reconcile_manifest=write(source / "inputs/reconcile.json", {"patches": [{
            "table": "units", "key": {"id": "new"},
            "from": {"version": None}, "to": {"version": "reviewed-synthetic"},
            "source": {"url": "https://example.com/rules.pdf", "sha256": "a" * 64, "page": 1}}]}),
        official_zh_map=write(source / "inputs/zh.json", {key: {} for key in (
            "stratagems", "stratagems_by_id", "enhancements", "enhancements_by_id", "detachments")}),
        dsl_payloads=source / "dsl",
        blacklibrary_cache=write(source / "blacklibrary/units.json", [{
            "id": 1, "gameId": 2, "topName": "Space Marines", "unitName": "新镜像单位",
            "unitEnglishName": "New mirror unit", "userId": "discard-private-account"}]),
        blacklibrary_details=write(source / "blacklibrary/details.json", [{
            "id": 1, "name_en": "New mirror unit", "name_zh": "新镜像单位", "faction_zh": "Space Marines",
            "detail": {"能力": [{"name": "Retained ability", "text": "Dated community body"}]}}]),
        manifest=write(source / "inputs/downloads.json", {"categories": {"warhammer-40000": {
            "Core rules": {"filename": "old.pdf", "url": "https://example.com/old.pdf"}}}}),
    )
    # Nonempty required directories, with actual parsers (no no-op stage spies).
    cfg.bsdata.mkdir()
    (cfg.bsdata / "mini.cat").write_text('<catalogue xmlns="http://www.battlescribe.net/schema/catalogueSchema"/>')
    cfg.refined.mkdir()
    (cfg.refined / "retained.md").write_text("No fabricated bilingual identity")
    write(cfg.dsl_payloads / "empty.json", {"entries": []})
    write(cfg.blacklibrary_details.with_name("weapon_names_history.json"), {"records": []})
    write(cfg.blacklibrary_cache.with_name("aliases_history.json"), {
        "pairs": [["旧镜像单位", "New mirror unit"]],
    })
    os.utime(cfg.blacklibrary_details, (1700000000, 1700000000))
    catalogue = write(source / "inputs/catalogue.json", {"fetched_at": "2026-10-04T01:00:00+00:00",
        "documents": [{"title": "Core rules", "filename": "new.pdf", "url": "https://example.com/new.pdf"}]})
    from db_compile.build import EXPECTED_CSV

    for filename in EXPECTED_CSV:
        path = cfg.csv_dir / filename
        if not path.exists():
            path.write_text("id|name|\n", encoding="utf-8")
    # F1 requires an exact starting identity inventory. Leave mirror prices and
    # unpatched text in the prior so the staged run still has reviewable changes.
    assert stage_build(cfg).ok
    return source, cfg, raw, catalogue


def run(inputs, name="full", **kwargs):
    root, cfg, raw, catalogue = inputs
    return run_staged_update(cfg, project_root=root,
        stage_dir=root / "db_sources/staged-update-owned" / name,
        mfm_raw=raw, downloads_catalogue=catalogue, **kwargs)


def test_full_actual_restoration_and_review_on_copied_inputs(inputs):
    root, cfg, raw, catalogue = inputs
    before = inventory(root)
    stage = run(inputs)
    assert_outside_stage_unchanged(root, stage, before)
    with closing(sqlite3.connect(stage / "trial/db/wh40k.sqlite")) as conn:
        assert conn.execute("SELECT id,version FROM units").fetchall() == [("new", "reviewed-synthetic")]
        points = json.loads(conn.execute("SELECT points_json FROM units").fetchone()[0])
        assert points["points"] == 190 and points["mfm"]["current"]
        assert conn.execute("SELECT count(*) FROM official_mfm_points").fetchone()[0] == 3
        assert conn.execute("SELECT tier,models,cost FROM official_mfm_points WHERE unit_name='CONDITIONAL RECORD'").fetchone() == ("YOUR 3RD + UNIT COSTS", "per Storm Shield", 5)
        assert conn.execute("SELECT count(*) FROM units WHERE name_en='PRICE ONLY RECORD'").fetchone()[0] == 0
        assert conn.execute("SELECT canonical_id FROM aliases WHERE alias='新镜像单位'").fetchone() == ("new",)
        assert conn.execute("SELECT count(*) FROM unit_zh_detail").fetchone()[0] == 1
    result = json.loads((stage / "pipeline-result.json").read_text(encoding="utf-8"))
    assert [r["name"] for r in result["stages"]] == [
        "build", "fp_errata", "fp_rules", "source_reconcile", "mfm_apply", "official_zh",
        "dsl_apply", "aliases", "aliases_blackforum", "aliases_community", "zh_details",
        "retired_aliases", "zh_weapons", "f3_reviewed_zh_projection", "f4_custodes_history",
        "crosscheck", "mfm_check"]
    history = next(r for r in result["stages"] if r["name"] == "f4_custodes_history")
    assert history["ok"] and history["detail"]["decisions"] == 0  # Space Marines-only fixture.
    assert result["stages"][-1]["warning"]  # Small fixture is not represented as full coverage.
    archive = next(r for r in result["stages"] if r["name"] == "zh_details")["detail"]["source_archive"]
    assert archive["cached_at"].startswith("2023-11-14T")
    freshness = json.loads((stage / "freshness-review.json").read_text(encoding="utf-8"))
    assert freshness["diff"]["changed"] == [["Core rules", "old.pdf", "new.pdf"]]
    assert not freshness["new_capture"] and not freshness["body_certification"]
    assert freshness["unbound_current_bodies"][0]["filename"] == "new.pdf"
    trace = json.loads((stage / "access-trace.json").read_text(encoding="utf-8"))
    assert all(str(stage / "trial") in p for p in trace["project_modules"].values())
    assert trace["denied_paths"] == []
    diff = json.loads((stage / "database-diff.json").read_text(encoding="utf-8"))
    assert diff["tables"]["units"]["removed_rows"][0]["version"] is None
    assert diff["tables"]["unit_zh_detail"]["added_rows"]
    status = json.loads((stage / "run-status.json").read_text(encoding="utf-8"))
    assert status["status"] == "complete_pending_review" and not status["publication"]
    assert "discard-private-account" not in (stage / "trial/db_sources/blacklibrary/units.json").read_text(encoding="utf-8")
    verify_outputs(stage)


def test_offline_stage_projects_reviewed_zh_after_f12_and_records_final_values(inputs):
    _, cfg, _, _ = inputs
    with (cfg.csv_dir / "Datasheets.csv").open("a", encoding="utf-8") as stream:
        stream.write("000000025|Kommandos|ORK|\n")
    with (cfg.csv_dir / "Factions.csv").open("a", encoding="utf-8") as stream:
        stream.write("ORK|Orks||\n")
    units = json.loads(cfg.blacklibrary_cache.read_bytes())
    units.append({"id": 25, "gameId": 2, "topName": "Orks", "unitName": "特战队",
                  "unitEnglishName": "Kommandos"})
    write(cfg.blacklibrary_cache, units)
    assert stage_build(cfg).ok

    stage = run(inputs)
    result = json.loads((stage / "pipeline-result.json").read_bytes())
    names = [row["name"] for row in result["stages"]]
    index = names.index("f3_reviewed_zh_projection")
    assert names.index("zh_details") < names.index("retired_aliases") < index
    assert result["stages"][index]["detail"]["name_changes"] == 1
    assert result["stages"][index]["warning"]  # Other reviewed units are missing from the fixture.

    database = stage / "trial/db/wh40k.sqlite"
    with closing(sqlite3.connect(database)) as conn:
        assert conn.execute("SELECT name_zh FROM units WHERE id='000000025'").fetchone() == ("特战小子",)
    diff = json.loads((stage / "database-diff.json").read_bytes())["tables"]
    [kommandos] = [row for row in diff["units"]["added_rows"] if row["id"] == "000000025"]
    assert kommandos["name_zh"] == "特战小子"
    assert {"alias": "特战队", "canonical_id": "000000025", "lang": "zh", "source": "blackforum"} in (
        diff["aliases"]["added_rows"])
    manifest = json.loads((stage / "output-manifest.json").read_bytes())
    manifest_paths = {row["path"] for row in manifest["files"]}
    assert {"trial/db_compile/f3_reviewed_zh_projection.json", "trial/db/wh40k.sqlite",
            "database-diff.json"} <= manifest_paths
    verify_outputs(stage)


def test_staged_alias_history_matches_direct_restoration(inputs, tmp_path):
    _, cfg, _, _ = inputs
    # Exact rows from the October 4 real CLI trial's removed-alias witness.
    fixture = Path(__file__).with_name("fixtures") / "staged_alias_history.json"
    removed = json.loads(fixture.read_text(encoding="utf-8"))
    expected = {(alias, uid, "zh", "blackforum") for alias, _, uid, _ in removed}
    assert len(expected) == 43
    with (cfg.csv_dir / "Datasheets.csv").open("a", encoding="utf-8") as stream:
        for _, name, uid, faction in removed:
            stream.write(f"{uid}|{name}|{faction}|\n")
    history = "db_sources/blacklibrary/aliases_history.json"
    source_history = write(cfg.blacklibrary_cache.with_name("aliases_history.json"), {
        "pairs": [[alias, name] for alias, name, _, _ in removed],
    })

    assert stage_build(cfg).ok
    stage = run(inputs)
    direct = replace(cfg, db=tmp_path / "direct.sqlite")
    shutil.copyfile(cfg.db, direct.db)
    assert stage_build(direct).ok
    assert restore_authority_layers(direct).ok

    def aliases(db):
        with closing(sqlite3.connect(db)) as conn:
            return set(conn.execute("SELECT alias,canonical_id,lang,source FROM aliases"))

    staged_aliases = aliases(stage / "trial/db/wh40k.sqlite")
    assert staged_aliases == aliases(direct.db)
    assert expected <= staged_aliases
    assert (stage / "baseline" / history).read_bytes() == source_history.read_bytes()


def test_external_authority_inputs_are_read_only_inside_stage(inputs, tmp_path, monkeypatch):
    from db_compile import staged_update

    root, cfg, _, _ = inputs
    bootstrap = {"source_date": "2026-09-14", "patches": []}
    target = json.loads(cfg.source_reconcile_manifest.read_bytes())
    target["source_date"] = "2026-09-30"
    write(cfg.source_reconcile_manifest, {"revisions": [bootstrap, target]})
    cfg.source_reconcile_bootstrap_manifest = write(tmp_path / "bootstrap.json", bootstrap)
    cfg.historical_mfm_snapshot = tmp_path / "historical"
    write(cfg.historical_mfm_snapshot / "manifest.json", {"fixture": "no historical identities"})
    (cfg.historical_mfm_snapshot / "space-marines.html").write_text("<html/>")
    bootstrap_hash = hashlib.sha256(cfg.source_reconcile_bootstrap_manifest.read_bytes()).hexdigest()
    # Substitute the independently pinned synthetic bootstrap fingerprint. All
    # actual parsing, file rebinding and hash checks happen in the copied worker.
    monkeypatch.setattr(staged_update, "_AUTHORITY_WORKER", staged_update._AUTHORITY_WORKER.replace(
        "    _authority_worker(stage)",
        "    from db_compile import authority_rebuild\n"
        f"    authority_rebuild._BOOTSTRAP_SHA256 = {bootstrap_hash!r}\n"
        "    _authority_worker(stage)",
    ))
    before = inventory(root)
    stage = run(inputs)
    assert_outside_stage_unchanged(root, stage, before)
    trace = json.loads((stage / "access-trace.json").read_bytes())
    read_paths = {Path(path) for path in trace["reads"]}
    assert not trace["denied_paths"]
    assert all(stage in path.parents for path in read_paths)
    assert {"db_compile.authority_rebuild", "db_compile.retained_metadata", "db_compile.source_coverage",
            "db_compile.mfm_history"} <= trace["project_modules"].keys()
    manifest = json.loads((stage / "input-manifest.json").read_bytes())
    destinations = {Path(row["source"]): row["path"] for row in manifest["files"]}
    for original in (cfg.source_reconcile_bootstrap_manifest, cfg.source_reconcile_manifest,
                     cfg.historical_mfm_snapshot / "manifest.json",
                     cfg.historical_mfm_snapshot / "space-marines.html"):
        assert stage / "trial" / destinations[original] in read_paths
    verify_outputs(stage)


def test_staged_rebuild_matches_direct_with_retained_coverage(inputs, tmp_path):
    from db_compile import authority_rebuild, source_coverage
    from db_compile.staged_update import _database_rows
    from tests.test_authority_rebuild import prior_plan
    from tests.test_source_coverage import manifest, record

    _, cfg, raw, _ = inputs
    assert restore_authority_layers(cfg).ok
    snapshot = load_snapshot(raw)
    page = snapshot["pages"]["space-marines"]
    declaration = record(status="source_only_price")
    declaration["identity"]["name_en"] = "Price Only Record"
    declaration["reviewed_on"] = "2026-10-04"
    evidence = {"url": page["url"], "sha256": page["sha256"], "kind": "web", "page": None,
                "source_date": None, "captured_at": snapshot["fetched_at"]}
    declaration["body"]["sources"] = declaration["points"]["sources"] = [evidence]
    with closing(sqlite3.connect(cfg.db)) as conn, conn:
        conn.execute("BEGIN IMMEDIATE")
        source_coverage.apply_coverage(conn, manifest(declaration), expected_records=[None])

    direct = replace(cfg, db=tmp_path / "direct.sqlite")
    shutil.copy2(cfg.db, direct.db)
    plan = authority_rebuild.make_plan(direct, retention=prior_plan(direct.db), current_snapshot=raw)
    result = authority_rebuild.rebuild_with_authorities(direct, plan=plan)
    assert result.ok
    stage = run(inputs)
    candidate = stage / "trial/db/wh40k.sqlite"
    assert _database_rows(candidate) == _database_rows(direct.db)
    with closing(sqlite3.connect(candidate)) as conn:
        assert source_coverage.resolve_coverage(
            conn, name_en="Price Only Record", faction_slug="space-marines") == declaration
    verify_outputs(stage)


@pytest.mark.parametrize("failure", ["rollback", "post_apply_drift"])
def test_mfm_failure_blocks_cli_publication(inputs, monkeypatch, failure):
    import sys
    from db_compile import staged_update
    from db_compile.__main__ import main
    from tests.test_staged_cli import arguments

    root, cfg, _, _ = inputs
    stage = root / "db_sources/staged-update-owned" / failure
    before = inventory(root)
    if failure == "rollback":
        injection = "    mfm_sync.verify_ledger = lambda *a, **kw: {'equal': False}\n"
    else:
        injection = '''    apply_snapshot = mfm_sync.apply_snapshot
    def apply_then_drift(path, snapshot):
        import sqlite3
        from contextlib import closing
        result = apply_snapshot(path, snapshot)
        with closing(sqlite3.connect(path)) as conn, conn:
            conn.execute("UPDATE units SET points_json = json_set(points_json, '$.mfm.current', json('false'))")
        return result
    mfm_sync.apply_snapshot = apply_then_drift
'''
    worker = staged_update._AUTHORITY_WORKER.replace(
        "    _authority_worker(stage)",
        "    from db_compile import mfm_sync\n" + injection + "    _authority_worker(stage)",
    )
    monkeypatch.setattr(staged_update, "_AUTHORITY_WORKER", worker)
    monkeypatch.setattr(sys, "argv", ["db_compile", "update", "--stage-only", *arguments(inputs, stage)])
    with pytest.raises(SystemExit) as result:
        main()
    assert result.value.code == 1
    status = json.loads((stage / "run-status.json").read_bytes())
    pipeline = json.loads((stage / "pipeline-result.json").read_bytes())
    assert not status["promotable"] and not pipeline["promotable"]
    assert status["failure_reason"] == pipeline["failure_reason"]
    assert ("mfm_apply" if failure == "rollback" else "marker/capture drift") in status["failure_reason"]
    assert not (stage / "database-diff.json").exists()
    mfm_rows = [row for row in pipeline["stages"] if row["name"] in {"mfm_apply", "stage_mfm_apply"}]
    assert len(mfm_rows) == 1
    assert mfm_rows[0]["ok"] is (failure == "post_apply_drift")
    progress = json.loads((stage / "pipeline-progress.json").read_bytes())
    assert progress["stages"] == pipeline["stages"]
    assert (stage / "trial/db/wh40k.sqlite").read_bytes() == cfg.db.read_bytes()
    assert_outside_stage_unchanged(root, stage, before)
    verify_outputs(stage)


def test_absent_historical_snapshot_is_explicitly_recorded(inputs):
    stage = run(inputs, "absent-history")
    spec = json.loads((stage / "trial-config.json").read_bytes())
    assert spec["config"]["historical_mfm_snapshot"] is None
    assert spec["historical_snapshot"] == {
        "path": None, "status": "historical snapshot not present at pin time"}
    status = json.loads((stage / "run-status.json").read_bytes())
    assert status["historical_snapshot"] == spec["historical_snapshot"]
    verify_outputs(stage)


@pytest.mark.parametrize("escape", ["read", "write", "baseline", "network", "timestamp"])
def test_worker_denies_real_default_leaks_and_baseline_mutation(inputs, monkeypatch, escape):
    import db_compile.staged_update as module
    root, cfg, raw, catalogue = inputs
    stage = root / "db_sources/staged-update-owned/full"
    before = inventory(root)
    original_stamp = cfg.db.stat().st_mtime_ns
    if escape == "read":
        operation = f"Path({str(cfg.db)!r}).read_bytes()"
    elif escape == "write":
        operation = f"Path({str(cfg.db)!r}).write_bytes(b'bad')"
    elif escape == "baseline":
        operation = "(stage / 'baseline/db/wh40k.sqlite').write_bytes(b'bad')"
    elif escape == "timestamp":
        operation = f"os.utime({str(cfg.db)!r}, (0, 0))"
    else:
        operation = "__import__('socket').getaddrinfo('127.0.0.1', 9)"
    worker = module._AUTHORITY_WORKER.replace("    _authority_worker(stage)", f"    {operation}\n    _authority_worker(stage)")
    monkeypatch.setattr(module, "_AUTHORITY_WORKER", worker)
    with pytest.raises(RuntimeError, match="Copied offline authority"):
        run(inputs)
    assert_outside_stage_unchanged(root, stage, before)
    assert cfg.db.stat().st_mtime_ns == original_stamp
    assert (stage / "baseline/db/wh40k.sqlite").read_bytes() == cfg.db.read_bytes()
    status = json.loads((stage / "run-status.json").read_text(encoding="utf-8"))
    assert status["status"] == "failed_incomplete"
    if escape in {"read", "write", "timestamp"}:
        assert "denied paths in access-trace.json" in status["failure_reason"]
    verify_outputs(stage)


@pytest.mark.parametrize("exit_code", [0, 1])
def test_denied_access_trace_fails_parent_trial(inputs, monkeypatch, exit_code):
    import db_compile.staged_update as module

    root, cfg, raw, catalogue = inputs
    stage = root / "db_sources/staged-update-owned/denied-trace"
    before = inventory(root)
    injected = ("    denied.add(str(stage.parent / 'outside-denied'))\n"
                if exit_code == 0 else "")
    worker = module._AUTHORITY_WORKER.replace(
        "    _authority_worker(stage)\n    code = 0",
        f"    _authority_worker(stage)\n{injected}    code = {exit_code}",
    )
    monkeypatch.setattr(module, "_AUTHORITY_WORKER", worker)
    reason = "denied paths" if exit_code == 0 else "worker exited after a successful report"
    with pytest.raises(RuntimeError, match="Copied offline authority"):
        run_staged_update(cfg, project_root=root, stage_dir=stage,
                          mfm_raw=raw, downloads_catalogue=catalogue)
    assert_outside_stage_unchanged(root, stage, before)
    status = json.loads((stage / "run-status.json").read_text(encoding="utf-8"))
    assert status["status"] == "failed_incomplete"
    assert status["worker_exit_code"] == exit_code
    assert reason in status["failure_reason"]
    pipeline = json.loads((stage / "pipeline-result.json").read_bytes())
    assert not pipeline["ok"] and not pipeline["promotable"]
    assert pipeline["failure_reason"] == status["failure_reason"]
    verify_outputs(stage)


@pytest.mark.parametrize("failure", ["raw", "cache", "parse", "restore", "freshness"])
def test_actual_failures_preserve_sources_and_retained_evidence(inputs, failure):
    root, cfg, raw, catalogue = inputs
    stage = root / "db_sources/staged-update-owned/full"
    if failure == "raw":
        (raw / "space-marines.html").write_text("tampered")
    elif failure == "cache":
        data = json.loads(cfg.mfm_json.read_text(encoding="utf-8"))
        data["source_snapshot"]["pages"]["space-marines"]["rows"][0]["cost"] = 999
        write(cfg.mfm_json, data)
    elif failure == "parse":
        (cfg.csv_dir / "Datasheets_models_cost.csv").write_text("datasheet_id|cost|\nnew|bad-price|\n")
    elif failure == "restore":
        data = json.loads(cfg.source_reconcile_manifest.read_text(encoding="utf-8"))
        data["patches"][0]["from"]["version"] = "wrong-prior-value"
        write(cfg.source_reconcile_manifest, data)
    else:
        write(catalogue, {"documents": []})
    before = inventory(root)
    with pytest.raises(RuntimeError, match="Copied offline authority"):
        run(inputs)
    assert_outside_stage_unchanged(root, stage, before)
    status = json.loads((stage / "run-status.json").read_text(encoding="utf-8"))
    assert status["status"] == "failed_incomplete" and status["original_inputs_preserved"]
    if failure == "restore":
        progress = json.loads((stage / "pipeline-progress.json").read_text(encoding="utf-8"))
        assert progress["aborted_at"] == "stage_source_reconcile"
        assert not any(r["name"] == "mfm_apply" for r in progress["stages"])
    verify_outputs(stage)


@pytest.mark.parametrize("interruption", [False, True])
def test_finalization_or_parent_interruption_reaps_and_preserves(inputs, monkeypatch, interruption):
    import db_compile.staged_update as module
    root, cfg, raw, catalogue = inputs
    stage = root / "db_sources/staged-update-owned/full"
    before = inventory(root)
    processes = []
    if interruption:
        wait = module.subprocess.Popen.wait
        def interrupt(process, *args, **kwargs):
            if not processes:
                processes.append(process)
                raise KeyboardInterrupt()
            return wait(process, *args, **kwargs)
        monkeypatch.setattr(module.subprocess.Popen, "wait", interrupt)
    else:
        original = module._write_json
        def reject(path, payload):
            if payload.get("status") == "complete_pending_review":
                raise OSError("report failed")
            return original(path, payload)
        monkeypatch.setattr(module, "_write_json", reject)
    with pytest.raises(KeyboardInterrupt if interruption else OSError):
        run(inputs)
    assert not processes or processes[0].poll() is not None
    assert_outside_stage_unchanged(root, stage, before)
    assert json.loads((stage / "run-status.json").read_text(encoding="utf-8"))["status"] == "failed_incomplete"
    verify_outputs(stage)
