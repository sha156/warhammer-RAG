"""
app.py — 战锤40K规则书 RAG 问答系统
=====================================
架构：
  检索层：FAISS 向量检索 + BM25 关键词检索（jieba 中文分词）→ RRF 融合
          查询扩展：常见社区译名 → 库内规则书译名（UNIT_ALIASES）
  重排层：默认关闭（实测 ms-marco 系列对中文重排差于 RRF 顺序，见 USE_RERANKER 注释）
  生成层：DeepSeek / ZhipuAI（可在侧边栏切换）
  界面层：Streamlit 聊天 UI + 元数据过滤 + 来源引用

运行：
  .\.venv\Scripts\streamlit.exe run app.py
"""

from __future__ import annotations

import os
import time
import json
import re
import sys
from pathlib import Path

# ── 镜像设置（必须在 HuggingFace 相关导入前）──
os.environ["HF_ENDPOINT"] = "https://hf-mirror.com"
os.environ["TOKENIZERS_PARALLELISM"] = "false"

try:
    import jieba
    import streamlit as st
    from langchain_community.document_loaders import PyMuPDFLoader
    from langchain_community.vectorstores import FAISS
    from langchain_community.retrievers import BM25Retriever
    from langchain_core.documents import Document
    from langchain_openai import ChatOpenAI
    from langchain_core.prompts import ChatPromptTemplate
    from langchain_core.output_parsers import StrOutputParser
    from flashrank import Ranker, RerankRequest
    from hf_embeddings_compat import build_huggingface_embeddings
except ModuleNotFoundError as exc:
    missing_pkg = exc.name or "required package"
    raise ModuleNotFoundError(
        f"Current Python environment is missing `{missing_pkg}`: {sys.executable}\n"
        "Start Streamlit with the project virtualenv instead:\n"
        r"  .\.venv\Scripts\python.exe -m streamlit run app.py"
    ) from exc

# ══════════════════════════════════════════════
#  全局配置
# ══════════════════════════════════════════════
VECTOR_STORE_PATH = Path("local_vector_store")
DATA_DIR          = Path("data")
EMBED_MODEL_NAME  = "BAAI/bge-m3"
EMBED_MODEL_CACHE = "./opt"


def resolve_embed_model() -> str:
    """优先返回本地完整快照的绝对路径，避免 sentence-transformers 联网核对模型。

    代理不稳时（Clash 抽风），HF 会对 hf-mirror 发 HEAD 请求核对模型并重试到超时，
    导致嵌入初始化失败。模型已缓存时直接传本地快照目录（含 modules.json 的完整 ST 模型）
    即走离线加载；找不到本地快照才回退到线上名（首次下载）。
    """
    snapshots = Path(EMBED_MODEL_CACHE) / "models--BAAI--bge-m3" / "snapshots"
    if snapshots.is_dir():
        for snap in sorted(snapshots.iterdir()):
            if (snap / "modules.json").exists():
                return str(snap.resolve())
    return EMBED_MODEL_NAME
RERANKER_MODEL    = "ms-marco-MiniLM-L-12-v2"   # FlashRank 本地模型名
# 实测（2026-07-04，16 个失败案例基准）：ms-marco 系列（含 MultiBERT 多语言版）
# 对中文查询的重排效果差于 RRF 融合顺序（命中@8：RRF 13/14 vs MultiBERT 12/14），
# 且旧代码调用 reranker.rank() 在 flashrank 0.2.x 下从未生效，77% 基线即纯 RRF。
# 故默认关闭；换用真正的中文重排模型（如 bge-reranker）时再开。
USE_RERANKER      = False

# 检索参数
FAISS_TOP_K   = 30   # 向量召回数量
RULES_FLOOR_K = 2    # 11版规则层保底条数（中文查询对英文核心规则跨语排名失利时的兜底）
# 规则层保底专用 fetch_k：langchain FAISS 的 filter 先取 fetch_k 个向量近邻再按元数据过滤，
# 而规则层（layer=rules，11版核心规则）仅 141 个 chunk。S2 跨语实测证实：某些冷门英文
# 术语（如 psychic/命中修正上限）与中文查询语义距离大，规则 chunk 排在 200 名候选池外→
# 过滤后为空、保底失效。取 ≥ 全库规模保证 141 个规则 chunk 全进候选池、取到精确 top-K。
RULES_FLOOR_FETCH_K = 8000
BM25_TOP_K    = 15   # BM25 召回数量
RERANK_TOP_N  = 8    # Rerank 后保留数量


# ══════════════════════════════════════════════
#  中文分词（BM25 用）
# ══════════════════════════════════════════════
# BM25Retriever 默认按空格分词（text.split()），对中文完全无效——
# 整句变成一个 token，关键词永远匹配不上。必须用 jieba 分词。
_BM25_STOPWORDS = frozenset(
    "的 了 是 和 与 或 在 各 其 该 之 为 有 无 多少 什么 怎么 如何 哪些 请 吗 呢 "
    "、 。 ， ？ ！ ： ； （ ） 「 」 【 】 | - ? , . ( )".split()
)


def chinese_tokenize(text: str) -> list[str]:
    """jieba 搜索引擎模式分词 + 去停用词，用于 BM25 建索引和查询。"""
    return [
        tok for tok in jieba.cut_for_search(text)
        if tok.strip() and tok not in _BM25_STOPWORDS
    ]


# ══════════════════════════════════════════════
#  常见社区译名 → 库内规则书实际译名
# ══════════════════════════════════════════════
# 规则书来自不同汉化组，同一单位的译名与社区常用叫法不一致。
# 检索前把库内译名追加到查询里（扩展而非替换），BM25 和向量都受益。
# 各映射均已对照 PDF 原文确认（英文原名标注在注释中）。
# 说明：单位级社区俗名已统一进 sqlite aliases 表（DB_ALIASES，见下），classic 与 agent
# 共用同一份。这里只保留 **武器名/短语级检索提示**——它们不是单位、进不了 units 外键的
# aliases 表，但对查询召回有用。
UNIT_ALIASES = {
    "卡巴利特战士": "阴谋团武士",       # Kabalite Warriors（黑暗灵族）
    "卡巴利特":     "阴谋团",
    "激素虫":       "刀虫",             # Hormagaunt（泰伦虫族）
    "铁皮大壮":     "死死无畏机甲",     # Deff Dread（兽人）
    "重武器小队":   "重武器班",         # Heavy Weapons Squad（星界军）
    "卫兵小队":     "卡迪安突击队 步兵班",  # Shock Troops / Infantry Squad（星界军）
    "死亡翼":       "死翼",             # Deathwing（黑暗天使）
    "虫族武士":     "泰伦武士",         # Tyranid Warriors（泰伦虫族）
    "赫尔松铁御":   "赫卡顿陆行要塞",   # Hekaton Land Fortress（沃坦联盟）
    "弹射器":       "星镖枪 shuriken catapult",  # 星镖枪译名差异（艾达灵族，#48）
    "离子爆破者":   "Ion blaster",      # 沃坦远行者先锋武器（#83）
}

# 把双侧译名注册进 jieba，避免专有名词被切碎
for _k, _v in UNIT_ALIASES.items():
    jieba.add_word(_k)
    for _w in _v.split():
        jieba.add_word(_w)

# ══════════════════════════════════════════════
#  wiki/terms.json：P0 双语术语表 → 查询扩展
#  中文单位名命中时追加英文 canonical 名，让 BM25/向量能召回英文 Faction Pack 页
# ══════════════════════════════════════════════
from wiki_compile.terms import load_term_aliases

TERM_ALIASES = load_term_aliases(Path(__file__).parent / "wiki" / "terms.json")
for _zh in TERM_ALIASES:
    jieba.add_word(_zh)

# ══════════════════════════════════════════════
#  sqlite aliases 表（1633 条）→ 查询扩展
#  与 agent 的 EntityResolver 共用同一份别名库，消除「两套并行别名体系」漂移。
#  DB 缺失/无表时静默退化为空 dict，classic 仍可用 UNIT_ALIASES/TERM_ALIASES。
# ══════════════════════════════════════════════
from db_compile.aliases import load_alias_expansions

# 语料层级（11版迁移S2）：chunk 元数据缺 edition/layer 时（旧索引）按书名回退分类
from corpus_manifest import edition_layer_tag, load_manifest, resolve_book_metadata

_CORPUS_MANIFEST = load_manifest(Path(__file__).parent / "corpus_manifest.json")

_DB_PATH = Path(__file__).parent / "db" / "wh40k.sqlite"
# 别名库加载告警（H1）：None=正常。DB 文件不存在属预期（未构建，函数自身返回空 dict
# 不抛异常）；真抛异常则是故障，必须显式留痕——1633 条别名扩展不允许静默失效
# （与 flashrank 从未生效同反模式）。侧边栏比照 reranker_warning 展示。
DB_ALIASES_WARNING = None
try:
    DB_ALIASES = load_alias_expansions(_DB_PATH)
    if not _DB_PATH.exists():
        DB_ALIASES_WARNING = (
            "别名库尚未构建（db/wh40k.sqlite 不存在），"
            "查询扩展仅使用内置 UNIT_ALIASES / TERM_ALIASES"
        )
except Exception as e:  # noqa: BLE001 — 别名层故障不拖垮应用，但必须打日志
    DB_ALIASES = {}
    DB_ALIASES_WARNING = f"别名库加载出错（查询扩展退化为内置表）：{e!r}"
    print(f"[DB_ALIASES] ⚠️ {DB_ALIASES_WARNING}", file=sys.stderr)
for _a in DB_ALIASES:
    jieba.add_word(_a)


def expand_query(query: str) -> str:
    """查询扩展：命中社区译名/术语表/别名库时，追加库内规范名与英文名（保留原词）。"""
    extras = [v for k, v in UNIT_ALIASES.items() if k in query]
    extras += [v for k, v in TERM_ALIASES.items() if k in query]
    extras += [v for k, v in DB_ALIASES.items() if k in query]
    if not extras:
        return query
    return query + "（" + "，".join(dict.fromkeys(extras)) + "）"


def resolve_flashrank_cache_dir(base_cache_dir: str, model_name: str) -> str:
    """
    兼容手工解压导致的嵌套目录：
      正常期望：opt/model_name/<model files>
      实际常见：opt/model_name/model_name/<model files>
    """
    base_dir = Path(base_cache_dir)
    model_dir = base_dir / model_name

    if not model_dir.exists():
        return str(base_dir)

    if list(model_dir.glob("*.onnx")):
        return str(base_dir)

    nested_model_dir = model_dir / model_name
    if list(nested_model_dir.glob("*.onnx")):
        return str(model_dir)

    for onnx_file in model_dir.rglob("*.onnx"):
        if onnx_file.parent.name == model_name:
            return str(onnx_file.parent.parent)

    return str(base_dir)

# ══════════════════════════════════════════════
#  Streamlit 页面配置（必须第一个 st 调用）
# ══════════════════════════════════════════════
st.set_page_config(
    page_title="战锤40K 战术参谋部",
    layout="wide",
    page_icon="⚔️",
    initial_sidebar_state="expanded",
)


# ══════════════════════════════════════════════
#  辅助函数：Reciprocal Rank Fusion (RRF)
# ══════════════════════════════════════════════
def reciprocal_rank_fusion(
    faiss_docs: list[Document],
    bm25_docs: list[Document],
    k: int = 60,
) -> list[Document]:
    """
    将 FAISS 和 BM25 的结果通过 RRF 算法融合。
    RRF 得分 = Σ 1/(k + rank_i)，k=60 是经验值。
    返回去重后按分数降序排列的 Document 列表。
    """
    scores: dict[str, float] = {}
    doc_map: dict[str, Document] = {}

    def _doc_id(doc: Document) -> str:
        # 用 source + page + 内容前50字符 作为唯一键
        return f"{doc.metadata.get('source','')}_{doc.metadata.get('page',0)}_{doc.page_content[:50]}"

    for rank, doc in enumerate(faiss_docs, start=1):
        did = _doc_id(doc)
        scores[did] = scores.get(did, 0.0) + 1.0 / (k + rank)
        doc_map[did] = doc

    for rank, doc in enumerate(bm25_docs, start=1):
        did = _doc_id(doc)
        scores[did] = scores.get(did, 0.0) + 1.0 / (k + rank)
        doc_map[did] = doc

    sorted_ids = sorted(scores, key=lambda x: scores[x], reverse=True)
    return [doc_map[did] for did in sorted_ids]


# ══════════════════════════════════════════════
#  资源加载（缓存，只初始化一次）
# ══════════════════════════════════════════════
@st.cache_resource(show_spinner="⚙️ 正在启动机械神教数据核心...")
def load_resources():
    """加载嵌入模型、FAISS 向量库、Reranker。"""
    # 1. 嵌入模型
    embeddings = build_huggingface_embeddings(
        model_name=resolve_embed_model(),
        cache_folder=EMBED_MODEL_CACHE,
        model_kwargs={"device": "cpu"},
        encode_kwargs={"normalize_embeddings": True, "batch_size": 16},
    )

    # 2. 向量库
    vectorstore = None
    if (VECTOR_STORE_PATH / "index.faiss").exists():
        vectorstore = FAISS.load_local(
            str(VECTOR_STORE_PATH),
            embeddings,
            allow_dangerous_deserialization=True,
        )

    # 3. Reranker（FlashRank，纯本地，无需联网）
    reranker = None
    reranker_warning = None
    if not USE_RERANKER:
        return embeddings, vectorstore, None, None
    try:
        reranker_cache_dir = resolve_flashrank_cache_dir(
            EMBED_MODEL_CACHE,
            RERANKER_MODEL,
        )
        reranker = Ranker(
            model_name=RERANKER_MODEL,
            cache_dir=reranker_cache_dir,
        )
    except Exception as e:
        reranker_warning = f"FlashRank 加载失败，将退化为 RRF 排序：{e}"

    return embeddings, vectorstore, reranker, reranker_warning


# ══════════════════════════════════════════════
#  BM25 索引构建（从 FAISS docstore 提取 docs）
# ══════════════════════════════════════════════
def _eligible_source(metadata, manifest, filter_books=None):
    tags = resolve_book_metadata(metadata, manifest)
    if filter_books:
        # Existing explicit book selection is the historical opt-in boundary.
        return metadata.get("book") in filter_books
    return tags.get("status") != "historical"


@st.cache_resource(show_spinner="📚 构建关键词索引...")
def _build_bm25(_vectorstore, manifest_json):
    """
    从 FAISS docstore 提取所有 Document，构建 BM25 索引。
    注意：_vectorstore 前加下划线告诉 Streamlit 不要对其做哈希。
    """
    if _vectorstore is None:
        return None
    try:
        # 从 FAISS docstore 提取所有文档
        manifest = json.loads(manifest_json)
        all_docs = [doc for doc in _vectorstore.docstore._dict.values()
                    if _eligible_source(doc.metadata, manifest)]
        if not all_docs:
            return None
        retriever = BM25Retriever.from_documents(
            all_docs, k=BM25_TOP_K, preprocess_func=chinese_tokenize,
        )
        return retriever
    except Exception as e:
        st.warning(f"BM25 索引构建失败（将只使用向量检索）: {e}")
        return None


def build_bm25(_vectorstore):
    # The reviewed manifest participates in the cache key. An exact exclusion
    # must not reuse a retriever built before that declaration.
    return _build_bm25(_vectorstore, json.dumps(_CORPUS_MANIFEST, sort_keys=True))


def _scoped_bm25(vectorstore, retriever, filter_books):
    """Select documents BEFORE BM25 statistics/scoring/top-K, including opt-in.

    Rebuild explicit selections from the complete docstore, since the default
    retriever deliberately contains no historical documents.
    """
    if filter_books:
        docs = list(vectorstore.docstore._dict.values())
    else:
        docs = getattr(retriever, "docs", None)
        if docs is None:
            stored = getattr(getattr(vectorstore, "docstore", None), "_dict", None)
            declared_history = any(entry.get("status") == "historical"
                                   for entry in _CORPUS_MANIFEST.get("books", {}).values())
            if stored is None:
                if declared_history:
                    raise ValueError("Historical BM25 scope requires an inspectable candidate corpus")
                return retriever  # preserve absent-declaration legacy adapters
            docs = list(stored.values())
    eligible = [doc for doc in docs
                if _eligible_source(doc.metadata, _CORPUS_MANIFEST, filter_books)]
    if not filter_books and getattr(retriever, "docs", None) is not None and len(eligible) == len(docs):
        return retriever
    if not eligible:
        return None
    return BM25Retriever.from_documents(
        eligible, k=BM25_TOP_K, preprocess_func=chinese_tokenize,
    )


def _complete_fetch_k(vectorstore, minimum):
    """FAISS filters after vector search: fetch the full stored candidate pool.

    This is exhaustive on the existing flat index, not a pre-ANN filter or a
    promise about approximate indexes. No vectors are copied or re-embedded.
    """
    count = getattr(getattr(vectorstore, "index", None), "ntotal", 0)
    docs = getattr(getattr(vectorstore, "docstore", None), "_dict", {})
    return max(minimum, count, len(docs))


def _core_rules_target_intent(query: str) -> bool:
    """Recognize the reviewed target-declaration rule question shape."""
    return (
        "核心规则" in query
        and ("射击" in query or "攻击" in query)
        and "目标" in query
        and any(term in query for term in ("同时", "声明", "掷骰前", "剩余攻击", "转移", "转给"))
    )


_EXCERPT_GAP = "\n\n[…]\n\n"


def _reviewed_range(text: str, start: str, end: str | None = None) -> str | None:
    """Whole lines from the line containing ``start`` up to the line containing ``end``.

    Without ``end`` the range stops at the next blank line (one paragraph).
    Returns None when a marker is absent, so callers fail closed.
    """
    lines = text.splitlines()
    first = next((i for i, line in enumerate(lines) if start in line), None)
    if first is None:
        return None
    if end is None:
        last = next((i for i in range(first + 1, len(lines)) if not lines[i].strip()), len(lines))
    else:
        last = next((i for i in range(first + 1, len(lines)) if end in lines[i]), None)
        if last is None:
            return None
    excerpt = "\n".join(lines[first:last]).strip()
    return excerpt or None


def _reviewed_excerpt(source: Document, marker: str, ranges) -> Document | None:
    parts = [_reviewed_range(source.page_content, *bounds) for bounds in ranges]
    if any(part is None for part in parts):
        return None
    return Document(page_content=_EXCERPT_GAP.join(parts),
                    metadata={**source.metadata, "reviewed_excerpt": marker})


def _core_rules_section_passages(query: str, vectorstore, eligible) -> list[tuple[Document, Document]]:
    """Return reviewed excerpts of the official sections target-declaration questions need.

    Each item is ``(excerpt, source_chunk)``. The excerpts are whole-line ranges of
    the official Core Rules chunks, chosen by reviewed section headings, so they fit
    ahead of other evidence in the model-facing message budget. The lane does not
    encode document IDs or printed/indexed page numbers, so a chunk reindex remains
    safe. Missing or duplicate headings disable the lane and preserve ordinary RRF.
    """
    if not _core_rules_target_intent(query):
        return []

    documents = getattr(getattr(vectorstore, "docstore", None), "_dict", {}).values()
    candidates = []
    for document in documents:
        metadata = document.metadata
        if not eligible(metadata):
            continue
        tags = resolve_book_metadata(metadata, _CORPUS_MANIFEST)
        if (metadata.get("book") != "Core Rules - New 40K Core Rules"
                or tags.get("edition") != "11"
                or tags.get("layer") != "rules"
                or tags.get("status") == "historical"):
            continue
        candidates.append(document)

    def has_heading(document, heading: str) -> bool:
        return re.search(heading, document.page_content, flags=re.MULTILINE) is not None

    making_attacks = [
        document for document in candidates
        if has_heading(document, r"^##\s*04\s*$")
        and "### MAKING ATTACKS" in document.page_content
        and "**2. SELECT TARGETS**" in document.page_content
    ]
    resolve_attacks = [
        document for document in candidates
        if has_heading(document, r"^##\s*3\.\s*RESOLVE ATTACKS 04\.03")
        and "**Select Enemy Unit**" in document.page_content
    ]
    inflict_damage = [
        document for document in candidates
        if "### 4. INFLICT DAMAGE 05.04" in document.page_content
    ]
    if len(making_attacks) != 1 or len(resolve_attacks) != 1 or len(inflict_damage) != 1:
        return []

    plan = [
        (making_attacks[0], "04 SELECTING TARGETS / 04.02 SELECT TARGETS", [
            ("**SELECTING TARGETS**",),
            ("### MAKING ATTACKS", "**1. SELECT WEAPONS**"),
            ("**2. SELECT TARGETS**", "> ++"),
        ]),
        (resolve_attacks[0], "04.03 RESOLVE ATTACKS", [
            ("## 3. RESOLVE ATTACKS 04.03", "**SEE ALSO**"),
        ]),
        (inflict_damage[0], "05.04 INFLICT DAMAGE", [
            ("### 4. INFLICT DAMAGE 05.04",),
        ]),
    ]
    pairs = []
    for source, marker, ranges in plan:
        excerpt = _reviewed_excerpt(source, marker, ranges)
        if excerpt is None:
            return []
        pairs.append((excerpt, source))
    return pairs


# ══════════════════════════════════════════════
#  混合检索核心函数
# ══════════════════════════════════════════════
def _record_retrieval_failure(errors: list[str] | None, stage: str, exc: Exception) -> None:
    """把一次检索侧故障同时告诉两个受众：Streamlit 用户与**程序调用方**。

    审查 H1：这三处故障此前只调 st.warning。st.warning 在非 Streamlit 上下文
    （agent / qa_bench / web_api）既不抛异常也无处可见，于是 agent/tools.py 的
    rag_search 只能看到一个空列表，把「检索管线自己坏了」报成「语料里没有」
    ——它特意分出来的 error=True 分类因此形同虚设。
    errors 侧信道让调用方能区分这两者；st.warning 保持原样，Streamlit 侧
    「FAISS 挂了但 BM25 还能用」的部分可用行为一个字节不变（所以这里不 raise）。
    """
    if errors is not None:
        errors.append(f"{stage}: {exc}")
    st.warning(f"{stage}出错: {exc}")


def hybrid_retrieve(
    query: str,
    vectorstore,
    bm25_retriever,
    reranker,
    filter_books: list[str] | None = None,
    errors: list[str] | None = None,
) -> list[dict]:
    """
    混合检索流程：
      1. FAISS 向量召回（可带元数据过滤）
      2. BM25 关键词召回
      3. RRF 融合去重
      4. FlashRank 精排
    返回格式化的 passage 列表，每项含 text / book / source / page。

    errors：可选的**只出不进**侧信道。传入一个 list 即可收集本次检索中被降级处理
    （不影响其他召回通道继续工作）的故障描述；不传则行为与从前逐字节一致。
    """
    # ── 查询扩展（社区译名 → 库内译名）──
    query = expand_query(query)
    # A registry declaration also scopes indexes whose stored tags predate it.
    historical_declared = any(entry.get("status") == "historical"
                              for entry in _CORPUS_MANIFEST.get("books", {}).values())
    stored_docs = getattr(getattr(vectorstore, "docstore", None), "_dict", {})
    historical_stored = any(doc.metadata.get("status") == "historical"
                            for doc in stored_docs.values())
    exact_layer_override = any(
        _CORPUS_MANIFEST.get("books", {}).get(doc.metadata.get("book"), {}).get(
            "layer", doc.metadata.get("layer")) != doc.metadata.get("layer")
        for doc in stored_docs.values()
    )
    scoped = bool(filter_books or historical_declared or historical_stored or exact_layer_override)

    def eligible(metadata):
        return _eligible_source(metadata, _CORPUS_MANIFEST, filter_books)

    # ── FAISS 检索（支持按 book 过滤）──
    faiss_docs: list[Document] = []
    try:
        search_kwargs: dict = {"k": FAISS_TOP_K}
        if scoped:
            search_kwargs["fetch_k"] = _complete_fetch_k(vectorstore, max(FAISS_TOP_K * 5, 200))
            search_kwargs["filter"] = eligible
        retriever = vectorstore.as_retriever(search_kwargs=search_kwargs)
        faiss_docs = retriever.invoke(query)
        faiss_docs = [doc for doc in faiss_docs if eligible(doc.metadata)]
    except Exception as e:
        _record_retrieval_failure(errors, "FAISS 检索", e)

    # ── BM25 检索 ──
    bm25_docs: list[Document] = []
    if bm25_retriever is not None or filter_books:
        try:
            selected = _scoped_bm25(vectorstore, bm25_retriever, filter_books)
            if selected is not None:
                bm25_docs = [doc for doc in selected.invoke(query) if eligible(doc.metadata)]
        except Exception as e:
            _record_retrieval_failure(errors, "BM25 检索", e)

    # ── 11版迁移S2：规则层保底检索 ──
    # 规则条文层（layer=rules，11版核心规则）是版本仲裁的最高真源，但它是英文——
    # 中文查询的跨语相似度可能排不进 top（实测「Stealth 效果」「深入打击」被反复
    # 提及该词的十版 codex 页挤掉）。单独按 layer 过滤取最优 RULES_FLOOR_K 条备用；
    # 用户显式书目过滤时不注入（尊重过滤意图）。
    rules_docs: list[Document] = []
    if not filter_books:
        try:
            rules_filter = {"layer": "rules"}
            if scoped:
                rules_filter = lambda meta: eligible(meta) and resolve_book_metadata(
                    meta, _CORPUS_MANIFEST)["layer"] == "rules"
            rules_docs = vectorstore.similarity_search(
                query, k=RULES_FLOOR_K,
                fetch_k=_complete_fetch_k(vectorstore, RULES_FLOOR_FETCH_K),
                filter=rules_filter)
            rules_docs = [doc for doc in rules_docs if eligible(doc.metadata)]
        except Exception as e:
            _record_retrieval_failure(errors, "规则层保底检索", e)

    section_docs = _core_rules_section_passages(query, vectorstore, eligible) if not filter_books else []

    # ── RRF 融合 ──
    merged = reciprocal_rank_fusion(faiss_docs, bm25_docs)

    if not merged:
        # 主检索空手 ≠ 规则层保底也该丢（审查 R1-M7）。保底走的是独立的
        # `filter={"layer":"rules"}` 查询，是版本仲裁的最高真源；原先这里无条件
        # `return []`，等于「主链一空就把已经查到的保底一起扔掉」——与 #117
        # 「降级把前面成功的工具结果一并作废」是同一个形状。
        # 现实里两者共用同一个 vectorstore、很难只空一边（故审查里列为疑似），
        # 但 FAISS / BM25 任一侧抛异常时 merged 就是空的，那时保底还活着。
        if not rules_docs and not section_docs:
            return []
        merged = list(rules_docs)

    # ── FlashRank 精排 ──
    passages = [
        {
            "id": str(i),
            "text": doc.page_content,
            "meta": doc.metadata,
        }
        for i, doc in enumerate(merged)
    ]
    if reranker is None:
        top_passages = passages[:RERANK_TOP_N]
    else:
        try:
            rerank_req = RerankRequest(query=query, passages=passages)
            # flashrank 0.2.x 的方法名是 rerank（旧版为 rank）
            rank_fn = getattr(reranker, "rerank", None) or reranker.rank
            ranked = rank_fn(rerank_req)
            top_passages = ranked[:RERANK_TOP_N]
        except Exception as e:
            st.warning(f"Rerank 出错，使用 RRF 结果: {e}")
            top_passages = passages[:RERANK_TOP_N]

    # The rules floor covers its own best candidates, not just the presence of
    # the layer. An overview can rank well without covering the asked rule.
    if rules_docs or section_docs:
        def passage_key(meta, text):
            return (str(meta.get("source", "")), meta.get("page"), text)

        def is_rules(passage):
            return resolve_book_metadata(passage.get("meta") or {}, _CORPUS_MANIFEST)["layer"] == "rules"

        top_passages = list(top_passages)
        capacity = RERANK_TOP_N
        section_entries = []
        if section_docs:
            # Reviewed excerpts go first so they land inside the model-facing message
            # budget. Their whole source chunks are superseded, and the ranked list
            # shrinks to make room: lowest-ranked non-rules first, then rules.
            superseded = {passage_key(source.metadata, source.page_content)
                          for _, source in section_docs}
            section_entries = [{"id": f"rules_section_{i}", "text": excerpt.page_content,
                                "meta": excerpt.metadata}
                               for i, (excerpt, _) in enumerate(section_docs)]
            top_passages = [p for p in top_passages
                            if passage_key(p.get("meta") or {}, p["text"]) not in superseded]
            capacity = max(RERANK_TOP_N - len(section_entries), 0)
            while len(top_passages) > capacity:
                non_rules = [i for i, p in enumerate(top_passages) if not is_rules(p)]
                top_passages.pop(non_rules[-1] if non_rules else -1)

        seen_keys = {passage_key(p.get("meta") or {}, p["text"]) for p in top_passages}
        if section_docs:
            seen_keys |= superseded
        replaceable = [i for i, p in enumerate(top_passages) if not is_rules(p)]
        for i, doc in enumerate(rules_docs):
            key = passage_key(doc.metadata, doc.page_content)
            if key in seen_keys:
                continue
            if len(top_passages) >= capacity:
                if not replaceable:
                    break
                top_passages.pop(replaceable.pop())
            top_passages.append({"id": f"rules_floor_{i}", "text": doc.page_content, "meta": doc.metadata})
            seen_keys.add(key)
        top_passages = section_entries + top_passages

    # ── 组装返回结果 ──
    results = []
    for p in top_passages:
        meta = p.get("meta", {})
        book = meta.get("book", "未知")
        # 11版迁移S2：edition/layer 优先取 chunk 元数据（新索引），旧索引按书名回退
        tags = resolve_book_metadata(meta, _CORPUS_MANIFEST)
        results.append({
            "text":    p["text"],
            "book":    book,
            "source":  meta.get("source", ""),
            "page":    meta.get("page", "?"),
            **tags,
        })
        if meta.get("reviewed_excerpt"):
            # Tell the reader this passage is a reviewed excerpt of the cited page.
            results[-1]["reviewed_excerpt"] = meta["reviewed_excerpt"]
        if tags.get("status") == "historical":
            # Put the limitation in text as well as metadata so bounded tool
            # excerpts cannot silently present archived rules as current.
            note = "Historical source; effective {}{}; not current rules.".format(
                tags["effective_date"],
                "; scope " + tags["scope"] if tags.get("scope") else "",
            )
            results[-1]["source_note"] = note
            results[-1]["text"] = note + "\n" + results[-1]["text"]
    return results


# ══════════════════════════════════════════════
#  LLM 工厂
# ══════════════════════════════════════════════
def get_llm(provider: str, api_key: str, temperature: float):
    """根据选择的 provider 返回对应 LLM 实例。"""
    if provider == "DeepSeek":
        return ChatOpenAI(
            model="deepseek-flash",
            api_key=api_key,
            base_url="https://api.deepseek.com",
            extra_body={"thinking": {"type": "disabled"}},
            temperature=temperature,
            streaming=True,
        )
    elif provider == "ZhipuAI (GLM-4)":
        # ZhipuAI 兼容 OpenAI 接口
        return ChatOpenAI(
            model="glm-4-flash",
            api_key=api_key,
            base_url="https://open.bigmodel.cn/api/paas/v4/",
            temperature=temperature,
            streaming=True,
        )
    else:
        raise ValueError(f"未知 provider: {provider}")


# ══════════════════════════════════════════════
#  Prompt 模板
# ══════════════════════════════════════════════
SYSTEM_PROMPT = """\
你是一名专业的战锤40K规则顾问，代号「铁幕」，按**现行第11版**（2026-06-20 生效）作答。
你的任务是根据下方【规则档案】回答指挥官的问题。

━━ 强制执行规则 ━━
① **版本仲裁**：每条档案带版本层标签。规则条文以【11版·核心规则】为最高真源；
   【11版·阵营补丁】（Faction Pack）覆盖同主题的 codex 内容；【十版·codex兵牌基底】
   是十版 codex 兵牌数据（单位属性/武器/技能），作为 11 版 Faction Pack 补丁的底稿。
   引用它时写明书名（及标签里的日期），并说明本次未核对完整的现行 Codex；
   不得断言它在 11 版官方有效或是现行完整规则。只依据 11 版核心规则/阵营补丁时不加此说明。
   同一问题两版条文冲突时，按 11 版作答，并注明"十版为…，11版已改为…"。
② **必须引用来源**：每条核心信息后标注 [《书名》第X页]，例如 [《黑暗天使》第14页]；
   引用 11 版核心规则时，若档案文本里出现了条款号（如 12.04/24.33）则一并标注——
   **条款号只允许照抄档案原文，档案未给出编号时只标页码，严禁自行推测编号**。
③ **严格限于档案**：只陈述档案文本明确写出的规则内容；档案未涉及的交互、例外、
   术语对比，宁可不写，也不得凭训练记忆补充。
④ **数据优先展示**：兵种属性（M/T/SV/W/LD/OC）、攻击属性（A/BS/S/AP/D）必须用表格或粗体展示。
⑤ **不得编造**：若档案中无相关信息，直接回复"档案缺失，建议查阅原始规则书"。
⑥ **语言风格**：中文回答，冷静专业，允许偶尔使用40K术语（如"黄金宝座"、"机械教义"）。
⑦ **格式规范**：使用 Markdown，关键词加粗，列表整齐。
⑧ **版本比较**：用户问「以前/更新/变化」时，先交代档案能证明的比较基准。
   只有同时取回新旧文本，才说某条件新增、删除或不变；“Change to”不证明整段都是新内容。
   缺少旧原文时可以完整解释已查证的现行规则，但必须明确无法确认具体改动，不能凭记忆补旧版。
   排除名单缺少某阵营，不等于该阵营拥有本能力；规则替换、适用模型与分队前提仍须单独核对。
⑨ **回答深度**：简单数值题简洁作答；开放解释和版本比较在本次回答中讲清规则、条件、
   已证实的变化与不变、对使用者的影响和必要限制。不能只给一句摘要，或让用户追问才补正文。
   写给玩家，不写成审计报告：先一句话直答，再按相关主题合并解释；同一事实或警告只说一次。
   不反复用「版本比较/逐项拆解/重要限制」重复相同内容；缩写首次解释，日期和书名简短放在比较说明里。

━━ 规则档案 ━━
{context}
"""

HUMAN_PROMPT = "{question}"


def build_prompt_template() -> ChatPromptTemplate:
    return ChatPromptTemplate.from_messages([
        ("system", SYSTEM_PROMPT),
        ("human",  HUMAN_PROMPT),
    ])


def format_context(passages: list[dict]) -> str:
    """将 passages 格式化为提示词中的 context 字符串（含版本层标签，供版本仲裁）。"""
    parts = []
    for i, p in enumerate(passages, 1):
        page_info = f"第{p['page']}页" if p["page"] != "?" else ""
        tag = ""
        if p.get("edition") and p.get("layer"):
            tag = f"·{edition_layer_tag(p['edition'], p['layer'])}"
        if p.get("status"):
            tag += "·{}".format(p["status"])
        if p.get("effective_date"):
            tag += "·effective {}".format(p["effective_date"])
        if p.get("scope"):
            tag += "·scope {}".format(p["scope"])
        header = f"【档案 {i}{tag}】《{p['book']}》{page_info}"
        parts.append(f"{header}\n{p['text']}")
    return ("\n\n" + "─" * 40 + "\n\n").join(parts)


# ══════════════════════════════════════════════
#  侧边栏 UI
# ══════════════════════════════════════════════
def render_sidebar(vectorstore) -> tuple[str, str, float, list[str] | None, bool]:
    """渲染侧边栏，返回 (provider, api_key, temperature, filter_books, use_agent)。"""
    with st.sidebar:
        st.markdown("## ⚔️ 战术终端设置")
        st.divider()

        # ── API 配置 ──
        st.markdown("### 🔑 LLM 配置")
        provider = st.selectbox(
            "选择 LLM",
            ["DeepSeek", "ZhipuAI (GLM-4)"],
            help="DeepSeek 性价比高；ZhipuAI GLM-4 对中文更友好",
        )

        # 从 secrets 或环境变量读取默认 key
        default_key = ""
        try:
            default_key = st.secrets.get("OPENAI_API_KEY", "") or ""
        except Exception:
            default_key = os.getenv("OPENAI_API_KEY", "")

        api_key = st.text_input(
            "API Key",
            value=default_key,
            type="password",
            help="DeepSeek: sk-xxx | ZhipuAI: 在 bigmodel.cn 获取",
        )
        temperature = st.slider(
            "Temperature（创造性）",
            min_value=0.0, max_value=1.0, value=0.1, step=0.05,
            help="越低越精准，越高越发散。规则查询建议 0.0~0.1",
        )

        st.divider()

        # ── Agent 模式（L5 编排层）：2026-07-09 起默认开启 ──
        # gold 基准两连跑确认 agent 稳定优于经典链（96.9/99.0 vs 95.8/94.8，且 0 错答
        # vs 4 错答）：数值/属性题走 get_datasheet 拿结构库干净真值，零工具直答被门控
        # 拦下（堵九版旧记忆 + 伪造引用），查不到再优雅降级经典链，故风险低。
        st.markdown("### 🧭 检索模式")
        use_agent = st.checkbox(
            "Agent 模式",
            value=True,
            help=(
                "L5 Agent 编排层：意图分类 → 工具调用（查 datasheet/wiki/术语/算分）"
                "→ 合成带引用的答案，工具查不到时静默降级到经典混合检索。"
                "默认开启（gold 基准优于经典链）；取消勾选则走 FAISS+BM25→RRF→LLM 经典链（流式）。"
            ),
        )

        st.divider()

        # ── 书目过滤 ──
        st.markdown("### 📚 规则书过滤")
        filter_books = None

        if vectorstore is not None:
            # 从 FAISS docstore 提取所有 book 名
            try:
                all_docs = list(vectorstore.docstore._dict.values())
                book_names = sorted(set(
                    d.metadata.get("book", "未知")
                    for d in all_docs
                    if d.metadata.get("book")
                ))
            except Exception:
                book_names = []

            if book_names:
                selected = st.multiselect(
                    "仅搜索选定规则书（留空=全部）",
                    options=book_names,
                    default=[],
                    help="选择后只从指定规则书中检索，精度更高",
                )
                filter_books = selected if selected else None
            else:
                st.info("无法读取书目列表")
        else:
            st.warning("知识库尚未构建")

        st.divider()

        # ── 检索参数 ──
        st.markdown("### ⚙️ 检索参数")
        col1, col2 = st.columns(2)
        with col1:
            st.metric("FAISS 召回", FAISS_TOP_K)
            st.metric("BM25 召回", BM25_TOP_K)
        with col2:
            st.metric("最终保留", RERANK_TOP_N)
            st.metric("排序", "RRF" if not USE_RERANKER else "FlashRank")

        st.divider()

        # ── 知识库管理 ──
        st.markdown("### 🗄️ 知识库管理")
        st.info(
            f"📂 PDF 数量：{len(list(DATA_DIR.glob('*.pdf')))}\n\n"
            f"🧠 索引状态：{'✅ 已构建' if vectorstore else '❌ 未构建'}"
        )
        if st.button("🔄 重建知识库（运行 ingest.py）", use_container_width=True):
            st.code("python ingest.py --rebuild", language="bash")
            # st.cache_resource 缓存与进程同寿命（H6），仅刷新页面拿到的仍是旧索引
            st.warning("请在终端中手动执行以上命令，完成后重启 Streamlit 服务，"
                       "或点击下方「重载索引」按钮。")
        if st.button("♻️ 重载索引（清空缓存重新加载）", use_container_width=True):
            load_resources.clear()
            build_bm25.clear()
            st.rerun()

        st.divider()
        st.caption("⚔️ 为皇帝而战，在数据中寻找真理。")

    return provider, api_key, temperature, filter_books, use_agent


# ══════════════════════════════════════════════
#  Agent 模式（L5 编排层）接线
# ══════════════════════════════════════════════
def build_agent_tools(vectorstore, bm25_retriever, reranker, filter_books):
    """构造注入了「本进程已加载资源」的工具集。

    用当前已加载的向量库/BM25/reranker 绑定 rag_search，替换 agent.tools 里
    会 _import_app() 重新 import app.py 的默认实现——后者在 Streamlit 运行时会
    二次触发 st.set_page_config 而抛异常。其余 10 个工具沿用 agent.tools 默认实现。
    """
    from agent.tools import TOOLS as BASE_TOOLS

    def _bound_rag_search(query: str) -> dict:
        passages = hybrid_retrieve(
            query=query,
            vectorstore=vectorstore,
            bm25_retriever=bm25_retriever,
            reranker=reranker,
            filter_books=filter_books,
        )
        return {
            "found": bool(passages),
            "passages": passages,
            "note": None if passages else "未检索到相关段落",
        }

    return {**BASE_TOOLS, "rag_search": _bound_rag_search}


def _normalize_agent_sources(sources) -> list[dict]:
    """归一化 AgentResult.sources 供展示/历史：final 给 {book,page}，
    rag 兜底给 passages（含 source）。同书同页去重。"""
    seen: set = set()
    out: list[dict] = []
    for s in sources or []:
        if not isinstance(s, dict):
            continue
        if not s.get("book") and s.get("url"):
            if s not in out:
                out.append(dict(s))
            continue
        book = s.get("book", "未知")
        page = s.get("page", "?")
        key = (book, page)
        if key in seen:
            continue
        seen.add(key)
        out.append({"book": book, "page": page, "source": s.get("source", ""),
                    "edition": s.get("edition"), "layer": s.get("layer")})
    return out


def _render_sources(sources, *, expanded=True, show_count=True):
    if not sources:
        return
    label = f"📎 引用来源（{len(sources)} 处）" if show_count else "📎 引用来源"
    with st.expander(label, expanded=expanded):
        for src in sources:
            if not src.get("book") and src.get("url"):
                st.markdown(f"- <{src['url']}>")
                continue
            name = Path(src.get("source", "")).name
            tail = f" — `{name}`" if name else ""
            tag = (f"〔{edition_layer_tag(src['edition'], src['layer'])}〕"
                   if src.get("edition") and src.get("layer") else "")
            st.markdown(f"- **《{src['book']}》** 第{src['page']}页{tag}{tail}")


def render_agent_answer(user_input, provider, api_key, temperature, tools):
    """渲染 Agent 答案，或把已保留的工具结果交给经典链继续合成。"""
    from agent.context import SessionContext
    from agent.llm_client import OpenAICompatLLMClient
    from agent.loop import AgentLoop

    if "agent_session" not in st.session_state:
        st.session_state.agent_session = SessionContext()

    with st.status(
        "🧠 Agent 编排中（意图分类 → 工具调用 → 合成）...", expanded=False
    ) as status:
        t0 = time.time()
        try:
            llm = OpenAICompatLLMClient(
                api_key=api_key, provider=provider, temperature=temperature,
            )
            result = AgentLoop(llm=llm, tools=tools).run(
                user_input, session=st.session_state.agent_session,
            )
        except Exception as e:
            status.update(label="❌ Agent 执行失败", state="error")
            st.error(f"Agent 执行失败：{e}")
            st.stop()
        dt = time.time() - t0
        trace = " → ".join(result.tool_calls) if result.tool_calls else "（无工具调用）"
        st.write(f"意图：**{result.intent}** ｜ 工具链：{trace} ｜ {dt:.2f}s")
        status.update(
            label="↩️ 工具未命中，转经典检索链" if result.degraded else "✅ Agent 作答完成",
            state="error" if result.degraded else "complete",
        )

    if result.degraded:
        st.info("ℹ️ 自动补充经典混合检索结果。")
        prior = result.prior_evidence
        return (prior.text, prior.sources, True) if prior else (None, None, True)

    st.markdown(result.answer)
    unique_sources = _normalize_agent_sources(result.sources)
    _render_sources(unique_sources)
    return result.answer, unique_sources, False


def render_classic_answer(
    user_input, provider, api_key, temperature, filter_books,
    vectorstore, bm25_retriever, reranker, *, prior_text=None, prior_sources=None,
):
    """经典链分支：混合检索 → 流式生成 → 来源。返回 (response_text, unique_sources)。"""
    from agent.loop import PriorToolEvidence

    prior = PriorToolEvidence(prior_text, prior_sources or []) if prior_text else None
    status = st.status("🔍 正在检索规则档案...", expanded=False)

    with status:
        st.write("📡 FAISS 向量召回 + BM25 关键词召回...")
        t0 = time.time()
        passages = hybrid_retrieve(
            query=user_input,
            vectorstore=vectorstore,
            bm25_retriever=bm25_retriever,
            reranker=reranker,
            filter_books=filter_books,
        )
        t_retrieve = time.time() - t0
        st.write(f"✅ 检索完成，获取 {len(passages)} 条档案 ({t_retrieve:.2f}s)")

        if not passages:
            status.update(label="⚠️ 未找到相关档案", state="error")
            if prior:
                answer = prior.prepend_to("PDF 兜底未检索到相关段落。")
                sources = _normalize_agent_sources(prior.sources)
                st.markdown(answer)
                _render_sources(sources)
                return answer, sources
            st.warning("未在知识库中找到相关规则，请检查知识库是否构建完整。")
            st.stop()

        st.write(f"🤖 调用 {provider}...")
        try:
            llm = get_llm(provider, api_key, temperature)
        except Exception as e:
            status.update(label="❌ LLM 初始化失败", state="error")
            st.error(f"LLM 初始化失败: {e}")
            st.stop()

        status.update(label="✅ 档案就绪，正在生成回答...", state="complete")

    context_text = format_context(passages)
    if prior:
        context_text = prior.prepend_to(context_text)
        st.markdown(prior.text)
    prompt_template = build_prompt_template()
    chain = prompt_template | llm | StrOutputParser()

    response_text = st.write_stream(
        chain.stream({"context": context_text, "question": user_input})
    )
    from agent.answer_notes import append_note, dated_source_note
    dated_note = dated_source_note(response_text, passages)
    if dated_note and dated_note not in response_text:
        st.markdown(dated_note)
        response_text = append_note(response_text, dated_note)

    source_list = [
        {"book": p["book"], "source": p["source"], "page": p["page"],
         "edition": p.get("edition"), "layer": p.get("layer")}
        for p in passages
    ]
    if prior:
        response_text = prior.prepend_to(response_text)
        source_list = prior.sources + source_list
    unique_sources = _normalize_agent_sources(source_list)
    _render_sources(unique_sources)
    return response_text, unique_sources


# ══════════════════════════════════════════════
#  主界面
# ══════════════════════════════════════════════
def main():
    # ── 标题 ──
    st.markdown(
        "<h1 style='text-align:center'>⚔️ 战锤40K 战术参谋部</h1>"
        "<p style='text-align:center;color:gray'>Hybrid RAG · BGE-M3 · FlashRank Reranker</p>",
        unsafe_allow_html=True,
    )
    st.divider()

    # ── 视图切换（P5-d）：聊天 / 模拟器。模拟器只依赖 db/wh40k.sqlite，不需嵌入模型/LLM Key/向量库，
    #    故放在 load_resources 之前分流，避免为跑模拟白加载 bge-m3。
    #    （chat_input 必须留在脚本顶层，Streamlit 1.35 不允许其进 st.tabs，故用侧边栏 radio 切视图。）──
    view = st.sidebar.radio("🧭 视图", ["💬 聊天", "⚔️ 模拟器"], key="view_mode")
    if view == "⚔️ 模拟器":
        from ui.simulator_panel import render_simulator_panel
        render_simulator_panel(st)
        return

    # ── 加载资源 ──
    try:
        embeddings, vectorstore, reranker, reranker_warning = load_resources()
    except Exception as e:
        st.error(f"❌ 资源加载失败：{e}")
        st.stop()

    if reranker_warning:
        st.warning(reranker_warning)

    if DB_ALIASES_WARNING:
        st.warning(DB_ALIASES_WARNING)

    # ── BM25 索引 ──
    bm25_retriever = build_bm25(vectorstore)

    # ── 侧边栏 ──
    provider, api_key, temperature, filter_books, use_agent = render_sidebar(vectorstore)

    # ── 知识库未就绪 ──
    if vectorstore is None:
        st.warning(
            "📭 知识库尚未构建。\n\n"
            "请先在终端运行：\n```\npython ingest.py\n```\n"
            "完成后刷新此页面。"
        )
        st.stop()

    # ── API Key 检查 ──
    if not api_key:
        st.warning("⚠️ 请在侧边栏填写 API Key。")
        st.stop()

    # ── 聊天历史 ──
    if "messages" not in st.session_state:
        st.session_state.messages = [
            {
                "role": "assistant",
                "content": (
                    "指挥官，战术参谋部已就绪。\n\n"
                    "您可以询问任何战锤40K第十一版规则问题，例如：\n"
                    "- 「黑暗天使的信仰天使数据卡是什么？」\n"
                    "- 「混沌星际战士的混乱符文规则是什么？」\n"
                    "- 「黄金宝座护卫队的拯救掷骰如何计算？」"
                ),
            }
        ]

    # ── 渲染历史消息 ──
    for msg in st.session_state.messages:
        with st.chat_message(msg["role"]):
            st.markdown(msg["content"])
            _render_sources(msg.get("sources"), expanded=False, show_count=False)

    # ── 用户输入 ──
    if user_input := st.chat_input("询问规则、数据卡、战术技巧..."):
        # 显示用户消息
        st.session_state.messages.append({"role": "user", "content": user_input})
        with st.chat_message("user"):
            st.markdown(user_input)

        # ── 生成回答 ──
        with st.chat_message("assistant"):
            if use_agent:
                agent_tools = build_agent_tools(
                    vectorstore, bm25_retriever, reranker, filter_books,
                )
                response_text, unique_sources, degraded = render_agent_answer(
                    user_input, provider, api_key, temperature, agent_tools,
                )
                if degraded:
                    # 合成时保留 Agent 已核对的结果和对应引用。
                    response_text, unique_sources = render_classic_answer(
                        user_input, provider, api_key, temperature, filter_books,
                        vectorstore, bm25_retriever, reranker,
                        prior_text=response_text, prior_sources=unique_sources,
                    )
            else:
                response_text, unique_sources = render_classic_answer(
                    user_input, provider, api_key, temperature, filter_books,
                    vectorstore, bm25_retriever, reranker,
                )

        # ── 保存到历史 ──
        st.session_state.messages.append({
            "role":    "assistant",
            "content": response_text,
            "sources": unique_sources,
        })


if __name__ == "__main__":
    main()
