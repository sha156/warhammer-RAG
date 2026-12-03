# 战锤40K 规则书 RAG 问答系统

基于本地知识库的战锤40K规则问答：PDF 规则书 → 向量化入库 → 混合检索 → LLM 生成带引用的中文回答。

## Current status — 2026-12-02

Follow the [release plan](docs/superpowers/plans/2026-10-29-finish-release-and-followups.md#status) for dependencies and exit criteria. Read the [dated checkpoints](docs/superpowers/history/claude-md-checkpoints.md), [November status snapshot](docs/superpowers/history/claude-md-status-2026-11.md) and [July data notes](docs/superpowers/history/claude-md-july-data-notes.md) for historical evidence.

- R0–R9 shipped in PR #75. The F12 database pin for the October 3 inputs and reviewed Chinese projection is `ee24511401ce92bf6feebafb03de172a02a1b210ec38ea12e8332cd66ac0646d`.
- F2's stage-only scheduler changes are merged through PR #92. The November 29 run returned 1. Acceptance requires a successful scheduled run that preserves the active assets.
- F3's Chinese replay, stage binding and homonym fixes are merged through PR #102. Live promotion still requires an F12-bound stage and review of price, current-unit and downloads changes. The F4 Custodes lifecycle ledger (PR #103) and F13 correction code (PR #104) are merged. Live data work follows F3.
- F5.4 completed scoped literal PDF checks. The F5.5 restore-chain fix (PR #105) is merged. Source follow-up, rehearsal and promotion remain open.
- F10 still has verbatim single-search coverage and paraphrase citation work after PR #95. F14 bilingual weapon lookup is merged in PR #96. F7 verified recovery after the November 30 reboot. The local web port is 3001. [Docker runbook](docs/operations/docker-restart.md)
- F8's checkpoint archive and hygiene work merged in PR #97. The plan tracks retained worktrees and unique commits, the upstream GNHF prompt and the post-F3 drift archive.
- Data limits include the October 3 Custodes baseline, the September 30 FAISS index, four quarantined Black Library identities and unverified Ork rules and Bike weapon names. F6 found evidence for 13 of 47 reviewed historical spellings. Full current-Codex coverage remains unverified.

## 运行方式

Use the project CPython 3.11 virtual environment. [Supported installation](README.md#supported-installation)

```powershell
.\.venv\Scripts\python.exe -m pytest tests/ -q
.\.venv\Scripts\python.exe -m wiki_engine lint --no-fix --no-report
.\run_streamlit.ps1
```

The packaged website uses FastAPI (`web_api/`) and Next.js (`web/`). Compose mounts `opt/`, `local_vector_store/`, `db/` and `wiki/` read-only. [Runtime commands](README.md)

`db_compile build` restores authority layers from reviewed local inputs, including cached Black Library details for `unit_zh_detail` and `units.name_zh`. Build and ingest write assets. Rehearse on an isolated copy. Use `update --stage-only` and the documented inputs for a staged update. [Staged update runbook](docs/operations/staged-update.md)

## 数据与约定

- The project uses 11th-edition Core Rules and Faction Pack overlays, official points and balance updates, and Codex base entries. `corpus_manifest.json` assigns layers. `corpus_policy.json` controls source retirement. Exclude retired fan PDFs and their derived inputs from rebuilds. Keep English where verified Chinese is unavailable. [Corpus manifest](corpus_manifest.json) · [Retirement policy](corpus_policy.json) · [Source authority and coverage](README.md#source-authority-and-coverage-limits)
- Current-unit policy lives in `db_compile/active_units.py`. Preserve source dates and identity evidence when applying corrections. SQLite, the FAISS index, models and raw caches are local assets. Use the normal generators for tracked wiki outputs and run wiki lint after wiki changes. Run tests against temporary copies when they write assets.
- Keep API keys in environment variables. Keep root `*.log`, `*.err`, `*.out` and `temp.pdf` out of commits. Refined page caches track prompt versions.
- GNHF/worker commit subjects must describe the change.
