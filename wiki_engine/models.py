"""wiki_engine/models.py — 数据模型：EntityPage, WikiIndex, LogEntry, LintIssue。

所有模块共享的基础数据结构。YAML frontmatter 使用 PyYAML（safe_dump/safe_load），
保证序列化/解析往返对称，且与 Obsidian 标准 frontmatter（--- 包围）兼容。
"""
from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date, datetime
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

import yaml


# ── 常量 ──────────────────────────────────────────────────────────────

# wiki/ 下由流水线生成的特殊 .md 文件名（非实体页）。
# build_outputs.scan_wiki_pages 与 lint 的扫描侧共用本集合，保证两侧排除集一致
# ——lint 曾扫描自己生成的 lint-report.md，把报告里的 [[断链示例]] 当成新断链，
# 假阳性永久自我复现（H15）。
# ── 生成物分两类（审查 R2-M2）───────────────────────────────────────────
# 分类判据是**内容**，不是"是不是生成的"：
#   · 报告类：正文里会出现示例断链、告警明细等「看起来像链接但不是链接」的文本。
#     lint 扫它们的出链会把自己报告里的例子当成新断链，假阳性永久自我复现（H15）。
#   · 索引类：正文里的链接都是**真链接**，指向真实页面。把它们排除在出链检查之外，
#     等于让「lint 0 error」这个门禁对 wiki 近一半的链接（实测 4809 条）保持沉默。
# 两类都不参与**实体扫描**（都没有实体 frontmatter），所以 GENERATED_MD_NAMES 仍是并集。
REPORT_MD_NAMES = frozenset({"log.md", "lint-report.md",
                             # alias-conflicts.md：lint 的重名明细报告（与 lint-report.md
                             # 并列的生成物），同理不能被自己扫描
                             "alias-conflicts.md",
                             "_from_db_drift.md"})
INDEX_MD_NAMES = frozenset({"index.md", "terms.md",
                            # indexes/keywords.md：武器词条总索引，与 index.md 同类
                            # （生成物、无实体 frontmatter），但出链必须查
                            "keywords.md"})
GENERATED_MD_NAMES = REPORT_MD_NAMES | INDEX_MD_NAMES

# faction_id（Wahapedia 缩写，见 db_sources/wahapedia/Factions.csv）→ 中文阵营名。
# 覆盖 pairing.json 实际出现的 21 个 faction_id；fm.faction / wiki 目录名用它，
# 缺失时由 synthesize._infer_faction_id 按书名推断兜底。
FACTION_NAMES: Dict[str, str] = {
    "AS": "战斗修女",           # Adepta Sororitas
    "AC": "帝皇卫队",           # Adeptus Custodes
    "AdM": "机械修会",          # Adeptus Mechanicus
    "TL": "泰坦军团",           # Adeptus Titanicus
    "AE": "艾达灵族",           # Aeldari
    "GC": "基因窃取者教派",     # Genestealer Cults
    "SM": "星际战士",           # Space Marines
    "WE": "吞世者",             # World Eaters
    "CD": "混沌恶魔",           # Chaos Daemons
    "TS": "千子",               # Thousand Sons
    "DG": "死亡守卫",           # Death Guard
    "EC": "帝皇之子",           # Emperor's Children
    "QT": "混沌骑士",           # Chaos Knights
    "CSM": "混沌星际战士",      # Chaos Space Marines
    "DRU": "黑暗灵族",          # Drukhari
    "GK": "灰骑士",             # Grey Knights
    "AoI": "帝国特勤",          # Imperial Agents
    "QI": "帝国骑士",           # Imperial Knights
    "NEC": "太空死灵",          # Necrons
    "ORK": "欧克蛮人",          # Orks
    "TAU": "钛帝国",            # T'au Empire
}


# ── 数据模型 ──────────────────────────────────────────────────────────

class _ForceQuoted(str):
    """标记「这个字符串必须带引号输出」，供下面的 Dumper 识别。"""


class _FrontmatterDumper(yaml.SafeDumper):
    """只作用于 frontmatter 序列化的 Dumper——不污染全局 yaml.SafeDumper。"""


_FrontmatterDumper.add_representer(
    _ForceQuoted,
    lambda dumper, data: dumper.represent_scalar("tag:yaml.org,2002:str", str(data),
                                                 style="'"))


@dataclass
class WikiPageFrontmatter:
    """实体页 YAML frontmatter。

    对应 v2 蓝图 entity page schema（spec 行 108-135）。
    """
    id: str                          # 全局唯一 canonical ID：tau-empire/units/fire-warriors
    name_zh: Optional[str] = None    # 中文名
    name_en: Optional[str] = None    # 英文 canonical 名
    aliases: List[str] = field(default_factory=list)
    faction: str = ""
    type: str = ""                   # unit | stratagem | detachment | enhancement | core-rule
    points: Optional[Dict[str, int]] = None
    keywords: List[str] = field(default_factory=list)
    tags: List[str] = field(default_factory=list)  # Obsidian tag 面板用
    version: Optional[Dict[str, str]] = None       # {"points": "MFM v1.4", "rules": "..."}
    sources: List[Dict[str, object]] = field(default_factory=list)
    raw: List[str] = field(default_factory=list)   # data_refined 相对路径回链
    updated: str = ""                # ISO 日期
    verify_warn: bool = False        # LLM 合成时数字校验发现幻觉数字
    # ── 类型专属字段（宪法 §3.1）。三类实体页 2026-07-25 上线时加。
    # 为什么不塞进通用字段：cp/cost 是**机器真源**，下游按名取值；
    # 混进 points 或 version 会让「战略花几 CP」和「单位多少分」共用一个键名。
    detachment: str = ""             # 所属分队**容器名**（≠ 分队规则名，见 §3.1）
    cp: Optional[int] = None         # stratagem：CP 消耗
    phase: str = ""                  # stratagem：使用阶段原文
    stratagem_type: str = ""         # stratagem：官方类别（战斗战术/传奇伟业/装备…）
    cost: Optional[int] = None       # enhancement：点数（可为 0，与"没有"不同）
    detachment_id: Optional[str] = None
    lifecycle: Optional[Dict[str, object]] = None
    current_play: Optional[bool] = None

    def to_yaml_text(self) -> str:
        """序列化为 YAML frontmatter 文本（不含外围 ---）。"""
        fm_dict: Dict[str, object] = {}
        field_order = [
            "id", "name_zh", "name_en", "aliases", "faction", "type",
            "detachment", "cp", "phase", "stratagem_type", "cost",
            "points", "keywords", "tags", "version", "sources", "raw",
            "updated", "verify_warn", "detachment_id", "lifecycle", "current_play",
        ]
        for fname in field_order:
            val = getattr(self, fname, None)
            # 跳过空值（verify_warn 仅在 True 时输出，避免全量页面噪音）
            # 例外：cp/cost 的 0 是**真值**（0 CP 战略、0 分增强都存在），
            # 按"空值"跳过会让页面看起来像缺数据，而不是「就是 0」
            if fname in ("cp", "cost") and val == 0:
                fm_dict[fname] = val
                continue
            if val is None or val == "" or val == [] or val == {}:
                continue
            if fname == "verify_warn" and not val:
                continue
            fm_dict[fname] = val
        # id 强制加引号：数字型 id 不加引号会被 YAML 解析成数——实测
        # `id: 000000412` → int 266（全是合法八进制位），而 `id: 000009218006`
        # 因含 8/9 反而安全。PyYAML dump 时会替前者加引号、后者不加，于是同一份
        # wiki 里两种写法并存。统一强制加引号，既符合宪法 §3 也断掉这类隐患。
        # 只处理**纯数字** id：slug 型 id（tau-empire/units/…）没有这个隐患，
        # 一并加引号只会让 1800 页存量页面凭空产生 diff。
        _id = fm_dict.get("id")
        if isinstance(_id, str) and _id.isdigit():
            fm_dict["id"] = _ForceQuoted(_id)
        return yaml.dump(
            fm_dict,
            Dumper=_FrontmatterDumper,
            allow_unicode=True,
            sort_keys=False,
            default_flow_style=False,
        ).rstrip("\n")

    @classmethod
    def from_dict(cls, d: Dict[str, Any]) -> "WikiPageFrontmatter":
        """从 dict 反序列化（用于解析已有 .md 文件）。"""
        known = {k: v for k, v in d.items() if k in cls.__dataclass_fields__}
        if known.get("type") == "redirect":
            known.setdefault("id", "")
        # 旧格式文件的裸日期会被 YAML 解析成 date 对象 → 统一回 ISO 字符串
        if isinstance(known.get("updated"), (date, datetime)):
            known["updated"] = known["updated"].isoformat()
        return cls(**known)

    @classmethod
    def from_yaml_text(cls, text: str) -> Optional["WikiPageFrontmatter"]:
        try:
            fields = yaml.safe_load(text)
        except yaml.YAMLError:
            return None
        return cls.from_dict(fields) if isinstance(fields, dict) else None

    def generate_tags(self) -> None:
        """自动生成 Obsidian tags。

        规则：type/faction 各一条，每个 keyword 一条。
        例：["unit/tau-empire", "battleline", "infantry"]
        """
        tags: List[str] = []
        if self.type and self.faction:
            tags.append("{}/{}".format(self.type, self.faction))
        if self.faction:
            tags.append(self.faction)
        if self.type:
            tags.append(self.type)
        for kw in self.keywords:
            slug = kw.lower().replace(" ", "-").replace("'", "")
            tags.append(slug)
        self.tags = sorted(set(tags))


@dataclass
class WikiPage:
    """完整 wiki 实体页：frontmatter + Markdown body。"""
    fm: WikiPageFrontmatter
    body: str                          # Markdown 正文（不含 frontmatter 外围 ---）
    # 扫描来源的真实相对路径（"/"分隔，含 .md）。build/lint 用它作链接目标而非从 name
    # 反推——反推推不出 slug 去重的 -N 后缀，会把索引链到错页、去重页成孤儿（模块 6 F4）。
    source_rel: Optional[str] = None

    def to_markdown(self) -> str:
        """渲染为文件就绪的 .md 文本。"""
        return "---\n{0}\n---\n\n{1}".format(self.fm.to_yaml_text(), self.body)

    @classmethod
    def from_markdown(cls, text: str) -> Optional["WikiPage"]:
        """从 .md 文件解析 WikiPage。

        期望格式：
        ---
        id: tau-empire/units/...
        ...
        ---
        <body>
        """
        parts = text.split("---", 2)
        if len(parts) < 3:
            return None
        fm = WikiPageFrontmatter.from_yaml_text(parts[1])
        return cls(fm=fm, body=parts[2].strip()) if fm is not None else None


@dataclass
class WikiIndexEntry:
    """wiki/index.md 中的一行。"""
    path: str                        # wiki/ 内相对路径
    title_zh: Optional[str]
    title_en: Optional[str]
    faction: str
    type: str
    summary: str                     # 从 body 首段提取
    updated: str


@dataclass
class LogEntry:
    """wiki/log.md 追加条目。"""
    timestamp: str
    operation: str                   # ingest | lint | archive | rebuild
    description: str
    affected_pages: List[str] = field(default_factory=list)
    cascade_updates: List[str] = field(default_factory=list)

    def to_markdown_line(self) -> str:
        """渲染为 log.md 格式：| timestamp | operation | description | affected | cascade |"""
        return "| {0} | {1} | {2} | {3} | {4} |".format(
            self.timestamp,
            self.operation,
            self.description,
            ", ".join(self.affected_pages) if self.affected_pages else "-",
            ", ".join(self.cascade_updates) if self.cascade_updates else "-",
        )

    @classmethod
    def log_table_header(cls) -> str:
        return "| Timestamp | Operation | Description | Affected Pages | Cascade Updates |\n" \
               "|-----------|-----------|-------------|----------------|-----------------|"


@dataclass
class LintIssue:
    """一条 lint 发现。"""
    severity: str                    # error | warning | info
    rule: str                        # 规则名（如 "broken-links"）
    page_path: Optional[str]
    message: str
    auto_fixable: bool = False
    fix_description: Optional[str] = None

    def to_markdown(self) -> str:
        """渲染为 lint-report.md 中的一项。"""
        sev_icon = {"error": "❌", "warning": "⚠️", "info": "ℹ️"}.get(self.severity, "•")
        page_str = "`{}` — ".format(self.page_path) if self.page_path else ""
        fix_str = "（可自动修复: {}）".format(self.fix_description) if self.auto_fixable else ""
        return "- {0} **[{1}]** {2}{3}{4}".format(sev_icon, self.rule, page_str, self.message, fix_str)


@dataclass
class LintResult:
    """lint 运行结果。

    alias_conflicts：alias-conflicts 规则的**明细**（(名称, 实体 id 列表) 列表）。
    issues 里该规则只留 1 条聚合摘要 warning，明细单独渲染成 wiki/alias-conflicts.md，
    避免几百条同型重名把 warning 通道占满、淹掉真问题。
    """
    issues: List[LintIssue] = field(default_factory=list)
    auto_fixed: int = 0
    total: int = 0
    alias_conflicts: List[Tuple[str, List[str]]] = field(default_factory=list)

    def to_report(self) -> str:
        """生成 wiki/lint-report.md 全文。

        **刻意不写生成时间戳**：本文件被 git 跟踪，带时间戳会让每次 lint 都产生一个
        只有时间戳变化的假 diff（工作区变脏 → gnhf 等要求干净工作区的流程直接秒退），
        而"内容不变则字节不变"才让报告里的任何 diff 都是真信号。运行时间可从
        git 历史 / 文件 mtime 取回，不必写进正文。
        """
        lines = [
            "# Lint Report",
            "",
            "| Severity | Count |",
            "|----------|-------|",
        ]
        counts = {"error": 0, "warning": 0, "info": 0}
        for iss in self.issues:
            counts[iss.severity] = counts.get(iss.severity, 0) + 1
        for sev in ("error", "warning", "info"):
            if counts[sev] > 0:
                lines.append("| {0} | {1} |".format(sev, counts[sev]))
        lines.append("")
        lines.append("**Total issues:** {}  |  **Auto-fixed:** {}".format(self.total, self.auto_fixed))
        lines.append("")
        if self.issues:
            for iss in sorted(self.issues, key=lambda x: (0 if x.severity == "error" else 1 if x.severity == "warning" else 2)):
                lines.append(iss.to_markdown())
        else:
            lines.append("✅ 没有发现问题。")
        return "\n".join(lines) + "\n"


# ── 工具函数 ──────────────────────────────────────────────────────────

def slugify(name: str) -> str:
    """将中文/英文实体名转为文件安全的 slug。

    >>> slugify("火战士队")
    'huo-zhan-shi-dui'
    >>> slugify("Fire Warriors")
    'fire-warriors'
    """
    # 简单策略：保留字母数字和中文，其余→连字符
    result: List[str] = []
    for ch in name.strip().lower():
        if ch.isalnum() or "一" <= ch <= "鿿":
            result.append(ch)
        elif ch in " -_/":
            result.append("-")
    slug = "".join(result)
    # 压缩连续连字符
    import re
    slug = re.sub(r"-{2,}", "-", slug).strip("-")
    return slug or "unnamed"


def faction_slug(faction_id: str) -> str:
    """从 faction_id 生成目录名。"""
    return slugify(faction_id or "unknown")


def synthetic_detachment_id(container: str) -> str:
    """Return the ID for a detachment container without a canonical rule row."""
    return "container-" + slugify(container)


def entity_page_path(wiki_root: Path, fm: WikiPageFrontmatter) -> Path:
    """根据 frontmatter 推导页面的文件路径。

    规则：
      - core-rules → wiki/core-rules/<slug>.md
      - unit/stratagem/detachment/enhancement → wiki/factions/<slug>/<type>s/<name_slug>.md
    """
    if fm.type == "core-rule":
        return wiki_root / "core-rules" / "{}.md".format(slugify(fm.id))
    if fm.type in ("unit", "stratagem", "detachment", "enhancement"):
        type_dir = "{0}s".format(fm.type)  # units, stratagems, detachments, enhancements
        name = fm.name_en or fm.name_zh or fm.id
        if not fm.faction:
            # 无阵营实体 = 核心战略（指挥重投/疯狂勇气这类每支军队都能用的，实测 28 条）。
            # 归 core-rules 而不是硬塞进某个阵营目录——后者会谎称它是该阵营专属。
            return wiki_root / "core-rules" / type_dir / "{}.md".format(slugify(name))
        fs = faction_slug(fm.faction)
        return wiki_root / "factions" / fs / type_dir / "{}.md".format(slugify(name))
    # fallback
    return wiki_root / "{}.md".format(slugify(fm.id))
