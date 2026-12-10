"""Stage the reviewed Custodian Guard preview and MFM tiers as a scratch receipt."""

from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent))
from audit_f4_custodes_sources import extract_mfm, pipe_rows


RECEIPT = "custodian-guard-sodality-preview.json"
TITLE = "Custodian Guard Sodality"
PREVIEW = "https://assets.warhammer-community.com/articles/0-2026/september/wc21-09/40k_custodessheets-sep24-sodalitysheet-xwqyj3kabp.jpg"
MFM = "https://mfm.warhammer-community.com/en/adeptus-custodes"
SOURCES = {
    "preview": ("guard.jpg", "118b44fafc2d4b04dc5511920bea620ca57a64e29da043d51eb18a773afb523e"),
    "article": ("article-2.html", "9d16512945a4ccacbb0da7e9b63366d0a93ccc259418d79baaedac7e519cc422"),
    "mfm": ("adeptus-custodes.html", "422daaadb1f1fb2d0000201a23fbdcbd101b69efaff5c31781818fd4bb3469db"),
    "promoted_mfm": ("mfm_points.json", "5ba6df9b5291c8fe2064e43eb3d94ee7aeb94b011fa44a8fda10276bf5712ef1"),
    "identity": ("Datasheets.csv", "8efae3c90918ff44a50442668d40afeff73f8bce425471f09f78f1a354646e9c"),
}


def stage_preview(stage: Path) -> Path:
    output = stage / RECEIPT
    if output.exists():
        raise ValueError("preview receipt already exists")

    files = {}
    for key, (name, digest) in SOURCES.items():
        raw = (stage / name).read_bytes()
        if hashlib.sha256(raw).hexdigest() != digest:
            raise ValueError(f"hash mismatch: {key}")
        files[key] = raw

    if PREVIEW.rsplit("/", 1)[1].encode() not in files["article"]:
        raise ValueError("public article does not reference the reviewed preview")
    rows = extract_mfm(files["mfm"])["rows"]
    prices = [row for row in rows if row["unit"] == TITLE.upper()]
    expected = [
        (51, "YOUR 1ST TO 3RD UNITS COST", "3 models", 240),
        (52, "YOUR 4TH + UNIT COSTS", "3 models", 270),
    ]
    if [(row["ordinal"], row["tier"], row["models"], row["cost"]) for row in prices] != expected:
        raise ValueError("official MFM preview title or tiers differ")
    page = json.loads(files["promoted_mfm"])["source_snapshot"]["pages"]["adeptus-custodes"]
    if page["sha256"] != SOURCES["mfm"][1] or any(
        page["rows"][row["ordinal"]] != {key: value for key, value in row.items() if key != "ordinal"}
        for row in prices
    ):
        raise ValueError("promoted MFM cache does not bind the reviewed rows")

    matches = [row for row in pipe_rows(files["identity"])
               if row["faction_id"] == "AC" and row["name"] == TITLE]
    if [(row["id"], row["source_id"], row["source_line"]) for row in matches] != [
        ("000004251", "000000024", 25),
    ]:
        raise ValueError("community mirror title or identity differs")

    # Manually transcribed once from the pinned English image. The receipt
    # binds the input bytes and keeps the price and identity sources distinct.
    receipt = {
        "version": 1,
        "status": "official_public_preview",
        "ready_to_apply": False,
        "title": TITLE,
        "language": "en",
        "effective_date": None,
        "sources": {
            key: {"filename": filename, "sha256": digest}
            for key, (filename, digest) in SOURCES.items()
        },
        "card": {
            "source": "preview",
            "url": PREVIEW,
            "article": "https://www.warhammer-community.com/en-gb/articles/2xxurx9j/first-look-adeptus-custodes-datasheets/",
            "profile": {"M": "8\"", "T": 7, "Sv": "2+", "W": 5, "Ld": "5+", "OC": 3, "InvSv": "4+"},
            "weapons": [
                {"name": "Guardian Spear", "range": "24\"", "A": 2, "BS": "2+", "S": 5, "AP": -1,
                 "D": 2, "keywords": ["Assault", "Rapid Fire 2"]},
                {"name": "Guardian Spear", "range": "Melee", "A": 6, "WS": "2+", "S": 8, "AP": -2, "D": 2},
            ],
            "composition": {"model": "Custodian Guard", "count": 3, "guardian_spears_per_model": 1},
            "wargear_option": {"name": "Vexilla", "max_models": 1},
            "core_abilities": ["Deep Strike"],
            "army_rule_names": ["Aegis of the Emperor", "Martial Ka’tah"],
            "abilities": {
                "Impenetrable Defence": {
                    "attack_keyword": "Sustained Hits 1",
                    "excluded_targets": ["Monster", "Vehicle"],
                    "condition": "The attacking unit or the target is within range of an objective.",
                },
                "Vexilla": {"OC_bonus": 1, "may_ignore_modifiers_to": "Ld"},
            },
            "keywords": ["Infantry", "Battleline", "Imperium", "Trusted Sentinel"],
            "faction_keyword": "Adeptus Custodes",
        },
        "points": {"source": "mfm", "url": MFM, "mode": "matched_play", "rows": prices},
        "identity": {
            "source": "identity", "authority": "community_mirror", "line": matches[0]["source_line"],
            "id": matches[0]["id"], "url": "https://wahapedia.ru/wh40k11ed/Datasheets.csv",
        },
    }
    with output.open("x", encoding="utf-8", newline="\n") as stream:
        json.dump(receipt, stream, ensure_ascii=False, indent=2)
        stream.write("\n")
    return output


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--stage", required=True, type=Path, help="directory of pinned scratch copies")
    args = parser.parse_args()
    try:
        output = stage_preview(args.stage)
    except (OSError, ValueError, KeyError, IndexError) as exc:
        print(f"Custodian Guard preview: {exc}", file=sys.stderr)
        return 2
    print(f"Verified preview and wrote {output}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
