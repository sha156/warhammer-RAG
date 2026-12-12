"""agent/tools.py — L5 Agent 工具箱（spec 第七节）。

已具备能力接真实实现（只读调用 wiki_engine / db_compile / app.py 的既有检索链，
不修改这些模块）；未建模能力（模拟/判定/验表/归档写入）诚实打桩，明确注明计划期数，
严禁伪造结果。
"""
from __future__ import annotations

import importlib
import inspect
import logging
import re
import threading
import unicodedata
from contextlib import closing
from dataclasses import asdict
from itertools import islice
from pathlib import Path
from types import MappingProxyType
from typing import Any, Callable, Dict, List, Optional

from db_compile.calc_points import UnitPoints, calc_points as _calc_points_impl
from db_compile.entity_resolver import EntityResolver, _FACTION_QUALIFIED, load_unit_aliases
from db_compile.lifecycle import Lifecycle, read_only
from db_compile.tool_provenance import body_sources, citation, with_ledger_points_sources
from wiki_engine.models import WikiIndexEntry, WikiPage, WikiPageFrontmatter, slugify
from wiki_engine.lifecycle import current_page
from wiki_engine.operations.query_op import (
    entry_path, find_entity, find_entity_by_id, find_title_substring_entries,
    load_entry_page, load_index, read_page_header, search_entities,
)

_log = logging.getLogger(__name__)

REPO_ROOT = Path(__file__).resolve().parent.parent
WIKI_ROOT = REPO_ROOT / "wiki"
CORE_RULES_DIR = WIKI_ROOT / "core-rules"
TERMS_PATH = WIKI_ROOT / "terms.json"
APP_PATH = REPO_ROOT / "app.py"
DB_PATH = REPO_ROOT / "db" / "wh40k.sqlite"

# entity_resolver 单例缓存（懒加载，避免每次工具调用都重新解析 terms.json/app.py）。
# 双检锁（评审 M#7）：qa_bench 6 线程并发首调时避免重复构造。
_default_resolver: Optional[EntityResolver] = None
_default_resolver_lock = threading.Lock()


def _get_default_resolver() -> EntityResolver:
    global _default_resolver
    if _default_resolver is None:
        with _default_resolver_lock:
            if _default_resolver is None:
                _default_resolver = EntityResolver(
                    terms_path=TERMS_PATH, app_path=APP_PATH, db_path=DB_PATH,
                )
    return _default_resolver


def _import_app():
    """懒加载 app.py 作为模块（只读调用其函数，绝不修改/替换其内容）。"""
    return importlib.import_module("app")


# ── ①③⑪ 查询类：wiki_engine 只读封装 ──────────────────────────────

def search_wiki(query: str, wiki_root: Optional[Path] = None) -> Dict[str, Any]:
    """Return a canonical entity page or search indexed wiki titles and summaries."""
    wiki_root = wiki_root or WIKI_ROOT
    resolved = entity_resolver(query)
    if resolved["confidence"] == "ambiguous":
        return {"found": True, "page": None, "results": [],
                "resolved_via": resolved, "note": resolved["note"]}

    index = load_index(wiki_root)
    if not index:
        return {"found": False, "page": None, "results": [],
                "note": "wiki/index.md 不存在或为空"}

    policy = Lifecycle.from_path(DB_PATH)

    def accept(page):
        return current_page(page.fm, policy)

    canonical_id = resolved["canonical_id"] if resolved["confidence"] == "exact" else None
    page = find_entity(query, index, wiki_root, exact=True, accept=accept)
    if canonical_id and (page is None or page.fm.id != canonical_id):
        canonical_page = find_entity_by_id(canonical_id, index, wiki_root)
        if canonical_page is not None and accept(canonical_page):
            page = canonical_page
        elif not (_is_legacy_entity_page(page, resolved["name_en"])
                  and entity_resolver(resolved["name_en"])["confidence"] != "ambiguous"):
            return {"found": False, "page": None, "results": [], "resolved_via": resolved}
    if page is not None:
        return {"found": True, "page": page, "results": []}

    title_hits = find_title_substring_entries(query, index)
    if len(title_hits) == 1:
        page = load_entry_page(title_hits[0], wiki_root)
        if page is not None and accept(page):
            return {"found": True, "page": page, "results": []}

    ranked = search_entities(query, index)
    current = (entry for entry in ranked if _current_wiki_entry(entry, wiki_root, policy))
    results = list(islice(current, 10))
    return {"found": bool(results), "page": None, "results": results}


# ⚠️ 与 #63 / #109 同型：解析器返回的是「这条名字映射路径的状态」，不是「世上有没有这个东西」。
# entity_resolver 此前是本通道里**唯一一个空手时连一句 note 都没有**的工具：
#   · confidence="ambiguous"（有候选、无 canonical_id）被 loop._EMPTY_CHECKS 判为**非空**
#     （评审 #25：候选是实质回复），于是既不降级、也没有任何下一步指引——模型拿到的是一个
#     裸 dict，正是 #63「不降级也不作答」的形状（get_entity 已于 1efb6e5c 补上逐候选重查的
#     note，get_datasheet 的 ambiguous 分支一直有 note，只有这里是空白）。
#   · confidence="none" 会被判空并降级 classic，模型看不到；但同一函数被 web/军表侧直调时
#     仍应把界线说穿，故两态都给 note。
_RESOLVER_AMBIGUOUS_NOTE = (
    "这个名字匹配到多个候选，本工具按判据拒绝静默取先入者。"
    "⚠️ 有歧义 ≠ 该单位不存在。请把 candidates 里的候选串**原样**回填本工具重查"
    "（`名字 (阵营缩写)` 形式可精确命中唯一阵营）；按问题上下文无法确定用户指哪一个时，"
    "逐个候选查证后分别说明，不要在未查证任何候选前就把问题退回给用户。"
)
# ⚠️ 第四种错法，比 #63/#109/#118 都隐蔽：**查错了**。
# 实测病灶：`Flamestorm Drake` 是个不存在的名字，difflib 以 ratio 0.606 把它命中成
# `Firestorm Redoubt`，resolve 报 fuzzy + canonical_id，get_entity 于是 found=True 地
# 端回另一张真实兵牌——found=True、数据真实、渲染正常，**每一层都是成功路径**，
# 只有懂 40K 的人才看得出这张兵牌根本不是他问的东西。
# 解析器侧已按实测分布加了编辑距离判据（见 entity_resolver.FUZZY_MAX_EDITS），把这类
# 命中降级成「没解析到 + 近似猜测」；工具边界这里负责把「猜测」两个字说死：
# suggestions **不是**答案，也不是可以原样回填重查的 candidates。
_RESOLVER_NEAR_MISS_NOTE = (
    "没能把这个名字解析到 canonical id。suggestions 里是库里**长得像但并不相同**的名字，"
    "它们只是「你要找的会不会是这个」的**猜测**，不是本次查询的结果。"
    "⚠️ 作答时：① 必须先如实说明本次没有核实这个名称对应的单位；"
    "② 若要提到 suggestions，必须**明确标注这是近似匹配的猜测**，"
    "并说清它与用户所问的不是同一个东西；"
    "③ **禁止**把 suggestions 里的单位当成用户问的那个来介绍数值/技能/点数——"
    "那等于把一张不相干的兵牌冒充成答案。"
    "④ 如果用户给的可能不是单位名（规则术语/俗名/集合名），"
    "请改用 rag_search / get_keyword_definition 再查一次再下结论，不要就此宣布档案缺失。"
)
# fuzzy 命中被接受时（拼写小错/简称）也要声明：模型不声明，用户就无从知道自己拼错了，
# 更无从发现"系统答的是另一个单位"。
_FUZZY_DECLARE_NOTE = (
    "⚠️ 本结果是**模糊匹配**（用户给的名字与库内名字不完全一致，按拼写近似/简称匹配）。"
    "作答时必须声明「库里没有完全同名的条目，按最接近的〈实际名字〉作答」，"
    "让用户能自己判断是不是问错了名字。"
)
_RESOLVER_MISS_NOTE = (
    "没能把这个名字解析到 canonical id（本工具只做「名字 → id」映射，不检索规则原文）。"
    "⚠️ 解析不到 ≠ 该单位或该阵营不存在，也 ≠ 它没有规则/点数——只说明这次名字映射没命中。"
    "请改用 get_datasheet / get_entity 直接传用户原文里的中文名重查，或用 rag_search 兜底；"
    "全都查不到就如实说「档案缺失，建议查阅原始规则书」。"
    "禁止据此输出「该单位/阵营不存在」「不属于战锤40K」这类否定性断言。"
)


def _archived_record(name: str, resolver: Optional[EntityResolver] = None,
                     db_path: Optional[Path] = None) -> Optional[Dict[str, Any]]:
    """Historical source identity precedes fuzzy guesses, never an exact current identity."""
    from db_compile.source_archive import find_archived_unit

    path = db_path if db_path is not None else (
        getattr(resolver, "db_path", None) if resolver is not None else DB_PATH)
    if path is None:
        return None  # An injected resolver must not read an unrelated runtime DB.
    record = find_archived_unit(path, name)
    if record is None:
        return None
    r = resolver or EntityResolver(db_path=Path(path))
    current = r.resolve(name)
    if current.canonical_id and current.confidence == "exact":
        return None
    source = citation("黑图书馆本地缓存", record.get("cached_at"), record.get("cache_timestamp_kind"),
                      scope="third_party_historical_record")
    return {"provenance": source, **record}


def _historical_result(record: Dict[str, Any]) -> Dict[str, Any]:
    result = {"found": True, "historical_record": record,
              "source_scope": record["source_scope"], "note": record["source_scope"]}
    if record.get("related_variants"):
        result["related_variants"] = record["related_variants"]
        result["model_note"] = (
            "related_variants 是库内已查证的独立版本，请用其中 unit_id 重查比较；"
            "不得把未查询过的版本说成不存在或未收录。")
    return result


def _source_price_result(name: str, db_path: Optional[Path],
                         resolver: Optional[EntityResolver]) -> Optional[Dict[str, Any]]:
    """Exact ledger evidence without borrowing a canonical or archived body."""
    from contextlib import closing
    import sqlite3
    from db_compile.coverage_notes import coverage_note
    from web_api.official_points import (
        PriceSelectorError, _canonical_identity_matches, exact_unit,
    )

    if db_path is None or not Path(db_path).exists():
        return None
    reserved = name.strip().startswith(("@mfm:", "@literal:"))
    archived = None
    if not reserved and name.strip().endswith((")", "）")):
        local = resolver or EntityResolver(db_path=Path(db_path))
        resolve_qualified = getattr(local, "resolve_faction_qualified", lambda name: None)
        qualified = resolve_qualified(name)
        if qualified is not None and qualified.confidence == "exact":
            # (AoI)/(AS) identify canonical cards, not MFM source slugs.
            return None
    try:
        price = exact_unit(db_path, name)
        if price is None and not reserved:
            archived = _archived_record(name, resolver=resolver, db_path=db_path)
            if archived and archived.get("name_en"):
                # Only the verified archived alias may supply a different name.
                price = exact_unit(db_path, archived["name_en"])
    except PriceSelectorError as exc:
        return {"found": False, "page": None, "datasheet": None,
                "reason": "price_selector", "note": str(exc)}
    except ValueError:  # Older databases can lack the complete ledger.
        if reserved:
            return {"found": False, "page": None, "datasheet": None,
                    "reason": "price_selector",
                    "note": "Exact price selector requires matching local source evidence"}
        return None
    if price is None:
        return None
    if not reserved:
        archived = archived or _archived_record(name, resolver=resolver, db_path=db_path)
        if archived:
            from db_compile.source_archive import archive_price_identity_matches
            if not archive_price_identity_matches(archived, price):
                return None
    if price["ambiguous"] and not reserved:
        # SM codex units are reprinted on every chapter MFM page. A plain name
        # whose exact canonical identity matches exactly one candidate keeps the
        # canonical body path, the same rule as for unambiguous prices below --
        # but only when every other candidate is a reprint in the same canonical
        # faction. A price in another faction is another identity, even if equal.
        from db_compile.mfm import MFM_SLUG_TO_FACTION
        local = resolver or EntityResolver(db_path=Path(db_path))
        resolved = local.resolve(name)
        if resolved.canonical_id and resolved.confidence == "exact":
            matching = [c for c in price["candidates"] if _canonical_identity_matches(
                db_path, resolved.canonical_id,
                {**c, "ambiguous": False})]
            factions = {MFM_SLUG_TO_FACTION.get(c["faction_slug"]) for c in price["candidates"]}
            if len(matching) == 1 and len(factions) == 1 and None not in factions:
                return None
    if price["ambiguous"]:
        return {**with_ledger_points_sources(price), "found": False, "page": None, "datasheet": None,
                "reason": "ambiguous", "resolved_via": {"confidence": "ambiguous"}}
    # Explicit source selectors intentionally select price evidence only. Plain
    # canonical names/IDs keep the existing body path when full identity agrees.
    if not reserved:
        local = resolver or EntityResolver(db_path=Path(db_path))
        resolved = local.resolve(name)
        if (resolved.canonical_id and resolved.confidence == "exact"
                and _canonical_identity_matches(db_path, resolved.canonical_id, price)):
            return None
        archived = archived or _archived_record(name, resolver=local, db_path=db_path)
    with closing(sqlite3.connect(
            f"file:{Path(db_path).resolve().as_posix()}?mode=ro", uri=True)) as conn:
        qualifier = coverage_note(conn, name_en=price["name_en"],
                                  faction_slug=price["faction_slug"])
    # The strict declaration is validated outside the legacy-ledger catch.
    # Invalid explicit coverage must stay visible as CoverageError.
    note = price["note"] + (" " + qualifier if qualifier else "")
    result = {**with_ledger_points_sources(price), "found": True, "page": None, "datasheet": None,
              "source_note": note, "note": note,
              "source_scope": price["source_scope"] + (" " + qualifier if qualifier else ""),
              "official_sources": price["price_sources"]}
    if archived:
        result["historical_record"] = archived
    return result


def _battle_sisters_ambiguity(name: str, db_path: Optional[Path]) -> Optional[Dict[str, Any]]:
    """Disclose the reviewed Chinese homonym across two different English names."""
    if name.strip() != "战斗修女小队" or db_path is None or not Path(db_path).exists():
        return None

    import sqlite3
    from contextlib import closing

    with closing(sqlite3.connect(Path(db_path).resolve().as_uri() + "?mode=ro", uri=True)) as conn:
        rows = conn.execute(
            "SELECT id, name_en, faction_id FROM units "
            "WHERE (id = '000000903' AND name_en = 'Battle Sisters Squad' AND faction_id = 'AS') "
            "OR (id = '000003818' AND name_en = 'Sisters of Battle Squad' AND faction_id = 'AoI') "
            "ORDER BY id").fetchall()
    if len(rows) != 2:
        return None
    preview = [{"candidate": f"{en} ({faction})", "unit_id": cid, "faction": faction}
               for cid, en, faction in rows]
    return {"confidence": "ambiguous", "canonical_id": None, "name_en": None,
            "candidates": [row["candidate"] for row in preview], "candidates_preview": preview,
            "suggestions": [], "note": _RESOLVER_AMBIGUOUS_NOTE}


def entity_resolver(name: str, resolver: Optional[EntityResolver] = None) -> Dict[str, Any]:
    """中文名/英文名/社区俗名 → canonical id（db_compile.entity_resolver）。

    解析不到时**必须**把「这条路径没命中」与「这个东西不存在」的界线说穿（见上方注释）。
    """
    r = resolver or _get_default_resolver()
    homonym = _battle_sisters_ambiguity(name, getattr(r, "db_path", None))
    if homonym:
        return homonym
    result = r.resolve(name)
    archived = _archived_record(name, resolver=r)
    if archived:
        return {**_historical_result(archived), "canonical_id": None,
                "name_en": archived["name_en"], "confidence": "historical",
                "candidates": [], "suggestions": []}
    path = getattr(r, "db_path", None)
    if result.canonical_id and path and Path(path).is_file():
        with closing(read_only(path)) as conn:
            decision = Lifecycle(conn).unit_decision(conn, result.canonical_id)
        if decision and result.confidence == "exact":
            return {"canonical_id": None, "name_en": result.name_en, "confidence": "historical",
                    "candidates": [], "suggestions": [], "lifecycle": asdict(decision),
                    "note": "该兵牌已归档。可用 lifecycle.entity_id 查询历史资料。"}
        if decision:
            return {"canonical_id": None, "name_en": None, "confidence": "none",
                    "candidates": [], "suggestions": [result.name_en] if result.name_en else [],
                    "note": _RESOLVER_NEAR_MISS_NOTE}
    out: Dict[str, Any] = {
        "canonical_id": result.canonical_id,
        "name_en": result.name_en,
        "confidence": result.confidence,
        # Multiple spelling guesses also occur in the raw candidate list.
        # Only selectable identities may be re-queried or expanded into prices.
        "candidates": [c for c in result.candidates if c not in result.suggestions],
        "suggestions": list(result.suggestions),
    }
    if not result.canonical_id:
        if out["candidates"]:
            out["note"] = _RESOLVER_AMBIGUOUS_NOTE
        elif result.suggestions:
            out["note"] = _RESOLVER_NEAR_MISS_NOTE
        else:
            out["note"] = _RESOLVER_MISS_NOTE
    elif result.confidence == "fuzzy":
        out["note"] = _FUZZY_DECLARE_NOTE
    return out


def _entity_page_result(page: WikiPage, resolved_via: Any,
                        db_path: Optional[Path] = None) -> Dict[str, Any]:
    out = {"found": True, "page": page, "resolved_via": resolved_via}
    if (page.fm.version or {}).get("source") == "official-db":
        # A merged card can cite a patch that only changes one keyword. Its
        # page-level source list is not provenance for every stat/ability.
        out["source_scope"] = (
            "这张兵牌由多个数据层合并，关联参考不是逐字段出处；补丁可能仅修改关键词，"
            "不能为整张兵牌的属性或技能背书。未定位规则原文的字段仅据结构库兵牌。")
        out["model_note"] = (
            "引用具体技能时，优先用 rag_search 实际取回的规则正文及页码；"
            "未定位原文的字段标注「结构库兵牌」，不要套用关联补丁的页码。")
    if page.fm.type == "unit" and db_path is not None and Path(db_path).exists():
        from contextlib import closing
        import sqlite3
        from db_compile.coverage_notes import coverage_note

        from db_compile.datasheet import load_abilities

        with closing(sqlite3.connect(str(db_path))) as conn:
            note = coverage_note(conn, unit_id=page.fm.id)
            official = (load_abilities(conn, str(page.fm.id))
                        if str(page.fm.id).isdigit() else [])
        if note:
            out["source_note"] = note
            out["note"] = note
        _attach_official_abilities(out, page, official)
    return out


def _is_legacy_entity_page(page: Optional[WikiPage], name_en: Optional[str]) -> bool:
    return bool(page and name_en and not str(page.fm.id).isdigit()
                and (page.fm.name_en or "").casefold() == name_en.casefold())


# Why (benchmark #41, Boyz): the generated page's 技能 section prefers the
# Black Library community layer, and wiki_engine/from_db.render_unit only drops
# that layer when it has FEWER entries than the official rows. It never checks
# identities, so Boyz' four community entries replaced its two official
# abilities (Get Da Good Bitz, BODYGUARD) and an exact get_entity hit answered
# without them. get_datasheet already keeps only identity-matched translations.
# Disclose the official rows here instead of regenerating pages; appended last
# so the packer keeps every earlier field exactly as before.
_OFFICIAL_ABILITIES_NOTE = (
    "本页「技能」段取自社区中文层，未逐条与官方能力核对，可能缺漏官方能力或混入其他版本条目。"
    "official_abilities 是官方结构库中本单位的全部能力原文；回答技能问题时以它为准逐条覆盖，"
    "社区中文只作对应条目的译名参考，不得据此省略或替换官方能力。")


def _section(body: str, heading: str) -> str:
    match = re.search(r"^## " + re.escape(heading) + r"[ \t]*\n(.*?)(?=^## |\Z)",
                      body, re.S | re.M)
    return match.group(1) if match else ""


def _attach_official_abilities(out: Dict[str, Any], page: WikiPage,
                               official: List[dict]) -> None:
    section = _section(page.body or "", "技能").casefold()
    missing = [row for row in official
               if row["name_en"].casefold() not in section
               and not (row.get("name_zh") and row["name_zh"].casefold() in section)]
    if not missing:
        return
    out["official_abilities_note"] = _OFFICIAL_ABILITIES_NOTE
    out["official_abilities"] = official


def _title_has_enough_overlap(key: str, entry: WikiIndexEntry) -> bool:
    # Latin fragments must end at word boundaries. CJK has no spaces between
    # words, so require a larger share of the title there.
    latin = any("LATIN" in unicodedata.name(char, "") for char in key)
    if latin:
        pattern = re.compile(r"(?<!\w)" + re.escape(key) + r"(?!\w)")
        coverage = 0.4
    else:
        pattern = re.compile(re.escape(key))
        coverage = 0.5
    for title in (entry.title_zh, entry.title_en):
        if not title:
            continue
        title = title.strip().casefold()
        if not pattern.search(title):
            continue
        if entry.type == "unit":
            # Index labels may include a model code or status in parentheses.
            bare_title = re.sub(r"\([^()]*\)|（[^（）]*）", "", title).strip()
            if pattern.search(bare_title):
                title = bare_title
        if len(key) >= coverage * len(title):
            return True
    return False


def _has_competing_name(key: str, hit: WikiIndexEntry, index: List[WikiIndexEntry],
                        wiki_root: Path) -> bool:
    from web_api.keywords import KeywordPayloadError, load_items

    # The generated index also covers weapon keywords without glossary pages.
    try:
        keywords = load_items(wiki_root / "indexes" / "keywords.json")
    except KeywordPayloadError:
        keywords = []
    if any(isinstance(name, str) and name.strip().casefold() == key
           for item in keywords
           for name in (item.get("base"), item.get("nameZh"), item.get("quickrefZh"))):
        return True
    if get_keyword_definition(key, core_rules_dir=wiki_root / "core-rules")["found"]:
        return True

    # The display index may hide an exact English name behind a translation.
    # Use the slug to narrow the search, then check the actual page names.
    slug = slugify(key)
    for entry in index:
        if entry.path == hit.path or entry.path.rsplit("/", 1)[-1].removesuffix(".md") != slug:
            continue
        page = load_entry_page(entry, wiki_root)
        if page and any(name and name.strip().casefold() == key
                        for name in (page.fm.name_en, page.fm.name_zh, *page.fm.aliases)):
            return True
    return False


def _current_wiki_entry(entry, wiki_root, policy):
    path = entry_path(entry, wiki_root)
    header = read_page_header(path) if path else None
    fm = WikiPageFrontmatter.from_yaml_text(header) if header is not None else None
    return fm is not None and current_page(fm, policy)


def _lifecycle_lookup(db_path, policy, query, *, by_id=False, normalized_units=False):
    if policy is None or not policy.decisions:
        return []
    from db_compile.lifecycle_lookup import historical_candidates
    with closing(read_only(db_path)) as conn:
        return historical_candidates(conn, policy, query, by_id=by_id, normalized_units=normalized_units)


def _resolved_unit_history(path, policy, query, resolver, resolved, matches):
    decision = resolved.get("lifecycle")
    if resolved["confidence"] == "historical" and decision and decision["entity_type"] == "unit":
        uid = decision["entity_id"]
        if any(m["entity_type"] == "unit" and m["id"] == uid and m["lifecycle"] == decision
               for m in matches):
            return matches
        verified = [m for m in _lifecycle_lookup(path, policy, uid, by_id=True)
                    if m["entity_type"] == "unit" and m["lifecycle"] == decision]
        if len(verified) != 1:
            return matches

        # A normalized or qualified spelling can conceal another canonical row.
        # Qualifiers narrow the comparison only when the resolver verifies them.
        spelling = query
        faction = None
        qualifier = _FACTION_QUALIFIED.fullmatch(query.strip())
        if qualifier:
            qualified = resolver.resolve_faction_qualified(query)
            if qualified and qualified.confidence == "exact" and qualified.canonical_id == uid:
                spelling = qualifier.group("base")
                faction = decision["faction_id"]
        candidates = {(m["entity_type"], m["faction_id"], m["id"]): m for m in (*matches, *verified)}
        for m in _lifecycle_lookup(path, policy, spelling, normalized_units=True):
            if faction is None or m["faction_id"] == faction:
                candidates.setdefault((m["entity_type"], m["faction_id"], m["id"]), m)
        return list(candidates.values())

    if (resolved["confidence"] in ("exact", "ambiguous") and len(matches) == 1
            and matches[0]["entity_type"] == "unit" and matches[0]["lifecycle"]):
        return []  # An exact current identity or a resolver ambiguity takes precedence.
    return matches


def get_entity(
    name_or_id: str,
    wiki_root: Optional[Path] = None,
    resolver: Optional[EntityResolver] = None,
    app_path: Optional[Path] = None,
    *,
    include_historical: bool = False,
) -> Dict[str, Any]:
    """Read the wiki page for a name or ID, preserving canonical unit identity."""
    wiki_root = wiki_root or WIKI_ROOT
    app_path = app_path or APP_PATH
    path = getattr(resolver, "db_path", None) if resolver is not None else DB_PATH
    homonym = _battle_sisters_ambiguity(name_or_id, path)
    if homonym:
        return {"found": False, "page": None, "resolved_via": homonym, "note": homonym["note"]}
    policy = Lifecycle.from_path(path)
    resolved = None
    matches = _lifecycle_lookup(path, policy, name_or_id, by_id=True)
    exact_archived = any(m["lifecycle"] for m in matches)
    if not exact_archived and not name_or_id.strip().isdigit():
        matches = _lifecycle_lookup(path, policy, name_or_id)
        if policy and policy.decisions and not matches:
            alias = load_unit_aliases(app_path).get(name_or_id)
            if alias:
                matches = _lifecycle_lookup(path, policy, alias)
        if policy and policy.has_decisions("unit"):
            resolver = resolver or _get_default_resolver()
            resolved = entity_resolver(name_or_id, resolver=resolver)
            matches = _resolved_unit_history(path, policy, name_or_id, resolver, resolved, matches)
    archived_matches = [m for m in matches if m["lifecycle"]]
    resolved_history = bool(resolved and resolved.get("lifecycle"))
    history_conflict = resolved_history and len(matches) > 1
    if archived_matches and (exact_archived or include_historical is True or history_conflict):
        if len(matches) != 1:
            return {"found": False, "page": None, "ambiguous": True,
                    "candidates": [{k: v for k, v in m.items() if k != "record"} for m in matches],
                    "note": "同名历史身份有歧义，请用准确 ID 查询。"}
        hit = archived_matches[0]
        from wiki_engine.lifecycle import historical_page
        page = historical_page(wiki_root, hit, policy)
        return {"found": True, "page": page, "historical_record": hit,
                "lifecycle": hit["lifecycle"], "note": "历史资料，不用于现行玩法。"}
    if resolved_history and not archived_matches:
        return {"found": False, "page": None, "note": "无法验证历史身份，请使用准确 ID 重查。"}
    if archived_matches and len(archived_matches) == len(matches):
        return {"found": False, "page": None, "reason": "historical_only",
                "note": "只匹配到历史资料。请使用准确 ID 或历史查询。"}
    price =_source_price_result(name_or_id, path, resolver)
    if price is not None:
        return price
    archived = _archived_record(name_or_id, resolver=resolver)
    if archived:
        return {**_historical_result(archived), "page": None, "resolved_via": None}
    index = load_index(wiki_root)

    def accept(page):
        return current_page(page.fm, policy)

    if name_or_id.strip().isdigit():
        uid = name_or_id.strip()
        page = find_entity_by_id(uid, index, wiki_root)
        if page is not None and accept(page):
            return _entity_page_result(page, {"canonical_id": uid, "confidence": "exact"}, path)
        return {"found": False, "page": None, "note": "未找到该 ID 的现行实体页。"}

    resolver = resolver or _get_default_resolver()
    retired_alias = resolver.resolve_retired_alias(name_or_id)
    reviewed_ambiguity = retired_alias is not None and retired_alias.confidence == "ambiguous"
    resolved = resolved or entity_resolver(name_or_id, resolver=resolver)
    confidence = resolved["confidence"]
    canonical_id = resolved["canonical_id"] if confidence == "exact" else None
    direct_page = None
    if confidence != "ambiguous":
        direct_page = find_entity(name_or_id, index, wiki_root, exact=True, accept=accept)
        if direct_page is not None and (not canonical_id or direct_page.fm.id == canonical_id):
            return _entity_page_result(direct_page, None, path)

    alias_target = load_unit_aliases(app_path).get(name_or_id)
    alias_page = None
    if alias_target and confidence != "ambiguous":
        alias_page = find_entity(alias_target, index, wiki_root, exact=True, accept=accept)
        if alias_page is not None and (not canonical_id or alias_page.fm.id == canonical_id):
            return _entity_page_result(alias_page, {"alias_target": alias_target}, path)

    if resolved["canonical_id"]:
        # Re-querying by English name discards the resolved faction and misses
        # translated index titles. Keep the identity all the way to the page.
        page = find_entity_by_id(str(resolved["canonical_id"]), index, wiki_root)
        if page is not None and not accept(page):
            page = None
        name_en = resolved["name_en"]
        same_name = entity_resolver(name_en, resolver=resolver) if name_en else {}
        if page is None and name_en and same_name["confidence"] != "ambiguous":
            # Older hand-authored pages use slug IDs. Keep their unique-name
            # lookup, but never replace a numeric canonical ID with another.
            if _is_legacy_entity_page(direct_page, name_en):
                return _entity_page_result(direct_page, None, path)
            if _is_legacy_entity_page(alias_page, name_en):
                return _entity_page_result(alias_page, {"alias_target": alias_target}, path)
            legacy = find_entity(name_en, index, wiki_root, exact=True, accept=accept)
            if _is_legacy_entity_page(legacy, name_en):
                page = legacy
        if page is not None:
            out = _entity_page_result(page, resolved, path)
            if same_name.get("confidence") == "ambiguous":
                out["same_name_candidates"] = same_name["candidates"]
                out["note"] = out.get("note", "") + (
                    "本页阵营：" + page.fm.faction + "。同名单位的阵营候选："
                    + "、".join(same_name["candidates"]) + "。这张兵牌的规则仅适用于所列阵营。")
                out["model_note"] = "请按问题语境用含阵营的候选串重查。"
            # 模糊命中拿回来的实体页看上去与精确命中**完全一样**（found=True + 完整页），
            # 模型不声明，用户就看不出系统答的可能不是他问的那个单位。
            if resolved["confidence"] == "fuzzy":
                out["note"] = out.get("note", "") + _FUZZY_DECLARE_NOTE + "（本页实际是「{}」）".format(
                    resolved["name_en"])
            return out

    note = "未找到实体页（可能未编译或译名未收录）"
    title_hint = ""
    query = name_or_id.strip()
    if not resolved.get("name_en") and resolved["confidence"] != "ambiguous" and len(query) >= 2:
        # Check raw uniqueness before filtering so that a weaker second title
        # cannot turn a multiple-title query into a direct hit.
        key = query.casefold()
        title_hits = find_title_substring_entries(query, index)
        if len(title_hits) == 1:
            hit = title_hits[0]
            if (_title_has_enough_overlap(key, hit)
                    and not _has_competing_name(key, hit, index, wiki_root)):
                page = load_entry_page(hit, wiki_root)
                if page is not None and accept(page):
                    out = _entity_page_result(
                        page, {"match": "unique_title_substring", "query": name_or_id}, path)
                    out["note"] = out.get("note", "") + _FUZZY_DECLARE_NOTE + "（本页实际是「{}」）".format(
                        hit.title_zh or hit.title_en)
                    return out
        elif title_hits:
            current_hits = [entry for entry in title_hits if _current_wiki_entry(entry, wiki_root, policy)]
            if current_hits:
                titles = [entry.title_zh or entry.title_en for entry in current_hits[:8]]
                title_hint = "标题包含该名称的现行页面有 {} 个（如：{}），请用完整名称重查。".format(
                    len(current_hits), "、".join(titles))
    if title_hint:
        note += "。" + title_hint
    if resolved.get("suggestions") and not resolved["candidates"]:
        # 名字压根没解析到、只有几个「长得像」的——这条路径此前会被 _EMPTY_CHECKS 判空
        # 后直接降级经典链，模型看不到任何「库里没有这个名字」的信号，只能对着检索片段
        # 自由发挥。改为如实回报并把猜测标死（同 #118 的追加式补报做法）。
        return {"found": False, "page": None, "resolved_via": resolved,
                "suggestions": list(resolved["suggestions"]),
                "note": _RESOLVER_NEAR_MISS_NOTE + title_hint}
    if resolved["confidence"] == "ambiguous" and not reviewed_ambiguity:
        # Chinese aliases may themselves collapse same-named faction copies.
        # Expand those candidates before asking the model to re-query, so it
        # can choose a qualified identity rather than taking a hidden sibling.
        candidates = []
        for candidate in resolved["candidates"]:
            # Reviewed qualifiers identify exact cards, including chapter variants
            # that share both the English name and the canonical faction ID.
            match = entity_resolver(candidate, resolver=resolver)
            siblings = (entity_resolver(match["name_en"], resolver=resolver)
                        if match.get("name_en") and resolver.resolve_reviewed_alias(candidate) is None
                        else {})
            choices = siblings.get("candidates") if siblings.get("confidence") == "ambiguous" else [candidate]
            candidates.extend(c for c in choices if c not in candidates)
        resolved = dict(resolved, candidates=candidates)
    if resolved["confidence"] == "ambiguous":
        # ⚠️ 这里**不能**让 LLM 直接反问用户。ambiguous 被 loop._EMPTY_CHECKS 判为
        # 「非空」（评审 #25：候选是实质回复，不该降级 classic），于是经典链兜底也不会触发；
        # 若本 note 再让模型把问题退回用户，这条路径就成了「不降级也不作答」的死胡同
        # （基准 #63 坦克指挥官：0 检索源、judge 判「答非所问」❌）。
        # 正确做法与 get_datasheet 的 ambiguous 分支一致：先逐个候选查证再作答。
        note = ("译名有多个候选：" + "、".join(resolved["candidates"])
                + "。请按问题语境选择相关候选，逐个用候选名重新调用 get_entity 取回各自的实体页，"
                  "并在回答中分别说明各候选单位的情况；只有在查证候选之后仍无法判断"
                  "用户所指时才反问用户，不要在未查证任何候选前就把问题退回给用户。")
    return {"found": False, "page": None, "resolved_via": resolved, "note": note}


def list_faction_units(faction: str, offset: int = 0, limit: int = 20,
                       db_path: Optional[Path] = None) -> Dict[str, Any]:
    """Enumerate current local datasheets alongside complete official page counts."""
    from db_compile.faction_units import list_faction_units as lookup
    return lookup(db_path or DB_PATH, faction, offset=offset, limit=limit)


# ⚠️ 与 `_CALC_POINTS_UNRESOLVED_NOTE`（基准 #109）同型的「查不到 ≠ 不存在」通道。
# 本工具只读 wiki/core-rules/ 的术语页，那是**结构库的一个子集**，不是全部官方语料：
# 官方 Faction Pack 里真实存在的 `Frame` 关键词全库一个术语页都没有（已知镜像缺口，
# 见 CLAUDE.md「点名遗留」）。基准 #117 实测这条空手返回会经 `loop._EMPTY_CHECKS`
# 当场降级经典链，**把已经查到的兵牌/实体结果整个丢掉**，模型只剩 PDF 片段，
# 于是照着 Faction Pack 原文答出「Frame 关键词在库中可查」——恰好与事实相反。
_KEYWORD_NOT_FOUND_NOTE = (
    "术语页未收录该关键词（本工具只查 wiki/core-rules/ 术语页，它只覆盖部分核心/武器词条）。"
    "⚠️ 未收录 ≠ 官方规则里没有这个关键词，也 ≠ 库内没有单位带它——只说明没有独立术语页。"
    "若问题问的是「结构库里有没有」，如实回答「术语页未收录」并指出这是已知的数据缺口；"
    "若问题问的是规则含义，请改用 rag_search 查官方语料后再作答。"
    "禁止据此断言该关键词不存在，也禁止反过来把官方 PDF 上的内容说成「库里查得到」。"
)


_PARAMETERIZED_KEYWORD_IDS = frozenset({
    "blast", "cleave", "deadly-demise", "firing-deck", "melta", "rapid-fire", "sustained-hits",
})
_KEYWORD_PARAMETER_SUFFIX = re.compile(r"\s*(?:x|d[36](?:\+[0-9]+)?|[0-9]+)$")


def _keyword_names(page: WikiPage) -> set[str]:
    return {name.strip().lower()
            for name in (page.fm.name_zh, page.fm.name_en, *page.fm.aliases) if name}


def attested_keyword_slug(keyword: str) -> Optional[str]:
    """Find one sourced core rule by an exact name or declared alias."""
    key = keyword.strip().lower()
    match = None
    try:
        for path in CORE_RULES_DIR.glob("*.md"):
            page = WikiPage.from_markdown(path.read_text(encoding="utf-8"))
            if page is None or page.fm.type != "core-rule" or key not in _keyword_names(page):
                continue
            if match is not None:
                return None
            match = (path.stem, page)
    except (OSError, ValueError, TypeError, AttributeError):
        # An unreadable or invalid glossary cannot establish a unique definition.
        return None
    if match is not None:
        slug, page = match
        if page.body and page.fm.sources and not page.fm.faction and slugify(slug) == slug:
            # The normal keyword tool accepts the filename slug and reads that
            # same page directly, even if another filename resembles the alias.
            return slug
    return None


def get_keyword_definition(
    keyword: str, core_rules_dir: Optional[Path] = None,
) -> Dict[str, Any]:
    """USR/核心概念定义：读 wiki/core-rules/ 术语页（纯代码匹配，不依赖 LLM）。"""
    core_rules_dir = core_rules_dir or CORE_RULES_DIR
    if not core_rules_dir.exists():
        return {"found": False, "page": None, "note": "core-rules 目录不存在"}

    keyword_norm = keyword.strip().lower()

    slug = slugify(keyword)
    candidate = core_rules_dir / f"{slug}.md"
    if candidate.exists():
        page = WikiPage.from_markdown(candidate.read_text(encoding="utf-8"))
        if page is not None:
            return {"found": True, "page": page}

    base_name = _KEYWORD_PARAMETER_SUFFIX.sub("", keyword_norm)
    parameterized_page = None
    for md_path in sorted(core_rules_dir.glob("*.md")):
        page = WikiPage.from_markdown(md_path.read_text(encoding="utf-8"))
        if page is None:
            continue
        names = _keyword_names(page)
        if keyword_norm in names:
            return {"found": True, "page": page}
        if (parameterized_page is None and page.fm.id in _PARAMETERIZED_KEYWORD_IDS
                and base_name != keyword_norm and base_name in names):
            parameterized_page = page

    if parameterized_page is not None:
        return {"found": True, "page": parameterized_page}
    return {"found": False, "page": None, "note": _KEYWORD_NOT_FOUND_NOTE}


# ── ⑧ 数据类：db_compile 只读封装 ─────────────────────────────────

# ⚠️ 「本工具没查到」和「这个单位不存在」是两件事，工具返回里必须把这句话说穿。
# 基准 #109（一次问四个泰坦的点数）实测：calc_points 只按 units.id 精确查表，四个中文名
# 全部返回「未找到该 unit id」，模型把这个**查询失败**升级成了**否定性事实断言**——
# 「泰坦军团是独立桌游、不是 40K 阵营、四个泰坦在 11 版无官方点数」。而事实相反：
# Adeptus Titanicus 是 11 版正经阵营，官方 MFM 有阵营页，库里四行点数与官网逐条一致。
# 同样四个单位逐个单独问（走 get_datasheet）全部答对，可见错的不是数据而是这条空手返回。
_CALC_POINTS_UNRESOLVED_NOTE = (
    "未能把这个名字解析到库内任何单位（本工具按 units.id 精确查表）。"
    "⚠️ 查不到 ≠ 该单位或该阵营不存在，也 ≠ 它没有官方点数——只说明这次名字解析没命中。"
    "请改用 get_datasheet 传用户原文里的中文名重查，或先用 entity_resolver 取 canonical id "
    "再回来算分；全都查不到就如实说「档案缺失」。"
    "禁止据此输出「该单位/阵营不存在」「不属于战锤40K」「无官方点数」这类否定性断言。"
)


# ⚠️ 「同名跨阵营」和「查不到」「有歧义所以不能答」是三件事，这条 note 要同时防住三种错法。
# 基准 #118（问「地狱兽（Helbrute）现在多少点？」）实测：库里 4 张各自独立的兵牌
# （CSM 130 / DG 110 / TS 110 / WE 120），而中文名解析是「中文名 → 单个 cid」的扁平表，
# 于是工具稳稳返回吞世者那张、模型照抄成「地狱兽当前点数为 120 分」——**一个数字，
# 不说是哪个阵营**（gold 判错情形 ①）。修法不是把它变成拒答：那会掉进 gold 判错情形 ②
# （#63 坦克指挥官那条「不降级也不作答」的死胡同）。所以本返回**照常给出已查到的数值**，
# 另外把全部兄弟行连同各自点数一并附上，只要求模型作答时把阵营说清楚。
_SAME_NAME_CROSS_FACTION_NOTE = (
    "⚠️ 同名跨阵营：这个名字在库里有多张**各自独立**的兵牌，分属不同阵营，"
    "点数与数值可能不同——全部候选及各自点数见 same_name_other_factions，"
    "均取自结构库，不是记忆。"
    "作答时**必须消歧**，二选一：要么把各阵营的数值逐一列出并指出差异，"
    "要么明确写出「以下按 XX 阵营的〈单位名〉回答」。"
    "禁止只报其中一个数值却不说明它属于哪个阵营。"
    "⚠️ 同时禁止因为有歧义就拒答、或在未给出任何已查证数值前就把问题退回用户提问——"
    "候选和点数本返回里都已给全；需要某一阵营的完整属性时，"
    "用 `名字 (阵营缩写)` 形式回查 get_datasheet 即可。"
)


def _same_name_disclosure(
    db_path: Path, unit_id: str,
) -> Optional[List[Dict[str, Any]]]:
    """同名跨阵营时 → 各兄弟行的 `候选名/阵营/点数`；不构成跨阵营歧义时 → None。

    点数一并查出来，是为了让模型**不必**再发一轮工具调用就能逐个阵营列全（少一轮就少一次
    「算了只说一个吧」的机会）；数值全部来自结构库，不给模型任何凭记忆补全的余地。
    """
    from db_compile.datasheet import same_name_factions

    rows = same_name_factions(db_path, unit_id)
    if not rows:
        return None
    values = _calc_points_impl(db_path, [row[0] for row in rows])
    return [{"candidate": "{} ({})".format(name_en, faction or "?"),
             "unit_id": uid, "faction": faction, "points": value.points,
             "is_the_one_answered_above": uid == unit_id, **_point_citation(value)}
            for (uid, name_en, faction), value in zip(rows, values)]


def _point_citation(value: UnitPoints) -> Dict[str, Any]:
    out = {"points_sources": [value.points_source]} if value.points_source else {}
    if value.lifecycle:
        out["lifecycle"] = asdict(value.lifecycle)
    if value.historical_points_source:
        out["historical_points"] = value.historical_points
        out["historical_points_source"] = value.historical_points_source
    return out


def _with_exact_mfm_history(value: UnitPoints, db_path: Path) -> UnitPoints:
    # An exact canonical card may have lost its current price while retaining an
    # official earlier tier. Lifecycle archives keep their separate opt-in.
    if (value.points_source and value.points_source["status"] == "historical"
            and value.lifecycle is None and value.historical_points_source is None):
        value, = _calc_points_impl(db_path, [value.unit_id], include_historical=True)
    return value


def _published_mfm_links(unit: Dict[str, Any]) -> List[Dict[str, Any]]:
    """Keep the existing citation consumer payload alongside the dated evidence."""
    if unit.get("official_prices"):
        return [{"url": row["source_url"], "fetched_at": row["fetched_at"]}
                for row in unit["official_prices"]]
    return [{"url": source["url"], "fetched_at": source.get("fetched_at")}
            for source in unit.get("points_sources", [])
            if source["status"] == "published_snapshot" and source.get("url")]


def calc_points(
    unit_list: List[str],
    db_path: Optional[Path] = None,
    resolver: Optional[EntityResolver] = None,
    *,
    include_historical: bool = False,
) -> Dict[str, Any]:
    """精确算分（SQLite，db_compile.calc_points）。点数缺失时诚实报告原因，不编造数值。

    底层 `db_compile.calc_points` 是纯 id 查表（保持不变——它被军表/web 侧按 canonical id
    直调）。名字解析放在这层 agent 包装里：LLM 拿到的是用户原文里的中文名，按既有约定
    直接查 id 必然全空，于是它只能凭记忆作答（基准 #109 的硬错来源）。这里先按 id 查，
    只对「未找到该 unit id」的那几个走 entity_resolver 重试，既不改变纯 id 调用的行为，
    也让中文名这条最常见的入参形态真的能查到。
    """
    from db_compile.calc_points import UNKNOWN_UNIT_NOTE
    from web_api.official_points import (
        PriceSelectorError, _canonical_identity_matches, _selector_preflight, exact_unit,
    )

    # 参数防护（评审 M#4）：LLM 可能把 unit_list 传成单个字符串——字符串是可迭代的，
    # 会被逐字符拆成"单位名"胡乱查询。字符串包成单元素列表；其余非列表类型明确报错。
    if isinstance(unit_list, str):
        unit_list = [unit_list]
    elif not isinstance(unit_list, (list, tuple)):
        # `param_error` 是给 loop._EMPTY_CHECKS 看的放行标记（审查 R1-M1）：参数写错不是
        # 「库里查不到」，模型照下面这句指路改个参就能自行恢复，当场降级 classic 等于把
        # 恢复机会一起没收——与「未知工具/工具异常写回 messages 让模型改正」的既有策略
        # 保持一致。**别删这个键**：删了这条就退回「参数错误 → 静默降级」。
        return {"ok": False, "found": False, "units": [], "param_error": True,
                "note": (f"参数错误：unit_list 应为单位名列表，收到 "
                         f"{type(unit_list).__name__}。请把入参改成列表后重试，"
                         f'例如 ["罗伯特·基里曼", "终结者小队"]。')}
    db_path = db_path or DB_PATH
    if not Path(db_path).exists():
        return {"found": False, "units": [], "note": "wh40k.sqlite 不存在，需先跑 db_compile"}
    point_options = {"include_historical": True} if include_historical is True else {}
    results = _calc_points_impl(db_path, list(unit_list), **point_options)
    units: List[Dict[str, Any]] = []
    unresolved: List[str] = []
    ambiguous_queries: List[str] = []
    for query, r in zip(unit_list, results):
        homonym = _battle_sisters_ambiguity(str(query), db_path)
        if homonym:
            candidates = homonym["candidates_preview"]
            values = _calc_points_impl(db_path, [candidate["unit_id"] for candidate in candidates])
            units.append({
                "unit_id": None, "name_en": None, "points": None,
                "query": str(query), "ambiguous": True, "candidates": homonym["candidates"],
                "same_name_other_factions": [
                    {**candidate, "points": value.points, **_point_citation(value)}
                    for candidate, value in zip(candidates, values)],
                "note": _SAME_NAME_CROSS_FACTION_NOTE,
            })
            ambiguous_queries.append(str(query))
            continue
        canonical_qualified = None
        if (isinstance(query, str) and query.strip().endswith((")", "）"))
                and not query.strip().startswith(("@mfm:", "@literal:"))):
            local = resolver or EntityResolver(db_path=Path(db_path))
            resolve_qualified = getattr(local, "resolve_faction_qualified", lambda name: None)
            canonical_qualified = resolve_qualified(query)
        if _selector_preflight(query) and not (
                canonical_qualified and canonical_qualified.confidence == "exact"):
            try:
                selected = exact_unit(db_path, query)
            except PriceSelectorError as exc:
                units.append({"unit_id": None, "name_en": None, "points": None,
                              "query": str(query), "unresolved": True, "note": str(exc)})
                unresolved.append(str(query))
                continue
            except ValueError:  # A reserved selector on an older DB stays unresolved.
                selected = None
            if str(query).strip().startswith(("@mfm:", "@literal:")):
                if selected:
                    units.append(with_ledger_points_sources(selected))
                else:
                    units.append({"unit_id": None, "name_en": None, "points": None,
                                  "query": str(query), "unresolved": True,
                                  "note": "Exact price selector requires matching local source evidence"})
                    unresolved.append(str(query))
                continue
        if r.note != UNKNOWN_UNIT_NOTE:
            r = _with_exact_mfm_history(r, db_path)
            units.append({"unit_id": r.unit_id, "name_en": r.name_en,
                          "points": r.points, "note": r.note, **_point_citation(r)})
            continue

        if resolver is None and Path(db_path) != Path(DB_PATH):
            # Existing IDs need only units; construct the copied-DB resolver
            # lazily for name resolution, never falling back to production.
            resolver = EntityResolver(db_path=Path(db_path))

        archived = _archived_record(str(query), resolver=resolver, db_path=db_path)
        if archived:
            # Never put a retired source price in the current points field or
            # hand a source ID to roster/current-unit calculations.
            summary = {key: value for key, value in archived.items() if key != "raw"}
            # The official ledger can acquire a current price before a canonical
            # card exists. Use the archive's verified English identity for aliases;
            # never substitute a fuzzy variant or resolve ambiguous prices to old ones.
            try:
                official = exact_unit(db_path, archived["name_en"]) if archived["name_en"] else None
            except ValueError:  # Older databases may not have the complete ledger.
                official = None
            from db_compile.source_archive import archive_price_identity_matches
            if official and not archive_price_identity_matches(archived, official):
                official = None
            current = (with_ledger_points_sources(official) if official else {
                "unit_id": None, "name_en": archived["name_en"],
                "points": None, "note": archived["source_scope"],
            })
            identity_note = (
                " 历史记录的已验证单位编成与版本边界见 "
                "historical_record.identity_scope；不得反称缓存未区分这些版本。"
                if archived.get("identity_scope") else ""
            )
            units.append({**current, "historical_points": archived["historical_points"],
                          "query": str(query), "historical_record": summary,
                          "note": current["note"] + (
                              " 历史缓存另列于 historical_record；historical_points 不是现行点数。"
                              if official else "") + identity_note})
            continue

        try:
            official = (None if canonical_qualified and canonical_qualified.confidence == "exact"
                        else exact_unit(db_path, str(query)))
        except ValueError:  # Databases built before the full ledger remain supported.
            official = None
        resolved = _resolve_for_points(str(query), resolver)
        canonical_id = (resolved or {}).get("canonical_id")
        # Exact price identity beats a fuzzy sibling or a partial canonical name
        # index. Equal prices across factions remain ambiguous. An unambiguous
        # exact canonical match keeps its existing valid ID/current-tier path.
        if official and (not canonical_id or resolved.get("confidence") != "exact"
                         or not _canonical_identity_matches(db_path, canonical_id, official)):
            units.append(with_ledger_points_sources(official))
            continue
        archived_id = ((resolved or {}).get("lifecycle") or {}).get("entity_id")
        lookup_id = canonical_id or archived_id
        if lookup_id:
            exact = resolved.get("confidence") == "exact"
            # The resolver only attaches lifecycle records to exact archive identities.
            options = point_options if exact or archived_id else {}
            retry, = _calc_points_impl(db_path, [lookup_id], **options)
            if exact:
                retry = _with_exact_mfm_history(retry, db_path)
            if retry.note != UNKNOWN_UNIT_NOTE:
                entry: Dict[str, Any] = {
                    "unit_id": retry.unit_id, "name_en": retry.name_en,
                    "points": retry.points, "note": retry.note, **_point_citation(retry),
                    "query": str(query),
                    "resolved_via": {"canonical_id": canonical_id,
                                     "confidence": resolved.get("confidence")},
                }
                # 名字解析成功 ≠ 名字精确：模糊命中（拼错/简称）也会给出一个确定的点数，
                # 不声明的话用户看不出这个数字属于另一个名字的单位。
                if resolved.get("confidence") == "fuzzy":
                    entry["note"] = (entry.get("note") or "") + _FUZZY_DECLARE_NOTE
                # 名字解析成功 ≠ 名字无歧义：中文名索引是扁平表，四选一也会报 exact（#118）
                siblings = _same_name_disclosure(db_path, retry.unit_id)
                if siblings:
                    entry["same_name_other_factions"] = siblings
                    entry["note"] = _SAME_NAME_CROSS_FACTION_NOTE
                    ambiguous_queries.append(str(query))
                units.append(entry)
                continue

        # 英文名多命中（`Helbrute` → 4 个阵营候选）此前只回候选、一个点数都不给，模型要么
        # 反问用户（判错情形 ②）要么凭记忆填数（判错情形 ③）。这里把候选逐个算出来。
        expanded = _points_for_candidates(
            db_path, (resolved or {}).get("candidates") or [], resolver)
        if expanded:
            units.append({
                "unit_id": None, "name_en": None, "points": None,
                "query": str(query), "ambiguous": True,
                "candidates": (resolved or {}).get("candidates") or [],
                "same_name_other_factions": expanded,
                "note": _SAME_NAME_CROSS_FACTION_NOTE,
            })
            ambiguous_queries.append(str(query))
            continue

        if official:
            units.append(with_ledger_points_sources(official))
            continue
        unresolved.append(str(query))
        near = (resolved or {}).get("suggestions") or []
        units.append({"unit_id": r.unit_id, "name_en": None, "points": None,
                      "unresolved": True,
                      "candidates": (resolved or {}).get("candidates") or [],
                      "suggestions": near,
                      "note": (_RESOLVER_NEAR_MISS_NOTE if near
                               else _CALC_POINTS_UNRESOLVED_NOTE)})

    out: Dict[str, Any] = {"found": True}
    if any(source["status"] in ("published_snapshot", "historical")
           for unit in units if not unit.get("source_scope")
           for source in unit.get("points_sources", [])):
        out["source_scope"] = ("MFM 快照仅查证所引点数，未核对完整现行 Codex 或官方应用中的规则与单位身份。"
                               "快照日期为抓取日，不是生效日。")
    out["units"] = units
    sources: List[Dict[str, Any]] = []
    for unit in units:
        for item in _published_mfm_links(unit):
            if item not in sources:
                sources.append(item)
    if sources:
        out["official_sources"] = sources
    if ambiguous_queries:
        out["same_name_cross_faction"] = ambiguous_queries
        out["note"] = ("以下名字同名跨阵营：" + "、".join(ambiguous_queries)
                       + "。" + _SAME_NAME_CROSS_FACTION_NOTE)
    if unresolved:
        out["unresolved"] = unresolved
        # 两种情况可以同时出现（一次问多个单位），措辞各自保留，别互相覆盖
        out["note"] = (out.get("note", "")
                       + "以下名字没能解析到库内单位：" + "、".join(unresolved)
                       + "。" + _CALC_POINTS_UNRESOLVED_NOTE)
    return out


def _points_for_candidates(
    db_path: Path, candidates: List[str], resolver: Optional[EntityResolver],
) -> List[Dict[str, Any]]:
    """`Helbrute (WE)` 形式的候选串 → 各自的 `候选名/阵营/点数`；一个都解析不到则返回空表。"""
    out: List[Dict[str, Any]] = []
    for cand in candidates:
        cid = (_resolve_for_points(cand, resolver) or {}).get("canonical_id")
        if not cid:
            continue
        r = _calc_points_impl(db_path, [cid])[0]
        out.append({"candidate": cand, "unit_id": r.unit_id,
                    "name_en": r.name_en, "points": r.points, "note": r.note,
                    **_point_citation(r)})
    return out


def _resolve_for_points(
    name: str, resolver: Optional[EntityResolver],
) -> Optional[Dict[str, Any]]:
    """名字 → canonical id；解析器构造/查询失败不许把整次算分带崩（诚实返回 None 即可）。"""
    try:
        return entity_resolver(name, resolver=resolver)
    except Exception:
        return None


def get_datasheet(
    name_or_id: str,
    db_path: Optional[Path] = None,
    resolver: Optional[EntityResolver] = None,
) -> Dict[str, Any]:
    """英文属性块查表：单位名/id → M/T/Sv/W + 武器 A/S/AP/D + 点数（db_compile.datasheet）。

    分层评测证明数值/属性题在 PDF 里检索会被译名/拍扁坑；此工具直接查 L3 结构库拿干净真值，
    是数值类问题的首选路径。英文为权威真值，中文名可缺。查不到诚实报缺，绝不编造。
    """
    import sqlite3
    from contextlib import closing
    from dataclasses import asdict

    from db_compile.ability_localization import (localized_ability_name, matched_ability_entries,
                                                 split_ability_entries)
    from db_compile.datasheet import AmbiguousUnitName, find_datasheet, load_abilities

    db_path = db_path or DB_PATH
    if not Path(db_path).exists():
        return {"found": False, "datasheet": None,
                "note": "wh40k.sqlite 不存在，需先跑 db_compile build"}

    homonym = _battle_sisters_ambiguity(name_or_id, db_path)
    if homonym:
        return {**homonym, "found": False, "datasheet": None, "reason": "ambiguous"}
    price = _source_price_result(name_or_id, db_path, resolver)
    if price is not None:
        return price
    if resolver is None and Path(db_path) != Path(DB_PATH):
        resolver = EntityResolver(db_path=Path(db_path))
    try:
        ds = find_datasheet(db_path, name_or_id,
                            resolver=resolver or _get_default_resolver())
    except AmbiguousUnitName as exc:
        # 评审 #25：同名单位存在于多个阵营（如 Helbrute×4），静默取一会答错阵营数据。
        # 附各候选核心属性预览——LLM 可按上下文选定或逐一披露，无需（也不许）凭记忆填数。
        from db_compile.datasheet import lookup_datasheet
        preview = []
        for uid, nm, fac in exc.hits[:6]:
            ds2 = lookup_datasheet(db_path, uid)
            if ds2 and ds2.models:
                m0 = ds2.models[0]
                preview.append({"candidate": "{} ({})".format(nm, fac or "?"),
                                "faction": ds2.faction, "m": m0.m, "t": m0.t,
                                "sv": m0.sv, "w": m0.w})
        return {"found": False, "datasheet": None, "reason": "ambiguous",
                "candidates": exc.candidates,
                "candidates_preview": preview,
                "note": "同名单位存在于多个阵营，各阵营数值可能不同（见 candidates_preview）。"
                        "请按问题上下文用候选名（含阵营缩写）重查其一；无法确定阵营时，"
                        "逐一列出各候选数值作答，绝不要只挑一个当作唯一答案："
                        + "、".join(exc.candidates)}
    if ds is None:
        archived = _archived_record(name_or_id, resolver=resolver, db_path=db_path)
        if archived:
            return {**_historical_result(archived), "datasheet": None}
        # 名字没解析到、但库里有几个「长得像」的 ⇒ 大概率用户报了个不存在的名字。
        # 这条分支**不能**只回「库中未找到该单位」就交给 _EMPTY_CHECKS 降级：经典链拿到的
        # 是一堆按相似词检索出来的片段，模型很容易顺着写成「这个单位是……」。
        # 其余查空情形（俗名/集合名，一个近似名都没有）维持原样降级——那是 loop.py
        # `_EMPTY_CHECKS["get_datasheet"]` 注释里点名的「回归 7 题」防线，不要动。
        resolved = _resolve_for_points(name_or_id, resolver) or {}
        near = resolved.get("suggestions")
        if near:
            # Keep a recoverable multiple-match result visible to the agent,
            # but never invite an exact re-query of an unverified suggestion.
            reason = "ambiguous" if resolved.get("confidence") == "ambiguous" else "near_miss_only"
            return {"found": False, "datasheet": None, "reason": reason,
                    "suggestions": list(near), "note": _RESOLVER_NEAR_MISS_NOTE}
        if resolved.get("confidence") == "ambiguous" and resolved.get("candidates"):
            # A name-resolution ambiguity is recoverable evidence, not an
            # absent datasheet. Keep the candidates without accepting fuzzy
            # guesses as authoritative numeric data.
            return {"found": False, "datasheet": None, "reason": "ambiguous",
                    "candidates": resolved["candidates"],
                    "note": _RESOLVER_AMBIGUOUS_NOTE}
        return {"found": False, "datasheet": None,
                "candidates": resolved.get("candidates", []),
                "note": "库中未找到该名称与阵营的唯一匹配；未命中不等于单位不存在。"
                        "若有 candidates，请把候选串原样回填重查；也可改用未加限定的名字查候选。"}

    ability_index: List[dict] = []
    # Keep the compact names at the wire head and the full official rows at the
    # tail. Long weapon and translation tables can occupy the middle.
    with closing(sqlite3.connect(Path(db_path).resolve().as_uri() + "?mode=ro", uri=True)) as conn:
        decision = Lifecycle(conn).unit_decision(conn, ds.unit_id)
        if decision:
            return {"found": False, "datasheet": None, "reason": "unit_retired",
                    "lifecycle": asdict(decision),
                    "note": "该兵牌已归档。可用准确 ID 调用 get_entity 查询历史资料。"}
        body = body_sources(conn, ds.unit_id)
        abilities = load_abilities(conn, ds.unit_id)
    out: Dict[str, Any] = {"found": True, "ability_index": ability_index, "body_sources": body,
                           "points_sources": [ds.points_source] if ds.points_source else []}
    datasheet = asdict(ds)
    datasheet.pop("points_source")
    out["datasheet"] = datasheet
    sources = _published_mfm_links(out)
    if sources:
        out["official_sources"] = sources
        out["source_scope"] = (
            "MFM 溯源只证明点数同步。兵牌属性和技能来自既有结构库，"
            "尚未逐字段复核全部最新补丁，不能据此认证全部现行规则。")
        out["model_note"] = "问当前规则效果时请同时检索最新 Faction Pack。"
    # 上面的 AmbiguousUnitName 分支只覆盖**英文名**直查多命中；中文名走 entity_resolver，
    # 而中文索引是「中文名 → 单个 cid」的扁平表，四选一同样报 exact、悄悄落到其中一张
    # （基准 #118 的地狱兽）。这里按拿到的 unit_id 反查兄弟行，把漏掉的那半边歧义补报。
    siblings = _same_name_disclosure(db_path, ds.unit_id)
    if siblings:
        out["same_name_other_factions"] = siblings
        out["note"] = _SAME_NAME_CROSS_FACTION_NOTE
    # 叠加黑图书馆中文原生 datasheet（属性/能力/武器）——英文仍是权威真值，
    # 中文层供作答时用母语呈现能力/武器描述。表不存在或无此单位时静默跳过。
    # ⚠️ 这两段**必须分开 try**（审查 R1-M4）：原先一个裸 `except Exception: pass` 同时罩住
    # 中文层加载与两源冲突检测，于是任一环节抛异常时，不仅中文层没了，「数值以官方英文为准」
    # 那句**诚实披露也一并消失**，且全程无日志——正是 CLAUDE.md 明令的「except 分支必须打
    # 显眼日志」违例。合并回去就等于让披露重新可被静默吞掉。
    zh = None
    try:
        from db_compile.blacklibrary import load_zh_detail
        zh = load_zh_detail(db_path, ds.unit_id)
    except Exception as exc:  # noqa: BLE001
        # 表不存在/未建中文层是预期情形（中文层可选），但要留痕，不能装作没发生
        _log.warning("get_datasheet：黑图书馆中文层加载失败（unit_id=%s）：%s", ds.unit_id, exc)
    entries, faction_labels = split_ability_entries((zh or {}).get("能力"))
    localized = matched_ability_entries(entries, abilities)
    if faction_labels:
        out["blacklibrary_faction_labels"] = faction_labels
    if zh:
        if zh.get("能力") is not None:
            # Keep only explicitly matched rows beside the canonical abilities.
            # Without an English layer, keep the standalone Chinese source text.
            selected = [dict(item, canonical_name_en=name) for name, item in localized.items()]
            zh = {**zh, "能力": selected if abilities else entries}
        out["datasheet_zh"] = zh
        # 两源数值不一致时显式标注，防止一次回答内部自相矛盾——官方英文块为准。
        conflicts = None
        try:
            from db_compile.datasheet import diff_core_stats
            conflicts = diff_core_stats(ds, zh)
        except Exception as exc:  # noqa: BLE001
            _log.warning("get_datasheet：两源数值冲突检测失败（unit_id=%s）：%s", ds.unit_id, exc)
            # 检测本身挂了 ⇒ 无法断言「两源一致」，如实说出来而不是沉默
            out["note"] = (out.get("note", "")
                           + "（中文层与官方源的数值一致性检测未能完成，"
                             "数值一律以官方英文属性块(datasheet)为准。）")
        if conflicts:
            out["stat_conflicts"] = conflicts
            # 追加而非覆盖：同名跨阵营的消歧铁律不能被这句话顶掉
            out["note"] = (out.get("note", "")
                           + "黑图书馆中文层与官方源在部分属性上不一致，"
                             "数值以官方英文属性块(datasheet)为准。")
    for ability in abilities:
        name = ability["name_en"]
        identity = {"name_en": name}
        translation = ability.get("name_zh") or localized_ability_name(localized.get(name.strip(), {}))
        if translation and translation.casefold() != name.casefold():
            identity["name_zh"] = translation
        ability_index.append(identity)
    out["abilities"] = abilities
    return out


def get_weapon_profile(name: str, offset: int = 0, *,
                       db_path: Optional[Path] = None) -> Dict[str, Any]:
    """Look up a complete Chinese or English weapon name in the structured DB."""
    from db_compile.datasheet import lookup_weapon_profiles

    if not isinstance(name, str) or not name.strip() or type(offset) is not int or offset < 0:
        return {"found": False, "matches": [], "reason": "invalid_arguments",
                "note": "请传入完整的中文或英文武器名，并使用非负整数 offset。"}
    path = db_path or DB_PATH
    if not path.is_file():
        return {"found": False, "matches": [], "reason": "db_unavailable",
                "note": "武器结构库不可用，不能据此判断武器是否存在。可用 rag_search 查保留语料。"}
    # Small pages keep each profile, carrier, and its sources together in the tool message.
    result = lookup_weapon_profiles(path, name, offset, limit=3)
    found = bool(result["total"])
    out = {"found": found, "ambiguous": result["profile_count"] > 1, **result}
    if not found:
        out["note"] = ("本次按完整名称查询未命中结构库武器行，不代表该武器不存在。"
                       "请换用已知的中英文全称、按持有单位查 get_datasheet，或用 rag_search 查保留语料。")
    elif not out["matches"]:
        out["note"] = "本次 offset 已超出匹配范围，请从 offset=0 重查。"
    elif out["ambiguous"]:
        out["note"] = "该名称匹配到多种武器属性，请按持有单位及阵营说明差异。"
    return out


# ── ⑩ 兜底：只读包装 app.py 现有混合检索（绝不修改 app.py）──────────

# rag_search 是**唯一**一个空手结果一定会被模型看到的工具：loop.py 的降级分支显式排除了它
# （`tool_name != "rag_search"`——它自己就是兜底目标，降级到自己没意义），所以这里的措辞就是
# 模型作答前看到的最后一句话。三种失败态此前共用同一个形状 `{found: False, passages: []}`，
# 模型无从区分「语料里没有」和「检索管线自己坏了」，很容易把工具故障写成「档案里没有这条规则」
# 的否定性断言（#109 同型）。故按失败性质分开措辞，并给 error 标志。
_RAG_EMPTY_NOTE = (
    "本次混合检索没有命中任何段落（提问措辞/译名与语料用词不一致时最常见）。"
    "⚠️ 没检索到 ≠ 该规则或该单位不存在。请换更短的关键词、或改用中/英文术语再检一次，"
    "也可以改用 get_datasheet / get_entity / get_keyword_definition 直查结构库；"
    "仍无结果就如实说「档案缺失，建议查阅原始规则书」，"
    "禁止据此输出「规则书里没有这条规则」「该单位不存在」这类否定性断言。"
)
_RAG_UNAVAILABLE_HINT = (
    "⚠️ 这是**检索侧环境故障**，不是「语料里没有相关内容」——不可据此判断该规则/单位是否存在。"
    "请改用 get_datasheet / get_entity / get_keyword_definition 直查结构库；"
    "都取不到就如实说明本次检索不可用，禁止输出任何否定性事实断言。"
)
# 部分召回通道挂了但仍有命中：结果是**不完整**的，可以据此作答，但不许当成全库结论。
_RAG_PARTIAL_NOTE = (
    "⚠️ 本次检索有部分召回通道故障（见 retrieval_errors），返回的段落**不完整**。"
    "可据已返回内容作答，但不得据此断言「语料里只有这些」或「没有别的规则」。"
)


def _supports_errors_channel(fn: Any) -> bool:
    """app.hybrid_retrieve 是否认识 errors 侧信道。

    只读包装的纪律是「不能要求 app.py 必须是新版」：老版本 app.py、脚本里的替身、
    测试里的假 app 模块都只有 4 个位置参数。签名不认就退回旧调用（此时行为与从前一致），
    而不是把 TypeError 混进业务异常里——那会把「签名不匹配」误报成「检索管线故障」。
    """
    try:
        return "errors" in inspect.signature(fn).parameters
    except (TypeError, ValueError):
        return False


def rag_search(query: str, app_module: Optional[Any] = None) -> Dict[str, Any]:
    """现有混合检索（兜底）。只读调用 app.py 的 load_resources/build_bm25/hybrid_retrieve，
    不修改 app.py 本身。

    失败态分两类并各自标注：`error=True` 表示检索管线/环境本身不可用（知识库未构建、调用异常、
    所有召回通道都抛异常），`error` 缺省表示检索跑通了但零命中——后者才是关于语料内容的信息。

    审查 H1：`hybrid_retrieve` 内部把 FAISS/BM25/规则层保底的异常降级成 st.warning
    （Streamlit 侧「一路挂了另一路还能用」是有意为之），因此这里必须走 errors 侧信道
    主动收集，否则管线故障会以「零命中」的形状抵达模型，直接喂出否定性断言。
    """
    try:
        app = app_module if app_module is not None else _import_app()
        embeddings, vectorstore, reranker, reranker_warning = app.load_resources()
        if vectorstore is None:
            return {"found": False, "error": True, "passages": [],
                    "note": "知识库未构建（local_vector_store 为空），请先跑 ingest.py。"
                            + _RAG_UNAVAILABLE_HINT}

        bm25_retriever = app.build_bm25(vectorstore)
        kwargs: Dict[str, Any] = {
            "query": query,
            "vectorstore": vectorstore,
            "bm25_retriever": bm25_retriever,
            "reranker": reranker,
        }
        retrieval_errors: List[str] = []
        if _supports_errors_channel(app.hybrid_retrieve):
            kwargs["errors"] = retrieval_errors
        passages = app.hybrid_retrieve(**kwargs)

        if not passages and retrieval_errors:
            # 零命中 + 有故障 ⇒ 这不是「语料里没有」，是检索没跑成。
            return {"found": False, "error": True, "passages": [],
                    "retrieval_errors": list(retrieval_errors),
                    "note": "混合检索的召回通道全部失败："
                            + "；".join(retrieval_errors) + "。"
                            + _RAG_UNAVAILABLE_HINT}
        out: Dict[str, Any] = {
            "found": bool(passages),
            "passages": passages,
            "note": None if passages else _RAG_EMPTY_NOTE,
        }
        if retrieval_errors:
            out["retrieval_errors"] = list(retrieval_errors)
            out["partial"] = True
            out["note"] = _RAG_PARTIAL_NOTE
        return out
    except Exception as exc:
        return {"found": False, "error": True, "passages": [],
                "note": f"rag_search 执行异常（检索管线本身出错）: {exc}。"
                        + _RAG_UNAVAILABLE_HINT}


# ── 未建模能力：诚实打桩，严禁伪造结果 ────────────────────────────

def _not_modeled(tool: str, note: str) -> Dict[str, Any]:
    return {"ok": False, "modeled": False, "tool": tool, "note": note}


def judge_fight_order(ctx: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
    """P5-b/e：Fight phase 先攻判定（11 版口径）。

    ctx（全可选，含默认）：
      attacker / defender：单位名（仅作展示，不解析）。
      attacker_charged：攻方本回合是否冲锋（默认 True——"我冲上去"语境）。
      attacker_fights_first / attacker_fights_last / defender_fights_first /
      defender_fights_last：布尔（Fights First / Fights Last 能力，datasheet 上有则填）。
      counter_offensive_by："attacker" | "defender"（谁用 Counter-offensive 战略）。

    Fights First 等能力无法从库里可靠自动判定（见 abilities T1），故由调用方显式提供，
    不猜、不静默默认（除"冲锋"默认按语境 True）。
    """
    ctx = ctx or {}
    try:
        from engines.simulator.fight_order import FighterState, judge
    except Exception as exc:  # noqa: BLE001
        return {"ok": False, "modeled": True, "tool": "judge_fight_order",
                "note": f"fight_order 导入失败: {exc}"}

    a_name = str(ctx.get("attacker", "攻方"))
    b_name = str(ctx.get("defender", "守方"))
    co_raw = ctx.get("counter_offensive_by")
    co_by = None
    co_is_a: Optional[bool] = None      # 方向的权威入参，名字在镜像对局里分不出（审查 R1-M2）
    if a_name == b_name and co_raw in (a_name, b_name):
        co_by = a_name                  # 攻守同名且只给了名字：交给 judge 显式披露，不猜
    elif co_raw in ("attacker", "a", a_name):
        co_by, co_is_a = a_name, True
    elif co_raw in ("defender", "b", b_name):
        co_by, co_is_a = b_name, False

    a = FighterState(a_name, is_active_player=True,
                     charged=bool(ctx.get("attacker_charged", True)),
                     fights_first=bool(ctx.get("attacker_fights_first")),
                     fights_last=bool(ctx.get("attacker_fights_last")))
    b = FighterState(b_name, is_active_player=False, charged=False,
                     fights_first=bool(ctx.get("defender_fights_first")),
                     fights_last=bool(ctx.get("defender_fights_last")))
    v = judge(a, b, counter_offensive_by=co_by, counter_offensive_is_a=co_is_a)
    return {
        "ok": True, "modeled": True, "tool": "judge_fight_order",
        "first_striker": v.first_striker,
        "first_side": "attacker" if v.first_is_a else "defender",  # 名字可能相同，用侧标识
        "order": list(v.order),
        "simultaneous_risk": v.simultaneous_risk,
        "rationale": v.rationale,
        "rule_refs": list(v.rule_refs),
        "counter_offensive_note": v.counter_offensive_note,
    }


def _resolve_unit(name: str, resolver: Optional[EntityResolver] = None) -> Dict[str, Any]:
    """单位名 → canonical id，返回统一形态；三失败路径显式区分，绝不静默取第一个。"""
    r = entity_resolver(name, resolver=resolver)
    cid, name_en, conf, cands = (r["canonical_id"], r["name_en"],
                                 r["confidence"], r["candidates"])
    if conf == "ambiguous":
        return {"ok": False, "reason": "ambiguous", "input": name,
                "candidates": cands,
                "note": f"『{name}』有多个候选，请指明其一：" + "、".join(cands[:8])}
    if r.get("lifecycle"):
        return {"ok": False, "reason": "unit_retired", "input": name,
                "lifecycle": r["lifecycle"], "note": r["note"]}
    if cid is None:
        return {"ok": False, "reason": "not_found", "input": name,
                "note": f"未解析到单位『{name}』（译名未收录或拼写不符），请换用更精确的名称"}
    out = {"ok": True, "canonical_id": cid, "name_en": name_en, "confidence": conf}
    if conf == "fuzzy":
        out["warning"] = f"『{name}』为模糊匹配到 {name_en}，若非此单位请用更精确的名称"
    return out


def _report_to_dict(rep) -> Dict[str, Any]:
    """SimReport → JSON 可序列化 dict（含递归的 reverse）。"""
    return {
        "expected_damage": rep.expected_damage,
        "expected_kills": rep.expected_kills,
        "wipe_probability": rep.wipe_probability,
        "distribution": rep.distribution,
        "funnel": rep.funnel,
        "efficiency": rep.efficiency,
        "modeled_effects": rep.modeled_effects,
        "not_modeled": rep.not_modeled,
        "bias_notes": rep.bias_notes,
        "iterations": rep.iterations,
        "seed": rep.seed,
        "reverse": _report_to_dict(rep.reverse) if rep.reverse else None,
    }


def simulate_combat(
    attacker: str, defender: str, options: Optional[Dict[str, Any]] = None,
    db_path: Optional[Path] = None, resolver: Optional[EntityResolver] = None,
) -> Dict[str, Any]:
    """P4 蒙特卡洛：attacker 打 defender 一次攻击序列 × N，返回带诚实声明的报告。

    options（全可选）：phase(shooting|melee)、charge、half_range、cover、stationary、
    long_range、indirect；attacker_models、defender_models；loadout=[[武器名,数量],...]
    （多模型单位必填，否则返回 ambiguous+武器池）；defender_loadout（给了则串行幸存反打）；
    fnp(守方无痛X)、damage_reduction；n(默认8000)、seed。
    P7 阵营 DSL：guided、markerlight_observer、detachment(分队名，如 Kauyon/Mont'ka)、
    detachment_rounds(假设处于分队规则生效轮次)、stratagems=[战略 id/英文名/中文名,...]
    （一次性 opt-in；CP 不结算，未匹配/分队不符显式披露）。
    P7-PR4 新增：enhancements=[增强名,...]（opt-in 同战略）；假设开关
    range_within_12/range_within_8（Bonded Heroes 射程档）、target_below_starting/
    target_below_half（Hunter's Instincts 战损档）、markerlight_visible、bearer_leading；
    守方向：defender_detachment、defender_stratagems、defender_enhancements、
    defender_hidden、defender_bearer_leading（防守 DSL 经 inject_target 注入）。
    """
    db_path = db_path or DB_PATH
    if not Path(db_path).exists():
        return {"ok": False, "modeled": True, "tool": "simulate_combat",
                "note": "wh40k.sqlite 不存在，需先跑 db_compile build"}

    a = _resolve_unit(attacker, resolver=resolver)
    if not a["ok"]:
        return {"ok": False, "modeled": True, "tool": "simulate_combat", **a}
    d = _resolve_unit(defender, resolver=resolver)
    if not d["ok"]:
        return {"ok": False, "modeled": True, "tool": "simulate_combat", **d}
    return simulate_combat_resolved(a, d, options, db_path)


def simulate_combat_resolved(
    a: Dict[str, Any], d: Dict[str, Any],
    options: Optional[Dict[str, Any]] = None, db_path: Optional[Path] = None,
) -> Dict[str, Any]:
    """已解析攻/守（{"canonical_id","name_en",可选"warning"}）→ 模拟核心。

    web_api /simulate 用图鉴 canonical id 直调（免名字解析歧义）；
    simulate_combat 解析名字后同走此核心。options 语义见 simulate_combat。
    """
    options = options or {}
    db_path = db_path or DB_PATH
    if not Path(db_path).exists():
        return {"ok": False, "modeled": True, "tool": "simulate_combat",
                "note": "wh40k.sqlite 不存在，需先跑 db_compile build"}

    # Both forward and reverse bodies must be qualified before stale SQL rows
    # enter assembly. The price ledger never certifies these body fields.
    import sqlite3
    from contextlib import closing
    from db_compile.coverage_notes import CoverageError, body_support
    from engines.simulator.profile import unavailable_choice
    coverage_warnings = []
    reverse_body = bool(options.get("reverse") or options.get("defender_loadout"))
    try:
        with closing(sqlite3.connect(str(db_path))) as conn:
            policy = Lifecycle(conn)
            decisions = []
            for side, subject in (("attacker", a), ("defender", d)):
                lifecycle = policy.unit_decision(conn, subject["canonical_id"])
                if lifecycle:
                    return {"ok": False, "modeled": False, "tool": "simulate_combat",
                            "reason": "unit_retired", "lifecycle": asdict(lifecycle),
                            "note": f"{subject['name_en']} 已归档，无法用于现行模拟。"}
                prefix = "" if side == "attacker" else "defender_"
                unavailable = unavailable_choice(
                    conn, policy, subject["canonical_id"],
                    options.get(prefix + "detachment"), options.get(prefix + "enhancements"),
                )
                if unavailable:
                    reason, label = unavailable
                    return {"ok": False, "modeled": False, "tool": "simulate_combat",
                            "reason": reason, "note": f"所选「{label}」已归档或属于其他游戏模式。"}
                fields = {"models", "keywords", "composition", "abilities"}
                if side == "attacker" or reverse_body:
                    fields.update(("weapons", "equipment"))
                decisions.append((side, body_support(
                    conn, unit_id=subject["canonical_id"], required_fields=fields)))
            for side, decision in decisions:
                if decision.note:
                    coverage_warnings.append(f"{side}: {decision.note}")
            if any(not decision.supported for _, decision in decisions):
                note = " ".join(coverage_warnings)
                return {"ok": False, "modeled": False, "tool": "simulate_combat",
                        "reason": "body_unverified", "note": note, "warning": note}
    except CoverageError as exc:
        return {"ok": False, "modeled": False, "tool": "simulate_combat",
                "reason": "coverage_invalid", "note": str(exc)}

    def _failure_note(note: str) -> str:
        # Failure clients render note, while warning is a success-only surface.
        # Keep the collected whole qualifiers with any exposed body choices.
        return note + " " + " ".join(coverage_warnings) if coverage_warnings else note

    try:
        from dataclasses import replace as _replace

        from engines.simulator.assembly import assemble_attacker, usable_in_phase
        from engines.simulator.contracts import Effect, Stance
        from engines.simulator.engine import simulate, simulate_matchup
        from engines.simulator.profile import load_target

        phase = options.get("phase", "shooting")
        stance = Stance(
            phase=phase, charging=bool(options.get("charge")),
            stationary=bool(options.get("stationary")),
            half_range=bool(options.get("half_range")),
            target_in_cover=bool(options.get("cover")),
            long_range=bool(options.get("long_range")),
            indirect=bool(options.get("indirect")),
            guided=bool(options.get("guided")),
            markerlight_observer=bool(options.get("markerlight_observer")),
            detachment_rounds=bool(options.get("detachment_rounds")),
            range_within_12=bool(options.get("range_within_12")),
            range_within_8=bool(options.get("range_within_8")),
            target_below_starting=bool(options.get("target_below_starting")),
            target_below_half=bool(options.get("target_below_half")),
            blessing_martial_excellence=bool(options.get("blessing_martial_excellence")),
            blessing_warp_blades=bool(options.get("blessing_warp_blades")),
            blessing_decapitating_strikes=bool(options.get("blessing_decapitating_strikes")),
            disembarked_this_turn=bool(options.get("disembarked_this_turn")),
            disembarked_from_land_raider=bool(options.get("disembarked_from_land_raider")),
            omen_instrument=bool(options.get("omen_instrument")),
            omen_momentous_brutality=bool(options.get("omen_momentous_brutality")),
            plague_rattlejoint=bool(options.get("plague_rattlejoint")),
        )

        loadout = options.get("loadout")
        loadout = [(str(w), int(c)) for w, c in loadout] if loadout else None
        asm = assemble_attacker(db_path, a["canonical_id"],
                                models=options.get("attacker_models"),
                                loadout=loadout, phase=phase)
        if asm is None:
            return {"ok": False, "modeled": True, "tool": "simulate_combat",
                    "reason": "not_found", "note": _failure_note(f"单位 {a['name_en']} 无法装载")}
        # 该阶段压根没有可开火武器 → 不是"该装配"而是"该换阶段"：要求 loadout 无解
        # （只有近战武器的单位在射击阶段填任何件数都是 0 攻击）
        if asm.no_phase_weapon:
            return {"ok": False, "modeled": True, "tool": "simulate_combat",
                    "reason": "no_weapon_for_phase", "note": _failure_note(asm.note),
                    "weapon_pool": [w.name_en for w in asm.full_pool],
                    "model_tiers": asm.tiers, "errors": asm.errors}
        if asm.ambiguous or asm.attacker is None:
            return {"ok": False, "modeled": True, "tool": "simulate_combat",
                    "reason": "loadout_required", "note": _failure_note(asm.note),
                    "weapon_pool": [w.name_en for w in asm.weapon_pool],
                    "model_tiers": asm.tiers, "errors": asm.errors}
        # 显式 loadout 与阶段不匹配（如手填纯近战武器打射击阶段）→ 序列层会滤成 0 攻击，
        # 与其发一份"成功的"全 0 报告（假成功），不如显式失败并指路（诚实降级纪律）
        if not usable_in_phase(asm.attacker.loadout, phase):
            _here = "近战" if phase == "melee" else "射击"
            _other = "射击" if phase == "melee" else "近战"
            return {
                "ok": False, "modeled": True, "tool": "simulate_combat",
                "reason": "no_weapon_for_phase",
                "note": _failure_note(f"loadout 里没有{_here}阶段能开火的武器"
                         f"（{'、'.join(w.name_en for w in asm.attacker.loadout[:6])}"
                         f" 全是{_other}武器），期望伤害必为 0。请改装配或切到{_other}阶段。"),
                "weapon_pool": [w.name_en for w in asm.weapon_pool],
                "model_tiers": asm.tiers, "errors": asm.errors}

        target = load_target(db_path, d["canonical_id"],
                             models=options.get("defender_models"))
        if target is None:
            return {"ok": False, "modeled": True, "tool": "simulate_combat",
                    "reason": "not_found", "note": _failure_note(f"守方 {d['name_en']} 无法装载")}

        # P7：攻方阵营 DSL 条目——先过选择层（分队匹配 + 战略/增强点名，PR3/PR4），
        # 再按开关注入（stance 同源 options 点亮，条件 tag 放行），注记随后挂进 report
        # （modeled⇄结果被影响 成对，评审 F5）
        from engines.simulator.dsl import (
            attacker_toggles_from_options,
            inject_attacker,
            inject_target,
            select_entries,
            target_toggles_from_options,
        )
        from engines.simulator.profile import load_unit_dsl
        dsl_entries = load_unit_dsl(db_path, a["canonical_id"])
        selected_entries, select_notes = select_entries(
            list(dsl_entries),
            detachment=options.get("detachment"),
            stratagems=tuple(options.get("stratagems") or ()),
            enhancements=tuple(options.get("enhancements") or ()))
        dsl_toggles = attacker_toggles_from_options(options)
        attacker_prof, dsl_modeled, dsl_notes = inject_attacker(
            asm.attacker, selected_entries, dsl_toggles)
        dsl_notes = select_notes + dsl_notes
        # P7-PR4：守方阵营 DSL——防守向条目（Skirmish Fighters/Stimm Injectors/
        # Counterfire 等）经 inject_target 注入 target.effects；守方自己的分队/
        # 战略/增强用 defender_* 选项点名
        defender_dsl = load_unit_dsl(db_path, d["canonical_id"])
        d_selected, d_select_notes = select_entries(
            list(defender_dsl),
            detachment=options.get("defender_detachment"),
            stratagems=tuple(options.get("defender_stratagems") or ()),
            enhancements=tuple(options.get("defender_enhancements") or ()))
        target, t_modeled, t_notes = inject_target(
            target, d_selected, target_toggles_from_options(options))
        dsl_modeled = dsl_modeled + t_modeled
        dsl_notes = dsl_notes + d_select_notes + t_notes
        # 面板/上层可见的可用开关/战略/增强清单（surface，不自动开；PR4 补 side
        # 供前端分攻/守两栏渲染与点名回传）：攻方栏=攻方阵营的攻方向条目，
        # 守方栏=守方阵营的防守向条目（异阵营对局两栏各取各的）
        dsl_available = [
            {"table": e.table, "id": e.row_id, "side": e.side,
             "name_en": e.name_en, "name_zh": e.name_zh, "status": e.status,
             "detachment": e.detachment,
             "requires_toggles": list(e.requires_toggles)}
            for e in dsl_entries if e.effects and e.side == "attacker"
        ] + [
            {"table": e.table, "id": e.row_id, "side": e.side,
             "name_en": e.name_en, "name_zh": e.name_zh, "status": e.status,
             "detachment": e.detachment,
             "requires_toggles": list(e.requires_toggles)}
            for e in defender_dsl if e.effects and e.side == "target"]

        def _annotate_dsl(rep):
            rep.modeled_effects.extend(dsl_modeled)
            rep.not_modeled.extend(dsl_notes)
            return rep
        # P5-a：守方可 opt-in 的防守开关（名字/说明/是否解析出参数）——供面板预填、不自动施加
        from engines.simulator.context import build_toggles_available
        from engines.simulator.profile import load_faction_options
        defender_toggles = [{"name": nm, "note": note, "parsed": parsed}
                            for nm, note, parsed in build_toggles_available(target)]
        # P5-c：守方阵营分队名 surface（只列名不施加，诚实披露未建模的分队/军队规则）
        faction_options = load_faction_options(db_path, d["canonical_id"])
        # 防守侧手动开关 → Effect
        def_effects = []
        if options.get("fnp"):
            def_effects.append(Effect("fnp", "fnp", (int(options["fnp"]),), (),
                                      f"feel no pain {options['fnp']}+"))
        if options.get("damage_reduction"):
            def_effects.append(Effect("damage", "damage_reduction",
                                      (int(options["damage_reduction"]),), (),
                                      "damage reduction"))
        if options.get("stealth"):    # 11版24.33：守方 Stealth → 被远程攻击选中获掩体收益
            def_effects.append(Effect("save", "cover", (), ("phase_shooting",),
                                      "stealth"))    # 仅射击；攻方 [IGNORES COVER] 可抵消
        # P5-c 手工核验通用开关（2026-07-11 按 11 版核心战略清单审计订正）：
        #   Smokescreen（1CP 核心战略）：对手射击阶段开始时选一友方 SMOKE 单位，该阶段
        #   指向它的攻击目标获掩体收益（13.08=恶化攻方 BS 1）——不额外附加十版 Stealth 式
        #   减命中（那部分成分已删）；「遮蔽后方友军」成分超出 1v1 模拟范围，不建模。
        #   Go to Ground 已不在 11 版核心战略清单中 → 开关废弃；旧调用传入时不静默
        #   忽略，经 warning 显式披露（近似替代：cover=True + 手动设守方无效保护）。
        cover_on = bool(options.get("cover"))
        if options.get("smokescreen"):
            cover_on = True
        gtg_warn = ("go_to_ground 开关已废弃（11 版核心战略无 Go to Ground），本次未生效"
                    if options.get("go_to_ground") else None)
        # loadout 与阶段不匹配已在装配后显式失败（reason=no_weapon_for_phase），此处不再
        # 有"全 0 报告 + warning"的假成功路径。自动装配（该阶段唯一武器）的件数假设须披露。
        auto_warn = f"攻方自动装配：{asm.note}" if asm.auto_assembled else None
        warn_parts: List[Optional[str]] = [a.get("warning"), d.get("warning"),
                                           gtg_warn, auto_warn]
        warn_parts.extend(coverage_warnings)
        if cover_on and not stance.target_in_cover:
            stance = _replace(stance, target_in_cover=True)
        if def_effects:
            # P7-PR4：追加而非整体替换——target.effects 里可能已有 inject_target
            # 注入的守方 DSL 效果，替换会静默吞掉（多来源同 op 由引擎取更优）
            target = _replace(target, effects=target.effects + tuple(def_effects))

        n = int(options.get("n", 8000))
        seed = int(options.get("seed", 1234))
        # 点数用 canonical_id 查（calc_points 按 units.id，name_en 查不到——评审 M#6）
        def _pts(cid):
            r = _calc_points_impl(db_path, [cid])
            return r[0].points if r and r[0].points else None
        points_a = _pts(a["canonical_id"])
        points_b = _pts(d["canonical_id"])          # 评审 M#7：B 侧点数也算，供反打性价比

        # 反打：显式 reverse 开关 或 给了 defender_loadout 才做串行幸存反打，否则单向。
        # 守方多武器且未指明 loadout → 走 defender_loadout_required 让上层要求装配。
        d_loadout = options.get("defender_loadout")
        if options.get("reverse") or d_loadout:
            rev_phase = options.get("reverse_phase", "melee")
            d_asm = assemble_attacker(
                db_path, d["canonical_id"], models=options.get("defender_models"),
                loadout=[(str(w), int(c)) for w, c in d_loadout] if d_loadout else None,
                phase=rev_phase)
            a_as_target = load_target(db_path, a["canonical_id"],
                                      models=options.get("attacker_models"))
            if d_asm is None or a_as_target is None:
                return {"ok": False, "modeled": True, "tool": "simulate_combat",
                        "reason": "not_found",
                        "note": _failure_note(f"守方 {d['name_en']} 反打装载失败")}
            # 守方在反打阶段无可开火武器 → 装配也救不了，显式失败并指路（不静默退回单向）
            if d_asm.no_phase_weapon:
                return {"ok": False, "modeled": True, "tool": "simulate_combat",
                        "reason": "defender_no_weapon_for_phase",
                        "note": _failure_note(f"守方反打：{d_asm.note}（或关掉「守方反打」只看单向）"),
                        "weapon_pool": [w.name_en for w in d_asm.full_pool],
                        "model_tiers": d_asm.tiers, "errors": d_asm.errors}
            # 守方多武器且未指明 → 显式要求装配（禁止静默退回单向：违反诚实降级纪律）
            if d_asm.ambiguous or d_asm.attacker is None:
                return {"ok": False, "modeled": True, "tool": "simulate_combat",
                        "reason": "defender_loadout_required", "note": _failure_note(d_asm.note),
                        "weapon_pool": [w.name_en for w in d_asm.weapon_pool],
                        "model_tiers": d_asm.tiers, "errors": d_asm.errors}
            # 显式守方 loadout 与反打阶段不匹配 → 同攻方，显式失败不发全 0 反打
            if not usable_in_phase(d_asm.attacker.loadout, rev_phase):
                return {
                    "ok": False, "modeled": True, "tool": "simulate_combat",
                    "reason": "defender_no_weapon_for_phase",
                    "note": _failure_note(f"守方反打：defender_loadout 里没有"
                             f"{'近战' if rev_phase == 'melee' else '射击'}阶段能开火的武器"
                             f"（{'、'.join(w.name_en for w in d_asm.attacker.loadout[:6])}），"
                             f"反打期望伤害必为 0"),
                    "weapon_pool": [w.name_en for w in d_asm.weapon_pool],
                    "model_tiers": d_asm.tiers, "errors": d_asm.errors}
            if d_asm.auto_assembled:
                warn_parts.append(f"守方反打自动装配：{d_asm.note}")
            warning = "；".join(x for x in warn_parts if x) or None
            rep = simulate_matchup(
                attacker_prof, target, d_asm.attacker, a_as_target,
                stance_forward=stance, stance_reverse=Stance(phase=rev_phase),
                n=n, seed=seed, points_a=points_a, points_b=points_b,
                a_fights_first=bool(options.get("attacker_fights_first")),
                a_fights_last=bool(options.get("attacker_fights_last")),
                b_fights_first=bool(options.get("defender_fights_first")),
                b_fights_last=bool(options.get("defender_fights_last")))
            return {"ok": True, "modeled": True, "tool": "simulate_combat",
                    "attacker": a["name_en"], "defender": d["name_en"],
                    "phase": phase, "report": _report_to_dict(_annotate_dsl(rep)),
                    "defender_toggles": defender_toggles,
                    "faction_options": faction_options,
                    "dsl_available": dsl_available,
                    "warning": warning}

        warning = "；".join(x for x in warn_parts if x) or None
        rep = simulate(attacker_prof, target, stance, n=n, seed=seed, points=points_a)
        return {"ok": True, "modeled": True, "tool": "simulate_combat",
                "attacker": a["name_en"], "defender": d["name_en"],
                "phase": phase, "report": _report_to_dict(_annotate_dsl(rep)),
                "defender_toggles": defender_toggles,
                "faction_options": faction_options,
                "dsl_available": dsl_available,
                "warning": warning}
    except Exception as exc:   # noqa: BLE001 — 显式暴露，不静默吞
        import traceback
        return {"ok": False, "modeled": True, "tool": "simulate_combat",
                "note": _failure_note(f"模拟执行异常: {exc}"), "trace": traceback.format_exc()[-800:]}


def validate_roster(roster_text: str) -> Dict[str, Any]:
    return _parsed_roster_report(roster_text, critique=False)


def critique_roster(roster_text: str) -> Dict[str, Any]:
    return _parsed_roster_report(roster_text, critique=True)


def _parsed_roster_report(roster_text, critique=False):
    from engines.roster.parse import parse_roster
    from web_api.contract import RosterIn
    from web_api import roster
    if not DB_PATH.exists():
        return _not_modeled("roster", "结构库未构建")
    parsed = parse_roster(DB_PATH, roster_text)
    if not parsed["complete"]:
        return dict(parsed, modeled=True, ok=False,
                    note="军表解析未完成，不可将已识别的部分判为完整合法军表。请修正列出的行。每行示例：5x Intercessor Squad；首行 Faction: Space Marines。")
    req = RosterIn.model_validate(parsed["roster"])
    result = roster.critique_roster(DB_PATH, req) if critique else roster.validate_roster(DB_PATH, req)
    return dict(parsed, modeled=True, ok=True, report=result.model_dump(by_alias=True))


def archive_answer(title: str, content: str) -> Dict[str, Any]:
    return _not_modeled(
        "archive_answer",
        "本迭代未接线：wiki_engine.operations.archive_op.archive_judgment 已具备实现，"
        "但会写入 wiki/faq/，超出本次安全增量约束（不改 wiki/），留待人工审后接线",
    )


# ── 工具注册表（供 agent/loop.py 的 function-calling 循环调用）──────

# Model dispatch capabilities, reviewed against llm_client._TOOL_ARG_HINTS.
# Direct Python callers retain injection helpers (db_path, resolver, etc.).
# Never derive this contract from signatures: accepting **kwargs or adding a
# test helper must not grant the model a new capability. ctx/options are public
# domain payloads consumed by their existing engines, not injection parameters.
PUBLIC_TOOL_ARGUMENTS = MappingProxyType({
    "list_faction_units": frozenset({"faction", "offset", "limit"}),
    "search_wiki": frozenset({"query"}),
    "get_entity": frozenset({"name_or_id", "include_historical"}),
    "get_keyword_definition": frozenset({"keyword"}),
    "judge_fight_order": frozenset({"ctx"}),
    "simulate_combat": frozenset({"attacker", "defender", "options"}),
    "validate_roster": frozenset({"roster_text"}),
    "critique_roster": frozenset({"roster_text"}),
    "calc_points": frozenset({"unit_list", "include_historical"}),
    "get_datasheet": frozenset({"name_or_id"}),
    "get_weapon_profile": frozenset({"name", "offset"}),
    "archive_answer": frozenset({"title", "content"}),
    "rag_search": frozenset({"query"}),
    "entity_resolver": frozenset({"name"}),
})

TOOL_SPECS: List[Dict[str, str]] = [
    {"name": "list_faction_units", "description": "阵营完整单位清单/兵牌数量：当前结构库总数、分页单位列表及官方 MFM 每页单位数；点数条目不等于已收录兵牌"},
    {"name": "search_wiki", "description": "LLM Wiki Query：先查 index.md 定位，再全文检索"},
    {"name": "get_entity", "description": "读实体页（自动实体解析）"},
    {"name": "get_keyword_definition", "description": "USR/核心概念定义"},
    {"name": "judge_fight_order", "description": "战斗顺序判定：给定冲锋/Fights First/Fights Last/Counteroffensive，判谁先打 + 依据（11版 Fight phase）"},
    {"name": "simulate_combat", "description": "蒙特卡洛对战模拟：attacker 打 defender 期望伤害/击杀/团灭率+漏斗+性价比（多模型单位需 options.loadout）"},
    {"name": "validate_roster", "description": "解析文本军表并用引擎验表；未识别行必须显式修正"},
    {"name": "critique_roster", "description": "解析文本军表、验表并模拟点评；需明确模型数和武器装配，未识别行须先修正"},
    {"name": "calc_points", "description": "精确算分"},
    {"name": "get_datasheet", "description": "权威兵牌：能力名称见 ability_index，英文原文见 abilities。"
     "黑图书馆阵营标签只供识别来源，不计为能力，也不证明适用性。另提供属性、武器及点数"},
    {"name": "get_weapon_profile", "description": "按完整中英文武器名查结构库的属性、持有单位、阵营及兵牌来源；同名异属性分别列出"},
    {"name": "archive_answer", "description": "把判定/结论存为 wiki 页（本迭代未接线）"},
    {"name": "rag_search", "description": "现有混合检索（兜底）"},
    {"name": "entity_resolver", "description": "中文名/英文名/社区俗名 → canonical id"},
]

TOOLS: Dict[str, Callable[..., Dict[str, Any]]] = {
    "list_faction_units": list_faction_units,
    "search_wiki": search_wiki,
    "get_entity": get_entity,
    "get_keyword_definition": get_keyword_definition,
    "judge_fight_order": judge_fight_order,
    "simulate_combat": simulate_combat,
    "validate_roster": validate_roster,
    "critique_roster": critique_roster,
    "calc_points": calc_points,
    "get_datasheet": get_datasheet,
    "get_weapon_profile": get_weapon_profile,
    "archive_answer": archive_answer,
    "rag_search": rag_search,
    "entity_resolver": entity_resolver,
}

assert set(TOOLS) == {spec["name"] for spec in TOOL_SPECS}
assert set(TOOLS) == set(PUBLIC_TOOL_ARGUMENTS)
