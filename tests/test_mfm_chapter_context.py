"""Chapter price projection and receipt checks on synthetic SQLite rows."""
import json
import sqlite3
from contextlib import closing

import pytest

from db_compile import mfm, mfm_sync
from db_compile.mfm_source import write_ledger
from tests.roster_fixtures import create_schema, insert_unit

BT_IDS = tuple(f"91000000{i}" for i in range(6))
GENERIC_IDS = tuple(f"92000000{i}" for i in range(6))
NAMES = ("Fixture Carrier", "Fixture Lancer", "Fixture Valiant", "Fixture Reaper",
         "Fixture Executioner", "Fixture Hauler")
BASE = (75, 155, 150, 160, 250, 180)
REPEAT = (90, 175, 170, 180, 275, 210)
GENERIC_BASE = (75, 145, 140, 160, 245, 180)
GENERIC_REPEAT = (90, 165, 155, 180, 265, 210)
CHAPTER_SHA = "b" * 64
SLUGS = ("space-marines", "black-templars", "blood-angels", "dark-angels", "space-wolves", "deathwatch")
UNIQUE_DETACHMENT = "fixture-household"
SHARED_DETACHMENTS = ("fixture-brethren", "fixture-operative")


def _source_page(slug):
    chapter = slug == "black-templars"
    base, repeat = (BASE, REPEAT) if chapter else (GENERIC_BASE, GENERIC_REPEAT)
    rows = []
    for index, (name, first, later) in enumerate(zip(NAMES, base, repeat)):
        first_tier = "YOUR 1ST TO 3RD UNITS COST" if index == 0 else "YOUR 1ST TO 2ND UNITS COST"
        repeat_tier = "YOUR 4TH + UNIT COSTS" if index == 0 else "YOUR 3RD + UNIT COSTS"
        prices = [(first_tier, "1 model", first), (repeat_tier, "1 model", later)]
        if chapter:
            prices.append((repeat_tier, "per Multi-melta", 15))
        if index == 0:
            prices.append((repeat_tier, "per Orbital Comms Array", 5))
        if index == 4 and not chapter:
            prices.append((repeat_tier, "per Heavy Laser Destroyer", 5))
        rows.extend({"kind": "unit", "unit": name.upper(), "section": "UNITS",
                     "tier": tier, "models": desc, "cost": cost} for tier, desc, cost in prices)
    shared = ["Shared Brethren", "Shared Operative"] if slug in SLUGS[:2] else []
    unique = {"black-templars": ["Marshal Household"], "blood-angels": ["Angelic Host"]}
    return {"url": "https://example.invalid/en/" + slug,
            "sha256": CHAPTER_SHA if chapter else "a" * 64, "rows": rows,
            "detachments": [{"name": name, "dp": 1, "disposition": []}
                            for name in shared + unique.get(slug, [])]}


@pytest.fixture
def chapter_db(tmp_path):
    path = tmp_path / "chapter.sqlite"
    snapshot = {"fetched_at": "2026-09-30T12:00:00Z",
                "pages": {slug: _source_page(slug) for slug in SLUGS}}
    factions = mfm_sync.operational_factions(snapshot)
    with closing(sqlite3.connect(path)) as conn, conn:
        create_schema(conn)
        conn.execute("INSERT INTO factions(id,name) VALUES('SM','Space Marines')")
        # Both sets of canonical rows start with the generic projection. The
        # independent ledger also has the exact chapter prices and receipts.
        for generic_id, chapter_id, name, base in zip(GENERIC_IDS, BT_IDS, NAMES, GENERIC_BASE):
            points = {"items": [{"line": "1", "desc": "1 model", "cost": base}],
                      "points": base, "mfm": {"fetched_at": snapshot["fetched_at"],
                      "current": True, "source_url": mfm.MFM_BASE,
                      "tiers": expected_rows(factions, "space-marines", name)}}
            insert_unit(conn, generic_id, name, "SM", ["Adeptus Astartes"], points=points)
            insert_unit(conn, chapter_id, name, "SM", ["Adeptus Astartes", "Black Templars"],
                        points=points)
            conn.execute("INSERT INTO weapons(id,unit_id,name_en) VALUES(?,?,'Free cannon')",
                         (chapter_id + "-free", chapter_id))
        conn.executemany(
            "INSERT INTO enhancements(id,faction_id,detachment_id,detachment_name,name,cost) "
            "VALUES(?,'SM',?,?, 'Fixture Enhancement', 10)", [
                ("household", UNIQUE_DETACHMENT, "Nonmatching Household"),
                ("miracle", "fixture-miracle", "Nonmatching Miracle"),
                ("brethren", SHARED_DETACHMENTS[0], "Shared Brethren"),
                ("operative", SHARED_DETACHMENTS[1], "Shared Operative"),
            ])
        write_ledger(conn, snapshot)
        conn.execute("""CREATE TABLE official_mfm_detachments (
            faction_slug TEXT, name TEXT, dp INTEGER, disposition_json TEXT,
            source_url TEXT, fetched_at TEXT, PRIMARY KEY(faction_slug,name))""")
        conn.executemany("INSERT INTO official_mfm_detachments VALUES (?,?,?,?,?,?)", [
            (slug, card["name"], card["dp"], json.dumps(card["disposition"]),
             page["url"], snapshot["fetched_at"])
            for slug, page in snapshot["pages"].items() for card in page["detachments"]
        ])
    return path, {slug: factions[slug] for slug in SLUGS[:2]}, snapshot


def records(path):
    with closing(sqlite3.connect(path)) as conn:
        return dict(conn.execute("SELECT id,points_json FROM units"))


def all_tables(path):
    with closing(sqlite3.connect(path)) as conn:
        return {name: conn.execute('SELECT * FROM "' + name + '" ORDER BY rowid').fetchall()
                for name, in conn.execute("SELECT name FROM sqlite_master WHERE type='table'")}


def expected_rows(factions, slug, name):
    return [{"tier": t, "models": n, "cost": p} for u, t, n, p in factions[slug]
            if u.casefold() == name.casefold()]


def test_check_detects_chapter_prices_despite_generic_convergence(chapter_db):
    path, factions, _ = chapter_db
    report = mfm.check_points(path, factions)
    assert {(r["unit"], r["mfm"]) for r in report["diffs"]} == {
        ("Fixture Lancer", 155), ("Fixture Valiant", 150), ("Fixture Executioner", 250)}


@pytest.mark.parametrize("reverse", [False, True])
def test_six_exact_chapter_tiers_preserve_generic_and_complete_ledger(chapter_db, reverse):
    path, factions, snapshot = chapter_db
    if reverse:
        factions = dict(reversed(list(factions.items())))
    before = records(path)
    tables = all_tables(path)
    assert len(tables["official_mfm_points"]) == sum(
        len(page["rows"]) for page in snapshot["pages"].values())
    mfm.apply_points(path, factions, fetched_at=snapshot["fetched_at"])
    after = records(path)
    for uid, name, base, repeat in zip(BT_IDS, NAMES, BASE, REPEAT):
        data = json.loads(after[uid])
        assert data["points"] == base
        assert data["items"] == [dict(json.loads(before[uid])["items"][0], cost=base)]
        assert data["mfm"]["tiers"] == expected_rows(factions, "black-templars", name)
        assert data["mfm"]["tiers"][1]["cost"] == repeat
        assert data["mfm"]["source_slug"] == "black-templars"
        assert data["mfm"]["source_url"].endswith("/en/black-templars")
        assert data["mfm"]["source_sha256"] == CHAPTER_SHA
        assert data["mfm"]["source_section"] == "UNITS"
    assert {uid: value for uid, value in after.items() if uid not in BT_IDS} == {
        uid: value for uid, value in before.items() if uid not in BT_IDS}
    for uid, name in zip(GENERIC_IDS, NAMES):
        assert json.loads(after[uid])["mfm"]["tiers"] == expected_rows(factions, "space-marines", name)
    report = mfm.check_points(path, factions)
    assert report["compared"] == report["agree"] == 12
    assert not report["diffs"]
    assert not report["db_context_diffs"]
    second = mfm.apply_points(path, factions, fetched_at=snapshot["fetched_at"])
    assert second["units_updated"] == 0
    assert records(path) == after
    assert {k: v for k, v in all_tables(path).items() if k != "units"} == {
        k: v for k, v in tables.items() if k != "units"}
    with closing(sqlite3.connect(path)) as conn:
        columns = [r[1] for r in conn.execute("PRAGMA table_info(units)")]
    id_index, points_index = columns.index("id"), columns.index("points_json")
    expected_units = []
    for row in tables["units"]:
        updated = list(row)
        if row[id_index] in BT_IDS:
            updated[points_index] = after[row[id_index]]
        expected_units.append(tuple(updated))
    assert all_tables(path)["units"] == expected_units


@pytest.mark.parametrize("keywords", [
    None,
    ["Adeptus Astartes", "Black Templars", "Blood Angels"],
    ["Adeptus Astartes", "Unknown Chapter"],
    ["Black Templars"], ["Adeptus Astartes", "Black Templars", "Agents of the Imperium"],
])
def test_uncertain_chapter_is_explicitly_unmatched(chapter_db, keywords):
    path, factions, snapshot = chapter_db
    with closing(sqlite3.connect(path)) as conn, conn:
        conn.execute("UPDATE units SET keywords_json=? WHERE id=?",
                     (None if keywords is None else json.dumps({"faction_keywords": keywords}), BT_IDS[1]))
    before = records(path)[BT_IDS[1]]
    result = mfm.apply_points(path, factions, fetched_at=snapshot["fetched_at"])
    assert records(path)[BT_IDS[1]] == before
    assert BT_IDS[1] in {row["id"] for row in result["context_unmatched"]}
    assert BT_IDS[1] in {row["id"] for row in mfm.check_points(path, factions)["context_unmatched"]}


def test_check_detects_missing_paid_option_even_when_base_matches(chapter_db):
    path, factions, snapshot = chapter_db
    mfm.apply_points(path, factions, fetched_at=snapshot["fetched_at"])
    with closing(sqlite3.connect(path)) as conn, conn:
        data = json.loads(records(path)[BT_IDS[0]])
        data["mfm"]["tiers"] = [r for r in data["mfm"]["tiers"] if r["models"] != "per Multi-melta"]
        conn.execute("UPDATE units SET points_json=? WHERE id=?", (json.dumps(data), BT_IDS[0]))
    report = mfm.check_points(path, factions)
    assert not report["diffs"]
    assert BT_IDS[0] in {r["id"] for r in report["db_context_diffs"]}


class CancelledProjection(BaseException):
    """Controlled cancellation, deliberately outside Exception."""


@pytest.mark.parametrize("failure", [RuntimeError, CancelledProjection])
def test_direct_late_projection_failure_rolls_back_exact_copy(chapter_db, monkeypatch, failure):
    from db_compile import point_tiers

    path, factions, snapshot = chapter_db
    before = path.read_bytes()
    original = point_tiers.minimum_unit_cost
    calls = 0

    def cancel_after_prior_update(items):
        nonlocal calls
        calls += 1
        if calls == 4:
            raise failure("controlled late projection failure")
        return original(items)

    monkeypatch.setattr(point_tiers, "minimum_unit_cost", cancel_after_prior_update)
    with pytest.raises(failure, match="controlled late"):
        mfm.apply_points(path, factions, fetched_at=snapshot["fetched_at"])
    assert calls == 4
    assert path.read_bytes() == before


@pytest.mark.parametrize("failure", [RuntimeError, CancelledProjection])
def test_snapshot_late_failure_rolls_back_all_tables(chapter_db, monkeypatch, failure):
    from db_compile import mfm_sync

    path, _, snapshot = chapter_db
    before = path.read_bytes()

    def cancel_after_all_writes(*args, **kwargs):
        raise failure("controlled late snapshot failure")

    monkeypatch.setattr(mfm_sync, "verify_ledger", cancel_after_all_writes)
    with pytest.raises(failure, match="controlled late"):
        mfm_sync.apply_snapshot(path, snapshot)
    assert path.read_bytes() == before


def test_keyword_order_does_not_change_chapter_identity(chapter_db):
    path, factions, snapshot = chapter_db
    with closing(sqlite3.connect(path)) as conn, conn:
        conn.execute("UPDATE units SET keywords_json=? WHERE id=?", (
            json.dumps({"faction_keywords": ["Adeptus Astartes", "Black Templars"]}), BT_IDS[1]))
    mfm.apply_points(path, factions, fetched_at=snapshot["fetched_at"])
    assert json.loads(records(path)[BT_IDS[1]])["points"] == 155


def test_wrong_source_receipt_is_unmatched_not_generic_fallback(chapter_db):
    path, factions, snapshot = chapter_db
    factions["black-templars"] = [
        (u, t, n, p + 1 if u == "FIXTURE LANCER" and n == "1 model" else p)
        for u, t, n, p in factions["black-templars"]]
    before = records(path)[BT_IDS[1]]
    result = mfm.apply_points(path, factions, fetched_at=snapshot["fetched_at"])
    assert records(path)[BT_IDS[1]] == before
    assert BT_IDS[1] in {r["id"] for r in result["context_unmatched"]}


@pytest.mark.parametrize("drift", ["receipt", "identity"])
def test_authority_verification_rejects_chapter_context_drift(chapter_db, drift):
    from types import SimpleNamespace

    from db_compile.authority_rebuild import _verify_final
    from db_compile.mfm_source import write_ledger

    path, factions, snapshot = chapter_db
    snapshot["pages"] = {slug: {
        **page, "rows": [row for row in page["rows"]
                         if row["unit"].casefold() in {name.casefold() for name in NAMES}],
    } for slug, page in snapshot["pages"].items() if slug in factions}
    mfm.apply_points(path, factions, fetched_at=snapshot["fetched_at"])
    with closing(sqlite3.connect(path)) as conn:
        write_ledger(conn, snapshot)
        if drift == "receipt":
            data = json.loads(records(path)[BT_IDS[0]])
            data["mfm"]["source_sha256"] = "0" * 64
            conn.execute("UPDATE units SET points_json=? WHERE id=?", (json.dumps(data), BT_IDS[0]))
        else:
            conn.execute("UPDATE units SET keywords_json='{}' WHERE id=?", (BT_IDS[0],))
        with pytest.raises(ValueError, match="MFM projection did not converge"):
            _verify_final(conn, SimpleNamespace(db=path), snapshot, [], None, None)
