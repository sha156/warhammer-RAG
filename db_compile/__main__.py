"""CLI：python -m db_compile build"""
from __future__ import annotations

import argparse
from pathlib import Path

from db_compile.build import build_database


def main() -> None:
    import json

    ap = argparse.ArgumentParser(prog="db_compile")
    sub = ap.add_subparsers(dest="cmd", required=True)

    p = sub.add_parser("build", help="db_sources/wahapedia/*.csv → wh40k.sqlite（默认自动补回官方分/别名/中文层）")
    p.add_argument("--csv-dir")
    p.add_argument("--db")
    p.add_argument("--terms")
    build_mode = p.add_mutually_exclusive_group()
    build_mode.add_argument("--no-restore", action="store_true",
                            help="只重建骨架，不补回官方 MFM 分数/别名/中文层（危险：会留下降级库）")
    build_mode.add_argument("--authority-plan", type=Path,
                            help="Use an explicit pinned plan for the atomic restored build")

    mg = sub.add_parser(
        "migrate",
        help="旧库补齐后加的列（detachments 容器名/stratagems type+turn），幂等")
    mg.add_argument("--db", default="db/wh40k.sqlite")

    x = sub.add_parser("crosscheck", help="BSData ↔ Wahapedia 英文属性交叉校验")
    x.add_argument("--bsdata", default="db_sources/bsdata")
    x.add_argument("--db", default="db/wh40k.sqlite")
    x.add_argument("--out", default=None, help="可选：把完整报告写成 JSON")

    a = sub.add_parser("aliases", help="从 data_refined 双语标题灌中文别名层（中文→canonical_id）")
    a.add_argument("--refined", default="data_refined")
    a.add_argument("--db", default="db/wh40k.sqlite")

    m = sub.add_parser("mfm", help="官方 MFM 分数：抓取/比对/应用（官方为最高真源）")
    m.add_argument("--fetch", action="store_true", help="联网抓全部阵营页（需代理）")
    m.add_argument("--force", action="store_true",
                   help="跳过 fetch 的新旧缓存行数对账（仅限人工核实官网真删减后）")
    m.add_argument("--slug", default=None, help="只补抓指定阵营（如 imperial-agents），合并进 JSON")
    m.add_argument("--check", action="store_true", help="与 units.points_json 比对出过期报告")
    m.add_argument("--apply", action="store_true", help="把 MFM 分数应用进 units.points_json")
    m.add_argument("--json", default="db_sources/mfm/mfm_points.json")
    m.add_argument("--db", default="db/wh40k.sqlite")

    fe = sub.add_parser(
        "fp-errata",
        help="应用 Faction Pack 11 版兵牌真漂移补丁（25 飞机移动+3 FW 单位+3 新单位）")
    fe.add_argument("--patches", default="db_compile/fp_errata_patches.json")
    fe.add_argument("--db", default="db/wh40k.sqlite")

    fr = sub.add_parser(
        "fp-rules",
        help="应用 Faction Pack 规则文本真漂移补丁 + name_zh 补齐（P7 DSL 前置）")
    fr.add_argument("--patches", default="db_compile/fp_rules_patches.json")
    fr.add_argument("--db", default="db/wh40k.sqlite")

    da = sub.add_parser(
        "dsl-apply",
        help="投影 P7 DSL 真源（dsl_payloads/*.json）进 effect_dsl_json/dsl_status 列")
    da.add_argument("--payloads", default="dsl_payloads")
    da.add_argument("--db", default="db/wh40k.sqlite")

    en = sub.add_parser(
        "enhancements",
        help="强化数据（P6 军表验表）：抓取/应用/对账 Enhancements.csv → enhancements 表")
    en.add_argument("--fetch", action="store_true", help="联网抓 Enhancements.csv（需代理）")
    en.add_argument("--apply", action="store_true", help="灌进 enhancements 表（增量，不重建）")
    en.add_argument("--check", action="store_true", help="CSV vs 库对账（行数/分队/缺点数）")
    en.add_argument("--csv", default="db_sources/wahapedia/Enhancements.csv")
    en.add_argument("--db", default="db/wh40k.sqlite")

    zw = sub.add_parser(
        "zh-weapons",
        help="中文武器名：黑图中文兵牌 × 库内英文武器按数值指纹配对 → weapons.name_zh")
    zw.add_argument("--db", default="db/wh40k.sqlite")
    zw.add_argument("--dry-run", action="store_true", help="只统计不写库")
    zw.add_argument("--missing", action="store_true",
                    help="列出现役单位里仍缺中文名的武器（按出现次数排序，供补译）")

    zu = sub.add_parser(
        "zh-units",
        help="单位中文名人工补译层：zh_unit_overrides.json → units.name_zh（黑图没收录的现役单位）")
    zu.add_argument("--db", default="db/wh40k.sqlite")

    zc = sub.add_parser(
        "zh-coverage",
        help="兵牌中文技能覆盖对账：逐单位归因『为什么还是英文』并点名补不到的单位")
    zc.add_argument("--db", default="db/wh40k.sqlite")
    zc.add_argument("--list-cache", default=None, help="黑图 list 缓存 units.json")
    zc.add_argument("--details-cache", default=None, help="黑图 detail 缓存 details.json")
    zc.add_argument("--json", default=None, help="逐单位归因写到该 JSON 文件")
    zc.add_argument("--dup", action="store_true",
                    help="改跑疑似重复单位排查（同阵营 + 英文名归一化/中文名相同）"
                         "，只出报告不改数据")

    oz = sub.add_parser(
        "official-zh",
        help="GW 官方中文名：默认从官方中文包重新指纹配对出映射文件；"
             "--apply 则把现成映射投影进库（战略/强化 name_zh + 分队容器中文名表）")
    oz.add_argument("--pdf-dir", default="data/官方中文")
    oz.add_argument("--db", default="db/wh40k.sqlite")
    oz.add_argument("--out", default="db_compile/official_zh_names.json")
    oz.add_argument("--apply", action="store_true",
                    help="不重新解析 PDF，直接把 --out 指向的映射落库（离线、秒级）")
    oz.add_argument("--dry-run", action="store_true",
                    help="配合 --apply：只算不写，报出会覆盖掉哪些既有中文名")

    d = sub.add_parser(
        "downloads",
        help="官方下载页版本监控：harvest 建基线 / check 比对报改版（需 3.11+scrapling 渲染）")
    d.add_argument("--harvest", action="store_true",
                   help="渲染分类页 + HEAD 元数据 → 写 manifest 基线")
    d.add_argument("--check", action="store_true",
                   help="重渲染并与 manifest diff，报 新增/改版/下架")
    d.add_argument("--manifest", default="db_sources/downloads/manifest.json")
    d.add_argument("--categories", default="warhammer-40000",
                   help="逗号分隔的游戏系统 slug（默认 warhammer-40000）")

    u = sub.add_parser(
        "update",
        help="一键刷新：BSData pull → MFM 抓取 → 重建库 → 应用分数 → 别名 → 交叉校验 → 收敛校验")
    u.add_argument("--offline", action="store_true",
                   help="跳过全部联网（git pull + MFM 抓取），复用本地缓存快速重建")
    u.add_argument("--no-fetch-mfm", action="store_true",
                   help="git pull BSData 但 MFM 复用缓存（不联网重抓分数）")
    u.add_argument("--no-check-downloads", action="store_true",
                   help="跳过官方下载页版本监控（省去 3.11 渲染的 ~30s）")
    u.add_argument("--manifest", default="db_sources/downloads/manifest.json")
    u.add_argument("--bsdata", default="db_sources/bsdata")
    u.add_argument("--csv-dir", default="db_sources/wahapedia")
    u.add_argument("--db", default="db/wh40k.sqlite")
    u.add_argument("--terms", default="wiki/terms.json")
    u.add_argument("--mfm-json", default="db_sources/mfm/mfm_points.json")
    u.add_argument("--refined", default="data_refined")
    u.add_argument("--stage-only", action="store_true",
                   help="Capture/rebuild/review private copies only; never publish active inputs")
    u.add_argument("--project-root", default=None, help="Protected project root for --stage-only")
    u.add_argument("--stage-dir", default=None, help="Fresh ignored evidence directory for --stage-only")
    u.add_argument("--mfm-raw", default=None, help="Retained raw MFM snapshot for --stage-only --offline")
    u.add_argument("--downloads-catalogue", default=None,
                   help="Retained catalogue observation for --stage-only --offline")
    u.add_argument("--fp-errata", default="db_compile/fp_errata_patches.json")
    u.add_argument("--fp-rules", default="db_compile/fp_rules_patches.json")
    u.add_argument("--source-reconcile-manifest", default=None)
    u.add_argument("--source-reconcile-bootstrap-manifest", type=Path,
                   help="Reviewed first revision for an ordered source reconciliation manifest")
    u.add_argument("--historical-mfm-snapshot", type=Path,
                   help="Retained historical MFM raw snapshot for build-time price recovery")
    u.add_argument("--retained-bundle", type=Path,
                   help="Optional F1 metadata bundle for --stage-only; must match the retained DB")
    u.add_argument("--official-zh-map", default="db_compile/official_zh_names.json")
    u.add_argument("--dsl-payloads", default="dsl_payloads")
    u.add_argument("--blacklibrary-cache", default="db_sources/blacklibrary/units.json")
    u.add_argument("--blacklibrary-details", default="db_sources/blacklibrary/details.json")
    u.add_argument("--candidate-mfm-json", type=Path,
                   help="MFM cache for the offline trial; keep --mfm-json bound to the active cache")
    u.add_argument("--candidate-blacklibrary-cache", type=Path,
                   help="Black Library list for the offline trial; keep --blacklibrary-cache active")

    review = sub.add_parser("verify-staged-update", help="Check stage and active bindings before promotion")
    review.add_argument("--project-root", type=Path, required=True)
    review.add_argument("--stage-dir", type=Path, required=True)
    review.add_argument("--approved-manifest-sha256", required=True)

    args = ap.parse_args()
    if args.cmd == "build":
        from db_compile.update import UpdateConfig

        overrides = {name: Path(value) for name in ("db", "csv_dir", "terms")
                     if (value := getattr(args, name)) is not None}
        result = None
        if args.no_restore:
            cfg = UpdateConfig(**overrides)
            report = build_database(cfg.csv_dir, cfg.db, cfg.terms)
        else:
            from db_compile import authority_rebuild, retained_metadata

            try:
                if args.authority_plan is not None:
                    plan = retained_metadata._json(args.authority_plan.read_text(encoding="utf-8"))
                    cfg = authority_rebuild.config_from_plan(plan)
                    if any(path.resolve() != getattr(cfg, name).resolve() for name, path in overrides.items()):
                        ap.error("Build path overrides must match --authority-plan")
                else:
                    cfg = UpdateConfig(offline=True, fetch_mfm=False, check_downloads=False, **overrides)
                    plan = authority_rebuild.default_plan(cfg)
                if plan is not None:
                    result = authority_rebuild.rebuild_with_authorities(cfg, plan=plan)
                    report = result.build
            except (OSError, ValueError) as error:
                print(f"Restored build failed: {error}")
                raise SystemExit(1) from error
            if plan is None:
                report = build_database(cfg.csv_dir, cfg.db, cfg.terms)
        print("行数:", report.row_counts)
        if report.skipped:
            print("⚠️  缺 id 跳过行数:", report.skipped)
        # 解析对账：裸换行/格式漂移会让解析行数与文件真实条目数对不上，必须吼出来
        bad = report.unreconciled()
        if bad:
            print("\n⚠️  CSV 解析对账不平（解析行数 ≠ 文件真实条目数，疑格式漂移）：")
            for name, a in sorted(bad.items()):
                print(f"    {name}: 解析 {a['parsed_rows']} vs 真实 "
                      f"{a['expected_rows']}（物理行 {a['physical_lines']}）")
        else:
            print(f"CSV 解析对账：{len(report.csv_audit)} 个文件差额全为 0 ✅")
        if report.missing_csv:
            print("待下载 CSV：", ", ".join(report.missing_csv))
        if args.no_restore:
            print("\n⚠️  已跳过恢复：官方 MFM 分数/别名/中文层未补回，当前为降级库。"
                  "\n    需手动跑 `python -m db_compile update --offline` 或去掉 --no-restore 重建。")
        elif result is None:
            from db_compile.update import restore_authority_layers

            print("\n重建完成，自动补回官方分数/别名/中文层（本地缓存，离线）…")
            restoration = restore_authority_layers(cfg)
            if not restoration.ok:
                failures = ", ".join(stage.name for stage in restoration.stages if not stage.ok)
                print(f"Required restoration failed: {restoration.aborted_at or failures}. "
                      "Build is unsuccessful; the target may contain earlier committed stages.")
                raise SystemExit(1)
        elif not result.ok:
            failures = ", ".join(stage.name for stage in result.restoration.stages if not stage.ok)
            print(f"Required restoration failed: {result.restoration.aborted_at or failures}.")
            raise SystemExit(1)
        else:
            print("Restored database published")
            print(json.dumps({"verification": result.verification, "plan_sha256": result.plan_sha256,
                              "bundle_sha256": result.bundle_sha256}, ensure_ascii=False))
    elif args.cmd == "migrate":
        import sqlite3

        from db_compile.schema import ensure_columns

        conn = sqlite3.connect(args.db)
        try:
            added = ensure_columns(conn)
            conn.commit()
        finally:
            conn.close()
        print(f"补列：{'、'.join(added) if added else '无（已是最新结构）'}")
        print("  注意：补出来的列是空的，数据要靠 `db_compile build` 从 CSV 重灌")
    elif args.cmd == "crosscheck":
        import json

        from db_compile.crosscheck import run

        rep = run(Path(args.bsdata), Path(args.db))
        print(f"Wahapedia {rep.wahapedia_total} 单位 / BSData {rep.bsdata_total} 单位")
        print(f"同名匹配 {rep.matched} ({rep.match_rate}%)  |  "
              f"属性一致 {rep.agreed} ({rep.agreement_rate}%)  |  真分歧 {len(rep.discrepancies)}")
        if rep.skipped_files:
            print(f"\n⚠️  {len(rep.skipped_files)} 个 .cat 解析失败（其中单位未进比对池）：")
            for s in rep.skipped_files:
                print(f"    {s['path']}: {s['error']}")
        if rep.duplicated_names:
            head = ", ".join(rep.duplicated_names[:8])
            more = f" …共 {len(rep.duplicated_names)} 组" if len(rep.duplicated_names) > 8 else ""
            print(f"⚠️  跨阵营同名单位 {len(rep.duplicated_names)} 组（全部参与比对）：{head}{more}")
        print("\n真·不一致清单（需人工对官方）：")
        for d in rep.discrepancies:
            print(f"  {d['name'][:32]:32} {d['field']}: "
                  f"Wah[{d['wahapedia']}] ≠ BS[{d['bsdata']}]")
        if args.out:
            payload = {
                "summary": {
                    "wahapedia_total": rep.wahapedia_total, "bsdata_total": rep.bsdata_total,
                    "matched": rep.matched, "match_rate": rep.match_rate,
                    "agreed": rep.agreed, "agreement_rate": rep.agreement_rate,
                    "discrepancy_count": len(rep.discrepancies),
                },
                "discrepancies": rep.discrepancies,
                "unmatched_wahapedia": rep.unmatched_wahapedia,
                "duplicated_names": rep.duplicated_names,
                "skipped_files": rep.skipped_files,
            }
            Path(args.out).write_text(json.dumps(payload, ensure_ascii=False, indent=2),
                                      encoding="utf-8")
            print(f"\n完整报告写入 {args.out}")
    elif args.cmd == "aliases":
        from db_compile.aliases import populate_aliases

        rep = populate_aliases(Path(args.db), Path(args.refined))
        print(f"中文别名层：提取 {rep['harvested']} 双语对，"
              f"匹配 canonical {rep['matched']}，未匹配 {rep['unmatched']}，"
              f"碰撞跳过 {rep['collided']}")
    elif args.cmd == "mfm":
        import json

        from db_compile.mfm import (apply_points, check_points, fetch_all,
                                    fetch_faction)

        json_path = Path(args.json)
        if args.fetch:
            print("抓取官方 MFM 全部阵营页…")
            from db_compile.mfm_sync import fetch_cache
            fetch_cache(json_path)
            print(f"写入 {json_path}")
        if args.slug:
            if json_path.exists() and json.loads(json_path.read_text(encoding="utf-8")).get("source_snapshot"):
                raise SystemExit("完整官方账本请用 mfm --fetch 全站刷新；单页旧解析不能覆盖完整快照")
            rows = fetch_faction(args.slug)
            data = json.loads(json_path.read_text(encoding="utf-8"))
            data["factions"][args.slug] = rows
            data["failed"] = [f for f in data.get("failed", []) if f != args.slug]
            json_path.write_text(json.dumps(data, ensure_ascii=False, indent=1),
                                 encoding="utf-8")
            print(f"补抓 {args.slug}: {len(rows)} 条，已合并进 {json_path}")
        # 顺序：apply 先于 check——同时给两个开关时语义是「应用后验证收敛」
        if args.apply:
            if not json_path.exists():
                raise SystemExit(f"{json_path} 不存在，先跑 --fetch")
            data = json.loads(json_path.read_text(encoding="utf-8"))
            factions = {slug: [tuple(r) for r in rows]
                        for slug, rows in data["factions"].items()}
            if data.get("source_snapshot"):
                from db_compile.mfm_sync import apply_snapshot
                full_report = apply_snapshot(Path(args.db), data["source_snapshot"])
                rep = full_report["units_applied"]
                print(f"官方完整账本: {full_report['ledger']}")
            else:
                rep = apply_points(Path(args.db), factions,
                                   fetched_at=data.get("fetched_at"))
            print(f"\nMFM 应用：匹配 {rep['units_matched']} 单位，"
                  f"更新 {rep['units_updated']} 个（官方分数已写入 points_json）")
            print("  注意：db_compile build 重建会覆盖，重建后需重跑 mfm --apply")
        if args.check:
            if not json_path.exists():
                raise SystemExit(f"{json_path} 不存在，先跑 --fetch")
            data = json.loads(json_path.read_text(encoding="utf-8"))
            factions = {slug: [tuple(r) for r in rows]
                        for slug, rows in data["factions"].items()}
            rep = check_points(Path(args.db), factions)
            pct = round(rep["agree"] / rep["compared"] * 100, 1) if rep["compared"] else 0
            print(f"\nMFM 比对（抓取时间 {data.get('fetched_at')}，只比基准梯度）：")
            print(f"  可比条目 {rep['compared']}  |  一致 {rep['agree']} ({pct}%)  |  "
                  f"过期 {len(rep['diffs'])}  |  MFM 有库里无 {len(rep['mfm_only'])}  |  "
                  f"梯度计价单位 {len(rep.get('tiered_units', []))}")
            if rep.get("db_unparsed"):
                print(f"  ⚠️ {len(rep['db_unparsed'])} 个单位 points_json NULL/损坏"
                      f"未参与对账: {', '.join(rep['db_unparsed'][:10])}")
            if rep["diffs"]:
                print("\n  过期分数（官方 MFM 为准）：")
                for d in rep["diffs"][:40]:
                    print(f"    {d['unit'][:36]:36} {d['models']:11} "
                          f"库 {d['db']:>4} → MFM {d['mfm']:>4}")
                if len(rep["diffs"]) > 40:
                    print(f"    …共 {len(rep['diffs'])} 条，其余见 --json 报告")
    elif args.cmd == "fp-errata":
        from db_compile.fp_errata import apply_from_file, historical_price_warnings

        rep = apply_from_file(Path(args.db), Path(args.patches))
        print(f"\nFaction Pack 真漂移补丁：")
        print(f"  属性：应用 {rep['stat_applied']} / 幂等 {rep['stat_already']} / "
              f"让路 {len(rep['stat_mismatch'])} / 跳过 {len(rep['stat_skipped'])}")
        print(f"  武器：应用 {rep['weapon_applied']} / 幂等 {rep['weapon_already']} / "
              f"让路 {len(rep['weapon_mismatch'])} / 跳过 {len(rep['weapon_skipped'])}")
        print(f"  关键词：应用 {rep['kw_applied']} / 幂等 {rep['kw_already']} / "
              f"跳过 {len(rep['kw_skipped'])} / 无效 {len(rep['kw_invalid'])}")
        print(f"  新单位：插入 {len(rep['units_inserted'])}（{', '.join(rep['units_inserted'])}）"
              f" / 已存在 {len(rep['units_exist'])}")
        history = rep.get("historical_prices", {})
        if history.get("applied"):
            print(f"  已恢复历史 MFM 分数：{', '.join(history['applied'])}")
        for warning in historical_price_warnings(rep):
            print(f"  ⚠️ {warning}")
        if rep["stat_changes"]:
            print("\n  属性已改动：")
            for ch in rep["stat_changes"]:
                print(f"    {ch['faction']:4} {ch['unit'][:32]:32} {ch['field']:3} "
                      f"{ch['from']!r} → {ch['to']!r}")
        if rep["weapon_changes"]:
            print("\n  武器已改动：")
            for ch in rep["weapon_changes"]:
                print(f"    {ch['faction']:4} {ch['unit'][:28]:28} {ch['weapon'][:20]:20} "
                      f"{ch['field']:5} {ch['from']!r} → {ch['to']!r}")
        if rep["kw_changes"]:
            print("\n  关键词已改动：")
            for ch in rep["kw_changes"]:
                parts = []
                if ch.get("removed"):
                    parts.append(f"-{ch['removed']}")
                if ch.get("added_faction"):
                    parts.append(f"+faction{ch['added_faction']}")
                print(f"    {ch['faction']:4} {ch['unit'][:32]:32} {' '.join(parts)}")
        for tag, key in (("属性", "stat_mismatch"), ("武器", "weapon_mismatch")):
            if rep[key]:
                print(f"\n  ⚠️ {tag}让路未覆盖（库现值既非 from 也非 to）：")
                for ch in rep[key]:
                    print(f"    {ch['faction']:4} {ch['unit'][:32]:32} {ch['field']:5} "
                          f"库现值 {ch['db_now']!r}")
        print("\n  注意：db_compile build 重建会覆盖，重建后需重跑（已挂进 restore_authority_layers）")
    elif args.cmd == "fp-rules":
        from db_compile.fp_rules import apply_from_file as apply_rules_file

        rep = apply_rules_file(Path(args.db), Path(args.patches))
        print("\nFaction Pack 规则文本补丁：")
        print(f"  文本：应用 {rep['text_applied']} / 幂等 {rep['text_already']} / "
              f"让路 {len(rep['text_mismatch'])} / 跳过 {len(rep['text_skipped'])} / "
              f"无效 {len(rep['text_invalid'])}")
        print(f"  中文名：应用 {rep['name_applied']} / 幂等 {rep['name_already']} / "
              f"让路 {len(rep['name_mismatch'])} / 跳过 {len(rep['name_skipped'])}")
        print(f"  失效标记：应用 {rep['deact_applied']} / 幂等 {rep['deact_already']} / "
              f"让路 {len(rep['deact_mismatch'])} / 跳过 {len(rep['deact_skipped'])} / "
              f"无效 {len(rep['deact_invalid'])}")
        print(f"  补录插行：应用 {rep['ins_applied']} / 幂等 {rep['ins_already']} / "
              f"让路 {len(rep['ins_mismatch'])} / 无效 {len(rep['ins_invalid'])}")
        if rep["ins_changes"]:
            print("\n  已补录 fp_new 行（fp_status=added_11e）：")
            for ch in rep["ins_changes"]:
                print(f"    {ch['table']:12} {str(ch['name'])[:40]:40} ← {ch.get('fp_source')}")
        if rep["ins_mismatch"]:
            print("\n  ⚠️ 补录让路（id 撞车或上游已有同名行）：")
            for ch in rep["ins_mismatch"]:
                print(f"    {ch['table']:12} {str(ch['name'])[:40]:40} {ch.get('reason')}")
        if rep["deact_changes"]:
            print("\n  已标记 11 版删除（fp_status=removed_11e，原文保留）：")
            for ch in rep["deact_changes"]:
                print(f"    {ch['table']:12} {str(ch['name'])[:40]:40} ← {ch.get('fp_source')}")
        if rep["deact_mismatch"]:
            print("\n  ⚠️ 失效标记让路（id 对应行 name_en 不符，疑上游复用 id）：")
            for ch in rep["deact_mismatch"]:
                print(f"    {ch['table']:12} {str(ch['name'])[:40]:40} 库内名 {ch.get('db_name')!r}")
        if rep["text_changes"]:
            print("\n  文本已改动：")
            for ch in rep["text_changes"]:
                print(f"    {ch['table']:12} {str(ch['name'])[:40]:40} "
                      f"← {ch.get('fp_source')}（{ch.get('synthesis')}）")
        if rep["name_changes"]:
            print("\n  中文名已补：")
            for ch in rep["name_changes"]:
                print(f"    {ch['table']:12} {str(ch['name'])[:36]:36} "
                      f"→ {ch['name_zh']}（{ch.get('zh_source')}）")
        for tag, key in (("文本", "text_mismatch"), ("中文名", "name_mismatch")):
            if rep[key]:
                print(f"\n  ⚠️ {tag}让路未覆盖（库现值既非 from 也非 to）：")
                for ch in rep[key]:
                    print(f"    {ch['table']:12} {str(ch['name'])[:40]:40} "
                          f"现值头 {ch.get('db_now_head', ch.get('db_now'))!r}")
        print("\n  注意：db_compile build 重建会覆盖，重建后需重跑（已挂进 restore_authority_layers）")
    elif args.cmd == "dsl-apply":
        from db_compile.dsl_apply import apply_dsl

        rep = apply_dsl(Path(args.db), Path(args.payloads))
        print("\nP7 DSL 真源投影：")
        print(f"  应用 {rep['applied']} / 幂等 {rep['already']} / "
              f"指纹让路 {len(rep['fingerprint_mismatch'])} / 跳过 {len(rep['skipped'])}")
        print(f"  三态：encoded {rep['by_status']['encoded']} / "
              f"partial {rep['by_status']['partial']} / "
              f"not_modeled {rep['by_status']['not_modeled']}")
        for ch in rep["changes"]:
            print(f"    {ch['table']:12} {str(ch['name'])[:40]:40} → {ch['status']}")
        if rep["fingerprint_mismatch"]:
            print("\n  ⚠️ 指纹让路（原文被刷新而 DSL 未重核，人工复核 dsl_payloads）：")
            for ch in rep["fingerprint_mismatch"]:
                print(f"    {ch['table']:12} {str(ch['name'])[:40]:40} "
                      f"期望 {ch['expected']} 现 {ch['db_now']}")
        for ch in rep["skipped"]:
            print(f"    跳过 {ch['table']}:{ch['id']}：{ch['reason']}")
        print("\n  注意：db_compile build 重建会覆盖，重建后需重跑（已挂进 restore_authority_layers）")
    elif args.cmd == "enhancements":
        from db_compile.enhancements import (apply_enhancements,
                                             check_enhancements, fetch_csv,
                                             load_rows)

        csv_path = Path(args.csv)
        if args.fetch:
            n = fetch_csv(csv_path)
            print(f"抓取 Enhancements.csv：{n} 字节 → {csv_path}")
        if args.apply:
            if not csv_path.exists():
                raise SystemExit(f"{csv_path} 不存在，先跑 --fetch")
            rep = apply_enhancements(Path(args.db), load_rows(csv_path))
            print(f"\n强化落库：读入 {rep['rows_in']} / 插入 {rep['inserted']} / "
                  f"表内 {rep['table_total']} 条 / 覆盖 {rep['detachments']} 分队")
            if rep["dropped_no_id"]:
                # 静默丢行是 CSV 换版式最典型的症状（审查 R2-M6）。这里必须吼，
                # 否则「插入 N 条」是过滤后的 N，自己跟自己永远对得上。
                print(f"  ⚠️ {rep['dropped_no_id']} 行因缺 id 被丢弃"
                      f"（上游 CSV 版式可能变了，先跑 `--check` 对账）："
                      + "、".join(rep["dropped_no_id_names"]))
            print("  注意：build 重建会一并重导（已进 build 流程），无需手动 restore")
            if rep["cleared_overlay"]:
                names = {"name_zh": "官方中文名", "effect_dsl_json": "DSL 投影"}
                print("  ⚠️ INSERT OR REPLACE 清空了叠加列："
                      + "、".join(f"{names.get(c, c)} {n} 行"
                                  for c, n in sorted(rep["cleared_overlay"].items()))
                      + "\n     补跑：python -m db_compile official-zh --apply"
                        " && python -m db_compile dsl-apply")
        if args.check:
            rep = check_enhancements(Path(args.db), load_rows(csv_path))
            flag = "✓" if rep["match"] else "✗"
            print(f"\n强化对账 {flag}：CSV {rep['csv_rows']} 行全部在库 "
                  f"（缺 {rep['missing_count']}）；库共 {rep['db_rows']} 行，"
                  f"其中 {rep['db_extra_rows']} 条为 fp_rules 补录层（Wahapedia 无源）")
            if rep["missing_count"]:
                print(f"  ⚠️ CSV 有库里没有：{'、'.join(rep['missing_sample'][:5])}")
            print(f"  分队：CSV {rep['csv_detachments']} / 库 {rep['db_detachments']}")
            if rep["no_cost_count"]:
                print(f"  ⚠️ {rep['no_cost_count']} 条无点数（cost=NULL 诚实标注）："
                      f"{'、'.join(rep['no_cost_sample'][:5])}")
    elif args.cmd == "zh-weapons":
        from db_compile.zh_weapons import (build_keyword_glossary,
                                           build_zh_weapon_names, coverage_report,
                                           leftover_radicals, missing_terms)

        if args.missing:
            terms = missing_terms(Path(args.db))
            print(f"\n现役单位缺中文名的武器（{len(terms)} 个不同名字）：")
            for en, n, sample in terms:
                print(f"  {n:4d}×  {en:44s} 例：{sample}")
        else:
            rep = build_zh_weapon_names(Path(args.db), apply=not args.dry_run)
            kw = build_keyword_glossary(Path(args.db), apply=not args.dry_run)
            cov = coverage_report(Path(args.db))
            print("\n中文武器名投影：")
            print(f"  指纹配对 {rep['paired_direct']} / 术语表 {rep['paired_glossary']} / "
                  f"人工译名 {rep['overrides_applied']} / 撞名撤回 {rep['dropped_by_dedupe']}")
            print(f"  覆盖：全库 {cov['all'][0]}/{cov['all'][1]}"
                  f"、现役 {cov['current'][0]}/{cov['current'][1]}")
            print(f"  USR 关键词对照表 {kw['terms']} 条（候选 {kw['candidates']}）")
            left = leftover_radicals(Path(args.db))
            if left:
                print(f"  ⚠️ 残留部首兼容字 {left}——补 _RADICAL_FALLBACK 对照")
            print("\n  注意：build 重建会清空，已挂进 restore_authority_layers 自动补跑")
    elif args.cmd == "zh-units":
        from db_compile.blacklibrary import apply_unit_name_overrides

        rep = apply_unit_name_overrides(Path(args.db))
        print(f"\n单位中文名人工译名：{rep['terms']} 条 → 命中 {rep['filled']} 行")
        print("\n  注意：build 重建会覆盖，已挂进 stage_zh_details（restore 自动补跑）")
    elif args.cmd == "zh-coverage":
        # main() 里别处有函数级 `import json`，会把 json 变成整个函数的局部名，
        # 模块顶层再 import 也照样 UnboundLocalError——这里跟着用函数级导入
        import json

        if args.dup:
            from db_compile.dup_units import audit as dup_audit
            from db_compile.dup_units import format_report as dup_format

            rep = dup_audit(Path(args.db))
            print("\n" + dup_format(rep))
            if args.json:
                Path(args.json).parent.mkdir(parents=True, exist_ok=True)
                Path(args.json).write_text(
                    json.dumps(rep, ensure_ascii=False, indent=2), encoding="utf-8")
                print(f"\n逐组证据已写出：{args.json}")
            return

        from db_compile.zh_coverage import audit, format_report

        rep = audit(Path(args.db),
                    Path(args.list_cache) if args.list_cache else None,
                    Path(args.details_cache) if args.details_cache else None)
        print("\n" + format_report(rep))
        if args.json:
            Path(args.json).parent.mkdir(parents=True, exist_ok=True)
            Path(args.json).write_text(
                json.dumps(rep, ensure_ascii=False, indent=2), encoding="utf-8")
            print(f"\n逐单位归因已写出：{args.json}")
        print("\n  补不到的一律留英文——本命令只对账，不生成任何中文正文")
    elif args.cmd == "official-zh" and args.apply:
        from db_compile.official_zh_apply import apply_official_zh, coverage

        rep = apply_official_zh(Path(args.db), map_path=Path(args.out),
                                dry_run=args.dry_run)
        head = "官方中文名落库" + ("（--dry-run，未写库）" if args.dry_run else "")
        print(f"\n{head} → {args.db}")
        for key, label in (("stratagems", "战略"), ("enhancements", "强化")):
            s = rep[key]
            print(f"  {label} {s['targeted']}/{s['db_rows']} 行"
                  f"（行级 {s['by_id']} + 同名兜底 {s['by_name']}）："
                  f"顶掉旧译名 {s['superseded_total']}、原样 {s['already']}")
        d = rep["detachments"]
        print(f"  分队容器 {d['targeted']}/{d['db_containers']} 个有官方中文名")
        if rep.get("schema_added"):
            print(f"  补结构：{'、'.join(rep['schema_added'])}")
        if rep.get("schema_pending"):
            print(f"  待补结构（--apply 时会加）：{'、'.join(rep['schema_pending'])}")
        for key, ids in rep["missing_ids_total"].items():
            if ids:
                print(f"  ⚠️ {key} 映射里有 {ids} 个 id 库里查无此行——映射该重编译了")
        if d["orphans"]:
            print(f"  ⚠️ {len(d['orphans'])} 个容器名库里不存在：{d['orphans'][:5]}")
        if not args.dry_run:
            cov = coverage(Path(args.db))
            print("  当前库内中文名覆盖："
                  + "、".join(f"{k} {v[0]}/{v[1]}" for k, v in sorted(cov.items())))
    elif args.cmd == "official-zh":
        from db_compile.official_zh import write_official_zh

        data = write_official_zh(out_path=Path(args.out), pdf_dir=Path(args.pdf_dir),
                                 db_path=Path(args.db))
        rep = data["_report"]
        m, z = rep["matched"], rep["zh_parsed"]
        print(f"\n官方中文映射 → {args.out}")
        print(f"  战略 {m['stratagems']}/{z['stratagems']} 命中"
              f"（全阵营唯一 {m['stratagems_pass_a_faction_unique']} +"
              f" 分遣队内 {m['stratagems_pass_b_within_detachment']}）")
        print(f"  强化 {m['enhancements']}/{z['enhancements']} 命中")
        print(f"  分遣队 {m['detachments']} 对")
        print(f"  未命中：战略 {rep['unmatched_sample']['stratagems_total']}、"
              f"强化 {rep['unmatched_sample']['enhancements_total']}（一律留空）")
        if rep["detachment_conflicts_total"]:
            print(f"  ⚠️ 跨分遣队配对已拦下 {rep['detachment_conflicts_total']} 条，"
                  f"详见 _report.detachment_conflicts")
    elif args.cmd == "downloads":
        from db_compile.downloads import (harvest, write_manifest, check,
                                          print_diffs)

        cats = tuple(s.strip() for s in args.categories.split(",") if s.strip())
        if args.harvest:
            m = harvest(cats)
            write_manifest(m, args.manifest)
            n = sum(len(v) for v in m["categories"].values())
            print(f"基线已建：{len(cats)} 分类 / {n} 文档 → {args.manifest}")
        if args.check:
            rep = check(args.manifest, cats)
            print_diffs(rep)
        if not (args.harvest or args.check):
            raise SystemExit("请指定 --harvest（建基线）或 --check（比对）")
    elif args.cmd == "verify-staged-update":
        from db_compile.staged_review import verify_staged_update

        try:
            verify_staged_update(project_root=args.project_root, stage_dir=args.stage_dir,
                                 approved_manifest_sha256=args.approved_manifest_sha256)
        except (OSError, ValueError, KeyError, TypeError, IndexError) as error:
            ap.exit(1, f"{error}\n")
        print("Staged update evidence and active asset bindings verified")
    elif args.cmd == "update":
        from db_compile.update import UpdateConfig, run_update

        if (args.candidate_mfm_json is not None or args.candidate_blacklibrary_cache is not None
                ) and not (args.stage_only and args.offline):
            ap.error("Candidate caches require --stage-only --offline")
        if not args.stage_only and any((args.project_root, args.stage_dir, args.mfm_raw,
                                       args.downloads_catalogue, args.retained_bundle,
                                       args.source_reconcile_bootstrap_manifest,
                                       args.historical_mfm_snapshot)):
            ap.error("Stage paths require --stage-only")
        if args.stage_only:
            if args.no_fetch_mfm or args.no_check_downloads:
                ap.error("Staged updates require all source checks; use --offline with retained inputs")
            if args.offline != bool(args.mfm_raw and args.downloads_catalogue):
                ap.error("--stage-only --offline requires both --mfm-raw and --downloads-catalogue")
            if not args.offline and (args.mfm_raw or args.downloads_catalogue):
                ap.error("Retained capture inputs require --offline")
        cfg = UpdateConfig(
            bsdata=Path(args.bsdata), csv_dir=Path(args.csv_dir), db=Path(args.db),
            terms=Path(args.terms), mfm_json=Path(args.mfm_json),
            refined=Path(args.refined), manifest=Path(args.manifest),
            fp_errata=Path(args.fp_errata), fp_rules=Path(args.fp_rules),
            source_reconcile_manifest=Path(args.source_reconcile_manifest)
                if args.source_reconcile_manifest else None,
            source_reconcile_bootstrap_manifest=args.source_reconcile_bootstrap_manifest,
            historical_mfm_snapshot=args.historical_mfm_snapshot,
            official_zh_map=Path(args.official_zh_map), dsl_payloads=Path(args.dsl_payloads),
            blacklibrary_cache=Path(args.blacklibrary_cache),
            blacklibrary_details=Path(args.blacklibrary_details),
            offline=args.offline,
            fetch_mfm=not (args.offline or args.no_fetch_mfm),
            check_downloads=not (args.offline or args.no_check_downloads))
        if args.stage_only:
            from datetime import datetime, timezone
            from uuid import uuid4
            from db_compile.staged_update import run_staged_update

            project = Path(args.project_root).absolute() if args.project_root else Path.cwd()
            stage = Path(args.stage_dir) if args.stage_dir else (
                project / "db_sources/staged-updates" /
                (datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S") + "-" + uuid4().hex))
            print(f"Stage-only update evidence: {stage.absolute()}", flush=True)
            try:
                result = run_staged_update(
                    cfg, project_root=project, stage_dir=stage,
                    mfm_raw=Path(args.mfm_raw) if args.mfm_raw else None,
                    downloads_catalogue=Path(args.downloads_catalogue) if args.downloads_catalogue else None,
                    retained_bundle=args.retained_bundle,
                    candidate_mfm_json=args.candidate_mfm_json,
                    candidate_blacklibrary_cache=args.candidate_blacklibrary_cache)
            except Exception as error:
                # HTTP exception text can include credentials; the retained
                # status/trace supplies review evidence without printing it.
                print(f"Stage-only update failed ({type(error).__name__}); publication=false", flush=True)
                raise SystemExit(1)
            status = json.loads((result / "run-status.json").read_text(encoding="utf-8"))
            for warning in status.get("warnings", []):
                print(f"Stage warning [{warning['stage']}]: {warning['warning']}", flush=True)
            print(f"Complete pending-review trial: {result}; publication=false", flush=True)
            raise SystemExit(0)
        report = run_update(cfg)
        raise SystemExit(0 if report.ok else 1)


if __name__ == "__main__":
    main()
