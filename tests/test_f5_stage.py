import json
import shutil
from pathlib import Path

import pytest

from db_compile.f5_stage import stage_reviewed_f5
from db_compile.source_reconcile import default_manifest


ROOT = Path(__file__).resolve().parents[1]


def test_f5_export_keeps_the_default_inputs_and_declares_coverage_separately(tmp_path):
    source = ROOT / "dsl_payloads"
    before = {p.name: p.read_bytes() for p in source.glob("*.json")}
    default = default_manifest()
    dest = tmp_path / "staged"
    stage_reviewed_f5(dest, source)
    after = {p.name: p.read_bytes() for p in (dest / "dsl_payloads").glob("*.json")}

    assert before.keys() == after.keys()
    assert {name for name, raw in before.items() if raw != after[name]} == {
        "admech.json", "sororitas.json",
    }
    assert before == {p.name: p.read_bytes() for p in source.glob("*.json")}
    revisions = json.loads((dest / "source-reconcile.json").read_bytes())["revisions"]
    assert [revisions[0], revisions[-1]] == default["revisions"]
    assert default_manifest() == default
    patches = revisions[1]["patches"] + revisions[2]["patches"]
    assert len(patches) == 307
    assert sum(len(patch["to"]) for patch in patches) == 419

    delta = json.loads((dest / "coverage-delta.json").read_bytes())
    record, = delta["manifest"]["records"]
    assert delta["expected_records"] == [None]
    assert record["identity"]["unit_id"] == "000004174"
    assert record["body"]["status"] == "newer_full_unavailable"
    assert record["body"]["scope"] == []
    assert record["points"]["status"] == "current_published"

    with pytest.raises(FileExistsError):
        stage_reviewed_f5(dest, source)
    assert after == {p.name: p.read_bytes() for p in (dest / "dsl_payloads").glob("*.json")}


def test_drifted_default_dsl_entry_blocks_export(tmp_path):
    source = tmp_path / "default-dsl"
    source.mkdir()
    for name in ("admech.json", "sororitas.json"):
        shutil.copyfile(ROOT / "dsl_payloads" / name, source / name)
    path = source / "sororitas.json"
    payload = json.loads(path.read_bytes())
    entry, = [e for e in payload["entries"] if e["id"] == "det000009028"]
    entry["not_modeled_notes_zh"] = ["deliberate drift"]
    path.write_text(json.dumps(payload), encoding="utf-8")

    dest = tmp_path / "staged"
    with pytest.raises(ValueError, match="Default DSL entry has drifted"):
        stage_reviewed_f5(dest, source)
    assert not dest.exists()
