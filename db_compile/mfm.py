"""mfm：官方 Munitorum Field Manual（mfm.warhammer-community.com）抓取与点数比对。

用户拍板的数据权威层级：**官方 GW 是最高真源，所有分数以 MFM 为准**；
Wahapedia/BSData 是它的结构化镜像（可能滞后），中文 PDF 只是翻译风格参考。
本模块把 MFM 的每单位分数抓下来，与 units.points_json 比对，产出「过期分数」报告——
这是『定期爬取官方源保数据新鲜』流水线的核心一环。

页面机制（Next.js RSC 流式渲染，无需浏览器）：
  单位分数先以 <template id="P:x"> 占位，页尾 <div hidden id="S:x">…pts…</div>
  配 $RS("S:x","P:x") 回填。parse_mfm_html 先做回填再解析，纯函数可离线测试。
"""
from __future__ import annotations

import json
import logging
import re
import sqlite3
import time
import urllib.request
from pathlib import Path
from typing import Dict, List, Optional, Tuple

_log = logging.getLogger(__name__)

MFM_BASE = "https://mfm.warhammer-community.com"
_UA = ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
       "(KHTML, like Gecko) Chrome/126.0.0.0 Safari/537.36")

# (unit_name_upper, tier_header, models_desc, points)
# tier_header 是 2026 梯度点数机制的档位：'YOUR UNIT COSTS'（无梯度）/
# 'YOUR 1ST UNIT COSTS' / 'YOUR 3RD + UNIT COSTS' 等——同一单位买第几个价格不同。
MfmRow = Tuple[str, str, str, int]


# 隐藏段：<div hidden id="S:x">内容</div><script>…$RS("S:x","P:x")</script>
# script 前缀允许任意 JS（首个段的 script 是 `$RS=function(…)…;$RS("S:x","P:x")`，
# 只匹配纯 $RS( 开头会漏掉它）；\1 反向引用保证内容里的 </div> 不会截断错段。
_SEG_RE = re.compile(
    r'<div hidden id="S:([0-9a-f]+)">([\s\S]*?)</div>'
    r'<script>[^<]*?\$RS\("S:\1","P:\1"\)</script>')


def _resolve_rsc_placeholders(html: str) -> str:
    """把 <div hidden id="S:x"> 段回填进 <template id="P:x"> 占位符（迭代至不动点）。

    浏览器的 $RS 是**搬运**节点：填进占位符的同时移除源块。这里必须同样删掉源块——
    否则隐藏段残留在流末尾，会被解析成它前面那个单位（通常是页面最后一个单位）的档位。
    """
    seg = {m.group(1): m.group(2) for m in _SEG_RE.finditer(html)}
    doc = _SEG_RE.sub("", html)
    for _ in range(10):
        new = re.sub(r'<template id="P:([0-9a-f]+)"></template>',
                     lambda m: seg.get(m.group(1), ""), doc)
        if new == doc:
            break
        doc = new
    return doc


# 官方把「自军现行价」放在这两个 h3 主小节里。其余小节**有两种截然相反的语义**，
# 靠数据而不是靠小节名区分（判据见 parse_mfm_html，实测明细见
# docs/superpowers/specs/2026-07-27-mfm-section-coverage-fix.md）：
#
#   ① 同一单位的**第二套价**——条件价（imperial-agents 的 'EVERY MODEL HAS THE
#      IMPERIUM KEYWORD'：Inquisitor 自军 55 / 该条件下 65）或战团差异价
#      （blood-angels 页的 'SPACE MARINES' 小节：突击均等兄弟 80 vs 通用页 75）。
#      收进来会把一个单位拆成两个互相矛盾的价，必须丢。
#   ② 该阵营**自己的单位列在子标题下**——space-marines 的 'ULTRAMARINES'
#      （基里曼在这里）、aeldari 的 'HARLEQUINS'/'YNNARI'、death-guard 的
#      'PLAGUE LEGIONS'。整段丢掉 = 这些单位永远进不了比对池，官方改价也无人知晓。
#
# 区分判据（纯数据）：**该单位在同一页的主小节里是否已经定过价**。
# 定过 = ①（主小节的自军价优先，丢弃小节里的第二套价）；没定过 = ②（收下）。
# 旧实现是 `_KEEP_SECTIONS = {"UNITS","FORTIFICATIONS"}` 整段切除，把 ② 一起误伤了
# ——和千分位丢行同一个失效模式：不报错、指标好看、覆盖面无声塌掉。
_PRIMARY_SECTIONS = {"UNITS", "FORTIFICATIONS"}


def _split_sections(doc: str) -> List[Tuple[str, str]]:
    """按 h3 切页 → [(标题大写, 小节正文)]。

    页面一个 h3 都没有时，整篇当作一个主小节返回（向后兼容异常版式，宁多勿漏——
    多出的重复由去重收敛，需要区分语义的小节只在有 h3 结构的页面上出现）。
    """
    heads = [(m.start(), m.end(),
              re.sub(r"<[^>]+>", "", m.group(1)).strip().upper())
             for m in re.finditer(r"<h3[^>]*>([\s\S]{1,150}?)</h3>", doc)]
    if not heads:
        return [("UNITS", doc)]
    out = []
    for i, (_start, end, title) in enumerate(heads):
        nxt = heads[i + 1][0] if i + 1 < len(heads) else len(doc)
        out.append((title, doc[end:nxt]))
    return out


# 单位名表头：2026-07 MFM 改版后有两种渲染。
#   旧式（本版未变价单位）：<div class="…bg-slate-500…font-bold text-xl…">NAME</div>
#   新式（本版变价单位，加涨/降价色块）：
#     <div class="…bg-{emerald|red|amber}-…font-bold text-white">
#         <span class="text-xl keep-all">NAME</span>…</div>
#   稳定信号是 text-xl（slate 直排文本）或 text-xl keep-all（色块内 span），与配色脱钩——
#   只匹配旧式会漏掉本版所有变价单位（正是 fetch 最该抓到的那批，如降价 20 的 ANGRON）。
_UNIT_HEADER_RE = re.compile(
    r'<div class="(?=[^"]*\bfont-bold\b)(?=[^"]*\btext-xl\b)[^"]*">([^<]+)</div>'
    r'|<span class="(?=[^"]*\btext-xl\b)(?=[^"]*\bkeep-all\b)[^"]*">([^<]+)</span>')

# 分数行：改版给变价档加了 class 着色与 ▲/▼ (±N) 变动标记前缀。
#   旧式：<li><span>N models</span><span>N pts</span></li>
#   新式：<li><span>N models</span><span class="text-emerald-600…">▼ (-20) N pts</span></li>
#   放宽第二个 span 允许任意属性 + 可选箭头前缀，只抓末尾的数字，兼容新旧。
# **四位数分数带千分位逗号**（官网写 `2,200 pts`）：`(\d+)` 对它零容忍，
# 会把该档整条丢掉且不报错——泰坦军团全部单位都是四位数，整个阵营页因此常年解析出 0 行
# （titan-legions / chaos-titan-legions 两页缓存一直是空 list，`mfm --check` 也就
# 从未覆盖过库内 7 个 ≥1000 分的单位：4 泰坦 + 灵族幽魂/幻影泰坦 + 钛族 Manta）。
# 逗号形式优先匹配，匹配不到再退回裸数字；delta 前缀同样放宽（涨降幅也可能过千）。
_LI_PTS_RE = re.compile(
    r"<li><span>([^<]+)</span>"
    r'<span[^>]*>(?:[▲▼]\s*\([+\-]?[\d,]+\)\s*)?'
    r"((?:\d{1,3}(?:,\d{3})+|\d+)) pts</span></li>")


def _parse_section_rows(body: str) -> List[MfmRow]:
    """单个小节正文 → 分数行。按单位表头（新旧两式）切块，块内按梯度分组解析。"""
    heads = [(m.start(), (m.group(1) or m.group(2)).strip())
             for m in _UNIT_HEADER_RE.finditer(body)]
    rows: List[MfmRow] = []
    for i, (start, unit) in enumerate(heads):
        end = heads[i + 1][0] if i + 1 < len(heads) else len(body)
        block = body[start:end]
        # 单位块内按梯度分组：<div ...font-bold...>TIER 表头</div><ul>...li...</ul>
        for tier, ul in re.findall(
                r'<div class="bg-slate-200[^"]*font-bold[^"]*">([^<]+)</div>'
                r"<ul[^>]*>([\s\S]*?)</ul>", block):
            for models, pts in _LI_PTS_RE.findall(ul):
                rows.append((unit, tier.strip(), models.strip(),
                             int(pts.replace(",", ""))))
    return rows


def parse_mfm_html(html: str) -> List[MfmRow]:
    """MFM 阵营页 HTML → 去重的 (单位名, 梯度表头, 模型数描述, 分数) 列表。纯函数。

    主小节（_PRIMARY_SECTIONS）的行全收；其余 h3 小节的行**只在该单位没被主小节
    定过价时**才收——即「主小节的自军价优先」：

      - 主小节里已有 ⇒ 这里是同一单位的第二套价（条件价 / 战团差异价），丢弃。
        Inquisitor 在 imperial-agents 主小节 55、'EVERY MODEL HAS THE IMPERIUM
        KEYWORD' 小节 65，收进来就成了两个互相矛盾的价。
      - 主小节里没有 ⇒ 这是该阵营列在子标题下的**自己的单位**，收下。
        ROBOUTE GUILLIMAN 只出现在 space-marines 页的 'ULTRAMARINES' 小节，
        整段丢掉他就永远不在比对池里。

    跨页的同名重复（战团页把通用 SM 名录整段重渲染一遍）由 _rows_by_faction
    的「通用页优先」再收敛一次，这里不管。
    """
    doc = _resolve_rsc_placeholders(html)
    primary: List[MfmRow] = []
    secondary: List[MfmRow] = []
    for title, body in _split_sections(doc):
        (primary if title in _PRIMARY_SECTIONS else secondary).extend(
            _parse_section_rows(body))
    priced = {unit.strip().lower() for unit, _t, _m, _p in primary}
    kept_secondary = [r for r in secondary if r[0].strip().lower() not in priced]
    return list(dict.fromkeys(primary + kept_secondary))


def count_unit_headers(html: str) -> int:
    """页面里**全部**单位名表头个数——与分数行解析互相独立的对账基准。

    parse_mfm_html 返回 0 行有两种截然不同的成因：① 该页真的没有单位（首页、
    空阵营页）② 表头认出来了但分数行正则对不上（官网改版/新数值形态）。
    ② 是静默降级，只看行数永远分辨不出来；表头数就是那个独立信号。

    刻意**不走小节筛选**：校验器与被校验对象共享同一个前提就会一起瞎——
    旧版跟着 `_slice_kept_sections` 走，所以对「整段小节被误伤切掉」全无感知
    （基里曼那 38 个单位掉了它一声不吭）。代价是本函数会数进那些按「主小节优先」
    丢弃的重复表头，故它只用于「>0 表头却 0 行」的断裂判定，不做等值对账。
    """
    return len(_UNIT_HEADER_RE.findall(_resolve_rsc_placeholders(html)))


class MfmParseBroken(RuntimeError):
    """页面有单位表头却解析出 0 条分数 —— 解析器对该页断裂（非网络故障）。

    与网络失败分开建模：网络抖动该重试，解析断裂重试一万次也是 0 行，
    必须当场吼出来而不是降级成「这个阵营就是没单位」。
    """


def is_base_tier(tier: str) -> bool:
    """是否基准梯度（第一份的价格）——与 Wahapedia/库内单一点数可比的档。

    'YOUR UNIT COSTS'（无梯度）与 'YOUR 1ST ... COSTS'（首份/前几份）算基准；
    'YOUR 2ND/3RD + ...' 是重复单位加价档，不与库内单值比。
    """
    t = tier.strip().upper()
    if t == "YOUR UNIT COSTS":
        return True
    return bool(re.match(r"YOUR 1ST\b", t))


def list_faction_slugs(html: str) -> List[str]:
    """MFM 首页 HTML → 阵营 slug 列表（/en/<slug> 链接）。"""
    slugs = re.findall(r'href="/en/([a-z0-9-]+)"', html)
    return list(dict.fromkeys(slugs))


def _fetch(url: str, timeout: int = 40) -> str:
    req = urllib.request.Request(url, headers={"User-Agent": _UA,
                                               "Accept-Language": "en-US,en;q=0.9"})
    with urllib.request.urlopen(req, timeout=timeout) as resp:  # 走环境代理
        return resp.read().decode("utf-8", errors="replace")


def fetch_faction(slug: str, max_retries: int = 4,
                  retry_sleep: float = 3.0) -> List[MfmRow]:
    """抓单个阵营页（带重试——Clash 代理偶发 SSL EOF 抖动）。

    「有表头但 0 行」判为解析器对该页断裂，抛 MfmParseBroken 且**不重试**
    （重试治不了正则对不上，只会白等 4×3 秒然后照样降级成空阵营）。
    """
    last: Optional[Exception] = None
    for attempt in range(max_retries):
        try:
            html = _fetch(f"{MFM_BASE}/en/{slug}")
        except Exception as e:  # 网络瞬断/SSL EOF：等一拍重试
            last = e
            time.sleep(retry_sleep)
            continue
        rows = parse_mfm_html(html)
        heads = count_unit_headers(html)
        if not rows and heads:
            raise MfmParseBroken(
                f"{slug}: 页面有 {heads} 个单位表头却解析出 0 条分数——"
                "解析器对该页断裂（官网改数值/版式形态），不是这个阵营没有单位")
        # ⚠️ 上面那道只覆盖「全灭」。**部分**丢行同样静默（审查 R2-M8）：某个单位块若只是
        # 缺档位表头 div，它的全部分数行会被丢掉，而 rows>0 ⇒ 不触发 MfmParseBroken，
        # 逐阵营 30% / 总量 10% 的缓存对账阈值也拦不住个别单位。这里补一条**与行数正交**
        # 的信号：表头数 vs 真解析出分数的去重单位数。2026-07-27 全站重抓实测 30/30 页
        # 两者相等，所以差额＝有单位块解析失败。
        # 只 warn 不 raise：等值关系靠实测成立而非规格保证，冒然 raise 会在官网加一个
        # 无分数单位时把整条抓取链打死——那是用一个静默换另一个中断。
        priced_units = {r[0] for r in rows}
        if heads and len(priced_units) != heads:
            _log.warning(
                "%s: 页面 %d 个单位表头，但只有 %d 个单位解析出分数（差 %d）——"
                "疑似个别单位块版式变化致其分数行被丢弃，请核对官网原页",
                slug, heads, len(priced_units), heads - len(priced_units))
        return rows
    raise RuntimeError(f"抓取 {slug} 连续 {max_retries} 次失败: {last}")


# 新旧缓存对账阈值：单阵营行数掉幅超 30% 或总行数掉幅超 10% ⇒ 判解析器断裂而非
# 官方删单位，拒绝覆盖好缓存。2026-07-22 官网改版事故（旧解析器只抓到 16 条、恰好
# 丢光全部变价单位、静默覆盖）的复盘护栏，落进代码而非只留在记忆里。
_FACTION_DROP_RATIO = 0.7
_TOTAL_DROP_RATIO = 0.9


def _guard_cache_regression(out_path: Path, data: Dict[str, List[MfmRow]]) -> None:
    """写盘前与旧缓存逐阵营行数对账；系统性掉行时 raise，保住旧缓存。"""
    if not out_path.exists():
        return
    try:
        old = json.loads(out_path.read_text(encoding="utf-8")).get("factions") or {}
    except (ValueError, OSError):
        return  # 旧缓存本身坏了 → 无对账基准，放行覆盖
    drops = []
    for slug, old_rows in old.items():
        if not old_rows:
            continue
        new_n = len(data.get(slug) or [])
        if new_n < len(old_rows) * _FACTION_DROP_RATIO:
            drops.append(f"{slug}: {len(old_rows)}→{new_n}")
    old_total = sum(len(v) for v in old.values())
    new_total = sum(len(v) for v in data.values())
    total_drop = old_total and new_total < old_total * _TOTAL_DROP_RATIO
    if drops or total_drop:
        raise RuntimeError(
            f"MFM 抓取行数对旧缓存系统性下降（总 {old_total}→{new_total}"
            f"{'，掉行阵营: ' + '; '.join(drops) if drops else ''}）——"
            "多半是官网又改版式导致解析器断裂，已拒绝覆盖旧缓存。"
            "先用明星单位核实官网真删减；确认无误可用 --force 强制覆盖。")


def fetch_all(out_path: Path, sleep_s: float = 1.0,
              max_retries: int = 3, force: bool = False) -> Dict[str, List[MfmRow]]:
    """抓全部阵营页 → {slug: rows}，写 JSON 到 out_path。需环境代理（HTTPS_PROXY）。

    单页抓取复用 fetch_faction（同一套重试逻辑，不再内联第二份参数不一致的循环）；
    单阵营抓不下来记入 failed 继续，不拖垮整轮。写盘前与旧缓存逐阵营对账，
    系统性掉行 raise 不覆盖（force=True 跳过对账——仅限人工核实官网真删减后）。

    「有表头但 0 行」的解析断裂页（MfmParseBroken）单列 parse_broken，写盘前
    直接 raise：这类页会伪装成「该阵营就是没单位」，混进 failed 只会被当成
    网络抖动放过去——泰坦军团两页正是这样空了不知多少版。
    """
    if out_path.exists():
        old = json.loads(out_path.read_text(encoding="utf-8"))
        if old.get("source_snapshot"):
            raise ValueError("Use mfm_sync.fetch_cache: legacy fetch cannot replace a complete official snapshot")
    home = _fetch(MFM_BASE + "/en")
    slugs = list_faction_slugs(home)
    if not slugs:
        raise RuntimeError("MFM 首页未解析到阵营链接——页面结构可能已变，需更新解析器")
    data: Dict[str, List[MfmRow]] = {}
    failed: List[str] = []
    parse_broken: List[str] = []
    for slug in slugs:
        try:
            rows = fetch_faction(slug, max_retries=max_retries)
        except MfmParseBroken as e:
            parse_broken.append(str(e))
            rows = []
        except RuntimeError:
            failed.append(slug)
            rows = []
        data[slug] = rows
        print(f"  {slug}: {len(rows)} 条", flush=True)
        time.sleep(sleep_s)
    if parse_broken and not force:
        raise RuntimeError(
            "MFM 有阵营页解析断裂（有单位表头却 0 条分数），已拒绝覆盖旧缓存：\n  "
            + "\n  ".join(parse_broken)
            + "\n先修解析器；确认官网真改版且可接受时用 --force 强制覆盖。")
    if not force:
        _guard_cache_regression(out_path, data)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(
        json.dumps({"source": MFM_BASE, "fetched_at": time.strftime("%Y-%m-%d %H:%M"),
                    "failed": failed, "parse_broken": parse_broken,
                    "factions": data},
                   ensure_ascii=False, indent=1), encoding="utf-8")
    if failed:
        print(f"  ⚠️ 抓取失败的阵营: {failed}")
    if parse_broken:
        print(f"  ⚠️ 解析断裂的阵营页（--force 已放行）: {parse_broken}")
    return data


# MFM 阵营页 slug → 库内 factions.id。
# 战锤各战团（BT/BA/DA/DW/SW）在 MFM 有独立页面独立定价，但库内折叠在 SM 下：
# Generic rows keep generic-page priority; exact canonical chapter identities
# are routed separately by _canonical_rows, shared by apply and check.
MFM_SLUG_TO_FACTION: Dict[str, str] = {
    "adepta-sororitas": "AS", "adeptus-custodes": "AC", "adeptus-mechanicus": "AdM",
    "aeldari": "AE", "astra-militarum": "AM", "chaos-daemons": "CD",
    "chaos-knights": "QT", "chaos-space-marines": "CSM", "death-guard": "DG",
    "drukhari": "DRU", "emperors-children": "EC", "genestealer-cults": "GC",
    "grey-knights": "GK", "imperial-agents": "AoI", "imperial-knights": "QI",
    "leagues-of-votann": "LoV", "necrons": "NEC", "orks": "ORK",
    "space-marines": "SM", "thousand-sons": "TS", "tyranids": "TYR",
    "tau-empire": "TAU", "world-eaters": "WE",
    "titan-legions": "TL", "chaos-titan-legions": "TL",
    # SM 战团页（优先级低于 space-marines，见 _rows_by_faction）
    "black-templars": "SM", "blood-angels": "SM", "dark-angels": "SM",
    "deathwatch": "SM", "space-wolves": "SM",
}
_SM_GENERIC_SLUG = "space-marines"

FactionRows = Dict[str, List[MfmRow]]  # slug → rows


def _rows_by_faction(factions: FactionRows) -> Dict[Tuple[str, str],
                                                    List[Tuple[str, str, int]]]:
    """{slug: rows} → {(faction_id, unit_lower): [(tier, models, pts)]}，
    同 faction 同单位以先处理的 slug 为准（space-marines 通用页排最前）。"""
    slugs = sorted(factions.keys(),
                   key=lambda s: (0 if s == _SM_GENERIC_SLUG else 1, s))
    out: Dict[Tuple[str, str], List[Tuple[str, str, int]]] = {}
    for slug in slugs:
        fid = MFM_SLUG_TO_FACTION.get(slug)
        if fid is None:
            continue
        this_page: Dict[Tuple[str, str], List[Tuple[str, str, int]]] = {}
        for unit_u, tier, models, pts in factions[slug]:
            this_page.setdefault((fid, unit_u.strip().lower()),
                                 []).append((tier, models, pts))
        for key, rows in this_page.items():
            out.setdefault(key, rows)  # 先到先得：通用页优先于战团页
    return out


def _load_db_units(conn) -> Dict[Tuple[str, str], List[Tuple[str, str, Optional[str]]]]:
    """{(faction_id, name_lower): [(unit_id, name_en, points_json), ...]}

    list 值保留同阵营同名重复行（Wahapedia 跨战团重复收录，如 SM Impulsor×2），
    与 apply_points 的 units_map 同构。旧的 dict 推导 last-write-wins 会把重复行
    折叠掉——apply 更新了全部行而 check 只看最后一行，任何一行残留旧值都漏检。
    """
    out: Dict[Tuple[str, str], List[Tuple[str, str, Optional[str]]]] = {}
    for uid, fid, name, pj in conn.execute(
            "SELECT id, faction_id, name_en, points_json FROM units "
            "WHERE name_en IS NOT NULL"):
        out.setdefault((fid or "", name.strip().lower()), []).append((uid, name, pj))
    return out


# 官方 MFM 单位名 ↔ 库内 name_en 的兜底匹配：精确名失配后依次尝试
# ① 显式别名（单复数归一兜不住的不规则改名，如整词换名）② 单复数归一（去尾 s）。
# 归一兜底只在「同阵营归一后唯一命中」时才认，避免把两个不同单位错配到一起；
# 变体装配名（如 ERADICATOR SQUAD WITH HEAVY BOLTERS）归一后仍与基础名不同，安全跳过，
# 不会污染基础单位（那是库未单列的独立装配，本就该留在 mfm_only）。
# 修复背景：官网 "VYPER"/"WARTRAKK" 对不上库里 "Vypers"/"Wartrakks"，过期分数被静默归入
# mfm_only 而非 diffs——精确名匹配对单复数零容忍是更新功能的隐性漏检口。
_MFM_NAME_ALIASES: Dict[str, str] = {}
_TITAN_DATASHEET_ALIASES: Dict[str, str] = {
    # Adeptus Titanicus Faction Pack p2, TITANICUS TRAITORIS: shared
    # datasheets, with faction keywords replaced when mustering Chaos.
    "chaos warhound titan": "warhound titan",
    "chaos reaver titan": "reaver titan",
    "chaos warbringer nemesis titan": "warbringer nemesis titan",
    "chaos warlord titan": "warlord titan",
}
# Provenance for the existing shared-datasheet mapping. Consumers must not
# mistake separate MFM faction pages for proof of separate datasheets.
TITAN_DATASHEET_RULE = {
    "book": "Faction Pack Adeptus Titanicus", "page": 2,
    "section": "TITANICUS TRAITORIS",
    "rule": ("Titanicus Traitoris uses the corresponding Adeptus Titanicus datasheets "
             "and published points. Replace Imperium with Chaos and Adeptus Titanicus "
             "with Titanicus Traitoris on the datasheets and Army Rules card."),
}


def _norm_unit(name: str) -> str:
    """单位名归一（小写、压空白、去尾复数 s）——精确名匹配失败后的兜底键。"""
    n = re.sub(r"\s+", " ", name.strip().lower())
    if n.endswith("ies"):
        return n[:-3] + "y"
    return n[:-1] if n.endswith("s") else n


def _norm_index(db_map: Dict[Tuple[str, str], List]) -> Dict[Tuple[str, str], set]:
    """{(fid, name_lower): …} → {(fid, 归一名): {name_lower, …}}，供兜底唯一命中判定。"""
    idx: Dict[Tuple[str, str], set] = {}
    for fid, name_l in db_map:
        idx.setdefault((fid, _norm_unit(name_l)), set()).add(name_l)
    return idx


def _resolve_db_hits(db_map: Dict[Tuple[str, str], List],
                     norm_index: Dict[Tuple[str, str], set],
                     fid: str, unit_l: str) -> Optional[List]:
    """MFM (fid, unit_l) → 库内 hits：精确名 → 显式别名 → 单复数归一（唯一命中才认）。"""
    exact = db_map.get((fid, unit_l))
    if exact is not None:
        return exact
    alias = _MFM_NAME_ALIASES.get(unit_l)
    if alias is None and fid == "TL":
        alias = _TITAN_DATASHEET_ALIASES.get(unit_l)
    if alias is not None:
        hit = db_map.get((fid, alias.strip().lower()))
        if hit is not None:
            return hit
    cands = norm_index.get((fid, _norm_unit(unit_l)))
    if cands and len(cands) == 1:
        return db_map[(fid, next(iter(cands)))]
    return None


def _chapter_receipt(conn, slug, name, rows, source_snapshot, receipt_pages):
    """Bind ordered operational tiers to their exact primary source head."""
    if slug not in receipt_pages:
        by_name = {}
        if source_snapshot is not None:
            page = source_snapshot["pages"].get(slug)
            if page is None:
                return None
            for row in page["rows"]:
                if row["kind"] == "unit":
                    by_name.setdefault(row["unit"].casefold(), []).append(dict(
                        row, url=page["url"], sha256=page["sha256"],
                        captured=source_snapshot["fetched_at"]))
        else:
            if not conn.execute("SELECT 1 FROM sqlite_master WHERE name='official_mfm_points'").fetchone():
                return None
            for row in conn.execute(
                    "SELECT unit_name,tier,models,cost,section,source_url,source_sha256,fetched_at "
                    "FROM official_mfm_points WHERE faction_slug=? AND kind='unit' ORDER BY ordinal", (slug,)):
                by_name.setdefault(row[0].casefold(), []).append(dict(zip(
                    ("tier", "models", "cost", "section", "url", "sha256", "captured"), row[1:])))
        receipt_pages[slug] = by_name
    candidates = receipt_pages[slug].get(name.casefold(), [])
    primary = [r for r in candidates if r["section"] in _PRIMARY_SECTIONS]
    selected = primary or candidates
    receipts = {(r["url"], r["sha256"], r["captured"]) for r in selected}
    if list(dict.fromkeys((r["tier"], r["models"], r["cost"]) for r in selected)) != rows:
        return None
    sections = {r["section"] for r in selected}
    if len(receipts) != 1 or len(sections) != 1:
        return None
    url, sha256, captured = next(iter(receipts))
    return {"source_slug": slug, "source_url": url, "source_sha256": sha256,
            "fetched_at": captured, "source_section": next(iter(sections))}


def _canonical_rows(conn, factions, source_snapshot=None):
    """Select once per canonical row, retaining the legacy non-SM name matching."""
    from db_compile.mfm_context import canonical_price_identity, canonical_price_slug

    db_units = _load_db_units(conn)
    norm_index = _norm_index(db_units)
    columns = {r[1] for r in conn.execute("PRAGMA table_info(units)")}
    keywords = dict(conn.execute("SELECT id,keywords_json FROM units")) if "keywords_json" in columns else {}
    pages = {}
    for slug, source_rows in factions.items():
        page = pages.setdefault(slug, {})
        for name, tier, models, cost in source_rows:
            page.setdefault(name.strip().lower(), []).append((tier, models, cost))
        for name, rows in page.items():
            _base_prices(rows, f"{slug}/{name}")
    selected, unmatched, source_only = [], [], []
    receipt_pages = {}
    for (fid, unit_l), default_rows in _rows_by_faction(factions).items():
        plural_atv = (fid, unit_l) == ("SM", "invader atvs")
        if plural_atv:
            # Only the reviewed singular datasheet can take this source head.
            # Prefer an exact generic head if the publisher uses both spellings.
            generic = pages.get(_SM_GENERIC_SLUG, {})
            if "invader atv" in generic:
                continue
            hits = db_units.get(("SM", "invader atv"))
        else:
            hits = _resolve_db_hits(db_units, norm_index, fid, unit_l)
        if not hits:
            source_only.append(unit_l.upper())
            continue
        for uid, name, raw in hits:
            rows, receipt = default_rows, None
            if plural_atv:
                rows = generic.get(unit_l)
                if (uid == "000001158" and rows and
                        canonical_price_identity(fid, keywords.get(uid)) == (_SM_GENERIC_SLUG, None)):
                    receipt = _chapter_receipt(conn, _SM_GENERIC_SLUG, unit_l, rows,
                                               source_snapshot, receipt_pages)
                if not receipt or receipt["source_section"] != "UNITS":
                    unmatched.append({"id": uid, "unit": name, "reason": "Unresolved exact chapter/source identity"})
                    continue
            elif fid == "SM":
                route = canonical_price_slug(fid, keywords.get(uid)) if "keywords_json" in columns else _SM_GENERIC_SLUG
                # Legacy schemas lacking the column retain their old route;
                # NULL in an existing column is an unresolved actual identity.
                if "keywords_json" in columns:
                    rows = pages.get(route, {}).get(name.strip().lower())
                if route is None or not rows:
                    unmatched.append({"id": uid, "unit": name, "reason": "Unresolved exact chapter/source identity"})
                    continue
                if route != _SM_GENERIC_SLUG:
                    receipt = _chapter_receipt(conn, route, name, rows, source_snapshot, receipt_pages)
                    if receipt is None:
                        unmatched.append({"id": uid, "unit": name, "reason": "Chapter tiers lack an exact source receipt"})
                        continue
            selected.append((fid, unit_l, uid, name, raw, rows, receipt))
    return selected, unmatched, source_only


def check_points(db_path, factions: FactionRows, *, connection=None,
                 source_snapshot=None) -> Dict:
    """MFM 分数 vs units.points_json 按（阵营+单位+模型数）比对。

    Numeric counts compare base tiers. Exact chapter rows additionally reconcile
    their complete ordered tiers and source receipt in db_context_diffs; missing
    or mixed identities remain explicit in context_unmatched.
    """
    conn = connection if connection is not None else sqlite3.connect(str(db_path))
    try:
        selected, unmatched, source_only = _canonical_rows(conn, factions, source_snapshot)
    finally:
        if connection is None:
            conn.close()

    compared = agree = 0
    diffs: List[Dict] = []
    mfm_only: List[str] = source_only
    unparsed: List[str] = []
    missing_tiers: List[Dict] = []
    extra_tiers: List[Dict] = []
    context_diffs: List[Dict] = []
    tiered_units = set()
    for fid, unit_l, _uid, name, pj_raw, rows, receipt in selected:
        for tier, _m, _p in rows:
            if not is_base_tier(tier):
                tiered_units.add(unit_l.upper())
                break
        # Each duplicate canonical row has its own chapter/source selection.
        try:
            data = json.loads(pj_raw) or {}
            items = data.get("items") or []
        except (json.JSONDecodeError, TypeError):
            # MFM 有价、库行存在但 points_json NULL/损坏——单列 db_unparsed 桶。
            # 裸 continue 曾让这类行从对账口径里无声蒸发（不进 compared/diffs/
            # mfm_only），fp_errata 新插单位重建后归 NULL 就靠它藏了三道防线。
            unparsed.append(name)
            continue
        if receipt:
            expected = [{"tier": t, "models": m, "cost": p} for t, m, p in rows]
            provenance = data.get("mfm") or {}
            if (provenance.get("tiers") != expected or any(
                    provenance.get(k) != v for k, v in receipt.items())):
                context_diffs.append({"id": _uid, "unit": name,
                                      "source_slug": receipt["source_slug"]})
        costs = {(it.get("desc") or "").strip().lower(): it.get("cost")
                 for it in items if isinstance(it.get("cost"), int)}
        base = _base_prices(rows, f"{fid}/{unit_l}")
        for desc in sorted(set(costs) - set(base)):
            extra_tiers.append({"id": _uid, "unit": name, "models": desc,
                                "db": costs[desc]})
        for tier, models, pts in rows:
            if not is_base_tier(tier):
                continue
            db_cost = costs.get(models.strip().lower())
            if db_cost is None:
                missing_tiers.append({"id": _uid, "unit": name,
                                      "models": models, "mfm": pts})
                continue
            compared += 1
            if db_cost == pts:
                agree += 1
            else:
                diffs.append({"unit": name, "models": models,
                              "db": db_cost, "mfm": pts})
    return {"compared": compared, "agree": agree, "diffs": diffs,
            "mfm_only": sorted(set(mfm_only)), "tiered_units": sorted(tiered_units),
            "db_unparsed": sorted(set(unparsed)),
            "db_missing_tiers": missing_tiers, "db_extra_tiers": extra_tiers,
            "db_context_diffs": context_diffs, "context_unmatched": unmatched}


def _base_prices(rows, label: str) -> Dict[str, int]:
    """Reject conflicting base prices instead of silently taking the last row."""
    base: Dict[str, int] = {}
    for tier, models, pts in rows:
        if not is_base_tier(tier):
            continue
        desc = models.strip().lower()
        if desc in base and base[desc] != pts:
            raise MfmParseBroken(f"MFM base price conflict: {label}/{desc}: {base[desc]} vs {pts}")
        base[desc] = pts
    return base


def apply_points(db_path, factions: FactionRows,
                 fetched_at: Optional[str] = None, *, connection=None,
                 source_snapshot=None) -> Dict:
    """把官方 MFM 分数应用进 units.points_json（官方为最高真源），按阵营匹配。

    - 基准梯度：更新 items[].cost（按模型数描述匹配），库里没有的档位补进 items
    - 顶层 points 修正为基准档最小值（Wahapedia 导入的各档累加和是错误语义）
    - 全部梯度（含加价档）存入 points_json["mfm"]["tiers"]，带 fetched_at 溯源
    - 只动 MFM 里有的单位；注意 `db_compile build` 重建会覆盖，重建后需重跑本命令
    """
    by_faction = _rows_by_faction(factions)
    # Validate collapsed base conflicts here and all page-specific bases during
    # canonical selection, before the first write.
    bases = {key: _base_prices(rows, "/".join(key))
             for key, rows in by_faction.items()}
    for alias, canonical in _TITAN_DATASHEET_ALIASES.items():
        if ("TL", alias) in bases and ("TL", canonical) in bases:
            if bases[("TL", alias)] != bases[("TL", canonical)]:
                raise MfmParseBroken(f"Shared Titan datasheet price conflict: {alias}")
    conn = connection if connection is not None else sqlite3.connect(str(db_path))
    updated = matched = 0
    try:
        # Python 侧建匹配表：SQLite lower() 只降 ASCII（Ûthar 匹配不上），
        # 必须与 check 同用 Python .lower()；list 值保留同阵营同名重复行
        # （Wahapedia 跨战团重复收录，如 SM Impulsor×2）——全部更新，漏一行
        # 就会在 check 里读到旧值。
        selected, unmatched, _ = _canonical_rows(conn, factions, source_snapshot)
        matched_keys, updated_keys = set(), set()
        for fid, unit_l, uid, name, pj_raw, rows, receipt in selected:
            matched_keys.add((fid, unit_l))
            base = _base_prices(rows, f"{fid}/{name}")
            if not base:
                continue
            try:
                pj = json.loads(pj_raw) if pj_raw else {}
            except (json.JSONDecodeError, TypeError):
                pj = {}
            old_items = pj.get("items") or []
            old_by_desc = {(it.get("desc") or "").strip().lower(): it
                           for it in old_items if isinstance(it, dict)}
            # Exact replacement removes retired model sizes; retaining them would
            # leave stale cheaper prices available to calc_points and roster code.
            items = [dict(old_by_desc.get(d, {"line": None, "desc": d}), cost=pts)
                     for d, pts in base.items()]
            from db_compile.point_tiers import minimum_unit_cost
            new_points = minimum_unit_cost(items)
            tiers = [{"tier": t, "models": m, "cost": p} for t, m, p in rows]
            old_source = pj.get("mfm") or {}
            material_changed = old_items != items or new_points != pj.get("points")
            if receipt:
                material_changed = material_changed or old_source.get("tiers") != tiers or any(
                    old_source.get(k) != v for k, v in receipt.items())
            pj["items"] = items
            pj["points"] = new_points
            pj["mfm"] = {
                "fetched_at": fetched_at,
                "current": True,
                "source_url": MFM_BASE,
                "tiers": tiers,
            }
            if receipt:
                pj["mfm"].update(receipt)
            encoded = json.dumps(pj, ensure_ascii=False)
            if encoded != pj_raw:
                conn.execute("UPDATE units SET points_json = ? WHERE id = ?", (encoded, uid))
            if material_changed:
                updated_keys.add((fid, unit_l))
        matched, updated = len(matched_keys), len(updated_keys)
        if connection is None:
            conn.commit()
    finally:
        if connection is None:
            conn.close()
    return {"units_matched": matched, "units_updated": updated,
            "context_unmatched": unmatched}
