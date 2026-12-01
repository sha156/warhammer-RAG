"""Generate the tracked F3 projection from its owner review and two reviewed DBs."""

import argparse
import hashlib
import json
import sqlite3
from contextlib import closing
from pathlib import Path


def unit_names(path):
    uri = path.resolve().as_uri() + "?mode=ro&immutable=1"
    with closing(sqlite3.connect(uri, uri=True)) as conn:
        return {uid: (en, faction, zh) for uid, en, faction, zh in conn.execute(
            "SELECT id, name_en, faction_id, name_zh FROM units")}


def generate(decisions_path, active_db, candidate_db):
    source = decisions_path.read_bytes()
    active, candidate = unit_names(active_db), unit_names(candidate_db)
    names, alias_targets, aliases = {}, {}, []

    def target(uid, expected_en):
        en, faction, before = active[uid]
        new_en, new_faction, after = candidate[uid]
        if (en, faction) != (new_en, new_faction) or en != expected_en:
            raise ValueError(f"Reviewed unit identity differs for {uid}")
        return {"name_en": en, "faction_id": faction, "active_name_zh": before,
                "candidate_name_zh": after}

    for record in json.loads(source)["records"]:
        if record["old_key"] == "name:000000631" and record["status"] == "UNRULED":
            continue  # F12 owns Phantom Titan's canonical display name.
        if record["status"] != "CARRIED":
            raise ValueError(f"Unexpected review status for {record['old_key']}")
        ruling = record["ruling"]
        before, after = (record["new_values"][side] for side in ("before", "after"))
        if record["category"] == "name":
            uid = ruling["id"]
            entry = target(uid, ruling["en"])
            if (entry["faction_id"], entry["active_name_zh"], entry["candidate_name_zh"]) != (
                    ruling["faction"], before, after):
                raise ValueError(f"Reviewed name values differ for {uid}")
            names[uid] = {**entry, "projected_name_zh": ruling["name_zh"]}
        elif record["category"] == "alias":
            row = before or after
            if row["source"].startswith("retired_identity:"):
                raise ValueError(f"F12 alias is outside the F3 review: {row}")
            decision = ruling["decision"]
            if (decision, before is not None, after is not None) not in {
                    ("accept (add)", False, True),
                    ("reject (keep existing)", True, False),
                    ("accept (remove)", True, False)}:
                raise ValueError(f"Unexpected alias ruling for {record['old_key']}")
            uid = row["canonical_id"]
            alias_targets[uid] = target(uid, ruling["en"])
            aliases.append({"active": before, "candidate": after,
                            "keep": decision != "accept (remove)"})
        elif (record["category"], ruling["decision"]) != ("shared", "closed_no_action"):
            raise ValueError(f"Unexpected review record {record['old_key']}")

    # The closed shared review reuses the existing name and alias rulings.
    return {
        "decisions_sha256": hashlib.sha256(source).hexdigest(),
        "names": names,
        "alias_targets": {uid: alias_targets[uid] for uid in alias_targets.keys() - names.keys()},
        "aliases": aliases,
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    for argument in ("decisions", "active_db", "candidate_db", "output"):
        parser.add_argument(argument, type=Path)
    args = parser.parse_args()
    projection = generate(args.decisions, args.active_db, args.candidate_db)
    args.output.write_text(json.dumps(projection, indent=2, ensure_ascii=False, sort_keys=True)
                           + "\n", encoding="utf-8", newline="\n")
