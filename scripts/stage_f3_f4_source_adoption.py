"""Verify, stage, or query the approved December F3/F4 sources on scratch copies."""

from __future__ import annotations

import argparse
from collections import Counter
from contextlib import closing
from datetime import date
import hashlib
import json
from pathlib import Path
import re
import shutil
import sqlite3
from tempfile import TemporaryDirectory
import unicodedata

from scripts.audit_f4_custodes_sources import extract_mfm
from scripts.stage_f4_custodian_guard_preview import SOURCES as GUARD_INPUTS


POLICY = Path(__file__).with_name("f3_f4_adoption_policy.json")
PACKET = "listing-body-diffs.json"
INVENTORY = "inventory.json"
MANIFEST = "adoption-manifest.json"
CORPUS = "corpus.jsonl"
LISTINGS = {f"{number:02d}" for number in range(1, 47)}
LANGUAGES = {"en", "zh"}
SCOPES = {
    "general": ("rules", "current"),
    "matched_play": ("overlay", "current"),
    "legends": ("overlay", "current"),
    "imperial_armour": ("overlay", "current"),
    "history": ("overlay", "historical"),
    "errata": ("overlay", "current"),
    "points": ("points", "current"),
    "preview": ("reference", "preview"),
    **{f"event_{mode}": ("event", "current") for mode in ("companion", "doubles", "teams", "dominatus")},
}
CLAIM_SCOPES = {
    "scoped": {"matched_play", "legends", "imperial_armour"},
    "errata": {"errata"},
    **{name: {name} for name in SCOPES if name.startswith("event_")},
}
EN_MONTHS = "January February March April May June July August September October November December".split()
ARCHIVE_ONLY = {"alias", "reference", "reuse"}
AGENTS_MFM = "1f4a879e56413fbd27fda83d37c8f998dde70235dd9cf8e634b801d45d0b4a4e"
FROZEN_DB = "d676a56611e195e1b7075000e3b38ea3781fe136414c8d1a92057b0f3cda662b"
GUARD_RECEIPT = "132e12f6db9c537224895742e0dbcca99cb20c2645d43bca9eca8c61297e9741"
ERRATA_RECEIPT = "d7dc1b9d3ff10d6c2cf1a67b0a3c97d8bdfe6fe08646ddcc094977c87c26f5a4"


def digest(raw: bytes) -> str:
    return hashlib.sha256(raw).hexdigest()


def verified_bytes(path: Path, sha256: str) -> bytes:
    raw = path.read_bytes()
    if digest(raw) != sha256:
        raise ValueError(f"hash mismatch: {path.name}")
    return raw


def verify_file(path: Path, sha256: str) -> int:
    with path.open("rb") as stream:
        checksum = hashlib.sha256()
        size = 0
        for block in iter(lambda: stream.read(1024 * 1024), b""):
            checksum.update(block)
            size += len(block)
    if checksum.hexdigest() != sha256:
        raise ValueError(f"hash mismatch: {path.name}")
    return size


def json_bytes(data) -> bytes:
    return (json.dumps(data, ensure_ascii=False, indent=2, sort_keys=True) + "\n").encode("utf-8")


def compact(text: str) -> str:
    return re.sub(r"[\s\x00-\x1f\u200b-\u200f\ufeff]", "", unicodedata.normalize("NFC", text)).casefold()


def locale_comparison(row: dict, locale: str) -> dict:
    return row["en"] if locale == "en" else row.get("zh", {}).get("comparison", {})


def body(row: dict, comparison: str, side: str) -> dict:
    entry = locale_comparison(row, "zh") if comparison == "zh" else row.get(comparison, {})
    asset = entry.get(side)
    if not asset or not asset.get("retained"):
        raise ValueError(f"missing body for row {row['id']:02d}, {comparison} {side}")
    return asset


def comparisons(row: dict) -> dict:
    return {key: locale_comparison(row, "zh") if key == "zh" else value
            for key, value in row.items() if key.startswith(("en", "zh"))}


def release_metadata(cover: list[str]) -> dict:
    text = "\n".join(cover)
    version = re.search(r"(?:version|版本)\s*(\d+\.\d+)", text, re.IGNORECASE)
    english = re.search(r"Legal for matched play from (\d+)(?:st|nd|rd|th) (\w+) (\d{4})", text)
    chinese = re.search(r"自\s*(\d{4})\s*年\s*(\d+)\s*月\s*(\d+)\s*日", text)
    effective = None
    if english:
        day, month, year = english.groups()
        effective = date(int(year), EN_MONTHS.index(month) + 1, int(day)).isoformat()
    elif chinese:
        effective = date(*map(int, chinese.groups())).isoformat()
    return {"revision": version[1] if version else None, "effective_date": effective}


def load_packet(evidence: Path, policy: dict) -> tuple[list, dict, dict]:
    originals = {
        PACKET: verified_bytes(evidence / PACKET, policy["packet_sha256"]),
        INVENTORY: verified_bytes(evidence / INVENTORY, policy["inventory_sha256"]),
    }
    rows, inventory = json.loads(originals[PACKET]), json.loads(originals[INVENTORY])
    if (policy.get("version") != 1 or [f"{row['id']:02d}" for row in rows] != sorted(LISTINGS)
            or set(policy["dispositions"]) != LISTINGS
            or len(inventory) != 139):
        raise ValueError("incomplete or duplicate listing/PDF coverage")
    dispositions = set(CLAIM_SCOPES) | ARCHIVE_ONLY | {"history", "legends", "general", "preserve_aquila"}
    if not set(policy["dispositions"].values()) <= dispositions:
        raise ValueError("unknown disposition")
    required_claims = {key for key, value in policy["dispositions"].items() if value in CLAIM_SCOPES}
    if set(policy["claims"]) != required_claims or not all(policy["claims"].values()):
        raise ValueError("reviewed claim coverage differs from the dispositions")
    required_legends = {key for key, value in policy["dispositions"].items() if value == "legends"}
    if required_legends != set(policy["legends_anchors"]):
        raise ValueError("Legends replacement coverage differs from the dispositions")

    referenced = set()
    for row in rows:
        for label, comparison in comparisons(row).items():
            for side in ("before", "after"):
                if not comparison[side]:
                    continue
                asset = body(row, label, side)
                name = asset["filename"]
                if (Path(name).name != name or name not in inventory
                        or (asset["url"], asset["sha256"]) != (inventory[name]["url"], inventory[name]["sha256"])):
                    raise ValueError(f"source identity mismatch: {name}")
                referenced.add(name)
    if referenced != set(inventory):
        raise ValueError("PDF inventory differs from the comparison bodies")
    return rows, inventory, originals


def archive_pdfs(evidence: Path, inventory: dict, output: Path | None) -> tuple[Path, dict]:
    source = evidence / "pdf"
    archive = output / "archive" / "pdf" if output else source
    if output:
        archive.mkdir(parents=True)
    entries = {}
    for name, item in sorted(inventory.items()):
        if output:
            shutil.copyfile(source / name, archive / name)
        size = verify_file(archive / name, item["sha256"])
        entries[name] = {"path": f"archive/pdf/{name}", "bytes": size,
                         "sha256": item["sha256"], "url": item["url"]}
    return archive, entries


class Projection:
    def __init__(self, archive: Path):
        self.archive = archive
        self.documents: list[dict] = []

    def pdf(self, row: dict, asset: dict, locale: str, scope: str, pages: range, claim=None,
            page_notes: dict[int, str] | None = None) -> None:
        import fitz

        name = asset["filename"]
        prefix = {"en": "eng_", "zh": "chi_"}[locale]
        if not name.lower().startswith(prefix):
            raise ValueError(f"locale mismatch for {name}: {locale}")
        with fitz.open(self.archive / name) as pdf:
            if len(pdf) != asset["pages"] or pages.start < 1 or pages.stop > len(pdf) + 1:
                raise ValueError(f"page coverage mismatch: {name}")
            cover = [line.strip() for line in pdf[0].get_text().splitlines() if line.strip()]
            release = release_metadata(cover)
            for page in pages:
                raw = pdf[page - 1].get_text()
                text = re.sub(r"[\x00-\x08\x0b-\x1f]", "", raw).strip()
                if claim:
                    heading, summary = claim
                    if compact(heading) not in compact(text):
                        raise ValueError(f"missing page anchor: {name} p. {page} ({heading})")
                    text = f"{heading}\n{summary}"
                if not text and scope == "history" and page in asset["image_scan_pages"]:
                    continue  # The pinned comparison records an image-only archival page.
                if not text:
                    raise ValueError(f"empty projected page: {name} p. {page}")
                note = (page_notes or {}).get(page)
                self.add(row, locale, scope, text, asset["url"], asset["sha256"],
                         filename=name, page=page, evidence_kind="reviewed_excerpt" if claim else "pdf_page",
                         **({"review_note": note} if note else {}),
                         **release)

    def add(self, row, locale, scope, text, source, sha256, **metadata) -> None:
        layer, status = SCOPES[scope]
        item = {"listing_id": f"{row['id']:02d}", "book": row["listing"]["title"],
                "edition": "11", "layer": layer, "status": status, "scope": scope,
                "locale": locale, "source": source, "sha256": sha256, **metadata}
        self.documents.append({"page_content": text, "metadata": item})


def historical_assets(row: dict) -> dict:
    if row["listing"]["kind"] == "removed":
        en = next(key for key in ("en_vs_sept30_or_last_available", "en_vs_sept14", "en") if key in row)
        return {"en": body(row, en, "before"), "zh": body(row, "zh_historical_copy", "before")}
    return {locale: body(row, locale, "after") for locale in sorted(LANGUAGES)}


def stage_legends(row, rows, projection, policy) -> dict:
    key = f"{row['id']:02d}"
    prior, old_start, count = policy["legends_anchors"][key]
    comparison = row["en_legends_scope_comparison"]
    old_body = historical_assets(rows[prior - 1])["en"]
    new_body = body(row, "en", "after")
    expected = [[old_start + index, 2 + index] for index in range(count)]
    if (comparison["before"] != old_body or comparison["after"] != new_body
            or comparison["equal_page_anchors"] != expected or new_body["pages"] != count + 1
            or "Non-Legends content removed" not in " ".join(new_body["cover"])):
        raise ValueError(f"Legends page coverage mismatch: {key}")
    projection.pdf(row, new_body, "en", "legends", range(2, count + 2))
    return {"historical_listing": f"{prior:02d}", "old_pages": [old_start, old_start + count - 1],
            "new_pages": [2, count + 1], "comparison": "normalized_page_text_equal"}


def apply_disposition(row, rows, projection, policy) -> dict:
    key = f"{row['id']:02d}"
    disposition = policy["dispositions"][key]
    if disposition == "alias":
        if body(row, "en", "before") != body(rows[1], "en", "after"):
            raise ValueError("the Armageddon listing alias changed source identity")
        return {"disposition": disposition, "alias_of": "02"}
    if disposition == "reference":
        return {"disposition": disposition, "reference": body(row, "en", "after")["filename"]}
    if disposition == "reuse":
        return {"disposition": disposition, "projection_owner": "existing F5 or prior field ledger"}
    result = {"disposition": disposition}
    if disposition == "history":
        for locale, asset in historical_assets(row).items():
            notes = {35: policy["unresolved"]["09"]} if key == "09" and locale == "en" else None
            projection.pdf(row, asset, locale, "history", range(1, asset["pages"] + 1), page_notes=notes)
    elif disposition == "legends":
        result.update(stage_legends(row, rows, projection, policy))
    elif disposition == "general":
        for locale in sorted(LANGUAGES):
            asset = body(row, locale, "after")
            if asset["pages"] != 1:
                raise ValueError("Universal Rules Updates differs from reviewed coverage")
            projection.pdf(row, asset, locale, "general", range(1, 2))
    elif disposition == "preserve_aquila":
        result["projection_owner"] = "existing F5 ledger for other Imperial Agents fields"
        for locale, comparison in (("en", "en_vs_sept30_or_last_available"), ("zh", "zh")):
            projection.pdf(row, body(row, comparison, "before"), locale, "history", range(6, 8))
    else:
        for locale, page, scope, heading, summary in policy["claims"][key]:
            if locale not in LANGUAGES or scope not in CLAIM_SCOPES[disposition]:
                raise ValueError(f"unapproved locale or scope in row {key}")
            projection.pdf(row, body(row, locale, "after"), locale, scope,
                           range(page, page + 1), (heading, summary))
    return result


def verified_facts(evidence, agents_mfm, errata_receipt, rows, projection, originals) -> dict:
    guard_dir = evidence / "guard-preview"
    guard_raw = verified_bytes(guard_dir / "custodian-guard-sodality-preview.json", GUARD_RECEIPT)
    guard = json.loads(guard_raw)
    originals["custodian-guard-sodality-preview.json"] = guard_raw
    for key, (name, sha) in GUARD_INPUTS.items():
        if key == "article":
            originals["custodes-datasheet-preview-article.html"] = verified_bytes(guard_dir / name, sha)
        else:
            verify_file(guard_dir / name, sha)
    errata_raw = verified_bytes(errata_receipt, ERRATA_RECEIPT)
    errata = json.loads(errata_raw)
    originals["custodes-printed-errata.json"] = errata_raw
    for locale in sorted(LANGUAGES):
        asset = body(rows[0], locale, "after")
        receipt_source = errata["sources"][f"update-{locale}"]
        if (asset["url"], asset["sha256"]) != (receipt_source["url"], receipt_source["sha256"]):
            raise ValueError("errata receipt differs from the retained PDF")

    raw = verified_bytes(agents_mfm, AGENTS_MFM)
    originals["imperial-agents-mfm.html"] = raw
    aquila_name = "AQUILA KILL TEAM"
    prices = [row for row in extract_mfm(raw)["rows"] if row["unit"] == aquila_name]
    expected = [
        (20, "UNITS", "5 models", 110), (21, "UNITS", "10 models", 210),
        (57, "EVERY MODEL HAS THE IMPERIUM KEYWORD", "5 models", 110),
        (58, "EVERY MODEL HAS THE IMPERIUM KEYWORD", "10 models", 210),
    ]
    if [(row["ordinal"], row["section"], row["models"], row["cost"]) for row in prices] != expected:
        raise ValueError("Aquila MFM tiers changed")
    frozen_db = evidence / "f3-carrier-check.sqlite"
    verify_file(frozen_db, FROZEN_DB)
    with closing(sqlite3.connect(f"{frozen_db.resolve().as_uri()}?mode=ro&immutable=1", uri=True)) as db:
        unit = db.execute("SELECT name, faction_id FROM datasheets WHERE id = '000004174'").fetchone()
        bound = db.execute(
            "SELECT ordinal, section, models, cost, source_url FROM official_mfm_points "
            "WHERE faction_slug = 'imperial-agents' AND kind = 'unit' AND unit_name = ? "
            "AND source_sha256 = ? ORDER BY ordinal", (aquila_name, AGENTS_MFM),
        ).fetchall()
    agents_url = "https://mfm.warhammer-community.com/en/imperial-agents"
    if unit != ("Aquila Kill Team", "AoI") or bound != [(*row, agents_url) for row in expected]:
        raise ValueError("Aquila identity or price does not bind the frozen F3 copy")
    projection.add(rows[25], "en", "points",
                   "Imperial Agents Aquila Kill Team costs 110 points for 5 models or 210 points for 10 models. "
                   "Its current rule body is unverified in this packet.", agents_url, AGENTS_MFM,
                   unit_id="000004174", ordinal=[20, 21], evidence_kind="official_mfm_points")

    custodes_raw = verified_bytes(guard_dir / "adeptus-custodes.html", errata["sources"]["f3-mfm-raw"]["sha256"])
    originals["adeptus-custodes-mfm.html"] = custodes_raw
    mfm = extract_mfm(custodes_raw)
    auric = mfm["rows"][2:5]
    if [(row["unit"], row["models"], row["cost"]) for row in auric] != [
        ("AURIC CHAMPIONS", "Inspirational Exemplar", 10),
        ("AURIC CHAMPIONS", "Shroud of the Hidden Blade", 20),
        ("AURIC CHAMPIONS", "Superior Creation", 30),
    ]:
        raise ValueError("Auric MFM fields changed")
    dawneagle = mfm["cards"]["SHIELD-CAPTAIN ON DAWNEAGLE JETBIKE"]
    if dawneagle[dawneagle.index("LEADER") + 1] != "GYRFALCON JETBIKE SODALITY, VERTUS PRAETORS":
        raise ValueError("Dawneagle MFM Leader locator changed")
    custodes_url = guard["points"]["url"]
    custodes_sha = digest(custodes_raw)
    projection.add(rows[0], "en", "errata", "The official MFM Leader panel for the Shield-Captain on Dawneagle "
                   "Jetbike names Gyrfalcon Jetbike Sodality and Vertus Praetors as bodyguards.", custodes_url,
                   custodes_sha, locator="Shield-Captain on Dawneagle Jetbike / Leader",
                   evidence_kind="official_mfm_attachment_names")
    projection.add(rows[0], "en", "points", "Auric Champions MFM lists Inspirational Exemplar at 10 points, "
                   "Shroud of the Hidden Blade at 20 points, and Superior Creation at 30 points.",
                   custodes_url, custodes_sha, ordinal=[2, 3, 4], evidence_kind="official_mfm_points")
    projection.add(rows[0], "en", "points", "MFM prices Custodian Guard Sodality at 240 points for 3 models "
                   "for the first through third units and 270 points for 3 models for the fourth and later units.",
                   custodes_url, custodes_sha, ordinal=[51, 52], evidence_kind="official_mfm_points")

    guard_image = guard["sources"]["preview"]
    originals[guard_image["filename"]] = verified_bytes(guard_dir / guard_image["filename"], guard_image["sha256"])
    projection.add(rows[0], "en", "preview", "Custodian Guard Sodality public preview\n" +
                   json.dumps({key: value for key, value in guard["card"].items() if key not in {"source", "url", "article"}},
                              ensure_ascii=False), guard["card"]["url"], guard_image["sha256"],
                   filename=guard_image["filename"], evidence_kind="official_public_preview", effective_date=None)
    return {
        "aquila": {"id": "000004174", "name": unit[0], "faction_id": unit[1],
                   "decision": "preserve", "current_rule_body": "unverified", "historical_card_pages": [6, 7],
                   "frozen_db_sha256": FROZEN_DB, "official_mfm": {"source": agents_url, "sha256": AGENTS_MFM,
                                                                    "tiers": prices}},
        "custodes": {"printed_errata": "archive/custodes-printed-errata.json",
                     "blocked_carriers": [entry["id"] for entry in errata["entries"]],
                     "auric_mfm_points": auric, "dawneagle_mfm_bodyguards": ["Gyrfalcon Jetbike Sodality", "Vertus Praetors"],
                     "guard_preview": "archive/custodian-guard-sodality-preview.json",
                     "guard_candidate_identity": guard["identity"], "guard_points": guard["points"],
                     "mirror_only_profiles_imported": 0},
    }


def archived_comparisons(row: dict, disposition: str) -> dict:
    results = {}
    for label, comparison in comparisons(row).items():
        items = {"body_comparison": comparison["status"]}
        for side in ("before", "after"):
            if asset := comparison[side]:
                scope = "reference" if disposition == "alias" else disposition
                if label == "en_legends_scope_comparison":
                    scope = "mixed_faction_pack" if side == "before" else "legends"
                elif row["listing"]["title"].startswith("Faction Pack:") or (
                        side == "before" and label in {"zh_historical_copy", "zh_vs_retained_local_version"}):
                    scope = "mixed_faction_pack"
                items[side] = {"asset": asset["filename"], "pages": asset["pages"],
                               "original_scope": scope, "cover": asset["cover"],
                               "image_only_pages": asset["image_scan_pages"],
                               **release_metadata(asset["cover"])}
        results[label] = items
    return results


def build(evidence: Path, agents_mfm: Path, errata_receipt: Path, output: Path | None = None) -> dict:
    raw_policy = POLICY.read_bytes()
    policy = json.loads(raw_policy)
    rows, inventory, originals = load_packet(evidence, policy)
    archive, assets = archive_pdfs(evidence, inventory, output)
    projection = Projection(archive)
    decisions = {}
    for row in rows:
        key = f"{row['id']:02d}"
        decision = apply_disposition(row, rows, projection, policy)
        decisions[key] = {"listing": row["listing"], **decision,
                          "localized_listing": row.get("zh", {}).get("listing"),
                          "unresolved": policy["unresolved"].get(key),
                          "comparisons": archived_comparisons(row, decision["disposition"])}
    facts = verified_facts(evidence, agents_mfm, errata_receipt, rows, projection, originals)
    originals[POLICY.name] = raw_policy
    docs = projection.documents
    corpus = b"".join((json.dumps(doc, ensure_ascii=False, sort_keys=True) + "\n").encode("utf-8") for doc in docs)
    scopes = Counter()
    by_listing = {key: Counter() for key in decisions}
    pdf_names = set()
    for doc in docs:
        meta = doc["metadata"]
        scopes[meta["scope"]] += 1
        by_listing[meta["listing_id"]][f"{meta['scope']}:{meta['locale']}"] += 1
        if "page" in meta:
            pdf_names.add(meta["filename"])
    for key, decision in decisions.items():
        decision["documents"] = dict(by_listing[key])
    stats = {
        "listings": len(decisions), "pdf_archives": len(assets),
        "pdf_archive_bytes": sum(asset["bytes"] for asset in assets.values()),
        "dispositions": dict(Counter(policy["dispositions"].values())),
        "documents": len(docs), "documents_by_scope": dict(scopes),
        "pdfs_with_query_documents": len(pdf_names),
        "listings_with_documents": sum(bool(row["documents"]) for row in decisions.values()),
        "listings_without_documents": [key for key, row in decisions.items() if not row["documents"]],
        "current_cards_inserted": 0, "existing_unit_identities_preserved": 1,
        "blocked_current_carriers": len(facts["custodes"]["blocked_carriers"]),
    }
    manifest = {
        "version": 1, "corpus_sha256": digest(corpus), "counts": stats,
        "listings": decisions, "assets": assets, "facts": facts,
        "supporting_inputs": {f"archive/{name}": digest(raw) for name, raw in originals.items()},
    }
    if output:
        for name, raw in originals.items():
            (output / "archive" / name).write_bytes(raw)
        (output / CORPUS).write_bytes(corpus)
        (output / MANIFEST).write_bytes(json_bytes(manifest))
    return manifest


def stage(evidence: Path, agents_mfm: Path, errata_receipt: Path, output: Path) -> dict:
    output = output.absolute()
    if output.exists() or output.is_symlink():
        raise FileExistsError(f"stage already exists: {output}")
    lock = output.with_name(f".{output.name}.lock")
    # Keep the final name absent until verification and materialization finish.
    with lock.open("x", encoding="utf-8"):
        pass
    try:
        with TemporaryDirectory(prefix=f".{output.name}-", dir=output.parent) as work:
            bundle = Path(work) / "bundle"
            manifest = build(evidence, agents_mfm, errata_receipt, bundle)
            if output.exists() or output.is_symlink():
                raise FileExistsError(f"stage already exists: {output}")
            bundle.rename(output)
        return manifest
    finally:
        lock.unlink()


def select_documents(bundle: Path, locale: str, scope: str = "general", listing: str | None = None) -> list[dict]:
    if locale not in LANGUAGES or scope not in SCOPES or (listing is not None and listing not in LISTINGS):
        raise ValueError("unknown locale, scope or listing")
    manifest = json.loads((bundle / MANIFEST).read_bytes())
    if manifest.get("version") != 1:
        raise ValueError("unsupported adoption manifest version")
    data = verified_bytes(bundle / CORPUS, manifest["corpus_sha256"])
    matches = []
    for line in data.splitlines():
        doc = json.loads(line)
        meta = doc["metadata"]
        if (meta["locale"] == locale and meta["scope"] == scope
                and (listing is None or meta["listing_id"] == listing)):
            matches.append(doc)
    return matches


def query(bundle: Path, text: str, locale: str, scope: str = "general",
          listing: str | None = None, limit: int = 5) -> list[dict]:
    import jieba
    from langchain_community.retrievers import BM25Retriever
    from langchain_core.documents import Document

    if not text.strip() or limit < 1:
        raise ValueError("query text and positive result limit are required")
    selected = select_documents(bundle, locale, scope, listing)
    if not selected:
        return []

    def tokenize(value):
        return [token for token in jieba.cut_for_search(value.casefold()) if any(map(str.isalnum, token))]

    terms = set(tokenize(text))
    retriever = BM25Retriever.from_documents([Document(**doc) for doc in selected],
                                             k=len(selected), preprocess_func=tokenize)
    hits = [doc for doc in retriever.invoke(text) if terms.intersection(tokenize(doc.page_content))]
    return [{"page_content": hit.page_content, "metadata": hit.metadata} for hit in hits[:limit]]


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="command", required=True)
    for command in ("dry-run", "stage"):
        action = sub.add_parser(command)
        action.add_argument("--evidence", required=True, type=Path)
        action.add_argument("--agents-mfm", required=True, type=Path)
        action.add_argument("--errata-receipt", required=True, type=Path)
        if command == "stage":
            action.add_argument("--output", required=True, type=Path, help="a new scratch directory")
    search = sub.add_parser("query")
    search.add_argument("--bundle", required=True, type=Path)
    search.add_argument("--locale", required=True, choices=sorted(LANGUAGES))
    search.add_argument("--scope", default="general", choices=sorted(SCOPES))
    search.add_argument("--listing", choices=sorted(LISTINGS))
    search.add_argument("--limit", type=int, default=5)
    search.add_argument("text")
    args = parser.parse_args()
    try:
        if args.command == "query":
            result = query(args.bundle, args.text, args.locale, args.scope, args.listing, args.limit)
        else:
            inputs = (args.evidence, args.agents_mfm, args.errata_receipt)
            manifest = stage(*inputs, args.output) if args.command == "stage" else build(*inputs)
            result = {"counts": manifest["counts"], "corpus_sha256": manifest["corpus_sha256"],
                      "manifest_sha256": digest(json_bytes(manifest))}
    except (OSError, ValueError, KeyError, IndexError, sqlite3.Error) as exc:
        parser.exit(2, f"F3/F4 source adoption: {exc}\n")
    print(json.dumps(result, ensure_ascii=True, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
