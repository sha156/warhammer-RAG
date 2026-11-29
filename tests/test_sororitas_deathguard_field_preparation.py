"""Exercise the sealed September 30 pair delta outside the active manifest."""

from contextlib import closing
from hashlib import sha256
import json
from pathlib import Path
import sqlite3

import pytest

from db_compile.dsl_apply import _fingerprint
from db_compile.source_reconcile import apply_patches, compile_revision_chain


ROOT = Path(__file__).resolve().parent.parent
DELTA = ROOT / "tests" / "data" / "sororitas_deathguard_field_delta.json"
DDL = (
    "CREATE TABLE abilities (id TEXT PRIMARY KEY, text_zh TEXT)",
    "CREATE TABLE detachments (id TEXT PRIMARY KEY, rule_text TEXT)",
    "CREATE TABLE enhancements (id TEXT PRIMARY KEY, description TEXT)",
    "CREATE TABLE stratagems (id TEXT PRIMARY KEY, cp_cost TEXT, text_zh TEXT)",
    "CREATE TABLE units (id TEXT PRIMARY KEY, keywords_json TEXT)",
    "CREATE TABLE weapons (id TEXT PRIMARY KEY, s TEXT, ap TEXT)",
)


def _reviewed_delta():
    assert DELTA.is_file(), "The reviewed pair delta must be retained as a test fixture"
    text = DELTA.read_text(encoding="utf-8")
    assert sha256(text.encode("utf-8")).hexdigest() == (
        "4eb766b84728cfff0b286a7b45177d558d6d144611fb27766210792b25ecc115"
    )
    return json.loads(text)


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
    assert len(delta["patches"]) == 35
    assert sum(len(patch["to"]) for patch in delta["patches"]) == 54


def test_reviewed_pair_delta_applies_and_replays_exactly(tmp_path):
    delta = _reviewed_delta()
    path = tmp_path / "pair.sqlite"
    _database_with_reviewed_priors(path, delta)

    assert apply_patches(path, delta) == {
        "applied": 35, "already": 0, "inserted": 0, "total": 35,
    }
    with closing(sqlite3.connect(path)) as db:
        for patch in delta["patches"]:
            expected = patch["to"]
            assert db.execute(
                f"SELECT {','.join(expected)} FROM {patch['table']} WHERE id=?",
                (patch["key"]["id"],),
            ).fetchall() == [tuple(expected.values())]
        assert db.execute(
            "SELECT unit_id, source_date FROM official_rule_revisions ORDER BY unit_id"
        ).fetchall() == [
            (unit_id, "2026-09-30") for unit_id in sorted(delta["invalidate_translation_for"])
        ]
    applied = path.read_bytes()
    assert apply_patches(path, delta) == {
        "applied": 0, "already": 35, "inserted": 0, "total": 35,
    }
    assert path.read_bytes() == applied


def test_reviewed_pair_delta_rolls_back_a_wrong_late_prior(tmp_path):
    delta = _reviewed_delta()
    path = tmp_path / "late-drift.sqlite"
    _database_with_reviewed_priors(path, delta)
    catechism = delta["patches"][-1]
    assert catechism["key"] == {"id": "000009029005"}
    starting_bytes = path.read_bytes()
    # Fixing the typo in the guard would lose the exact prior for the whole body.
    old_body = catechism["from"]["description"]
    assert "REPENTIA SOUAD" in old_body
    catechism["from"]["description"] = old_body.replace("REPENTIA SOUAD", "REPENTIA SQUAD")

    with pytest.raises(ValueError, match=r"prior-value mismatch: enhancements/.*000009029005"):
        apply_patches(path, delta)
    assert path.read_bytes() == starting_bytes


# Literal values read by hand from the Sept 30 v1.3 official Faction Packs, independent of the
# fixture: Adepta Sororitas p13 "Light of the Emperor Stratagem, CP Cost Change to '2CP'";
# Death Guard p7 weapon-changes table "Bolt Pistol S 5 AP -1 Plague Marines, ..." and
# "Close Combat Weapon S 5 Blightlord Terminators, ...". A re-pinned fixture that drifts from
# the official text must fail here even though its checksum and replay tests still pass.
OFFICIAL_ANCHORS = {
    "000009038003": (
        "stratagems", {"cp_cost": "2"},
        "374073ef136463494e01ca7b0ad11a08fe6b63ef13203d4f632de862988177f8", 13,
    ),
    "000001044_w3": (
        "weapons", {"s": "5", "ap": "-1"},
        "ebf3f985bad14fe61b0224fc0ba35bab952d4306ab5691629b599114086cb2dd", 7,
    ),
    "000001372_w7": (
        "weapons", {"s": "5"},
        "ebf3f985bad14fe61b0224fc0ba35bab952d4306ab5691629b599114086cb2dd", 7,
    ),
}


def test_reviewed_pair_delta_matches_literal_official_anchors():
    patches = {patch["key"]["id"]: patch for patch in _reviewed_delta()["patches"]}
    for unit_or_rule_id, (table, expected, pdf_sha, page) in OFFICIAL_ANCHORS.items():
        patch = patches[unit_or_rule_id]
        assert patch["table"] == table
        assert patch["to"] == expected, unit_or_rule_id
        assert patch["source"]["sha256"] == pdf_sha
        assert patch["source"]["page"] == page
        assert patch["source"]["kind"] == "official-faction-pack"


def test_blinding_radiance_requires_dsl_review_before_promotion():
    delta = _reviewed_delta()
    radiance = next(p for p in delta["patches"] if p["key"]["id"] == "000009038005")
    sororitas = json.loads((ROOT / "dsl_payloads" / "sororitas.json").read_text(encoding="utf-8"))
    entry = next(entry for entry in sororitas["entries"] if entry["id"] == "000009038005")

    assert entry["effects"]
    assert entry["provenance"]["text_sha256"] == _fingerprint(radiance["from"]["text_zh"])
    assert _fingerprint(radiance["to"]["text_zh"]) == (
        "293aea17e215e1729f77c9142a55302f383573fe5621eaf0138cfbadc13e286f"
    )
    assert entry["provenance"]["text_sha256"] != _fingerprint(radiance["to"]["text_zh"])
