"""tests/test_wiki_keyword_index.py — 武器词条（USR）索引与反查。

守三件事：
  ① 归一化正确（不归一化实测会得到 518 个假 distinct，真值 46）
  ② 分档判定不骗人（通用 / 过渡期 / 单位特有，依据是官方核心规则）
  ③ 索引里的每一条链接都指向**真实存在**的页（生成物不进 lint 的断链扫描，
     所以它的链接正确性只能由本文件保证）
"""
from __future__ import annotations

import json
import re
from urllib.parse import unquote
from pathlib import Path

import pytest

from wiki_engine.keyword_index import (DEFAULT_PDF, KeywordStat, QuickRefEntry,
                                       build_payload, classify, collect, render_index,
                                       engine_status, generate, load_glossary,
                                       normalize_keyword, parse_quickref,
                                       _rule_page, _zh_base)
from wiki_engine.core_rules_zh import ZH_PDF

REPO = Path(__file__).resolve().parent.parent
DB = REPO / "db" / "wh40k.sqlite"
WIKI = REPO / "wiki"
PDF = REPO / DEFAULT_PDF

needs_db = pytest.mark.skipif(not DB.exists(), reason="需要 db/wh40k.sqlite")
needs_pdf = pytest.mark.skipif(not PDF.exists() or not (REPO / ZH_PDF).exists(),
                               reason="需要官方中英核心规则 PDF")


# ── 归一化 ────────────────────────────────────────────────────────

@pytest.mark.parametrize("raw,base,param", [
    ("RAPID FIRE 2", "RAPID FIRE", "2"),
    ("rapid fire d6+3", "RAPID FIRE", "D6+3"),       # 骰子档位，不能塌成常量
    ("ANTI-INFANTRY 4+", "ANTI-INFANTRY", "4+"),     # 命中门槛不是攻击次数
    ("  twin-linked  ", "TWIN-LINKED", None),
    ("BLAST", "BLAST", None),
    ("SUSTAINED HITS D", "SUSTAINED HITS", "D"),
])
def test_normalize_keyword(raw, base, param):
    assert normalize_keyword(raw) == (base, param)


def test_normalize_does_not_eat_name_digits():
    """词条名自带的数字不能被当成档位剥掉（回归护栏）。"""
    assert normalize_keyword("C'TAN POWER")[0] == "C'TAN POWER"
    assert normalize_keyword("PLASMA WARHEAD")[0] == "PLASMA WARHEAD"


# ── Official numbered abilities ───────────────────────────────────

@needs_pdf
def test_parse_quickref_covers_11e_keywords():
    qr = parse_quickref(PDF)
    assert len(qr) == 35
    for name in ("CLEAVE", "CLOSE-QUARTERS", "PSYCHIC", "SUSTAINED HITS",
                 "ONE SHOT", "BLAST", "RAPID FIRE"):
        assert name in qr, "官方核心规则漏了 {}".format(name)
    assert qr["CLEAVE"].name_zh == "劈砍"
    assert qr["CLEAVE"].section == "24.06"
    assert qr["CLOSE-QUARTERS"].section == "24.07"
    assert qr["PSYCHIC"].section == "24.29"


@needs_pdf
def test_official_source_supplies_previously_omitted_sections():
    """Numbering comes from official headings, not the retiring table's omissions."""
    qr = parse_quickref(PDF)
    assert qr["SUSTAINED HITS"].section == "24.36"
    assert qr["PISTOL"].section == "24.27"


def test_parse_quickref_missing_file_raises(tmp_path):
    """PDF 缺失时必须抛错。静默返回空 → 46 个词条会全被归进「单位特有」，
    页面看着正常、实际全错。"""
    with pytest.raises(FileNotFoundError):
        parse_quickref(tmp_path / "nope.pdf")


def test_parse_quickref_too_few_entries_raises(tmp_path):
    """PDF 换版/文本层坏掉时也要吼，不能拿半张表当真源。"""
    import fitz

    doc = fitz.open()
    page = doc.new_page()
    page.insert_text((72, 72), "nothing useful here")
    target = tmp_path / "broken.pdf"
    doc.save(str(target))
    doc.close()
    # Supply both real PDF inputs so the malformed English headings, rather than
    # a missing default Chinese companion, are the reason this call fails.
    companion = tmp_path / "chinese.pdf"
    with fitz.open() as doc:
        page = doc.new_page()
        page.insert_text((72, 72), "[爆炸] 24.05\n这是配对测试正文。", fontname="china-s")
        doc.save(str(companion))
    with pytest.raises(ValueError, match=r"Official Core Rules chapter 24 incomplete/changed \(English\)"):
        parse_quickref(target, companion)


# ── 分档 ──────────────────────────────────────────────────────────

@needs_pdf
def test_classify_three_buckets():
    qr = parse_quickref(PDF)
    assert classify("BLAST", qr) == "universal"
    assert classify("ANTI-VEHICLE", qr) == "universal"      # ANTI-X 全族归 ANTI
    # 官方 24.27 [手枪] 仍在册、与 24.07 [近距离] 规则等同，正被逐步取代 → 过渡期
    assert classify("PISTOL", qr) == "transitional"
    assert classify("BUBBLECHUKKA", qr) == "unit-specific"
    assert classify("C'TAN POWER", qr) == "unit-specific"


def test_engine_status_is_honest():
    """「仅标注」不能说成「数值建模」——模拟器报告的诚实度依赖这条。"""
    assert engine_status("BLAST") == "数值建模"
    assert engine_status("ANTI-INFANTRY") == "数值建模"
    assert engine_status("PRECISION") == "仅标注"           # 点名附着角色未建模
    assert engine_status("PISTOL") == "仅标注"
    assert engine_status("BUBBLECHUKKA") == "未纳入"


# ── 规则页解析 ────────────────────────────────────────────────────

def test_rule_page_follows_alias_not_only_slug():
    """页名与词条名常不一致：[PSYCHIC] 的页叫 psychic-attacks、
    [CLOSE-QUARTERS] 的页仍叫 pistol。只按 slug 找会误判成「没有规则页」。"""
    assert _rule_page("PSYCHIC", WIKI, "灵能") == "core-rules/psychic-attacks.md"
    assert _rule_page("CLOSE-QUARTERS", WIKI, "近距离") == "core-rules/pistol.md"
    assert _rule_page("ANTI-VEHICLE", WIKI, "针对载具") == "core-rules/anti.md"
    assert _rule_page("BUBBLECHUKKA", WIKI, "泡泡炮") is None   # 无页就是无页，不造红链


def test_numbered_keyword_links_to_published_section():
    stats = {"BLAST": KeywordStat("BLAST")}
    quickref = {"BLAST": QuickRefEntry("BLAST", "爆炸", "24.05")}
    text = render_index(stats, quickref, {}, WIKI)
    assert "[24.05](../core-rules/sections/24-core-abilities.md#爆炸-2405)" in text
    item = build_payload(stats, quickref, {}, WIKI)["items"][0]
    assert (item["ruleSection"], item["ruleSlug"]) == ("24.05", "24-core-abilities")


def test_numbered_keyword_stays_plain_when_section_missing(tmp_path):
    # Keep the real chapter and its folded English headings, but remove the
    # top-level numbered heading for BLAST so it no longer has a section target.
    rel = Path("core-rules/sections/24-core-abilities.md")
    chapter = tmp_path / rel
    chapter.parent.mkdir(parents=True)
    text = (WIKI / rel).read_text(encoding="utf-8")
    chapter.write_text(text.replace("## [爆炸] 24.05", "### [爆炸] 24.05", 1),
                       encoding="utf-8")
    stats = {"BLAST": KeywordStat("BLAST")}
    quickref = {"BLAST": QuickRefEntry("BLAST", "爆炸", "24.05")}
    text = render_index(stats, quickref, {}, tmp_path)
    assert " | BLAST | 24.05 | " in text
    item = build_payload(stats, quickref, {}, tmp_path)["items"][0]
    assert item["section"] == "24.05"
    assert (item["ruleSection"], item["ruleSlug"]) == (None, None)


# ── 真库端到端 ────────────────────────────────────────────────────

@needs_db
@needs_pdf
def test_generate_index_is_complete_and_linked(tmp_path):
    # out_root=tmp_path：读真库 + 真 wiki 页（断链判定要的就是真页），但**写去临时目录**。
    # 从前这里直接写 wiki/indexes/，跑一次 pytest 就把仓库产物弄脏，
    # 下一轮 gnhf 以 "Working tree is not clean" 秒退。产物只准由
    # `python -m wiki_engine keywords` 正规生成。
    rep = generate(DB, WIKI, PDF, out_root=tmp_path)
    text = (tmp_path / "indexes" / "keywords.md").read_text(encoding="utf-8")

    # 对账：三档之和 == 词条总数（不许有词条掉出分档）
    assert sum(rep["groups"].values()) == rep["keywords"]
    assert rep["keywords"] >= 40
    assert rep["groups"]["universal"] >= 30

    # 三档小节都在
    for title in ("通用武器词条", "过渡期词条", "单位特有词条", "反查：哪些武器带这个词条"):
        assert "## {}".format(title) in text or "## {}（".format(title) in text

    # 每个通用词条都链到真实存在的规则页
    section = text.split("## 通用武器词条")[1].split("## 过渡期")[0]
    rows = [l for l in section.splitlines()
            if l.startswith("| ") and not l.startswith("| 词条") and not l.startswith("|---")]
    assert len(rows) >= 30
    for row in rows:
        assert row.startswith("| [[core-rules/"), "通用词条未链到规则页：{}".format(row)

    # 索引里出现的每一个链接目标都必须真实存在（生成物不进 lint 断链扫描）
    for target in set(re.findall(r"\[\[([^\]|\\]+)", text)):
        assert (WIKI / target).exists(), "索引里有断链：{}".format(target)


def test_published_keyword_section_links_reconcile():
    from web_api.core_rules_browse import chapter_detail

    index = WIKI / "indexes" / "keywords.md"
    items = json.loads(index.with_suffix(".json").read_text(encoding="utf-8"))["items"]
    rows = [line for line in index.read_text(encoding="utf-8").splitlines()
            if line.startswith("| ") and " | " in line]
    markdown_targets = {}
    for row in rows:
        _, base, cell, *_ = row.split(" | ")
        match = re.fullmatch(r"\[(\d{2}\.\d{2})\]\(([^#]+)#([^)]*)\)", cell)
        if match:
            markdown_targets[base] = match.groups()

    linked = {item["base"]: item for item in items if item.get("ruleSlug")}
    assert len(linked) == len(markdown_targets) == 37
    assert set(linked) == set(markdown_targets)
    assert len(items) - len(linked) == 13
    for base, item in linked.items():
        number, href, fragment = markdown_targets[base]
        assert item["section"] == item["ruleSection"] == number
        assert href == "../core-rules/sections/{}.md".format(item["ruleSlug"])
        assert (index.parent / href).is_file()
        chapter = chapter_detail(item["ruleSlug"])
        section, = [section for section in chapter.sections if section.number == number]
        # All currently linked headings have only letters, spacing, square
        # brackets and a numbered suffix (with one source footer exception).
        expected = "".join(c for c in section.title.lower() if c.isalnum() or c in " _-")
        assert unquote(fragment) == expected.replace(" ", "-")


@needs_db
def test_collect_pairs_match_recount():
    """统计口径可复算：(武器行, 词条) 对数 == 各词条 rows 之和。"""
    stats, tally = collect(DB)
    assert tally["pairs"] == sum(s.rows for s in stats.values())
    assert tally["pairs"] > 5000
    # 归一化生效：档位变体不会各成一条基础词条
    assert "RAPID FIRE 2" not in stats and "RAPID FIRE" in stats
    assert len(stats) < 60, "疑似未归一化（真值 ~46）"


@needs_db
def test_every_keyword_has_chinese_name():
    """索引是给中文读者看的：词条列不许出现裸英文。"""
    stats, _ = collect(DB)
    gloss = load_glossary(DB)
    missing = [b for b, st in stats.items() if not _zh_base(b, st.variants, gloss)]
    assert not missing, "无中文名的词条：{}".format(missing)
