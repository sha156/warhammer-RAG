"""Read the complete official price ledger, including prices without datasheets."""
from contextlib import closing
import json
from pathlib import Path
import re
import sqlite3
from urllib.parse import quote, unquote

from db_compile.lifecycle import Lifecycle


class PriceSelectorError(ValueError):
    """Explicit/ambiguous price intent must never fall back to another identity."""


def _source_selector(name, slug):
    return "@mfm:{}:{}".format(slug, quote(name, safe=""))


def _selector_preflight(name):
    """Reserved prefixes and legacy suffixes need checking before canonical IDs."""
    return isinstance(name, str) and (
        name.strip().startswith(("@mfm:", "@literal:"))
        or _legacy_selector(name.strip()) is not None)


def _legacy_selector(name):
    return re.fullmatch(r"(.+)\s*[（(]\s*([a-z0-9]+(?:-[a-z0-9]+)*)\s*[)）]", name, re.I)


def _decode_selector_name(encoded):
    try:
        name = unquote(encoded, encoding="utf-8", errors="strict")
    except UnicodeError as exc:
        raise PriceSelectorError("Invalid UTF-8 price selector") from exc
    # Canonical percent encoding makes %, delimiters and reserved literal names
    # data. Reject alternative spellings, malformed escapes and empty identities.
    if not name.strip() or name != name.strip() or quote(name, safe="") != encoded:
        raise PriceSelectorError("Invalid escaped price selector name")
    return name


def browse(db_path, query="", offset=0, limit=50):
    with closing(sqlite3.connect(f"file:{Path(db_path).resolve().as_posix()}?mode=ro", uri=True)) as conn:
        conn.row_factory = sqlite3.Row
        if not conn.execute("SELECT 1 FROM sqlite_master WHERE name='official_mfm_points'").fetchone():
            raise ValueError("官方完整点数快照尚未同步")
        query = query.strip().casefold()
        rows = [dict(r) for r in conn.execute("SELECT * FROM official_mfm_points ORDER BY faction_slug,ordinal")]
        matches = [r for r in rows if not query or query in (r["unit_name"] + " " + r["models"] + " " + r["faction_slug"]).casefold()]
        return {"total": len(matches), "sourceRows": len(rows), "offset": offset,
                "fetchedAt": rows[0]["fetched_at"] if rows else None,
                "rows": matches[offset:offset + limit]}


def exact_unit(db_path, name, *, faction_slug=None):
    """Return exact price evidence, never a fuzzy body or a merged faction identity.

    Internal callers may supply an exact source slug. Existing name-only callers
    round-trip candidates as ``@mfm:source-slug:percent-encoded-full-name``.
    The case-sensitive ``@mfm:`` and ``@literal:`` prefixes reserve intent before
    canonical IDs, archives or fuzzy lookup. ``@literal:percent-encoded-name``
    escapes a full ledger name (including reserved prefixes/parentheses), without
    suffix interpretation. Names use canonical UTF-8 quote(..., safe="") encoding.
    Legacy ``Full Variant (source-slug)`` remains accepted only when its literal
    and qualified interpretations do not collide; collisions fail closed.
    Canonical faction codes do not stand in for source slugs/chapter identities.
    Capture timestamps do not establish source publication or effective dates.
    """
    from db_compile.mfm import is_base_tier
    from db_compile.point_tiers import minimum_unit_cost

    if not isinstance(name, str) or not name.strip():
        return None
    name = name.strip()
    explicit = False
    literal = False
    if faction_slug is None and name.startswith(("@mfm:", "@literal:")):
        explicit = True
        if name.startswith("@literal:"):
            literal = True
            name = _decode_selector_name(name[len("@literal:"):])
        else:
            parts = name.split(":", 2)
            if len(parts) != 3 or not re.fullmatch(r"[a-z0-9]+(?:-[a-z0-9]+)*", parts[1]):
                raise PriceSelectorError("Invalid exact source price selector")
            faction_slug = parts[1]
            name = _decode_selector_name(parts[2])
    if faction_slug is not None:
        if not isinstance(faction_slug, str):
            return None
        faction_slug = faction_slug.strip().casefold()
    # Read all unit rows: pagination/topK must not hide an exact identity or one
    # of its factions/conditional tiers. The ledger itself remains untouched.
    with closing(sqlite3.connect(f"file:{Path(db_path).resolve().as_posix()}?mode=ro", uri=True)) as conn:
        conn.row_factory = sqlite3.Row
        if not conn.execute("SELECT 1 FROM sqlite_master WHERE name='official_mfm_points'").fetchone():
            raise ValueError("官方完整点数快照尚未同步")
        ledger = [dict(r) for r in conn.execute(
            "SELECT * FROM official_mfm_points WHERE kind='unit' ORDER BY faction_slug,ordinal")]
        policy = Lifecycle(conn)
        if policy.has_decisions("unit"):
            from db_compile.mfm_context import canonical_price_slug
            identities = {}
            for uid, faction, name_en, keywords in conn.execute(
                "SELECT id,faction_id,name_en,keywords_json FROM units"
            ):
                identity = (canonical_price_slug(faction, keywords), name_en.casefold())
                identities.setdefault(identity, set()).add(policy.current(faction, "unit", uid))
            ledger = [r for r in ledger if identities.get(
                (r["faction_slug"], r["unit_name"].casefold())) != {False}]
    rows = [r for r in ledger if r["unit_name"].casefold() == name.casefold()]
    if faction_slug is None and not literal:
        qualified = _legacy_selector(name)
        if qualified:
            base, slug = qualified[1].strip(), qualified[2].casefold()
            qualified_rows = [r for r in ledger if r["unit_name"].casefold() == base.casefold()
                              and r["faction_slug"] == slug]
            # Full-width parentheses must not bypass the same collision guard.
            literal_rows = [r for r in ledger if r["unit_name"].casefold() in {
                name.casefold(), "{} ({})".format(base, slug).casefold()}]
            if literal_rows and qualified_rows:
                raise PriceSelectorError(
                    "Ambiguous legacy price selector; use @mfm:slug:escaped-name "
                    "for exact source intent or @literal:escaped-name for the full literal name")
            if not rows:
                # Recognizable legacy source intent must not become a fuzzy
                # canonical query when that particular source has no such unit.
                from db_compile.mfm import MFM_SLUG_TO_FACTION
                if not qualified_rows and (slug in MFM_SLUG_TO_FACTION or any(
                        r["unit_name"].casefold() == base.casefold() for r in ledger)):
                    raise PriceSelectorError("Legacy price selector has no matching local source identity")
                name, faction_slug, rows = base, slug, qualified_rows
    if faction_slug is not None:
        rows = [r for r in rows if r["faction_slug"] == faction_slug]
    if not rows:
        if explicit:
            raise PriceSelectorError("Exact price selector has no matching local source identity")
        return None

    candidates = []
    for slug in sorted({r["faction_slug"] for r in rows}):
        prices = [r for r in rows if r["faction_slug"] == slug]
        candidates.append({
            "name_en": prices[0]["unit_name"], "faction_slug": slug,
            "query": _source_selector(prices[0]["unit_name"], slug),
            "points": minimum_unit_cost([
                {"desc": r["models"], "cost": r["cost"]}
                for r in prices if is_base_tier(r["tier"])]),
            "official_prices": prices,
        })
    ambiguous = len(candidates) != 1
    sources = []
    for row in rows:
        source = {"url": row["source_url"], "sha256": row.get("source_sha256"),
                  "captured_at": row["fetched_at"], "source_date": None}
        if source not in sources:
            sources.append(source)
    scope = ("仅为官方 MFM 已发布点数证据，不提供或认证完整兵牌、装备/编成合法性或模拟规则。"
             "抓取时间不是规则/点数生效日期；生效日期尚未验证。")
    captures = "、".join(sorted({str(s["captured_at"]) for s in sources}))
    note = "点数源抓取时间：" + captures + "。 " + scope
    if ambiguous:
        note += " 同名跨来源阵营，价格相同也不表示同一身份；请用 candidates.query 精确选择来源阵营。"
    return {"unit_id": None, "name_en": rows[0]["unit_name"],
            "faction_slug": None if ambiguous else candidates[0]["faction_slug"],
            "points": None if ambiguous else candidates[0]["points"],
            # Scope/capture qualifiers precede bulk tiers in bounded digests.
            "points_only": True, "price_status": "current_published",
            "effective_date": None, "source_scope": scope, "note": note,
            "ambiguous": ambiguous, "candidates": candidates if ambiguous else [],
            "price_sources": sources, "official_prices": rows}


def _canonical_identity_matches(db_path, unit_id, price):
    """Keep a canonical price path only for the same full variant/faction/chapter.

    This is an identity check, not a body-coverage or legality certification.
    Source-slug chapter distinctions are never collapsed by equal prices.
    """
    from db_compile.mfm import MFM_SLUG_TO_FACTION
    from db_compile.mfm_context import canonical_price_slug

    slug = price.get("faction_slug")
    if price.get("ambiguous") or slug not in MFM_SLUG_TO_FACTION:
        return False
    with closing(sqlite3.connect(f"file:{Path(db_path).resolve().as_posix()}?mode=ro", uri=True)) as conn:
        row = conn.execute("SELECT name_en,faction_id,keywords_json FROM units WHERE id=?", (unit_id,)).fetchone()
    if (not row or row[0].casefold() != price["name_en"].casefold()
            or row[1] != MFM_SLUG_TO_FACTION[slug]):
        return False
    if row[1] == "SM":
        return canonical_price_slug(row[1], row[2]) == slug
    return True
