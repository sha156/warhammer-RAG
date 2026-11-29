"""wiki_engine/keyword_index.py — 武器词条（USR）索引与反查。

回答三个问题，全部确定性、零 LLM：
  ① 这一版有哪些武器词条（正查）
  ② 每个词条是什么、官方第几节、中文叫什么、引擎建模到什么程度
  ③ **哪些武器带这个词条**（反查）——这是「像个真 wiki」的关键，
     兵牌页只能从武器看词条，反过来查不了。

三个数据源，各司其职：
  · `db/wh40k.sqlite` weapons.keywords_json —— 词条在武器上的真实分布（唯一的量化来源）
  · 官方中英 Core Rules PDF 第 24 章 —— 现行技能名称、官方节号与过渡说明
  · `engines/simulator/{parse,keywords}.py` —— 引擎建模状态（诚实披露，不吹）

**词条分三档**，混在一起列会骗读者：
  通用     —— 官方核心规则在册（针对/爆炸/速射…），任何单位都可能带
  过渡期   —— 官方仍在册、但正被另一词条取代：[手枪]24.27 ↔ [近距离]24.07
              （官方原文「在所有规则中都被视为同一个规则」+ 设计师注「将随本版演进被替代」）
  单位特有 —— 官方核心技能章查无此条（泡泡炮、星神之力…）

中文显示名继续来自 zh_keyword_glossary；编号配对从官方 PDF 标题确定，不从 LLM 缓存推断。
旧 parse_quickref / QuickRefEntry / quickref_entries 名称保留兼容，已不读取民间速查表。

CLI：python -m wiki_engine.keyword_index [--db …] [--wiki wiki] [--pdf …] [--zh-pdf …]
"""
from __future__ import annotations

import argparse
import json
import re
import sqlite3
from collections import defaultdict
from dataclasses import dataclass, field
from pathlib import Path
from typing import Dict, List, Optional, Set, Tuple

from wiki_engine._io import atomic_write_text
from wiki_engine.core_rules import OUT_SUBDIR as RULE_SECTIONS_DIR
from wiki_engine.models import slugify
from wiki_engine.core_rules_zh import EN_PDF, ZH_PDF
from wiki_engine.pdf_sections import PdfSection
from corpus_policy import require_active_source

# Defaults belong to this checkout, regardless of the caller's working directory.
# Explicit paths (including relative custom pairs) retain normal caller semantics.
_REPO_ROOT = Path(__file__).resolve().parents[1]
DEFAULT_PDF = _REPO_ROOT / EN_PDF
DEFAULT_ZH_PDF = _REPO_ROOT / ZH_PDF
INDEX_REL = "indexes/keywords.md"
PAYLOAD_REL = "indexes/keywords.json"   # 机器可读镜像，web 层读它（容器不挂 data/）

# 词条后缀参数：整数（MELTA 2）、命中门槛（ANTI-INFANTRY 4+）、骰子式（RAPID FIRE D6+3）。
# 归一化 = 剥掉参数取「基础词条」，参数单独留档做档位表。
#
# 末尾那个 `\+?` 不是可有可无：`RAPID FIRE D6+`、`SUSTAINED HITS D` 这类**变量档位**
# 不带它就整串留在基名里，于是「速射」会分裂成三个互不相干的词条，而索引页上看着
# 只是多了两行——没有任何报错。骰子式参数与数字式一样是档位，不是词条名的一部分。
_PARAM_SUFFIX = re.compile(r"\s+(\d+\+?|D\d*(?:\+\d+)?\+?)$", re.IGNORECASE)

# Frozen retained 11e chapter: .01/.02 explain abilities generally; .32 is the
# Scouts movement procedure, not a separate datasheet ability. These structural
# sections are omitted, while every other identity comes from the PDF heading.
_CHAPTER_SECTIONS = frozenset("24.{:02d}".format(n) for n in range(1, 39))
_STRUCTURAL_SECTIONS = frozenset({"24.01", "24.02", "24.32"})
_HYPHENS = str.maketrans({c: "-" for c in "‐‑‒–−"})


@dataclass(frozen=True)
class QuickRefEntry:
    """Official numbered ability; historical class name retained for callers."""
    name_en: str
    name_zh: str
    section: Optional[str]
    transitional: bool = False


@dataclass
class KeywordStat:
    """一个基础词条的全部统计。current_* 是现役口径（与图鉴列表一致）。"""
    base: str
    variants: Set[str] = field(default_factory=set)          # 档位变体原文
    rows: int = 0                                            # (武器行, 词条) 对
    weapons: Dict[str, Set[str]] = field(default_factory=lambda: defaultdict(set))
    current_weapons: Dict[str, Set[str]] = field(default_factory=lambda: defaultdict(set))
    units: Set[str] = field(default_factory=set)
    current_units: Set[str] = field(default_factory=set)

    @property
    def weapon_names(self) -> List[str]:
        return sorted(self.weapons)

    @property
    def current_weapon_names(self) -> List[str]:
        return sorted(self.current_weapons)


# ── Official Core Rules headings ──────────────────────────────────

def _heading_name(title: str) -> str:
    # The SUPPORT heading shares a line with a LEADER cross-reference. The
    # Chinese parser also retains the preceding app footer. Discard the prefix
    # only when a numbered cross-reference and slash actually occur in the title.
    title = re.split(r"\d{2}\.\d{2}\s*/\s*", title)[-1].strip()
    if title.startswith("[") and title.endswith("]"):
        title = title[1:-1]
    return " ".join(title.translate(_HYPHENS).split())


def _entries_from_sections(en: Dict[str, PdfSection],
                           zh: Dict[str, PdfSection]) -> Dict[str, QuickRefEntry]:
    """Pair named abilities by exact official section number, never by order."""
    en = {n: s for n, s in en.items() if n.startswith("24.")}
    zh = {n: s for n, s in zh.items() if n.startswith("24.")}
    if set(en) != set(zh):
        raise ValueError("Official ability section numbers differ: English-only {}; Chinese-only {}"
                         .format(sorted(set(en) - set(zh)), sorted(set(zh) - set(en))))
    out: Dict[str, QuickRefEntry] = {}
    for num, section in sorted(en.items()):
        if num in _STRUCTURAL_SECTIONS:
            continue
        name = _heading_name(section.title).upper()
        name_zh = _heading_name(zh[num].title)
        if not name or not name_zh or not section.body.strip() or not zh[num].body.strip():
            raise ValueError("Empty official ability heading/body: {}".format(num))
        if name in out:
            raise ValueError("Duplicate official ability: {}".format(name))
        text = " ".join((section.body + " " + " ".join(section.asides))
                        .translate(_HYPHENS).split())
        transitional = (name == "PISTOL"
                        and "[PISTOL] and [CLOSE-QUARTERS] are identical for all rules purposes." in text
                        and "superseded by [CLOSE-QUARTERS]" in text)
        out[name] = QuickRefEntry(name, name_zh, num, transitional)
    return out


def parse_quickref(pdf_path: Path = DEFAULT_PDF,
                   zh_pdf_path: Path = DEFAULT_ZH_PDF) -> Dict[str, QuickRefEntry]:
    """Read retained official English/Chinese Core Rules using the shared parser.

    The old function name is an API shim, not a quick-reference fallback.
    Missing, retired, incomplete or mismatched inputs fail before generation.
    Direct parsing avoids the path-only section cache when PDF bytes change.
    Defaults are repository-relative; explicit paths are relative to the caller.
    """
    from wiki_engine.pdf_sections import SECTION_EN, SECTION_ZH, split_sections

    for path in (pdf_path, zh_pdf_path):
        require_active_source(path)
    for path in (pdf_path, zh_pdf_path):
        if not path.exists():
            raise FileNotFoundError("Official Core Rules PDF missing: {}".format(path))
    en = split_sections(pdf_path, SECTION_EN)
    zh = split_sections(zh_pdf_path, SECTION_ZH)
    for label, sections in (("English", en), ("Chinese", zh)):
        found = {n for n in sections if n.startswith("24.")}
        if found != _CHAPTER_SECTIONS:
            raise ValueError("Official Core Rules chapter 24 incomplete/changed ({}): missing {}; extra {}"
                             .format(label, sorted(_CHAPTER_SECTIONS - found),
                                     sorted(found - _CHAPTER_SECTIONS)))
    return _entries_from_sections(en, zh)


# ── 词条归一化 ─────────────────────────────────────────────────────

def normalize_keyword(token: str) -> Tuple[str, Optional[str]]:
    """'RAPID FIRE 2' → ('RAPID FIRE', '2')；'BLAST' → ('BLAST', None)。

    不归一化的后果实测过：keywords_json 里一格常是「heavy, devastating wounds」逗号串，
    加上档位变体，裸取会得到 518 个假 distinct（真值 49）。
    """
    t = " ".join(str(token).split()).upper()
    m = _PARAM_SUFFIX.search(t)
    if m:
        return t[:m.start()].strip(), m.group(1)
    return t, None


def _engine_name(base: str) -> str:
    """基础词条 → 引擎内部名（engines/simulator/parse.py 的口径）。"""
    if base.startswith(("LETHAL HITS:", "DEVASTATING WOUNDS:")):
        base = base.split(":", 1)[0]
    if base.startswith("ANTI-"):
        return "anti"                              # 引擎按 anti 一族统一建模
    return base.lower().replace("-", "_").replace(" ", "_").replace("'", "")


def keyword_family(base: str) -> str:
    """Keep conditional identities distinct, but link to their shared core rule."""
    # Core Rules 24.01 permits keyword suffixes on ANY weapon ability, including
    # SUSTAINED HITS 1: INFANTRY/BEASTS. Do not invent a list of allowed targets.
    base = normalize_keyword(base.split(":", 1)[0].strip())[0]
    if base.startswith("ANTI-"):
        return "ANTI"
    return base


def engine_status(base: str) -> str:
    """引擎建模状态：数值建模 / 仅标注 / 未纳入。诚实披露，不把标注型说成建模。"""
    from engines.simulator.keywords import _ANNOTATE
    from engines.simulator.parse import KNOWN_FLAG, KNOWN_PARAM

    name = _engine_name(base)
    if name in _ANNOTATE:
        return "仅标注"
    if name in KNOWN_FLAG or name in KNOWN_PARAM:
        return "数值建模"
    return "未纳入"


# ── 统计（真实分布的唯一来源）──────────────────────────────────────

def _current_unit_ids(conn: sqlite3.Connection) -> Set[str]:
    """Use the same authoritative membership as the codex and roster data layer."""
    from db_compile.active_units import active_unit_ids
    return active_unit_ids(conn)


def collect(db_path: Path) -> Tuple[Dict[str, KeywordStat], Dict[str, int]]:
    """扫全库武器 → {基础词条: KeywordStat}，外加一份对账数字。"""
    conn = sqlite3.connect(str(db_path))
    conn.row_factory = sqlite3.Row
    try:
        current = _current_unit_ids(conn)
        stats: Dict[str, KeywordStat] = {}
        tally = {"weapon_rows": 0, "pairs": 0, "orphan_rows": 0, "bad_json_rows": 0}
        rows = conn.execute(
            "SELECT w.name_en, w.name_zh, w.keywords_json, w.unit_id, "
            "       u.id AS uid, u.name_zh AS unit_zh, u.name_en AS unit_en "
            "FROM weapons w LEFT JOIN units u ON u.id = w.unit_id").fetchall()
        for r in rows:
            tally["weapon_rows"] += 1
            if r["uid"] is None:
                # units 表查无此单位的武器行：不静默计入统计（会让反查列出无主武器）
                tally["orphan_rows"] += 1
                continue
            try:
                items = json.loads(r["keywords_json"] or "[]") or []
            except (json.JSONDecodeError, TypeError):
                # 与上面 orphan_rows 同标准：跳过就得记账（审查 R2-L1）。
                # 没有这个桶时，一批 keywords_json 写坏会让反查悄悄少掉一片武器，
                # 而 tally 里所有数字看着都正常。当前库内 0 例。
                tally["bad_json_rows"] += 1
                continue
            wname = r["name_zh"] or r["name_en"] or ""
            uname = r["unit_zh"] or r["unit_en"] or r["uid"]
            for item in items:
                for part in str(item).split(","):
                    if not part.strip():
                        continue
                    base, param = normalize_keyword(part)
                    st = stats.setdefault(base, KeywordStat(base=base))
                    st.rows += 1
                    tally["pairs"] += 1
                    st.variants.add(base if param is None else "{} {}".format(base, param))
                    st.weapons[wname].add(uname)
                    st.units.add(r["uid"])
                    if r["uid"] in current:
                        st.current_weapons[wname].add(uname)
                        st.current_units.add(r["uid"])
        return stats, tally
    finally:
        conn.close()


def load_glossary(db_path: Path) -> Dict[str, str]:
    conn = sqlite3.connect(str(db_path))
    try:
        return {en: zh for en, zh in conn.execute(
            "SELECT term_en, term_zh FROM zh_keyword_glossary")}
    except sqlite3.OperationalError:
        return {}
    finally:
        conn.close()


def _zh_base(base: str, variants: Set[str], gloss: Dict[str, str]) -> str:
    """基础词条的中文名：先查对照表本体，再从档位变体上剥掉尾部参数。

    对照表存的是「速射1/速射2」这种带档位的形态，基础词条「RAPID FIRE」本身常查不到。
    """
    if base in gloss:
        return gloss[base]
    for v in sorted(variants):
        zh = gloss.get(v)
        if zh:
            stripped = re.sub(r"[\dD\+]+$", "", zh).strip()
            if stripped:
                return stripped
    return ""


def _rule_page(base: str, wiki_root: Path, zh: str = "") -> Optional[str]:
    """基础词条 → 已存在的 core-rules 页相对路径；不存在返回 None（**绝不预埋红链**）。

    同名 slug 只是快捷路径。真正的判据是 crosslinks 的别名表——页名与词条名常常不一致：
    [PSYCHIC] 的页叫 `psychic-attacks`、[CLOSE-QUARTERS] 的页仍叫 `pistol`（11 版 24.07
    等效替换，但改页名等于改全部入链，见宪法 §6）。只按 slug 找会把这些判成「没有规则页」。
    最后**必须验证文件真实存在**：别名表是手维护的，指向已删页时不能吐出红链。
    """
    from wiki_engine.crosslinks import _resolve_known_alias

    candidates: List[str] = ["core-rules/{}.md".format(slugify(base))]
    for label in (base, zh, keyword_family(base)):
        if label:
            got = _resolve_known_alias(label)
            if got:
                candidates.append(got)
    for rel in candidates:
        if (wiki_root / rel).exists():
            return rel
    return None


# ── 渲染 ───────────────────────────────────────────────────────────

SectionTargets = Dict[str, Tuple[str, str]]


def _section_targets(wiki_root: Path, quickref: Dict[str, QuickRefEntry]) -> SectionTargets:
    """Map numbered entries to verified chapter slugs and Markdown heading fragments."""
    from web_api.core_rules_browse import chapter_detail
    from web_api.wiki_browse import NotFound, WikiUnavailable

    numbers = {entry.section for entry in quickref.values() if entry.section}
    targets: SectionTargets = {}
    sections_dir = wiki_root / RULE_SECTIONS_DIR
    for chapter_number in sorted({number.split(".")[0] for number in numbers}):
        for path in sorted(sections_dir.glob(chapter_number + "-*.md")):
            try:
                chapter = chapter_detail(path.stem, sections_dir=sections_dir)
            except (NotFound, WikiUnavailable, UnicodeError):
                continue
            for section in chapter.sections:
                if section.number is not None and section.number in numbers:
                    # GitHub's heading IDs preserve Chinese letters and drop punctuation.
                    anchor = re.sub(r"[^\w -]", "", section.title.lower()).replace(" ", "-")
                    targets.setdefault(section.number, (chapter.slug, anchor))
    return targets


def classify(base: str, quickref: Dict[str, QuickRefEntry]) -> str:
    """通用 / 过渡期 / 单位特有。"""
    key = keyword_family(base)
    if key in quickref and quickref[key].transitional:
        return "transitional"
    return "universal" if key in quickref else "unit-specific"


_GROUP_TITLES = [
    ("universal", "通用武器词条", "11 版 GW 官方核心规则第 24 章在册，任何单位都可能带。"),
    ("transitional", "过渡期词条",
     "官方 11 版核心规则里**仍然在册**，但正被另一个词条取代：**[手枪]（24.27）↔ "
     "[近距离]（24.07）**。官方原文「[手枪]和[近距离]在所有规则中都被视为同一个规则」，"
     "设计师注明「[手枪]是一个预先存在的技能，它将随着这次版本的发展被[近距离]替代」。"
     "所以读到 PISTOL 时按[近距离]理解即可，但它**不是**已经作废的十版残留。"),
    ("unit-specific", "单位特有词条",
     "官方核心技能章查无此条；其专属规则须查对应数据卡。"),
]


def render_index(stats: Dict[str, KeywordStat], quickref: Dict[str, QuickRefEntry],
                 gloss: Dict[str, str], wiki_root: Path, *,
                 targets: Optional[SectionTargets] = None) -> str:
    if targets is None:
        targets = _section_targets(wiki_root, quickref)
    L: List[str] = [
        "# 武器词条（USR）索引",
        "",
        "全库武器身上出现过的每一个词条：中文名、11 版官方节号、带它的武器有多少、"
        "规则页在哪、引擎建模到什么程度，以及**反查**——哪些武器带它。",
        "",
        "> 本页是生成物（`python -m wiki_engine.keyword_index`），禁止手改。",
        "> 数量口径：**现役**＝匹配到完整官方 MFM 快照（与图鉴列表一致；旧库沿用兼容口径）；"
        "括号内为含传承/福基世界条目的全库数。",
        "> 「引擎」列说的是 `engines/simulator` 有没有把它算进伤害期望："
        "**数值建模**＝真的改数值；**仅标注**＝识别到但不改数值（会在模拟报告里披露）；"
        "**未纳入**＝引擎不认识它。",
        "",
    ]

    by_group: Dict[str, List[KeywordStat]] = defaultdict(list)
    for st in stats.values():
        by_group[classify(st.base, quickref)].append(st)

    # ── 总览表 ──
    for gid, title, blurb in _GROUP_TITLES:
        group = sorted(by_group.get(gid, []), key=lambda s: (-len(s.current_weapons), s.base))
        if not group:
            continue
        L += ["## {}（{} 条）".format(title, len(group)), "", blurb, "",
              "| 词条 | 英文 | 节号 | 档位 | 现役武器 | 现役单位 | 引擎 |",
              "|---|---|---|---|---|---|---|"]
        for st in group:
            qr = quickref.get(keyword_family(st.base))
            zh = _zh_base(st.base, st.variants, gloss) or st.base
            section = qr.section if qr and qr.section else "—"
            if section in targets:
                slug, anchor = targets[section]
                section = "[{}](../{}/{}.md#{})".format(section, RULE_SECTIONS_DIR, slug, anchor)
            params = sorted({v[len(st.base):].strip() for v in st.variants
                             if v != st.base and v.startswith(st.base)})
            page = _rule_page(st.base, wiki_root, zh)
            # 词条名本身就是通往规则页的链接（有页才链，无页留纯文本，绝不预埋红链）
            label = "[[{}\\|{}]]".format(page, zh) if page else zh
            L.append("| {} | {} | {} | {} | {}（{}） | {}（{}） | {} |".format(
                label, st.base, section, "/".join(params) if params else "—",
                len(st.current_weapons), len(st.weapons),
                len(st.current_units), len(st.units),
                engine_status(st.base)))
        L.append("")

    # ── 反查 ──
    L += ["## 反查：哪些武器带这个词条", "",
          "只列**现役**单位的武器，按「武器名 —— 携带单位」聚合去重；"
          "同名武器出现在多个单位时只列一行并给出单位数。", ""]
    for gid, title, _blurb in _GROUP_TITLES:
        for st in sorted(by_group.get(gid, []), key=lambda s: (-len(s.current_weapons), s.base)):
            zh = _zh_base(st.base, st.variants, gloss)
            head = "{}（{}）".format(zh, st.base) if zh else st.base
            names = st.current_weapon_names
            L += ["### {}".format(head), ""]
            if not names:
                L += ["现役单位中无武器带此词条（全库 {} 件武器带它，均未匹配到现行 MFM）。"
                      .format(len(st.weapons)), ""]
                continue
            L.append("共 {} 件现役武器（全库 {} 件）。".format(len(names), len(st.weapons)))
            L.append("")
            for wname in names:
                units = sorted(st.current_weapons[wname])
                if len(units) == 1:
                    L.append("- {} —— {}".format(wname, units[0]))
                else:
                    L.append("- {} —— {} 等 {} 个单位".format(
                        wname, units[0], len(units)))
            L.append("")
    return "\n".join(L) + "\n"


def build_payload(stats: Dict[str, KeywordStat], quickref: Dict[str, QuickRefEntry],
                  gloss: Dict[str, str], wiki_root: Path, *,
                  targets: Optional[SectionTargets] = None) -> Dict[str, object]:
    """机器可读载荷（indexes/keywords.json）——web 层的唯一数据源。

    为什么不让 API 直接跑 collect()+parse_quickref()：容器只挂了 `wiki/`、`db/`、`opt/`、
    `local_vector_store/`，**没有挂 `data/`**（docker-compose.yml），线上读不到官方 PDF。
    离线算好落进 wiki/ 是唯一能同时满足「分类依据来自真源」和「线上读得到」的做法。
    """
    if targets is None:
        targets = _section_targets(wiki_root, quickref)
    items: List[Dict[str, object]] = []
    for base in sorted(stats):
        st = stats[base]
        qr = quickref.get(keyword_family(base))
        zh = _zh_base(base, st.variants, gloss)
        section = qr.section if qr else None
        target = targets.get(section) if section else None
        items.append({
            "slug": slugify(base),
            "base": base,
            "nameZh": zh,
            "group": classify(base, quickref),
            "section": section,
            "ruleSection": section if target else None,
            "ruleSlug": target[0] if target else None,
            # Reserved legacy contract field: do not publish retired secondary
            # translations (the frontend labels this field as a quickref alias).
            "quickrefZh": None,
            "params": sorted({v[len(base):].strip() for v in st.variants
                              if v != base and v.startswith(base)}),
            "engine": engine_status(base),
            "rulePage": _rule_page(base, wiki_root, zh),
            "currentWeapons": len(st.current_weapons),
            "totalWeapons": len(st.weapons),
            "currentUnits": len(st.current_units),
            "totalUnits": len(st.units),
            "weapons": [{"name": w, "units": sorted(st.current_weapons[w])}
                        for w in st.current_weapon_names],
        })
    return {"generatedBy": "wiki_engine.keyword_index", "items": items}


def generate(db_path: Path, wiki_root: Path,
             pdf_path: Path = DEFAULT_PDF,
             out_root: Optional[Path] = None, *,
             zh_pdf_path: Path = DEFAULT_ZH_PDF) -> Dict[str, object]:
    """生成武器词条索引。

    `wiki_root` 只用于**读**（`_rule_page` 判页是否真实存在），`out_root` 决定**写**去哪。
    默认两者相同＝正常生成。测试要跑真库真页的端到端，但不能顺手改仓库产物
    （产物一脏，下一轮 gnhf 就以 "Working tree is not clean" 秒退），所以给它一个
    只改写出目标、不改读取真源的出口。
    Custom bilingual inputs can supply `zh_pdf_path` without changing the existing
    positional `out_root` contract. Both sources are validated before any writes.
    """
    out_root = wiki_root if out_root is None else out_root
    quickref = parse_quickref(pdf_path, zh_pdf_path)
    stats, tally = collect(db_path)
    gloss = load_glossary(db_path)
    targets = _section_targets(wiki_root, quickref)
    text = render_index(stats, quickref, gloss, wiki_root, targets=targets)
    target = out_root / INDEX_REL
    target.parent.mkdir(parents=True, exist_ok=True)
    atomic_write_text(target, text)
    payload = build_payload(stats, quickref, gloss, wiki_root, targets=targets)
    # newline="\n"：机器读的产物强制 LF。Windows 本机与 Linux CI/容器都会重跑生成器，
    # 行尾随平台漂移会让同样的数据每次产生 19687 行的整文件 diff。
    # 人读的 .md 不加这个参数——wiki 下 1800+ 页既有产物都是 CRLF，统一才不制造假 diff。
    atomic_write_text(out_root / PAYLOAD_REL,
                      json.dumps(payload, ensure_ascii=False, indent=1) + "\n",
                      newline="\n")

    groups: Dict[str, int] = defaultdict(int)
    for st in stats.values():
        groups[classify(st.base, quickref)] += 1
    no_zh = sorted(st.base for st in stats.values()
                   if not _zh_base(st.base, st.variants, gloss))
    numbered = [qr.section for st in stats.values()
                if (qr := quickref.get(keyword_family(st.base))) and qr.section]
    section_links = sum(number in targets for number in numbered)
    return {
        "path": str(target), "payload": str(out_root / PAYLOAD_REL),
        "section_links": section_links, "missing_section_links": len(numbered) - section_links,
        "keywords": len(stats), "quickref_entries": len(quickref),
        "core_rules_entries": len(quickref),
        "groups": dict(groups), "pairs": tally["pairs"],
        "weapon_rows": tally["weapon_rows"], "orphan_rows": tally["orphan_rows"],
        "distinct_weapon_names": sum(len(s.weapons) for s in stats.values()),
        "current_weapon_names": sum(len(s.current_weapons) for s in stats.values()),
        "missing_zh": no_zh,
    }


def main() -> None:
    ap = argparse.ArgumentParser(prog="wiki_engine.keyword_index")
    ap.add_argument("--db", default="db/wh40k.sqlite")
    ap.add_argument("--wiki", default="wiki")
    ap.add_argument("--pdf", default=str(DEFAULT_PDF), help="Official English Core Rules PDF")
    ap.add_argument("--zh-pdf", default=str(DEFAULT_ZH_PDF),
                    help="Official Chinese Core Rules companion PDF")
    args = ap.parse_args()
    rep = generate(Path(args.db), Path(args.wiki), Path(args.pdf),
                   zh_pdf_path=Path(args.zh_pdf))
    print("官方核心技能条目 {}；基础词条 {}（通用 {} / 过渡期 {} / 单位特有 {}）".format(
        rep["core_rules_entries"], rep["keywords"],
        rep["groups"].get("universal", 0), rep["groups"].get("transitional", 0),
        rep["groups"].get("unit-specific", 0)))
    print("核心规则节号：{} 条已链接，{} 条未找到章节".format(
        rep["section_links"], rep["missing_section_links"]))
    print("(武器行, 词条) 对 {}；去重 (词条, 武器名) 对 {}（现役 {}）".format(
        rep["pairs"], rep["distinct_weapon_names"], rep["current_weapon_names"]))
    if rep["orphan_rows"]:
        print("⚠️ {} 条武器行的 unit_id 在 units 表里查无此单位，已排除出统计".format(
            rep["orphan_rows"]))
    if rep["missing_zh"]:
        print("⚠️ {} 个词条无中文名（索引里显示英文）：{}".format(
            len(rep["missing_zh"]), "、".join(rep["missing_zh"])))
    print("写入 {}".format(rep["path"]))


if __name__ == "__main__":
    main()
