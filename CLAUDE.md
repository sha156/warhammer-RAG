# 战锤40K 规则书 RAG 问答系统

基于本地知识库的战锤40K规则问答：PDF 规则书 → 向量化入库 → 混合检索 → LLM 生成带引用的中文回答。

**版本定位（2026-07-10 裁决）：现行第 11 版**（2026-06-20 生效）。11 版官方沿用十版 codex
（Faction Pack 原文 "supplement your Codex"），语料按层组织：11版核心规则（rules，规则唯一真源）
+ Faction Pack（overlay 补丁）+ MFM/平衡版（points/balance）+ 十版 codex（codex-base 兵牌基底）。
层级清单：`corpus_manifest.json`；迁移计划与进度：`docs/superpowers/plans/2026-07-10-edition-11-migration.md`。
模拟器已按 11 版对齐（先攻判定、掩体命中侧惩罚、USR 审计均完成）。

## Current status — 2026-11-28 (release R0–R9 done, follow-ups updated 2026-11-30)

[Release plan and Status table](docs/superpowers/plans/2026-10-29-finish-release-and-followups.md) · [Dated checkpoints](docs/superpowers/history/claude-md-checkpoints.md)

- R0–R9 shipped in PR #75. The active database uses the frozen October 3 inputs and reviewed Chinese projection. F12 re-pinned it at SHA-256 `ee24511401ce92bf6feebafb03de172a02a1b210ec38ea12e8332cd66ac0646d`.
- Merged follow-ups: F1 authority rebuild, F6 long-tail audit and tests, F9 English ability rows, F10 Core Rules retrieval and evidence excerpts, F11 entity substring matching, F12 historical aliases, F14 weapon-name lookup (PR #96), F15 fallback evidence retention, and F16 source dates.
- F2 awaits a completed scheduled staged update; the weekly task is enabled and stage-only, its 2026-11-29 run failed without publishing, and the next is due 2026-12-06 04:00. F3's Chinese name and alias review is closed (owner rulings recorded through round 5 in the staged run's `review/`), but nothing is published: that stage predates F12, so it must be rebuilt on the active database, and its price and current-unit changes are not yet reviewed. F4 Custodes and F13 database corrections follow F3.
- F5.4 completed the field-ledger catalogue check. Literal PDF re-verification and F5.5 rehearsal and promotion remain open. F7.3 verified Docker restart durability after the unplanned 2026-11-30 reboot; the web runs on 127.0.0.1:3001 on this host because Soccer HOT holds 3000.
- F8 archives dated checkpoints and cleans up integrated branches and worktrees. Archiving `archive/drift-20261101/` follows F3.
- Known limits: Custodes data is still October 3 (F3/F4); the FAISS index dates from 2026-09-30 and F3 refreshes it; four Black Library identities stay quarantined; 47 historical names lack support in the retained sources (F6 evidenced 13); points-only Ork entries and the Gunwagon and Runtherd rules are unverified; no full current-Codex parity is claimed.

## 运行方式

```powershell
# 必须用项目虚拟环境（系统 python 是 3.9，不支持本项目语法）
.\.venv\Scripts\python.exe ingest.py            # 增量构建索引
.\.venv\Scripts\python.exe ingest.py --rebuild  # 清空重建
.\run_streamlit.ps1                             # 启动 Web 界面（app.py）

.\.venv\Scripts\python.exe -m wiki_compile extract          # 扫描实体清单
.\.venv\Scripts\python.exe -m wiki_compile fetch-canonical  # 下载 Wahapedia CSV（需代理）
.\.venv\Scripts\python.exe -m wiki_compile pair --llm       # 中英配对（LLM兜底需 DEEPSEEK_API_KEY）
.\.venv\Scripts\python.exe -m wiki_compile terms            # 生成 wiki/terms.*

# 生成物只准由正规命令产出（测试一律写临时目录，跑完 git status 必须干净）
.\.venv\Scripts\python.exe -m wiki_engine keywords          # wiki/indexes/keywords.{md,json}
.\.venv\Scripts\python.exe -m wiki_engine lint              # 0 error 才算过
```

### 重建库后中文层的复现路径（`db/wh40k.sqlite` 是 gitignored，别靠库里现有的东西）

```powershell
.\.venv\Scripts\python.exe -m db_compile build   # 重建后自动跑 restore_authority_layers
```

`build` → `update.restore_authority_layers` → `stage_zh_details` → `blacklibrary.populate_zh_details`，
从**本地缓存** `db_sources/blacklibrary/details.json`（gitignored，刷新走
`scripts/fetch_blacklibrary_details.py`，需网络）灌回 `unit_zh_detail` 与 `units.name_zh`。
2026-07-27 实测：已提交代码 + 当前缓存 → 1135 行（`matched 939 / matched_by_zh 7 / unmatched 131`），
**中文名桥那 8 行一个不少**，所以「库里有、代码里没有」的风险在这一层不存在。
钉死用例 `tests/test_db_compile_zh_coverage.py::TestRealCorpus::test_zh_name_bridge_survives_a_db_rebuild`
（在库的副本上重跑，真库零改动）。

## 架构与技术栈

- `ingest.py`：PDF（`data/`）→ PyMuPDF 提取 → SemanticChunker 分块 → bge-m3 嵌入 → FAISS（`local_vector_store/`）
- `app.py`：Streamlit 界面；检索链 = FAISS + BM25（jieba 中文分词）+ 查询别名扩展（sqlite aliases
  `load_alias_expansions` + 少量硬编码）+ RRF 融合 + **11版规则层保底**（单独按 `layer=rules` 过滤强塞
  最高真源进上下文，`RULES_FLOOR_FETCH_K` 防冷门英文术语跨语饥饿）→ LLM（deepseek-chat / glm-4-flash）。
  FlashRank 重排默认关闭（`USE_RERANKER=False`）：实测 ms-marco 系列（含 MultiBERT）对中文重排差于 RRF 顺序
- `hf_embeddings_compat.py`：HuggingFaceEmbeddings 兼容层
- 模型缓存在 `opt/`（bge-m3、ms-marco-MiniLM-L-12-v2 等），CPU 推理
- 嵌入走 hf-mirror 镜像 + Clash 代理（127.0.0.1:7897），相关环境变量在 ingest.py 顶部设置

## 数据事实（2026-07-10 语料重组后）

- `data/` 下 61 个 PDF：11 版英文官方（Core Rules + 26 Faction Pack + Event Companion +
  Terrain）、11 版中文民间译本（6月4日分数=MFM v2.7、6月4日平衡版）、十版 codex 兵牌基底
  （中文为主 + 死亡守望/帝国骑士英文版）；`总规则.zip`（295MB）是原始来源备份，不入库
- 被 11 版整体取代的十版规则类 3 本（总规则/技能速查表/规则注解）在 `archive/10th_rules/`；
  旧版本重复 codex 在 `archive/`（勿回灌）
- PDF 来自多个汉化组（老湿腐/DavidZ/双子星/kasa/官方），版式各异，勿用固定正则解析
- 官方点数以 mfm.warhammer-community.com 实时站为真源（`db_compile mfm --fetch/--check/--apply`），
  2026-07-10 校验 1224/1224 一致。S4 已落账：`db/wh40k.sqlite` 已是 11 版数值真源（Wahapedia 滚更并入
  6 月勘误），`db_compile/fp_errata.py` 外科补真漂移（25 飞机移动 + 3 FW 单位 + 2 武器格 + 插 3 兽人新单位），
  带 from 守卫、挂 restore_authority_layers 防重建丢；CLI `python -m db_compile fp-errata`

## 约定

- API key 一律走环境变量（`DEEPSEEK_API_KEY` 等），不落盘
- `data_refined/` 的页级缓存带 prompt 版本号，改 prompt 后可选择性重跑
- 根目录的 `*.log` / `*.err` / `*.out` / `temp.pdf` 是运行产物，不要提交

- GNHF/worker commit subjects must describe the change.
