"""Reconcile frozen Custodes evidence. Reads pinned files and creates one JSON report."""
from __future__ import annotations

import argparse
from collections import Counter, defaultdict
from datetime import date
import hashlib
from html import unescape
import json
from pathlib import Path
import re
import sys
import unicodedata


FACTION = "AC"
MATCHED = "matched_play"
BOARDING = "boarding_actions"
LEGENDS = "legends"
VERIFIED = "verified"
CONFLICT = "conflict"
MISSING = "no_evidence"


def name_key(value):
    value = unicodedata.normalize("NFKC", unescape(value or "")).casefold()
    return " ".join(re.findall(r"\w+", value.replace("’", "'").replace("'", "")))


def body(value):
    return " ".join(unescape(re.sub(r"<[^>]*>", " ", value or "")).split())


def fingerprint(value):
    return hashlib.sha256(json.dumps(value, sort_keys=True, ensure_ascii=False).encode()).hexdigest()


def group(rows, key):
    result = defaultdict(list)
    for row in rows:
        result[key(row)].append(row)
    return result


def count_status(rows):
    return dict(Counter(row["status"] for row in rows))


def load_sources(path, output):
    manifest = json.loads(path.read_bytes().decode("utf-8-sig"))
    if manifest["version"] != 1:
        raise ValueError("unsupported sources manifest version")
    if path.resolve() == output.resolve():
        raise ValueError("output would overwrite the sources manifest")
    sources, files = {}, {}
    for source, entry in manifest["sources"].items():
        meta = {key: value for key, value in entry.items() if key != "path"}
        if not (meta.get("url") or meta.get("reference")) or not meta["edition"] or not meta["authority"]:
            raise ValueError(f"incomplete provenance: {source}")
        if meta.get("effective_date") is not None:
            if (meta.get("effective_date_basis") not in {"printed", "explicit_announcement"}
                    or not meta.get("effective_date_locator")):
                raise ValueError(f"{source}: effective date requires printed or explicitly announced evidence")
            date.fromisoformat(meta["effective_date"])
        meta.setdefault("effective_date", None)
        sources[source] = meta
        if "path" not in entry:
            if meta.get("status") != MISSING or not meta.get("reason"):
                raise ValueError(f"unavailable source requires a reason: {source}")
            continue
        file = (path.parent / entry["path"]).resolve(strict=True)
        if file == output.resolve():
            raise ValueError(f"output would overwrite source: {source}")
        raw = file.read_bytes()
        if hashlib.sha256(raw).hexdigest() != meta["sha256"].lower():
            raise ValueError(f"hash mismatch: {source}")
        files[source] = raw
    for source, meta in sources.items():
        for dependency in meta.get("derived_from", []):
            if dependency not in files:
                raise ValueError(f"unbound raw dependency for {source}: {dependency}")
    return manifest, sources, files


def pipe_rows(raw):
    """Read Wahapedia pipe records, whose HTML descriptions can span physical lines."""
    lines = iter(enumerate(raw.decode("utf-8-sig").splitlines(), 1))
    _, header = next(lines)
    columns = header.split("|")
    if columns[-1] or len(set(columns)) != len(columns):
        raise ValueError("invalid pipe header")
    pending = []
    for line_no, line in lines:
        # Match the retained extractor's treatment of blank physical lines.
        if not line.strip():
            continue
        if not pending:
            start = line_no
        pending.append(line)
        if sum(part.count("|") for part in pending) < len(columns) - 1:
            continue
        fields = "\n".join(pending).split("|")
        if len(fields) != len(columns) or fields[-1]:
            raise ValueError(f"invalid pipe record at line {start}")
        yield dict(zip(columns[:-1], fields[:-1]), source_line=start)
        pending.clear()
    if pending:
        raise ValueError(f"unfinished pipe record at line {start}")


def check_mirror_capture(mirror, tables, files):
    """Check the scoped extract against every raw row in the declared faction scope."""
    owners = {row["id"] for row in mirror["Datasheets"] if row["faction_id"] == FACTION}
    parents = {row["id"] for row in mirror.get("Detachments", [])}
    enhancements = {row["id"] for row in mirror.get("Enhancements", [])}
    for table, source in tables.items():
        rows = list(pipe_rows(files[source]))
        if table == "Abilities":
            linked = {row.get("ability_id") for row in mirror.get("Datasheets_abilities", [])}
            # The retained extractor emits linked rows in ID order.
            if mirror.get("Linked_abilities", []) != sorted(
                (row for row in rows if row["id"] in linked), key=lambda row: row["id"],
            ):
                raise ValueError("linked ability extract disagrees with pinned Abilities.csv")
        if table in {"Source", "Last_update", "Factions"}:
            scoped = rows
        elif table == "Datasheets_leader":
            scoped = [row for row in rows if {row["leader_id"], row["attached_id"]} & owners]
        elif table.startswith("Datasheets_"):
            scoped = [row for row in rows if row["datasheet_id"] in owners]
        elif table == "Enhancements_wargear":
            scoped = [row for row in rows if row["enhancement_id"] in enhancements]
        elif table == "Detachments_chapter_dp":
            scoped = [row for row in rows if row["detachment_id"] in parents]
        else:
            scoped = [row for row in rows if row.get("faction_id") == FACTION]
        if mirror[table] != scoped:
            raise ValueError(f"{table} extract disagrees with pinned CSV")


def check_printed_updates(files, sources, mirror, mfm, tables):
    """Verify the retained F5.4 literal anchors at their original PDF pages."""
    import fitz

    review = json.loads(files["f54-custodes-update"])["entries"]
    results = []
    for entry in review:
        refs = []
        for language in ("english", "chinese"):
            key = f"printed-update-{language}"
            claim = entry[language]
            meta = sources[key]
            if (claim["url"] != meta["url"] or claim["printed_version"] != meta["revision"]
                    or claim["printed_date"] != meta["printed_date"] or meta["effective_date"] is not None):
                raise ValueError(f"printed update metadata disagrees: {key}")
            with fitz.open(stream=files[key], filetype="pdf") as pdf:
                page = pdf[claim["page"] - 1].get_text()
            quote = " ".join(claim["quote"].split())
            if quote not in " ".join(page.split()):
                raise ValueError(f"printed update literal anchor disagrees: {key} {entry['id']}")
            refs.append({"source": key, "page": claim["page"]})
        if entry["kind"] == "enhancement replacement":
            rows = [row for row in mirror.get("Enhancements", []) if row["detachment"] == entry["detachment"]
                    and row["name"] == entry["rule"]]
            official = [mfm_ref(row) for row in mfm["rows"] if row["kind"] == "enhancement"
                        and name_key(row["unit"]) == name_key(entry["detachment"])
                        and name_key(row["models"]) == name_key(entry["rule"])]
            anchors = ("Once per battle, per army", "3 wounds remaining")
            agreement = len(rows) == len(official) == 1 and all(
                anchor in body(rows[0]["description"]) for anchor in anchors
            )
            refs.extend(mirror_ref(tables, "Enhancements", row) for row in rows)
            refs.extend(official)
        elif entry["kind"] == "core ability addition":
            name = name_key(entry["unit"])
            cards = [row for row in mirror["Datasheets"] if name_key(row["name"]) == name]
            leader = [row for row in mirror["Linked_abilities"] if row["name"] == entry["rule"]]
            owner_ids = {row["id"] for row in cards}
            leader_ids = {row["id"] for row in leader}
            core = [row for row in mirror["Datasheets_abilities"] if row["datasheet_id"] in owner_ids
                    and row["type"] == "Core" and row["ability_id"] in leader_ids]
            attachments = [row for row in mirror["Datasheets_leader"] if row["leader_id"] in owner_ids]
            attached_ids = {row["attached_id"] for row in attachments}
            actual = {name_key(row["name"]) for row in mirror["Datasheets"] if row["id"] in attached_ids}
            mfm_cards = [card for title, card in mfm.get("cards", {}).items() if name_key(title) == name]
            official = set()
            if len(mfm_cards) == 1 and "LEADER" in mfm_cards[0]:
                contents = mfm_cards[0]
                official = {name_key(value) for value in contents[contents.index("LEADER") + 1].split(",")}
            agreement = len(cards) == len(core) == 1 and actual == official and bool(official)
            refs.extend(mirror_ref(tables, "Datasheets_abilities", row) for row in core)
            refs.extend(mirror_ref(tables, "Datasheets_leader", row) for row in attachments)
            refs.append({"source": "mfm", "locator": f"{entry['unit']} card / LEADER",
                         "bodyguard_keys": sorted(official)})
        else:
            raise ValueError(f"unrecognized Printed Product Update kind: {entry['kind']}")
        results.append({"id": entry["id"], "rule": entry["rule"], "mode": MATCHED,
                        "status": VERIFIED if agreement else CONFLICT, "provenance": refs})
    return results


def extract_mfm(raw):
    """Read the actual card and tier headings, including the wargear option tier."""
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
    from db_compile.mfm import _resolve_rsc_placeholders
    from db_compile.mfm_source import _price, _Tree

    nodes = list(_Tree(_resolve_rsc_placeholders(raw.decode("utf-8"))).root.walk())
    rows, detachments, cards = [], [], {}
    section = "UNITS"
    for node in nodes:
        if node.tag == "h3":
            section = node.text().upper()
        if "print:break-inside-avoid-page" not in node.classes():
            continue
        contents = list(node.walk())
        prices = {child: _price(child) for child in contents if child.tag == "li" and "pts" in child.text()}
        if not prices:
            continue
        headers = [child.text() for child in contents if "text-xl" in child.classes()
                   and ("font-bold" in child.classes() or child.tag == "span")]
        name, = headers
        is_detachment = any(child.text() == "ENHANCEMENTS" for child in contents)
        if is_detachment:
            dp, = {int(child.text()[:-2]) for child in contents if child.tag == "span"
                   and re.fullmatch(r"\d+DP", child.text())}
            dispositions = [child.text() for child in contents
                            if child.tag == "div" and "background-color" in child.attrs.get("style", "")]
            detachments.append({"name": name, "dp": dp, "disposition": dispositions})
        cards[name] = list(dict.fromkeys(child.text() for child in contents if child.tag in {"div", "span"}
                                         and child.text() and all(isinstance(c, str) for c in child.children)))
        tier = None
        for child in contents:
            if child.tag == "div" and re.fullmatch(r"YOUR .+ COSTS?|ENHANCEMENTS|WARGEAR OPTIONS", child.text()):
                tier = child.text()
            if child in prices:
                if not tier or not prices[child]:
                    raise ValueError(f"unbound MFM price context: {name}: {child.text()}")
                models, cost = prices[child]
                rows.append(dict(ordinal=len(rows), section=section, tier=tier, unit=name,
                                 kind="enhancement" if is_detachment else "unit", models=models, cost=cost))
    raw_count = sum(node.tag == "li" and bool(re.search(r"\bpts\b", node.text())) for node in nodes)
    if len(rows) != raw_count or not rows:
        raise ValueError("MFM price extraction did not account for every price row")
    return {"rows": rows, "detachments": detachments, "cards": cards}


def cross_check_f3_mfm(mfm, raw, snapshot):
    page = snapshot["source_snapshot"]["pages"]["adeptus-custodes"]
    if hashlib.sha256(raw).hexdigest() != page["sha256"]:
        raise ValueError("raw MFM does not match F3 trial cache")
    if len(mfm["rows"]) != page["price_rows"] or len(page["rows"]) != page["price_rows"]:
        raise ValueError("F3 MFM row count differs from the raw extract")
    discrepancies = []
    fields = ("kind", "section", "unit", "tier", "models", "cost")
    for index, (current, trial) in enumerate(zip(mfm["rows"], page["rows"])):
        if current["ordinal"] != index:
            raise ValueError("disordered raw MFM ordinals")
        differences = {field: {"raw_extract": current[field], "f3_trial": trial[field]}
                       for field in fields if current[field] != trial[field]}
        if differences:
            discrepancies.append({"status": CONFLICT, "mfm": mfm_ref(current),
                                  "f3": {"source": "f3-mfm-cache", "ordinal": index},
                                  "differences": differences})
    if mfm["detachments"] != page["detachments"]:
        discrepancies.append({"status": CONFLICT, "mfm": {"source": "mfm", "locator": "detachment cards"},
                              "f3": {"source": "f3-mfm-cache", "locator": "detachments"}})
    return {"status": CONFLICT if discrepancies else VERIFIED, "rows_compared": page["price_rows"],
            "discrepancies": discrepancies}


def mirror_ref(tables, table, row):
    if table == "Linked_abilities":
        table = "Abilities"
    return {"source": tables.get(table, "mirror"), "table": table, "line": row["source_line"]}


def mfm_ref(row):
    return {"source": "mfm", "ordinal": row["ordinal"], "section": row["section"],
            "unit": row["unit"], "tier": row["tier"], "models": row["models"], "cost": row["cost"]}


def source_mode(row, books):
    if "mode" in row:
        return row["mode"]
    book = books[row["source_id"]]
    return LEGENDS if "legend" in book["name"].casefold() else MATCHED


def tier_key(tier):
    return re.sub(r"\s*\+\s*", "+", tier.casefold())


def point_key(tier, model):
    return tier_key(tier), name_key(model)


def points_comparison(mirror_costs, official):
    """Join both directions by full tier and model/option label, retaining multiplicity."""
    left = group(mirror_costs, lambda row: point_key(row["tier"], row["models"]))
    right = group(official, lambda row: point_key(row["tier"], row["models"]))
    checks = []
    for key in sorted(left.keys() | right.keys()):
        prior, current = left[key], right[key]
        if len(prior) > 1 or len(current) > 1:
            status = CONFLICT
        elif not prior or not current:
            status = MISSING
        else:
            status = VERIFIED if prior[0]["cost"] == current[0]["cost"] else CONFLICT
        checks.append({"status": status, "mirror": prior, "mfm": [mfm_ref(row) for row in current]})
    return checks


def mirror_costs_for_unit(rows, tables):
    result = []
    tier = ""
    for row in rows:
        if not row["cost"]:
            tier = row["description"]
        else:
            result.append({"tier": tier, "models": row["description"], "cost": int(row["cost"]),
                           "ref": mirror_ref(tables, "Datasheets_models_cost", row)})
    return result


UNIT_FIELDS = {
    "Datasheets_models": ("name", "M", "T", "Sv", "W", "Ld", "OC"),
    "Datasheets_unit_composition": ("description",),
    "Datasheets_wargear": ("name", "range", "type", "A", "BS_WS", "S", "AP", "D"),
    "Datasheets_abilities": (),
    "Datasheets_keywords": ("keyword",),
    "Datasheets_options": ("description",),
}


def audit_units(mirror, prior, mfm, tables, notes):
    books = {row["id"]: row for row in mirror.get("Source", [])}
    linked = {row["id"]: row for row in mirror.get("Linked_abilities", [])}
    cards = [row for row in mirror["Datasheets"] if row["faction_id"] == FACTION]
    ids = group(cards, lambda row: row["id"])
    matched = group((row for row in cards if source_mode(row, books) == MATCHED),
                    lambda row: name_key(row["name"]))
    official = group((row for row in mfm["rows"] if row["kind"] == "unit"),
                     lambda row: name_key(row["unit"]))
    children = {table: group(mirror.get(table, []), lambda row: row["datasheet_id"])
                for table in (*UNIT_FIELDS, "Datasheets_models_cost", "Datasheets_detachment_abilities",
                              "Datasheets_stratagems", "Datasheets_enhancements")}
    attachments = group(mirror.get("Datasheets_leader", []), lambda row: row["leader_id"])
    attachable = group(mirror.get("Datasheets_leader", []), lambda row: row["attached_id"])
    reverse = []
    for card in cards:
        unit_id, key = card["id"], name_key(card["name"])
        mode = source_mode(card, books)
        unit_points = official.get(key, []) if mode == MATCHED else []
        duplicate = len(ids[unit_id]) != 1 or (mode == MATCHED and len(matched[key]) != 1)
        missing = [] if body(card.get("loadout")) else ["loadout"]
        refs = {"datasheet": [mirror_ref(tables, "Datasheets", card)]}
        if card.get("source_id") in books:
            refs["book"] = [mirror_ref(tables, "Source", books[card["source_id"]])]
        for table, fields in UNIT_FIELDS.items():
            rows = children[table][unit_id]
            if (not rows and table != "Datasheets_options") or any(
                not all(body(row.get(field)) for field in fields) for row in rows
            ):
                missing.append(table)
            refs[table] = [mirror_ref(tables, table, row) for row in rows]
        for row in children["Datasheets_abilities"][unit_id]:
            reference = row.get("ability_id")
            if reference:
                other = linked.get(reference)
                if not other or not (body(other.get("name")) and body(other.get("description"))):
                    missing.append(f"unbound ability {reference}")
                else:
                    refs.setdefault("ability_targets", []).append(mirror_ref(tables, "Linked_abilities", other))
            elif not (body(row.get("name")) and body(row.get("description"))):
                missing.append(f"empty inline ability at {row['source_line']}")
        for table in ("Datasheets_detachment_abilities", "Datasheets_stratagems", "Datasheets_enhancements"):
            refs[table] = [mirror_ref(tables, table, row) for row in children[table][unit_id]]
        owned_links = attachments[unit_id] + [row for row in attachable[unit_id] if row["leader_id"] != unit_id]
        refs["attachments"] = [dict(mirror_ref(tables, "Datasheets_leader", row),
                                    leader_id=row["leader_id"], attached_id=row["attached_id"],
                                    status=VERIFIED if len(ids[row["leader_id"]]) == len(ids[row["attached_id"]]) == 1
                                    else MISSING)
                               for row in owned_links]
        cost_rows = mirror_costs_for_unit(children["Datasheets_models_cost"][unit_id], tables)
        comparison = points_comparison(cost_rows, unit_points)
        point_statuses = {row["status"] for row in comparison}
        sections = {row["section"] for row in unit_points}
        point_status = (CONFLICT if duplicate or len(sections) > 1 or CONFLICT in point_statuses else
                        VERIFIED if unit_points and point_statuses == {VERIFIED} else MISSING)
        note = notes.get("gap_observations", {}).get(unit_id, {})
        body_status = (CONFLICT if duplicate or note.get("conflict") else MISSING if missing else VERIFIED)
        reverse.append({"id": unit_id, "name": card["name"], "mode": mode,
                        "source_id": card.get("source_id"), "body_status": body_status,
                        "missing_body_parts": sorted(set(missing)), "parts": refs,
                        "model_names": [row["name"] for row in children["Datasheets_models"][unit_id]],
                        "weapon_names": [row["name"] for row in children["Datasheets_wargear"][unit_id]],
                        "points_status": point_status, "points": [mfm_ref(row) for row in unit_points],
                        "price_comparison": comparison, "observation": note or None})
    by_id = group(reverse, lambda row: row["id"])
    forward = []
    for key, points in sorted(official.items()):
        candidates = matched[key]
        if len(candidates) == 1 and len(by_id[candidates[0]["id"]]) == 1:
            result = by_id[candidates[0]["id"]][0]
            statuses = {result["body_status"], result["points_status"]}
            status = CONFLICT if CONFLICT in statuses else MISSING if MISSING in statuses else VERIFIED
        else:
            status = CONFLICT if candidates else MISSING
        forward.append({"name": points[0]["unit"], "mode": MATCHED, "status": status,
                        "mirror_ids": [row["id"] for row in candidates],
                        "points": [mfm_ref(row) for row in points]})
    local = group(prior["units"], lambda row: row["id"])
    local_by_name = group(prior["units"], lambda row: name_key(row["name_en"]))
    local_cards = group(prior.get("datasheets", []), lambda row: row["id"])
    local_models = group(prior.get("models", []), lambda row: row["unit_id"])
    local_weapons = group(prior.get("weapons", []), lambda row: row["unit_id"])
    local_abilities = group(prior.get("abilities", []), lambda row: row["owner_id"])
    comparisons = []
    for unit_id in sorted(local.keys() | ids.keys()):
        existing, current = local[unit_id], ids[unit_id]
        old = existing[0] if len(existing) == 1 else None
        new = current[0] if len(current) == 1 else None
        status = MISSING
        differences = []
        if len(existing) > 1 or len(current) > 1:
            status = CONFLICT
        elif old and new:
            def model_key(row, fields):
                return tuple(name_key(row[field]) if field == "name" else row[field] for field in fields)

            if name_key(old["name_en"]) != name_key(new["name"]):
                differences.append("same ID, different name")
            if source_mode(new, books) != MATCHED:
                differences.append("mode")
            if len(local_cards[unit_id]) != 1:
                differences.append("prior_datasheet_binding")
            else:
                old_card = local_cards[unit_id][0]
                for field in ("loadout", "transport", "leader_head", "leader_footer", "damaged_description"):
                    if body(old_card.get(field)) != body(new.get(field)):
                        differences.append(field)
            before_models = local_models[unit_id]
            after_models = children["Datasheets_models"][unit_id]
            if Counter(model_key(row, ("name", "m", "t", "sv", "invuln", "w", "ld", "oc")) for row in before_models) != Counter(
                model_key(row, ("name", "M", "T", "Sv", "inv_sv", "W", "Ld", "OC")) for row in after_models
            ):
                differences.append("model_profiles")
            local_fields = ("name_en", "range", "a", "bs_ws", "s", "ap", "d")
            mirror_fields = ("name", "range", "A", "BS_WS", "S", "AP", "D")
            if Counter(tuple(name_key(row[f]) if f == "name_en" else row[f] for f in local_fields)
                       for row in local_weapons[unit_id]) != Counter(tuple(model_key(row, mirror_fields))
                       for row in children["Datasheets_wargear"][unit_id]):
                differences.append("weapon_profiles")
            status = CONFLICT if differences else VERIFIED
        comparisons.append({"id": unit_id, "status": status, "differences": differences,
                            "prior": [dict(source="prior", table="units", id=row["id"], name=row["name_en"])
                                      for row in existing],
                            "prior_ability_ids": [row["id"] for row in local_abilities[unit_id]],
                            "mirror": [mirror_ref(tables, "Datasheets", row) for row in current],
                            "prior_same_title_ids": [row["id"] for row in local_by_name[name_key(new["name"])]]
                            if new else [],
                            "mirror_same_title_ids": [row["id"] for row in matched[name_key(old["name_en"])]]
                            if old else []})
    return {"mfm_to_mirror": forward, "mirror_to_mfm": reverse, "prior_vs_mirror": comparisons}


def enhancement_key(label):
    return name_key(re.sub(r"\s*\(upgrade\)\s*$", "", label, flags=re.IGNORECASE))


def audit_rules(prior, mirror, mfm, tables):
    old_parents = prior.get("detachment_containers", [])
    new_parents = [row for row in mirror.get("Detachments", []) if row["faction_id"] == FACTION]
    new_parent_ids = group(new_parents, lambda row: row["id"])
    mode_by_id = {row["id"]: BOARDING if row["type"] == "Boarding Actions" else MATCHED
                  for row in new_parents}
    boarding_prior_ids = {"000000909", "000000910"}
    old_parent_names = group(old_parents, lambda row: name_key(row["name"]))
    family = {
        "containers": (old_parents, new_parents, "Detachments", "name"),
        "detachment_rules": (prior.get("detachments", []), mirror.get("Detachment_abilities", []),
                             "Detachment_abilities", "name_en"),
        "stratagems": (prior.get("stratagems", []), mirror.get("Stratagems", []), "Stratagems", "name_en"),
        "enhancements": (prior.get("enhancements", []), mirror.get("Enhancements", []), "Enhancements", "name"),
        "army_rules": ([row for row in prior.get("abilities", []) if row.get("id") == "000008391"],
                       mirror.get("Abilities", []), "Abilities", "name_en"),
    }
    mfm_dets = group(mfm["detachments"], lambda row: name_key(row["name"]))
    mfm_enh = group((row for row in mfm["rows"] if row["kind"] == "enhancement"),
                    lambda row: (name_key(row["unit"]), enhancement_key(row["models"])))
    result = {}
    for kind, (old, new, table, old_name) in family.items():
        previous, current = defaultdict(list), defaultdict(list)
        ids_old, ids_new = group(old, lambda row: row["id"]), group(new, lambda row: row["id"])
        for row in old:
            parent = row.get("detachment_name", row.get("detachment", ""))
            candidates = old_parent_names[name_key(parent)]
            parent_id = row.get("detachment_id") or (candidates[0]["id"] if len(candidates) == 1 else None)
            mode = BOARDING if (row["id"] in boarding_prior_ids and kind == "containers"
                                or parent_id in boarding_prior_ids or row.get("type") == "Boarding Actions") else MATCHED
            previous[(mode, name_key(parent), name_key(row[old_name]))].append(row)
        unbound = []
        for row in new:
            if row.get("faction_id", FACTION) != FACTION:
                continue
            parent_id = row.get("detachment_id")
            parent = row.get("detachment", "")
            if parent_id is not None and (len(new_parent_ids[parent_id]) != 1
                                         or name_key(new_parent_ids[parent_id][0]["name"]) != name_key(parent)):
                unbound.append(dict(mirror_ref(tables, table, row), id=row["id"], parent_id=parent_id,
                                    status=CONFLICT, reason="unbound exact parent"))
                continue
            mode = mode_by_id.get(parent_id or row["id"], MATCHED)
            current[(mode, name_key(parent), name_key(row["name"]))].append(row)
        checks = []
        for key in sorted(previous.keys() | current.keys()):
            mode, parent, name = key
            left, right = previous[key], current[key]
            ref = [dict(mirror_ref(tables, table, row), id=row["id"], name=row["name"],
                        parent_id=row.get("detachment_id"),
                        body_sha256=fingerprint(body(row.get("description"))) if body(row.get("description")) else None)
                   for row in right]
            prior_refs = [dict(source="prior", table=kind, id=row["id"], name=row[old_name],
                               parent_id=row.get("detachment_id")) for row in left]
            status = CONFLICT if len(left) > 1 or len(right) > 1 else MISSING
            change = "mirror_only" if not left else "prior_only" if not right else "compared"
            if len(left) == len(right) == 1:
                v1, v2 = left[0], right[0]
                prior_body = v1.get("rule_text", v1.get("description", v1.get("text_zh")))
                if kind == "containers":
                    status = VERIFIED if v1["id"] == v2["id"] else CONFLICT
                elif body(prior_body) and body(v2.get("description")):
                    status = VERIFIED if body(prior_body) == body(v2["description"]) else CONFLICT
            if right and kind != "containers" and any(not row["body_sha256"] for row in ref):
                change = "missing_mirror_body"
            official = []
            points_status = MISSING
            if mode == MATCHED and kind == "containers":
                official = [dict(row, source="mfm", locator=f"detachment card: {row['name']}") for row in mfm_dets[name]]
                if len(right) == len(official) == 1:
                    dp, disposition = right[0].get("dp"), right[0].get("force_disposition", "")
                    match = str(official[0]["dp"]) == dp and Counter(map(name_key, disposition.split(","))) == Counter(map(name_key, official[0]["disposition"]))
                    points_status = VERIFIED if match else CONFLICT
            if mode == MATCHED and kind == "enhancements":
                official = [mfm_ref(row) for row in mfm_enh[(parent, name)]]
                if len(right) == len(official) == 1:
                    matches_upgrade = bool(re.search(r"\(upgrade\)\s*$", official[0]["models"], re.I))
                    matches_cost = right[0].get("cost") == str(official[0]["cost"])
                    points_status = VERIFIED if matches_cost and matches_upgrade == (right[0].get("upgrade") == "true") else CONFLICT
            for row in ref:
                if kind == "enhancements":
                    row["weapon_profiles"] = [mirror_ref(tables, "Enhancements_wargear", weapon)
                                              for weapon in mirror.get("Enhancements_wargear", [])
                                              if weapon["enhancement_id"] == row["id"]]
            checks.append({"mode": mode, "parent_key": parent or None, "name_key": name,
                           "status": status, "comparison": change, "prior": prior_refs, "mirror": ref,
                           "mirror_body_status": (VERIFIED if len(ref) == 1 and ref[0]["body_sha256"]
                                                  else CONFLICT if len(ref) > 1 else MISSING),
                           "mfm": official, "points_status": points_status})
        reuse = []
        for entity_id in sorted(ids_old.keys() & ids_new.keys()):
            left, right = ids_old[entity_id], ids_new[entity_id]
            left_names = {(name_key(row.get("detachment_name", row.get("detachment", ""))),
                           name_key(row[old_name])) for row in left}
            right_names = {(name_key(row.get("detachment", "")), name_key(row["name"])) for row in right}
            if left_names != right_names:
                reuse.append({"id": entity_id, "status": CONFLICT, "prior_keys": sorted(left_names),
                              "mirror_keys": sorted(right_names),
                              "mirror": [mirror_ref(tables, table, row) for row in right]})
        result[kind] = {"rows": checks, "unbound": unbound, "id_reuse": reuse}
    named_current = {(kind, row["parent_key"] or "", row["name_key"]) for kind in ("containers", "enhancements")
                     for row in result[kind]["rows"] if row["mode"] == MATCHED and row["mirror"]}
    result["mfm_without_mirror"] = [dict(mfm_ref(row), status=MISSING) for key, rows in sorted(mfm_enh.items())
                                    if ("enhancements", *key) not in named_current for row in rows]
    result["mfm_without_mirror"] += [dict(source="mfm", locator=f"detachment card: {row['name']}", status=MISSING)
                                     for name, rows in sorted(mfm_dets.items())
                                     if ("containers", "", name) not in named_current for row in rows]
    return result


def check_observations(observations, files):
    for note in observations.get("retirement_observations", {}).values():
        text = body(files[note["source"]].decode("utf-8-sig"))
        for anchor in note["anchors"]:
            if anchor.casefold() not in text.casefold():
                raise ValueError(f"missing official retirement/continuity anchor: {anchor}")
    for note in observations.get("gap_observations", {}).values():
        if note["source"] not in files or not note.get("locator"):
            raise ValueError("unbound gap observation")


def audit_hypotheses(data, units):
    points = {name_key(row["name"]): row for row in units["mfm_to_mirror"]}
    gaps = []
    prior_names = group(data["prior"]["units"], lambda row: name_key(row["name_en"]))
    for report in data["gaps"]["unbound_new_units"]:
        name = report["mfm_title"]
        key = name_key(name)
        match = points.get(key)
        prior = prior_names[key]
        status = match["status"] if match else MISSING
        if prior or (match and report["mfm_ordinals"] != [row["ordinal"] for row in match["points"]]):
            status = CONFLICT
        gaps.append({"name": name, "mode": MATCHED, "status": status,
                     "reported": {"source": "gaps", "locator": f"unbound_new_units/{name}"},
                     "prior_matches": [{"source": "prior", "table": "units", "id": row["id"]} for row in prior],
                     "coverage": match})
    previous = {row["id"]: row for row in data["prior"]["units"]}
    reverse = group(units["mirror_to_mfm"], lambda row: row["id"])
    retirements = []
    observations = data.get("observations", {}).get("retirement_observations", {})
    for row in data.get("retirements", {}).get("old_units", []):
        entity_id, name = row["id"], row["name_en"]
        prior = previous.get(entity_id)
        match = reverse[entity_id]
        note = observations.get(entity_id)
        status = MISSING
        if prior is None or name_key(prior["name_en"]) != name_key(name) or name_key(name) in points:
            status = CONFLICT
        elif note and note["finding"] == "continues":
            status = CONFLICT
        elif note and note["finding"] == "moves_to_legends":
            if (len(match) == 1 and match[0]["mode"] == LEGENDS
                    and name_key(match[0]["name"]) == name_key(name)):
                status = VERIFIED
            elif match:
                status = CONFLICT
        retirements.append({"id": entity_id, "name": name, "mode": MATCHED, "status": status,
                            "reported": {"source": "retirements", "locator": f"units/{entity_id}"},
                            "prior": {"source": "prior", "table": "units", "id": entity_id} if prior else None,
                            "historic_points": row.get("price_evidence", {}).get("active", []),
                            "faction_pack": row.get("faction_pack", {}), "observation": note,
                            "mirror": [{"id": card["id"], "mode": card["mode"], "name": card["name"],
                                        "ref": card["parts"]["datasheet"][0]} for card in match]})
    return gaps, retirements


def check_f3_membership(files, prior, retirements):
    trial = json.loads(files["f3-candidate-diff"])
    prior_ids = {row["id"] for row in prior["units"]}
    deltas = trial["active_membership"]
    lost = [row for row in deltas["removed"] if row["id"] in prior_ids]
    added = [row for row in deltas["added"] if row["id"] in prior_ids]
    reported = {(row["id"], name_key(row["name"])) for row in retirements}
    observed = {(row["id"], name_key(row["name"])) for row in lost}
    return {"status": VERIFIED if reported == observed and not added else CONFLICT,
            "source": "f3-candidate-diff", "locator": "active_membership",
            "prior_sha256": trial["live_sha256"], "trial_sha256": trial["candidate_sha256"],
            "trial_matched_play_membership_losses": lost,
            "trial_matched_play_membership_additions": added}


def audit(manifest_path, output):
    manifest, sources, files = load_sources(manifest_path, output)
    keys = ("prior", "mirror", "mfm", "gaps", "retirements", "observations")
    data = {key: json.loads(files[key].decode("utf-8-sig")) for key in keys if key in files}
    tables = manifest.get("mirror_tables", {})
    check_mirror_capture(data["mirror"], tables, files)
    observations = data.get("observations", {})
    check_observations(observations, files)
    units = audit_units(data["mirror"], data["prior"], data["mfm"], tables, observations)
    gaps, retirements = audit_hypotheses(data, units)
    rules = audit_rules(data["prior"], data["mirror"], data["mfm"], tables)
    f3_mfm = None
    if "f3-mfm-cache" in files:
        raw = files["mfm-raw"]
        raw_extract = extract_mfm(raw)
        retained = data["mfm"]
        retained_rows = [{key: value for key, value in row.items() if key != "display"}
                         for row in retained["rows"]]
        if raw_extract != dict(retained, rows=retained_rows):
            raise ValueError("retained MFM extract disagrees with raw card contexts")
        f3_mfm = cross_check_f3_mfm(raw_extract, raw, json.loads(files["f3-mfm-cache"]))
    printed = (check_printed_updates(files, sources, data["mirror"], data["mfm"], tables)
               if "f54-custodes-update" in files else [])
    f3_membership = (check_f3_membership(files, data["prior"], retirements)
                     if "f3-candidate-diff" in files else None)
    result = {"version": 1, "faction": FACTION, "sources": sources, "units": units, "rules": rules,
              "f3_mfm_cross_check": f3_mfm, "f3_trial_membership": f3_membership,
              "printed_product_updates": printed,
              "gaps": gaps, "retirements": retirements,
              "review_scope": manifest.get("review_scope", {}),
              "summary": {"gaps": count_status(gaps), "retirements": count_status(retirements),
                          "mfm_unit_coverage": count_status(units["mfm_to_mirror"]),
                          "mfm_price_rows": len(data["mfm"]["rows"])}}
    # Exclusive create protects existing receipts and source files, including hard links.
    with output.open("x", encoding="utf-8", newline="\n") as stream:
        stream.write(json.dumps(result, ensure_ascii=False, sort_keys=True, indent=2) + "\n")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--manifest", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    try:
        audit(args.manifest, args.out)
    except (ValueError, KeyError, OSError) as exc:
        parser.error(str(exc))


if __name__ == "__main__":
    main()
