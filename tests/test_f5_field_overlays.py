import json
import subprocess
import sys
from pathlib import Path

from db_compile import source_reconcile


def test_reviewed_f5_chain_keeps_literal_official_values_and_later_preview():
    chains = source_reconcile.compile_revision_chain(
        source_reconcile.reviewed_f5_manifest()["revisions"]
    )
    final = {(chain.table, chain.key): chain.states[-1] for chain in chains}

    assert final["stratagems", (("id", "000009038003"),)]["cp_cost"] == "2"
    assert final["weapons", (("id", "000004123_w2"),)]["a"] == "D3+6"
    assert final["models", (("name", "Khorne Berzerkers"), ("unit_id", "000002627"))]["t"] == "5"
    assert final["weapons", (("id", "000000871_w1"),)]["keywords_json"] == (
        '["anti-infantry 2+, blast 2, torrent"]'
    )
    preview = final["enhancements", (("id", "official-preview-ork-dreadherder"),)]
    assert preview["name"] == "Dreadherder"


def test_f5_is_staged_and_excludes_historical_cards():
    baseline = source_reconcile.default_manifest()["revisions"]
    bootstrap, september, october, preview = source_reconcile.reviewed_f5_manifest()["revisions"]
    assert [bootstrap, preview] == baseline
    assert [september["source_date"], october["source_date"]] == ["2026-09-30", "2026-10-14"]
    patches = september["patches"] + october["patches"]
    assert len(patches) == 307
    assert all("adeptus_custodes" not in patch["source"]["url"] for patch in patches)
    assert {"000002768", "000000759", "000000567", "000001199", "000002068", "000004174"}.isdisjoint(
        value for patch in patches for value in patch["key"].values()
    )


def test_reviewed_agents_storm_bolter_cites_current_page():
    revisions = source_reconcile.reviewed_f5_manifest()["revisions"]
    patch = next(patch for revision in revisions for patch in revision["patches"]
                 if patch["key"] == {"id": "000003813_w4"})

    assert patch["source"]["page"] == 8
    assert patch["source"]["sha256"] == "20c3e1c3f64bf34c875a3f98ae38046c203cbd5fd755ff3381562d24d6446b29"
    assert patch["to"] == {"s": "5", "ap": "-1"}


def test_october_updates_preserve_english_timing_and_faq_scope():
    october = source_reconcile.reviewed_f5_manifest()["revisions"][2]
    by_id = {patch["key"]["id"]: patch for patch in october["patches"] if "id" in patch["key"]}

    desperate = by_id["000009028"]
    assert desperate["to"]["rule_text"].startswith("At the start of your Command phase")
    assert "until the start of your next Command phase" in desperate["to"]["rule_text"]
    assert "additional_sources" not in desperate  # Chinese page presents contradictory timings.
    assert "at the start of your turn" in by_id["000002063_a2"]["to"]["text_zh"]
    assert "BATTLECLADE" not in by_id["fp11e-admech-luminen-s2"]["to"]["text_zh"]
    guided = by_id["000009746006"]["to"]["text_zh"]
    assert "is selected to make a fall-back move" in guided
    assert "re-roll hazard rolls" in guided and "Desperate Escape" not in guided
    faq = by_id["000004210_a1"]
    assert faq["to"]["text_zh"].startswith(faq["from"]["text_zh"] + "<br><br>FAQ — Icon of War:")
    assert faq["source"]["page"] == 19


def test_export_reviewed_f5_is_read_only(tmp_path):
    script = Path(source_reconcile.__file__)
    command = [sys.executable, str(script), "--export-reviewed-f5"]
    exported = subprocess.check_output(command, cwd=tmp_path)
    assert json.loads(exported) == source_reconcile.reviewed_f5_manifest()
    assert list(tmp_path.iterdir()) == []

    db = tmp_path / "do-not-open.sqlite"
    result = subprocess.run([*command, "--db", str(db)], cwd=tmp_path, capture_output=True)
    assert result.returncode == 2
    assert b"cannot be combined" in result.stderr
    assert not db.exists()
