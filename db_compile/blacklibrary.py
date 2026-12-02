"""blacklibrary：黑图书馆小程序开放 API 中英对照源。

blackforum.czmakj.com 后端无签名墙，直连枚举 40K 单位（中英名+分数+完整中文 datasheet）。
是补 aliases 中文别名层的权威源（比 LLM 机翻可靠：中英都是官方汉化组译名）。

requests 必须 trust_env=False——抓包时 Fiddler 会开系统代理并劫持导致 SSL 失败。
fetch 结果缓存到 db_sources/blacklibrary/units.json，供 --offline 重建复用。
"""
from __future__ import annotations

import json
import re
import sqlite3
import time
from pathlib import Path
from typing import Dict, List, Optional, Tuple

import requests

LIST_API = "https://blackforum.czmakj.com/app/manager/forum/unit/list"
DETAIL_API = "https://blackforum.czmakj.com/app/unit/detail"
GAME_ID_40K = 2
PAGE_SIZE = 50
_HDR = {"Content-Type": "application/json",
        "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64)"}

DEFAULT_CACHE = Path("db_sources/blacklibrary/units.json")
DEFAULT_DETAILS_CACHE = Path("db_sources/blacklibrary/details.json")


def fetch_unit_list() -> List[dict]:
    """全量翻页拉 40K 单位。按页是否满判结束（不依赖易失的 total 字段，防早停）。

    - 「最后一页」= 响应带 data 键且为空列表 → 正常结束；
      「业务错误载荷」= 响应根本没有 data 键 → 抛 RuntimeError，不能当翻页结束
      （否则接口报错会被误判为『抓完了』，静默漏抓整库）。
    - 结束时用接口宣称的 total 对账，不一致打显眼差额警告。
    """
    sess = requests.Session()
    sess.trust_env = False
    units: List[dict] = []
    seen = set()
    total = None
    page = 1
    while page <= 60:
        for attempt in range(3):
            try:
                j = sess.post(LIST_API, json={"pageNum": page, "pageSize": PAGE_SIZE,
                              "gameId": GAME_ID_40K, "unitName": ""},
                              headers=_HDR, timeout=25).json()
                break
            except Exception:
                if attempt == 2:
                    raise
                time.sleep(1.5)
        if "data" not in j:
            raise RuntimeError(
                f"黑图书馆接口返回业务错误载荷（第 {page} 页无 data 键）："
                f"{str(j)[:200]}")
        data = j["data"] or []
        if total is None and j.get("total"):
            total = j.get("total")
        if not data:
            break
        for u in data:
            if u.get("id") not in seen:
                seen.add(u.get("id"))
                units.append(u)
        if len(data) < PAGE_SIZE:
            break
        page += 1
    if total is not None and len(units) != total:
        print(f"  ⚠️ 黑图书馆抓取对账不符：目标 {total} vs 实际 {len(units)}"
              f"（差额 {total - len(units)}）", flush=True)
    return units


def load_or_fetch_units(cache_path: Optional[Path] = None,
                        offline: bool = False) -> Tuple[List[dict], str]:
    """在线抓取并刷新缓存；离线或抓取失败时读缓存。返回 (units, 来源说明)。"""
    cache_path = Path(cache_path) if cache_path else DEFAULT_CACHE
    if offline:
        if cache_path.exists():
            return json.loads(cache_path.read_text(encoding="utf-8")), "缓存(offline)"
        return [], "无缓存(offline)"
    try:
        units = fetch_unit_list()
        cache_path.parent.mkdir(parents=True, exist_ok=True)
        cache_path.write_text(json.dumps(units, ensure_ascii=False, indent=2),
                              encoding="utf-8")
        return units, "在线抓取"
    except Exception as exc:
        if cache_path.exists():
            return (json.loads(cache_path.read_text(encoding="utf-8")),
                    f"抓取失败复用缓存({type(exc).__name__})")
        raise


def units_to_pairs(units: List[dict]) -> List[Tuple[str, str]]:
    """(unitName 中文, unitEnglishName 英文) 对。"""
    return [(u.get("unitName") or "", u.get("unitEnglishName") or "") for u in units]


# ── 中文原生 datasheet 层（/app/unit/detail 抓取产物）──────────────────

def load_details(cache_path: Optional[Path] = None) -> List[dict]:
    """读中文 datasheet 缓存（scripts/fetch_blacklibrary_details.py 产物）。无则返回空。"""
    cache_path = Path(cache_path) if cache_path else DEFAULT_DETAILS_CACHE
    if not cache_path.exists():
        return []
    return json.loads(cache_path.read_text(encoding="utf-8"))


def _clean_stats(detail: dict) -> list:
    """滤掉黑图书馆属性数组尾部的空占位行（unitName='' 且 m==0）。"""
    out = []
    for m in (detail.get("属性") or []):
        if not (m.get("unitName") or "").strip() and str(m.get("m")) in ("0", "0.0"):
            continue
        out.append(m)
    return out


def _norm_en(name: Optional[str]) -> str:
    """英文名归一化匹配键：只留字母数字。

    黑图的 name_en 是**全大写、且常丢连字符**（'SHIELD CAPTAIN' vs 库里
    'Shield-captain'），旧的 `.strip().lower()` 对不上——143 个单位因此没拿到中文名。
    """
    return re.sub(r"[^a-z0-9]", "", (name or "").lower())


def _norm_zh(name: Optional[str]) -> str:
    """中文名归一化匹配键：去掉空白与常见修饰标点。

    黑图与库里的中文名在标点上并不一致（`克拉维克·莫恩` / `【传奇】地狱之末` /
    `装备重型武器的天灾`），只做标点归一、**不**做同义改写——中文名一字之差
    就是另一张兵牌，模糊匹配会静默错配。
    """
    return re.sub(r"[\s·・’'\"()（）【】\[\]]", "", (name or "")).strip()


def _zh_to_ids(conn: sqlite3.Connection) -> Dict[str, List[str]]:
    """归一化中文名 → 全部同名 unit id（英文名对不上时的第二座桥）。"""
    out: Dict[str, List[str]] = {}
    for cid, name in conn.execute(
            "SELECT id, name_zh FROM units WHERE name_zh IS NOT NULL AND name_zh != ''"):
        key = _norm_zh(name)
        if key:
            out.setdefault(key, []).append(cid)
    return out


def _en_to_ids(conn: sqlite3.Connection) -> Dict[str, List[str]]:
    """归一化英文名 → **全部**同名 unit id。

    同一张兵牌会被 Wahapedia 挂在多个阵营下（如 Skitarii Rangers 同时在 AdM 与 QI）。
    旧实现是 {名字: 单个id}，字典后写覆盖前写 → 只有一行拿到中文，另一行在图鉴里
    显示英文。这里返回列表，调用方对每一行都回填。
    """
    out: Dict[str, List[str]] = {}
    for cid, name in conn.execute("SELECT id, name_en FROM units"):
        key = _norm_en(name)
        if key:
            out.setdefault(key, []).append(cid)
    return out


def populate_zh_details(db_path, details: List[dict]) -> Dict[str, int]:
    """把黑图书馆中文 datasheet 灌进 `unit_zh_detail` 表（canonical_id 经 name_en 匹配）。

    Five reviewed raw-source bindings resolve before name matching, independently
    of old Chinese names or inventory spellings, with exact canonical guards.
    Other records retain the existing name-matching behavior below.

    英文名对不上时退到**中文名桥**：黑图与库里的英文名在单复数/头衔前缀上会差
    （`Hellflayer` vs `Hellflayers`、`Warsmith Kravek Morne` vs `Kravek Morne`），
    这类只差写法的单位靠中文名能一对一接上。中文名桥**只认一对一**——归一化后
    在黑图侧或库侧有歧义就整条放弃，宁可少灌一行也不错配到另一张兵牌。

    英文=权威真值不动；本表是叠加的中文原生内容层（属性/能力/武器/简介）。
    幂等：建表 IF NOT EXISTS + 先删本源旧行。
    返回 {records, matched, matched_by_zh, unmatched, no_detail}。
    """
    conn = sqlite3.connect(str(db_path))
    try:
        conn.execute("BEGIN")
        conn.execute("""
            CREATE TABLE IF NOT EXISTS unit_zh_detail (
                canonical_id TEXT PRIMARY KEY,
                name_zh      TEXT,
                faction_zh   TEXT,
                score        INTEGER,
                stats_json   TEXT,
                abilities_json TEXT,
                weapons_json TEXT,
                intro_json   TEXT,
                source       TEXT DEFAULT 'blackforum'
            )""")
        # Keep source attribution beside the existing detail schema so legacy
        # readers and their explicit column contracts remain unchanged. This is
        # captured from the accepted record, never inferred from Chinese names.
        conn.execute("""
            CREATE TABLE IF NOT EXISTS blacklibrary_detail_identity (
                canonical_id TEXT PRIMARY KEY,
                source_id TEXT,
                source_name_en TEXT,
                source_faction_zh TEXT,
                canonical_name_en TEXT,
                faction_id TEXT
            )""")
        conn.execute("DELETE FROM unit_zh_detail WHERE source = 'blackforum'")
        conn.execute("DELETE FROM blacklibrary_detail_identity")
        en2ids = _en_to_ids(conn)
        zh2ids = _zh_to_ids(conn)
        from db_compile.blacklibrary_identity import scoped_detail_ids, source_bound_detail_ids
        columns = {r[1] for r in conn.execute("PRAGMA table_info(units)")}
        factions = (dict(conn.execute("SELECT id, faction_id FROM units"))
                    if "faction_id" in columns else {})

        def eligible(record, candidates):
            bound = source_bound_detail_ids(conn, record)
            if bound is not None:
                return bound
            return scoped_detail_ids(record, candidates or [], factions)
        # 黑图侧同一中文名出现多次 → 这个中文名不具备唯一指向，退出中文名桥
        zh_dupes = set()
        seen_zh = set()
        for r in details:
            k = _norm_zh(r.get("name_zh"))
            if not k:
                continue
            if k in seen_zh:
                zh_dupes.add(k)
            seen_zh.add(k)
        # 已被英文名认领的行不许中文名桥再碰：否则谁后写谁赢，同一 canonical_id
        # 会被另一张兵牌的中文层覆盖，且从表里完全看不出来
        claimed = {cid for r in details
                   for cid in eligible(r, en2ids.get(_norm_en(r.get("name_en")), []))}
        matched = matched_by_zh = no_detail = identity_rejected = 0
        for r in details:
            candidates = en2ids.get(_norm_en(r.get("name_en")))
            cids = eligible(r, candidates)
            via_zh = False
            if not cids:
                zk = _norm_zh(r.get("name_zh"))
                # 库侧同名多行是合法的（同一兵牌挂多阵营），黑图侧重名才是歧义
                if zk and zk not in zh_dupes:
                    cids = eligible(r, [c for c in zh2ids.get(zk, []) if c not in claimed])
                    via_zh = bool(cids)
            if not cids:
                if candidates:
                    identity_rejected += 1
                continue
            det = r.get("detail")
            if not det:
                no_detail += 1
                continue
            weapons = {"射击武器": det.get("射击武器"), "近战武器": det.get("近战武器")}
            # 同名多行＝同一张兵牌的多阵营副本，每行都灌；武器名后续由
            # zh_weapons 按数值指纹逐行配对，配不上就留英文，不会因此错配
            for cid in cids:
                # Only a fully guarded binding can restore a discarded name.
                # Leave any separately supplied higher-authority name intact.
                if source_bound_detail_ids(conn, r):
                    conn.execute(
                        "UPDATE units SET name_zh = ? WHERE id = ? "
                        "AND (name_zh IS NULL OR name_zh = '')", (r.get("name_zh"), cid))
                conn.execute(
                    "INSERT OR REPLACE INTO unit_zh_detail "
                    "(canonical_id, name_zh, faction_zh, score, stats_json, "
                    " abilities_json, weapons_json, intro_json, source) "
                    "VALUES (?,?,?,?,?,?,?,?, 'blackforum')",
                    (cid, r.get("name_zh"), r.get("faction_zh"), r.get("score"),
                     json.dumps(_clean_stats(det), ensure_ascii=False),
                     json.dumps(det.get("能力"), ensure_ascii=False),
                     json.dumps(weapons, ensure_ascii=False),
                     json.dumps(det.get("简介"), ensure_ascii=False)))
                source_id = r.get("id")
                source_id = (str(source_id) if isinstance(source_id, (str, int))
                             and not isinstance(source_id, bool) else None)
                canonical_name = conn.execute(
                    "SELECT name_en FROM units WHERE id=?", (cid,)).fetchone()[0]
                conn.execute(
                    "INSERT OR REPLACE INTO blacklibrary_detail_identity "
                    "(canonical_id,source_id,source_name_en,source_faction_zh,"
                    "canonical_name_en,faction_id) "
                    "VALUES (?,?,?,?,?,?)",
                    (cid, source_id, r.get("name_en"), r.get("faction_zh"),
                     canonical_name, factions.get(cid)))
            matched += 1
            matched_by_zh += 1 if via_zh else 0
        conn.commit()
        return {"records": len(details), "matched": matched,
                "matched_by_zh": matched_by_zh,
                "unmatched": len(details) - matched - no_detail, "no_detail": no_detail,
                "identity_rejected": identity_rejected}
    finally:
        conn.close()


def fill_name_zh(db_path, units: List[dict]) -> Dict[str, int]:
    """用黑图书馆中文名补 units.name_zh 的空缺（不覆盖已有值，英文权威不动）。"""
    conn = sqlite3.connect(str(db_path))
    try:
        en2ids = _en_to_ids(conn)
        filled = 0
        for u in units:
            zh = (u.get("unitName") or "").strip()
            cids = en2ids.get(_norm_en(u.get("unitEnglishName")))
            if not cids or not zh:
                continue
            for cid in cids:      # 同名多行全填（名字就是名字，与挂在哪个阵营无关）
                cur = conn.execute(
                    "UPDATE units SET name_zh = ? "
                    "WHERE id = ? AND (name_zh IS NULL OR name_zh = '')", (zh, cid))
                filled += cur.rowcount
        conn.commit()
        return {"filled": filled}
    finally:
        conn.close()


def _collect_text(node) -> list:
    """递归从 content 节点里抠出所有 text（结构有 str/dict/list 多种变体）。"""
    out = []
    if isinstance(node, str):
        out.append(node)
    elif isinstance(node, dict):
        if isinstance(node.get("text"), str):
            out.append(node["text"])
        if node.get("content") is not None:
            out += _collect_text(node["content"])
    elif isinstance(node, list):
        for x in node:
            out += _collect_text(x)
    return out


def _flatten_ability(ab: dict) -> str:
    """能力 JSON → 「名称：正文」纯文本。"""
    if not isinstance(ab, dict):
        return ""
    name = ab.get("name") or ""
    body = "".join(_collect_text(ab.get("content"))).strip()
    return f"{name}：{body}" if body else name


def _flatten_weapon(w: dict, melee: bool) -> str:
    """武器 JSON → 一行属性摘要。"""
    tag = "近战" if melee else "射击"
    skill = "、".join(w.get("skill") or [])
    core = (f"攻击{w.get('攻击次数','?')} 命中{w.get('命中','?')} "
            f"S{w.get('造伤','?')} AP{w.get('破甲','?')} D{w.get('伤害','?')}")
    rng = "" if melee else f"射程{w.get('射程','?')}\" "
    tail = f"（{skill}）" if skill else ""
    return f"- [{tag}] {w.get('name','?')}：{rng}{core}{tail}"


def reviewed_abilities(conn: sqlite3.Connection, canonical_id: str,
                       raw: Optional[List[dict]]) -> Optional[List[dict]]:
    """Project reviewed source fragments without changing either stored source.

    Unreviewed units retain their existing display policy. Reviewed units always
    cover the current official rows, falling back to English on source drift.
    """
    from db_compile.ability_localization import is_reviewed_unit, project_reviewed_abilities
    if not is_reviewed_unit(canonical_id):
        return None
    rows = conn.execute(
        "SELECT name_en, text_zh FROM abilities WHERE owner_id=? ORDER BY rowid",
        (canonical_id,)).fetchall()
    english = [{"name_en": r[0], "text": r[1] or ""} for r in rows]
    return project_reviewed_abilities(canonical_id, raw or [], english)


def build_blacklibrary_docs(db_path):
    """把 unit_zh_detail 全表渲染成检索文档（每单位一个 chunk：属性+武器+能力全文）。

    供 ingest.py 注入 L1 索引：黑图书馆中文原生内容进检索层，规则/能力题可召回干净中文，
    补汉化 PDF 的不全。返回 List[Document]（book='黑图书馆'）。表不存在返回 []。

    Every emitted document carries the accepted source and canonical identities.
    Legacy unattributed projections must be repopulated; existing vector UUIDs
    cannot be assigned to a canonical identity from their Chinese names alone.
    """
    from langchain_core.documents import Document

    conn = sqlite3.connect(str(db_path))
    try:
        try:
            rows = conn.execute(
                "SELECT canonical_id, name_zh, faction_zh, stats_json, "
                "abilities_json, weapons_json FROM unit_zh_detail "
                "WHERE source='blackforum'").fetchall()
        except sqlite3.OperationalError:
            return []
        from db_compile.lifecycle import Lifecycle
        from db_compile.source_reconcile import profile_translation_revisions, requires_current_english
        profiles = profile_translation_revisions(conn)
        archived_ids = Lifecycle(conn).archived_unit_ids(conn)
        rows = [row for row in rows if row[0] not in archived_ids
                and not requires_current_english(conn, row[0])]
        identities = {}
        if rows:
            if not conn.execute(
                    "SELECT 1 FROM sqlite_master WHERE type='table' "
                    "AND name='blacklibrary_detail_identity'").fetchone():
                raise ValueError("Black Library document identity unavailable; "
                                 "repopulate Chinese details before rendering")
            for row in rows:
                cid = row[0]
                identity = conn.execute(
                    "SELECT i.source_id,i.source_name_en,i.source_faction_zh,"
                    "i.canonical_name_en,i.faction_id,u.name_en,u.faction_id "
                    "FROM blacklibrary_detail_identity i JOIN units u "
                    "ON u.id=i.canonical_id WHERE i.canonical_id=?", (cid,)).fetchone()
                if (not identity or not all(identity[:5])
                        or identity[2] != row[2] or identity[3:5] != identity[5:7]):
                    raise ValueError(f"Black Library document identity invalid for {cid}; "
                                     "repopulate Chinese details before rendering")
                identities[cid] = {
                    "canonical_id": cid, "source_id": identity[0],
                    "source_name_en": identity[1], "source_faction_zh": identity[2],
                    "canonical_name_en": identity[3], "faction_id": identity[4]}
        projected = {}
        for row in rows:
            value = reviewed_abilities(conn, row[0], json.loads(row[4]) if row[4] else [])
            if value is not None:
                # This chunk cites Black Library. Official English fallbacks
                # belong in the structured tool/wiki, never under that citation.
                projected[row[0]] = [a for a in value if a["source"] == "blacklibrary"]
    finally:
        conn.close()

    docs = []
    for cid, name_zh, faction_zh, stats_j, ab_j, w_j in rows:
        if not name_zh:
            continue
        # 不渲染黑图书馆分数：它无版本标记，会成为绕过官方 MFM 权威链的第 4 个点数源，
        # 经 classic 检索直接流入回答。点数一律走 L3 的 units.points_json(官方 MFM 覆写)。
        lines = [f"## {name_zh}", f"所属：{faction_zh or '未知'}"]
        omitted = profiles.get(cid, set())
        # 属性（unitBase=底盘尺寸——建模/摆位的关键数据，随属性行一并渲染）
        stats = json.loads(stats_j) if stats_j and "stats" not in omitted else []
        for m in stats:
            base = f" 底盘{m.get('unitBase')}" if m.get("unitBase") else ""
            lines.append(
                f"**{m.get('unitName') or name_zh}**：M{m.get('m','?')}\" "
                f"T{m.get('t','?')} SV{m.get('sv','?')}+ W{m.get('w','?')} "
                f"LD{m.get('ld','?')} OC{m.get('oc','?')}{base}")
        # 武器
        weapons = json.loads(w_j) if w_j and "weapons" not in omitted else {}
        wl = [_flatten_weapon(x, False) for x in (weapons.get("射击武器") or [])]
        wl += [_flatten_weapon(x, True) for x in (weapons.get("近战武器") or [])]
        if wl:
            lines.append("**武器**")
            lines.extend(wl)
        # 能力全文
        abilities = projected.get(cid, json.loads(ab_j) if ab_j else [])
        ab_txt = [_flatten_ability(a) for a in abilities if _flatten_ability(a)]
        if ab_txt:
            lines.append("**能力**")
            lines.extend(f"- {t}" for t in ab_txt)

        metadata = {"source": "blacklibrary", "book": "黑图书馆",
                    "unit": name_zh, "page": 0, **identities[cid]}
        if omitted:
            metadata["omitted_profile_sections"] = sorted(omitted)
        docs.append(Document(page_content="\n".join(lines).strip(), metadata=metadata))
    return docs


def load_zh_detail(db_path, canonical_id: str) -> Optional[dict]:
    """读某单位的中文原生 datasheet（供 get_datasheet 附加中文层）。表不存在返回 None。"""
    conn = sqlite3.connect(str(db_path))
    try:
        try:
            row = conn.execute(
                "SELECT name_zh, faction_zh, stats_json, abilities_json, weapons_json "
                "FROM unit_zh_detail WHERE canonical_id = ?", (canonical_id,)).fetchone()
        except sqlite3.OperationalError:
            return None
        if not row:
            return None
        from db_compile.source_reconcile import profile_translation_revisions, requires_current_english
        omitted = profile_translation_revisions(conn, canonical_id).get(canonical_id, ())
        current_english = requires_current_english(conn, canonical_id)
        abilities = json.loads(row[3]) if row[3] and not current_english else None
        if not current_english:
            projected = reviewed_abilities(conn, canonical_id, abilities or [])
            if projected is not None:
                abilities = projected
        return {
            "name_zh": row[0], "faction_zh": row[1],
            "属性": json.loads(row[2]) if row[2] and "stats" not in omitted else [],
            "能力": abilities,
            "武器": json.loads(row[4]) if row[4] and "weapons" not in omitted else None,
        }
    finally:
        conn.close()


# ── 单位中文名的人工补译层（黑图没收录的现役单位）────────────────────

UNIT_OVERRIDES_PATH = Path(__file__).resolve().parent / "zh_unit_overrides.json"


def load_unit_overrides(path: Optional[Path] = None) -> Dict[str, str]:
    """{英文单位名: 中文名}。文件缺失＝还没补译，不是错误。"""
    p = Path(path) if path else UNIT_OVERRIDES_PATH
    if not p.exists():
        return {}
    try:
        data = json.loads(p.read_text(encoding="utf-8"))
    except (json.JSONDecodeError, OSError):
        return {}
    terms = data.get("units") if isinstance(data, dict) else None
    return {str(k): str(v) for k, v in (terms or {}).items() if k and v}


def apply_unit_name_overrides(db_path, overrides: Optional[Dict[str, str]] = None
                              ) -> Dict[str, int]:
    """人工译名盖到 units.name_zh（同名多行全填）。优先级最高——黑图没有的才在这。

    与 fill_name_zh 一样按归一化英文名匹配，所以大小写/连字符写法不影响命中。
    """
    terms = overrides if overrides is not None else load_unit_overrides()
    if not terms:
        return {"terms": 0, "filled": 0}
    conn = sqlite3.connect(str(db_path))
    try:
        en2ids = _en_to_ids(conn)
        filled = 0
        for en, zh in terms.items():
            for cid in en2ids.get(_norm_en(en), []):
                cur = conn.execute(
                    "UPDATE units SET name_zh = ? WHERE id = ?", (zh, cid))
                filled += cur.rowcount
        conn.commit()
        return {"terms": len(terms), "filled": filled}
    finally:
        conn.close()
