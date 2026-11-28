"""Structural drift controls; synthetic declarations are not real certification."""
import copy
import hashlib
import json
import sqlite3
from contextlib import closing

import pytest

from db_compile import retained_metadata as retained
from db_compile.schema import ALL_DDL


@pytest.fixture
def body_db(tmp_path):
    path = tmp_path / "structural-body.sqlite"
    with closing(sqlite3.connect(path)) as conn, conn:
        for ddl in ALL_DDL:
            conn.execute(ddl)
        conn.execute("INSERT INTO factions(id,name) VALUES ('SM','Space Marines')")
        conn.execute("INSERT INTO units(id,name_en,faction_id,keywords_json,points_json) VALUES (?,?,?,?,?)",
                     ("unit", "Test Unit", "SM", '{"keywords":["INFANTRY","CHARACTER"],'
                      '"faction_keywords":["IMPERIUM","ADEPTUS ASTARTES"]}',
                      '{"items":[{"desc":"1 model","cost":75}],"mfm":{"current":true}}'))
        conn.execute("INSERT INTO datasheets(id,name,faction_id,loadout,transport,leader_head,leader_footer) "
                     "VALUES ('unit','Test Unit','SM','Rifle','6 models','Leads A','Only one leader')")
        conn.execute("INSERT INTO models(unit_id,name,t,w,count_options_json) VALUES "
                     "('unit','A','4','2','[1,2]'),('unit','B','4','3','[1]')")
        conn.execute("INSERT INTO weapons(id,unit_id,name_en,s,keywords_json) VALUES "
                     "('weapon-a','unit','Rifle','4','[\"RAPID FIRE 1\"]'),"
                     "('weapon-b','unit','Sword','4','[]')")
        conn.execute("INSERT INTO abilities(id,owner_id,scope,name_en,text_zh) VALUES "
                     "('ability','unit','Leader','Rule','English source text')")
        conn.execute("CREATE TABLE source_coverage_registry(identity_key TEXT PRIMARY KEY,record_json TEXT NOT NULL)")
        conn.execute("CREATE TABLE source_coverage_history(identity_key TEXT NOT NULL,record_sha256 TEXT NOT NULL,"
                     "record_json TEXT NOT NULL,PRIMARY KEY(identity_key,record_sha256))")
    return path


def accepted_bundle(path, scope=("full_body",), status="current_full_verified", retained_snapshot=False):
    evidence = [{"url": "https://example.invalid/reviewed.pdf", "sha256": "a" * 64,
                 "kind": "pdf", "page": 1, "source_date": "2026-09-14", "captured_at": "2026-09-14T12:00:00Z"}]
    body = {"status": status, "scope": list(scope),
            "effective_date": "2026-09-14" if status in ("current_full_verified", "historical_snapshot") else None,
            "sources": evidence, "retained_snapshot": None}
    if retained_snapshot:
        body["retained_snapshot"] = {"scope": ["full_body"], "effective_date": "2026-09-14", "sources": evidence}
    record = {"identity": {"unit_id": "unit", "name_en": "Test Unit", "faction_id": "SM",
                           "faction_slug": "space-marines", "faction_keywords": ["IMPERIUM", "ADEPTUS ASTARTES"]},
              "reviewed_on": "2026-10-04", "body": body,
              "points": {"status": "unavailable", "effective_date": None, "sources": []}}
    raw = json.dumps(record, indent=2)
    digest = hashlib.sha256(raw.encode()).hexdigest()
    with closing(sqlite3.connect(path)) as conn, conn:
        conn.execute("INSERT INTO source_coverage_registry VALUES (?,?)", ('["canonical","unit"]', raw))
        conn.execute("INSERT INTO source_coverage_history VALUES (?,?,?)", ('["canonical","unit"]', digest, raw))
        tables = {table: retained._image(conn, table) for table in retained.TABLE_COLUMNS}
    plan = {"schema_version": 1, "prior_path": str(path.resolve()), "prior_sha256": retained.file_digest(path),
            "expected_tables": {table: None if image is None else retained.table_digest(image)
                                for table, image in tables.items()}}
    return {"schema_version": 1, "purpose": "metadata_integrity_only", "plan": copy.deepcopy(plan), "tables": tables}, plan


def capture(conn, bundle, plan):
    witnesses = retained.capture_body_witnesses(conn, bundle=bundle, plan=plan)
    digest = hashlib.sha256(retained.bundle_bytes(witnesses)).hexdigest()
    return witnesses, digest


def check(conn, bundle, plan, witnesses, digest):
    retained.validate_body_witnesses(conn, bundle=bundle, plan=plan, witnesses=witnesses, expected_sha256=digest)


@pytest.mark.parametrize("sql", [
    "UPDATE models SET w='9' WHERE name='B'",  # unchanged first-model T cannot certify the category
    "INSERT INTO models(unit_id,name,t,w) VALUES ('unit','B','4','3')",
    "DELETE FROM models WHERE name='B'",
    "UPDATE models SET count_options_json='[2,1]' WHERE name='A'",
    "UPDATE models SET base='' WHERE name='A'",  # null != empty
    "UPDATE models SET base=x'' WHERE name='A'",  # blob != empty text
    "UPDATE weapons SET s='9' WHERE id='weapon-b'",  # unchanged first weapon is insufficient
    "UPDATE weapons SET keywords_json='[\"LETHAL HITS\"]' WHERE id='weapon-b'",
    "DELETE FROM weapons WHERE id='weapon-b'",
    "UPDATE abilities SET text_zh='Different whole body'",
    "UPDATE abilities SET condition_json='{}'",
    "UPDATE abilities SET dsl_status='partial'",
    "UPDATE datasheets SET transport='7 models'",
    "UPDATE datasheets SET leader_footer='Two leaders allowed'",
    "UPDATE datasheets SET loadout='Sword'",
    "UPDATE datasheets SET damaged_description='New damaged restriction'",
    "UPDATE units SET points_json='{\"items\":[{\"desc\":\"2 models\",\"cost\":75}]}'",  # equal price
    "UPDATE units SET keywords_json='{\"keywords\":[\"CHARACTER\",\"INFANTRY\"],"
    "\"faction_keywords\":[\"IMPERIUM\",\"ADEPTUS ASTARTES\"]}'",
])
def test_whole_category_drift_rejected_at_equal_key_stats_and_price(body_db, sql):
    bundle, plan = accepted_bundle(body_db)
    with closing(sqlite3.connect(body_db)) as conn:
        witnesses, digest = capture(conn, bundle, plan)
        conn.execute(sql)
        with pytest.raises(ValueError, match="witness changed"):
            check(conn, bundle, plan, witnesses, digest)
        conn.rollback()
        check(conn, bundle, plan, witnesses, digest)


def test_full_replay_is_read_only_and_connection_remains_caller_owned(body_db):
    bundle, plan = accepted_bundle(body_db)
    before = body_db.read_bytes()
    with closing(sqlite3.connect(body_db.resolve().as_uri() + "?mode=ro", uri=True)) as conn:
        conn.execute("BEGIN")
        witnesses, digest = capture(conn, bundle, plan)
        assert set(witnesses["records"][0]["categories"]) == set(retained.BODY_CATEGORY_INPUTS)
        for _ in range(2):
            check(conn, bundle, plan, witnesses, digest)
        assert conn.in_transaction
        assert conn.total_changes == 0
        assert conn.execute("SELECT count(*) FROM models").fetchone()[0] == 2
    assert body_db.read_bytes() == before


def test_fields_only_scope_does_not_recertify_unmentioned_category(body_db):
    bundle, plan = accepted_bundle(body_db, ("models",), "fields_only")
    with closing(sqlite3.connect(body_db)) as conn:
        witnesses, digest = capture(conn, bundle, plan)
        assert list(witnesses["records"][0]["categories"]) == ["models"]
        conn.execute("UPDATE weapons SET s='99'")
        check(conn, bundle, plan, witnesses, digest)
        conn.execute("UPDATE models SET oc='9' WHERE name='B'")
        with pytest.raises(ValueError, match="witness changed"):
            check(conn, bundle, plan, witnesses, digest)


@pytest.mark.parametrize("status,scope,has_retained", [
    ("historical_snapshot", ("full_body",), False),
    ("newer_full_unavailable", (), True),
])
def test_historical_and_retained_current_declarations_bind_all_categories(body_db, status, scope, has_retained):
    bundle, plan = accepted_bundle(body_db, scope, status, has_retained)
    with closing(sqlite3.connect(body_db)) as conn:
        witnesses, digest = capture(conn, bundle, plan)
        assert set(witnesses["records"][0]["categories"]) == set(retained.BODY_CATEGORY_INPUTS)
        conn.execute("UPDATE weapons SET d='6' WHERE id='weapon-b'")
        with pytest.raises(ValueError, match="witness changed"):
            check(conn, bundle, plan, witnesses, digest)


@pytest.mark.parametrize("sql,reason", [
    ("UPDATE units SET name_en='Wrong'", "canonical identity"),
    ("UPDATE datasheets SET faction_id='AM'", "datasheet identity"),
    ("UPDATE units SET keywords_json='{\"keywords\":[],\"faction_keywords\":[\"ADEPTUS ASTARTES\",\"IMPERIUM\"]}'",
     "ordered faction keywords"),
    ("DELETE FROM models", "requires model rows"),
])
def test_identity_order_and_model_existence_are_separate_gates(body_db, sql, reason):
    bundle, plan = accepted_bundle(body_db)
    with closing(sqlite3.connect(body_db)) as conn:
        witnesses, digest = capture(conn, bundle, plan)
        conn.execute(sql)
        with pytest.raises(ValueError, match=reason):
            check(conn, bundle, plan, witnesses, digest)


def test_unmentioned_corrupt_history_rejected_before_equal_body_shortcut(body_db):
    bundle, plan = accepted_bundle(body_db)
    with closing(sqlite3.connect(body_db)) as conn:
        witnesses, digest = capture(conn, bundle, plan)
        corrupt = copy.deepcopy(bundle)
        corrupt["tables"]["source_coverage_history"]["rows"][0][3] = "null"
        # Structural control intentionally rebinds the table pin, so payload
        # validation must independently reject; there is no new accepted history.
        new_plan = copy.deepcopy(plan)
        new_plan["expected_tables"]["source_coverage_history"] = retained.table_digest(
            corrupt["tables"]["source_coverage_history"])
        corrupt["plan"] = new_plan
        with pytest.raises(ValueError, match="history digest mismatch"):
            check(conn, corrupt, new_plan, witnesses, digest)


def test_external_digest_and_record_scope_are_bound(body_db):
    bundle, plan = accepted_bundle(body_db)
    with closing(sqlite3.connect(body_db)) as conn:
        witnesses, digest = capture(conn, bundle, plan)
        bad = copy.deepcopy(witnesses)
        bad["records"][0]["categories"].pop("weapons")
        with pytest.raises(ValueError, match="digest mismatch"):
            check(conn, bundle, plan, bad, digest)
        rebound = hashlib.sha256(retained.bundle_bytes(bad)).hexdigest()
        with pytest.raises(ValueError, match="witness changed"):
            check(conn, bundle, plan, bad, rebound)


def test_shared_consumed_dsl_is_not_limited_to_unit_owned_abilities(body_db):
    bundle, plan = accepted_bundle(body_db)
    with closing(sqlite3.connect(body_db)) as conn:
        witnesses, digest = capture(conn, bundle, plan)
        conn.execute("INSERT INTO enhancements(id,effect_dsl_json) VALUES ('shared','null')")
        with pytest.raises((ValueError, TypeError, AttributeError)):
            check(conn, bundle, plan, witnesses, digest)


@pytest.mark.parametrize("table", ["abilities", "stratagems", "enhancements"])
def test_valid_shared_dsl_drift_is_bound_before_faction_filter(body_db, table):
    bundle, plan = accepted_bundle(body_db, ("abilities",), "fields_only")
    payload = {"dsl_version": 1, "table": table, "id": "shared", "side": "attacker",
               "faction": "AM", "status": "not_modeled", "effects": [],
               "not_modeled_notes_zh": ["Structural fixture only"]}
    with closing(sqlite3.connect(body_db)) as conn:
        conn.execute(f"INSERT INTO {table}(id,effect_dsl_json) VALUES (?,?)", ("shared", json.dumps(payload)))
        witnesses, digest = capture(conn, bundle, plan)
        payload["not_modeled_notes_zh"] = ["Changed dependency"]
        conn.execute(f"UPDATE {table} SET effect_dsl_json=? WHERE id='shared'", (json.dumps(payload),))
        with pytest.raises(ValueError, match="witness changed"):
            check(conn, bundle, plan, witnesses, digest)


def test_interrupted_witness_read_preserves_caller_transaction_and_original_cause(body_db, monkeypatch):
    bundle, plan = accepted_bundle(body_db)
    original_query = retained._query
    cancellation = KeyboardInterrupt("late body read cancellation")

    def interrupt(conn, sql, args=()):
        if sql.startswith("SELECT id,owner_id"):
            raise cancellation
        return original_query(conn, sql, args)

    with closing(sqlite3.connect(body_db)) as conn:
        conn.execute("BEGIN")
        monkeypatch.setattr(retained, "_query", interrupt)
        with pytest.raises(KeyboardInterrupt) as caught:
            capture(conn, bundle, plan)
        assert caught.value is cancellation
        assert conn.in_transaction and conn.total_changes == 0
        assert conn.execute("SELECT count(*) FROM units").fetchone()[0] == 1
        conn.rollback()


def test_row_order_and_storage_type_remain_distinct(body_db):
    bundle, plan = accepted_bundle(body_db)
    with closing(sqlite3.connect(body_db)) as conn:
        witnesses, digest = capture(conn, bundle, plan)
        # Move the first model after the second, with the exact same fields.
        row = conn.execute("SELECT * FROM models WHERE name='A'").fetchone()
        conn.execute("DELETE FROM models WHERE name='A'")
        conn.execute("INSERT INTO models VALUES (?,?,?,?,?,?,?,?,?,?,?)", row)
        with pytest.raises(ValueError, match="witness changed"):
            check(conn, bundle, plan, witnesses, digest)
    assert retained._cell(1) != retained._cell(1.0)
    assert retained._cell(None) != retained._cell("") != retained._cell(b"")


@pytest.mark.parametrize("scope", [("abilities",), ("equipment",)])
def test_card_ability_row_order_drift_rejected_even_when_ids_and_bodies_match(body_db, scope):
    bundle, plan = accepted_bundle(body_db, scope, "fields_only")
    with closing(sqlite3.connect(body_db)) as conn:
        conn.execute("INSERT INTO abilities(id,owner_id,name_en,text_zh) "
                     "VALUES ('ability-2','unit','Second Rule','Second exact body')")
        witnesses, digest = capture(conn, bundle, plan)
        rows = conn.execute("SELECT * FROM abilities WHERE owner_id='unit' ORDER BY rowid").fetchall()
        conn.execute("DELETE FROM abilities WHERE owner_id='unit'")
        conn.executemany("INSERT INTO abilities VALUES (?,?,?,?,?,?,?,?,?)", reversed(rows))
        with pytest.raises(ValueError, match="witness changed"):
            check(conn, bundle, plan, witnesses, digest)


@pytest.mark.parametrize("scope", [("weapons",), ("equipment",)])
def test_wiki_weapon_row_order_drift_rejected_even_when_sorted_ids_match(body_db, scope):
    bundle, plan = accepted_bundle(body_db, scope, "fields_only")
    with closing(sqlite3.connect(body_db)) as conn:
        witnesses, digest = capture(conn, bundle, plan)
        rows = conn.execute("SELECT * FROM weapons WHERE unit_id='unit' ORDER BY rowid").fetchall()
        conn.execute("DELETE FROM weapons WHERE unit_id='unit'")
        conn.executemany("INSERT INTO weapons VALUES (?,?,?,?,?,?,?,?,?,?,?)", reversed(rows))
        with pytest.raises(ValueError, match="witness changed"):
            check(conn, bundle, plan, witnesses, digest)



def test_localized_code_bindings_are_required_even_without_body_records(body_db):
    tables = {table: None for table in retained.TABLE_COLUMNS}
    with closing(sqlite3.connect(body_db)) as conn:
        tables.update({table: retained._image(conn, table) for table in tables})
        plan = {"schema_version": 1, "prior_path": str(body_db),
                "prior_sha256": retained.file_digest(body_db),
                "expected_tables": {t: None if image is None else retained.table_digest(image)
                                    for t, image in tables.items()}}
        bundle = retained.freeze_retained_metadata(plan)
        with pytest.raises(ValueError, match="Missing required localized projection bindings"):
            retained.capture_localized_witnesses(conn, bundle=bundle, plan=plan, bindings={})


def test_localized_witness_binds_detail_and_invalidations(body_db, monkeypatch):
    from pathlib import Path

    from db_compile import ability_localization, blacklibrary

    bundle, plan = accepted_bundle(body_db)
    bound = [Path(ability_localization.__file__), ability_localization.POLICY,
             Path(blacklibrary.__file__), Path(blacklibrary.__file__).with_name("blacklibrary_identity.py"),
             Path(blacklibrary.__file__).with_name("blacklibrary_identity_bindings.json")]
    bindings = {str(path.resolve()): retained.file_digest(path) for path in bound}
    prior = retained.file_digest
    visited = []

    def record_hash(path):
        visited.append(path)
        return prior(path)

    monkeypatch.setattr(retained, "file_digest", record_hash)
    with closing(sqlite3.connect(body_db)) as conn:
        conn.executescript("""
            CREATE TABLE unit_zh_detail(canonical_id, name_zh, faction_zh, score, stats_json,
                                       abilities_json, weapons_json, intro_json, source);
            INSERT INTO unit_zh_detail VALUES ('unit','Example','Faction',75,'{}','[]','[]','[]','blackforum');
            CREATE TABLE blacklibrary_detail_identity(canonical_id, source_id, source_name_en,
                source_faction_zh, canonical_name_en, faction_id);
            INSERT INTO blacklibrary_detail_identity VALUES ('unit','id','Test Unit','Faction','Test Unit','SM');
        """)
        witness = retained.capture_localized_witnesses(conn, bundle=bundle, plan=plan, bindings=bindings)
        assert sorted(str(path) for path in visited) == sorted(bindings)
        assert len(witness["records"]) == 1
        digest = hashlib.sha256(retained.bundle_bytes(witness)).hexdigest()
        retained.validate_localized_witnesses(conn, bundle=bundle, plan=plan, witnesses=witness,
                                              expected_sha256=digest, bindings=bindings)
        conn.execute("UPDATE unit_zh_detail SET abilities_json='[1]'")
        with pytest.raises(ValueError, match="localized category/identity witness changed"):
            retained.validate_localized_witnesses(conn, bundle=bundle, plan=plan, witnesses=witness,
                                                  expected_sha256=digest, bindings=bindings)
