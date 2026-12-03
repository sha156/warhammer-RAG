import hashlib
import json
from pathlib import Path
import subprocess
import sys


SCRIPT = Path(__file__).resolve().parents[1] / "scripts" / "audit_f4_custodes_sources.py"


def _pin(root, name, data, **metadata):
    path = root / f"{name}.json"
    raw = json.dumps(data).encode()
    path.write_bytes(raw)
    return {
        "path": path.name,
        "sha256": hashlib.sha256(raw).hexdigest(),
        "reference": f"Fixture {name}",
        "authority": "fixture",
        "edition": "11e",
        "mode": "matched_play",
        **metadata,
    }


def _run(tmp_path, manifest):
    source = tmp_path / "sources.json"
    source.write_text(json.dumps(manifest), encoding="utf-8")
    return subprocess.run(
        [sys.executable, str(SCRIPT), "--manifest", str(source),
         "--out", str(tmp_path / "audit.json")],
        capture_output=True, text=True, encoding="utf-8", check=False,
    )


def test_sources_reject_capture_date_as_effective_date(tmp_path):
    manifest = {"version": 1, "sources": {"printed-update": _pin(
        tmp_path, "printed-update", {"printed_version": "1.0", "printed_date": None},
        captured_at="2026-11-29T12:00:00Z", catalogue_date="2026-10-14",
        effective_date="2026-11-29", effective_date_basis="capture",
    )}}
    result = _run(tmp_path, manifest)
    assert result.returncode == 2
    assert "effective date requires printed or explicitly announced evidence" in result.stderr
    assert not (tmp_path / "audit.json").exists()


def test_coverage_requires_reverse_match(tmp_path):
    gauntlets = "Aquilon Terminators with Solarite Power Gauntlets"
    talons = "Aquilon Terminators with Solarite Power Talons"
    # Talons have a full card. A Gauntlets heading and Talons' body cannot bind Gauntlets.
    mirror = {
        "Datasheets": [
            {"id": "A", "name": gauntlets, "faction_id": "AC", "mode": "matched_play",
             "loadout": "Gauntlets", "source_line": 2},
            {"id": "B", "name": talons, "faction_id": "AC", "mode": "matched_play",
             "loadout": "Talons", "source_line": 3},
        ],
        "Datasheets_models": [
            {"datasheet_id": "B", "name": "Aquilon", "M": "5", "T": "7", "Sv": "2", "W": "4",
             "Ld": "6", "OC": "2", "source_line": 2},
        ],
        "Datasheets_unit_composition": [
            {"datasheet_id": "B", "description": "3 Aquilon", "source_line": 2},
        ],
        "Datasheets_wargear": [
            {"datasheet_id": "B", "name": "Talons", "range": "Melee", "type": "Melee", "A": "4",
             "BS_WS": "2", "S": "6", "AP": "-2", "D": "2", "source_line": 2},
        ],
        "Datasheets_abilities": [
            {"datasheet_id": "B", "name": "Core", "description": "Rule", "source_line": 2},
        ],
        "Datasheets_keywords": [
            {"datasheet_id": "B", "keyword": "Infantry", "source_line": 2},
        ],
    }
    points = {"rows": [{"kind": "unit", "unit": gauntlets.upper(), "ordinal": 0,
                        "section": "UNITS", "tier": "YOUR 1ST UNIT COST",
                        "models": "3 models", "cost": 200}], "detachments": []}
    manifest = {"version": 1, "sources": {
        "prior": _pin(tmp_path, "prior", {"units": []}),
        "mirror": _pin(tmp_path, "mirror", mirror),
        "mfm": _pin(tmp_path, "mfm", points),
        "gaps": _pin(tmp_path, "gaps", {"unbound_new_units": [
            {"mfm_title": gauntlets, "mfm_ordinals": [0]},
        ]}),
    }}
    result = _run(tmp_path, manifest)
    assert result.returncode == 0, result.stderr
    audit = json.loads((tmp_path / "audit.json").read_text(encoding="utf-8"))
    assert [(row["name"], row["status"]) for row in audit["gaps"]] == [(gauntlets, "no_evidence")]
    reverse = {row["id"]: row for row in audit["units"]["mirror_to_mfm"]}
    assert reverse["A"]["body_status"] == "no_evidence"
    assert reverse["B"]["body_status"] == "verified"
    assert reverse["B"]["points_status"] == "no_evidence"
    assert reverse["B"]["points"] == []

    (tmp_path / "audit.json").unlink()
    with (tmp_path / "mirror.json").open("ab") as stream:
        stream.write(b" ")
    result = _run(tmp_path, manifest)
    assert result.returncode == 2
    assert "hash mismatch" in result.stderr
    assert not (tmp_path / "audit.json").exists()
