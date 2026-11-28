"""Project recorded citation metadata without inferring effective dates."""
from __future__ import annotations

import json
import logging
import re
from datetime import date, datetime
from urllib.parse import urlparse

from db_compile.source_reconcile import _read_source_history


_log = logging.getLogger(__name__)
_MFM = "Munitorum Field Manual (MFM)"


def citation(name, recorded_at=None, date_kind=None, **fields):
    """Keep the recorded calendar day and its meaning distinct from effective dates."""
    day = None
    if isinstance(recorded_at, str):
        try:
            parsed = (date.fromisoformat(recorded_at) if len(recorded_at) == 10 else
                      datetime.fromisoformat(recorded_at.replace("Z", "+00:00")).date())
            day = parsed.isoformat()
        except ValueError:
            pass
    result = {"name": name, "date": day, "date_kind": date_kind if day else None}
    if day is None:
        result["date_note"] = "未记录可用的来源日期。"
    return {**result, **{key: value for key, value in fields.items() if value is not None}}


def body_sources(conn, unit_id):
    # Some legacy/test databases expose only identity columns on datasheets.
    columns = {row[1] for row in conn.execute("PRAGMA table_info(datasheets)")}
    metadata = [column if column in columns else "NULL" for column in ("source_id", "link")]
    row = (conn.execute("SELECT " + ", ".join(metadata) + " FROM datasheets WHERE id=?",
                        (unit_id,)).fetchone() if "id" in columns else None)
    source_id, link = row or (None, None)
    mirror = urlparse(link or "").hostname == "wahapedia.ru"
    sources = []
    try:
        current, history = _read_source_history(conn, unit_id)
    except ValueError as exc:
        _log.warning("Unable to read official source provenance for %s: %s", unit_id, exc)
        current, history = None, {}
        sources.append(citation(
            "官方兵牌来源（溯源记录不可读）", scope="datasheet",
            provenance_status="unreadable",
            provenance_note="来源历史记录不可读取，未采用其日期。"))
    if mirror:
        # The mirror's source_id has no book-title/date catalogue in SQLite.
        sources.append(citation("Wahapedia", scope="datasheet_base", source_id=source_id or None,
                                url=link, edition="10" if "/wh40k10ed/" in link else None))
    normalized_local = re.fullmatch(r"(Faction Pack [^/]+)/page_(\d+)", source_id or "")
    if normalized_local:
        name, page = normalized_local.groups()
        sources.append(citation(name, scope="datasheet", page=int(page)))
    for source in current or []:
        url = source["url"]
        filename = urlparse(url).path.rsplit("/", 1)[-1]
        # Use the stored title, or cite the actual filename instead of inventing one.
        name = source.get("title")
        if source.get("kind") == "official-preview-image":
            name = name or "Warhammer Community 官方预览"
            scope = "preview"
        else:
            scope = "datasheet" if source_id == url else "recorded_body_overlay"
        if source.get("published"):
            recorded_at, date_kind = source["published"], "publication"
        elif source.get("source_date") or source.get("date"):
            recorded_at, date_kind = source.get("source_date") or source["date"], "source_date"
        else:
            recorded_at, date_kind = max(history, default=None), "recorded_revision"
        sources.append(citation(name or filename, recorded_at, date_kind, scope=scope,
                                url=url, page=source.get("page"), version=source.get("version"),
                                article=source.get("article")))
    return sources or [citation("结构库兵牌（未记录书名）", scope="datasheet",
                                source_id=source_id or None, url=link or None)]


def canonical_points_source(points_json, points):
    try:
        data = json.loads(points_json or "{}")
    except (TypeError, ValueError):
        return None
    mfm = data.get("mfm") if isinstance(data, dict) else None
    if isinstance(mfm, dict):
        captured_at, url = mfm.get("fetched_at"), mfm.get("source_url")
        if mfm.get("current") is False:
            return citation(_MFM if captured_at or url else "结构库历史点数（未记录价格来源）",
                            captured_at, "snapshot_capture", status="historical", url=url,
                            mfm_checked_at=mfm.get("checked_at"))
        if mfm.get("current") is True:
            return citation(_MFM, captured_at, "snapshot_capture", status="published_snapshot",
                            url=url, fetched_at=captured_at)
        if points is not None:
            return citation("结构库已存点数（未标记为当前）", status="stored_not_current")
    if points is not None:
        return citation("结构库点数（未记录价格来源）", status="stored")
    return None


def ledger_points_sources(rows):
    citations = []
    for row in rows:
        entry = citation(_MFM, row.get("fetched_at"), "snapshot_capture",
                         status="published_snapshot", url=row.get("source_url"),
                         faction_slug=row.get("faction_slug"))
        if entry not in citations:
            citations.append(entry)
    return citations


def with_ledger_points_sources(entry):
    return {"points_sources": ledger_points_sources(entry["official_prices"]), **entry,
            "candidates": [{"points_sources": ledger_points_sources(candidate["official_prices"]),
                            **candidate} for candidate in entry.get("candidates", [])]}
