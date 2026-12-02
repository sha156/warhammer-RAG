"""CLI：python -m wiki_engine <synthesize|crosslinks|build|lint|pipeline|ingest|query>

LLM Wiki 编译器 + 四操作的主入口。
"""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

from wiki_engine.synthesize import create_client, synthesize_all
from wiki_engine.crosslinks import inject_all
from wiki_engine.build_outputs import build_all_outputs, build_log_entry, write_log
from wiki_engine.lint import (
    generate_alias_conflicts_report,
    generate_lint_report,
    run_lint,
)


def main() -> None:
    ap = argparse.ArgumentParser(prog="wiki_engine")
    sub = ap.add_subparsers(dest="cmd", required=True)

    # ── synthesize ──
    sp = sub.add_parser("synthesize", help="合成实体页（流水线③）")
    sp.add_argument("--pairing", default="wiki_build/pairing.json",
                    help="配对文件路径")
    sp.add_argument("--refined", default="data_refined",
                    help="data_refined 目录")
    sp.add_argument("--wiki", default="wiki", help="wiki 输出目录")
    sp.add_argument("--cache-dir", default="wiki_build/synth_cache",
                    help="合成缓存目录")
    sp.add_argument("--faction", help="只编译指定阵营（pilot 模式）")
    sp.add_argument("--workers", type=int, default=1,
                    help="并发数（LLM API 限流时用 1）")

    # ── crosslinks ──
    sp = sub.add_parser("crosslinks", help="注入 [[wikilinks]]（流水线④）")
    sp.add_argument("--units-only", action="store_true", help="Only refresh unit pages")
    sp.add_argument("--wiki", default="wiki", help="wiki 目录")
    sp.add_argument("--terms", default="wiki/terms.json",
                    help="术语表路径（用于扩充别名匹配）")
    sp.add_argument("--db", default="db/wh40k.sqlite")

    # ── build ──
    sp = sub.add_parser("build", help="构建 index.md 和阵营索引（流水线⑤）")
    sp.add_argument("--wiki", default="wiki", help="wiki 目录")
    sp.add_argument("--db", default="db/wh40k.sqlite")

    # ── entities ──
    sp = sub.add_parser("entities",
                        help="从结构库生成 分队/战略/增强 三类实体页")
    sp.add_argument("--wiki", default="wiki", help="wiki 目录")
    sp.add_argument("--db", default="db/wh40k.sqlite", help="官方结构库")

    # ── core-rules ──
    sp = sub.add_parser("core-rules",
                        help="从 data_refined 生成 11 版核心规则章节页")
    sp.add_argument("--wiki", default="wiki", help="wiki 目录")
    sp.add_argument("--refined",
                    default="data_refined/Core Rules - New 40K Core Rules",
                    help="官方英文核心规则的 refine 产物目录")

    # Narrow retained-snapshot reconciliation, outside chapter generation.
    sp = sub.add_parser("curated-rules",
                        help="Reconcile Cleave, Dark Pacts and Oath against reviewed retained sources")
    sp.add_argument("--wiki", default="wiki", help="wiki 输出目录")

    # ── changelog ──
    sp = sub.add_parser("changelog",
                        help="从官方阵营包的「规则更新」章节生成规则变更清单")
    sp.add_argument("--wiki", default="wiki", help="wiki 目录")
    sp.add_argument("--zh-dir", default="data/官方中文",
                    help="GW 官方简体中文 PDF 目录")

    # ── keywords ──
    from wiki_engine.keyword_index import DEFAULT_PDF, DEFAULT_ZH_PDF

    sp = sub.add_parser("keywords", help="生成武器词条（USR）索引 indexes/keywords.md")
    sp.add_argument("--wiki", default="wiki", help="wiki 目录")
    sp.add_argument("--db", default="db/wh40k.sqlite", help="官方结构库")
    sp.add_argument("--pdf", default=str(DEFAULT_PDF),
                    help="Official English Core Rules PDF")
    sp.add_argument("--zh-pdf", default=str(DEFAULT_ZH_PDF),
                    help="Official Chinese Core Rules companion PDF")

    # ── lint ──
    sp = sub.add_parser("lint", help="一致性检查（流水线⑥）")
    sp.add_argument("--wiki", default="wiki", help="wiki 目录")
    sp.add_argument("--refined", default="data_refined",
                    help="data_refined 目录（用于 raw 回链检查）")
    sp.add_argument("--no-fix", action="store_true",
                    help="不自动修复")
    sp.add_argument("--no-report", action="store_true",
                    help="不生成 lint-report.md")

    # ── pipeline ──
    sp = sub.add_parser("pipeline", help="运行完整流水线 ③→⑥")
    sp.add_argument("--pairing", default="wiki_build/pairing.json")
    sp.add_argument("--refined", default="data_refined")
    sp.add_argument("--wiki", default="wiki")
    sp.add_argument("--cache-dir", default="wiki_build/synth_cache")
    sp.add_argument("--faction", help="只处理指定阵营（pilot 模式）")
    sp.add_argument("--workers", type=int, default=1)
    sp.add_argument("--no-llm", action="store_true",
                    help="仅从缓存加载，不调用 LLM")

    # ── ingest ──
    sp = sub.add_parser("ingest", help="Ingest 操作：新源料进 wiki")
    sp.add_argument("sources", nargs="+", help="新 data_refined 目录或文件")
    sp.add_argument("--refined", default="data_refined")
    sp.add_argument("--wiki", default="wiki")
    sp.add_argument("--cache-dir", default="wiki_build/synth_cache")

    # ── query ──
    sp = sub.add_parser("query", help="Query 操作：搜索 wiki")
    sp.add_argument("query_text", help="搜索关键词或实体名")
    sp.add_argument("--wiki", default="wiki")

    args = ap.parse_args()

    if args.cmd == "synthesize":
        client = None if getattr(args, "no_llm", False) else create_client()
        stats = synthesize_all(
            pairing_path=Path(args.pairing),
            refined_root=Path(args.refined),
            wiki_root=Path(args.wiki),
            cache_dir=Path(args.cache_dir),
            client=client,
            faction_filter=args.faction,
            max_workers=args.workers,
        )
        print("合成完成: {pairs} pairs, {synthesized} 新合成, {cached} 缓存, "
              "{skipped} 跳过, {failed} 失败".format(**stats))

    elif args.cmd == "crosslinks":
        from db_compile.lifecycle import Lifecycle
        terms_path = Path(args.terms) if Path(args.terms).exists() else None
        modified = inject_all(Path(args.wiki), terms_path, units_only=args.units_only,
                              policy=Lifecycle.from_path(args.db))
        print("交叉链接完成: {} 页已更新".format(len(modified)))

    elif args.cmd == "build":
        from db_compile.lifecycle import Lifecycle
        result = build_all_outputs(Path(args.wiki), policy=Lifecycle.from_path(args.db))
        print("构建完成: index.md + {} 个阵营索引, {} 条日志".format(
            result["faction_indexes"], result["log_entries"]))

    elif args.cmd == "entities":
        from wiki_engine.entity_pages import generate_all as generate_entities
        rep = generate_entities(Path(args.db), Path(args.wiki))
        for bucket, label in (("stratagems", "战略"), ("enhancements", "增强")):
            d = rep[bucket]
            print("{}：库 {} 行 → 写 {} 页，跳过 {}，中文名 {}（官方译名顶掉旧译名 {}）"
                  .format(label, d["rows"], d["written"], len(d["skipped"]),
                          rep["zh_named"].get(bucket, 0),
                          rep["superseded_zh"].get(bucket, 0)))
            for s in d["skipped"][:5]:
                print("    跳过 " + s)
        d = rep["detachments"]
        print("分队：容器 {} → 写 {} 页，中文名 {}，其中 {} 个无绑定分队规则".format(
            d["containers"], d["written"], rep["zh_named"].get("detachments", 0),
            len(d["no_rule"])))
        if rep["conflicts"]:
            print("⚠️ {} 页检测到人工编辑，已跳过覆盖：{}".format(
                len(rep["conflicts"]), rep["conflicts"][:3]))
        if rep["warnings"]:
            print("⚠️ {} 条实体带解析警告（详见 wiki/log.md 或重跑取报告）".format(
                len(rep["warnings"])))

    elif args.cmd == "core-rules":
        from wiki_engine.core_rules import generate_all as generate_core_rules
        from wiki_engine.core_rules import unextracted_hints
        rep = generate_core_rules(Path(args.refined), Path(args.wiki))
        print("核心规则：目录 {} 章 / 正文切出 {} 节 → 写 {} 页".format(
            rep["chapters"], rep["sections"], rep["written"]))
        if rep["empty_chapters"]:
            print("⚠️ {} 章一节都没切出来（排版变体？）：{}".format(
                len(rep["empty_chapters"]), "、".join(rep["empty_chapters"])))
        miss = unextracted_hints(Path(args.refined))
        if miss:
            print("⚠️ 行尾带节号却没切出来的：{}".format(miss))
        if rep["conflicts"]:
            print("⚠️ {} 页检测到人工编辑，已跳过覆盖".format(len(rep["conflicts"])))

    elif args.cmd == "curated-rules":
        from wiki_engine.curated_rules import generate_all as generate_curated_rules
        rep = generate_curated_rules(Path(args.wiki))
        print("Curated rules: {} reviewed / {} written".format(rep["reviewed"], rep["written"]))

    elif args.cmd == "changelog":
        from wiki_engine.changelog import generate_all as generate_changelog
        rep = generate_changelog(Path(args.zh_dir), Path(args.wiki))
        print("规则变更清单：{} 个阵营包 / {} 条改动（{} 条为初版后新增）"
              " + {} 条通用更新 → 写 {} 页".format(
                  rep["packs"], rep["entries"], rep["new_in_latest"],
                  rep["universal"], rep["written"]))
        if rep["no_chapter"]:
            print("· {} 个包没有「规则更新」章节（首版）：{}".format(
                len(rep["no_chapter"]), "、".join(rep["no_chapter"])))
        if rep["empty_chapter"]:
            print("· {} 个包有章节但官方未列改动：{}".format(
                len(rep["empty_chapter"]), "、".join(rep["empty_chapter"])))
        if rep["orphan_lines"]:
            print("⚠️ 有行没归进任何条目（排版变体？先核对再发布）：{}".format(
                {k: len(v) for k, v in rep["orphan_lines"].items()}))
        if rep["conflicts"]:
            print("⚠️ {} 页检测到人工编辑，已跳过覆盖".format(len(rep["conflicts"])))

    elif args.cmd == "keywords":
        from wiki_engine.keyword_index import generate as generate_keyword_index
        rep = generate_keyword_index(Path(args.db), Path(args.wiki), Path(args.pdf),
                                     zh_pdf_path=Path(args.zh_pdf))
        print("词条索引: {} 条（通用 {} / 过渡期 {} / 单位特有 {}），"
              "反查 {} 条现役 (词条, 武器) 对 → {}".format(
                  rep["keywords"], rep["groups"].get("universal", 0),
                  rep["groups"].get("transitional", 0), rep["groups"].get("unit-specific", 0),
                  rep["current_weapon_names"], rep["path"]))
        print("核心规则节号：{} 条已链接，{} 条未找到章节".format(
            rep["section_links"], rep["missing_section_links"]))

    elif args.cmd == "lint":
        refined = Path(args.refined) if Path(args.refined).is_dir() else None
        result = run_lint(
            wiki_root=Path(args.wiki),
            refined_root=refined,
            auto_fix=not args.no_fix,
        )
        if not args.no_report:
            generate_lint_report(result, Path(args.wiki))
            generate_alias_conflicts_report(result, Path(args.wiki))
            print("Lint 报告: wiki/lint-report.md（重名明细: wiki/alias-conflicts.md）")
        errors = sum(1 for i in result.issues if i.severity == "error")
        warnings = sum(1 for i in result.issues if i.severity == "warning")
        print("Lint: {} errors, {} warnings, {} info, {} auto-fixed / {} total".format(
            errors, warnings,
            result.total - errors - warnings,
            result.auto_fixed,
            result.total,
        ))
        if errors > 0:
            sys.exit(1)

    elif args.cmd == "pipeline":
        print("=== Step ③: 合成实体页 ===")
        client = None if args.no_llm else create_client()
        stats = synthesize_all(
            pairing_path=Path(args.pairing),
            refined_root=Path(args.refined),
            wiki_root=Path(args.wiki),
            cache_dir=Path(args.cache_dir),
            client=client,
            faction_filter=args.faction,
            max_workers=args.workers,
        )
        print("合成: {pairs} pairs, {synthesized} 新合成, {cached} 缓存".format(**stats))

        print("\n=== Step ④: 注入交叉链接 ===")
        terms_path = Path(args.wiki) / "terms.json"
        modified = inject_all(Path(args.wiki),
                              terms_path if terms_path.exists() else None)
        print("交叉链接: {} 页已更新".format(len(modified)))

        print("\n=== Step ⑤: 构建索引 ===")
        entry = build_log_entry(
            operation="rebuild",
            description="全量流水线重建 {}".format(
                "（阵营: {}）".format(args.faction) if args.faction else ""),
        )
        result = build_all_outputs(Path(args.wiki), log_entries=[entry])
        print("构建: index.md + {} 个阵营索引".format(result["faction_indexes"]))

        print("\n=== Step ⑥: Lint ===")
        lint_result = run_lint(
            wiki_root=Path(args.wiki),
            refined_root=Path(args.refined) if Path(args.refined).is_dir() else None,
            auto_fix=True,
        )
        generate_lint_report(lint_result, Path(args.wiki))
        generate_alias_conflicts_report(lint_result, Path(args.wiki))
        errors = sum(1 for i in lint_result.issues if i.severity == "error")
        print("Lint: {} errors, {} warnings — {} auto-fixed".format(
            errors, lint_result.total - errors, lint_result.auto_fixed))
        print("\n流水线完成 ✅")

    elif args.cmd == "ingest":
        from wiki_engine.operations.ingest_op import ingest
        sources = [Path(s) for s in args.sources]
        result = ingest(
            new_sources=sources,
            refined_root=Path(args.refined),
            wiki_root=Path(args.wiki),
            cache_dir=Path(args.cache_dir),
        )
        print("Ingest 完成")

    elif args.cmd == "query":
        from wiki_engine.operations.query_op import query, load_index, search_entities
        wiki_root = Path(args.wiki)
        result = query(args.query_text, wiki_root)
        if result["found"] and result["page"]:
            page = result["page"]
            print("=" * 60)
            print("实体: {}".format(page.fm.name_zh or page.fm.name_en or page.fm.id))
            print("阵营: {}".format(page.fm.faction))
            print("类型: {}".format(page.fm.type))
            print("=" * 60)
            print(page.body[:2000])
        elif result["results"]:
            print("找到 {} 个相关结果:".format(len(result["results"])))
            for entry in result["results"][:10]:
                name = entry.title_zh or entry.title_en or entry.path
                print("  - {} ({}/{})".format(name, entry.faction, entry.type))
                if entry.summary:
                    print("    {}".format(entry.summary[:120]))
        else:
            print("未找到匹配的实体。")


if __name__ == "__main__":
    main()
