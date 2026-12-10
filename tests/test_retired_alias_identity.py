"""Retiring a spelling must not turn it into a different unit through fuzzy lookup."""
import json
import shutil
import sqlite3
from pathlib import Path

import pytest

from db_compile.entity_resolver import EntityResolver


# Observed on the actual filtered alias rebuild, not invented rule/name data.
RETARGETS = {
    "仇天使机甲": "000000908",
    "圣像旗手": "000002775",
    "天行者司战": "000000583",
    "携疱者": "000004113",
    "洒血鬼教徒": "000000512",
    "犀牛运兵车": "000002723",
    "瘟疫旗手": "000002775",
    "西多尼亚枪骑兵": "000003695",
    "豺狼邪教徒": "000003849",
    "轰轰飚速车": "000001539",
    "钢牛领主": "000000524",
}
ROOT = Path(__file__).resolve().parents[1]


def _resolver(tmp_path, pairs):
    terms = tmp_path / "terms.json"
    terms.write_text(json.dumps({"pairs": pairs}, ensure_ascii=False), encoding="utf-8")
    return EntityResolver(terms_path=terms)


def test_retired_spelling_does_not_become_a_nearby_unit(tmp_path):
    resolver = _resolver(tmp_path, [{"zh": "天行者司巫", "en": "Farseer Skyrunner",
                                    "canonical_id": "farseer", "book": "blacklibrary"}])
    result = resolver.resolve("天行者司战")
    assert result.canonical_id is None
    assert result.confidence == "none"
    assert result.candidates == []


def test_retained_exact_evidence_overrides_the_fuzzy_guard(tmp_path):
    resolver = _resolver(tmp_path, [{"zh": "天行者司战", "en": "Autarch Skyrunner",
                                    "canonical_id": "autarch", "book": "blacklibrary"}])
    assert resolver.resolve("天行者司战").canonical_id == "autarch"
    assert resolver.resolve("天行者司战").confidence == "exact"


def test_retained_normalized_exact_evidence_overrides_guard(tmp_path):
    resolver = _resolver(tmp_path, [{"zh": "天行者·司战", "en": "Autarch Skyrunner",
                                    "canonical_id": "autarch", "book": "blacklibrary"}])
    result = resolver.resolve("天行者司战")
    assert result.canonical_id == "autarch"
    assert result.confidence == "exact"


def test_explicit_community_mapping_overrides_guard(tmp_path):
    _resolver(tmp_path, [{"zh": "官方译名", "en": "Autarch Skyrunner",
                          "canonical_id": "autarch", "book": "blacklibrary"}])
    app = tmp_path / "app.py"
    app.write_text('UNIT_ALIASES = {"天行者司战": "Autarch Skyrunner"}\n', encoding="utf-8")
    resolver = EntityResolver(terms_path=tmp_path / "terms.json", app_path=app)
    assert resolver.resolve("天行者司战").canonical_id == "autarch"
    assert resolver.resolve("天行者司战").confidence == "exact"


def test_retired_separator_variant_cannot_escape_guard(tmp_path):
    resolver = _resolver(tmp_path, [{"zh": "天行者司巫", "en": "Farseer Skyrunner",
                                    "canonical_id": "farseer", "book": "blacklibrary"}])
    assert resolver.resolve("天行者·司战").canonical_id is None


def test_unrelated_typo_correction_is_preserved(tmp_path):
    resolver = _resolver(tmp_path, [{"zh": "影阳指挥官", "en": "Commander Shadowsun",
                                    "canonical_id": "shadowsun", "book": "blacklibrary"}])
    result = resolver.resolve("Commander Shadowsu")
    assert result.canonical_id == "shadowsun"
    assert result.confidence == "fuzzy"


_F12_TARGETS = [
    ("000000445", "R’varna Battlesuit", None, "TAU"),
    ("000000402", "Commander In Coldstar Battlesuit", "(XV86)冷星战斗服指挥官", "TAU"),
    ("000000589", "Guardian Defenders", "卫戍守护者", "AE"),
    ("000000631", "Phantom Titan", "幻影泰坦（疑似删除）", "AE"),
    ("000000658", "Reavers", "劫掠者", "DRU"),
    ("000002683", "Vigilant Squad", "警戒者小队", "AoI"),
    ("000000680", "Leman Russ Commander", "黎曼鲁斯指挥官", "AM"),
    ("000003892", "Rogal Dorn Commander", "罗格多恩指挥官", "AM"),
]


def _f12_db(tmp_path):
    db = tmp_path / "f12.sqlite"
    points = json.dumps({"mfm": {"current": True}}, ensure_ascii=False)
    with sqlite3.connect(db) as conn:
        conn.execute("CREATE TABLE units (id TEXT, name_en TEXT, name_zh TEXT, "
                     "faction_id TEXT, points_json TEXT)")
        conn.executemany("INSERT INTO units VALUES (?,?,?,?,?)",
                         [(cid, en, zh, faction, points)
                          for cid, en, zh, faction in _F12_TARGETS])
        conn.execute("CREATE TABLE datasheets (id TEXT, name TEXT, faction_id TEXT)")
        conn.executemany("INSERT INTO datasheets VALUES (?,?,?)",
                         [(cid, en, faction) for cid, en, _, faction in _F12_TARGETS])
        conn.execute("CREATE TABLE official_mfm_points (id TEXT)")
        conn.execute("CREATE TABLE unit_zh_detail (canonical_id TEXT, name_zh TEXT)")
        conn.execute("INSERT INTO unit_zh_detail VALUES ('000000631', '幻影泰坦（疑似删除）')")
        conn.execute("CREATE TABLE aliases (alias TEXT NOT NULL, canonical_id TEXT NOT NULL, "
                     "lang TEXT NOT NULL, source TEXT NOT NULL, "
                     "PRIMARY KEY (alias, lang, source))")
        conn.execute("INSERT INTO aliases VALUES ('警戒者小队', '000002683', 'zh', 'blackforum')")
    return db


_F12_FIRST_RUN = {"deleted": 0, "inserted": 7, "name_changes": 1,
                  "detail_name_changes": 1, "unmatched": []}


def test_f12_projection_restores_aliases_and_preserves_ambiguity(tmp_path):
    from db_compile.aliases import load_retired_aliases, load_zh_aliases
    from db_compile.retired_aliases import apply_retired_identity_projection

    db = _f12_db(tmp_path)
    before = sqlite3.connect(db).execute(
        "SELECT id,points_json FROM units ORDER BY id").fetchall()
    assert apply_retired_identity_projection(db) == _F12_FIRST_RUN

    resolver = EntityResolver(db_path=db)
    expected = {
        "XV107": "000000445",
        "XV107燃雨战斗服": "000000445",
        "冷星战斗服指挥官": "000000402",
        "幻影泰坦": "000000631",
        "警戒者小队": "000002683",
    }
    for query, canonical_id in expected.items():
        result = resolver.resolve(query)
        assert (result.canonical_id, result.confidence) == (canonical_id, "exact"), query
    result = resolver.resolve("坦克指挥官")
    assert result.canonical_id is None
    assert result.confidence == "ambiguous"
    assert set(result.candidates) == {
        "Leman Russ Commander (AM)", "Rogal Dorn Commander (AM)"
    }
    # The projection is a separate layer: the plain alias map keeps only the
    # pre-existing rows, and the projection keeps every reviewed target.
    assert load_zh_aliases(db) == {"警戒者小队": "000002683"}
    retired = load_retired_aliases(db)
    assert retired["坦克指挥官"] == ["000000680", "000003892"]
    assert retired["警戒者小队"] == ["000002683"]
    assert len(retired) == 6
    # Answer-key spellings never had an alias row, so F12 must not invent them.
    for query in ("守护者小队", "掠夺者小队"):
        assert query not in retired

    with sqlite3.connect(db) as conn:
        assert conn.execute(
            "SELECT name_zh FROM units WHERE id='000000631'").fetchone() == ("幻影泰坦",)
        assert conn.execute("SELECT name_zh FROM unit_zh_detail "
                            "WHERE canonical_id='000000631'").fetchone() == ("幻影泰坦",)
        assert conn.execute("SELECT id,points_json FROM units ORDER BY id").fetchall() == before


def test_f12_projection_is_idempotent(tmp_path):
    from db_compile.retired_aliases import apply_retired_identity_projection

    db = _f12_db(tmp_path)
    assert apply_retired_identity_projection(db) == _F12_FIRST_RUN
    first = db.read_bytes()
    assert apply_retired_identity_projection(db) == {
        "deleted": 0, "inserted": 0, "name_changes": 0,
        "detail_name_changes": 0, "unmatched": []}
    assert db.read_bytes() == first


def test_f12_projection_removes_stale_owned_rows(tmp_path):
    """A row written by an earlier projection (警戒者小队 → Guardian Defenders)
    is owned by this stage and must be withdrawn, leaving other sources alone."""
    from db_compile.retired_aliases import apply_retired_identity_projection

    db = _f12_db(tmp_path)
    with sqlite3.connect(db) as conn:
        conn.execute("INSERT INTO aliases VALUES "
                     "('警戒者小队', '000000589', 'zh', 'retired_identity:000000589')")
    report = apply_retired_identity_projection(db)
    assert (report["deleted"], report["inserted"]) == (1, 7)
    with sqlite3.connect(db) as conn:
        rows = conn.execute("SELECT canonical_id, source FROM aliases "
                            "WHERE alias='警戒者小队' ORDER BY source").fetchall()
    assert rows == [("000002683", "blackforum"),
                    ("000002683", "retired_identity:000002683")]


def test_f12_projection_skips_groups_whose_identity_changed(tmp_path):
    from db_compile.retired_aliases import apply_retired_identity_projection

    db = _f12_db(tmp_path)
    with sqlite3.connect(db) as conn:
        conn.execute("UPDATE units SET name_en='Something Else' WHERE id='000003892'")
    report = apply_retired_identity_projection(db)
    assert report["unmatched"] == ["坦克指挥官"]
    assert report["inserted"] == 5
    assert EntityResolver(db_path=db).resolve_retired_alias("坦克指挥官") is None


def test_load_retired_aliases_does_not_create_a_missing_database(tmp_path):
    from db_compile.aliases import load_retired_aliases

    missing = tmp_path / "missing.sqlite"
    assert load_retired_aliases(missing) == {}
    assert not missing.exists()


def test_alias_loaders_keep_rows_when_the_table_has_no_source_column(tmp_path):
    # Filtering on a missing column used to raise inside the loaders and drop
    # every Chinese alias silently (four agent-tool tests caught it).
    from db_compile.aliases import load_alias_expansions, load_retired_aliases, load_zh_aliases

    db = tmp_path / "legacy.sqlite"
    conn = sqlite3.connect(str(db))
    conn.executescript(
        "CREATE TABLE units(id TEXT,name_en TEXT,name_zh TEXT);"
        "CREATE TABLE aliases(alias TEXT,canonical_id TEXT,lang TEXT);"
        "INSERT INTO units VALUES('000010','Terminator Squad','终结者小队');"
        "INSERT INTO aliases VALUES('终结者部队','000010','zh');")
    conn.close()
    assert load_zh_aliases(db) == {"终结者部队": "000010"}
    assert load_alias_expansions(db) == {"终结者部队": "终结者小队 Terminator Squad"}
    assert load_retired_aliases(db) == {}


def test_zh_alias_loader_keeps_rows_whose_source_is_null(tmp_path):
    # `source NOT GLOB ?` is NULL for a NULL source, which would drop the row.
    from db_compile.aliases import load_alias_expansions, load_zh_aliases

    db = tmp_path / "nullable.sqlite"
    conn = sqlite3.connect(str(db))
    conn.executescript(
        "CREATE TABLE units(id TEXT,name_en TEXT,name_zh TEXT);"
        "CREATE TABLE aliases(alias TEXT,canonical_id TEXT,lang TEXT,source TEXT);"
        "INSERT INTO units VALUES('000010','Terminator Squad','终结者小队');"
        "INSERT INTO aliases VALUES('终结者部队','000010','zh',NULL);"
        "INSERT INTO aliases VALUES('旧终结者','000010','zh','retired_identity:000010');")
    conn.close()
    assert load_zh_aliases(db) == {"终结者部队": "000010"}
    assert load_alias_expansions(db)["终结者部队"] == "终结者小队 Terminator Squad"


@pytest.fixture(scope="module")
def filtered_resolver(tmp_path_factory, retirement_assets):
    from db_compile.aliases import populate_aliases

    source = retirement_assets["db"]
    caches = ROOT / "data_refined"
    if not source.exists() or not caches.exists():
        pytest.skip("Actual database and refined assets are unavailable")
    copy = tmp_path_factory.mktemp("retired-alias-identity") / "copy.sqlite"
    shutil.copy2(source, copy)
    populate_aliases(copy, caches)
    return EntityResolver(db_path=copy, terms_path=retirement_assets["terms"],
                          app_path=ROOT / "app.py")


@pytest.mark.parametrize("query,wrong_target", list(RETARGETS.items()))
def test_actual_filtered_database_rejects_all_observed_retargets(filtered_resolver,
                                                               query, wrong_target):
    result = filtered_resolver.resolve(query)
    assert result.canonical_id is None, (query, wrong_target, result)
    assert result.confidence == "none"


def test_guard_is_not_a_source_or_book_exclusion():
    from corpus_policy import is_excluded_book, is_excluded_source

    for spelling in RETARGETS:
        assert not is_excluded_book(spelling)
        assert not is_excluded_source("data/官方中文/" + spelling + ".pdf")


def test_audited_negative_catalogue_is_complete():
    from corpus_policy import retired_alias_spellings

    spellings = retired_alias_spellings()
    assert len(spellings) == 228
    assert set(RETARGETS) <= spellings


@pytest.mark.parametrize("invalid", [None, [" "], [123]])
def test_malformed_negative_catalogue_fails_closed(tmp_path, monkeypatch, invalid):
    import corpus_policy

    path = tmp_path / "corpus_policy.json"
    path.write_text(json.dumps({"excluded_stems": [], "excluded_book_names": [],
                                "retired_alias_spellings": invalid}), encoding="utf-8")
    monkeypatch.setattr(corpus_policy, "__file__", str(tmp_path / "corpus_policy.py"))
    corpus_policy._policy.cache_clear()
    try:
        with pytest.raises(ValueError, match="retired_alias_spellings"):
            corpus_policy.retired_alias_spellings()
    finally:
        corpus_policy._policy.cache_clear()


def test_frozen_alias_reconciliation_preserves_historical_counts_and_targets(retirement_snapshot):
    original = retirement_snapshot["original_aliases"]
    retained = retirement_snapshot["retained_aliases"]
    assert len(original) == 1206
    assert len(retained) == 981
    assert retained == {name: original[name] for name in retained}


def test_actual_alias_identities_only_change_for_reviewed_cases(retirement_assets, retirement_snapshot):
    from db_compile.aliases import load_retired_aliases, load_zh_aliases

    source = retirement_assets["db"]
    aliases = load_zh_aliases(source)
    resolver = EntityResolver(db_path=source, terms_path=retirement_assets["terms"],
                              app_path=ROOT / "app.py")
    assert aliases, "An empty active alias table must not pass vacuously"
    state = retirement_assets["state"]
    if state != "active":
        key = "original_aliases" if state == "original" else "retained_aliases"
        assert aliases == retirement_snapshot[key]
    else:
        # Pin the F6 rows carried by the F3 baseline independently of the
        # resolver. A lost alternate would otherwise pass as an exact match.
        with sqlite3.connect(source.resolve().as_uri() + "?mode=ro", uri=True) as conn:
            for name, expected in _F3_SHARED_ALIAS_ROWS.items():
                actual = set(conn.execute(
                    "SELECT canonical_id, source FROM aliases WHERE lang = 'zh' AND alias = ?",
                    (name,),
                ))
                assert actual == expected, name
    # F17 changes lookup, not the stored source row. Check both reviewed
    # candidates round-trip, and retain the exact-ID checks for every other alias.
    reviewed = {
        "反击者突击艇": {"Repulsor (Space Marines)": "000002721",
                       "Repulsor (Black Templars)": "000002791"},
        "打击小队": {"Strike Squad (GK)": "000000381", "Strike Team (TAU)": "000000411"},
    }
    assert reviewed.keys() <= aliases.keys()
    # Post-F3 also carries existing F12 overlaps. Their stored provenance
    # must keep every identity, rather than choosing the ordinary alias row.
    retired = load_retired_aliases(source)
    redirected = {}
    for name, cid in aliases.items():
        result = resolver.resolve(name)
        if name in reviewed:
            assert result.confidence == "ambiguous" and result.canonical_id is None
            candidates = {candidate: resolver.resolve(candidate).canonical_id
                          for candidate in result.candidates}
            assert candidates == reviewed[name]
            assert cid in candidates.values()
            continue
        if len(retired.get(name, [])) > 1:
            assert result.confidence == "ambiguous" and result.canonical_id is None
            assert {resolver.resolve(candidate).canonical_id for candidate in result.candidates} == set(retired[name])
            assert cid in retired[name]
            continue
        assert result.confidence == "exact", (name, cid, result)
        if result.canonical_id != cid:
            redirected[name] = (cid, result.canonical_id)
    # R8b: an alias whose stored target is an inactive reprint resolves to its
    # sole active same-faction sibling. Pin the exact set so any other identity
    # change still fails, and confirm each redirect against the database.
    assert redirected == _ACTIVE_SIBLING_REDIRECTS
    _assert_inactive_to_active_same_faction(source, redirected.values())


# Alias name -> (stored inactive target, active same-faction sibling).
_ACTIVE_SIBLING_REDIRECTS = {"地狱剥皮机": ("000004101", "000001144")}

# PR #106 added the retired-identity rows alongside the Black Library rows.
_F3_SHARED_ALIAS_ROWS = {
    "虚空裂痕海盗": {("000004169", "blackforum"), ("000002532", "retired_identity:000002532")},
    "豪猪装甲车": {("000000129", "blackforum"), ("000000395", "retired_identity:000000395")},
    "风暴爪炮艇": {("000001190", "blackforum"), ("000001364", "retired_identity:000001364")},
}


def _assert_inactive_to_active_same_faction(db_path, pairs):
    import sqlite3

    from db_compile.active_units import active_unit_ids

    with sqlite3.connect(Path(db_path).resolve().as_uri() + "?mode=ro", uri=True) as conn:
        active = set(active_unit_ids(conn))
        faction = dict(conn.execute("SELECT id, faction_id FROM units"))
    for old, new in pairs:
        assert old not in active and new in active, (old, new)
        assert faction[old] == faction[new], (old, new)
