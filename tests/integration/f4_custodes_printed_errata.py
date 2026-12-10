"""Opt-in CLI tests using the retained inputs staged by the F4 runbook."""

import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys

import pytest


ROOT = Path(__file__).resolve().parents[2]
SCRIPT = ROOT / "scripts" / "check_f4_custodes_printed_errata.py"
MANIFEST = ROOT / "scripts" / "f4_custodes_printed_errata_sources.json"
RECEIPT = "custodes-printed-errata.json"


def run(stage):
    return subprocess.run(
        [sys.executable, "-I", "-X", "utf8", "-B", str(SCRIPT), "--stage", str(stage)],
        capture_output=True, text=True, encoding="utf-8", check=False,
    )


@pytest.fixture
def stage(tmp_path):
    source_stage = Path(os.environ["F4_CUSTODES_ERRATA_STAGE"])
    staged = tmp_path / "stage"
    for source in json.loads(MANIFEST.read_bytes())["sources"].values():
        destination = staged / source["path"]
        destination.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(source_stage / source["path"], destination)
    return staged


def snapshot(stage):
    return {path.relative_to(stage): hashlib.sha256(path.read_bytes()).hexdigest()
            for path in stage.rglob("*") if path.is_file() and path.name != RECEIPT}


def test_prepares_only_the_two_current_corrections_and_preserves_inputs(stage):
    before = snapshot(stage)
    result = run(stage)
    assert result.returncode == 0, result.stderr
    receipt_path = stage / RECEIPT
    first = receipt_path.read_bytes()
    receipt = json.loads(first)
    assert receipt["ready_to_apply"] is False
    enhancement, leader = receipt["entries"]
    assert (enhancement["id"], enhancement["parent_id"], enhancement["points"]) == (
        "000008930003", "000000863", 30,
    )
    assert enhancement["parent"] == "Auric Champions"
    assert enhancement["points_sources"] == [
        {"source": source, "ordinal": 4} for source in ("f3-mfm-raw", "f3-mfm-cache", "f3-db")
    ]
    assert enhancement["stored_current"] is None
    assert enhancement["stored_parent"]["name_en"] == "Assemblage of Might"
    collision = enhancement["stored_id_collision"]
    assert (collision["id"], collision["name"], collision["detachment_id"], collision["cost"]) == (
        "000008930003", "Inspirational Exemplar", "000000863", 10,
    )
    assert "no longer Battle-shocked" in collision["description"]
    assert enhancement["collision_points_source"] == {"source": "oct3-mfm-raw", "ordinal": 1}
    assert "enhancement_id_lifecycle_decision" in enhancement["unmet_dependencies"]
    assert (enhancement["historical"]["id"], enhancement["historical"]["detachment_id"],
            enhancement["historical"]["detachment_name"], enhancement["historical"]["cost"]) == (
        "000009987002", "000001029", "Lions of the Emperor", 25,
    )
    assert enhancement["historical"]["description"].endswith("its full wounds remaining.")
    assert enhancement["historical_sources"] == [{"source": "pack-en", "page": 5},
                                                 {"source": "pack-zh", "page": 5}]
    assert enhancement["historical_points_source"] == {"source": "oct3-mfm-raw", "ordinal": 7}
    assert "Once per battle, per army" in enhancement["correction"]["en"]["quote"]
    assert "3 wounds remaining" in enhancement["correction"]["en"]["quote"]
    assert "每支军队，每场战斗限一次" in enhancement["correction"]["zh"]["quote"]
    assert "3 点剩余耐" in enhancement["correction"]["zh"]["quote"]
    assert "current_enhancement_carrier" in enhancement["unmet_dependencies"]

    assert (leader["id"], leader["name"], leader["rule"]) == (
        "000001449", "Shield-Captain on Dawneagle Jetbike", "Leader",
    )
    assert "Add ‘Leader’" in leader["correction"]["en"]["quote"]
    assert "领袖" in leader["correction"]["zh"]["quote"]
    assert leader["stored_datasheet"]["leader_footer"] == ""
    assert "/wh40k10ed/" in leader["stored_datasheet"]["link"]
    assert leader["stored_named_abilities"] == []
    assert leader["attachment_tables"] == []
    assert leader["bodyguards"] == [
        {"name": "Vertus Praetors", "mirror_id": "000001454", "stored_card_present": True},
        {"name": "Gyrfalcon Jetbike Sodality", "mirror_id": "000004257", "stored_card_present": False},
    ]
    assert {"current_dawneagle_card", "attachment_carrier", "current_gyrfalcon_card"} <= set(
        leader["unmet_dependencies"]
    )
    for entry in receipt["entries"]:
        assert entry["status"] == "verified_source_blocked_on_carriers"
        for lang in ("en", "zh"):
            ref = entry["correction"][lang]
            assert (ref["source"], ref["page"]) == (f"update-{lang}", 1)
            source = receipt["sources"][ref["source"]]
            assert (source["authority"], source["language"], source["revision"]) == ("official_errata", lang, "1.0")
            assert (source["catalogue_date"], source["printed_date"], source["effective_date"]) == (
                "2026-10-14", None, None,
            )
        assert all(receipt["sources"][ref["source"]]["authority"] == "community_mirror"
                   for ref in entry["mirror_identity_sources"])

    assert snapshot(stage) == before
    receipt_path.unlink()
    result = run(stage)
    assert result.returncode == 0, result.stderr
    assert receipt_path.read_bytes() == first
    assert snapshot(stage) == before


@pytest.mark.parametrize("source", ["update-en", "update-zh", "f3-mfm-raw", "f3-mfm-cache", "f3-db",
                                    "carrier-review", "Datasheets_leader"])
def test_input_drift_fails_before_creating_receipt(stage, source):
    path = stage / json.loads(MANIFEST.read_bytes())["sources"][source]["path"]
    with path.open("ab") as stream:
        stream.write(b"\n")
    before = snapshot(stage)
    result = run(stage)
    assert result.returncode == 2
    assert f"hash mismatch: {source}" in result.stderr
    assert not (stage / RECEIPT).exists()
    assert snapshot(stage) == before


def test_preserves_existing_receipt(stage):
    receipt = stage / RECEIPT
    receipt.write_bytes(b"previous receipt\n")
    before = snapshot(stage)
    result = run(stage)
    assert result.returncode == 2
    assert "receipt already exists" in result.stderr
    assert receipt.read_bytes() == b"previous receipt\n"
    assert snapshot(stage) == before
