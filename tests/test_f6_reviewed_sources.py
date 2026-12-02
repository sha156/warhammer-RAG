import json
import sqlite3
from contextlib import closing
from copy import deepcopy
from pathlib import Path

from db_compile import authority_rebuild, blacklibrary_identity, source_reconcile
from db_compile.aliases import load_alias_expansions
from db_compile.entity_resolver import EntityResolver
from db_compile.mfm_sync import _enhancements
from db_compile.schema import ALL_DDL
from db_compile.source_archive import project_deleted_details
from db_compile.update import UpdateConfig, stage_retired_aliases
from wiki_engine.entity_pages import render_enhancement


def test_historical_spelling_preserves_faction_collision_and_display_names(tmp_path):
    db = tmp_path / "identity.sqlite"
    units = [
        ("000001364", "Stormtalon Gunship", "风暴爪炮艇（即将传奇）", "GK"),
        ("000001190", "Stormtalon Gunship", "风暴爪炮艇", "SM"),
        ("000002532", "Corsair Voidscarred", "虚空创痕海盗", "AE"),
    ]
    with closing(sqlite3.connect(db)) as conn, conn:
        for ddl in ALL_DDL:
            conn.execute(ddl)
        conn.executemany("INSERT INTO units (id,name_en,name_zh,faction_id) VALUES (?,?,?,?)", units)
        conn.executemany("INSERT INTO datasheets (id,name,faction_id) VALUES (?,?,?)",
                         [(cid, english, faction) for cid, english, _, faction in units])
        conn.execute("INSERT INTO aliases VALUES ('风暴爪炮艇','000001190','zh','blackforum')")
    cfg = UpdateConfig(db=db, offline=True)
    assert stage_retired_aliases(cfg).detail["inserted"] == 2
    assert stage_retired_aliases(cfg).detail["inserted"] == 0

    resolver = EntityResolver(db_path=db)
    assert resolver.resolve("风暴爪炮艇").confidence == "ambiguous"
    assert resolver.resolve("风暴爪炮艇 (GK)").canonical_id == "000001364"
    assert resolver.resolve("风暴爪炮艇 (SM)").canonical_id == "000001190"
    assert resolver.resolve("虚空裂痕海盗").canonical_id == "000002532"
    assert "风暴爪炮艇" not in load_alias_expansions(db)
    with closing(sqlite3.connect(db)) as conn:
        assert set(conn.execute("SELECT id,name_en,name_zh,faction_id FROM units")) == set(units)


def test_dreadherder_preview_uses_official_mfm_price(tmp_path):
    db = tmp_path / "preview.sqlite"
    manifests = authority_rebuild._manifests(UpdateConfig(db=db, offline=True))
    assert all(row["key"].get("id") != "official-preview-ork-dreadherder"
               for row in manifests[0]["patches"])
    patch, = [row for manifest in manifests for row in manifest["patches"]
              if row["key"].get("id") == "official-preview-ork-dreadherder"]
    assert "cost" not in patch["to"]
    assert patch["source"]["published"] == "2026-08-21"
    with closing(sqlite3.connect(db)) as conn, conn:
        for ddl in ALL_DDL:
            conn.execute(ddl)
    assert source_reconcile.apply_patches(db, {"patches": [patch]})["inserted"] == 1
    with closing(sqlite3.connect(db)) as conn, conn:
        _enhancements(conn, {"pages": {"orks": {"rows": [
            {"kind": "enhancement", "unit": "Dread Mob", "models": "Dreadherder", "cost": 30},
        ]}}}, apply=True)
        conn.row_factory = sqlite3.Row
        row = conn.execute("SELECT * FROM enhancements").fetchone()
        cost, text = row["cost"], row["description"]
        assert cost == 30
        assert "[Official preview, 2026-08-21;" in text
        assert "That unit’s attacks can re-roll hit rolls of 1 until the end of the turn." in text
        page, _ = render_enhancement(row, "兽人", {})
        assert page.fm.cost == 30
        assert "## 携带限制\n\nBIG MEK model only." in page.body


def test_unverified_imperial_space_marine_detail_cannot_bypass_the_source_binding():
    record = {"id": 2904, "name_en": "Imperial Space Marine", "faction_zh": "星际战士"}
    assert blacklibrary_identity.quarantined_detail(record)
    assert blacklibrary_identity.scoped_detail_ids(record, ["000000148"], {"000000148": "SM"}) == []


def test_snapshot_retention_preserves_exact_previous_identity_and_rejects_drift():
    cases = json.loads((Path(__file__).parent / "fixtures/blacklibrary_rebuild_bindings.json")
                       .read_text("utf-8"))
    record = deepcopy(cases[0]["record"])
    record["provenance"] = {
        "status": "retained_previous_cache", "snapshot": "f6-test",
        "reason": "failed", "authority": "third_party_community_source",
        "previous": record["provenance"],
    }
    assert not blacklibrary_identity.quarantined_detail(record)
    record["detail"] = {"能力": [{"name": "Changed body"}]}
    assert blacklibrary_identity.quarantined_detail(record)


def test_snapshot_retention_preserves_archived_raw_record(tmp_path):
    db = tmp_path / "archive.sqlite"
    db.touch()
    original = {"id": 6, "name_zh": "马涅乌斯卡尔加（已删除）",
                "provenance": {"status": "verified_capture"}}
    retained = dict(original, provenance={
        "status": "retained_previous_cache", "snapshot": "f6-test",
        "reason": "absent_from_inventory", "authority": "third_party_community_source",
        "previous": original["provenance"],
    })
    project_deleted_details(db, [retained])
    with closing(sqlite3.connect(db)) as conn:
        raw, = conn.execute("SELECT raw_json FROM source_archived_units").fetchone()
    assert json.loads(raw) == original
