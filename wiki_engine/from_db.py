"""wiki_engine/from_db.py — 从官方结构库 db/wh40k.sqlite 渲染单位 wiki 页。

与 synthesize（LLM 从 PDF 合成）互补：本模块**所有游戏数值与武器关键词取自官方结构表**
（units/models/weapons/abilities/points_json，已同步官方 MFM + 11 版），
数值与官网一致 by construction。

中文分两层，别混：
  · **武器关键词**（技能列）走 `zh_keyword_glossary`＝**GW 官方简体中文**（2026-07-26 起）。
    此前用黑图书馆的技能串，实测有三类偏差：用词非官方（反载具 vs 官方针对载具）、
    词条本身就错（Power fist 挂「毁灭伤害」）、甚至混进译者批注。已弃用。
  · **单位名 / 武器名 / 技能正文**仍取 unit_zh_detail（黑图书馆层，唯一的中文来源），
    其数值不覆盖官方——有漂移时官方值胜出并记日志。

识别到的 USR/关键词输出成裸 [[label]]，交给 crosslinks.canonicalize_known_terms
落成 [[core-rules/…|label]] 可点链接；表格单元格内的 wikilink 竖线转义成 \\|
避免与表格列分隔符冲突。无 unit_zh_detail 的单位退回官方英文数据卡（数值仍准）。

CLI：python -m wiki_engine.from_db [--faction ORK] [--db …] [--wiki wiki]
"""
from __future__ import annotations

import argparse
import json
import re
import sqlite3
from pathlib import Path
from typing import Dict, List, Optional, Tuple

from wiki_engine._io import (atomic_write_text, load_gen_hashes,
                             save_gen_hashes, text_sha256)
from wiki_engine.crosslinks import _resolve_known_alias, canonicalize_known_terms, escape_table_pipes
from wiki_engine.models import FACTION_NAMES, WikiPage, WikiPageFrontmatter, slugify

# 官方 faction_id → wiki 中文目录名。补齐 FACTION_NAMES 未覆盖的 4 个；
# ORK 覆写为社区惯用「兽人」（与既有 wiki 目录一致，FACTION_NAMES 作「欧克蛮人」）。
FACTION_DIRS: Dict[str, str] = {
    **FACTION_NAMES,
    "ORK": "兽人",
    "AM": "星界军", "LoV": "灰暗联盟", "TYR": "泰伦虫族", "UN": "无阵营工事",
}

_EMPTY_INVULN = {None, "", "-", "—", "N/A", "n/a"}


# ── unit_zh_detail 解析（中文翻译层）────────────────────────────────────


def _wkey(a, s, ap, d) -> Tuple[str, str, str, str]:
    return (str(a), str(s), str(ap), str(d))


def _zh_weapons_indices(raw):
    """Legacy unit-page names for profiles unaffected by reviewed amendments."""
    ranged, melee, collisions = {}, {}, []
    for group, rows in raw.items():
        is_melee = "近战" in group
        target = melee if is_melee else ranged
        ambiguous = set()
        for w in rows or []:
            key = _wkey(w.get("攻击次数"), w.get("造伤"), w.get("破甲"), w.get("伤害"))
            name = w.get("name")
            if key in target and target[key] != name:
                ambiguous.add(key)
            target[key] = name
        for key in sorted(ambiguous):
            collisions.append({"kind": "weapon_name_collision", "side": "近战" if is_melee else "射击",
                               "statline": "/".join(key)})
            del target[key]
    return ranged, melee, collisions

def _flatten_zh_ability(ab: dict) -> Tuple[str, str]:
    """zh abilities_json 单条 → (显示名, 正文)。"""
    prefix = ab.get("name", "") if isinstance(ab, dict) else ""
    texts: List[str] = []
    for blk in (ab.get("content") if isinstance(ab, dict) else None) or []:
        if not isinstance(blk, dict):
            continue
        for c in blk.get("content") or []:
            t = (c.get("text") or "").strip() if isinstance(c, dict) else ""
            if t:
                texts.append(t)
    return prefix, "".join(texts)


_KY_TAG_RE = re.compile(r"</?ky>")


def _clean_desc(desc: str) -> str:
    """剥 <ky>…</ky> 标签 + 归一空白——用于展示与 frontmatter points 键，
    防标签原样泄漏进 YAML 键（模块 6 F5）。"""
    return _KY_TAG_RE.sub("", desc or "").strip()


def _zh_model_desc(desc: str) -> str:
    """'3 models' → '3个模型'；保留档位语境（'(Assigned Agent)' 等）不塌缩，剥 <ky> 标签。

    AoI 15 单位同一模型数有多档价（'1 model' 110 / '1 model (Assigned Agent)' 125 /
    '1 model (AGENTS OF THE IMPERIUM Detachment)' …），前缀匹配整体替换会把三档全渲成
    「1个模型」——读者无法知道哪个价对应哪种编制（模块 6 F5）。此处保留档位尾串。
    """
    clean = _clean_desc(desc)
    m = re.match(r"(\d+)\s*models?\b(.*)$", clean, re.IGNORECASE)
    if not m:
        return clean
    suffix = m.group(2).strip()
    return "{}个模型{}".format(m.group(1), " " + suffix if suffix else "")


# 黑图技能正文里的旧译名 → GW 官方译名。**只处理带数值门槛的词条形态**：
# 实测「横扫」出现在武器名里（利爪横扫 / 长枪-横扫 / 骑枪-横扫，102 页）、
# 「悬浮死神」是技能名——无参形态一律不动，盲替会把武器和技能改名。
# 无参旧译名已作为别名可检索，读者搜哪个都找得到。
# 门槛里的加号**半角全角都有**：黑图正文混用 `4+` 与 `4＋`（U+FF0B）。只认半角会漏一部分，
# 而漏掉的那几处和改好的看起来一模一样——不逐条对账根本发现不了。
_PLUS = r"(\s*\d[+＋])"
_OFFICIAL_TERM_RULES = [
    (re.compile("不知疼痛" + _PLUS), r"不觉疼痛\1"),
    (re.compile("反载具" + _PLUS), r"针对载具\1"),
    (re.compile("反步兵" + _PLUS), r"针对步兵\1"),
    (re.compile("反巨兽" + _PLUS), r"针对怪物\1"),   # 黑图「巨兽」＝官方 MONSTER
    (re.compile("反怪物" + _PLUS), r"针对怪物\1"),
]


def official_terms(text: str) -> str:
    """技能正文里的词条用旧译名 → 官方译名（其余原样）。"""
    out = text or ""
    for pat, rep in _OFFICIAL_TERM_RULES:
        out = pat.sub(rep, out)
    return out


def _wrap(label: str) -> str:
    """已知 USR/核心术语 → 裸 [[label]]（交 canonicalize 落 core-rules 链接）；
    无法解析的保持纯文本，避免制造断链。"""
    label = (label or "").strip()
    return "[[{}]]".format(label) if label and _resolve_known_alias(label) else label


# ── 一致性护栏 ─────────────────────────────────────────────────────────

def check_drift(models, zstats) -> List[Dict]:
    """官方结构表 vs 黑图书馆中文层的属性漂移检测（官方值渲染，漂移仅记录披露）。

    模型行按下标对齐——多模型单位（如 Ghazghkull 两行）中文层顺序若与官方不同会误报，
    故仅在两侧模型数一致时逐行比对，否则整单跳过属性漂移（保守，不误报）。
    """
    drift: List[Dict] = []
    if len(models) != len(zstats):
        return drift
    for i, m in enumerate(models):
        z = zstats[i]
        if not isinstance(z, dict):
            continue
        for off_k, z_k in [("m", "m"), ("t", "t"), ("sv", "sv"),
                           ("w", "w"), ("ld", "ld"), ("oc", "oc")]:
            ov = re.sub(r'["+\s]', "", str(m[off_k] or ""))
            zv = re.sub(r'["+\s]', "", str(z.get(z_k) or ""))
            if ov and zv and ov != zv:
                drift.append({"kind": "stat", "model": m["name"], "field": off_k,
                              "official": m[off_k], "zh": z.get(z_k)})
    return drift


# ── 渲染 ───────────────────────────────────────────────────────────────

def _fetch_unit(conn, uid):
    conn.row_factory = sqlite3.Row
    u = conn.execute("SELECT * FROM units WHERE id=?", (uid,)).fetchone()
    models = conn.execute("SELECT * FROM models WHERE unit_id=?", (uid,)).fetchall()
    weapons = conn.execute("SELECT * FROM weapons WHERE unit_id=?", (uid,)).fetchall()
    abils = conn.execute(
        "SELECT scope,name_zh,name_en,text_zh FROM abilities WHERE owner_id=? ORDER BY rowid",
        (uid,)).fetchall()
    zd = conn.execute(
        "SELECT stats_json,abilities_json,weapons_json "
        "FROM unit_zh_detail WHERE canonical_id=?", (uid,)).fetchone()
    return u, models, weapons, abils, zd


def load_keyword_zh(conn) -> Dict[str, str]:
    """武器关键词英→中（GW 官方中文，见 db_compile/zh_keyword_overrides.json）。

    老库没有这张表时返回空 dict：技能列退回英文，诚实但不炸。
    """
    try:
        return {en: zh for en, zh in conn.execute(
            "SELECT term_en, term_zh FROM zh_keyword_glossary")}
    except sqlite3.OperationalError:
        return {}


def render_unit(conn, uid: str, faction_zh: str,
                zh_kw: Optional[Dict[str, str]] = None) -> Tuple[WikiPage, List[Dict]]:
    """渲染单个单位为 WikiPage（数值与关键词官方、单位/武器中文名取黑图层）。"""
    zh_kw = load_keyword_zh(conn) if zh_kw is None else zh_kw
    u, models, weapons, abils, zd = _fetch_unit(conn, uid)
    zstats = json.loads(zd["stats_json"]) if zd and zd["stats_json"] else []
    zabils = json.loads(zd["abilities_json"]) if zd and zd["abilities_json"] else []
    from db_compile.source_reconcile import profile_translation_revisions, requires_current_english
    from db_compile.zh_weapons import has_reviewed_weapon_profiles
    stale = profile_translation_revisions(conn, uid).get(uid, ())
    raw_weapons = {}
    if zd and zd["weapons_json"] and "weapons" not in stale and not has_reviewed_weapon_profiles(conn, uid):
        raw_weapons = json.loads(zd["weapons_json"])
    zw_ranged, zw_melee, zw_collisions = _zh_weapons_indices(raw_weapons or {})
    if requires_current_english(conn, uid):
        zabils = []
    else:
        from db_compile.blacklibrary import reviewed_abilities
        projected = reviewed_abilities(conn, uid, zabils)
        if projected is not None:
            zabils = projected
    # Match the web card's completeness rule: a partial community translation
    # must not remove an official ability (e.g. Stonesinger's Support).
    if len(zabils or []) < len(abils):
        zabils = []

    pj = json.loads(u["points_json"] or "{}")
    kw = json.loads(u["keywords_json"] or "{}")
    fetched = (pj.get("mfm") or {}).get("fetched_at", "")
    is_historical = (pj.get("mfm") or {}).get("current") is False
    drift = check_drift(models, zstats) + zw_collisions

    L: List[str] = []
    # 属性表（官方数值 + 中文模型名兜底）
    L += ["## 属性表", "| 模型 | M | T | SV | W | LD | OC |",
          "|---|---|---|---|---|---|---|"]
    model_names: List[str] = []
    for i, m in enumerate(models):
        z = zstats[i] if i < len(zstats) else {}
        mname = (z.get("unitName") if isinstance(z, dict) else None) or m["name"]
        model_names.append(mname)

        def cell(off_val, z_key, unit=""):
            # 官方值优先；官方缺失（-/空，多为 Wahapedia 抽取遗漏）时退回中文层
            if ("stats" not in stale and str(off_val).strip() in _EMPTY_INVULN
                    and isinstance(z, dict) and z.get(z_key)):
                zv = str(z[z_key])
                return zv + unit if unit and not zv.endswith(unit) else zv
            return off_val
        L.append("| {} | {} | {} | {} | {} | {} | {} |".format(
            mname, cell(m["m"], "m", "\""), cell(m["t"], "t"), cell(m["sv"], "sv"),
            cell(m["w"], "w"), cell(m["ld"], "ld"), cell(m["oc"], "oc")))
    # 特殊保护：逐模型渲染——多模型单位各模型豁免可能不同（Ghazghkull 碎骨者萨拉卡 4+
    # / 传奇旗手马卡力 2+），只渲第一个会丢掉后者（模块 6 F6，与官方数据卡不一致）
    invuln_rows = [(model_names[i], str(m["invuln"]).rstrip("+"))
                   for i, m in enumerate(models) if m["invuln"] not in _EMPTY_INVULN]
    if invuln_rows:
        L += ["", "### 特殊保护"]
        distinct_vals = {v for _, v in invuln_rows}
        if len(invuln_rows) == 1 or len(distinct_vals) == 1:
            L.append("- {}+".format(invuln_rows[0][1]))
        else:
            for nm, v in invuln_rows:
                L.append("- {}：{}+".format(nm, v))

    # 武器（官方侧写 + 中文名/技能兜底，USR 裸链）
    def wrows(rows, melee):
        hdr = "WS" if melee else "BS"
        out = ["| 武器 | 射程 | A | {} | S | AP | D | 技能 |".format(hdr),
               "|---|---|---|---|---|---|---|---|"]
        names = zw_melee if melee else zw_ranged
        for w in rows:
            legacy_name = names.get(_wkey(w["a"], w["s"], w["ap"], w["d"]))
            name = legacy_name or w["name_zh"] or w["name_en"]
            rng = "近战" if melee else "{}\"".format(w["range"])
            bs = "{}+".format(w["bs_ws"]) if str(w["bs_ws"]).isdigit() else w["bs_ws"]
            # 技能列一律走**官方关键词 + 官方中文词表**，不再用黑图的技能串。
            # 为什么（2026-07-26 实测）：黑图那串是十版中文，与 11 版官方数据卡有三类偏差
            #   ① 用词非官方：「反载具4+/反巨兽4+」，官方是「针对载具4+/针对怪物4+」
            #   ② 词条本身就错：Power fist 挂「毁灭伤害」、Boltgun 挂「突击」
            #   ③ 甚至混进译者批注：有一条写着「注：中文4+英文3+以英文为准」
            # 只有 10 把武器是「黑图有、官方无」，且样例全属②③——丢掉它是纠错不是丢数据。
            kj = json.loads(w["keywords_json"]) if w["keywords_json"] else []
            # keywords_json 常是 ["a, b, c"] 单串——拆开逐个译再包链
            flat = []
            for item in kj:
                flat += [p.strip() for p in str(item).split(",") if p.strip()]
            skills = "，".join(_wrap(zh_kw.get(s.upper(), s)) for s in flat) or "—"
            out.append("| {} | {} | {} | {} | {} | {} | {} | {} |".format(
                name, rng, w["a"], bs, w["s"], w["ap"], w["d"], skills))
        return out
    ranged = [w for w in weapons if str(w["range"]).lower() != "melee"]
    melee = [w for w in weapons if str(w["range"]).lower() == "melee"]
    if ranged:
        L += ["", "## 射击武器"] + wrows(ranged, False)
    if melee:
        L += ["", "## 近战武器"] + wrows(melee, True)

    # 技能（中文优先黑图书馆，无则官方 abilities 表）
    if zabils:
        L += ["", "## 技能"]
        for ab in zabils:
            prefix, text = _flatten_zh_ability(ab)
            if ab.get("source") == "official-db":
                prefix = "【官方英文】：" + prefix
            # 技能正文是黑图译文，里面的词条用旧译名——归一成官方译名，
            # 否则同一页上武器表写「针对载具4+」、技能正文写「反载具4+」，读者会当成 bug
            text = official_terms(text)
            L.append("- **{}**：{}".format(prefix, text) if text
                     else "- **{}**".format(prefix))
    elif abils:
        L += ["", "## 技能"]
        for a in abils:
            nm = a["name_zh"] or a["name_en"] or ""
            tx = a["text_zh"] or ""
            L.append("- **{}**：{}".format(nm, tx) if tx else "- **{}**".format(nm))

    # 单位构成/点数（官方 MFM）
    if pj.get("items"):
        L += ["", "## 单位构成"]
        if is_historical:
            L += ["历史点数：未匹配到本次官方 MFM 快照，以下数值不能作为当前点数。"]
        for it in pj["items"]:
            L.append("- **{}** — {} 分".format(
                _zh_model_desc(it.get("desc", "")), it.get("cost")))

    # Keyword membership comes from the authoritative structure, not stale translations.
    fac_src = kw.get("faction_keywords", [])
    kw_src = kw.get("keywords", [])
    L += ["", "## 关键词",
          "- **阵营关键词**：{}".format("，".join(_wrap(k) for k in fac_src)),
          "- **普通关键词**：{}".format("，".join(_wrap(k) for k in kw_src))]

    points_fm = {_clean_desc(it["desc"]): it["cost"]
                 for it in (pj.get("items") or [])
                 if isinstance(it.get("cost"), int) and not is_historical}
    from db_compile.source_reconcile import unit_sources
    reviewed_sources = unit_sources(conn, uid)
    if u["version"] and "official-preview" in u["version"]:
        L.insert(0, "Official preview datasheet: rules version " + u["version"] + ". Points use the current MFM; later codex wording has not been verified.\n")
    fm = WikiPageFrontmatter(
        id=str(u["id"]), name_zh=u["name_zh"], name_en=u["name_en"],
        faction=faction_zh, type="unit", points=points_fm or None,
        version={k: v for k, v in {
            "points": "historical / unmatched" if is_historical else ("MFM {}".format(fetched) if fetched else ""),
            "source": "official-db",
            "rules": u["version"] if reviewed_sources else "",
        }.items() if v},
        sources=([{"book": s.get("title") or s["url"], "pages": [s["page"]]}
                  for s in reviewed_sources] or
                 [{"book": "官方结构库 db/wh40k.sqlite（Wahapedia 11版镜像 + MFM 官方点数）"}]),
        updated=str((pj.get("mfm") or {}).get("checked_at") or fetched or "2026-07-23")[:10],
    )
    fm.generate_tags()
    body = escape_table_pipes("\n".join(L) + "\n")
    return WikiPage(fm=fm, body=body), drift


# ── 批量生成 ───────────────────────────────────────────────────────────

def generate_faction(conn, fid: str, wiki_root: Path,
                     gen_hashes: Optional[Dict[str, str]] = None, *,
                     unit_ids: Optional[set[str]] = None) -> Dict:
    """生成一个阵营的全部单位页 → wiki/factions/<中文名>/units/。

    gen_hashes：H16 生成哈希登记表（None=不参与保护，仅限测试）。目标页有登记值且
    当前内容 ≠ 登记值 ⇒ 被人工改过 ⇒ 跳过覆盖计入 conflicts——此前 from_db 完全绕过
    该体系，手工修正会被全量刷新静默抹掉（gnhf 审查模块 6 F1，脚本复现）。
    """
    faction_zh = FACTION_DIRS.get(fid, fid)
    out_dir = wiki_root / "factions" / faction_zh / "units"
    out_dir.mkdir(parents=True, exist_ok=True)
    conn.row_factory = sqlite3.Row
    # id 作次序 tiebreak：同名单位（Repulsor×N）哪个拿基础 slug、哪个拿 -N 后缀必须
    # 确定，否则重跑时可能互换、打乱交叉链接（模块 6 F4）
    units = conn.execute(
        "SELECT id, name_en, name_zh FROM units WHERE faction_id=? ORDER BY name_en, id", (fid,),
    ).fetchall()
    if unit_ids is not None:
        unknown = unit_ids - {u["id"] for u in units}
        if unknown:
            raise ValueError(f"Unknown unit IDs in faction {fid}: {', '.join(sorted(unknown))}")
    written = 0
    zh_pages = 0
    drift_log: List[Dict] = []
    conflicts: List[str] = []
    used_slugs: Dict[str, int] = {}
    zh_kw = load_keyword_zh(conn)          # 全阵营共用一份，别每个单位查一次
    from db_compile.lifecycle import Lifecycle
    from wiki_engine.lifecycle import mark_page
    policy = Lifecycle(conn)
    for uid, name_en, name_zh in units:
        base = slugify(name_en or name_zh or uid)
        used_slugs[base] = used_slugs.get(base, 0) + 1
        if unit_ids is not None and uid not in unit_ids:
            continue
        slug = base if used_slugs[base] == 1 else "{}-{}".format(base, used_slugs[base])
        page, drift = render_unit(conn, uid, faction_zh, zh_kw)
        if policy.has_decisions("unit"):
            mark_page(page, policy, faction=fid)
        if page.fm.lifecycle:
            # The crosslink pass skips archived pages, so resolve their known terms here.
            page.body = escape_table_pipes(canonicalize_known_terms(page.body))
        target = out_dir / "{}.md".format(slug)
        rel = "factions/{}/units/{}.md".format(faction_zh, slug)
        if gen_hashes is not None and target.exists():
            registered = gen_hashes.get(rel)
            if registered is not None:
                try:
                    cur = text_sha256(target.read_text(encoding="utf-8"))
                except (OSError, UnicodeDecodeError):
                    cur = None
                if cur is not None and cur != registered:
                    conflicts.append(rel)
                    continue  # 人工编辑保护：不覆盖，交人工处置
        new_text = page.to_markdown()
        atomic_write_text(target, new_text)
        if gen_hashes is not None:
            gen_hashes[rel] = text_sha256(new_text)
        written += 1
        if page.fm.name_zh:
            zh_pages += 1
        for d in drift:
            drift_log.append({"unit": page.fm.name_en, **d})
    return {"faction": faction_zh, "fid": fid, "written": written,
            "zh_pages": zh_pages, "drift": drift_log, "conflicts": conflicts}


def generate_all(db_path: Path, wiki_root: Path,
                 only: Optional[str] = None, *, unit_ids: Optional[set[str]] = None) -> List[Dict]:
    if unit_ids is not None and not only:
        raise ValueError("Unit IDs require a faction")
    conn = sqlite3.connect(str(db_path))
    gen_hashes = load_gen_hashes(wiki_root)
    try:
        conn.row_factory = sqlite3.Row
        fids = [only] if only else [
            r["faction_id"] for r in conn.execute(
                "SELECT DISTINCT faction_id FROM units "
                "WHERE faction_id IS NOT NULL ORDER BY faction_id")]
        return [generate_faction(conn, fid, wiki_root, gen_hashes=gen_hashes, unit_ids=unit_ids)
                for fid in fids]
    finally:
        conn.close()
        save_gen_hashes(wiki_root, gen_hashes)


def main() -> None:
    ap = argparse.ArgumentParser(prog="wiki_engine.from_db")
    ap.add_argument("--db", default="db/wh40k.sqlite")
    ap.add_argument("--wiki", default="wiki")
    ap.add_argument("--faction", default=None, help="只生成指定 faction_id（默认全部）")
    ap.add_argument("--unit-id", action="append", help="只生成指定单位 ID，可重复，须指定 --faction")
    args = ap.parse_args()
    if args.unit_id and not args.faction:
        ap.error("--unit-id requires --faction")
    reps = generate_all(Path(args.db), Path(args.wiki), only=args.faction,
                        unit_ids=set(args.unit_id) if args.unit_id else None)
    total = sum(r["written"] for r in reps)
    total_zh = sum(r["zh_pages"] for r in reps)
    total_drift = sum(len(r["drift"]) for r in reps)
    all_conflicts = [c for r in reps for c in r.get("conflicts", [])]
    for r in reps:
        print("  {:12}({}) 写 {:>3} 页，中文 {:>3}，数值漂移 {}".format(
            r["faction"], r["fid"], r["written"], r["zh_pages"], len(r["drift"])))
    if all_conflicts:
        print("\n⚠️ {} 页检测到人工编辑（内容 ≠ 上次生成登记值），已跳过覆盖：".format(
            len(all_conflicts)))
        for c in all_conflicts:
            print("    " + c)
        print("  如需重新生成：还原修改或删除该页后重跑。")
    print("\n合计 {} 阵营 / {} 页（中文 {} / 英文兜底 {}），官方↔中文漂移 {} 处".format(
        len(reps), total, total_zh, total - total_zh, total_drift))
    # 持久化漂移清单（官方值已渲染，仅披露供人工核对官网↔黑图书馆分歧）
    if total_drift and not args.unit_id:
        lines = ["# from_db 数值漂移报告（官方结构库 ↔ 黑图书馆中文层）", "",
                 "> 渲染一律用官方值。以下为两源不一致处，供人工核对官网真值。", ""]
        for r in reps:
            if not r["drift"]:
                continue
            lines.append("## {}（{}）".format(r["faction"], r["fid"]))
            for d in r["drift"]:
                lines.append("- {} · {}/{}：官方 `{}` ≠ 中文 `{}`".format(
                    d.get("unit"), d.get("model", ""), d.get("field"),
                    d.get("official"), d.get("zh")))
            lines.append("")
        report = Path(args.wiki) / "factions" / "_from_db_drift.md"
        report.write_text("\n".join(lines), encoding="utf-8")
        print("  ⚠️ 漂移处官方值已胜出（渲染用官方）；清单写入 {}".format(report))


if __name__ == "__main__":
    main()
