"""Replay specific F3 rulings against small SQLite databases."""

import sqlite3
from contextlib import closing

import pytest

from db_compile import update
from db_compile.retired_aliases import apply_retired_identity_projection
from tests.test_retired_alias_identity import _f12_db


@pytest.fixture
def db(tmp_path):
    path = _f12_db(tmp_path)
    with closing(sqlite3.connect(path)) as conn, conn:
        conn.executemany("INSERT INTO units (id, name_en, name_zh, faction_id) VALUES (?,?,?,?)", [
            ("000000019", "Burna Boyz", None, "ORK"),
            ("000000025", "Kommandos", "特战队", "ORK"),
            ("000000059", "Gargantuan Squiggoth", "巨型斯奎格兽", "ORK"),
            ("000000068", "Suppressor Squad", "压制者小队", "SM"),
            ("000001396", "Tech-Priest Enginseer", "技术祭司机械教士", "AM"),
        ])
        conn.executemany("INSERT INTO aliases VALUES (?, ?, 'zh', 'blackforum')", [
            ("特战队", "000000025"),
            ("压制者小队（即将传奇）", "000000068"),
        ])
    return path


def select(db, query, params=()):
    with closing(sqlite3.connect(db)) as conn:
        return conn.execute(query, params).fetchall()


def apply(db):
    return update.stage_f3_reviewed_zh_projection(update.UpdateConfig(db=db))


@pytest.mark.parametrize(("uid", "expected"), [
    ("000000019", "烧烤小子"),
    ("000001396", "工造修士"),
])
def test_applies_accepted_and_detail_page_names(db, uid, expected):
    assert apply(db).ok
    assert select(db, "SELECT name_zh FROM units WHERE id=?", (uid,)) == [(expected,)]


def test_keeps_active_name_when_candidate_name_was_rejected(db):
    assert apply(db).ok
    assert select(db, "SELECT name_zh FROM units WHERE id='000000025'") == [("特战小子",)]


def test_restores_exact_dropped_alias(db):
    apply(db)
    assert select(db, "SELECT * FROM aliases WHERE alias='巨型史古戈巨兽'") == [
        ("巨型史古戈巨兽", "000000059", "zh", "blackforum")]


def test_keeps_added_alias_alongside_restored_name(db):
    apply(db)
    assert select(db, "SELECT * FROM aliases WHERE alias='特战队'") == [
        ("特战队", "000000025", "zh", "blackforum")]


def test_removes_only_reviewed_marker_alias_row(db):
    with closing(sqlite3.connect(db)) as conn, conn:
        conn.execute("INSERT INTO aliases VALUES ('压制者小队（即将传奇）', '000000068', 'zh', 'community')")
    apply(db)
    assert select(db, "SELECT * FROM aliases WHERE alias='压制者小队（即将传奇）'") == [
        ("压制者小队（即将传奇）", "000000068", "zh", "community")]


@pytest.mark.parametrize(("field", "value", "reason"), [
    ("name_en", "Kommando", "identity"),
    ("faction_id", "AM", "identity"),
    ("name_zh", "特战小队", "name_zh"),
])
def test_refuses_unit_drift_for_name_and_alias(db, field, value, reason):
    with closing(sqlite3.connect(db)) as conn, conn:
        conn.execute(f"UPDATE units SET {field}=? WHERE id='000000025'", (value,))
        conn.execute("DELETE FROM aliases WHERE canonical_id='000000025'")
    before = select(db, "SELECT * FROM units WHERE id='000000025'")
    result = apply(db)
    assert result.ok and result.warning
    assert [r["reason"] for r in result.detail["drift"] if r["id"] == "000000025"] == [reason, reason]
    assert select(db, "SELECT * FROM units WHERE id='000000025'") == before
    assert select(db, "SELECT * FROM aliases WHERE canonical_id='000000025'") == []


def test_reports_missing_target(db):
    with closing(sqlite3.connect(db)) as conn, conn:
        conn.execute("DELETE FROM units WHERE id='000000059'")
    result = apply(db)
    assert result.ok and result.warning
    assert any(r["id"] == "000000059" and r["reason"] == "missing_unit"
               for r in result.detail["drift"])
    assert select(db, "SELECT * FROM aliases WHERE canonical_id='000000059'") == []


def test_does_not_retarget_existing_alias_key(db):
    with closing(sqlite3.connect(db)) as conn, conn:
        conn.execute("INSERT INTO aliases VALUES ('巨型史古戈巨兽', '000000025', 'zh', 'blackforum')")
    result = apply(db)
    assert any(r["id"] == "000000059" and r["reason"] == "alias_key"
               for r in result.detail["drift"])
    assert select(db, "SELECT canonical_id FROM aliases WHERE alias='巨型史古戈巨兽'") == [
        ("000000025",)]


def test_preserves_all_f12_rows_and_leaves_unruled_name_to_f12(db):
    assert apply_retired_identity_projection(db)["inserted"] == 7
    retired = "SELECT * FROM aliases WHERE source GLOB 'retired_identity:*' ORDER BY alias, source"
    before = select(db, retired)
    # The F3 stage must leave this stale name for F12 to fix.
    with closing(sqlite3.connect(db)) as conn, conn:
        conn.execute("UPDATE units SET name_zh='幻影泰坦（疑似删除）' WHERE id='000000631'")
    apply(db)
    assert select(db, retired) == before
    assert select(db, "SELECT name_zh FROM units WHERE id='000000631'") == [("幻影泰坦（疑似删除）",)]
    assert select(db, "SELECT name_zh FROM unit_zh_detail WHERE canonical_id='000000631'") == [
        ("幻影泰坦",)]


def test_second_replay_changes_zero_rows_and_leaves_database_bytes_equal(db):
    first = apply(db).detail
    assert first["name_changes"] and first["inserted"] and first["deleted"]
    before = db.read_bytes()
    second = apply(db).detail
    assert second["name_changes"] == second["inserted"] == second["deleted"] == 0
    assert db.read_bytes() == before
