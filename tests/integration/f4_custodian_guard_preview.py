"""Run explicitly with F4_CUSTODIAN_GUARD_STAGE set to the retained input directory."""

import hashlib
import json
import os
from pathlib import Path
import shutil

import pytest

from scripts.stage_f4_custodian_guard_preview import RECEIPT, SOURCES, stage_preview


@pytest.fixture
def stage(tmp_path):
    original = Path(os.environ["F4_CUSTODIAN_GUARD_STAGE"])
    for filename, _ in SOURCES.values():
        shutil.copyfile(original / filename, tmp_path / filename)
    return tmp_path


def test_stages_only_the_reviewed_preview_and_points(stage):
    before = {path.name: hashlib.sha256(path.read_bytes()).hexdigest() for path in stage.iterdir()}
    output = stage_preview(stage)
    receipt = json.loads(output.read_bytes())
    assert receipt["status"] == "official_public_preview"
    assert receipt["ready_to_apply"] is False
    assert receipt["effective_date"] is None
    assert receipt["title"] == "Custodian Guard Sodality"
    assert receipt["language"] == "en"
    assert receipt["card"]["profile"] == {
        "M": '8"', "T": 7, "Sv": "2+", "W": 5, "Ld": "5+", "OC": 3, "InvSv": "4+",
    }
    assert receipt["card"]["abilities"]["Impenetrable Defence"]["excluded_targets"] == ["Monster", "Vehicle"]
    assert receipt["card"]["wargear_option"] == {"name": "Vexilla", "max_models": 1}
    assert [row["cost"] for row in receipt["points"]["rows"]] == [240, 270]
    assert receipt["identity"]["id"] == "000004251"
    assert receipt["identity"]["authority"] == "community_mirror"
    assert set(path.name for path in stage.iterdir()) == before.keys() | {RECEIPT}
    assert before == {name: hashlib.sha256((stage / name).read_bytes()).hexdigest() for name in before}


@pytest.mark.parametrize("source", SOURCES)
def test_each_input_is_pinned(stage, source):
    filename, _ = SOURCES[source]
    with (stage / filename).open("ab") as stream:
        stream.write(b"drift")
    with pytest.raises(ValueError, match=f"hash mismatch: {source}"):
        stage_preview(stage)
    assert not (stage / RECEIPT).exists()


def test_refuses_to_replace_an_existing_receipt(stage):
    output = stage / RECEIPT
    output.write_bytes(b"existing receipt")
    with pytest.raises(ValueError, match="receipt already exists"):
        stage_preview(stage)
    assert output.read_bytes() == b"existing receipt"


def test_receipt_replays_byte_for_byte(stage):
    first = stage_preview(stage)
    second_stage = stage / "second"
    second_stage.mkdir()
    for filename, _ in SOURCES.values():
        shutil.copyfile(stage / filename, second_stage / filename)
    assert stage_preview(second_stage).read_bytes() == first.read_bytes()
