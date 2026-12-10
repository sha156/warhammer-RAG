"""Apply the owner-reviewed Custodes history decisions without replacing cards."""
from __future__ import annotations

from contextlib import closing
from pathlib import Path
import sqlite3

from db_compile.active_units import mfm_priced_unit_ids
from db_compile.lifecycle import Decision, MATCHED_PLAY, materialize_lifecycle


FACTION = "AC"
LEGENDS = {
    "000000883": "Venerable Contemptor Dreadnought",
    "000000884": "Venerable Land Raider",
    "000002088": "Aleya",
    "000002519": "Valerian",
}
UNPROVEN = {
    "000001558": "Aquilon Custodians",
    "000001559": "Custodian Guard With Adrasite And Pyrithite Spears",
    "000001560": "Agamatus Custodians",
    "000001561": "Venatari Custodians",
    "000001563": "Sagittarum Custodians",
}


def apply_history(db_path: Path) -> int:
    """Record the matched-play exit of the existing Legends and unproven cards."""
    with closing(sqlite3.connect(db_path.resolve().as_uri() + "?mode=rw", uri=True)) as conn, conn:
        conn.execute("BEGIN IMMEDIATE")
        if not conn.execute("SELECT 1 FROM factions WHERE id=?", (FACTION,)).fetchone():
            return 0
        repriced = mfm_priced_unit_ids(conn) & (LEGENDS.keys() | UNPROVEN.keys())
        if repriced:
            raise ValueError(f"F4 historical IDs have current MFM prices: {', '.join(sorted(repriced))}")
        decisions = []
        for identities, ruling, reason in (
            (LEGENDS, "2a", "Moved to Legends. Existing historical card retained."),
            (UNPROVEN, "2c", "Left matched play; successor unproven. Historical name is only an alias candidate."),
        ):
            for uid, name in identities.items():
                row = conn.execute("SELECT faction_id,name_en FROM units WHERE id=?", (uid,)).fetchone()
                if row != (FACTION, name):
                    raise ValueError(f"F4 historical identity drift for {uid}: expected {name!r}, got {row!r}")
                decisions.append(Decision(FACTION, MATCHED_PLAY, "unit", uid, "retired",
                                          f"2026-12-03 owner ruling {ruling}",
                                          "F4 Slice B", reason, None))
        materialize_lifecycle(conn, decisions=decisions)
        return len(decisions)
