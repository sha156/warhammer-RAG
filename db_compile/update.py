"""update：一键刷新数据管线——把「定期爬取官方源保数据新鲜」的各环节串成一条命令。

用户拍板的数据权威层级（见 mfm.py 抬头）：**官方 GW/MFM 是最高真源**，Wahapedia CSV 是
结构化镜像，BSData 是英文属性第二源做交叉校验。本命令按正确顺序把它们重新对齐：

    1. BSData     git pull        —— 刷新英文属性第二源（交叉校验用，只读，不进库）
    2. MFM        fetch           —— 联网抓官方现行分数到 mfm_points.json（可 --offline 复用缓存）
    3. build      CSV → sqlite    —— 从 Wahapedia CSV 重建整库（会清空覆盖，是真源重置）
    4. MFM        apply           —— 把官方分数写回 units.points_json（必须在 build 之后，否则被覆盖）
    5. aliases    data_refined    —— 重灌中文别名层（build 清库后需重建）
    6. crosscheck BSData ↔ 库     —— 只读：英文属性一致率 + 真·分歧清单
    7. MFM        check           —— 只读：验证 apply 后分数已收敛到官方

顺序不可乱：build 会 `unlink` 重建整库，所以 apply/aliases 必须排在 build 之后；
crosscheck/check 是只读验证收尾。任一网络环节失败降级为「复用缓存 + 显眼告警」，
build 或关键官方规则恢复失败即中止（下游依赖已恢复的权威规则）。
"""
from __future__ import annotations

import json
import sqlite3
import subprocess
import time
from dataclasses import dataclass, field, replace
from pathlib import Path
from typing import Dict, List, Optional

# unit_zh_detail / data_refined 变动后必须重建 FAISS 才能让 L1 检索层同步的提示。
_L1_SYNC_HINT = (
    "提示：库内容有变动后，需跑 `.venv\\Scripts\\python.exe ingest.py --rebuild` 让 FAISS "
    "L1 检索层同步（黑图书馆 chunk 只在 --rebuild 时注入，例行增量不会刷新）"
)


@dataclass
class UpdateConfig:
    bsdata: Path = Path("db_sources/bsdata")
    csv_dir: Path = Path("db_sources/wahapedia")
    db: Path = Path("db/wh40k.sqlite")
    terms: Path = Path("wiki/terms.json")
    mfm_json: Path = Path("db_sources/mfm/mfm_points.json")
    fp_errata: Path = Path("db_compile/fp_errata_patches.json")
    fp_rules: Path = Path("db_compile/fp_rules_patches.json")
    official_zh_map: Path = Path("db_compile/official_zh_names.json")
    dsl_payloads: Path = Path("dsl_payloads")
    refined: Path = Path("data_refined")
    blacklibrary_cache: Path = Path("db_sources/blacklibrary/units.json")
    blacklibrary_details: Path = Path("db_sources/blacklibrary/details.json")
    manifest: Path = Path("db_sources/downloads/manifest.json")
    categories: tuple = ("warhammer-40000",)
    offline: bool = False        # 跳过全部联网（git pull + mfm fetch + 下载页），复用缓存
    fetch_mfm: bool = True        # 是否联网重抓 MFM（offline 时强制 False）
    check_downloads: bool = True  # 是否监控官方下载页版本（offline 时强制 False）
    # A staged legacy manifest or ordered revision envelope; None preserves the
    # reviewed built-in manifest. This selects inputs, never publishes assets.
    source_reconcile_manifest: Optional[Path] = None
    historical_mfm_snapshot: Optional[Path] = None
    # Build-scoped explicit bootstrap. The outer wrapper pins this independently
    # before the critical source stage; existing UPDATE callers remain unchanged.
    source_reconcile_bootstrap_manifest: Optional[Path] = None


@dataclass
class StageResult:
    name: str
    ok: bool
    summary: str
    detail: Dict = field(default_factory=dict)
    warning: Optional[str] = None


@dataclass
class UpdateReport:
    stages: List[StageResult] = field(default_factory=list)
    aborted_at: Optional[str] = None

    def add(self, stage: StageResult) -> StageResult:
        self.stages.append(stage)
        return stage

    @property
    def ok(self) -> bool:
        return self.aborted_at is None and all(s.ok for s in self.stages)


def _banner(idx: int, total: int, title: str) -> None:
    print(f"\n[{idx}/{total}] {title}", flush=True)


def _git(bsdata: Path, *args: str) -> subprocess.CompletedProcess:
    """在 BSData 检出目录里跑 git（继承环境代理，git-https 走 Clash）。"""
    return subprocess.run(
        ["git", "-C", str(bsdata), *args],
        capture_output=True, text=True, timeout=180)


def _writes_db(fn):
    """标记：该阶段**会往 db 写东西** ⇒ build 清库后必须补跑。

    `_RESTORE_STAGES` 由这个标记从 `_PIPELINE` 派生（审查 R2-M4），不再是人工副本。
    从前那份副本靠三条逐一点名的测试盯着（fp_errata 先于 mfm_apply 等），但**没有**
    「_PIPELINE 里所有写库层都必须出现在 _RESTORE_STAGES 里」的通用断言——将来新增
    一个写库层只挂 _PIPELINE，build 之后那一层就**静默不恢复**，正是注释里说的
    「单独 build 静默留下降级库」那把脚枪换了个入口。现在结构上不可能漏，顺序也自动一致。

    注意 `stage_build` 自己不打这个标记：它就是那个清库重建的动作，restore 跑在它之后。
    """
    fn.writes_db = True
    return fn


def stage_bsdata_pull(cfg: UpdateConfig) -> StageResult:
    """git pull BSData（--ff-only，避免意外 merge）。失败降级：用现有检出继续。"""
    if cfg.offline:
        return StageResult("bsdata_pull", True, "离线：跳过 git pull，用现有检出")
    if not (cfg.bsdata / ".git").exists():
        return StageResult("bsdata_pull", True,
                           f"跳过（{cfg.bsdata} 非 git 检出，用现有文件）",
                           warning="BSData 不是 git 仓库，无法自动刷新")
    try:
        before = _git(cfg.bsdata, "rev-parse", "--short", "HEAD").stdout.strip()
        pull = _git(cfg.bsdata, "pull", "--ff-only")
        after = _git(cfg.bsdata, "rev-parse", "--short", "HEAD").stdout.strip()
        if pull.returncode != 0:
            return StageResult(
                "bsdata_pull", True,
                f"pull 失败，沿用本地 {before}",
                detail={"before": before, "stderr": pull.stderr.strip()[:200]},
                warning=f"git pull 非零退出：{pull.stderr.strip()[:120]}")
        moved = before != after
        return StageResult(
            "bsdata_pull", True,
            f"{before} → {after}" + ("（有更新）" if moved else "（已是最新）"),
            detail={"before": before, "after": after, "updated": moved})
    except (subprocess.TimeoutExpired, OSError) as e:
        return StageResult("bsdata_pull", True, "git pull 超时/异常，沿用本地检出",
                           warning=f"{type(e).__name__}: {e}")


def stage_mfm_fetch(cfg: UpdateConfig) -> StageResult:
    """联网抓官方 MFM → mfm_points.json。offline / --no-fetch-mfm 时复用缓存。"""
    if cfg.offline or not cfg.fetch_mfm:
        if not cfg.mfm_json.exists():
            return StageResult("mfm_fetch", False,
                               f"离线但 {cfg.mfm_json} 不存在——无法 apply",
                               warning="需先联网跑一次 update 生成 MFM 缓存")
        data = json.loads(cfg.mfm_json.read_text(encoding="utf-8"))
        return StageResult("mfm_fetch", True,
                           f"复用缓存（抓取于 {data.get('fetched_at')}）",
                           detail={"fetched_at": data.get("fetched_at"),
                                   "cached": True})
    from db_compile.mfm_sync import fetch_cache
    try:
        data = fetch_cache(cfg.mfm_json)
        n = sum(len(v) for v in data.values())
        return StageResult("mfm_fetch", True,
                           f"抓取 {len(data)} 阵营 / {n} 条分数",
                           detail={"factions": len(data), "rows": n})
    except Exception as e:  # 网络瞬断：降级复用缓存（若有）
        if cfg.mfm_json.exists():
            data = json.loads(cfg.mfm_json.read_text(encoding="utf-8"))
            return StageResult(
                "mfm_fetch", True,
                f"抓取失败，复用缓存（抓取于 {data.get('fetched_at')}）",
                warning=f"MFM 抓取失败：{type(e).__name__}: {e}")
        return StageResult("mfm_fetch", False,
                           "MFM 抓取失败且无缓存——无法 apply",
                           warning=f"{type(e).__name__}: {e}")


def stage_build(cfg: UpdateConfig) -> StageResult:
    """从 Wahapedia CSV 重建整库（清空覆盖）。失败 → 中止整条管线。"""
    from db_compile.build import build_database
    history = ({"historical_mfm_snapshot": cfg.historical_mfm_snapshot}
               if cfg.historical_mfm_snapshot is not None else {})
    rep = build_database(cfg.csv_dir, cfg.db, cfg.terms, **history)
    return build_stage_result(cfg, rep)


def build_stage_result(cfg: UpdateConfig, rep) -> StageResult:
    """Describe the CSV build report for both update entry points."""
    if not rep.row_counts:
        return StageResult("build", False,
                           f"重建 0 行——检查 {cfg.csv_dir} 是否有 CSV",
                           detail={"missing_csv": rep.missing_csv})
    warnings = []
    if rep.historical_prices.get("status") == "unavailable":
        warnings.append("Reviewed historical MFM raw evidence unavailable; historical prices not restored")
    if rep.missing_csv:
        warnings.append(f"缺 CSV：{', '.join(rep.missing_csv)}")
    if rep.skipped:
        warnings.append("缺 id 跳过行数：" + "，".join(
            f"{k} {v}" for k, v in rep.skipped.items()))
    # CSV 解析对账：解析行数 ≠ 文件真实条目数 = 上游换了版式，行正在被静默合并/丢弃。
    # 这条必须走 warning 而不是只留在 detail 里——`build` 子命令自己会打印对账，但
    # 整条 update 管线只显示 summary+warning，不吼就等于没这个门（Stratagems 那条
    # 裸换行当初就是这样静默换来「多一条垃圾行、少一条真战略」）。
    bad = rep.unreconciled()
    if bad:
        warnings.append("CSV 解析对账不平：" + "，".join(
            f"{n} 解析 {a['parsed_rows']} vs 真实 {a['expected_rows']}"
            for n, a in sorted(bad.items())))
    return StageResult(
        "build", True,
        "重建 " + "，".join(f"{k} {v}" for k, v in rep.row_counts.items()),
        detail={"row_counts": rep.row_counts, "missing_csv": rep.missing_csv,
                "skipped": rep.skipped, "csv_unreconciled": bad,
                "historical_prices": rep.historical_prices},
        warning="；".join(warnings) if warnings else None)


def _load_mfm_factions(mfm_json: Path):
    data = json.loads(mfm_json.read_text(encoding="utf-8"))
    factions = {slug: [tuple(r) for r in rows]
                for slug, rows in data["factions"].items()}
    return factions, data.get("fetched_at")


@_writes_db
def stage_mfm_apply(cfg: UpdateConfig) -> StageResult:
    """把官方 MFM 分数写回 units.points_json（build 之后，否则被覆盖）。"""
    if not cfg.mfm_json.exists():
        return StageResult("mfm_apply", False, f"{cfg.mfm_json} 不存在，跳过 apply")
    from db_compile.mfm import apply_points
    data = json.loads(cfg.mfm_json.read_text(encoding="utf-8"))
    if data.get("source_snapshot"):
        from db_compile.mfm_sync import apply_snapshot
        rep = apply_snapshot(cfg.db, data["source_snapshot"])
        return StageResult("mfm_apply", True,
                           f"官方账本 {rep['official_rows']} 条，分数差异 0", detail=rep)
    factions, fetched_at = _load_mfm_factions(cfg.mfm_json)
    rep = apply_points(cfg.db, factions, fetched_at=fetched_at)
    return StageResult(
        "mfm_apply", True,
        f"匹配 {rep['units_matched']} 单位，更新 {rep['units_updated']} 个",
        detail=rep)


def _source_manifest(cfg):
    if cfg.source_reconcile_manifest is not None:
        return json.loads(cfg.source_reconcile_manifest.read_text(encoding="utf-8"))
    return None


def _legacy_patch_options(cfg):
    from db_compile.source_reconcile import superseding_cells

    connection = getattr(cfg, "_official_connection", None)
    selected = _source_manifest(cfg) if connection is not None else None
    return {"connection": connection,
            "superseding": superseding_cells(connection, selected)
            if selected is not None else {}}


@_writes_db
def stage_fp_errata(cfg: UpdateConfig) -> StageResult:
    """Faction Pack 兵牌级真漂移外科补丁（build 之后，否则被覆盖）。

    库已 ~99% 与官方 11 版重印一致（Wahapedia 已并入勘误），本层只补少数真漂移
    （25 飞机移动 + 3 FW 单位）与 3 个 11 版新单位。缺补丁文件时优雅跳过。
    """
    if not cfg.fp_errata.exists():
        return StageResult("fp_errata", True, f"跳过（{cfg.fp_errata} 不存在）",
                           warning="fp_errata 补丁文件缺失，未补 11 版真漂移")
    from db_compile.fp_errata import apply_from_file, historical_price_warnings
    rep = apply_from_file(cfg.db, cfg.fp_errata, historical_snapshot=cfg.historical_mfm_snapshot,
                          **_legacy_patch_options(cfg))
    warnings = []
    mismatches = len(rep["stat_mismatch"]) + len(rep["weapon_mismatch"])
    if mismatches:
        warnings.append(f"{mismatches} 条补丁库现值既非 from 也非 to，已让路未覆盖"
                        "（上游可能已改，核对 patches.json）")
    warnings.extend(historical_price_warnings(rep))
    return StageResult(
        "fp_errata", True,
        f"属性补丁 应用 {rep['stat_applied']} / 幂等 {rep['stat_already']} / "
        f"让路 {len(rep['stat_mismatch'])}；武器补丁 应用 {rep['weapon_applied']} / "
        f"幂等 {rep['weapon_already']} / 让路 {len(rep['weapon_mismatch'])}；"
        f"新单位 插入 {len(rep['units_inserted'])} / 已存在 {len(rep['units_exist'])}",
        detail=rep, warning="；".join(warnings) or None)


@_writes_db
def stage_fp_rules(cfg: UpdateConfig) -> StageResult:
    """Faction Pack 规则文本真漂移补丁 + name_zh 补齐（build 之后，否则被覆盖）。

    P7 DSL 编码的前置：DSL 必须对着 11 版现行文本。库是混合态（Wahapedia 已滚入
    部分勘误），本层只补 A/B 工作单坐实的真漂移条目。缺补丁文件时优雅跳过。
    """
    if not cfg.fp_rules.exists():
        return StageResult("fp_rules", True, f"跳过（{cfg.fp_rules} 不存在）",
                           warning="fp_rules 补丁文件缺失，规则文本未 11 版化")
    from db_compile.fp_rules import apply_from_file
    rep = apply_from_file(cfg.db, cfg.fp_rules, **_legacy_patch_options(cfg))
    mismatches = (len(rep["text_mismatch"]) + len(rep["name_mismatch"])
                  + len(rep["deact_mismatch"]) + len(rep["ins_mismatch"]))
    warn = None
    if mismatches:
        warn = (f"{mismatches} 条补丁与库现状不符（既非 from 也非 to / 名字不符 / "
                "同名行已存在），已让路未覆盖——上游可能已改，核对 fp_rules_patches.json")
    return StageResult(
        "fp_rules", True,
        f"文本补丁 应用 {rep['text_applied']} / 幂等 {rep['text_already']} / "
        f"让路 {len(rep['text_mismatch'])}；中文名 应用 {rep['name_applied']} / "
        f"幂等 {rep['name_already']} / 让位官方译名 "
        f"{rep.get('name_superseded_by_official', 0)} / "
        f"让路 {len(rep['name_mismatch'])}；"
        f"失效标记 应用 {rep['deact_applied']} / 幂等 {rep['deact_already']}；"
        f"补录插行 应用 {rep['ins_applied']} / 幂等 {rep['ins_already']}",
        detail=rep, warning=warn)


@_writes_db
def stage_source_reconcile(cfg: UpdateConfig) -> StageResult:
    """Restore reviewed official corrections before prices and DSL projections."""
    from db_compile.source_reconcile import apply_patches
    connection = getattr(cfg, "_official_connection", None)
    if cfg.source_reconcile_bootstrap_manifest is not None:
        from db_compile.authority_rebuild import _manifests, _projection_patches
        manifests = _manifests(cfg)
        effective, projections = _projection_patches(manifests, cfg.dsl_payloads)
        bootstrap = apply_patches(cfg.db, manifests[0], connection=connection)
        rep = apply_patches(cfg.db, manifests=effective, connection=connection)
        rep = {**rep, "bootstrap": bootstrap, "derived_projections": sorted(projections)}
    else:
        rep = apply_patches(cfg.db, _source_manifest(cfg), connection=connection)
    return StageResult("source_reconcile", True,
                       f"Official corrections: {rep['applied']} updated, {rep['inserted']} inserted, {rep['already']} current",
                       detail=rep)


@_writes_db
def stage_official_zh(cfg: UpdateConfig) -> StageResult:
    """GW 官方中文名投影（**必须排在 fp_rules 之后**）。

    fp_rules 会用 P7 人工译名填 name_zh，官方译名权威更高（宪法 §6）要盖在它上面；
    顺序反了就是「低权威覆盖高权威」，而两边都是中文名，页面上看不出差别。
    映射文件缺失时优雅跳过并告警——静默跳过等于全库中文名悄悄退回上一层。
    """
    if not cfg.official_zh_map.exists():
        return StageResult("official_zh", True, f"跳过（{cfg.official_zh_map} 不存在）",
                           warning="官方中文映射缺失，战略/强化/分队中文名未升级到官方译名")
    from db_compile.official_zh_apply import apply_official_zh
    rep = apply_official_zh(cfg.db, map_path=cfg.official_zh_map)
    warns = []
    for key, total in rep["missing_ids_total"].items():
        if total:
            warns.append(f"{key} 映射里 {total} 个 id 库内查无此行（映射需重编译）")
    if rep["detachments"]["orphans"]:
        warns.append(f"{len(rep['detachments']['orphans'])} 个容器名库里不存在")
    return StageResult(
        "official_zh", True,
        f"官方中文名：战略 {rep['stratagems']['targeted']}/{rep['stratagems']['db_rows']}"
        f"（顶掉旧译名 {rep['stratagems']['superseded_total']}）、"
        f"强化 {rep['enhancements']['targeted']}/{rep['enhancements']['db_rows']}、"
        f"分队容器 {rep['detachments']['targeted']}/{rep['detachments']['db_containers']}",
        detail=rep, warning="；".join(warns) or None)


@_writes_db
def stage_dsl_apply(cfg: UpdateConfig) -> StageResult:
    """P7 DSL 真源投影（build 之后、fp_rules 之后——指纹要对 11 版化后的文本核）。

    dsl_payloads/*.json 是唯一真源，DB 列只是投影；rebuild 清零后由本阶段补回（评审 F1）。
    """
    if not cfg.dsl_payloads.exists():
        return StageResult("dsl_apply", True, f"跳过（{cfg.dsl_payloads} 不存在）",
                           warning="dsl_payloads 目录缺失，DSL 投影未补")
    from db_compile.dsl_apply import apply_dsl
    rep = apply_dsl(cfg.db, cfg.dsl_payloads)
    warns = []
    if rep["fingerprint_mismatch"]:
        warns.append(f"{len(rep['fingerprint_mismatch'])} 条 DSL 原文指纹不匹配已让路并"
                     "清空旧投影（文本被刷新而 DSL 未重核，需人工复核 dsl_payloads）")
    if rep["skipped"]:
        # 审查 M1：漏投（行不存在/表无投影列）与指纹让路同级显眼，不许躺在 summary 里
        warns.append(f"{len(rep['skipped'])} 条 DSL 投影被跳过："
                     + "；".join(f"{s['table']}:{s['id']}（{s['reason']}）"
                                 for s in rep["skipped"][:5]))
    warn = "；".join(warns) or None
    return StageResult(
        "dsl_apply", True,
        f"DSL 投影 应用 {rep['applied']} / 幂等 {rep['already']} / "
        f"指纹让路 {len(rep['fingerprint_mismatch'])} / 跳过 {len(rep['skipped'])}"
        f"（encoded {rep['by_status']['encoded']} / partial {rep['by_status']['partial']}"
        f" / not_modeled {rep['by_status']['not_modeled']}）",
        detail=rep, warning=warn)


@_writes_db
def stage_aliases(cfg: UpdateConfig) -> StageResult:
    """从 data_refined 双语标题重灌中文别名层（build 清库后需重建）。"""
    from db_compile.aliases import populate_aliases
    rep = populate_aliases(cfg.db, cfg.refined)
    return StageResult(
        "aliases", True,
        f"提取 {rep['harvested']} 双语对，匹配 {rep['matched']}，"
        f"未匹配 {rep['unmatched']}，碰撞跳过 {rep['collided']}",
        detail=rep,
        warning=(f"{rep['collided']} 个中文别名碰撞（同名映射不同单位，保留首个）"
                 if rep['collided'] else None))


@_writes_db
def stage_aliases_blackforum(cfg: UpdateConfig) -> StageResult:
    """从黑图书馆开放 API 补中英别名（build 清库后需重灌）。offline/抓取失败复用缓存。"""
    from db_compile.aliases import populate_blackforum_aliases
    from db_compile.blacklibrary import load_or_fetch_units, units_to_pairs
    units, source = load_or_fetch_units(cfg.blacklibrary_cache, offline=cfg.offline)
    if not units:
        return StageResult("aliases_blackforum", True, f"无单位数据（{source}），跳过",
                           warning="黑图书馆无缓存且离线，本次不补 blackforum 别名")
    # Preserve previously verified spellings when the community source renames
    # or removes a card. History comes first so a refresh cannot silently retarget
    # an existing unqualified alias to a different faction's similarly named unit.
    history_path = cfg.blacklibrary_cache.with_name("aliases_history.json")
    history = []
    if history_path.exists():
        payload = json.loads(history_path.read_text(encoding="utf-8"))
        history = payload["pairs"]
        if not isinstance(history, list) or any(
                not isinstance(pair, list) or len(pair) != 2
                or any(not isinstance(value, str) for value in pair) for pair in history):
            raise ValueError("Malformed Black Library alias history")
    rep = populate_blackforum_aliases(cfg.db, history + units_to_pairs(units))
    return StageResult(
        "aliases_blackforum", True,
        f"{source}：{len(units)} 单位 → 写入 {rep['matched']} 别名"
        f"（无英文跳过 {rep['skipped_no_en']}、未匹配 {rep['unmatched']}、"
        f"碰撞跳过 {rep['collided']}）",
        detail={**rep, "source": source},
        warning=(f"{rep['collided']} 个中文别名碰撞（同名映射不同单位，保留首个）"
                 if rep['collided'] else None))


@_writes_db
def stage_aliases_community(cfg: UpdateConfig) -> StageResult:
    """人工策划的社区俗名层（激素虫=刀虫、阿巴顿=大掠夺者阿巴顿），build 清库后重灌。"""
    from db_compile.community_aliases import populate_community_aliases
    rep = populate_community_aliases(cfg.db)
    return StageResult(
        "aliases_community", True,
        f"社区俗名 {rep['total']} 条，匹配 {rep['matched']}，未匹配 {rep['unmatched']}",
        detail=rep)


@_writes_db
def stage_zh_details(cfg: UpdateConfig) -> StageResult:
    """黑图书馆中文原生 datasheet 入库（build 清库后重灌）：填 units.name_zh + unit_zh_detail 表。

    从缓存 details.json 灌（detail 抓取慢，不进周更；刷新走 fetch_blacklibrary_details.py）。
    英文=权威真值不动，本表是叠加的中文内容层。
    """
    from db_compile.blacklibrary import (apply_unit_name_overrides, fill_name_zh,
                                         load_details, load_or_fetch_units,
                                         populate_zh_details)
    from db_compile.source_archive import project_deleted_details
    units, _ = load_or_fetch_units(cfg.blacklibrary_cache, offline=cfg.offline)
    name_rep = fill_name_zh(cfg.db, units) if units else {"filled": 0}
    # 黑图没收录的现役单位（新品/改名）走人工译名真源，优先级最高
    ov_rep = apply_unit_name_overrides(cfg.db)
    details = load_details(cfg.blacklibrary_details)
    if not details:
        return StageResult("zh_details", True,
                           f"填 name_zh {name_rep['filled']}"
                           f"（人工译名 {ov_rep['filled']} 行）；无 details 缓存，跳过中文表",
                           warning="details.json 缺失，中文 datasheet 层未灌")
    det_rep = populate_zh_details(cfg.db, details)
    archive_rep = project_deleted_details(cfg.db, details=details,
                                          cache_path=cfg.blacklibrary_details)
    return StageResult(
        "zh_details", True,
        f"填 name_zh {name_rep['filled']}（人工译名 {ov_rep['filled']} 行）；"
        f"unit_zh_detail 入库 {det_rep['matched']}（无匹配 {det_rep['unmatched']}）；"
        f"历史源归档 {archive_rep['archived']}（非现行兵牌/点数）",
        detail={**det_rep, "name_zh_filled": name_rep["filled"],
                "overrides": ov_rep, "source_archive": archive_rep})


@_writes_db
def stage_retired_aliases(cfg: UpdateConfig) -> StageResult:
    """Restore reviewed identity aliases after source retirement and clean names."""
    from db_compile.retired_aliases import apply_retired_identity_projection

    rep = apply_retired_identity_projection(cfg.db)
    return StageResult(
        "retired_aliases", True,
        f"恢复退役来源的单位别名 {rep['inserted']}（清理旧投影 {rep['deleted']}，"
        f"显示名清理 {rep['name_changes'] + rep['detail_name_changes']}）",
        detail=rep,
        warning=("未确认目标单位：" + "、".join(rep["unmatched"]) if rep["unmatched"] else None),
    )


@_writes_db
def stage_f3_reviewed_zh_projection(cfg: UpdateConfig) -> StageResult:
    """Restore the reviewed Chinese names and exact alias rows after source import."""
    from db_compile.f3_reviewed_zh import apply_reviewed_zh_projection

    rep = apply_reviewed_zh_projection(cfg.db)
    drift_ids = sorted({row["id"] for row in rep["drift"]})
    return StageResult(
        "f3_reviewed_zh_projection", True,
        f"Restored {rep['name_changes']} Chinese names and {rep['inserted']} aliases, "
        f"removed {rep['deleted']} reviewed marker aliases",
        detail=rep,
        warning=(f"Skipped {rep['drift_count']} F3 rulings with drift: " + ", ".join(drift_ids)
                 if drift_ids else None),
    )


@_writes_db
def stage_zh_weapons(cfg: UpdateConfig) -> StageResult:
    """中文武器名投影：黑图中文兵牌 × 库内英文武器，按数值指纹离线配对落 weapons.name_zh。

    必须排在 zh_details 之后（吃它的产物）。整列是投影，每次重建；人工译名走
    db_compile/zh_weapon_overrides.json（git 真源）在最后叠加。
    """
    from db_compile.zh_weapons import (build_keyword_glossary,
                                       build_zh_weapon_names, coverage_report,
                                       leftover_radicals)
    rep = build_zh_weapon_names(
        cfg.db, history_path=cfg.blacklibrary_details.with_name("weapon_names_history.json"))
    kw = build_keyword_glossary(cfg.db)
    cov = coverage_report(cfg.db)
    left = leftover_radicals(cfg.db)
    warnings = []
    if left:
        warnings.append(f"归一后仍残留部首兼容字 {left} —— 需在 zh_weapons._RADICAL_FALLBACK 补对照")
    english = rep["reviewed_weapon_profiles_english"]
    if english:
        warnings.append(f"{len(english)} 个修订武器侧写保留英文：" + "、".join(english))
    return StageResult(
        "zh_weapons", True,
        f"中文武器名 {cov['all'][0]}/{cov['all'][1]}（现役 {cov['current'][0]}/"
        f"{cov['current'][1]}）：指纹配对 {rep['paired_direct']}、术语表 "
        f"{rep['paired_glossary']}、人工 {rep['overrides_applied']}、"
        f"撞名撤回 {rep['dropped_by_dedupe']}；USR 关键词表 {kw['terms']} 条",
        warning=" | ".join(warnings) or None, detail={**rep, "coverage": cov})


def stage_crosscheck(cfg: UpdateConfig) -> StageResult:
    """只读：BSData ↔ Wahapedia 英文属性交叉校验。"""
    from db_compile.crosscheck import run
    rep = run(cfg.bsdata, cfg.db)
    return StageResult(
        "crosscheck", True,
        f"同名匹配 {rep.matched} ({rep.match_rate}%)，属性一致 {rep.agreed} "
        f"({rep.agreement_rate}%)，真分歧 {len(rep.discrepancies)}",
        detail={"matched": rep.matched, "agreement_rate": rep.agreement_rate,
                "discrepancies": rep.discrepancies,
                "duplicated_names": rep.duplicated_names,
                "skipped_files": rep.skipped_files},
        warning=(f"{len(rep.skipped_files)} 个 .cat 解析失败，未进比对池："
                 + "; ".join(s["path"] for s in rep.skipped_files))
        if rep.skipped_files else None)


# 「可比条数」健康下限：正常全库对账约 1200+ 条，跌破即怀疑解析器断裂/缓存被清空，
# 此时 diffs 为空是「没得比」而非「已对齐」——禁止据此报捷（gnhf 审查模块 4 H2：
# 构造全空缓存曾得到「可比 0（已完全对齐官方）」的全绿谎言）。
_MFM_MIN_COMPARED = 1000


def stage_mfm_check(cfg: UpdateConfig) -> StageResult:
    """只读：验证 apply 后库内分数已收敛到官方 MFM。"""
    if not cfg.mfm_json.exists():
        return StageResult("mfm_check", True, "无 MFM 缓存，跳过校验")
    from db_compile.mfm import check_points
    factions, _ = _load_mfm_factions(cfg.mfm_json)
    rep = check_points(cfg.db, factions)
    pct = round(rep["agree"] / rep["compared"] * 100, 1) if rep["compared"] else 0
    unparsed = rep.get("db_unparsed") or []
    too_few = rep["compared"] < _MFM_MIN_COMPARED
    ok = len(rep["diffs"]) == 0 and not too_few and not unparsed
    warnings = []
    if rep["diffs"]:
        warnings.append(f"{len(rep['diffs'])} 条分数未收敛到官方")
    if too_few:
        warnings.append(f"可比条数异常低（{rep['compared']} < {_MFM_MIN_COMPARED}）："
                        "解析器可能已断或缓存被清，不能据此判定对齐")
    if unparsed:
        warnings.append(f"{len(unparsed)} 个单位 points_json 为 NULL/损坏未参与对账"
                        f"（如 {', '.join(unparsed[:3])}），需查层序/补丁")
    return StageResult(
        "mfm_check", True,
        f"可比 {rep['compared']}，一致 {rep['agree']} ({pct}%)，过期 {len(rep['diffs'])}"
        + ("（已完全对齐官方）" if ok else "（未确认对齐，见 warning）"),
        detail={"compared": rep["compared"], "agree": rep["agree"],
                "diffs": rep["diffs"], "db_unparsed": unparsed},
        warning="；".join(warnings) if warnings else None)


def stage_downloads_check(cfg: UpdateConfig) -> StageResult:
    """只读：监控官方下载页 rules PDF 版本变化。缺 3.11/scrapling 优雅降级。"""
    if cfg.offline or not cfg.check_downloads:
        return StageResult("downloads_check", True, "离线/关闭：跳过下载页监控")
    from db_compile.downloads import check, summarize
    try:
        rep = check(cfg.manifest, cfg.categories)
    except RuntimeError as e:  # 无 3.11/scrapling/渲染失败：非关键，告警跳过
        return StageResult("downloads_check", True, "跳过（渲染环境不可用）",
                           warning=f"下载页监控需 3.11+scrapling：{e}")
    if rep.get("no_baseline"):
        return StageResult("downloads_check", True,
                           "无基线，跳过（先跑 `downloads --harvest` 建基线）")
    t = summarize(rep)
    changes = t["added"] + t["changed"] + t["removed"]
    ok_fresh = changes == 0
    return StageResult(
        "downloads_check", True,
        (f"官方下载页全部对齐（{t['unchanged']} 文档）"
         if ok_fresh else
         f"官方有更新：新增 {t['added']} / 改版 {t['changed']} / 下架 {t['removed']}"),
        detail=t,
        warning=None if ok_fresh else
        "官方 PDF 有变化——跑 `downloads --check` 看详情、`--harvest` 刷基线")


@_writes_db
def stage_f4_custodes_history(cfg: UpdateConfig) -> StageResult:
    from db_compile.f4_custodes_history import apply_history

    count = apply_history(cfg.db)
    return StageResult("f4_custodes_history", True, f"Custodes history decisions: {count}",
                       detail={"decisions": count})


# (阶段编号, 标题, 函数, 是否关键——失败即中止)
_PIPELINE = [
    ("BSData git pull", stage_bsdata_pull, False),
    ("MFM 抓取（官方现行分数）", stage_mfm_fetch, False),
    ("重建整库（Wahapedia CSV → sqlite）", stage_build, True),
    # fp_errata 必须先于 mfm_apply：它插入的 11 版新单位（fpe_* 兽人三件）
    # points_json 为 NULL，靠随后的 mfm_apply 定价。反过来跑，每次重建后这些
    # 单位点数归 NULL 且三道校验全静默（gnhf 审查模块 4 H1，DB 副本复现）。
    ("补 Faction Pack 11 版真漂移", stage_fp_errata, False),
    ("补 Faction Pack 规则文本真漂移", stage_fp_rules, False),
    ("Restore reviewed official source corrections", stage_source_reconcile, True),
    # fp_rules can insert enhancements. Apply MFM afterwards so newly restored
    # rows receive current official prices instead of frozen patch-file costs.
    ("应用官方 MFM 分数", stage_mfm_apply, False),
    ("叠 GW 官方中文名层", stage_official_zh, False),
    ("投影 P7 DSL 真源", stage_dsl_apply, False),
    ("重灌中文别名层", stage_aliases, False),
    ("补黑图书馆中英别名", stage_aliases_blackforum, False),
    ("补社区俗名层", stage_aliases_community, False),
    ("灌黑图书馆中文 datasheet 层", stage_zh_details, False),
    ("恢复退休身份别名", stage_retired_aliases, False),
    ("配中文武器名（数值指纹）", stage_zh_weapons, False),
    ("Restore F3 reviewed Chinese names and aliases", stage_f3_reviewed_zh_projection, False),
    ("Restore F4 reviewed Custodes history", stage_f4_custodes_history, True),
    ("交叉校验 BSData ↔ 库", stage_crosscheck, False),
    ("校验分数收敛", stage_mfm_check, False),
    ("监控官方下载页版本", stage_downloads_check, False),
]


# build 会 unlink 重建整库，清掉官方 MFM 分数/别名/中文层。这些恢复阶段用本地缓存把它们
# 补回来（离线可跑），是「单独 build 后必须补跑」的那批。
#
# **从 _PIPELINE 派生，不是人工副本**（审查 R2-M4）：凡是打了 @_writes_db 的阶段自动进来，
# 顺序也自动与 _PIPELINE 一致——所以下面这些关键层序是**结构保证**而非靠人记：
#   · fp_errata 先于 mfm_apply（先插 fpe_* 新单位，再定价；反过来点数永久 NULL 且三道校验全静默）
#   · official_zh 后于 fp_rules（宪法 §6 官方中文名要盖在 P7 人工译名之上）
# 新增写库层时只要打上 @_writes_db 就同时进两条管线，漏挂 restore 这条路已经堵死。
# Keep the legacy (title, function) pairs; restore looks up criticality from
# _PIPELINE so both entry points share the same failure policy.
_RESTORE_STAGES = [(title, fn) for (title, fn, _critical) in _PIPELINE
                   if getattr(fn, "writes_db", False)]


def restore_authority_layers(cfg: UpdateConfig) -> UpdateReport:
    """build 清库后用本地缓存补回官方分数/别名/中文层，避免留下降级库（防呆）。

    强制离线：只用本地缓存，不联网。供 `db_compile build` CLI 在重建后自动补跑，
    杜绝「单独跑 build 静默把官方分回退成 Wahapedia 旧值并清空别名」这一脚枪。

    The legacy Faction Pack stages and reviewed source reconciliation commit
    together. Downstream projections run after that transaction finishes.
    """
    critical_stages = {fn for _, fn, critical in _PIPELINE if critical}
    stages = [(title, fn, fn in critical_stages) for title, fn in _RESTORE_STAGES]
    report = _run_stages(replace(cfg, offline=True), stages, restoring=True)
    if report.ok:
        print("\n" + _L1_SYNC_HINT, flush=True)
    return report


def _run_stages(cfg, stages, *, restoring=False):
    report = UpdateReport()
    connection = None
    groups_legacy_writes = any(fn.__name__ == "stage_source_reconcile" for _, fn, _ in stages)
    try:
        for idx, (title, fn, critical) in enumerate(stages, 1):
            _banner(idx, len(stages), title)
            name = fn.__name__
            finishes_official = name == "stage_source_reconcile"
            starts_official = (groups_legacy_writes and connection is None
                               and name in {"stage_fp_errata", "stage_fp_rules"})
            preparing_official = starts_official or (connection is not None and not finishes_official)
            savepoint = False
            try:
                if starts_official:
                    connection = sqlite3.connect(cfg.db.resolve().as_uri() + "?mode=rw", uri=True)
                    connection.execute("BEGIN IMMEDIATE")
                    cfg._official_connection = connection
                if preparing_official:
                    connection.execute("SAVEPOINT official_stage")
                    savepoint = True
                    preparing_official = False
                res = fn(cfg)
                if finishes_official and connection is not None and res.ok:
                    connection.commit()
            except Exception as e:
                # SQLite can discard the transaction and every savepoint itself.
                if connection is not None and not preparing_official and not connection.in_transaction:
                    raise
                if savepoint:
                    try:
                        connection.execute("ROLLBACK TO official_stage")
                        connection.execute("RELEASE official_stage")
                    except sqlite3.Error as cleanup_error:
                        raise e from cleanup_error
                res = StageResult(name, False, f"未预期异常：{type(e).__name__}: {e}")
            else:
                if savepoint:
                    if not res.ok:
                        connection.execute("ROLLBACK TO official_stage")
                    connection.execute("RELEASE official_stage")
            if finishes_official and connection is not None:
                connection.close()
                connection = None
                del cfg._official_connection
            report.add(res)
            mark = "✅" if res.ok else "❌"
            print(f"    {mark} {res.summary}", flush=True)
            if res.warning:
                print(f"    ⚠️  {res.warning}", flush=True)
            if (critical or preparing_official or savepoint) and not res.ok:
                report.aborted_at = res.name
                message = (f"Critical restoration stage [{res.name}] failed; downstream stages stopped."
                           if restoring else f"关键阶段 [{res.name}] 失败——中止（下游依赖重建后的库）")
                print("\n" + message, flush=True)
                break
    finally:
        if connection is not None:
            connection.close()
    return report


def run_update(cfg: UpdateConfig) -> UpdateReport:
    """按序执行整条刷新管线，返回结构化报告。关键阶段失败即中止。"""
    t0 = time.time()
    report = _run_stages(replace(cfg), _PIPELINE)
    print(f"\n耗时 {time.time() - t0:.1f}s"
          + ("  管线全绿 ✅" if report.ok else "  有阶段未通过 ⚠️"), flush=True)
    if report.ok:
        print(_L1_SYNC_HINT, flush=True)
    return report
