"""Prepare a two-entry Custodes errata receipt from pinned scratch copies."""

from __future__ import annotations

import argparse
from contextlib import closing
import hashlib
import json
from pathlib import Path
import sqlite3
import sys

import fitz

sys.path.insert(0, str(Path(__file__).resolve().parent))
from audit_f4_custodes_sources import extract_mfm, pipe_rows


MANIFEST = Path(__file__).with_name("f4_custodes_printed_errata_sources.json")
RECEIPT = "custodes-printed-errata.json"
SUPERIOR = "Superior Creation"
CAPTAIN = "Shield-Captain on Dawneagle Jetbike"
AURIC = "Auric Champions"
LIONS = "Lions of the Emperor"
EXEMPLAR = "Inspirational Exemplar"


def require(condition, message):
    if not condition:
        raise ValueError(message)


def page_text(raw, page, heading):
    with fitz.open(stream=raw, filetype="pdf") as pdf:
        text = " ".join(pdf[page - 1].get_text().split())
    require(heading in text, f"PDF page {page} lacks heading {heading}")
    return text


def verify_printed_updates(inputs, sources):
    review = json.loads(inputs["literal-review"])["entries"]
    enhancement, leader = review
    require((enhancement["id"], enhancement["kind"], enhancement["detachment"], enhancement["rule"])
            == ("custodes-update-01", "enhancement replacement", AURIC, SUPERIOR),
            "F5.4 enhancement scope differs")
    require((leader["id"], leader["kind"], leader["unit"], leader["rule"])
            == ("custodes-update-02", "core ability addition", CAPTAIN, "Leader"),
            "F5.4 Leader scope differs")
    corrections = {entry["id"]: {} for entry in review}
    for lang, review_key, heading in (("en", "english", "PRINTED PRODUCT UPDATES: VERSION 1.0"),
                                     ("zh", "chinese", "印刷品更新：版本 1.0")):
        key = f"update-{lang}"
        text = page_text(inputs[key], 1, heading)
        source = sources[key]
        for entry in review:
            claim = entry[review_key]
            require((claim["page"], claim["url"], claim["printed_version"], claim["printed_date"])
                    == (1, source["url"], source["revision"], source["printed_date"])
                    and source["revision"] == "1.0" and source["printed_date"] is None
                    and source["language"] == lang and source["effective_date"] is None,
                    f"F5.4 locator or dates differ: {key}")
            require(" ".join(claim["quote"].split()) in text, f"F5.4 literal differs: {key}, {entry['id']}")
            corrections[entry["id"]][lang] = {"source": key, "page": 1, "quote": claim["quote"]}
    return corrections


def mfm_price(raw_mfm, parent, name, points):
    matches = [row for row in raw_mfm["rows"] if row["unit"] == parent.upper()
               and row["models"] == name and row["tier"] == "ENHANCEMENTS"]
    require(len(matches) == 1 and matches[0]["cost"] == points, f"MFM price differs for {parent} / {name}")
    return matches[0]


def mirror_identity(inputs, source, **fields):
    matches = [row for row in pipe_rows(inputs[source])
               if all(row[field] == value for field, value in fields.items())]
    require(len(matches) == 1, f"unbound community mirror identity: {source} {fields}")
    return {"source": source, "line": matches[0]["source_line"]}


def read_carriers(inputs, mfm_hash, current_price):
    # SQLite sees an in-memory copy of the same bytes that passed the digest check.
    with closing(sqlite3.connect(":memory:")) as db:
        db.deserialize(inputs["f3-db"])
        db.row_factory = sqlite3.Row
        db.execute("PRAGMA query_only = ON")
        db_price = db.execute(
            "SELECT unit_name, models, cost, source_sha256 FROM official_mfm_points "
            "WHERE faction_slug = 'adeptus-custodes' AND ordinal = ?", (current_price["ordinal"],),
        ).fetchone()
        require(db_price and tuple(db_price) == (AURIC.upper(), SUPERIOR, 30, mfm_hash),
                "the promoted DB points row differs")
        historical = dict(db.execute(
            "SELECT id, detachment_id, detachment_name, name, cost, description FROM enhancements "
            "WHERE id = '000009987002' AND faction_id = 'AC'",
        ).fetchone())
        collision = dict(db.execute(
            "SELECT id, detachment_id, detachment_name, name, cost, description FROM enhancements "
            "WHERE id = '000008930003' AND faction_id = 'AC'",
        ).fetchone())
        current = db.execute(
            "SELECT id FROM enhancements WHERE faction_id = 'AC' AND detachment_id = '000000863' AND name = ?",
            (SUPERIOR,),
        ).fetchall()
        parent, = db.execute(
            "SELECT id, name_en, detachment_id, detachment_name FROM detachments "
            "WHERE faction = 'AC' AND detachment_id = '000000863'",
        )
        captain = dict(db.execute(
            "SELECT id, name, leader_footer, link FROM datasheets WHERE faction_id = 'AC' AND id = '000001449'",
        ).fetchone())
        named_abilities = db.execute(
            "SELECT id FROM abilities WHERE owner_id = '000001449' AND (lower(name_en) = 'leader' OR name_zh = ?)",
            ("领袖",),
        ).fetchall()
        attachment_tables = db.execute(
            "SELECT name FROM sqlite_master WHERE type = 'table' AND (name LIKE '%leader%' OR name LIKE '%attach%')",
        ).fetchall()
        card_ids = {row[0] for row in db.execute(
            "SELECT id FROM units WHERE faction_id = 'AC' INTERSECT SELECT id FROM datasheets WHERE faction_id = 'AC'",
        )}
        gyrfalcon = db.execute(
            "SELECT id FROM units WHERE id = '000004257' UNION SELECT id FROM datasheets WHERE id = '000004257'",
        ).fetchall()

    review = json.loads(inputs["carrier-review"])
    require(review["superior_creation"] == [historical] and not current
            and (collision["detachment_id"], collision["detachment_name"], collision["name"], collision["cost"])
            == ("000000863", AURIC, EXEMPLAR, 10)
            and tuple(parent) == ("000008929", "Assemblage of Might", "000000863", AURIC),
            "the retained enhancement carriers differ")
    require(review["dawneagle"] == [{key: captain[key] for key in ("id", "name", "leader_footer")}]
            and "/wh40k10ed/" in captain["link"] and "000001449" in card_ids
            and not (named_abilities or attachment_tables or review["leader_abilities"]
                     or review["leader_table_columns"] or gyrfalcon) and "000001454" in card_ids,
            "the retained Leader carriers differ")
    return historical, collision, dict(parent), captain, card_ids


def prepare(inputs, sources):
    corrections = verify_printed_updates(inputs, sources)
    raw_mfm = extract_mfm(inputs["f3-mfm-raw"])
    current_price = mfm_price(raw_mfm, AURIC, SUPERIOR, 30)
    oct3_mfm = extract_mfm(inputs["oct3-mfm-raw"])
    prior_price = mfm_price(oct3_mfm, LIONS, SUPERIOR, 25)
    collision_price = mfm_price(oct3_mfm, AURIC, EXEMPLAR, 10)
    cache = json.loads(inputs["f3-mfm-cache"])["source_snapshot"]["pages"]["adeptus-custodes"]
    mfm_hash = sources["f3-mfm-raw"]["sha256"]
    cache_row = {key: value for key, value in current_price.items() if key != "ordinal"}
    require(cache["sha256"] == mfm_hash and cache["rows"][current_price["ordinal"]] == cache_row,
            "the promoted F3 MFM cache does not bind this raw points row")
    historical, collision, parent, captain, stored_ids = read_carriers(inputs, mfm_hash, current_price)

    english_pack = page_text(inputs["pack-en"], 5, LIONS.upper())
    chinese_pack = page_text(inputs["pack-zh"], 5, "帝皇之狮")
    require("SUPERIOR CREATION" in english_pack and historical["description"] in english_pack
            and all(anchor in "".join(chinese_pack.split()) for anchor in ("卓越造物", "在持有者首次被摧毁时", "剩余所有耐伤")),
            "the historical Faction Pack rule differs")
    enhancement_sources = [
        mirror_identity(inputs, "Detachments", id="000000863", faction_id="AC", name=AURIC),
        mirror_identity(inputs, "Enhancements", id="000008930003", faction_id="AC",
                        name=SUPERIOR, detachment_id="000000863", detachment=AURIC),
        mirror_identity(inputs, "Enhancements", id="000009987002", faction_id="AC",
                        name="Lightning Descent", detachment_id="000001029", detachment=LIONS),
    ]
    enhancement = {
        "id": "000008930003", "name": SUPERIOR, "parent_id": "000000863", "parent": AURIC,
        "points": 30, "points_sources": [{"source": key, "ordinal": current_price["ordinal"]}
                                        for key in ("f3-mfm-raw", "f3-mfm-cache", "f3-db")],
        "historical": historical, "historical_sources": [{"source": "pack-en", "page": 5},
                                                         {"source": "pack-zh", "page": 5}],
        "historical_points_source": {"source": "oct3-mfm-raw", "ordinal": prior_price["ordinal"]},
        "stored_id_collision": collision,
        "collision_points_source": {"source": "oct3-mfm-raw", "ordinal": collision_price["ordinal"]},
        "mirror_identity_sources": enhancement_sources,
        "mirror_reused_historical_id_as": "Lightning Descent",
        "correction": corrections["custodes-update-01"], "stored_current": None, "stored_parent": parent,
        "unmet_dependencies": ["authorized_current_auric_parent", "current_enhancement_carrier",
                               "enhancement_id_lifecycle_decision"],
    }

    card = raw_mfm["cards"][CAPTAIN.upper()]
    bodyguards = {"Vertus Praetors": "000001454", "Gyrfalcon Jetbike Sodality": "000004257"}
    printed_names = card[card.index("LEADER") + 1].split(", ")
    require(sorted(printed_names) == sorted(name.upper() for name in bodyguards), "MFM Leader targets differ")
    leader_sources = [
        mirror_identity(inputs, "Source", id="000000024", name="Adeptus Custodes", type="App", edition="11"),
        mirror_identity(inputs, "Datasheets", id="000001449", faction_id="AC", source_id="000000024", name=CAPTAIN),
        mirror_identity(inputs, "Abilities", id="000008346", name="Leader"),
        mirror_identity(inputs, "Datasheets_abilities", datasheet_id="000001449", ability_id="000008346", type="Core"),
    ]
    for name, card_id in bodyguards.items():
        leader_sources.extend([
            mirror_identity(inputs, "Datasheets", id=card_id, faction_id="AC", source_id="000000024", name=name),
            mirror_identity(inputs, "Datasheets_leader", leader_id="000001449", attached_id=card_id),
        ])
    leader = {
        "id": "000001449", "name": CAPTAIN, "rule": "Leader", "correction": corrections["custodes-update-02"],
        "mfm_attachments_source": {"source": "f3-mfm-raw", "locator": f"{CAPTAIN} card / LEADER"},
        "mirror_identity_sources": leader_sources,
        "bodyguards": [{"name": name, "mirror_id": card_id, "stored_card_present": card_id in stored_ids}
                       for name, card_id in bodyguards.items()],
        "stored_datasheet": captain, "stored_named_abilities": [], "attachment_tables": [],
        "unmet_dependencies": ["current_dawneagle_card", "attachment_carrier", "current_gyrfalcon_card"],
    }
    return [{"status": "verified_source_blocked_on_carriers", "mode": "matched_play", **entry}
            for entry in (enhancement, leader)]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--stage", type=Path, required=True, help="scratch directory containing the pinned copies")
    args = parser.parse_args()
    output = args.stage / RECEIPT
    try:
        require(not output.exists(), "receipt already exists")
        manifest = json.loads(MANIFEST.read_bytes())
        require(manifest["version"] == 1, "unsupported source manifest version")
        sources = manifest["sources"]
        inputs = {}
        for key, source in sources.items():
            raw = (args.stage / source["path"]).read_bytes()
            require(hashlib.sha256(raw).hexdigest() == source["sha256"], f"hash mismatch: {key}")
            inputs[key] = raw
        entries = prepare(inputs, sources)
        receipt = {"version": 1, "ready_to_apply": False, "entries": entries,
                   "sources": {key: {k: v for k, v in source.items() if k != "path"}
                               for key, source in sources.items()}}
        payload = json.dumps(receipt, ensure_ascii=False, indent=2) + "\n"
        with output.open("x", encoding="utf-8", newline="\n") as stream:
            stream.write(payload)
    except (OSError, ValueError, KeyError, IndexError, sqlite3.Error) as exc:
        print(f"F4 Custodes errata check: {exc}", file=sys.stderr)
        return 2
    print(f"Verified 2 source corrections with unmet carrier dependencies. Receipt written to {output}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
