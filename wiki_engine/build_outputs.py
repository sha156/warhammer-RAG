"""wiki_engine/build_outputs.py — 产出 index.md, 阵营索引, log.md（wiki 编译器步骤⑤）。

纯代码实现，扫描 wiki/ 目录，按 frontmatter 字段生成全局索引和阵营索引。
"""
from __future__ import annotations

import re
from collections import defaultdict
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional

from wiki_engine._io import atomic_write_text
from wiki_engine.lifecycle import current_page
from wiki_engine.models import (
    GENERATED_MD_NAMES,
    LogEntry,
    WikiIndexEntry,
    WikiPage,
    faction_slug,
)


def scan_wiki_pages(wiki_root: Path) -> List[WikiPage]:
    """遍历 wiki/ 下所有 .md 文件，解析 frontmatter + body。

    跳过流水线生成的特殊文件（排除集与 lint 共用，见 models.GENERATED_MD_NAMES）。
    """
    pages: List[WikiPage] = []
    for md_file in sorted(wiki_root.rglob("*.md")):
        if md_file.name in GENERATED_MD_NAMES:
            continue
        try:
            text = md_file.read_text(encoding="utf-8")
        except (OSError, UnicodeDecodeError):
            continue
        parsed = WikiPage.from_markdown(text)
        if parsed is None or parsed.fm.type == "redirect":
            continue
        # 填充路径信息：记真实相对路径（含 slug 去重 -N 后缀），供链接目标使用
        rel = str(md_file.relative_to(wiki_root)).replace("\\", "/")
        parsed.fm.id = parsed.fm.id or rel.replace(".md", "")
        parsed.source_rel = rel
        pages.append(parsed)
    return pages


def _extract_summary(body: str, max_chars: int = 80) -> str:
    """从 body 首段提取摘要（跳过表格和标题行）。

    先把 [[path|显示]] 剥成纯显示文本再截断——摘要进 index.md 的表格单元格，未剥的
    wikilink 竖线会被表格解析器当列分隔符断列，截断还可能把 wikilink 拦腰截断
    （模块 6 F7）。
    """
    from wiki_engine.crosslinks import strip_wikilinks
    lines = strip_wikilinks(body).strip().split("\n")
    summary_parts = []
    for line in lines:
        line = line.strip()
        if not line or line.startswith("#") or line.startswith("|") or line.startswith("-"):
            if summary_parts:
                break
            continue
        summary_parts.append(line)
        if len(" ".join(summary_parts)) >= max_chars:
            break
    text = " ".join(summary_parts)[:max_chars]
    return text.strip() + ("..." if len(summary_parts) > 0 and len(" ".join(summary_parts)) > max_chars else "")


def build_global_index(pages: List[WikiPage], wiki_root: Path) -> str:
    """生成 wiki/index.md 全文。

    按 faction → type 分组，生成 Markdown 表格。

    **不写生成时间戳**：索引是已提交的生成物，内嵌墙钟时间会让「内容一个字节没变」
    的重跑也产生假 diff（跑一次 build 就脏 26 个文件），真正的变更被噪声淹没，
    且 gnhf 无人值守跑会因工作区不干净秒退。同型缺陷 2026-07-27 已在 `lint-report.md`
    上修过一次（见 CLAUDE.md「lint warning 通道」条），这里是当时漏掉的另一半。
    页面各自的 `updated` 字段来自数据源，才是有意义的时间信息。
    """
    lines = [
        "# WH40K Wiki Index",
        "",
        "## 目录",
        "",
    ]

    # 按 faction 分组
    by_faction: Dict[str, List[WikiPage]] = defaultdict(list)
    for page in pages:
        faction = page.fm.faction or "未分类"
        by_faction[faction].append(page)

    for faction_name in sorted(by_faction.keys()):
        fpages = by_faction[faction_name]
        fs = faction_slug(faction_name)
        lines.append("### {}".format(faction_name or "未分类"))
        lines.append("")
        lines.append("| 类型 | 名称 | 摘要 | Updated |")
        lines.append("|------|------|------|---------|")

        for page in sorted(fpages, key=lambda p: (p.fm.type, p.fm.name_zh or p.fm.name_en or "")):
            rel_path = str(entity_page_path_for_display(wiki_root, page))
            name = page.fm.name_zh or page.fm.name_en or page.fm.id
            link = "[{}]({})".format(name, rel_path)
            summary = _extract_summary(page.body)
            updated = page.fm.updated or "-"
            lines.append("| {} | {} | {} | {} |".format(
                page.fm.type or "-", link, summary, updated))
        lines.append("")

    lines.append("---")
    lines.append("")
    lines.append("## 统计")
    lines.append("")
    lines.append("- **总实体数**: {}".format(len(pages)))
    type_counts = defaultdict(int)
    for page in pages:
        type_counts[page.fm.type] += 1
    for t, c in sorted(type_counts.items()):
        lines.append("- **{}**: {}".format(t or "未知类型", c))
    lines.append("")

    return "\n".join(lines) + "\n"


def entity_page_path_for_display(wiki_root: Path, page: WikiPage) -> str:
    """生成用于 index.md 中的显示路径（相对于 wiki/）。

    优先用扫描到的真实相对路径（含 slug 去重 -N 后缀）；仅在缺失时（非扫描来源的
    合成 WikiPage）才从 frontmatter 反推——反推无 -N 概念会链到错页（模块 6 F4）。
    """
    if page.source_rel:
        return page.source_rel
    from wiki_engine.models import entity_page_path as _entity_page_path
    p = _entity_page_path(wiki_root, page.fm)
    return str(p.relative_to(wiki_root)).replace("\\", "/")


def build_faction_index(
    pages: List[WikiPage],
    faction: str,
    wiki_root: Path,
) -> Optional[str]:
    """生成 factions/<slug>/index.md 全文。

    返回 None 如果该阵营没有页面。

    与 `build_global_index` 同理**不写生成时间戳**（假 diff，原因见那边的 docstring）。
    """
    fpages = [p for p in pages if p.fm.faction == faction]
    if not fpages:
        return None

    fs = faction_slug(faction)
    # 从中英文名挑一个显示
    display_name = faction
    for p in fpages:
        if p.fm.name_zh:
            # 阵营名来自 faction 字段本身
            pass

    lines = [
        "# {}".format(display_name),
        "",
    ]

    type_order = ["detachment", "unit", "stratagem", "enhancement"]
    by_type: Dict[str, List[WikiPage]] = defaultdict(list)
    for page in fpages:
        by_type[page.fm.type].append(page)

    for etype in type_order:
        if etype not in by_type:
            continue
        epages = by_type[etype]
        type_label = {"unit": "单位", "stratagem": "策略技能",
                      "detachment": "分队", "enhancement": "强化"}.get(etype, etype)
        lines.append("## {}".format(type_label))
        lines.append("")
        for page in sorted(epages, key=lambda p: p.fm.name_zh or p.fm.name_en or ""):
            name = page.fm.name_zh or page.fm.name_en or page.fm.id
            rel_path = entity_page_path_for_display(wiki_root, page)
            link = "[[{}|{}]]".format(rel_path.replace(".md", ""), name)
            summary = _extract_summary(page.body, 60)
            lines.append("- {}{}".format(link, " — " + summary if summary else ""))
        lines.append("")

    return "\n".join(lines) + "\n"


# ── Log 管理 ──────────────────────────────────────────────────────────

_LOG_HEADER = """# Operations Log

> 追加式操作日志。每次 Ingest/Lint/Archive/Rebuild 操作追加一行。
> 格式自动生成，勿手动编辑。

"""


def build_log_entry(
    operation: str,
    description: str,
    affected_pages: Optional[List[str]] = None,
    cascade_updates: Optional[List[str]] = None,
) -> LogEntry:
    """创建一条日志条目。"""
    return LogEntry(
        timestamp=datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M UTC"),
        operation=operation,
        description=description,
        affected_pages=affected_pages or [],
        cascade_updates=cascade_updates or [],
    )


def write_log(log_path: Path, entry: LogEntry) -> None:
    """追加式写入 log.md。不存在则创建含表头的文件。"""
    log_path.parent.mkdir(parents=True, exist_ok=True)
    if not log_path.exists():
        log_path.write_text(_LOG_HEADER + LogEntry.log_table_header() + "\n",
                            encoding="utf-8")
    with log_path.open("a", encoding="utf-8") as f:
        f.write(entry.to_markdown_line() + "\n")


def build_all_outputs(
    wiki_root: Path,
    log_entries: Optional[List[LogEntry]] = None,
    *,
    policy=None,
) -> Dict[str, Any]:
    """全量构建输出：index.md + 各阵营 index.md + log.md 追加。

    返回 {index: str, faction_indexes: int, log_entries: int}。
    """
    pages = scan_wiki_pages(wiki_root)
    if not pages:
        print("wiki/ 下没有找到实体页，跳过构建。")
        return {"index": "", "faction_indexes": 0, "log_entries": 0}
    all_pages = pages
    pages = [page for page in pages if current_page(page.fm, policy)]

    # 全局索引（原子写：避免中途崩溃留半截索引）
    index_md = build_global_index(pages, wiki_root)
    index_path = wiki_root / "index.md"
    atomic_write_text(index_path, index_md)
    print("index.md: {} 个实体".format(len(pages)))

    # 阵营索引
    factions_seen: set = set()
    for page in all_pages:
        if page.fm.faction:
            factions_seen.add(page.fm.faction)

    faction_count = 0
    for faction in sorted(factions_seen):
        faction_index = build_faction_index(pages, faction, wiki_root)
        fs = faction_slug(faction)
        fi_path = wiki_root / "factions" / fs / "index.md"
        atomic_write_text(fi_path, faction_index or f"# {faction}\n")
        faction_count += 1
        print("  factions/{}/index.md: {} 个实体".format(fs,
              len([p for p in pages if p.fm.faction == faction])))

    # log
    log_count = 0
    if log_entries:
        log_path = wiki_root / "log.md"
        for entry in log_entries:
            write_log(log_path, entry)
            log_count += 1
        print("log.md: {} 条新记录".format(log_count))

    return {"index": str(index_path), "faction_indexes": faction_count,
            "log_entries": log_count}
