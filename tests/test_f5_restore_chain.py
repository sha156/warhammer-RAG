"""The reviewed overlay can be replayed without mutating older checkpoints."""
import hashlib
import json
import sqlite3
from contextlib import closing
from pathlib import Path

import pytest

from db_compile import source_reconcile, update
from db_compile.dsl_apply import apply_dsl


SOURCE = {"url": "https://example.com/faction-pack.pdf", "page": 7, "sha256": "a" * 64}


def _write(path, value):
    path.write_text(json.dumps(value), encoding="utf-8")
    return path


def _patch(table, row_id, field, before, after):
    return {"table": table, "key": {"id": row_id}, "from": {field: before},
            "to": {field: after}, "source": SOURCE}


def _fixture(tmp_path):
    db = tmp_path / "restore.sqlite"
    with closing(sqlite3.connect(db)) as conn, conn:
        conn.executescript("""
            CREATE TABLE units(id TEXT PRIMARY KEY);
            CREATE TABLE weapons(id TEXT PRIMARY KEY, unit_id TEXT, name_en TEXT, a TEXT);
            INSERT INTO weapons VALUES ('kairos_w2', 'kairos', 'Staff', 'D3+6');
            CREATE TABLE abilities(id TEXT PRIMARY KEY, text_zh TEXT);
            INSERT INTO abilities VALUES ('rule', 'Newer official rule');
        """)
    errata = _write(tmp_path / "errata.json", {"weapon_patches": [
        {"unit_id": "kairos", "weapon": "Staff", "field": "a", "from": "D3+6", "to": "D6+6"}]})
    rules = _write(tmp_path / "rules.json", {"text_patches": [
        {"table": "abilities", "id": "rule", "column": "text_zh",
         "from_text": "Initial wording", "to_text": "Older official rule"}]})
    return update.UpdateConfig(db=db, fp_errata=errata, fp_rules=rules)


@pytest.mark.parametrize("entry", [update.restore_authority_layers, update.run_update])
def test_failed_older_reconciliation_rolls_back_legacy_writes(tmp_path, monkeypatch, entry):
    cfg = _fixture(tmp_path)
    old = _write(tmp_path / "default.json", {"patches": [
        _patch("abilities", "rule", "text_zh", "Initial wording", "Older official rule")]})
    monkeypatch.setattr(source_reconcile, "MANIFEST", old)
    monkeypatch.setattr(update, "_PIPELINE", [row for row in update._PIPELINE
        if row[1] in (update.stage_fp_errata, update.stage_fp_rules, update.stage_source_reconcile)])
    before = cfg.db.read_bytes()

    report = entry(cfg)

    assert not report.ok
    assert "prior-value mismatch" in report.stages[-1].summary
    assert cfg.db.read_bytes() == before


def test_selected_transition_supersedes_exact_legacy_values_only(tmp_path, monkeypatch):
    cfg = _fixture(tmp_path)
    manifest = _write(tmp_path / "ordered.json", {"revisions": [{"source_date": "2026-09-30", "patches": [
        _patch("abilities", "rule", "text_zh", "Older official rule", "Newer official rule"),
        _patch("weapons", "kairos_w2", "a", "D6+6", "D3+6")]}]})
    cfg.source_reconcile_manifest = manifest
    monkeypatch.setattr(update, "_RESTORE_STAGES", update._RESTORE_STAGES[:3])
    before = cfg.db.read_bytes()

    report = update.restore_authority_layers(cfg)

    assert report.ok
    assert report.stages[0].detail["weapon_applied"] == 0
    assert report.stages[1].detail["text_mismatch"] == []
    assert cfg.db.read_bytes() == before or report.stages[2].detail["applied"] == 0
    with closing(sqlite3.connect(cfg.db)) as conn, conn:
        conn.execute("UPDATE abilities SET text_zh='Unreviewed drift'")
    before = cfg.db.read_bytes()
    report = update.restore_authority_layers(cfg)
    assert not report.ok
    assert [r["id"] for r in report.stages[1].detail["text_mismatch"]] == ["rule"]
    assert cfg.db.read_bytes() == before


def test_reviewed_dsl_variants_keep_derived_row_and_reject_other_drift(tmp_path):
    from db_compile.schema import ALL_DDL

    db = tmp_path / "dsl.sqlite"
    root = Path(__file__).resolve().parents[1]
    payload = json.loads((root / "dsl_payloads/worldeaters.json").read_text(encoding="utf-8"))
    entry = next(item for item in payload["entries"] if item["id"] == "det000008430")
    payload["entries"] = [entry]
    _write(tmp_path / "worldeaters.json", payload)
    new = "Friendly WORLD EATERS units’ melee attacks have +1 A."
    old = ("Each time a World Eaters unit from your army makes a Charge move, until the end of "
           "the turn, add 1 to the Attacks characteristic and add 2 to the Strength characteristic "
           "of melee weapons equipped by models in that unit.")
    with closing(sqlite3.connect(db)) as conn, conn:
        for ddl in ALL_DDL:
            conn.execute(ddl)
        conn.execute("INSERT INTO detachments(id,rule_text) VALUES ('000008430',?)", (old,))
    assert not apply_dsl(db, tmp_path)["fingerprint_mismatch"]
    manifest = {"patches": [_patch("detachments", "000008430", "rule_text", old, new),
                            _patch("abilities", "det000008430", "text_zh", old, new)]}
    source_reconcile.apply_patches(db, manifest)

    result = apply_dsl(db, tmp_path)

    assert not result["fingerprint_mismatch"]
    with closing(sqlite3.connect(db)) as conn:
        text, raw = conn.execute("SELECT text_zh,effect_dsl_json FROM abilities WHERE id='det000008430'").fetchone()
    assert text == new
    effects = json.loads(raw)["effects"]
    assert [(e["phase"], e["op"], e["params"], e["condition"]) for e in effects] == [
        ("attacks", "modify", [1], ["phase_melee"])]
    assert source_reconcile.apply_patches(db, manifest)["applied"] == 0
    with closing(sqlite3.connect(db)) as conn, conn:
        conn.execute("UPDATE detachments SET rule_text='Unreviewed drift'")
    assert apply_dsl(db, tmp_path)["fingerprint_mismatch"][0]["stale_projection_cleared"]
