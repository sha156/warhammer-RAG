"""Exact historical spellings are aliases, not replacement display names."""
import sqlite3
from contextlib import closing

import pytest

from db_compile.entity_resolver import EntityResolver
from db_compile.schema import ALL_DDL
from db_compile.update import UpdateConfig, stage_retired_aliases


# Derived from the reviewed English identities and exact cited Chinese strings.
PROVEN = [
    ("000000403", "Tactical Drones", "战术兵蜂", None),
    ("000000420", "Ghostkeel Battlesuit", "鬼覆战斗服", "(XV95)鬼覆战斗服"),
    ("000000423", "Piranhas", "水虎鱼", "(TX4)水虎鱼"),
    ("000000424", "Devilfish", "魔鬼鱼", "(TY7)魔鬼鱼"),
    ("000000425", "Razorshark Strike Fighter", "剃刀鲨战斗机", "(AX3)剃刀鲨战斗机"),
    ("000000427", "Vespid Stingwings", "胡蜂人尖翼小队", "胡蜂尖翼战士"),
    ("000000430", "Sky Ray Gunship", "天魟炮艇", "(TX78)天魟炮艇"),
    ("000000434", "Stormsurge", "雷暴", "(KV128)雷暴"),
    ("000000446", "Ta’unar Supremacy Armour", "塔'钨钠至高装甲", "(KX139)塔'钨钠至高装甲"),
    ("000001478", "Commander In Enforcer Battlesuit", "强执战斗服指挥官", "(XV85)强执战斗服指挥官"),
    ("000003699", "Crisis Sunforge Battlesuits", "危机日铸战斗服小队", "(XV8)危机日铸战斗服小队"),
    ("000003700", "Crisis Fireknife Battlesuits", "危机火刃战斗服小队", "(XV8)危机火刃战斗服小队"),
    ("000003701", "Crisis Starscythe Battlesuits", "危机星镰战斗服小队", "(XV8)危机星镰战斗服小队"),
]


@pytest.fixture
def db(tmp_path):
    path = tmp_path / "names.sqlite"
    with closing(sqlite3.connect(path)) as conn, conn:
        for ddl in ALL_DDL:
            for stmt in ddl.split(";"):
                if stmt.strip():
                    conn.execute(stmt)
        units = [(cid, name, display, "TAU") for cid, name, _, display in PROVEN]
        units.extend([
            ("000000417", "Stealth Battlesuits", "(XV26)潜行战斗服小队", "TAU"),
            ("000000433", "Broadside Battlesuits", "(XV88)舷炮战斗服", "TAU"),
            ("000001363", "Stormhawk Interceptor", "风暴鹰拦截机", "GK"),
        ])
        conn.executemany("INSERT INTO units (id,name_en,name_zh,faction_id) VALUES (?,?,?,?)", units)
        conn.executemany("INSERT INTO datasheets (id,name,faction_id) VALUES (?,?,?)",
                         [(cid, name, faction) for cid, name, _, faction in units])
    return path


def test_exact_community_spellings_rebuild_without_replacing_names(db):
    cfg = UpdateConfig(db=db, offline=True)
    assert stage_retired_aliases(cfg).detail["inserted"] == len(PROVEN)
    assert stage_retired_aliases(cfg).detail["inserted"] == 0
    resolver = EntityResolver(db_path=db)
    with closing(sqlite3.connect(db)) as conn:
        for cid, _, alias, display in PROVEN:
            result = resolver.resolve(alias)
            assert (result.confidence, result.canonical_id) == ("exact", cid)
            assert conn.execute("SELECT name_zh FROM units WHERE id=?", (cid,)).fetchone() == (display,)
        assert not conn.execute(
            "SELECT 1 FROM aliases WHERE alias IN (?,?,?)",
            ("潜行战斗服小队", "炮击战斗服小队", "风暴隼拦截机"),
        ).fetchall()


def test_historical_alias_cannot_follow_a_changed_canonical_identity(db):
    cfg = UpdateConfig(db=db, offline=True)
    stage_retired_aliases(cfg)
    with closing(sqlite3.connect(db)) as conn, conn:
        assert conn.execute("SELECT canonical_id FROM aliases WHERE alias='雷暴'").fetchone() == ("000000434",)
        conn.execute("UPDATE units SET faction_id='SM' WHERE id='000000434'")
    report = stage_retired_aliases(cfg).detail
    assert report["deleted"] == 1
    assert "雷暴" in report["unmatched"]
    with closing(sqlite3.connect(db)) as conn:
        assert conn.execute("SELECT canonical_id FROM aliases WHERE alias='雷暴'").fetchone() is None
