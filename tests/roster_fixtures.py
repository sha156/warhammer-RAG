"""Small SQLite fixtures shared by roster engine and HTTP tests."""
import json
import sqlite3
from contextlib import closing

import pytest

from db_compile.schema import ALL_DDL

SQUAD = "900000001"
LEADER = "900000002"
HERO = "900000003"
RAIL_TEAM = "900000004"
ASSAULT = "900000005"
DETACHMENT = "fixture-vanguard"
ENHANCEMENT = "Field Scanner"
LIMIT_ENHANCEMENT = "Reinforced Armour"


def create_schema(conn):
    conn.execute("PRAGMA foreign_keys=ON")
    for ddl in ALL_DDL:
        conn.execute(ddl)


def insert_unit(conn, uid, name, faction, faction_keywords, *, points, keywords=()):
    conn.execute("INSERT INTO datasheets(id,name,faction_id) VALUES(?,?,?)", (uid, name, faction))
    conn.execute("INSERT INTO units(id,name_en,faction_id,points_json,keywords_json) VALUES(?,?,?,?,?)",
                 (uid, name, faction, json.dumps(points), json.dumps({
                     "keywords": list(keywords), "faction_keywords": list(faction_keywords)})))
    conn.execute("INSERT INTO models(unit_id,name,m,t,sv,w,ld,oc) VALUES(?,?,'6\"','4','3+','2','6+','1')",
                 (uid, name))


@pytest.fixture
def roster_db(tmp_path):
    path = tmp_path / "roster.sqlite"
    with closing(sqlite3.connect(path)) as conn, conn:
        create_schema(conn)
        conn.executemany("INSERT INTO factions(id,name) VALUES(?,?)", [
            ("SM", "Space Marines"), ("T'au", "T’au Empire"), ("ORK", "Orks")])
        for uid, name, faction, keywords, tiers in [
            (SQUAD, "Line Squad", "SM", ["BATTLELINE"], [(5, 90), (10, 240)]),
            (LEADER, "Field Medic", "SM", ["CHARACTER"], [(1, 70)]),
            (HERO, "Named Champion", "SM", ["CHARACTER", "EPIC HERO"], [(1, 115)]),
            (RAIL_TEAM, "Rail Team", "T'au", [], [(1, 80)]),
            (ASSAULT, "Assault Squad", "SM", [], [(5, 100)]),
        ]:
            labels = [(f"{count} {'model' if count == 1 else 'models'}", cost) for count, cost in tiers]
            # Same shape as live units: the roster engine prices through mfm.tiers
            # (_official_cost), and only falls back to items when no official block exists.
            points = {"points": tiers[0][1],
                      "items": [{"desc": desc, "cost": cost} for desc, cost in labels],
                      "mfm": {"current": True, "source_url": "fixture",
                              "tiers": [{"tier": "YOUR UNIT COSTS", "models": desc, "cost": cost}
                                        for desc, cost in labels]}}
            faction_keywords = ["Adeptus Astartes"] if faction == "SM" else []
            insert_unit(conn, uid, name, faction, faction_keywords, points=points, keywords=keywords)
        conn.executemany(
            "INSERT INTO weapons(id,unit_id,name_en,range,a,bs_ws,s,ap,d) VALUES(?,?,?,?,?,?,?,?,?)", [
                ("rifle", SQUAD, "Bolt rifle", '24"', "2", "3+", "4", "0", "1"),
                ("rail", RAIL_TEAM, "Rail cannon", '48"', "1", "3+", "16", "-4", "6"),
                ("sword", ASSAULT, "Chain blade", "Melee", "4", "3+", "5", "-1", "1"),
                ("pistol", ASSAULT, "Sidearm", '12"', "1", "4+", "4", "0", "1"),
            ])
        conn.executemany(
            "INSERT INTO enhancements(id,faction_id,detachment_id,detachment_name,name,cost) "
            "VALUES(?,?,?,?,?,?)", [
                ("armour", "SM", DETACHMENT, "Vanguard", LIMIT_ENHANCEMENT, 25),
                ("scanner", "SM", DETACHMENT, "Vanguard", ENHANCEMENT, 15),
                ("shield", "SM", "fixture-bastion", "Bastion", "Shield", 20),
                ("trophy", "ORK", "fixture-mob", "War Mob", "Trophy", 30),
            ])
    return path
