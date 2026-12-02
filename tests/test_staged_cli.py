"""Real CLI dispatch and private captures on miniature SQLite."""
import hashlib
import json
import os
from pathlib import Path
import sqlite3
import subprocess
import sys
import time
from contextlib import closing

import pytest

from db_compile.staged_update import run_staged_update
from tests.test_staged_authority_pipeline import inputs, write
from tests.test_staged_build_trial import source, inventory, verify_outputs, assert_outside_stage_unchanged


CODE = Path(__file__).resolve().parents[1]


def arguments(inputs, stage, offline=True):
    root, cfg, raw, catalogue = inputs
    args = ["--project-root", str(root), "--stage-dir", str(stage)]
    for name in ("db", "csv_dir", "terms", "bsdata", "refined", "mfm_json", "fp_errata",
                 "fp_rules", "source_reconcile_manifest", "official_zh_map", "dsl_payloads",
                 "blacklibrary_cache", "blacklibrary_details", "manifest"):
        args.extend(["--" + name.replace("_", "-"), str(getattr(cfg, name))])
    if offline:
        args.extend(["--offline", "--mfm-raw", str(raw), "--downloads-catalogue", str(catalogue)])
    return args


def cli(root, args):
    env = dict(os.environ, PYTHONPATH=str(CODE), PYTHONDONTWRITEBYTECODE="1")
    return subprocess.run([sys.executable, "-B", "-X", "utf8", "-m", "db_compile", "update", *args],
                          cwd=root, env=env, capture_output=True, text=True, encoding="utf-8", timeout=90)


@pytest.mark.parametrize("failed", [False, True])
def test_actual_offline_cli_exit_and_copied_trial(inputs, failed):
    root, cfg, raw, catalogue = inputs
    if failed:
        write(catalogue, {"documents": []})
    before = inventory(root)
    stage = root / "db_sources/staged-update-owned/cli"
    result = cli(root, ["--stage-only", *arguments(inputs, stage)])
    assert result.returncode == int(failed), result.stdout + result.stderr
    assert_outside_stage_unchanged(root, stage, before)
    status = json.loads((stage / "run-status.json").read_text(encoding="utf-8"))
    assert status["status"] == ("failed_incomplete" if failed else "complete_pending_review")
    assert status["original_inputs_preserved"] and not status["publication"]
    verify_outputs(stage)


def test_stage_warnings_are_persisted_and_printed(inputs):
    root, *_ = inputs
    stage = root / "db_sources/staged-update-owned/warning"
    result = cli(root, ["--stage-only", *arguments(inputs, stage)])
    assert result.returncode == 0, result.stdout + result.stderr
    status = json.loads((stage / "run-status.json").read_text(encoding="utf-8"))
    warnings = status["warnings"]
    assert any(row["stage"] == "mfm_check" and "可比条数异常低" in row["warning"]
               for row in warnings)
    assert "可比条数异常低" in result.stdout


@pytest.mark.parametrize("args", [
    ["--stage-dir", "ignored"], ["--stage-only", "--offline"],
    ["--stage-only", "--mfm-raw", "ignored"], ["--stage-only", "--no-fetch-mfm"],
    ["--stage-only", "--no-check-downloads"],
])
def test_invalid_stage_options_cannot_fall_through_to_live(inputs, args):
    root, *_ = inputs
    before = inventory(root)
    result = cli(root, args)
    assert result.returncode == 2
    assert inventory(root) == before


@pytest.mark.parametrize("flag", ["--source-reconcile-bootstrap-manifest", "--historical-mfm-snapshot"])
def test_direct_update_rejects_private_authority_inputs(inputs, tmp_path, flag):
    root, *_ = inputs
    path = tmp_path / "authority-input"
    path.write_text("{}", encoding="utf-8")
    before = inventory(root)
    args = arguments(inputs, root / "unused", offline=False)[4:]
    result = cli(root, ["--offline", *args, flag, str(path)])
    assert result.returncode == 2
    assert "Stage paths require --stage-only" in result.stderr
    assert inventory(root) == before


@pytest.mark.parametrize("flag", ["--candidate-mfm-json", "--candidate-blacklibrary-cache"])
@pytest.mark.parametrize("mode", [[], ["--stage-only"]])
def test_candidate_cache_flags_require_offline_stage(inputs, flag, mode):
    root, cfg, *_ = inputs
    before = inventory(root)
    result = cli(root, [*mode, flag, str(cfg.mfm_json)])
    assert result.returncode == 2
    assert "Candidate caches require --stage-only --offline" in result.stderr
    assert inventory(root) == before


@pytest.mark.parametrize("mismatch", [False, True])
def test_cli_retained_bundle_rebind_and_prior_guard(inputs, tmp_path, mismatch):
    import hashlib
    import shutil

    from db_compile import retained_metadata as rm
    from tests.test_authority_rebuild import prior_plan

    root, cfg, _, _ = inputs
    original = tmp_path / "other-checkout.sqlite"
    shutil.copy2(cfg.db, original)
    bundle = rm.freeze_retained_metadata(prior_plan(original))
    original.unlink()
    if mismatch:
        bundle["plan"]["prior_sha256"] = "a" * 64
    bundle_path = tmp_path / "retained-bundle.json"
    bundle_path.write_bytes(rm.bundle_bytes(bundle))
    stage = root / "db_sources/staged-update-owned/bundle"
    before = inventory(root)
    result = cli(root, ["--stage-only", *arguments(inputs, stage), "--retained-bundle", str(bundle_path)])
    assert result.returncode == int(mismatch), result.stdout + result.stderr
    pipeline = json.loads((stage / "pipeline-result.json").read_bytes())
    assert pipeline["promotable"] is not mismatch
    if mismatch:
        assert "Retained authority bundle" in pipeline["failure_reason"]
        assert (stage / "trial/db/wh40k.sqlite").read_bytes() == cfg.db.read_bytes()
    else:
        bundle["plan"]["prior_path"] = str(stage / "baseline/db/wh40k.sqlite")
        assert pipeline["retained_bundle_sha256"] == hashlib.sha256(rm.bundle_bytes(bundle)).hexdigest()
    assert_outside_stage_unchanged(root, stage, before)
    verify_outputs(stage)


def test_direct_cli_still_dispatches_existing_update_offline(inputs):
    root, cfg, _, _ = inputs
    before = cfg.db.read_bytes()
    update_args = arguments(inputs, root / "unused", offline=False)[4:]
    # Exercise the original update path on disposable inputs, with no network.
    result = cli(root, ["--offline", *update_args])
    assert result.returncode == 0, result.stdout + result.stderr
    assert cfg.db.read_bytes() != before
    with closing(sqlite3.connect(cfg.db)) as conn:
        assert conn.execute("SELECT id FROM units").fetchall() == [("new",)]


def fake_capture(inputs, monkeypatch, failure=None, escape=None):
    """Supply rendered HTML and HTTP responses to the real audited capture."""
    from db_compile import downloads, staged_update as module
    _, cfg, raw, _ = inputs
    html = (raw / "space-marines.html").read_text(encoding="utf-8")
    html = html.replace("190 pts", "195 pts")
    catalogue_html = '<a href="https://assets.warhammer-community.com/new.pdf"><span>Core rules</span></a>'
    if failure == "mfm-parse":
        html = html.replace("190 pts", "bad pts").replace("195 pts", "bad pts")
    if failure == "downloads-empty":
        catalogue_html = "<html>No PDF links</html>"
    if failure == "downloads-duplicate":
        catalogue_html += '<a href="https://assets.warhammer-community.com/other.pdf">Core rules</a>'
    if failure == "downloads-host":
        catalogue_html = '<a href="https://example.org/new.pdf">Core rules</a>'

    def render(slug):
        assert slug == "warhammer-40000"
        return catalogue_html.encode("utf-8")

    monkeypatch.setattr(downloads, "render_category_html", render)
    payload = {
        "mfm": html, "failure": failure,
        "unit": {"id": 1, "gameId": 2, "topName": "Space Marines",
                 "unitName": "新镜像单位", "unitEnglishName": "New mirror unit",
                 "userId": "must-be-sanitized", "token": "must-be-sanitized"},
    }
    bootstrap = f'''
import urllib.request, requests
fixture = json.loads({json.dumps(json.dumps(payload, ensure_ascii=False))})
class HTTP:
    status = 200
    def __init__(self, url, data): self.url, self.data = url, data
    def __enter__(self): return self
    def __exit__(self, *args): pass
    def read(self): return self.data.encode('utf-8')
    def geturl(self): return self.url
def urlopen(request, timeout):
    url = request.full_url
    failure = fixture['failure']
    if url == 'https://mfm.warhammer-community.com/en':
        return HTTP(url, '<a href="/en/space-marines">Space Marines</a>')
    if url == 'https://mfm.warhammer-community.com/en/space-marines':
        if failure == 'mfm-fetch': raise ValueError('private-http-error')
        return HTTP(url, fixture['mfm'])
    raise AssertionError('Unexpected HTTP request')
class Response:
    def raise_for_status(self): pass
    def json(self):
        return {{'code': '200', 'data': [fixture['unit']], 'totalCount': 1,
                 'currentPageNo': 1, 'pageLength': 1, 'authorization': 'must-be-sanitized'}}
class Session:
    calls = 0
    def __enter__(self): return self
    def __exit__(self, *args): pass
    def post(self, url, json, timeout):
        Session.calls += 1
        assert Session.calls == 1
        assert url == 'https://blackforum.czmakj.com/app/manager/forum/unit/list'
        assert json['pageNum'] == 1 and json['pageSize'] == 50
        (stage / 'fixture-list-call.txt').write_text('one list request', encoding='utf-8')
        if fixture['failure'] == 'interrupt': raise KeyboardInterrupt()
        if fixture['failure'] == 'list-fetch': raise requests.ConnectionError('private-http-error')
        response = Response()
        if fixture['failure'] == 'list-parse': response.json = lambda: {{'code': '500'}}
        return response
urllib.request.urlopen = urlopen
requests.Session = Session
'''
    operations = {
        "read": f"Path({str(cfg.db)!r}).read_bytes()",
        "write": f"Path({str(cfg.db)!r}).write_bytes(b'bad')",
        "process": "__import__('subprocess').Popen([sys.executable, '-c', 'pass']).wait()",
        "bind": "__import__('socket').socket().bind(('127.0.0.1', 0))",
    }
    operation = f"    {operations[escape]}\n" if escape else ""
    if failure == "downloads-drift":
        operation = (
            "    html = stage / 'captures/downloads/category.html'\n"
            "    html.write_bytes(html.read_bytes() + b'<!-- changed -->')\n"
        )
    # Bootstrap is after the audit hook; malicious fixture paths remain denied.
    worker = module._CAPTURE_WORKER.replace("code = 1\ntry:", bootstrap + "\ncode = 1\ntry:")
    worker = worker.replace("    _capture_sources(stage)", operation + "    _capture_sources(stage)")
    monkeypatch.setattr(module, "_CAPTURE_WORKER", worker)


def test_fresh_cli_runs_real_private_capture_then_full_offline_pipeline(inputs, monkeypatch):
    from db_compile.__main__ import main
    root, cfg, raw, catalogue = inputs
    stage = root / "db_sources/staged-update-owned/fresh-cli"
    before = inventory(root)
    fake_capture(inputs, monkeypatch)
    monkeypatch.setattr(sys, "argv", ["db_compile", "update", "--stage-only",
                                     *arguments(inputs, stage, offline=False)])
    with pytest.raises(SystemExit) as result:
        main()
    assert result.value.code == 0
    assert_outside_stage_unchanged(root, stage, before)
    with closing(sqlite3.connect(stage / "trial/db/wh40k.sqlite")) as conn:
        points = json.loads(conn.execute("SELECT points_json FROM units").fetchone()[0])
        assert points["points"] == 195
        assert conn.execute("SELECT count(*) FROM official_mfm_points").fetchone()[0] == 3
        assert conn.execute("SELECT count(*) FROM unit_zh_detail").fetchone()[0] == 1
    captured = json.loads((stage / "capture-result.json").read_text(encoding="utf-8"))
    assert captured["new_capture"] and not captured["fallback_used"]
    assert not captured["details_refetched"] and not captured["bsdata_pulled"]
    rendered = stage / "captures/downloads/category.html"
    raw_html = rendered.read_bytes()
    assert captured["downloads"]["records"] == 1
    assert captured["downloads"]["raw"] == {
        "bytes": len(raw_html), "sha256": hashlib.sha256(raw_html).hexdigest()}
    assert (stage / "fixture-list-call.txt").read_text() == "one list request"
    cache = (stage / "trial/db_sources/blacklibrary/units.json").read_text(encoding="utf-8")
    assert "must-be-sanitized" not in cache
    trace = json.loads((stage / "capture-access-trace.json").read_text(encoding="utf-8"))
    assert all(stage in Path(p).parents for p in trace["reads"] + trace["writes"])
    assert not trace["denied_paths"]
    assert str(rendered) in trace["reads"] and str(rendered) not in trace["writes"]
    assert all(stage / "trial" in Path(p).parents for p in trace["project_modules"].values())
    freshness = json.loads((stage / "freshness-review.json").read_text(encoding="utf-8"))
    assert freshness["new_capture"] and not freshness["body_certification"]
    assert freshness["diff"]["changed"] == [["Core rules", "old.pdf", "new.pdf"]]
    assert json.loads((stage / "mfm-binding.json").read_text())["new_capture"]
    verify_outputs(stage)


@pytest.mark.parametrize("failure", ["mfm-fetch", "mfm-parse", "list-fetch", "list-parse",
                                     "downloads-empty", "downloads-duplicate", "downloads-host",
                                     "downloads-drift", "interrupt"])
def test_required_fresh_capture_failure_never_reuses_cache_as_success(inputs, monkeypatch, failure):
    root, cfg, raw, catalogue = inputs
    cfg.offline = False
    before = inventory(root)
    fake_capture(inputs, monkeypatch, failure=failure)
    stage = root / "db_sources/staged-update-owned/fresh-failed"
    with pytest.raises(RuntimeError, match="Private source capture failed"):
        run_staged_update(cfg, project_root=root, stage_dir=stage)
    assert_outside_stage_unchanged(root, stage, before)
    status = json.loads((stage / "run-status.json").read_text(encoding="utf-8"))
    assert status["status"] == "failed_incomplete" and status["original_inputs_preserved"]
    assert not status["pipeline_run"] and not status["publication"]
    assert not (stage / "pipeline-result.json").exists()
    assert (stage / "trial/db/wh40k.sqlite").read_bytes() == cfg.db.read_bytes()
    if failure.startswith("downloads-"):
        trace = json.loads((stage / "capture-access-trace.json").read_bytes())
        assert str(stage / "captures/downloads/category.html") in trace["reads"]
        assert (stage / "capture-worker.log").read_text().strip() == "ValueError"
    verify_outputs(stage)


def test_parent_render_failure_aborts_before_capture_worker(inputs, monkeypatch, capsys):
    from db_compile import downloads
    from db_compile.__main__ import main

    root, *_ = inputs
    before = inventory(root)
    stage = root / "db_sources/staged-update-owned/render-failed"

    def fail_render(slug):
        raise RuntimeError("private-browser-error")

    monkeypatch.setattr(downloads, "render_category_html", fail_render)
    monkeypatch.setattr(sys, "argv", ["db_compile", "update", "--stage-only",
                                     *arguments(inputs, stage, offline=False)])
    with pytest.raises(SystemExit) as result:
        main()
    assert result.value.code == 1
    assert "CatalogueRenderError" in capsys.readouterr().out
    assert_outside_stage_unchanged(root, stage, before)
    status = json.loads((stage / "run-status.json").read_bytes())
    assert status["status"] == "failed_incomplete" and status["original_inputs_preserved"]
    assert "Official downloads catalogue render failed" in status["failure_reason"]
    assert "private-browser-error" not in status["failure_reason"]
    assert not status["publication"] and not status["pipeline_run"]
    assert "capture_exit_code" not in status
    assert not (stage / "capture-worker.py").exists()
    assert not (stage / "pipeline-result.json").exists()
    verify_outputs(stage)


@pytest.mark.parametrize("escape", ["read", "write", "process", "bind"])
def test_capture_child_enforces_path_process_and_bind_audit(inputs, monkeypatch, escape):
    root, cfg, *_ = inputs
    cfg.offline = False
    before = inventory(root)
    fake_capture(inputs, monkeypatch, escape=escape)
    stage = root / "db_sources/staged-update-owned/capture-escape"
    with pytest.raises(RuntimeError, match="Private source capture failed"):
        run_staged_update(cfg, project_root=root, stage_dir=stage)
    assert_outside_stage_unchanged(root, stage, before)
    verify_outputs(stage)


@pytest.mark.parametrize("interruption", [False, True])
def test_fresh_finalization_or_parent_interruption_preserves_and_reaps(inputs, monkeypatch, interruption):
    from db_compile import staged_update as module
    root, cfg, *_ = inputs
    cfg.offline = False
    before = inventory(root)
    fake_capture(inputs, monkeypatch)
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
    stage = root / "db_sources/staged-update-owned/fresh-lifecycle"
    with pytest.raises(KeyboardInterrupt if interruption else OSError):
        run_staged_update(cfg, project_root=root, stage_dir=stage)
    assert not processes or processes[0].poll() is not None
    assert_outside_stage_unchanged(root, stage, before)
    assert json.loads((stage / "run-status.json").read_text(encoding="utf-8"))["status"] == "failed_incomplete"
    verify_outputs(stage)


def test_native_parent_kill_remains_failed_incomplete_without_finally(inputs):
    root, cfg, *_ = inputs
    before = inventory(root)
    stage = root / "db_sources/staged-update-owned/killed-cli"
    # Pause after actual input pinning, before starting any worker. The real
    # native process kill cannot be caught by the parent and runs no finally.
    bootstrap = '''
import sys, time
from pathlib import Path
from db_compile import staged_update as module
from db_compile.__main__ import main
original = module._write_json
def pause(path, payload):
    original(path, payload)
    if payload.get('phase') == 'running_offline_authority_trial':
        (path.parent / 'parent-paused.txt').write_text('before worker')
        time.sleep(90)
module._write_json = pause
sys.argv = ['db_compile', 'update', '--stage-only', *sys.argv[1:]]
main()
'''
    env = dict(os.environ, PYTHONPATH=str(CODE), PYTHONDONTWRITEBYTECODE="1")
    process = subprocess.Popen([sys.executable, "-B", "-X", "utf8", "-c", bootstrap,
                                *arguments(inputs, stage)], cwd=root, env=env,
                               stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    try:
        deadline = time.monotonic() + 60
        while not (stage / "parent-paused.txt").exists() and time.monotonic() < deadline:
            assert process.poll() is None
            time.sleep(0.05)
        assert (stage / "parent-paused.txt").exists()
        process.kill()
        process.wait(timeout=20)
    finally:
        if process.poll() is None:
            process.kill()
            process.wait(timeout=20)
    assert process.returncode != 0
    assert_outside_stage_unchanged(root, stage, before)
    status = json.loads((stage / "run-status.json").read_text(encoding="utf-8"))
    assert status["status"] == "failed_incomplete" and not status["output_manifest_complete"]
    assert not (stage / "authority-worker.py").exists()
    inputs = json.loads((stage / "input-manifest.json").read_text(encoding="utf-8"))
    expected = {r["path"] for r in inputs["files"]}
    assert {p.relative_to(stage / "baseline").as_posix()
            for p in (stage / "baseline").rglob("*") if p.is_file()} == expected
    for row in inputs["files"]:
        assert (stage / "baseline" / row["path"]).read_bytes() == Path(row["source"]).read_bytes()


@pytest.fixture
def bound_cache_inputs(inputs):
    import shutil

    root, cfg, _, _ = inputs
    candidate_mfm = cfg.mfm_json
    candidate_list = cfg.blacklibrary_cache
    for field, relative in (
        ("db", "db/wh40k.sqlite"),
        ("mfm_json", "db_sources/mfm/mfm_points.json"),
        ("blacklibrary_cache", "db_sources/blacklibrary/units.json"),
    ):
        active = root / relative
        active.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(getattr(cfg, field), active)
        setattr(cfg, field, active)
    shutil.copyfile(candidate_list.with_name("aliases_history.json"),
                    cfg.blacklibrary_cache.with_name("aliases_history.json"))
    active_units = json.loads(cfg.blacklibrary_cache.read_bytes())
    active_units[0]["unitName"] = "原有镜像单位"
    write(cfg.blacklibrary_cache, active_units)
    cfg.mfm_json.write_bytes(cfg.mfm_json.read_bytes() + b"\n")
    flags = ["--candidate-mfm-json", str(candidate_mfm),
             "--candidate-blacklibrary-cache", str(candidate_list)]
    return inputs, flags


def verify_cli(root, stage):
    digest = hashlib.sha256((stage / "output-manifest.json").read_bytes()).hexdigest()
    env = dict(os.environ, PYTHONPATH=str(CODE), PYTHONDONTWRITEBYTECODE="1")
    return subprocess.run(
        [sys.executable, "-B", "-X", "utf8", "-m", "db_compile", "verify-staged-update",
         "--project-root", str(root), "--stage-dir", str(stage),
         "--approved-manifest-sha256", digest],
        cwd=root, env=env, capture_output=True, text=True, encoding="utf-8", timeout=90)


def test_bound_candidates_keep_live_baseline_and_pass_promotion(bound_cache_inputs):
    stage_inputs, flags = bound_cache_inputs
    root, cfg, *_ = stage_inputs
    stage = root / "db_sources/staged-update-owned/bound"
    before = inventory(root)
    result = cli(root, ["--stage-only", *arguments(stage_inputs, stage), *flags])
    assert result.returncode == 0, result.stdout + result.stderr
    assert_outside_stage_unchanged(root, stage, before)
    manifest = json.loads((stage / "input-manifest.json").read_bytes())
    rows = {row["path"]: row for row in manifest["files"]}
    for active, candidate in ((cfg.mfm_json, Path(flags[1])),
                              (cfg.blacklibrary_cache, Path(flags[3]))):
        relative = active.relative_to(root).as_posix()
        retained = f"authority-inputs/candidate-caches/{relative}"
        assert rows[relative]["source"] == str(active)
        assert rows[relative]["sha256"] == hashlib.sha256(active.read_bytes()).hexdigest()
        assert rows[retained]["source"] == str(candidate)
        assert rows[retained]["sha256"] == hashlib.sha256(candidate.read_bytes()).hexdigest()
        assert (stage / "baseline" / relative).read_bytes() == active.read_bytes()
        assert (stage / "baseline" / retained).read_bytes() == candidate.read_bytes()
    assert (stage / "trial/db_sources/mfm/mfm_points.json").read_bytes() == Path(flags[1]).read_bytes()
    trial_list = json.loads((stage / "trial/db_sources/blacklibrary/units.json").read_bytes())
    assert trial_list[0]["unitName"] == "新镜像单位"
    assert "userId" not in trial_list[0]
    with closing(sqlite3.connect(stage / "trial/db/wh40k.sqlite")) as conn:
        chinese_aliases = conn.execute("SELECT alias FROM aliases WHERE canonical_id='new'").fetchall()
        assert ("新镜像单位",) in chinese_aliases and ("原有镜像单位",) not in chinese_aliases
    before_verify = inventory(root)
    result = verify_cli(root, stage)
    assert result.returncode == 0, result.stdout + result.stderr
    assert inventory(root) == before_verify
    added = stage_inputs[2] / "added.html"
    added.write_bytes(b"unexpected input after staging")
    result = verify_cli(root, stage)
    assert result.returncode == 1
    assert "Input file inventory changed" in result.stderr


def test_promotion_rejects_legacy_unbound_override(bound_cache_inputs):
    from dataclasses import replace

    stage_inputs, flags = bound_cache_inputs
    root, cfg, raw, catalogue = stage_inputs
    overridden = (root, replace(cfg, mfm_json=Path(flags[1]),
                                blacklibrary_cache=Path(flags[3])), raw, catalogue)
    stage = root / "db_sources/staged-update-owned/unbound"
    result = cli(root, ["--stage-only", *arguments(overridden, stage)])
    assert result.returncode == 0, result.stdout + result.stderr
    result = verify_cli(root, stage)
    assert result.returncode == 1
    assert "Input manifest does not bind active destination: db_sources/mfm/mfm_points.json" in result.stderr


def test_promotion_rejects_active_baseline_drift(bound_cache_inputs):
    stage_inputs, flags = bound_cache_inputs
    root, cfg, *_ = stage_inputs
    stage = root / "db_sources/staged-update-owned/drift"
    result = cli(root, ["--stage-only", *arguments(stage_inputs, stage), *flags])
    assert result.returncode == 0, result.stdout + result.stderr
    assert verify_cli(root, stage).returncode == 0
    cfg.blacklibrary_cache.write_bytes(cfg.blacklibrary_cache.read_bytes() + b" ")
    result = verify_cli(root, stage)
    assert result.returncode == 1
    assert "Evidence or active asset changed:" in result.stderr
    assert str(cfg.blacklibrary_cache) in result.stderr


def test_pinning_rejects_candidate_edited_after_hash(bound_cache_inputs, monkeypatch):
    import shutil

    stage_inputs, flags = bound_cache_inputs
    root, cfg, raw, catalogue = stage_inputs
    stage = root / "db_sources/staged-update-owned/race"
    candidate = Path(flags[1])
    copyfile = shutil.copyfile

    def concurrent_edit(source, destination):
        if source == candidate and "baseline" in destination.parts:
            candidate.write_bytes(candidate.read_bytes() + b" ")
        return copyfile(source, destination)

    monkeypatch.setattr(shutil, "copyfile", concurrent_edit)
    with pytest.raises(ValueError, match="Input changed while copying"):
        run_staged_update(cfg, project_root=root, stage_dir=stage, mfm_raw=raw,
                          downloads_catalogue=catalogue, candidate_mfm_json=candidate)
    status = json.loads((stage / "run-status.json").read_bytes())
    assert status["status"] == "failed_incomplete" and not status["promotable"]
    assert not (stage / "authority-worker.py").exists()


def test_staging_rejects_candidate_changed_at_trial_handoff(bound_cache_inputs, monkeypatch):
    stage_inputs, flags = bound_cache_inputs
    root, cfg, raw, catalogue = stage_inputs
    stage = root / "db_sources/staged-update-owned/handoff"
    cached_copy = stage / "trial/authority-inputs/candidate-caches/db_sources/mfm/mfm_points.json"
    replace = Path.replace

    def edit_during_move(path, target):
        if path == cached_copy:
            path.write_bytes(path.read_bytes() + b" ")
        return replace(path, target)

    monkeypatch.setattr(Path, "replace", edit_during_move)
    with pytest.raises(ValueError, match="Candidate cache changed before the trial"):
        run_staged_update(cfg, project_root=root, stage_dir=stage, mfm_raw=raw,
                          downloads_catalogue=catalogue, candidate_mfm_json=Path(flags[1]))
    status = json.loads((stage / "run-status.json").read_bytes())
    assert status["status"] == "failed_incomplete" and not status["promotable"]
    assert not (stage / "authority-worker.py").exists()


def test_preflight_checks_the_status_bytes_it_parses(bound_cache_inputs, monkeypatch):
    from db_compile.staged_review import verify_staged_update

    stage_inputs, flags = bound_cache_inputs
    root, cfg, raw, catalogue = stage_inputs
    stage = root / "db_sources/staged-update-owned/preflight-handoff"
    run_staged_update(cfg, project_root=root, stage_dir=stage, mfm_raw=raw,
                      downloads_catalogue=catalogue, candidate_mfm_json=Path(flags[1]))
    digest = hashlib.sha256((stage / "output-manifest.json").read_bytes()).hexdigest()
    status = stage / "run-status.json"
    read_bytes = Path.read_bytes

    def edit_status_before_parse(path):
        if path == status:
            path.write_bytes(read_bytes(path) + b" ")
        return read_bytes(path)

    monkeypatch.setattr(Path, "read_bytes", edit_status_before_parse)
    with pytest.raises(ValueError, match="Evidence or active asset changed"):
        verify_staged_update(project_root=root, stage_dir=stage, approved_manifest_sha256=digest)
