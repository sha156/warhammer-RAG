"""Export the reviewed December F5 subset and v1.7 points for offline staging."""

import argparse
import hashlib
from pathlib import Path

from db_compile.f5_stage import _OVERLAYS, _encode, _load
from db_compile.mfm import MFM_SLUG_TO_FACTION
from db_compile.mfm_source import load_snapshot
from db_compile.mfm_sync import operational_factions
from db_compile.source_coverage import validate_manifest
from db_compile.source_reconcile import compile_revision_chain, default_manifest


_POINTS_MANIFEST = "bae847b6a25c5f35b7608579d21c4a0caa38a12b225551c0b163c119da4f8b75"
_SOURCE_DATE = "2026-12-09"
_HISTORICAL_LEGENDS = ("000000567", "000000759", "000001199", "000002068", "000002768")


def _sha256(path):
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def stage_reviewed_december(destination: Path, points_dir: Path, agents_en: Path, agents_zh: Path):
    if _sha256(points_dir / "manifest.json") != _POINTS_MANIFEST:
        raise ValueError("December v1.7 points manifest has drifted")
    snapshot = load_snapshot(points_dir)
    if snapshot["pages"].keys() != MFM_SLUG_TO_FACTION.keys():
        raise ValueError("December v1.7 faction inventory has drifted")

    coverage = _load(_OVERLAYS / "aquila_coverage_delta.json")
    record, = coverage["manifest"]["records"]
    sources = record["body"]["sources"]
    for path, source in zip((agents_en, agents_zh), sources, strict=True):
        if _sha256(path) != source["sha256"]:
            raise ValueError(f"December Imperial Agents PDF has drifted: {path.name}")
    agents = snapshot["pages"][record["identity"]["faction_slug"]]
    prices = {(r["section"], r["tier"], r["models"], r["cost"]) for r in agents["rows"]
              if r["unit"].casefold() == record["identity"]["name_en"].casefold()}
    if prices != {(section, "YOUR UNIT COSTS", models, cost)
                  for section in ("UNITS", "EVERY MODEL HAS THE IMPERIUM KEYWORD")
                  for models, cost in (("5 models", 110), ("10 models", 210))}:
        raise ValueError("December Aquila points or contexts have drifted")
    record["points"]["sources"] = [{
        "url": agents["url"], "sha256": agents["sha256"], "kind": "web", "page": None,
        "source_date": _SOURCE_DATE, "captured_at": snapshot["fetched_at"],
    }]
    record["points"]["effective_date"] = _SOURCE_DATE
    validate_manifest(coverage["manifest"])

    october = _load(_OVERLAYS / "source_reconcile_f5_october.json")
    patches = [patch for patch in october["patches"]
               if patch["source"]["title"] == "Faction Pack: Imperial Agents"]
    if len(patches) != 7:
        raise ValueError("The reviewed Imperial Agents rule scope has drifted")
    for patch in patches:
        page = patch["source"]["page"]  # December v1.4 reaffirms these fields on pp. 3 and 8.
        evidence = [
            {"url": source["url"], "sha256": source["sha256"], "page": page,
             "kind": "official-faction-pack", "version": "1.4", "source_date": _SOURCE_DATE}
            for source in sources
        ]
        patch["source"] = evidence[0]
        patch["additional_sources"] = evidence[1:]
    subset = {"source_date": _SOURCE_DATE, "patches": patches,
              "invalidate_profile_translation_for": {"weapons": ["000000871"]}}
    revisions = [*default_manifest()["revisions"], subset]
    compile_revision_chain(revisions)

    cache = {"source": "https://40k-rules.warhammer-community.com/en", "fetched_at": snapshot["fetched_at"],
             "failed": [], "parse_broken": [], "factions": operational_factions(snapshot),
             "source_snapshot": snapshot}
    destination.mkdir()
    for name, data in (("source-reconcile.json", {"revisions": revisions}),
                       ("coverage-delta.json", coverage), ("mfm_points.json", cache)):
        (destination / name).write_bytes(_encode(data))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("destination", type=Path)
    parser.add_argument("points_dir", type=Path)
    parser.add_argument("agents_en", type=Path)
    parser.add_argument("agents_zh", type=Path)
    args = parser.parse_args()
    stage_reviewed_december(args.destination, args.points_dir, args.agents_en, args.agents_zh)


if __name__ == "__main__":
    main()
