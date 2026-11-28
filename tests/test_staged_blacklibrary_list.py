"""Real snapshot-parser and offline update-stage controls for one list capture."""
import copy
import hashlib
import json
import sqlite3
from contextlib import closing

import pytest
import requests

from db_compile.staged_update import prepare_blacklibrary_list
from scripts.fetch_blacklibrary_snapshot import BASE_URL, LIST_PATH, SourceError


def inventory(root):
    return {p.relative_to(root).as_posix(): hashlib.sha256(p.read_bytes()).hexdigest()
            for p in root.rglob("*") if p.is_file()}


def row(identity):
    return {"id": identity, "gameId": 2, "topName": "Space Marines",
            "unitName": f"审核名 {identity}", "unitEnglishName": f"Unit {identity}",
            "unitDetail": "", "userId": "private-account-value"}


class Response:
    def __init__(self, data):
        self.data = data

    def raise_for_status(self):
        pass

    def json(self):
        return copy.deepcopy(self.data)


class ListHTTP:
    """Independent HTTP pages: no production endpoints or parser replacements."""
    def __init__(self, failure=None):
        self.calls = []
        self.failure = failure
        self.rows = [row(i) for i in range(1, 52)]

    def post(self, url, json, timeout):
        assert url == BASE_URL + LIST_PATH
        assert json["gameId"] == 2 and json["pageSize"] == 50 and timeout == 25
        page = json["pageNum"]
        self.calls.append(page)
        if page == 2 and self.failure == "fetch":
            raise requests.ConnectionError("credential-bearing-private-error")
        if page == 2 and self.failure == "interrupt":
            raise KeyboardInterrupt("credential-bearing-private-error")
        records = self.rows[(page - 1) * 50:page * 50]
        if page == 2 and self.failure == "duplicate":
            records = [self.rows[0]]
        return Response({"code": "200", "data": records, "totalCount": 51,
                         "currentPageNo": page, "pageLength": 2,
                         "authorization": "private-envelope-token"})


@pytest.fixture
def active(tmp_path):
    root = tmp_path / "active"
    cache = root / "db_sources/blacklibrary"
    cache.mkdir(parents=True)
    (cache / "units.json").write_text(json.dumps([row(1)]), encoding="utf-8")
    (cache / "details.json").write_text(json.dumps([{
        "id": 1, "name_en": "Unit 1", "name_zh": "Retained detail name",
        "faction_zh": "Space Marines", "score": 100,
        "detail": {"能力": [{"name": "Retained dated ability", "text": "Source body"}]},
    }]), encoding="utf-8")
    for name in ("db/current.sqlite", "wiki/live.md", "db_sources/mfm/cache.json",
                 "db_sources/downloads/manifest.json", "local_vector_store/asset"):
        target = root / name
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(b"production must remain exact")
    return root


def prepare(active, name="trial", **kwargs):
    return prepare_blacklibrary_list(
        project_root=active, stage_dir=active / "db_sources/staged-update-owned" / name,
        retained_units=active / "db_sources/blacklibrary/units.json",
        retained_details=active / "db_sources/blacklibrary/details.json", **kwargs)


def verify(stage):
    manifest = json.loads((stage / "output-manifest.json").read_text(encoding="utf-8"))
    actual = inventory(stage)
    del actual["output-manifest.json"]
    assert {r["path"]: r["sha256"] for r in manifest["files"]} == actual
    assert manifest["file_count"] == len(actual)
    assert manifest["total_bytes"] == sum((stage / p).stat().st_size for p in actual)


def test_single_capture_supplies_both_real_offline_consumers_without_second_fetch(active, monkeypatch):
    from db_compile.build import build_database
    from db_compile.update import UpdateConfig, stage_aliases_blackforum, stage_zh_details
    import db_compile.blacklibrary as blacklibrary

    before = inventory(active)
    http = ListHTTP()
    stage = prepare(active, offline=False, session=http)
    assert http.calls == [1, 2] and not http.trust_env
    units_path = stage / "trial/db_sources/blacklibrary/units.json"
    units = json.loads(units_path.read_text(encoding="utf-8"))
    assert len(units) == 51 and all("userId" not in unit for unit in units)
    captured = "".join(p.read_text(encoding="utf-8") for p in (stage / "captures").rglob("*.json"))
    assert "private-account-value" not in captured and "private-envelope-token" not in captured
    assert "Unit 51" in captured
    result = json.loads((stage / "blacklibrary-list-result.json").read_text(encoding="utf-8"))
    assert result["records"] == 51 and result["pending_review"] and not result["publication"]
    assert result["cache"]["sha256"] == hashlib.sha256(units_path.read_bytes()).hexdigest()
    assert (stage / "trial/db_sources/blacklibrary/details.json").read_bytes() == (
        active / "db_sources/blacklibrary/details.json").read_bytes()
    assert {p: inventory(active)[p] for p in before} == before
    verify(stage)

    # Parent controls demonstrate why simply retaining the live-stage dispatch
    # is insufficient: both existing stages independently request the list.
    csv = active.parent / "consumer-fixture"
    csv.mkdir()
    (csv / "Factions.csv").write_text("id|name|link|\nSM|Space Marines||\n")
    (csv / "Datasheets.csv").write_text("id|name|faction_id|\none|Unit 1|SM|\n")
    terms = csv / "terms.json"
    terms.write_text('{"pairs": []}')
    db = csv / "consumer.sqlite"
    build_database(csv, db, terms)
    calls = []
    def parent_fetch():
        calls.append(True)
        return copy.deepcopy(units)
    monkeypatch.setattr(blacklibrary, "fetch_unit_list", parent_fetch)
    cfg = UpdateConfig(db=db, blacklibrary_cache=csv / "parent-units.json",
                       blacklibrary_details=stage / "trial/db_sources/blacklibrary/details.json")
    assert stage_aliases_blackforum(cfg).ok and stage_zh_details(cfg).ok
    assert len(calls) == 2

    def forbidden():
        raise AssertionError("Prepared offline consumers must never fetch again")
    monkeypatch.setattr(blacklibrary, "fetch_unit_list", forbidden)
    cfg.offline = True
    cfg.blacklibrary_cache = units_path
    assert stage_aliases_blackforum(cfg).ok and stage_zh_details(cfg).ok
    assert http.calls == [1, 2]
    with closing(sqlite3.connect(db)) as conn:
        assert conn.execute("SELECT canonical_id, name_zh FROM unit_zh_detail").fetchall() == [
            ("one", "Retained detail name")]
        assert conn.execute("SELECT canonical_id FROM aliases WHERE alias=?",
                            ("审核名 1",)).fetchone() == ("one",)
    assert {p: inventory(active)[p] for p in before} == before
    verify(stage)


def test_offline_retains_list_without_constructing_session(active, monkeypatch):
    monkeypatch.setattr(requests, "Session", lambda: pytest.fail("offline attempted HTTP"))
    before = inventory(active)
    stage = prepare(active)
    assert not (stage / "captures").exists()
    result = json.loads((stage / "blacklibrary-list-result.json").read_text(encoding="utf-8"))
    assert result["source"] == "retained_sanitized_input_not_refetched"
    assert result["records"] == 1
    status = json.loads((stage / "run-status.json").read_text(encoding="utf-8"))
    assert not status["list_capture_run"] and not status["pipeline_run"] and not status["details_refetched"]
    assert "private-account-value" not in (stage / "trial/db_sources/blacklibrary/units.json").read_text(
        encoding="utf-8")
    assert {p: inventory(active)[p] for p in before} == before
    verify(stage)


@pytest.mark.parametrize("failure", ["fetch", "duplicate", "interrupt"])
def test_failed_new_capture_never_falls_back_to_retained_success(active, failure):
    before = inventory(active)
    http = ListHTTP(failure)
    error = KeyboardInterrupt if failure == "interrupt" else SourceError
    with pytest.raises(error):
        prepare(active, offline=False, session=http)
    assert http.calls == [1, 2]
    stage = active / "db_sources/staged-update-owned/trial"
    status = json.loads((stage / "run-status.json").read_text(encoding="utf-8"))
    assert status["status"] == "failed_incomplete"
    assert not (stage / "blacklibrary-list-result.json").exists()
    assert (stage / "captures/blacklibrary-list/raw/unit-list/page-001.json").exists()
    assert not (stage / "captures/blacklibrary-list/units.json").exists()
    assert "credential-bearing-private-error" not in "".join(
        p.read_text(encoding="utf-8") for p in (stage / "captures").rglob("*.json"))
    assert {p: inventory(active)[p] for p in before} == before
    verify(stage)


def test_successful_capture_cannot_be_repeated_or_overwritten(active):
    http = ListHTTP()
    stage = prepare(active, offline=False, session=http)
    before = inventory(stage)
    with pytest.raises(FileExistsError):
        prepare(active, offline=False, session=http)
    assert http.calls == [1, 2] and inventory(stage) == before


def test_report_failure_preserves_active_and_marks_capture_incomplete(active, monkeypatch):
    import db_compile.staged_update as module

    before = inventory(active)
    real_write = module._write_json
    def fail_report(path, payload):
        if path.name == "blacklibrary-list-result.json":
            raise OSError("private-report-error")
        return real_write(path, payload)
    monkeypatch.setattr(module, "_write_json", fail_report)
    with pytest.raises(OSError, match="private-report-error"):
        prepare(active, offline=False, session=ListHTTP())
    stage = active / "db_sources/staged-update-owned/trial"
    assert json.loads((stage / "run-status.json").read_text(encoding="utf-8"))["status"] == "failed_incomplete"
    assert (stage / "captures/blacklibrary-list/units.json").is_file()
    assert {p: inventory(active)[p] for p in before} == before
    verify(stage)


def test_retained_detail_drift_during_capture_is_visible(active):
    details = active / "db_sources/blacklibrary/details.json"
    class DriftingHTTP(ListHTTP):
        def post(self, *args, **kwargs):
            response = super().post(*args, **kwargs)
            if self.calls == [1, 2]:
                details.write_text("external source drift", encoding="utf-8")
            return response
    with pytest.raises(ValueError, match="baseline drift"):
        prepare(active, offline=False, session=DriftingHTTP())
    stage = active / "db_sources/staged-update-owned/trial"
    assert json.loads((stage / "run-status.json").read_text(encoding="utf-8"))["status"] == "failed_incomplete"
    assert json.loads((stage / "baseline/db_sources/blacklibrary/details.json").read_text(
        encoding="utf-8"))[0]["name_en"] == "Unit 1"
    verify(stage)
