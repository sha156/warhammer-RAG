"""Retained inventory integrity, using synthetic metadata without body certification."""
import copy
import hashlib
import json
import sqlite3
from contextlib import closing
from pathlib import Path

import pytest

from db_compile import retained_metadata as retained


def source(day="2026-09-14", digest="a"):
    return {"url": "https://example.invalid/rules.pdf", "sha256": digest * 64,
            "page": 1, "source_date": day}


def price_record(name="Test Source Only", captured="2026-10-03T19:00:56.192123+00:00"):
    evidence = [{"url": "https://example.invalid/points", "sha256": "c" * 64,
                 "kind": "web", "page": None, "source_date": None, "captured_at": captured}]
    return {"identity": {"unit_id": None, "name_en": name, "faction_id": "SM",
                         "faction_slug": "space-marines", "faction_keywords": []},
            "reviewed_on": "2026-10-04",
            "body": {"status": "source_only_price", "scope": [], "effective_date": None,
                     "sources": evidence, "retained_snapshot": None},
            "points": {"status": "current_published", "effective_date": None, "sources": evidence}}


def key(record):
    return json.dumps(["price", "space-marines", record["identity"]["name_en"].casefold()],
                      separators=(",", ":"))


@pytest.fixture
def prior(tmp_path):
    path = tmp_path / "prior.sqlite"
    with closing(sqlite3.connect(path)) as conn, conn:
        conn.executescript("""
            CREATE TABLE units(id TEXT PRIMARY KEY,name_en TEXT,faction_id TEXT);
            INSERT INTO units VALUES ('sentinel','Sentinel','AM');
            CREATE TABLE factions(id TEXT PRIMARY KEY);
            INSERT INTO factions VALUES ('SM');
            CREATE TABLE official_mfm_points(kind TEXT,faction_slug TEXT,unit_name TEXT,
                source_url TEXT,source_sha256 TEXT,fetched_at TEXT);
            CREATE TABLE official_unit_sources(unit_id TEXT PRIMARY KEY,sources_json TEXT NOT NULL);
            CREATE TABLE official_unit_source_revisions(unit_id TEXT NOT NULL,source_date TEXT NOT NULL,
                sources_json TEXT NOT NULL,PRIMARY KEY(unit_id,source_date));
            CREATE TABLE official_rule_revisions(unit_id TEXT PRIMARY KEY,source_date TEXT NOT NULL);
            CREATE TABLE source_coverage_registry(identity_key TEXT PRIMARY KEY,record_json TEXT NOT NULL);
            CREATE TABLE source_coverage_history(identity_key TEXT NOT NULL,record_sha256 TEXT NOT NULL,
                record_json TEXT NOT NULL,PRIMARY KEY(identity_key,record_sha256));
        """)
        for day, digest in (("2026-09-14", "a"), ("2026-09-30", "b")):
            # Deliberately preserve noncanonical JSON spacing and original order.
            raw = json.dumps([source(day, digest)], indent=2)
            conn.execute("INSERT INTO official_unit_source_revisions VALUES (?,?,?)", ("sentinel", day, raw))
        conn.execute("INSERT INTO official_unit_sources VALUES (?,?)", ("sentinel", raw))
        conn.execute("INSERT INTO official_rule_revisions VALUES (?,?)", ("sentinel", "2026-09-30"))
        for name in ("Test Source Only", "Unmentioned Source Only"):
            record = price_record(name)
            raw = json.dumps(record, indent=2, ensure_ascii=False)
            conn.execute("INSERT INTO source_coverage_registry VALUES (?,?)", (key(record), raw))
            conn.execute("INSERT INTO source_coverage_history VALUES (?,?,?)",
                         (key(record), hashlib.sha256(raw.encode()).hexdigest(), raw))
            # Older price provenance must NOT be tested against the current ledger.
            old = price_record(name, "2026-09-01T12:00:00Z")
            old_raw = json.dumps(old, ensure_ascii=False)
            conn.execute("INSERT INTO source_coverage_history VALUES (?,?,?)",
                         (key(old), hashlib.sha256(old_raw.encode()).hexdigest(), old_raw))
            conn.execute("INSERT INTO official_mfm_points VALUES (?,?,?,?,?,?)",
                         ("unit", "space-marines", name, "https://example.invalid/points", "c" * 64,
                          "2026-10-03T19:00:56.192123+00:00"))
    return path


def reviewed_plan(path):
    # Caller inventory preparation is independent SQL; production expects review
    # of these pins, rather than allowing the freezer to trust its own output.
    images = {}
    with closing(sqlite3.connect(path.as_uri() + "?mode=ro", uri=True)) as conn:
        for table in retained.TABLE_COLUMNS:
            schema = conn.execute("SELECT sql FROM sqlite_master WHERE type='table' AND name=?", (table,)).fetchone()
            images[table] = None if schema is None else {
                "sql": schema[0],
                "columns": [list(row) for row in conn.execute(f"PRAGMA table_info({table})")],
                "rows": [list(row) for row in conn.execute(f"SELECT rowid,* FROM {table} ORDER BY rowid")]}
    return {"schema_version": 1, "prior_path": str(path),
            "prior_sha256": hashlib.sha256(path.read_bytes()).hexdigest(),
            "expected_tables": {table: None if image is None else retained.table_digest(image)
                                for table, image in images.items()}}


def mutate(path, sql, args=()):
    with closing(sqlite3.connect(path)) as conn, conn:
        conn.execute(sql, args)


def test_exact_raw_history_and_unmentioned_records_survive_external_roundtrip(prior, tmp_path):
    plan = reviewed_plan(prior)
    before = prior.read_bytes()
    bundle = retained.freeze_retained_metadata(plan)
    assert prior.read_bytes() == before
    assert [len(bundle["tables"][table]["rows"]) for table in retained.TABLE_COLUMNS] == [1, 2, 1, 2, 4]
    with closing(sqlite3.connect(prior)) as conn:
        for table, image in bundle["tables"].items():
            assert image["rows"] == [list(row) for row in conn.execute(f"SELECT rowid,* FROM {table} ORDER BY rowid")]
    output = tmp_path / "bundle.json"
    raw = retained.bundle_bytes(bundle)
    output.write_bytes(raw)
    loaded = retained.load_retained_bundle(output, expected_sha256=hashlib.sha256(raw).hexdigest(), plan=plan)
    assert loaded == bundle
    assert retained.freeze_retained_metadata(plan) == bundle
    assert prior.read_bytes() == before


@pytest.mark.parametrize("family", [tuple(retained.TABLE_COLUMNS)[:3], tuple(retained.TABLE_COLUMNS)[3:]])
def test_explicit_absent_table_family_is_preserved_without_inference(prior, family):
    for table in family:
        mutate(prior, f"DROP TABLE {table}")
    bundle = retained.freeze_retained_metadata(reviewed_plan(prior))
    assert all(bundle["tables"][table] is None for table in family)


@pytest.mark.parametrize("table", list(retained.TABLE_COLUMNS))
def test_missing_expected_table_rejected_before_bundle_acceptance(prior, table):
    plan = reviewed_plan(prior)
    mutate(prior, f"DROP TABLE {table}")
    plan["prior_sha256"] = hashlib.sha256(prior.read_bytes()).hexdigest()
    with pytest.raises(ValueError, match="Unexpected retained table inventory"):
        retained.freeze_retained_metadata(plan)


@pytest.mark.parametrize("sql,args,error", [
    ("DELETE FROM official_unit_source_revisions WHERE source_date='2026-09-14'", (), "inventory"),
    ("UPDATE official_unit_source_revisions SET source_date='2027-01-01' WHERE source_date='2026-09-30'", (), "inventory"),
    ("DELETE FROM source_coverage_history WHERE rowid=2", (), "inventory"),
])
def test_pinned_inventory_rejects_lost_old_history_and_unknown_checkpoint(prior, sql, args, error):
    plan = reviewed_plan(prior)
    # Pin whole DB separately to isolate the expected complete table inventory.
    mutate(prior, sql, args)
    plan["prior_sha256"] = hashlib.sha256(prior.read_bytes()).hexdigest()
    with pytest.raises(ValueError, match=error):
        retained.freeze_retained_metadata(plan)


@pytest.mark.parametrize("sql,args,error", [
    ("UPDATE official_unit_sources SET sources_json='null'", (), "sources list"),
    ("UPDATE official_unit_sources SET sources_json='[]'", (), "sources list"),
    ("UPDATE official_unit_source_revisions SET sources_json='{' WHERE source_date='2026-09-14'", (), "metadata JSON"),
    ("DELETE FROM official_unit_source_revisions", (), "history membership"),
    ("UPDATE official_unit_sources SET sources_json=?", (json.dumps([source()]),), "latest history"),
    ("UPDATE official_rule_revisions SET source_date='not-a-date'", (), "ISO source date"),
    ("UPDATE official_unit_sources SET unit_id=''", (), "source unit ID"),
    ("DELETE FROM units", (), "canonical source identity"),
    ("UPDATE source_coverage_history SET record_sha256=? WHERE rowid=4", ("d" * 64,), "digest mismatch"),
    ("UPDATE source_coverage_registry SET record_json='null'", (), "coverage record"),
    ("UPDATE source_coverage_registry SET identity_key='wrong' WHERE rowid=2", (), "registry key"),
    ("UPDATE source_coverage_history SET identity_key='wrong' WHERE rowid=4", (), "history identity"),
    ("DELETE FROM source_coverage_history WHERE rowid=3", (), "exact history membership"),
    ("DELETE FROM source_coverage_registry WHERE rowid=2", (), "history identity"),
    ("UPDATE official_mfm_points SET fetched_at='2026-10-03T19:00:56Z'", (), "provenance mismatch"),
    ("UPDATE official_mfm_points SET source_sha256=?", ("e" * 64,), "provenance mismatch"),
    ("INSERT INTO units VALUES ('sibling','Test Source Only','SM')", (), "canonical body"),
])
def test_integrity_checks_reject_corrupt_inputs_even_if_caller_rebinds_inventory(prior, sql, args, error):
    mutate(prior, sql, args)
    # Structural negatives only, no claim that corrupt pins are reviewed evidence.
    plan = reviewed_plan(prior)
    before = prior.read_bytes()
    with pytest.raises(ValueError, match=error):
        retained.freeze_retained_metadata(plan)
    assert prior.read_bytes() == before


def test_unmentioned_malformed_history_rejected_even_with_valid_new_digest(prior):
    raw = "null"
    mutate(prior, "UPDATE source_coverage_history SET record_json=?,record_sha256=? WHERE rowid=4",
           (raw, hashlib.sha256(raw.encode()).hexdigest()))
    with pytest.raises(ValueError, match="coverage record"):
        retained.freeze_retained_metadata(reviewed_plan(prior))


@pytest.mark.parametrize("raw", ['{"a":1,"a":2}', '{"value":NaN}'])
def test_ambiguous_json_rejected(prior, raw):
    mutate(prior, "UPDATE official_unit_sources SET sources_json=?", (raw,))
    with pytest.raises(ValueError, match="metadata JSON"):
        retained.freeze_retained_metadata(reviewed_plan(prior))


def test_incomplete_family_is_not_inferred_as_absent(prior):
    mutate(prior, "DROP TABLE source_coverage_history")
    with pytest.raises(ValueError, match="Incomplete retained metadata table family"):
        retained.freeze_retained_metadata(reviewed_plan(prior))


def test_invalidation_only_identity_has_no_invented_source_history(prior):
    mutate(prior, "INSERT INTO units VALUES ('other','Other Unit','AM')")
    mutate(prior, "INSERT INTO official_rule_revisions VALUES ('other','2026-09-30')")
    bundle = retained.freeze_retained_metadata(reviewed_plan(prior))
    assert len(bundle["tables"]["official_rule_revisions"]["rows"]) == 2
    assert len(bundle["tables"]["official_unit_sources"]["rows"]) == 1
    assert len(bundle["tables"]["official_unit_source_revisions"]["rows"]) == 2


@pytest.mark.parametrize("suffix", ["-wal", "-shm", "-journal"])
def test_even_empty_sqlite_sidecars_require_quiescent_writer(prior, suffix):
    plan = reviewed_plan(prior)
    prior.with_name(prior.name + suffix).touch()
    with pytest.raises(ValueError, match="SQLite sidecar"):
        retained.freeze_retained_metadata(plan)


def test_wrong_db_and_bundle_hashes_rejected(prior, tmp_path):
    plan = reviewed_plan(prior)
    bad = copy.deepcopy(plan)
    bad["prior_sha256"] = "0" * 64
    with pytest.raises(ValueError, match="database hash mismatch"):
        retained.freeze_retained_metadata(bad)
    output = tmp_path / "bundle.json"
    output.write_bytes(retained.bundle_bytes(retained.freeze_retained_metadata(plan)))
    with pytest.raises(ValueError, match="bundle hash mismatch"):
        retained.load_retained_bundle(output, expected_sha256="0" * 64, plan=plan)


def test_pure_bundle_validation_needs_no_live_database(prior):
    plan = reviewed_plan(prior)
    bundle = retained.freeze_retained_metadata(plan)
    prior.unlink()
    retained.validate_retained_bundle(bundle, plan=plan)


def test_interrupt_releases_handle_without_masking_cancellation(prior, monkeypatch):
    plan = reviewed_plan(prior)
    before = prior.read_bytes()

    def interrupt(*args, **kwargs):
        raise KeyboardInterrupt("injected freeze cancellation")

    monkeypatch.setattr(retained, "validate_retained_bundle", interrupt)
    with pytest.raises(KeyboardInterrupt, match="injected freeze cancellation"):
        retained.freeze_retained_metadata(plan)
    assert prior.read_bytes() == before
    # Windows rename exercises release of the owned SQLite handles.
    renamed = prior.with_name("released.sqlite")
    prior.rename(renamed)
    renamed.rename(prior)


@pytest.mark.parametrize("table,column", [("official_unit_sources", 2), ("source_coverage_history", 3)])
def test_null_bundle_payload_rejected_even_when_rebound(prior, table, column):
    plan = reviewed_plan(prior)
    bundle = retained.freeze_retained_metadata(plan)
    bundle["tables"][table]["rows"][0][column] = None
    plan["expected_tables"][table] = retained.table_digest(bundle["tables"][table])
    bundle["plan"] = copy.deepcopy(plan)
    with pytest.raises(ValueError, match="Null/non-text retained metadata"):
        retained.validate_retained_bundle(bundle, plan=plan)


def test_boolean_nested_plan_version_is_not_equal_to_integer_contract(prior):
    plan = reviewed_plan(prior)
    bundle = retained.freeze_retained_metadata(plan)
    bundle["plan"]["schema_version"] = True
    with pytest.raises(ValueError, match="plan version"):
        retained.validate_retained_bundle(bundle, plan=plan)


def test_late_close_failure_releases_real_connection_and_rejects_bundle(prior, monkeypatch):
    plan = reviewed_plan(prior)
    original_connect = sqlite3.connect
    connections = []

    class LateCloseFailure:
        def __init__(self, connection):
            self.connection = connection

        def cursor(self):
            return self.connection.cursor()

        def execute(self, *args, **kwargs):
            return self.connection.execute(*args, **kwargs)

        def close(self):
            self.connection.close()
            raise OSError("injected late close failure")

    def connect(*args, **kwargs):
        wrapped = LateCloseFailure(original_connect(*args, **kwargs))
        connections.append(wrapped)
        return wrapped

    monkeypatch.setattr(retained.sqlite3, "connect", connect)
    with pytest.raises(OSError, match="injected late close failure"):
        retained.freeze_retained_metadata(plan)
    with pytest.raises(sqlite3.ProgrammingError, match="closed database"):
        connections[0].connection.execute("SELECT 1")
    assert hashlib.sha256(prior.read_bytes()).hexdigest() == plan["prior_sha256"]

    def interrupt(*args, **kwargs):
        raise KeyboardInterrupt("original cancellation")

    monkeypatch.setattr(retained, "validate_retained_bundle", interrupt)
    with pytest.raises(KeyboardInterrupt, match="original cancellation"):
        retained.freeze_retained_metadata(plan)
    with pytest.raises(sqlite3.ProgrammingError, match="closed database"):
        connections[-1].connection.execute("SELECT 1")


@pytest.mark.parametrize("version", [True, 2])
def test_unknown_plan_version_rejected(prior, version):
    plan = reviewed_plan(prior)
    plan["schema_version"] = version
    with pytest.raises(ValueError, match="plan version"):
        retained.freeze_retained_metadata(plan)


def test_source_history_replays_retained_bytes_and_rejects_a_downgrade(prior):
    plan = reviewed_plan(prior)
    bundle = retained.freeze_retained_metadata(plan)
    first = {"source_date": "2026-09-14", "unit_sources": {"sentinel": [source()]}}
    second = {"source_date": "2026-09-30",
              "unit_sources": {"sentinel": [source("2026-09-30", "b")]}}
    with pytest.raises(ValueError, match="newer than selected target"):
        retained.planned_source_rows(bundle, [first])
    expected = retained.planned_source_rows(bundle, [first, second])
    for table, rows in expected.items():
        assert rows == bundle["tables"][table]["rows"]


@pytest.mark.parametrize("blocked", [False, True])
def test_adoption_restores_raw_history_atomically_in_caller_transaction(prior, tmp_path, blocked):
    from shutil import copyfile

    from db_compile import ability_localization, blacklibrary

    plan = reviewed_plan(prior)
    bundle = retained.freeze_retained_metadata(plan)
    bindings = {str(path.resolve()): retained.file_digest(path) for path in (
        Path(ability_localization.__file__), ability_localization.POLICY,
        Path(blacklibrary.__file__), Path(blacklibrary.__file__).with_name("blacklibrary_identity.py"),
        Path(blacklibrary.__file__).with_name("blacklibrary_identity_bindings.json"),
    )}
    with closing(sqlite3.connect(prior)) as conn:
        body = retained.capture_body_witnesses(conn, bundle=bundle, plan=plan)
        localized = retained.capture_localized_witnesses(conn, bundle=bundle, plan=plan, bindings=bindings)
    candidate = tmp_path / "candidate.sqlite"
    copyfile(prior, candidate)
    with closing(sqlite3.connect(candidate)) as conn:
        old = key(price_record())
        conn.execute("DELETE FROM source_coverage_history WHERE identity_key=?", (old,))
        conn.execute("DELETE FROM source_coverage_registry WHERE identity_key=?", (old,))
        conn.execute("CREATE TABLE caller_changes(value)")
        if blocked:
            conn.execute("CREATE TRIGGER block_history BEFORE INSERT ON source_coverage_history "
                         "BEGIN SELECT RAISE(ABORT, 'late history failure'); END")
        conn.commit()
        conn.execute("INSERT INTO caller_changes VALUES ('pending')")
        arguments = dict(bundle=bundle, plan=plan, manifests=[], body_witnesses=body,
                         body_sha256=hashlib.sha256(retained.bundle_bytes(body)).hexdigest(),
                         localized_witnesses=localized,
                         localized_sha256=hashlib.sha256(retained.bundle_bytes(localized)).hexdigest(),
                         bindings=bindings)
        if blocked:
            with pytest.raises(sqlite3.IntegrityError, match="late history failure"):
                retained.restore_retained_metadata(conn, **arguments)
            assert conn.execute("SELECT count(*) FROM source_coverage_registry").fetchone() == (1,)
            assert conn.execute("SELECT count(*) FROM source_coverage_history").fetchone() == (2,)
        else:
            assert retained.restore_retained_metadata(conn, **arguments) == {
                "source_coverage_registry": 2, "source_coverage_history": 4,
            }
            assert retained.restore_retained_metadata(conn, **arguments) == {}
            for table in ("source_coverage_registry", "source_coverage_history"):
                assert retained._image(conn, table)["rows"] == bundle["tables"][table]["rows"]
        assert conn.in_transaction
        assert conn.execute("SELECT value FROM caller_changes").fetchall() == [("pending",)]
        conn.rollback()
