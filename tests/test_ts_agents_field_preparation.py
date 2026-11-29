"""Exercise the sealed September 30 Thousand Sons / Imperial Agents delta outside the active manifest."""

from contextlib import closing
from hashlib import sha256
import json
from pathlib import Path
import sqlite3

import pytest

from db_compile.dsl_apply import _fingerprint
from db_compile.source_reconcile import apply_patches, compile_revision_chain


ROOT = Path(__file__).resolve().parent.parent
DELTA = ROOT / "tests" / "data" / "ts_agents_field_delta.json"
DDL = (
    "CREATE TABLE enhancements (id TEXT PRIMARY KEY, description TEXT)",
    "CREATE TABLE models (unit_id TEXT, name TEXT, m TEXT, t TEXT, PRIMARY KEY (unit_id, name))",
    "CREATE TABLE stratagems (id TEXT PRIMARY KEY, cp_cost TEXT, text_zh TEXT)",
    "CREATE TABLE units (id TEXT PRIMARY KEY, keywords_json TEXT)",
    "CREATE TABLE weapons (id TEXT PRIMARY KEY, a TEXT, s TEXT, ap TEXT)",
)
TS_PACK = "5fdaea586b13dcfdc3254cd763de5a7af1d0851490b035322fc257a33a58049a"
IA_PACK = "baa95417b0fa4148e982a520d7e0cb924edff416ceea12f8f0f6fce571b16192"


def _reviewed_delta():
    assert DELTA.is_file(), "The reviewed pair delta must be retained as a test fixture"
    text = DELTA.read_text(encoding="utf-8")
    assert sha256(text.encode("utf-8")).hexdigest() == (
        "b2ef769ff185469a61d0e1b501d5fe251eebacd7036a5e7922875b82ed87014a"
    )
    return json.loads(text)


def _where(key):
    return " AND ".join(f"{column}=?" for column in key), tuple(key.values())


def _database_with_reviewed_priors(path, delta):
    with closing(sqlite3.connect(path)) as db, db:
        for ddl in DDL:
            db.execute(ddl)
        for patch in delta["patches"]:
            row = {**patch["key"], **patch["from"]}
            marks = ",".join("?" for _ in row)
            db.execute(
                f"INSERT INTO {patch['table']} ({','.join(row)}) VALUES ({marks})",
                tuple(row.values()),
            )
        db.executemany(
            "INSERT OR IGNORE INTO units(id) VALUES (?)",
            [(unit_id,) for unit_id in delta["invalidate_translation_for"]],
        )


def test_reviewed_pair_delta_compiles_separately_from_the_active_revision():
    delta = _reviewed_delta()
    active = json.loads(
        (ROOT / "db_compile" / "source_reconcile_patches.json").read_text(encoding="utf-8")
    )
    chains = compile_revision_chain([active, delta])
    assert len(chains) == len(compile_revision_chain([active])) + len(delta["patches"])
    assert len(delta["patches"]) == 43
    assert sum(len(patch["to"]) for patch in delta["patches"]) == 51
    assert {patch["source"]["sha256"] for patch in delta["patches"]} == {TS_PACK, IA_PACK}
    assert len(delta["invalidate_translation_for"]) == 18


def test_reviewed_pair_delta_applies_and_replays_exactly(tmp_path):
    delta = _reviewed_delta()
    path = tmp_path / "pair.sqlite"
    _database_with_reviewed_priors(path, delta)

    assert apply_patches(path, delta) == {
        "applied": 43, "already": 0, "inserted": 0, "total": 43,
    }
    with closing(sqlite3.connect(path)) as db:
        for patch in delta["patches"]:
            expected = patch["to"]
            where, values = _where(patch["key"])
            assert db.execute(
                f"SELECT {','.join(expected)} FROM {patch['table']} WHERE {where}", values,
            ).fetchall() == [tuple(expected.values())], patch["key"]
        assert db.execute(
            "SELECT unit_id, source_date FROM official_rule_revisions ORDER BY unit_id"
        ).fetchall() == [
            (unit_id, "2026-09-30") for unit_id in sorted(delta["invalidate_translation_for"])
        ]
    applied = path.read_bytes()
    assert apply_patches(path, delta) == {
        "applied": 0, "already": 43, "inserted": 0, "total": 43,
    }
    assert path.read_bytes() == applied


def test_reviewed_pair_delta_rolls_back_a_wrong_late_prior(tmp_path):
    delta = _reviewed_delta()
    path = tmp_path / "late-drift.sqlite"
    _database_with_reviewed_priors(path, delta)
    gateway = delta["patches"][-1]
    assert gateway["table"] == "weapons"
    assert gateway["key"] == {"id": "000004123_w2"}
    assert gateway["from"] == {"a": "D6+6"}
    starting_bytes = path.read_bytes()
    # A late guard that no longer matches must undo the 42 earlier writes in the same run.
    gateway["from"]["a"] = "D3+3"

    with pytest.raises(ValueError, match=r"prior-value mismatch: weapons/.*000004123_w2"):
        apply_patches(path, delta)
    assert path.read_bytes() == starting_bytes


# Literal values read by hand from the Sept 30 official Faction Packs pinned under
# db_sources/release-check-20260930/official/english-pdfs/, independent of the fixture:
# Thousand Sons v1.3 p10 "Infernal Gateway - Focused Witchfire ... 24" D3+6 2+ 9 -2 3",
# "Inferno Bolt Pistol S 5 AP -2 Ahriman, ..." and "Inferno Boltgun S 5 Rubric Marines";
# p9 "Infernal Fusillade Stratagem, CP Cost: Change to '1CP'"; Imperial Agents v1.2 p10
# "Corvus Blackstar, Profile: Change M to 14". Keywords: Remove 'AIRCRAFT'". A re-pinned fixture
# that drifts from the official text must fail here even though its checksum and replay pass.
OFFICIAL_ANCHORS = (
    ("weapons", {"id": "000004123_w2"}, {"a": "D3+6"}, TS_PACK, 10),
    ("weapons", {"id": "000001032_w1"}, {"s": "5", "ap": "-2"}, TS_PACK, 10),
    ("weapons", {"id": "000001020_w2"}, {"s": "5"}, TS_PACK, 10),
    ("stratagems", {"id": "000010206004"}, {"cp_cost": "1"}, TS_PACK, 9),
    ("models", {"unit_id": "000003817", "name": "Corvus Blackstar"}, {"m": '14"'}, IA_PACK, 10),
)


def test_reviewed_pair_delta_matches_literal_official_anchors():
    patches = {
        (patch["table"], json.dumps(patch["key"], sort_keys=True)): patch
        for patch in _reviewed_delta()["patches"]
    }
    for table, key, expected, pdf_sha, page in OFFICIAL_ANCHORS:
        patch = patches[(table, json.dumps(key, sort_keys=True))]
        assert patch["to"] == expected, key
        assert patch["source"]["sha256"] == pdf_sha
        assert patch["source"]["page"] == page
        assert patch["source"]["kind"] == "official-faction-pack"


def test_corvus_blackstar_loses_only_the_aircraft_keyword():
    corvus = next(
        patch for patch in _reviewed_delta()["patches"]
        if patch["table"] == "units" and patch["key"] == {"id": "000003817"}
    )
    before = json.loads(corvus["from"]["keywords_json"])
    after = json.loads(corvus["to"]["keywords_json"])
    assert before["keywords"] == [*after["keywords"][:2], "Aircraft", *after["keywords"][2:]]
    assert before["faction_keywords"] == after["faction_keywords"]


def test_unwavering_phalanx_requires_dsl_review_before_promotion():
    delta = _reviewed_delta()
    phalanx = next(p for p in delta["patches"] if p["key"].get("id") == "000010206007")
    payload = json.loads(
        (ROOT / "dsl_payloads" / "thousandsons.json").read_text(encoding="utf-8")
    )
    entry = next(entry for entry in payload["entries"] if entry["id"] == "000010206007")

    assert entry["effects"]
    assert entry["provenance"]["text_sha256"] == _fingerprint(phalanx["from"]["text_zh"])
    assert _fingerprint(phalanx["to"]["text_zh"]) == (
        "546c4717d476093466dc7053c9b1ae45cd21dafa3f6954198d408e1695817da3"
    )
    assert entry["provenance"]["text_sha256"] != _fingerprint(phalanx["to"]["text_zh"])
