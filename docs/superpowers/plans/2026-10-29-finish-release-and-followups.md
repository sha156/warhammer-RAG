# Finish plan: release PR #75, then all follow-ups

Written 2026-10-29 from the Oct 29 review (full native run, branch audit, data-drift
diff). It covers every open item from that review. Each step is self-contained:
read **Global context**, **Decisions**, **Invariants**, then only the step you run.

**Current checkpoint, Dec 12:** R0–R9 shipped. The weekly update is stage-only.
Use the status table for the follow-ups and the dated receipts for the scope of
accepted changes. The October recovery instructions below are historical.

## Status

| ID | Step | Depends on | Parallel with | Model | Size | Status |
| --- | --- | --- | --- | --- | --- | --- |
| R0 | Stop the drift, archive drifted state | — | — | default | S | done 2026-11-03 |
| R1 | Restore the frozen data baseline | R0 | R2 | default | S | done 2026-11-03 |
| R2 | Fix CI fixture + English-name lookup regression | R0 | R1 | strongest | M | done 2026-11-03 |
| R3 | Merge native-regressions + context-points | R1, R2 | — | default | M | done 2026-11-03 |
| R4 | Chinese-name recovery (Decision C) + ability-count expectation | R3 | — | default | M | done 2026-11-03 (C declined path) |
| R5 | Publish reviewed Chinese projection + regenerate wiki | R4 | — | default | M | done |
| R6 | Full verification, push, CI green | R5 | — | default | M | done |
| R7 | Docker images, browser suite, live chat checks | R6 | R8 | default (strongest judges answers) | L | judged FAIL 2026-11-05 → R7a–R7f |
| R7a | Recover DeepSeek DSML tool-call markup (chats 04, 05) | R7 | R7b–R7e | strongest reviews | S | done 2026-11-06 (`b662e3bc7`) |
| R7b | Answer presentation: formatter failure, raw dicts, duplicate/model-facing notes (01, 02, 06) | R7 | R7e | strongest | M | done 2026-11-28 (`c51893457`) |
| R7c | Archived ordinary Calgar priced by name-only join; Antilochus "not found" (01) | R7 | R7e | strongest | M | done 2026-11-28 (`c51893457`) |
| R7d | Faction-qualified re-query after ambiguity (Priest, 03) | R7 | R7e | strongest (with R7c) | S | done 2026-11-28 (`c51893457`) |
| R7e | Diagnose Core-Rules retrieval miss (07b); fix before R8 if branch-caused | R7 | R7b–R7d | default (strongest decides) | M | branch-caused part fixed 2026-11-28 (`7e36c54e2`, rules floor checks its own top hits); remainder → F10 |
| R7f | Rebuild API image, re-run the 11 chats + Playwright + error checks, re-judge | R7a–R7e | — | strongest judges | M | done; judged in `R7/R7f/VERDICTS-R7f.md` → R7g |
| R7g | Card abilities, caveat dedup, bilingual tables, Captain identity / partial titles (R7f defects) | R7f | — | strongest judges | M | done 2026-11-28 (`0617c291b`, full native 5,705/0/0/0); live replay 10/11, 07b still FAIL (retrieval, not branch-caused) → F10. Public server redeployed at `0617c291b` (`server-redeploy-0617c291b/`) |
| R8 | 115-question benchmark | R6 | R7 | default (strongest triages) | M | run 2026-11-28 on v3.7: 83 ✅ / 16 ⚠️ / 16 ❌ = 72.2; every ❌ triaged (`R8/triage/REPORT.md`: 17 contract caps, 10 name/retirement, 3 DB, 2 variance) → R8a–R8c |
| R8a | Drop 「官方仍合法的」 from `_NEXT_STEP_CONTRACT`; answers from codex-base/dated sources name the dated source and say the full current Codex wasn't checked (#11–20, #75–80, #113) | R8 | R8b | strongest reviews | S | done `b5be6d081` (prompt + deterministic classic-path note; web API has no classic re-answer path) |
| R8b | Resolver indexes normalised `units.name_zh` as exact (conflicts → None); prefer the active row among same-name duplicates (#107, #108; #24/#33 → honest ambiguity). Code only, DB stays `f6f90165` | R8 | R8a | strongest reviews | S | done `8e01e3d08` (audit vs R7bcd 8,392 + R7g 17,370 sets: 0 wrong exact ids, only change = Hellflayer 000004101 → 000001144; full native 5,723 / 0 / 0 / 0, `R8/R8ab/full.xml`) |
| R8c | Paid v3.7 re-run after R8a/R8b, per-question comparison with the 2026-11-28 run | R8a, R8b | — | strongest triages | S | done 2026-11-28 at `7de9fcc05`: 89 ✅ / 15 ⚠️ / 11 ❌ = 77.4 (from 72.2), degraded 32 → 32; up 8 (#14–17, #80, #107, #108, #119), down 2 (#10 judge variance on the same answer, #41 volatile), 0 regressions from R8a/R8b; coverage 6 qualified / 15 missing / 0 rejected (corrected 2026-11-28, see `R8/R8c/coverage-reconciliation.txt`) → F16 (`R8/R8c/REPORT.md`) |
| R9 | Release: PR text, merge, handoff notes | R7, R8 | — | default | M | done 2026-11-28: CI skip fix `820951454` (hosted 5,101 passed / 586 skipped), release notes as PR body, PR #75 merged as a merge commit; CLAUDE.md status, devlog, error-notes, learn-notes and memory updated |
| F1 | Finish the authority rebuild | R9 | F5-prep, F6, F7 | strongest | XL | done — merged in PR #81 (`c230da568`) |
| F2 | Staged update + safe weekly job | R9 (F2.1–F2.3); F1 (rest) | F1 (F2.1–F2.3 only) | strongest | L | F2.1–F2.3 merged in PR #80 (`a9836e4b3`); F2.4–F2.5 merged in PR #83 (`ee3745be7`); F2.6 parent rendering and hashed HTML handoff merged in PR #92 (`8310b1361`). Done 2026-12-06: the 04:00 scheduled `wh40k-oracle-update` exited 0 with `complete_pending_review` and `publication=false` (`db_update.log`; `db_sources/staged-updates/20261206T120000-41fa0805f2364afeab86c9c1c2fb1332/`). All 3,301 manifest-listed live inputs matched their pre-run SHA-256 and sealed post-run baseline hashes, including `db/wh40k.sqlite` (`d676a56611e195e1b7075000e3b38ea3781fe136414c8d1a92057b0f3cda662b`, mtime 2026-12-03). Both worker traces recorded zero writes outside the stage. The trial warned `10 个中文别名碰撞` (kept the first mapping); no promotion was performed. |
| F3 | Adopt current official data (re-baseline) | F2 | — | strongest | L | Promoted 2026-12-03. The sealed SQLite DB, MFM and Black Library list caches, and raw MFM snapshot are installed. Owner rulings shipped in [#112](https://github.com/sha156/wh40k-oracle/pull/112). The Dec 7 audit confirmed the then-live hashes, all three rollback copies and all 31 raw files. The requested Unicode R8 run completed at 82.6%. All 46 source decisions were staged on copies. Answer quality, full acceptance, live indexing/wiki and Docker/API-image verification remain open. See [F3 evidence and remaining work](#f3--adopt-current-official-data-re-baseline). |
| F4 | New Adeptus Custodes codex content | F3 | F5 | strongest | XL | PR1 lifecycle ledger and reviewed policy merged in PR #103 (`2c90c894f`). PR #107 (`9585b7f53`) merged the read-only source coverage audit. Owner scope is officially verifiable fields only. The [#120](https://github.com/sha156/wh40k-oracle/pull/120) integration candidate with `571f50c57` passed 6,189 full-suite and 452 focused tests on the history copy. Merge, deployment and broader source adoption remain open. |
| F5 | Official field ledgers → promotion | R9 (prep), F3 (promote) | F1, F4 | strongest | L | F5.1–F5.4 complete within the reviewed scope. F5.5 Fix A [#105](https://github.com/sha156/wh40k-oracle/pull/105) and Fix B [#111](https://github.com/sha156/wh40k-oracle/pull/111) merged. The [Dec 7 copied rehearsal](../reports/2026-12-07-f55-copied-rehearsal.md) ([#117](https://github.com/sha156/wh40k-oracle/pull/117)) verified 307 guarded rows / 419 cells, rollback and replay, and 189 F5-only wiki file changes with 0 lint errors. Dec 10 cross-rehearsal and opt-in copy gate passed. The owner retained Aquila with official prices and historical-card disclosure. F5 deployment awaits the December-reconciled gate and separate approval. |
| F6 | Long-tail data gaps and test quality | R9 | F1–F5 | default | M (many small PRs) | Keyword links #87, synthetic price fixtures #88, benchmark #41 fix #89, reviewed aliases and Dreadherder preview #106. [#114](https://github.com/sha156/wh40k-oracle/pull/114) merged 13 rebuildable historical T’au lookup aliases (`b91c6aac2`). The Dec 7 source recheck (`D:/Project/f-scratch/f6/20261207T092608Z-research/REPORT.md`) found 0 newly proven, 53 still unproven and 5 contradicted across 58 open items. The F6-only SQLite and detail-cache promotion completed Dec 10 (`7f6c9ec6…`, `5b1fbe25…`). See [publication receipt and scope](#f6--long-tail-data-gaps-and-test-quality-small-independent-prs). |
| F7 | Docker restart durability | R7 | anything | default | S | F7.1 start-on-login enabled 2026-11-28; F7.2 runbook `docs/operations/docker-restart.md`; F7.3 verified 2026-11-30 after an unplanned reboot (evidence `finish/F7/F7.3-20261130/`) |
| F8 | Repo hygiene + CLAUDE.md trim | R9; F1, F2, F5 for their worktrees | — | default | M | PR #97 (`a079977cd`) archived the dated `CLAUDE.md` checkpoints and progress log verbatim and added the worker commit-subject rule. The learn-notes decision is recorded. Saved the PR25 stash patch and verified the recovery bundle before removing six worktrees and deleting 34 local and 15 origin branches. Kept F2/F5/F14, worktrees with protected databases or local changes, and release branches outside main ancestry where required. Evidence is in `finish/F8/` and `archive/f8-hygiene-20261201/`. Dec 10 drift tar and restoration verified. Seven named idle worktrees were removed with owner approval and all branch refs retained. The owner chose project-local GNHF only. `chore/f8-project-local-gnhf` at `7ba0c2df2` tested fresh online and offline setups of v0.1.53 with the pinned prompt; both builds passed 18 tests and produced the same CLI bytes. The global v0.1.41 installation stayed unchanged. The launcher is on the feature branch, not on `main`. Earlier review: `D:/Project/f-scratch/f8/20261207T091523Z/REVIEW.md`. |
| F9 | Card/chat abilities keep English rows; stop counting the faction heading (Captain, R7 chat 06) | R9 | F1–F7 | default | M | done — merged in PR #76 (`f459b096c`) |
| F10 | 07b Core-Rules coverage: section-aware retrieval (§05.04 with p.16–17), passage-aware packing instead of the 2,600/1,200 character cut, keep retrieved evidence when the step budget ends instead of `_fallback` replacing it | R9 | F1–F9 | strongest | M | PR #82 merged (`96c227fda`); loose-end fixes merged in PR #95 (`f130a3592`). Emergency summaries keep whole PDF passages and Wiki sections, and an oversized top passage or first section becomes a bounded excerpt that keeps its heading and rule text and is marked 节选; explicit Core Rules requests use PDF evidence first and balance multipart retrieval. Natural-language 07b live replay improved 0/5 → 5/5 (pp.16–17 and §05.04, indexed p.18 / printed p.19). Strict source-grounded paraphrase results were split fire 0/2 → 0/2, delayed allocation 1/2 → 1/2, and English 0/2 → 0/2. Unchanged v3.7 scored 83.5 (96 correct / 11 partial / 8 wrong) vs R8c 77.4 and same-assets control 82.6. Final #14/#16/#17 had identical source lists to the control and were factually correct, but hit the dated-source cap; the earlier #14 retrieval miss was removed by scoping the multipart expansion to Core Rules. Laptop full suite after the excerpt fixes: 6,023 passed, 0 failed/errors/skips. Dec 3 continuation merged into `main` in [#113](https://github.com/sha156/wh40k-oracle/pull/113) (`0dcb84b0d`): the first Core Rules search on a fresh multipart question preserves the original wording; the section lane keeps the opening rule and uses explicit chapter links to cover another step. On the real index, the model received all five clauses in one search: verbatim 2/5 → 5/5, split fire 2/5 → 5/5, delayed allocation 4/5 → 5/5, English 2/5 → 5/5. The web formatter keeps retrieved pages named inline and falls back to the original prose if layout drops one. In one live replay each, split fire and English both linked target selection to p.16 and excess attacks to p.18; delayed allocation was checked offline only. Dec 7 host verification at `b91c6aac2`: unchanged v3.7 scored 86.1 (99 correct / 10 partial / 6 wrong of 115). The historical runs used different DBs. #87 and #89 regressed in that run; the Dec 10 glossary candidate subsequently passed 3/3 live for each, not a new full benchmark. All nine multipart trials delivered all five clauses to model context and cited pp.16 and 18 in the answers. Full visible coverage was split fire 2/3, delayed allocation 3/3 and English paraphrase 1/3. Visible-answer completeness remains open. Dec 7 report (`D:/Project/f-scratch/f10/20261207T092733Z-verify/REPORT.md`). Earlier evidence: `finish/F10/loose-ends/` (excerpt fixes in `excerpt-fix/` and `excerpt-fix-2/`). See [Dec 10 candidate evidence](#f10--december-10-candidate-evidence). |
| F11 | Tighten the `get_entity` unique-title-substring fallback: 49 newly surfaced wrong pages (e.g. `Blast` → Kustom Boosta-blasta, `增援` → 撤退并增援); try Latin word boundaries, query/title length ratio ≈0.5, skip keyword names; keep the multiple-title hint through the near-miss return | R9 | F1–F10 | default | S | done — merged in PR #78 (`0f2f76c76`) |
| F12 | Restore identity-only aliases for retired spellings that still name live units (XV107, 冷星战斗服指挥官, 幻影泰坦, 警戒者小队, 坦克指挥官 → ambiguous), clean `name_zh` suffixes such as （疑似删除）, re-pin the DB (R8 #4, #44, #52, #63, #111) | R9 | F1 | strongest | M | done — merged in PR #91 (`99c157da0`) |
| F13 | DB corrections: Berzerkers T5 (World Eaters FP v1.3), #114/#115 point values vs the Sep 14 MFM | F3 | — | strongest | S | done — merged in PR #104 (`45981cd62`) |
| F14 | Weapon-name lookup from DB weapon rows (R8 #3, 高能融合炮) | R9 | F12 | default | M | merged (PR #96, `80019d4c1`). Read-only bilingual lookup returns profiles, carriers, factions and recorded sources. Offline #3 matches S 10, AP −4, D6; native 6,052 passed, 0 failed/errors/skips (`finish/F14/`). Review added per-carrier web citations; the rerun with them is native 6,053 passed, 0 failed/errors/skips (`finish/F14/review/`). Known limit, not changed: the web evidence digest keeps only each tool's last call. |
| F15 | Keep earlier tool findings when the loop falls back to PDF search (R8 #119) | R9 | F10 | strongest | S | done — merged in PR #77 (`23b179bcb`) |
| F16 | Carry the source book and date in datasheet/points tool output so dated-source coverage can be met (R8c: 15 contract questions still "missing", e.g. #113 factually right but capped) | R9 | F12–F15 | default | S | done — merged in PR #79 (`25ae709b3`) |
| F17 | Disambiguate the inherited aliases `反击者突击艇` and `打击小队` | F3 | — | default | S | Done in [#116](https://github.com/sha156/wh40k-oracle/pull/116) (`b9f62e784`). Bare `反击者突击艇` lists Space Marines and Black Templars Repulsors (`000002721`, `000002791`). Bare `打击小队` lists Grey Knights Strike Squad and T’au Strike Team (`000000381`, `000000411`). Qualifiers resolve exactly. The offline copy comparison found zero other alias changes. All 269 focused tests passed with 0 skips. Four offline benchmark anchors matched and live model benchmarking was outside scope. Verification report (`D:/Project/f-scratch/f17/20261207T092648Z/REPORT.md`). |

Model tiers: **strongest** = Opus-class (or Codex's top tier) for design, review and
judgement; **default** = Sonnet-class for mechanical work. Sizes: S < 1 h,
M = a few hours, L = 1–2 days, XL = several days.

```
R0 ─┬─ R1 ─┐
    └─ R2 ─┴─ R3 ─ R4 ─ R5 ─ R6 ─┬─ R7 ─┬─ R9 ─┬─ F1 ─ F2(rest) ─ F3 ─┬─ F4
                                 └─ R8 ─┘      ├─ F2.1–F2.3 (parallel with F1)
                                               ├─ F5 prep ───────────┴─ F5 promote
                                               ├─ F6 (any time)
                                               └─ F7 (after R7)          F8 last
```

## Global context

**Repository.** `D:/Project/py/RAG`, GitHub `sha156/wh40k-oracle`, default branch
`main` at `1ae27136f`.
- Release branch: `codex/review-answer-provenance`, HEAD `6b8e6a8f8` plus this
  plan's commit. Draft PR #75 carries 139 commits and 732 files.
- On Oct 29, PR #75's Python CI job was red (one test, fixed in R2); the frontend
  job was green.

**Python.** `D:/Project/py/RAG/.venv/Scripts/python.exe` is 3.11.9. Always set
`PYTHONUTF8=1 PYTHONIOENCODING=utf-8`, because the console is GBK.

**Network.** Use this for `git push`, `gh`, MFM/Black Library fetches, npm and
Docker builds: `export HTTPS_PROXY=http://127.0.0.1:7897 HTTP_PROXY=http://127.0.0.1:7897`.

**Full native suite** (about 6.5 min; always target `tests/`):

```bash
EV=db_sources/release-check-20260930/host/finish/<step-id>; mkdir -p "$EV"
PYTHONUTF8=1 PYTHONIOENCODING=utf-8 ./.venv/Scripts/python.exe -m pytest tests/ -q \
  -p no:cacheprovider --junitxml="$EV/full.xml" --basetemp="$EV/tmp" > "$EV/full.log" 2>&1
grep -E "^(FAILED|ERROR) " "$EV/full.log"; tail -2 "$EV/full.log"
```

Oct 29 baseline: HEAD against the drifted database gave **18 failed / 5,496 passed /
0 errors**. Evidence lives in gitignored `db_sources/release-check-20260930/host/finish/`.

**One writer.** Do not let Codex, GNHF or the scheduled task write to this repo or its
assets while a step runs, unless that step is assigned to them. GNHF exits on a dirty
tree, so keep the main checkout clean between steps.

### Worktrees (all under `C:/Users/Administrator/.codex/worktrees/`)

| Path | Branch | HEAD | State | Used in |
| --- | --- | --- | --- | --- |
| `release-native-regressions/RAG` | `codex/release-native-regressions` | `41e578add` | clean, test-only | R3 |
| `release-rule-chronology/RAG` | `codex/release-context-points` | `2a2e4bc16` | clean, host-approved | R3 |
| `release-final-integration/RAG` | `codex/release-chinese-name-recovery` | `41dc49895` + 5 uncommitted files | **dirty** | R4 |
| `release-native-build-recovery/RAG` | `codex/release-authority-rebuild` | `a522c820c` + 3 uncommitted files | **dirty** | F1 |
| `release-api-reliability/RAG` | `gnhf/objective-finish-the-2621e6` | `4e820136a` | clean, review requested changes | F2 |
| `release-field-sororitas-deathguard/RAG` | `gnhf/objective-finish-eve-d1d51d` | `cf72f4e1b` | clean, report-only | F5 |
| `release-official-revisions/RAG` | `gnhf/objective-finish-onl-ce6398` | `abccf9d60` | clean, report-only | F5 |
| `release-python-security/RAG` | `gnhf/objective-finish-eve-e81d02` | `5f7cb19b9` | integrated | F8 |
| `release-web-security/RAG` | `codex/release-snapshot-resilience` | `6b3dabd40` | merged | F8 |

Recovery copies of both dirty worktrees are in
`db_sources/release-check-20260930/host/stop-20261005/`.

### Data facts (verified Oct 29)

**Frozen baseline.** All pending branch evidence pins these files:

| File | SHA-256 | Restore source |
| --- | --- | --- |
| `db/wh40k.sqlite` | `afb9b99da103b61d25b0db82b824c5caf8aaeed1e7237b739ef0bbf15102b855` | `db_sources/chinese-name-recovery-owned/20261005/frozen/db/wh40k.sqlite` |
| `db_sources/blacklibrary/units.json` | `a497c85edbc0f6ada3f7492e7a743e2948d42877f7d168d3ef96d925b132fc76` | `…/20261005/frozen/db_sources/blacklibrary/units.json` |
| `db_sources/blacklibrary/details.json` | `665c54c74f13b9ba29b7eb7d93df98c0b5982a9d5afd9907fede439bcf0bedbc` | unchanged on disk (also in `frozen/`) |
| `db_sources/blacklibrary/weapon_names_history.json` | `d62eb339627ad99a650c1f60052c64b652bdebbb36a90b72f08298a9503f1fb3` | unchanged on disk (also in `frozen/`) |
| `db_sources/mfm/mfm_points.json` | `20f3c54d5435765d3b075cc608de81aa7371aa582ef38ebe16acf136f02f9040` | `db_sources/release-check-20260930/host/source-freshness-20261004/automatic-update-preserved/mfm_points.json` |

The baseline's raw MFM snapshot is `db_sources/mfm/snapshots/fetch-jtgkljt3`, fetched
2026-10-03T19:00:56Z.

**Drifted state.** The weekly job (scheduled task `wh40k-oracle-update` →
`scripts/run_db_update.bat` → online `db_compile update`) ran on Oct 18 and Oct 25.
It left:
- DB `7aedef12c629c42ffca2fc12d9f90070c179ec0e209344961f48c1b2702cb999`,
  `units.json` `52ae5cc1…`, `mfm_points.json` `47f4ad0c…`;
- new snapshots `fetch-xnquh5wv` (Oct 18) and `fetch-tkgj_vyr` (Oct 25);
- 995 → 1053 aliases;
- 51 Chinese unit names lost, 100 rewritten and 6 gained, all from unreviewed live
  Black Library data;
- current units 1010 → 997.
- **Nov 1 update (R0 finding, 2026-11-03):** the job ran again on 2026-11-01 before R0,
  overwriting the Oct 25 DB (no copy of `7aedef12…` survives). Current drifted state:
  DB `8f7b46cdf2f1e8be767f38d8b78311866211d1e5fb96bffaba52b95cfaea2228`, `units.json`
  `d824b6d3…`, `mfm_points.json` `bf6e7b60…`, new snapshot `fetch-6t362dci`; archived
  in `archive/drift-20261101/` with a manifest. The Oct 25 numbers above are historical.

**The drift also holds a genuine GW update.** Keep it for F3:
- a new Adeptus Custodes codex: 11 official units with no datasheet (e.g. Custodian
  Guard Sodality, Prosecutor Squad), 13 units retired, 16 repriced (e.g. Blade
  Champion 125 → 195);
- Exorcist 220 → 215;
- official ledger +26 / −35 rows;
- the downloads page reports 12 new, 26 revised and 8 removed PDFs.

**Lookup anchors.**
- At HEAD, `get_datasheet("Intercessor Squad")` returns `ambiguous` (regression R2).
- Pre-merge code `fff4d974c` resolves it exactly to `000001157`.
- `Helbrute` must stay ambiguous (four factions).
- `仲裁者小队`, `罗伯特·基里曼` and canonical IDs resolve today.

## Decisions (defaults apply unless the user says otherwise)

- **A — Baseline.** Default: restore the Oct 3 frozen inputs for the release (R1) and
  adopt current GW data afterwards (F3). Alternative: adopt now, which means running
  F3 before R3 and re-pinning all evidence first. That is much longer.
- **B — Release scope.** Default: the release is R0–R9; authority rebuild (F1) and
  staged update (F2) become follow-up PRs. They harden the update pipeline, aren't
  user-facing and are the least finished, and `main` already runs today's pipeline.
  Alternative: run F1 and F2 between R4 and R5, so R5 publishes through them.
- **C — Name-restore guard (R4).** This needs explicit approval. If approved, merge
  the narrow change: it fills empty `units.name_zh` cells only, from details the
  identity gate already accepted, and restores 9 names. If declined or unanswered,
  keep `db_compile/blacklibrary.py` unchanged and register Rukkatrukk Squigbuggy
  (`000001542`) as a reviewed English unit-name fallback.
- **D — Merge style for PR #75.** Default: a **merge commit** with a curated message.
  Reports and evidence cite dozens of SHAs (e.g. `41dc49895`, `fff4d974c`), and the
  F1/F2/F5 branches are built on this history; a merge keeps both reachable from
  `main`. Alternative: squash for a clean log, then move each follow-up branch with
  `git rebase --onto main <old-merge-base> <branch>`. This reverses the squash
  suggestion in the Oct 29 review, for those reasons.
- **Go-aheads.** The R8 paid benchmark run and the R9 merge each need the user's
  explicit go-ahead at that time.

## Invariants (check at the end of every step)

1. Dirty worktrees are never reset, cleaned or stashed away: the Chinese-name
   worktree until R4, the authority-rebuild worktree until F1. Their uncommitted
   files still exist.
2. Active assets change only in R1 (restore), R5 (publish) and F3/F4 (adopt), each
   with a backup and a hash receipt. Active assets are `db/wh40k.sqlite`,
   `db_sources/blacklibrary/*.json`, `db_sources/mfm/*`, `wiki/` and
   `local_vector_store/`. Elsewhere, `sha256sum db/wh40k.sqlite` stays unchanged.
3. Scheduled task `wh40k-oracle-update` is stage-only and was re-enabled for F2.6 (log, 2026-11-28); before that it stayed **Disabled**. It must not write the active database.
4. `git status --short` in the main checkout is empty when a step ends.
5. No new skip, xfail or deselect.
6. Gold files (`qa_gold.json` = v3.6 `a402aed8…`, `benchmarks/v3_edition11/qa_gold_v3.*.json`)
   change only through the versioned-benchmark review.
7. From R2 onward the lookup anchors hold: Intercessor Squad, Captain and Drop Pod
   resolve by English name; Helbrute stays ambiguous; `罗伯特·基里曼` resolves.
8. No whole-file line-ending flips. Check `git diff --stat` before committing; see
   memory `worktree-crlf-vs-lf-blob`.
9. Before any push, the outgoing diff has no `sk-`, `ghp_` or `SESSDATA` values. The
   two known synthetic test values are allowed.

## Anti-patterns (each one already cost this project time)

- **Focused selections as acceptance.** Treating a focused test selection as
  acceptance let R2's two defects through the 649/696-test checks. Every merge into
  the release branch ends with the full native suite.
- **Online update on the main checkout.** Running `python -m db_compile update` online
  there is what drifted the baseline. Until F2 lands, use narrow offline stages on
  copies.
- **Full rebuild on the active DB.** Before F1, don't run `python -m db_compile build`
  on the active DB; retained-metadata preservation through a fresh rebuild is
  unproven.
- **Concluding from a stale branch.** The context-points worktree seemed to fix R2's
  regression only because it predates it. Always test the actual merge result.
- **Silent re-pinning.** Don't re-pin hashes or edit expectations without naming the
  reviewed fact that changed.
- **Hand edits.** Don't hand-edit SQLite rows or generated wiki pages; regenerate with
  the documented commands.
- **Frontend builds from Git Bash/MSYS.** MSYS rewrites `/api`; use PowerShell.

---

# Phase 1 — Release (PR #75)

## R0 — Stop the drift and archive the drifted state

- **Depends on:** none. **Model:** default. **Branch:** none (system change plus
  gitignored `archive/`).
- **Context:** the scheduled task runs an online, publishing `db_compile update` on
  this checkout every Sunday 04:00. Next run: 2026-11-01 04:00. The drifted files
  must be preserved, because F3 needs them as evidence of GW's October changes.

**Tasks**

1. Commit this plan file on the release branch (docs only) so the tree is clean.
2. Disable the task (PowerShell):
   ```powershell
   Disable-ScheduledTask -TaskName 'wh40k-oracle-update'
   (Get-ScheduledTask -TaskName 'wh40k-oracle-update').State   # Disabled
   ```
3. Copy the drifted state, deleting nothing:
   ```bash
   A=archive/drift-20261101; mkdir -p $A/db $A/blacklibrary $A/mfm
   cp -p db/wh40k.sqlite $A/db/
   cp -p db_sources/blacklibrary/units.json $A/blacklibrary/
   cp -p db_sources/mfm/mfm_points.json $A/mfm/
   cp -p db_update.log $A/
   (cd $A && find . -type f ! -name MANIFEST.sha256 -exec sha256sum {} + | sort -k2 > MANIFEST.sha256)
   ```
4. Write `$A/RECEIPT.md` with the date, the task state, the manifest, and a link to
   this plan.

**Verify:** the task is `Disabled`; `MANIFEST.sha256` lists DB `8f7b46cd…` (Nov 1 state; see Data facts);
`git status --short` is empty.

**Exit:** the task is disabled and the drifted state is archived with a manifest.

**Rollback:** `Enable-ScheduledTask -TaskName 'wh40k-oracle-update'`.

## R1 — Restore the frozen data baseline (Decision A)

- **Depends on:** R0. **Parallel with:** R2. **Model:** default. **Branch:** none
  (gitignored data).
- **Context:** the pending branches pin the frozen hashes (see the Data facts table):
  context-points (2 test files), the Chinese-name fixture, and the native-regression
  evidence. Docker is down, so nothing should hold the DB open; check anyway. The
  FAISS index already matches the frozen era, so leave it alone.

**Tasks**

1. Confirm nothing holds `db/wh40k.sqlite` open: no uvicorn, Streamlit or containers.
2. Verify the restore sources' hashes, then copy them back:
   ```bash
   F=db_sources/chinese-name-recovery-owned/20261005/frozen
   M=db_sources/release-check-20260930/host/source-freshness-20261004/automatic-update-preserved/mfm_points.json
   sha256sum $F/db/wh40k.sqlite $F/db_sources/blacklibrary/units.json $M   # must equal the Data facts table
   cp -p $F/db/wh40k.sqlite db/wh40k.sqlite
   cp -p $F/db_sources/blacklibrary/units.json db_sources/blacklibrary/units.json
   cp -p $M db_sources/mfm/mfm_points.json
   mkdir -p archive/drift-20261101/mfm/snapshots
   mv db_sources/mfm/snapshots/fetch-xnquh5wv db_sources/mfm/snapshots/fetch-tkgj_vyr archive/drift-20261101/mfm/snapshots/
   ```
3. Confirm `details.json` and `weapon_names_history.json` already equal their pinned
   hashes. Record `aliases_history.json`'s hash (unchanged since 2026-09-25).
4. Save before/after hashes to `db_sources/release-check-20260930/host/finish/R1/RECEIPT.json`.
5. Run the full native suite on HEAD.

**Verify**

```bash
sha256sum db/wh40k.sqlite db_sources/blacklibrary/{units,details,weapon_names_history}.json db_sources/mfm/mfm_points.json
ls db_sources/mfm/snapshots/          # exactly: 2026-09-14  fetch-jtgkljt3
```

**Exit:**
- All five hashes equal the frozen values.
- The full-suite failures are a subset of the Oct 5 set of 14 (listed in
  `db_sources/release-check-20260930/host/native-intermediate-fff4-20261005/accepted.log`)
  plus the three R2 targets.
- `test_web_api_round3_audit_fixes.py::test_points_badge_is_not_universally_empty_on_the_real_db`
  passes again (1010 current units).

**Rollback:** copy the files back from `archive/drift-20261101/` and move the two
snapshot folders back.

## R2 — Fix the CI fixture and the English-name lookup regression

- **Depends on:** R0; use R1's data for the real-data checks. **Parallel with:** R1.
- **Model:** strongest. **Branch:** `codex/review-answer-provenance`, one commit.

**Context: CI failure.** PR #75's Python job fails
`tests/test_historical_card_points.py::test_agent_datasheet_adapter_keeps_history_without_current_citation`
with `sqlite3.OperationalError: no such column: kind`:
- the fixture at line 38 creates a stand-in `official_mfm_points (faction_slug TEXT)`;
- since the runtime-pricing merge, `get_datasheet` reaches `web_api/official_points.py:98`
  (`exact_unit`), which reads `kind`.

**Context: regression.**
- `agent/tools.py:145 _source_price_result` returns early on any ambiguous price
  (line 177).
- Both callers inherit it: `get_entity` (line 275) and `get_datasheet` (line 710).
- Units reprinted on several MFM chapter pages (space-marines, black-templars,
  blood-angels, dark-angels, deathwatch, space-wolves) therefore can't be looked up by
  English name. That is 63 current SM units, e.g. Intercessor Squad, Captain,
  Apothecary, Drop Pod.
- Every candidate it offers is price-only, so no English-name path reaches the
  datasheet.
- It was introduced by the runtime-pricing merge (`aeba60290`/`da2f536b5` →
  `41dc49895`). Chinese names and IDs still work.
- Merging context-points does **not** fix it; verified with a trial merge on Oct 29.
- `tests/test_audit_leftovers_r1.py` (two tests) already fails on it with real data.

**Tasks**

1. **Fixture.** In `tests/test_historical_card_points.py:38`, replace the stand-in with
   the real empty ledger:
   `from db_compile.mfm_source import write_ledger` then
   `write_ledger(conn, {"fetched_at": "2026-09-14T12:00:00Z", "pages": {}})`.
   Check `tests/test_db_compile_dup_units.py:73` (`official_mfm_points (cost INTEGER)`)
   for the same latent problem; fix it the same way if that test can reach
   `exact_unit`.
2. **Regression fix**, in `_source_price_result`, for plain names only (reserved
   `@mfm:` and `@literal:` selectors keep today's behaviour):
   - when the price is `ambiguous`, resolve the name;
   - if the resolver returns `confidence == "exact"` with a canonical ID, keep the
     candidates that pass `_canonical_identity_matches(db_path, canonical_id, candidate)`;
   - if exactly one remains, `return None`, so the canonical body path continues. That
     is the same rule the function already applies to unambiguous prices;
   - otherwise return the ambiguous result unchanged.
3. **Tests**, in a new file `tests/test_source_price_ambiguity.py` (R3 also edits
   `tests/test_agent_tools.py`):
   - synthetic DB, one generic SM unit priced on two pages → `get_datasheet` returns
     the body and `get_entity` is exact;
   - the same name in two canonical factions → still ambiguous, with both candidates;
   - an `@mfm:black-templars:…` selector → still price-only evidence;
   - real-data anchors (`needs_db`): Intercessor Squad, Captain and Drop Pod resolve;
     Helbrute is ambiguous; `罗伯特·基里曼` resolves;
   - mutation check: with the fix reverted, the new tests fail (record it in the
     commit message).
4. Run the new file plus `tests/test_historical_card_points.py`,
   `tests/test_audit_leftovers_r1.py`, `tests/test_runtime_price_adapters.py`,
   `tests/test_price_selector_roundtrip.py`, `tests/test_agent_tools.py`, and every
   test file that imports `exact_unit` or `_source_price_result` (find them with grep).
5. Commit: `fix(agent): resolve chapter-reprinted unit names to their canonical body; real ledger schema in fixture`.

**Verify:** the commands in task 4, then this anchor probe:

```bash
PYTHONUTF8=1 ./.venv/Scripts/python.exe -c "from pathlib import Path; from agent.tools import get_datasheet as g; [print(q, g(q, db_path=Path('db/wh40k.sqlite')).get('found')) for q in ['Intercessor Squad','Captain','Drop Pod','Helbrute','罗伯特·基里曼']]"
# expect: True True True False True
```

**Exit:** the three previously failing tests pass; the anchors hold; nothing else
regresses in the selection.

**Rollback:** `git revert <sha>`.

## R3 — Merge native-regressions and context-points

- **Depends on:** R1 (hash pins), R2. **Model:** default; strongest if a conflict
  needs judgement.

**Context**

- **`codex/release-native-regressions`** (`41e578add`, based on `fff4d974c`) is
  test-only. It fixes the 12 stale expectations by pinning Oct 3 prices: Apothecary 60,
  Intercessor Squad 85, Eye 10, Hero 20, Helbrute CSM 125 / DG 105 / TS 110 / WE 120.
  Report: `docs/superpowers/reports/2026-10-05-native-regression-reconciliation.md` on
  that branch.
- **`codex/release-context-points`** (`2a2e4bc16`) adds exact SM chapter routing:
  - new `db_compile/mfm_context.py`;
  - per-row chapter pricing in `db_compile/mfm.py` (`_canonical_rows`,
    `_chapter_receipt`);
  - `engines/roster/points.py` and `web_api/official_points.py`;
  - a stricter `_canonical_identity_matches`.
  It has a host approval. On Oct 29 it merged into `6b8e6a8f8` with no conflicts. Its
  tests pin DB `afb9b99d`, so they need R1.

**Tasks**

1. `git merge --no-ff codex/release-native-regressions -m "Merge reviewed native test reconciliation (12 stale expectations)"`
2. `git merge --no-ff codex/release-context-points -m "Merge reviewed chapter price context (exact SM chapter routing)"`
3. Add the chapter-unit case to `tests/test_source_price_ambiguity.py`. A
   BLACK TEMPLARS-keyword unit priced on both SM and BT pages resolves to its body,
   because only the BT candidate passes `canonical_price_slug`. This case needs
   context-points' stricter identity, which is why it wasn't added in R2.
4. Re-run R2's anchor probe on the merged tree.
5. Run context-points' tests (`tests/test_mfm_chapter_context.py`,
   `tests/test_chapter_price_consumers.py`, `tests/test_db_compile_mfm.py`,
   `tests/test_roster_faction_validation.py`, `tests/test_source_only_price_identity.py`).
   Then run the native-regressions selection (314 nodes in its report):
   `tests/test_source_archive.py tests/test_roster_validate.py tests/test_web_api_roster.py tests/test_agent_tools.py tests/test_db_compile_zh_coverage.py tests/test_web_api_stage3.py tests/test_mfm_rebuild_history.py tests/test_blacklibrary_rebuild_bindings.py`.
   Then R2's tests, then the full native suite.

**Exit:** the full-suite failures are exactly
`test_web_api_ability_keywords.py::test_whole_library_spans_lose_no_text_and_have_no_hollow_keywords`
(3317 vs 3332) and `test_zh_weapons.py::test_current_units_fully_localized`. R4 and R5
own both.

**Rollback:** `git revert -m 1 <merge-sha>` for either merge.

## R4 — Chinese-name recovery (Decision C) and the ability-count expectation

- **Depends on:** R3. **Model:** default to integrate; strongest reviews the guard
  change.

**Context**

- Worktree `release-final-integration/RAG`, branch
  `codex/release-chinese-name-recovery` at `41dc49895`, which is already in the release
  branch. Five files are uncommitted:
  - `db_compile/blacklibrary.py` (`populate_zh_details`, near line 263);
  - `tests/test_zh_weapons.py`;
  - new `tests/test_blacklibrary_detail_names.py`;
  - new `tests/fixtures/chinese_name_recovery.json`;
  - new `docs/superpowers/reports/2026-10-05-chinese-name-recovery-acceptance.md`.
- The worker reports 193/193 passing.
- With the change, 9 names are restored from already-accepted details:
  - 7 Ork: Burna Boyz, Lootas, Kustom Boosta-blasta, Shokkjump Dragsta, Boomdakka
    Snazzwagon, Megatrakk Scrapjet, Rukkatrukk Squigbuggy;
  - 2 SM: Eradicator Squad, Death Company Marines with Bolt Rifles.
  - Only Rukkatrukk is current.
- Captain on Bike's Hand flamer and Twin boltgun (`000002702_w4`, `_w9`) stay
  registered English fallbacks.
- The rewritten `test_current_units_fully_localized` checks a normal-stage projection
  of a **copy**, so on its own it no longer catches a stale active DB. R5 adds the
  active-DB check.

**Tasks**

1. Get Decision C.
2. **If approved:** in the worktree, commit the five files with a descriptive message,
   then in the main checkout run
   `git merge --no-ff codex/release-chinese-name-recovery`.
3. **If declined or unanswered:** commit only the tests, fixture and report, with
   `db_compile/blacklibrary.py` unchanged:
   - add `000001542` as a reviewed English unit-name fallback in the fixture;
   - make `_assert_current_name_coverage` accept exactly the registered unit
     fallbacks;
   - fix the report's wording.
4. Change the expected count at `tests/test_web_api_ability_keywords.py:167` from
   3332 to 3330. Add a comment that the two abilities were removed because Grey
   Knights source 2863 no longer projects to AdM Servitors `000000847` (reviewed
   wrong-faction denial). This test reads the active DB, so it passes only after R5.
5. Run the worker's selection on the merged tree (193 cases):
   `tests/test_blacklibrary_detail_names.py tests/test_blacklibrary_document_identity.py tests/test_blacklibrary_identity.py tests/test_blacklibrary_rebuild_bindings.py tests/test_blacklibrary_weapon_history.py tests/test_db_compile_blacklibrary.py tests/test_zh_weapons.py`.

**Exit:** merged; the selection is green except the tests that read the active DB.

**Rollback:** revert the merge or commit.

## R5 — Publish the reviewed Chinese projection and regenerate the wiki

- **Depends on:** R4. **Model:** default.
- **Context:** the active DB is the restored `afb9b99d`. Running the normal offline
  language stages (`stage_zh_details`, then `stage_zh_weapons`) on a copy gives:
  - 1,144 detail rows (from 1,139) and 3,330 Chinese ability items;
  - 14 restored names: the 5 reviewed bindings `000003836`, `000000562`, `000000121`,
    `000000397`, `000003916` plus R4's 9, or only the 5 if C was declined;
  - the wrong-faction AdM Servitor detail (`000000847`) removed.
  Do **not** use `db_compile update` or `db_compile build`.

**Tasks**

1. Set up:
   ```bash
   EV=db_sources/release-check-20260930/host/finish/R5; mkdir -p $EV
   cp -p db/wh40k.sqlite $EV/pre-publish.sqlite
   cp -p db/wh40k.sqlite $EV/candidate.sqlite
   cp -p db_sources/blacklibrary/units.json db_sources/blacklibrary/details.json $EV/
   sha256sum $EV/* > $EV/before.sha256
   ```
2. Project onto the candidate:
   ```bash
   PYTHONUTF8=1 ./.venv/Scripts/python.exe - "$EV" <<'EOF'
   import sys; from pathlib import Path
   from db_compile.update import UpdateConfig, stage_zh_details, stage_zh_weapons
   ev = Path(sys.argv[1])
   cfg = UpdateConfig(db=ev/"candidate.sqlite", offline=True,
                      blacklibrary_cache=ev/"units.json", blacklibrary_details=ev/"details.json")
   assert stage_zh_details(cfg).ok and stage_zh_weapons(cfg).ok
   EOF
   ```
3. Compare the candidate with the pre-publish copy:
   ```bash
   PYTHONUTF8=1 ./.venv/Scripts/python.exe - $EV/pre-publish.sqlite $EV/candidate.sqlite <<'EOF'
   import sqlite3, sys
   A, B = (sqlite3.connect(f"file:{p}?mode=ro", uri=True) for p in sys.argv[1:3])
   T = lambda c: {r[0] for r in c.execute("SELECT name FROM sqlite_master WHERE type='table' AND name NOT LIKE 'sqlite_%'")}
   ok = {"unit_zh_detail", "blacklibrary_detail_identity", "zh_keyword_glossary", "units", "weapons"}
   for t in sorted(T(A) | T(B)):
       ra = sorted(map(repr, A.execute(f"SELECT * FROM [{t}]"))) if t in T(A) else None
       rb = sorted(map(repr, B.execute(f"SELECT * FROM [{t}]"))) if t in T(B) else None
       if ra != rb: print("EXPECTED" if t in ok else "UNEXPECTED", t, len(ra or []), len(rb or []))
   EOF
   ```
   - Any `UNEXPECTED` line stops the step.
   - `unit_zh_detail` must have 1,144 rows.
   - `zh_keyword_glossary` may differ in row order only.
   - The copied caches must be unchanged (compare with `$EV/before.sha256`).

   Then check `units` and `weapons` column by column:
   ```bash
   PYTHONUTF8=1 ./.venv/Scripts/python.exe - $EV/pre-publish.sqlite $EV/candidate.sqlite <<'EOF'
   import sqlite3, sys
   A, B = (sqlite3.connect(f"file:{p}?mode=ro", uri=True) for p in sys.argv[1:3])
   BIND = {"000003836", "000000562", "000000121", "000000397", "000003916"}
   RECOVERED = {"000000019", "000000044", "000001538", "000001539", "000001540",
                "000001541", "000001542", "000000103", "000002285"}   # drop if Decision C declined
   ALLOWED = {"units": BIND | RECOVERED, "weapons": BIND | {"000000847"}}
   def load(c, t):
       cols = [r[1] for r in c.execute(f"PRAGMA table_info({t})")]
       return cols, {r[cols.index("id")]: dict(zip(cols, r)) for r in c.execute(f"SELECT * FROM {t}")}
   bad = 0
   for t, owner in (("units", "id"), ("weapons", "unit_id")):
       ca, ra = load(A, t); _, rb = load(B, t)
       assert ra.keys() == rb.keys(), f"{t}: row set changed"
       for k in ra:
           diff = sorted(c for c in ca if ra[k][c] != rb[k][c])
           if diff and (diff != ["name_zh"] or rb[k][owner] not in ALLOWED[t]):
               bad += 1; print("UNEXPECTED", t, k, rb[k][owner], diff)
   print("unexpected column changes:", bad)   # must be 0
   EOF
   ```
4. Publish: confirm nothing holds the DB, `cp -p $EV/candidate.sqlite db/wh40k.sqlite`,
   and record the new hash as the **release data baseline** in
   `db_sources/release-check-20260930/host/finish/R5/RECEIPT.json`.
5. Add an active-DB guard to `tests/test_zh_weapons.py`: a `needs_db` test that runs
   `_assert_current_name_coverage` on `db/wh40k.sqlite` itself. Then run
   `tests/test_zh_weapons.py`, `tests/test_web_api_ability_keywords.py`,
   `tests/test_db_compile_zh_coverage.py` and `tests/test_blacklibrary_detail_names.py`.
6. Regenerate the wiki with the documented commands only:
   ```bash
   PYTHONUTF8=1 ./.venv/Scripts/python.exe -m wiki_engine.from_db
   PYTHONUTF8=1 ./.venv/Scripts/python.exe -m wiki_engine crosslinks
   PYTHONUTF8=1 ./.venv/Scripts/python.exe -m wiki_engine build
   PYTHONUTF8=1 ./.venv/Scripts/python.exe -m wiki_engine keywords
   PYTHONUTF8=1 ./.venv/Scripts/python.exe -m wiki_engine lint      # 0 errors (1 known warning)
   git status --short wiki/ | head -50
   ```
   Changed pages must be limited to the affected units' pages (ORK, SM, NEC, GK, AE,
   AdM) plus indexes. Anything else stops the step.
7. Commit the regenerated wiki and the guard test.

**Exit:** the receipt holds the new baseline hash; the counts match; the tests pass;
lint has 0 errors; the wiki diff is limited to the expected pages. The FAISS index
was deferred at release. The refresh remains an F3 follow-up.

**Rollback:** `cp -p $EV/pre-publish.sqlite db/wh40k.sqlite`, then revert the wiki
commit.

## R6 — Full verification, push, CI green

- **Depends on:** R5. **Model:** default.

**Tasks**

1. Run the full native suite. It must show **0 failed / 0 errors**, with no new skips
   (the Oct 5 actual-asset run had 0 skips).
2. Wiki lint: 0 errors.
3. Check the native environment: `./.venv/Scripts/python.exe -m pip check`. Start the
   API natively on a spare port and check `/healthz`:
   `./.venv/Scripts/python.exe -m uvicorn web_api.main:app --port 8001`, then
   `curl -s http://127.0.0.1:8001/healthz`. Stop it afterwards.
4. Frontend, in **PowerShell** from `web/` (npm may need the proxy):
   ```powershell
   npm ci; npm run test:unit; npx tsc --noEmit; npm run lint; npm run build; npm audit --omit=dev
   ```
   Expect 22 unit tests to pass and the build to succeed. Record the audit output.
5. Scan the outgoing diff for secrets:
   `git diff main...HEAD | grep -nE "sk-[A-Za-z0-9]{20,}|ghp_[A-Za-z0-9]{20,}|SESSDATA"`.
   Only the two known synthetic values may appear.
6. Push and watch CI (proxy set):
   ```bash
   git push origin codex/review-answer-provenance && gh pr checks 75 --watch
   ```

**Exit:** native, lint and frontend are green, and both CI jobs pass on the pushed
HEAD. Save the evidence in `finish/R6/`.

## R7 — Docker images, browser suite, live chat checks

- **Depends on:** R6. **Parallel with:** R8. **Model:** default; strongest judges the
  live answers.

**Context**

- `docker-compose.yml` runs:
  - `api` as `wh40k-oracle-api:local` on `127.0.0.1:8000`;
  - `web` as `wh40k-oracle-web:local` on `127.0.0.1:3000`;
  - both with `restart: unless-stopped`; assets are mounted read-only.
- Previous images: API `f1224f12…`, web `5156e1f5…` (Sept 30).
- Docker Desktop was not running on Oct 29, after a host reboot.
- Known snags:
  - a stale inference-socket error (Sept 18 workaround: preserve and replace the socket
    folders);
  - a broken WSL install (check `C:\Program Files\WSL\wsl.exe`);
  - build-time proxies must point at `host.docker.internal:7897`, not `127.0.0.1`.

**Tasks**

1. Start Docker Desktop (`docker desktop start`, or have the user start it) and check
   `docker info`.
2. Record `docker images` IDs for rollback.
3. `docker compose build && docker compose up -d`, then wait until
   `curl -s http://127.0.0.1:8000/healthz` reports ready with warmup complete.
4. Check that the container source matches the host for the runtime files changed
   since September (at least `agent/tools.py`, `agent/loop.py`,
   `web_api/official_points.py`, `web_api/formatter.py`, `db_compile/mfm.py`,
   `db_compile/mfm_context.py`, `engines/roster/points.py`). Use
   `docker compose exec api sha256sum /app/<file>` against the host `sha256sum`. The
   mounted DB hash must equal R5's baseline.
5. Run the browser suite (PowerShell, `web/`): `npx playwright test` against the
   deployed services. It should pass 12/12; record which tests are fixture-based or
   intercepted.
6. Manual checks, with screenshots in `finish/R7/`:
   - roster text import: preview and apply, with valid and unresolved lines;
   - simulator with defender retaliation enabled;
   - a new SSE chat answer, then Markdown download and clipboard copy;
   - mobile and desktop layouts: no overflow, readable.
7. Live chat checks in fresh sessions:
   - ordinary Calgar (source-only/historical) vs Armour of Antilochus identity;
   - Guilliman: battle-round frequency, composition, citations, and the Oct 3 points
     (415);
   - Agents Priest vs Sisters Priest;
   - Helbrute cross-faction ambiguity;
   - **English-name lookups for Intercessor Squad and Captain** (R2's regression);
   - a PDF-fallback path;
   - same-session recall and cross-session isolation;
   - 404, 422, 429, 503, network failure and interrupted SSE recovery. Never present
     injected failures as natural ones.

**Exit:** all checks pass, or each failure has evidence and a fix step inserted (see
the mutation protocol).

**Rollback:** `docker compose down`, re-tag the recorded previous images,
`docker compose up -d`.

## R8 — 115-question benchmark

- **Depends on:** R6 (native env; Docker not needed). **Parallel with:** R7.
- **Model:** default to run; strongest to triage.
- **Needs:** `DEEPSEEK_API_KEY` and the user's OK, because it is a paid run.

**Context**

- Command: `scripts/qa_bench.py --path agent --out <file> [--gold <file>] --workers 6`.
- The default gold is root `qa_gold.json`, which is v3.6 (`a402aed8…`).
- The source-cited candidate is `benchmarks/v3_edition11/qa_gold_v3.7_source_cited.json`
  (`aeed2af4…`). It updates #113 (415), #118 (CSM 125 / DG 105), #14, #34 and #93 for
  the Oct 3 sources; see `benchmarks/v3_edition11/README.md`.
- The agent runs on DeepSeek Flash and the judge on deepseek-chat.
- Known volatile questions: #41, #42, #86.

**Tasks**

1. Check v3.7's review status. If it isn't approved, review its changed clauses
   against the Oct 3 sources and record the approval.
2. Run the agent path with v3.7 (primary). Run v3.6 as well only if the user wants a
   continuity comparison; it is a second paid run, and differences are expected only
   on the README-listed clauses:
   ```bash
   PYTHONUTF8=1 ./.venv/Scripts/python.exe scripts/qa_bench.py --path agent --gold benchmarks/v3_edition11/qa_gold_v3.7_source_cited.json --out benchmarks/v3_edition11/qa_agent_results_20261xxx_v37.json
   PYTHONUTF8=1 ./.venv/Scripts/python.exe scripts/qa_bench.py --path agent --out benchmarks/v3_edition11/qa_agent_results_20261xxx_v36.json
   ```
3. Triage every hard-wrong answer:
   - compare per question with the last 115/115 run;
   - for a suspected regression, re-run with the suspect change reverted (the revert
     comparison method);
   - check `meta.tool_calls` for fallback fingerprints;
   - never edit gold to get a pass.

**Exit:** the v3.7 run has 0 hard-wrong, or each one has a root cause plus a fix step
or an accepted, documented limit. Commit the result files.

## R9 — Release

- **Depends on:** R7, R8. **Model:** default. **Needs:** the user's go-ahead to merge.

**Tasks**

1. Write the release notes as the new PR #75 body. Cover:
   - what's in: provenance, roster validation, Chinese source projection,
     source-qualified runtime pricing, chapter pricing, security and API reliability
     work, and the fixes from R2;
   - the data baseline: Oct 3 frozen inputs plus R5's projection, with the new hash;
   - test, benchmark and browser numbers, with links to the evidence;
   - known limits:
     - Custodes reflects the Oct 3 data; the new codex comes in F3/F4;
     - FAISS is not refreshed;
     - the 47 unsupported historical names remain unproven;
     - 4 Black Library identities stay quarantined;
     - Docker restart durability is unverified;
     - there is no full-Codex parity claim.
2. `gh pr edit 75 --title "<release title>" --body-file <notes.md>`, then `gh pr ready 75`.
3. With the user's go-ahead, merge per Decision D:
   `gh pr merge 75 --merge --subject "<curated>" --body "<curated summary>"`.
   For squash, use `--squash`; F1, F2 and F5 then rebase with `--onto`.
4. After merging:
   - `git checkout main && git pull`;
   - `git diff codex/review-answer-provenance main --stat` must be empty;
   - `gh run list --branch main -L 1` must be green.
5. Handoff:
   - **CLAUDE.md:** replace the top section with a short current status and a link to
     this plan (F8 does the full trim).
   - **Devlog:** update `D:/Project/devlog/wh40k-oracle/` (`CHECKPOINT.md`,
     `commits/`) and push it together with the main repo.
   - **error-notes (`C:/Users/Administrator/error-notes/rag/`):** one file each for
     the CI fixture regression, the English-name lookup regression and the
     weekly-task baseline drift. Fill every required field, update the README index,
     then commit and push once.
   - **learn-notes:** `decisions/` gets merge style and restore-then-update; `deadends/`
     gets "focused selections as acceptance".
   - **Memory:** update the plan pointer.

**Exit:** PR #75 is merged, `main` is green, and the notes are pushed.

---

# Phase 2 — Follow-ups (separate branches and PRs off `main`)

## F1 — Finish the authority rebuild

- **Depends on:** R9. **Model:** strongest.
- **Location:** worktree `release-native-build-recovery/RAG`, branch
  `codex/release-authority-rebuild`.

**Implementation and acceptance**

1. `9a146078a` preserves the three Oct 5 edits byte for byte against
   `db_sources/release-check-20260930/host/stop-20261005/authority-rebuild/`.
2. `ac2cc9861` and `8fd72b29a` merge `origin/main` through `a9836e4b3`, including
   the staged-update release.
3. `298b9e6b2` uses chapter-aware MFM verification, checks localization bindings
   once per capture even with an empty registry, shares all five schema definitions,
   and uses the same bounded Windows replace retry as the Black Library snapshot.
   The existing reviewed `Invader ATV` context gap is reported and stays non-current.
4. `6091fa8b7` adds the atomic restored `build` path, including
   `python -m db_compile build --authority-plan <plan.json>`. It checks ledger,
   source, capture, markers, historical receipts and localization, restores raw
   metadata in the caller's transaction, and applies reviewed coverage deltas.
   The pinned September 14 bootstrap establishes the checkpoint for the ordered
   September 30 envelope. Four identical DSL-derived edits use their verified
   canonical detachment guards. Three stale DSL effect projections clear when the
   reviewed detachment text changes.
5. Copied actual-asset evidence is under `D:/Project/f-scratch/f1/evidence/`.
   `chronology-proof.json` confirms Sentinel Powerlifter starts without FRAME or
   history, gains FRAME at September 14, then loses FRAME with both checkpoints
   intact. `final-B/proof.json`, `pinned-A/proof.json` and
   `final-source-only/proof.json` show exact frozen retained metadata and 3,635 equal
   ledger rows each. `retained-B-to-A/proof.json` also matches the exact frozen A
   metadata when the retained prior is B. `pinned-A-cli.log` records the explicit
   CLI run with all 38 source artifacts pinned. `delta-exact-proof.json` confirms
   the two declarations reproduce the same metadata from an absent registry.
   `controls/proof.json`
   records unchanged destination bytes after late verification, cancellation after
   history insertion, close failure and a real Win32 replace denial.
6. `focused.xml` records 343 passed with zero failures, errors or skips. The one
   full native attempt, `full.xml` at `6091fa8b7`, records 5,941 passed, 3 failed,
   0 errors and 0 skips. `9c31843c5` fixes the remaining legacy test-helper import;
   the staged capture fix pins the shared `file_publish.py` dependency in its
   private input closure. All three failed nodes pass in
   `full-failed-rechecks.xml` (3 passed, 0 failures/errors/skips); this is not a
   new full run. The full native gate, independent review and PR publication are
   pending with the coordinator.
7. A review follow-up drops official metadata tables that the retained bundle pins
   as absent, lets a plain `db_compile build` on a legacy pre-snapshot MFM cache
   restore as `origin/main` does (`--authority-plan` stays strict), and removes only
   the destination directories a failed rebuild created; four new regression cases
   fail on the previous head and pass after the fix.

The F1 trial used database SHA-256
`f6f901656e4fe70b2b94f965a1ea0e2ad79e8dfad5bd9867971533ffaae4ffe1`. After the final F12 reapply,
the live database is pinned to `ee24511401ce92bf6feebafb03de172a02a1b210ec38ea12e8332cd66ac0646d`
(`finish/F12/live-reapply-20261130T060942Z/RECEIPT.json`).
The copied coverage evidence certifies source-only prices. Positive evidence for
canonical full-body declarations remains pending a separately reviewed bundle.

**Exit:** merged to `main` with tests and review evidence.

## F2 — Staged update and a safe weekly job

- **Depends on:** R9 for F2.1–F2.3; F1 for the rest. **Model:** strongest.
- **Location:** F2.1–F2.3 are on `feat/f2-staged-update` (`f2-staged-update/RAG`),
  ported onto release `main` from `release-api-reliability/RAG`, branch
  `gnhf/objective-finish-the-2621e6` (`4e820136a`). The latter superseded
  `codex/release-staged-updates`; neither prior worktree was modified.
- **Context:** `python -m db_compile update --stage-only` captures, rebuilds and
  reviews private copies and never publishes. The earlier trial omitted
  `aliases_history.json`, which direct restoration reads. F2.2 pins its 925
  historical pairs alongside the weapon-name history.
- **Known trade-off:** On a direct build, an `mfm_apply` rollback leaves mirror
  prices in place while later stages continue because `mfm_apply` is a non-critical
  stage. This pre-existing behavior is acceptable only while direct weekly updates
  stay disabled. F2.4–F2.6 must block publication when `mfm_apply` rolls back.

**Tasks**

1. Bring the branch up to date with `main` (see F1 task 2).
2. Add a `SnapshotInput` for `db_sources/blacklibrary/aliases_history.json` beside the
   `weapon_names_history.json` entry (`staged_update.py:621`). Add a regression test:
   staged restoration equals direct restoration, including all 43 removed spellings.
3. Fix the latent issue in context-points (review finding 7): `mfm_sync.apply_snapshot`
   must fail convergence when `context_unmatched` contains entries outside a reviewed
   allowlist. Frozen Oct 3 replay: Invader ATV (`000001158`) is the only unresolved
   row. The released DB still marks it current; copied sync clears that marker
   (0 current / 1 non-current unresolved after sync). The allowlist is specific to
   its generic faction identity and the reviewed `INVADER ATVS` source heading.
4. After F1: extend the input closure to `mfm_history`, `source_coverage`,
   `authority_rebuild` and the external historical/bootstrap/bundle paths, with one
   shared private restore invocation.
5. Change `scripts/run_db_update.bat` to run `-m db_compile update --stage-only`, and
   document how to review and promote a staged result.
6. Re-enable the task with `Enable-ScheduledTask -TaskName 'wh40k-oracle-update'`.
   After the next Sunday run, verify that the active hashes are unchanged and a new
   evidence folder exists under `db_sources/staged-updates/`.

**Exit:** merged, and a scheduled run completes without touching active assets.

## F3 — Adopt current official data (re-baseline)

- **Depends on:** F2 (and so F1). **Model:** strongest.
- **Context:** `archive/drift-20261101/` (from R0/R1) and the two moved snapshots show
  GW's October changes; see Data facts. The weekly job reported 12 new, 26 revised and
  8 removed official PDFs. The live Black Library inventory grew from 1,717 to 1,886
  units.
- **Owner decisions, 2026-12-02:** Keep Invader ATV (`000001158`) current and move
  the Praesidium Shield +25 points surcharge from unit-size tiers to wargear
  options. Both rulings shipped in [#112](https://github.com/sha156/wh40k-oracle/pull/112)
  (`415dea4e9`). F3 carried forward the two inherited aliases. F17 shipped
  their disambiguation separately.
- **Review and publication history:** PR #98 (`982e68820`) replayed the five rounds
  of Chinese-name and alias rulings in
  `db_sources/staged-updates/20261129T063000-f3-offline2/review/` and preserved the
  seven F12 alias rows in copy checks. Route B cache binding and review preflight
  merged in #100 (`5ab53e9ba`). Reviewed homonyms and canonical-ID handling in wiki
  tools merged in #102 (`7076e5eca`). Promotion and rollback were rehearsed on a copy.
- **Historical F3 baseline, 2026-12-03:** The receipt records `promoted` for
  `db/wh40k.sqlite`, `db_sources/mfm/mfm_points.json`,
  `db_sources/blacklibrary/units.json` and the sealed raw MFM snapshot. The Dec 7
  audit verified SQLite SHA-256
  `d676a56611e195e1b7075000e3b38ea3781fe136414c8d1a92057b0f3cda662b`,
  both live caches, all three rollback copies and all 31 raw files. See the
  promotion receipt (`D:/Project/py/RAG/db/backups/f3-promotion-20261203T114854Z/promotion-receipt.json`)
  and Dec 7 verification and rollback notes (`D:/Project/f-scratch/f3/20261207T092658Z/PROMOTE.md`).
  This is the frozen baseline for the F3 copy checks and Unicode R8 run below.
  The Dec 10 F6 promotion superseded its live SQLite hash.

**Remaining tasks**

1. **Copy staging complete.** `e9ac6d7b0` applied the 46 catalogue decisions to
   copied sources: 139 archived PDFs, 754 scoped documents (570 EN, 184 ZH).
   The [source decision packet](https://github.com/sha156/wh40k-oracle/commit/b3dda3930)
   does not authorize a live update. The two Custodes corrections still lack
   verified current carriers. Do not publish mirror-only values as official.
   See `D:/Project/f-scratch/f4/source-adoption-20261210/approved-stage-v1/adoption-manifest.json`.
2. Finish the F3 follow-up and independent full-suite acceptance. Reconcile
   hash-pinned tests against the reviewed sources (search for `afb9b99da103`,
   `a497c85edbc0`, `20f3c54d`) and document each changed pin. The `fix/f3-atv-praesidium`
   follow-up (copy checks `verified-focused.xml` 654 passed and
   `verified-offline-gates.xml` 438 passed, 0 skips) remains pending. The separate
   four-file `fix/main-red-tests` candidate `571f50c57` passed all 6,174 tests and
   remains unmerged on its own branch. See the candidate
   report (`D:/Project/f-scratch/red-tests/20261207T092722Z/laptop-verification-01/verification-report.md`).
3. Complete live wiki regeneration and lint. Rebuild the vector index if Black
   Library or documents changed
   (`./.venv/Scripts/python.exe ingest.py --rebuild`), and diff document identity
   against the 3,404 / 1,128 baseline. In the Dec 7 scratch copy, Windows `tar`
   corrupted non-ASCII wiki paths. The first-generation wiki handoff on the
   separate branch at `5b1ef83175` reproduced all 4,978 files byte-for-byte
   with zero lint errors on a copy. Live installation remains pending. See the
   manifest and lint logs (`D:/Project/f-scratch/f3/wiki-handoff-replay-t3-c5ba9dbd/`).
4. **Requested Unicode R8 execution complete.** The run on [#119](https://github.com/sha156/wh40k-oracle/pull/119)
   at `9bb9814bd` completed all 115 questions on unchanged v3.7 gold with exit 0
   and scored 82.6% (95 correct, 15 partial, 5 wrong). It recorded 26 degraded
   answers and 8 of 21 dated-source contracts qualified. Answer quality and
   source coverage still require sign-off. Version benchmark expectations only
   for reviewed official facts. See the Unicode run report
   (`D:/Project/f-scratch/f3/r8-unicode-20261210T071808Z-6891a5/REPORT.md`).

   The earlier F3 diagnostic with distorted wiki paths exited 0 and scored
   88.7% (102 correct, 8 partial, 5 wrong). A separate Dec 7 Unicode attempt
   failed embedding initialization before scoring and exited 1. The diagnostic
   JSON and initialization logs are under
   `D:/Project/f-scratch/f3/20261207T092658Z/integrated/`. F10's 86.1 came from
   its own benchmark on `b91c6aac2`.
   **Dec 12, copy verification:** `d2adcb594` plus the reviewed 13-file overlay
   preserves field-specific citations through failed synthesis and web formatting,
   includes all four current faction prices alongside two historical subjects in
   the Chinese homonym probe, and no longer prices spelling guesses as exact
   matches. The original real-asset run had 2 failures and 24 skips. After
   authenticating the F6 ability delta and staging all 11 retained CSVs, the
   affected modules passed 47/47 and the separate dated-source module passed
   17/17. Running the acceptance file alongside its parent had omitted it.
   These focused results do not certify the full suite. The offline replay of
   115 stored questions and 21 contracts is not a new benchmark score.

   The offline index validator matched exactly 1,127 of 1,127 selected Black
   Library documents against the 3,403-member copy. It excluded the undated
   Legends capture `2904` before indexing. Structured historical lookup remains
   available; neither a new history vector nor a live index was installed.
   Evidence: `D:/Project/f-scratch/finish-20261212/RELEASE-CHECKPOINT.md`.
5. Docker/API-image verification remains an owner-accepted gap. For future
   authorized maintenance, stop the API before a database replacement because
   the Windows read-only bind mount can block it.

**Exit:** the baseline is recorded. The full suite, lint and benchmark remain
independent acceptance gates.

## F4 — New Adeptus Custodes codex content

- **Dec 10 owner decision:** Stage officially verifiable fields only. Leave
  mirror-only numbers out. The integration candidate combined the
  [#120 history branch](https://github.com/sha156/wh40k-oracle/pull/120) with
  `571f50c57` at `22f29f597`. That combination passed 6,189 full-suite tests and
  452 focused tests on the history copy. Merge to main and deployment remain pending.
- **Depends on:** F3. **Parallel with:** F5. **Model:** strongest for DSL; default for
  the import.
- **Context:** 11 official units have no datasheet: Custodian Guard Sodality, Sentinel
  Guard Sodality, Gyrfalcon Jetbike Sodality, Aquilon Terminators (×2 loadouts),
  Venatari (×2), Prosecutor Squad, Vigilator Squad, Witchseeker Squad and Caladius
  Annihilator Grav-tank. Thirteen old units are retired. The new codex probably also
  brings new detachments, stratagems and enhancements.

**Tasks**

1. Check sources: the Wahapedia CSV (`python -m wiki_compile fetch-canonical`, proxy)
   for the new datasheets, and the official PDFs from F3's triage.
2. Import the new datasheets. Retire the old units by archiving, not deleting. Add the
   detachments, stratagems and enhancements; points come from MFM.
3. Write `dsl_payloads/` entries using the P7 honesty markers
   (encoded / partial / not_modeled) and its phase-gate rules.
4. Chinese names in priority order: official zh, then Black Library, then English.
5. Regenerate the wiki (`wiki_engine.from_db --faction AC`, `entities`, `crosslinks`,
   `build`, `keywords`, `lint`) and add Custodes benchmark questions in a new gold
   version.

**Exit:** `mfm --check` shows no Custodes units that exist only in the official
source; tests and lint are green.

## F5 — Official field ledgers → promotion

- **Depends on:** R9 for preparation; F3 for promotion. **Model:** strongest.

**Context**

- The [shared report](../reports/2026-10-01-official-field-preflight-acceptance.md#f53-consolidated-overlay-ledger)
  accounts for all 13 overlays and 323 proposed rows / 440 cells.
- The Daemons/Necrons preparation report is integrated (`6552314b5`, `b30ad297d`).
- Sororitas/Death Guard preparation merged through PR #86 (`4e9bfa377`). It
  carries the 33 + 19 decisions from `gnhf/objective-finish-eve-d1d51d` and
  reconciles 35 rows / 54 cells on a release copy.
- Thousand Sons/Agents preparation merged through PR #90 (`b4de4dce8`). It
  carries the 60 source-record decisions (56 text/keyword/FAQ + 4 numeric groups)
  from `gnhf/objective-finish-onl-ce6398` and reconciles 43 rows / 51 cells on a
  release copy. Both merged pair deltas remain test fixtures.

**Tasks**

1. Reconcile Sororitas/Death Guard. Preparation complete on the F5.1 branch:
   exact pair guards verified against the release copy, with byte-stable replay
   and late-prior rollback. The exact Plagueburst Crawler ability was found and
   its FAQ remains a scoped, zero-patch decision. The fixture is confined to tests.
2. Finish Thousand Sons/Agents. Preparation complete on the F5.2 branch: exact
   pair guards verified against the release copy, with byte-stable replay and
   late-prior rollback (Kairos `000004123_w2`). Five literal official anchors are
   pinned. Unwavering Phalanx needs DSL re-encoding before promotion. The fixture
   is confined to tests.
3. **Done.** Combine all 13 overlays into the shared report.
4. **Catalogue and scoped literal PDF checks done 2026-12-01.** The replacement
   Sororitas, Mechanicus and Imperial Agents PDFs support all 22 guarded rows
   (24 cells). Five Agents citations moved from page 10 to page 8. The October
   Agents PDFs omit Aquila Kill Team and the promoted MFM still lists it. On
   Dec 10 the owner retained Aquila's card and history and its official prices,
   with the disclosure “Current rule body unverified”. F4 owns the current
   Custodes Codex and scoped Printed Product Update entries for Auric Champions'
   Superior Creation and the Dawneagle Shield-Captain's Leader entry. See the
   [literal verification report](../reports/2026-10-01-official-field-preflight-acceptance.md#f54-literal-pdf-verification).
5. **Guarded copy rehearsal complete 2026-12-07.** All 307 rows reached their
   expected targets across 419 guarded cells. Rollback and replay controls passed.
   The F5-only wiki diff changed 187 Markdown and two JSON files with zero lint
   errors. The F5-related rerun on the frozen release DB and pinned sources passed
   476 tests. Six reviewed-overlay and real-corpus DSL checks passed on the
   candidate. Two release-era assertions on the F3 copy reflect approved names
   already present in the F3 baseline and identical in the no-F5 control and
   candidate. The full repository suite remains open. Optional overlay release
   and promotion still require pinned restore inputs, outstanding source decisions
   and reviewed installation steps. See the
   [copied rehearsal](../reports/2026-12-07-f55-copied-rehearsal.md).
6. **Dec 10 cross-rehearsal and opt-in gate:** Both F5/F6 orders reached the same
   logical rows on copies. The F5 gate with Aquila's disclosure and paired rollback
   passed against the published F6 pair. F5 deployment remains pending the
   December-reconciled gate, which is in progress, and separate release approval.
   See the approval sheet (`D:/Project/f-scratch/f5-f6-20261210/APPROVAL.md`).
7. **Dec 12, copy-only gate:** The owner chose no December current cost for the
   Exhibition of Slaughter Periapt. November's 20 is dated evidence only; the
   Spectacle of Spite version remains 25. Do not alias either to Prelude Performer.
   The normalized warm copy matched the prior cold rebuild logically, not byte
   for byte. The strengthened offline profile passed 117 focused tests and 22
   negative controls for evidence, retention, disclosure and destination drift.
   Rebuild from scratch and compare again before considering promotion. In the
   **pre-correction** wiki comparison, 1,362 of 1,725 overlapping paths changed
   only dates; 363 need further review, including link losses. The earlier 23-file
   rollback did not cover them. Require a corrected paired render, lint, source
   checks and a complete rollback test. No live F5 installation is authorized.

**Exit:** promoted with evidence; tests and lint green.

## F6 — Long-tail data gaps and test quality (small independent PRs)

- **Depends on:** R9. **Model:** default.

The 2026-11-29 [source audit](../reports/2026-11-29-f6-long-tail.md) established
the initial backlog. The Dec 7 recheck covered 58 open items: 0 newly proven,
53 still unproven and 5 contradicted. It opened no PR. Keep the unresolved cases
open for new evidence. See the
report (`D:/Project/f-scratch/f6/20261207T092608Z-research/REPORT.md`),
item classifications (`D:/Project/f-scratch/f6/20261207T092608Z-research/classifications.json`)
and verification record (`D:/Project/f-scratch/f6/20261207T092608Z-research/verification.txt`).

PR #106 merged the December 1 code for 11 lookup aliases, the official Dreadherder
preview priced by MFM, and the source binding for Black Library detail `2904`.
The frozen F3 DB already contained those 11 aliases and the preview. The
December 4 UTC follow-up replayed the approved detail
cache and verified a scoped DB candidate: 13 new lookup aliases, the `2904`
community detail and identity rows, and two weapon names on the existing
Legends Imperial Space Marine. Display names, numerical profiles, prices and
matched-play membership were unchanged. That rehearsal is preserved under
`D:/Project/f-scratch/f6/20261204T041123Z/`.

**Dec 10 publication:** The F6-only swap installed SQLite SHA-256
`7f6c9ec6f72cc538189f38c39a4838167212fe229ca93474b01a136e4938f58c` and the
Black Library detail cache SHA-256
`5b1fbe256a21862a5e33a20cfbfcef5cecea1c2df19800e99e0443abced46bdd`.
The scoped delta added 13 alias rows and detail and identity rows for `2904`,
and localized two Imperial Space Marine weapon labels. Current membership held
at 997. Publication scope was SQLite and the detail cache. F5, wiki and FAISS
were outside that scope. The rollback SQLite hash is the frozen F3 hash above.
See the promotion receipt
(`D:/Project/py/RAG/db/backups/f6-20261210T120916Z-a9a9ef66/PROMOTION-RECEIPT.json`).
The changed Black Library listings `2742` and `2754` remain excluded. The Dec 12
check confirmed listing changes but no corresponding verified detail identities.
The two public GW catalogues yielded no new titles for the missing Custodes and
Ork material. This limited check does not establish that a withdrawn title has
no replacement elsewhere, or that the text of a shared title is unchanged.
See `D:/Project/f-scratch/finish-20261212/source-deltas/REPORT.md`.

Source status and maintenance:
- Find public official rules for Gunwagon, Runtherd and the 28 Ork enhancement keys.
  **Dec 7:** Official MFM confirms prices for both units and all 28 enhancements.
  The public official material reviewed verified 0/30 full released Codex bodies.
  Dreadherder is an official preview. Wahapedia 11e has both datasheets and all
  28 exact enhancement keys. Mirror-body import remains deferred to the
  owner-approved track.
- Add Chinese names for Captain on Bike `000002702_w4` and `_w9` only with source
  evidence. **Dec 7:** neither exact profile has a verified Chinese name.
  Keep both in English.
- Retain the provenance tally for the 47 historical canonical names.
  **Dec 7:** 25 exact spellings have non-retired, canonical-identity evidence
  (12 existing aliases and 13 newly reviewed community aliases). Twenty-one remain
  unproven; one Grey Knights Stormhawk spelling has only cross-faction exact evidence
  and conflicts with the Grey Knights official Chinese spelling. No display name changed.
- Periodically recheck the 4 quarantined Black Library wrong-identity responses and
  the remaining source gaps upstream (`scripts/fetch_blacklibrary_details.py`).
  **Dec 7:** Fresh requests for `992`, `1001`, `1002` and `1094` still return
  wrong-faction identities. All four remain quarantined. Live database and
  detail-cache hashes matched before and after the Dec 7 recheck. Verified
  detail `2904` was published in the Dec 10 F6 swap.
- Benchmark #41 (Ork Boyz, partial) fix merged in PR #89.
- In the keyword index, link "规则页 NN.NN" to the core-rules section pages.
  Implemented on `feat/f6-keyword-rule-links`. The generated Markdown and Codex link all
  37 numbered entries to verified sections. The 13 unit-specific entries have no section number.
- Review finding 8: move roster and price arithmetic tests to synthetic fixtures. Keep
  a few real-data canaries that compare against the official ledger rather than
  literal prices. **Implemented on `feat/f6-synthetic-price-fixtures`:** temporary SQLite
  fixtures cover validation, critique, route totals, aliases, card composition, chapter
  projection, repeat prices and paid equipment. Five read-only MFM canaries check the
  retained cache/ledger instead of fixing prices in test code. No production or asset changes.

## F7 — Docker restart durability

- **Depends on:** R7. **Model:** default.
- **Context:** the containers use `restart: unless-stopped`, but after the Oct 29
  reboot Docker Desktop itself didn't start.

Tasks:
1. Enable Docker Desktop's start-on-login.
2. Document the stale-socket recovery.
3. Verify after the next **natural** reboot; don't reboot just to manufacture a pass. Done 2026-11-30 after an unplanned reboot (see the log entry).

## F8 — Repo hygiene and the CLAUDE.md trim

- **Depends on:** R9; F1, F2 and F5 before removing their worktrees. **Model:** default.

Tasks:
1. Delete superseded branches after confirming with `git cherry` /
   `git branch --merged main`:
   - `codex/release-coverage-unicode`;
   - `gnhf/objective-correct-th-2d20ee`;
   - `codex/release-field-daemons-necrons`;
   - `gnhf/objective-finish-eve-e81d02`;
   - `codex/release-official-field-audit`;
   - every branch merged into `main`.
2. Remove a worktree only after its work is integrated and the ignored evidence it
   owns has been copied (`git worktree remove <path>`).
3. Inspect `stash@{0}` (July PR25 debug residue); drop it or save it as a patch in
   `archive/`.
4. Trim CLAUDE.md: replace the 25 dated checkpoint sections (59 KB, loaded into every
   session) with a current status of at most one page plus links. Move the history
   verbatim to `docs/superpowers/history/claude-md-checkpoints.md`.
5. Change the GNHF convention so commit subjects describe the change. 101 of PR #75's
   139 commits read "knowledge handoff… no additional edits were needed", including
   ones that change code. Record this as a learn-notes decision.
6. **Dec 10:** Verified the drift tar and a restoration of all 130 files and nine
   directories. The original archive was retained. With explicit owner approval,
   exactly the seven named idle worktrees in the cleanup receipt were removed,
   with all branch refs retained. See the cleanup receipt
   (`D:/Project/f-scratch/f8/drift-20261210/cleanup-20261210T123117405854Z/RECEIPT.json`).
   The project-local launcher was verified in online and offline installations
   (18 tests each, identical CLI bytes). The implementation is on the feature
   branch at `4b0481d5a`; integration into `main` remains open. Do not change the
   global installation or submit a third-party PR.

## F10 — December 10 candidate evidence

- Keyword candidate `c4182ebb1` passed live 3/3 each for #87 and #89. See the
  keyword report (`D:/Project/f-scratch/f10/semantic-c4182-20261210T084634Z/REPORT.md`).
- The multipart branch checkpoint `924224594` passed 8/9 visible and 6/9 raw
  answers in its live trial. Completeness remains open. See the
  multipart report (`D:/Project/f-scratch/f10/live-924224594/REPORT.md`).
- Experimental `c3ac8e821` remains disabled by default and is a no-go after two
  withheld questions exposed confusion between actor and timing. Earlier offline
  in-scope checks passed 6/6 and 5/5, and 870 focused tests passed. The experiment
  used zero paid runs. See the experiment report
  (`D:/Project/f-scratch/f10/production-retrieval-6bc958d9/REPORT.md`).
- **Dec 12: keep the experiment disabled.** On the independently authored
  24-question scope check, both the initial candidate and a separately written
  revision deferred all 12 eligible and all 12 ineligible queries. Only the
  latter 12 were correct. This was a routing check, not a retrieval or answer
  score. The later time-marker and allocation fixes passed 126 focused tests.
  Replaying the original first retrieval for each of 27 archived responses
  reproduced all 27 prior web event streams and verified eight distinct spans
  against the PDF. These are just three unique questions, not 27 fresh trials.
  Keep the independently verified glossary fix separate from this experiment. Evidence:
  `D:/Project/f-scratch/finish-20261212/scope-next/scope-summary.json`.

---

## Plan mutation protocol

- **Split or insert:** add a step with a suffix (e.g. `R2a`, `F3b`), give it the same
  fields as the others, and update the Status table and graph.
- **Skip or abandon:** set the status to `skipped` or `abandoned` with a reason.
  Never delete a step.
- **Reorder:** allowed only if no dependency edge is broken; update the table.
- **Log every change** under the log below as `date — change — reason — who`.

### Log

- 2026-10-29 — plan created from the Oct 29 review — Claude (Opus 5.5).
- 2026-11-03 — R0 archive renamed `drift-20261025` → `drift-20261101` and Data facts
  extended — the Nov 1 job ran before R0 and overwrote the Oct 25 DB; R1 also moves
  `fetch-6t362dci` (already copied into the archive) — Claude (Opus 5.5).
- 2026-11-06 — inserted R7a–R7f and F9 — R7 live acceptance judged FAIL on 2026-11-05
  (4 pass / 1 format-only / 6 fail, `R7/judge/VERDICTS.md`); the Nov 5 edit that should
  have added these rows failed. R7a committed as `b662e3bc7` — Claude (Opus 5.5).
- 2026-11-28 — R7b–R7f marked done, inserted R7g, F10 and F11 — R7b/c/d (`c51893457`),
  R7e (`7e36c54e2`) and R7g (`0617c291b`) committed and pushed to draft PR #75; R7g live
  replay passed 10/11 with 07b still degraded by retrieval (pre-existing, diagnosed); the
  unique-substring blast-radius rerun left 49 wrong surfaced pages for follow-up. The JD
  Cloud server (117.72.200.170, web :8100, API :8101) was redeployed at `0617c291b` and
  passed public checks. R8 and R9 still wait for the user — Claude (Opus 5.5).

- 2026-11-28 — R8a–R8c and R9 marked done — R8c v3.7 re-run 77.4 (F16 added); the hosted
  DB-less pytest job failed on unguarded R7 asset reads (1 failed / 41 errors at `630ad03a8`),
  fixed by skip guards in `820951454`; the user approved finishing and merging without
  further confirmation — Claude (Opus 5.5).
- 2026-11-28 — F2.1–F2.3 implemented on `feat/f2-staged-update` — ported the staged
  CLI to release `main` without the scheduler edits, restored the alias-history
  input, and made unreviewed MFM context gaps roll back; F2.4–F2.6 still depend
  on F1 — Codex worker.

- 2026-11-28 — corrected R8c and F16 coverage counts — saved R8c summary and per-answer
  quote replay agree; the old counts match the pre-R8c run — F16 worker.

- 2026-11-28 — F10 reworked on `feat/f10-core-rules-coverage`, not yet merged — the
  hardcoded p.16–18 excerpts are replaced by a general section lane
  (`core_rules_sections.py`): it indexes numbered Core Rules sections, starts from
  explicit `NN.NN` keys in the question or from rules chunks retrieval already found,
  follows their cross-references and puts up to five whole-line excerpts first
  (≤900 characters each, ≤2,600 total). A chunk is dropped only when every section it
  holds was excerpted. A key printed twice or found in two books gives nothing; the
  lane is off under a book filter; a bare chapter number is not an explicit key. Tool
  output packing now cuts oversized text at whole lines and lists at whole items and
  records what was cut and how to re-query (`_truncated_fields`); a single oversized
  passage is cut the same way; a datasheet lists every dropped field, not only weapon
  rows. The `agent/loop.py` step-budget change is kept as it was. Offline check on the
  real index, no LLM: 5/5 clauses reach the model for g1, g2, g5, g6 and the verbatim
  query; g3 4/5 (misses "excess attacks are lost"), g4 3/5, verbatim-fallback 1/5; a
  cover question outside 07b gets 13.08/13.09/24.33; a points question gets no
  excerpts and the same results as without the lane. Commit `95220fc65`, merged with
  `main` `c230da568` in `4052d36a4`. Full native 5,973 passed / 0 failed / 0 errors /
  0 skipped; live DB hash unchanged (`f6f901656e4f…`). Not done: live 07b replay and
  benchmark (no paid calls allowed); the emergency evidence summary still cuts each
  passage at 500 characters — Claude (Sonnet 5.5) worker.

- 2026-11-28 — Status table brought up to date: F1, F9, F10, F11, F15 and F16 marked done with their merge commits; F2.1–F2.5 merged (#80, #83) and the weekly task re-enabled for F2.6 — the rows still showed pre-merge states — Claude (Opus 5.5).

- 2026-11-28 — F7.1–F7.2 done: Docker Desktop `AutoStart` set true (was false), runbook added for the hung-backend and stale-socket failures; F7.3 stays open — engine was found hung (`ipc/time` timeouts since 17:13Z) and recovered by a Desktop restart, which is not a reboot — Claude (Opus 5.5).

- 2026-11-28 — reconciled the 52 Sororitas/Death Guard decisions for F5.1 — all
  35 exact priors match the release copy and replay/rollback preserve its bytes —
  Codex worker.

- 2026-11-28 — added a literal official-anchor test for the F5.1 delta (Light of the Emperor 2CP; Plague Marines Bolt Pistol S5 AP-1; Blightlord Close Combat Weapon S5, read from the hash-pinned Sept 30 v1.3 packs) — review Medium: the existing tests only checked the fixture against itself — Claude (Opus 5.5).

- 2026-11-28 — F6 keyword section links added to the generated index and Codex — all 37 numbered entries resolve to published rule sections — Codex worker.

- 2026-11-28 — F6 finding 8: moved price arithmetic to synthetic SQLite fixtures and kept five ledger-based canaries — official refreshes should not change arithmetic test expectations — Codex worker

- 2026-11-28 — F6 benchmark #41: `get_entity` now appends the DB's official abilities when the wiki page's 技能 section is missing any (the count-only Black Library guard in `render_unit` had replaced Boyz's 2 official abilities with 4 Chinese entries) — #41 ✅ in two runs, anchors #109/#119 held, no per-question regressions against r8c — Codex worker
- 2026-11-28 — F5.2 Thousand Sons/Imperial Agents prepared on `feat/f5-ts-agents-reconcile` (60 decisions, 43 rows / 51 cells, fixture `b2ef769f`) — release-copy rehearsal 43 applied / 390 already, byte-stable replay, late-prior rollback; not promoted — Claude (Sonnet 5.5).

- 2026-11-28 — F12 restored seven identity-only alias rows, retained both tank commander candidates, cleaned the Phantom Titan display name, and re-pinned the live DB to `f298bb6aa18c…` (`finish/F12/RECEIPT.json`) — Codex worker.

- 2026-11-29 — F12 review: the projection has seven alias rows. 警戒者小队 resolves to the live Agents Vigilant Squad (`000002683`). The #44/#52 spellings 守护者小队 and 掠夺者小队 were deliberately excluded because the benchmark answer key supplies no source evidence. The projection also cleans the Phantom Titan suffix in `unit_zh_detail`. `load_retired_aliases` leaves a missing database absent, and `load_zh_aliases` preserves ordinary rows with a NULL source.

- 2026-11-30 — F12 final verification on the laptop’s CPython 3.11.5 project venv: 1,179 focused and 6,013 full native tests passed (zero failures, errors, or skips); wiki lint had zero errors. Both copy rehearsals converged to identical rows and a byte-identical second apply. The live reapply changed only `unit_zh_detail.name_zh` for Phantom Titan, from 幻影泰坦（疑似删除） to 幻影泰坦. See `finish/F12/laptop-run-2/` and the final receipt linked above.

- 2026-11-30 — F14 merged as PR #96 (`80019d4c1`); the Status row still said pending review — Claude (Opus 5.5).

- 2026-11-30 — F7.3 verified after an unplanned reboot (Kernel-Power 41 at 15:58 local time, cause unknown): Docker Desktop started at logon, both containers came back with zero restarts, `/healthz` reported ready with warmup done, and the web answered 200 — on 127.0.0.1:3001, because Soccer HOT's web container holds 3000, so the runbook's port was corrected. Not determined: whether the logon was automatic and whether `AutoStart` or the Run entry launched Desktop. Evidence `finish/F7/F7.3-20261130/` — Claude (Opus 5.5).

- 2026-12-01 — F3 Chinese review replay implemented for ordinary builds and staged updates. On a copy of the reviewed offline candidate, it changed 93 canonical names and restored five aliases. On an active DB copy, it changed 50 names, added 93 aliases and removed 14 approved marker aliases. Both copies matched all 142 name rulings and all 112 alias rulings, preserved the seven F12 rows and were byte-identical on the second apply. Stage review and publication remain open.

- 2026-12-01 — Recorded the F2, F3, F8 and F10 merges and refreshed the `CLAUDE.md` status — the table omitted merged PRs #92, #95, #97, #98 and #100, and the F2 scheduled-run and F3 live-promotion gates are still open — Codex worker.

- 2026-12-07 — Recorded the Dec 3 F3 promotion, F5.5 copied rehearsal, F6 source
  recheck, F10 host verification and F17 merge — the plan still called for completed
  work and needed to show the remaining acceptance and adoption decisions —
  Codex worker.

- 2026-12-10 UTC — Recorded the completed F3 Unicode R8 run, candidate full-suite
  result and copied wiki handoff — answer-quality approval and live wiki
  installation remain open — Codex worker.

- 2026-12-10 UTC — Recorded the F6-only publication, F8 archive and authorized
  cleanup, F3–F5 owner decisions, and scoped F3/F4/F10 candidate evidence —
  publication and acceptance now reflect the verified receipts — Codex worker.

- 2026-12-12 UTC — Separated copy staging, data verification and actual release
  for F3–F6, corrected the project-only GNHF scope and recorded the independent
  F10 routing failure to avoid treating narrow replays as acceptance — coordinator.

## Review log

The adversarial review was done inline, without a sub-agent, against completeness,
dependency order, cold-start fitness, verification, rollback and the anti-patterns
above. Findings and fixes:

1. **Coverage.** Every Oct 29 review item maps to a step:
   - review findings 1–2 → R2; 3 → F2; 4–5 → F1; 6 → R4; 7 → F2; 8 → F6; 9 → R9/F8;
   - drift → R0, R1, F3; Custodes → F3, F4;
   - branches → R3, R4, F1, F2, F5, F8;
   - final gates → R6–R9;
   - post-release list → F1–F8.
2. **Dependency.** R2's chapter-unit test needs context-points' stricter identity. It
   was moved to R3.
3. **Dependency.** R4's ability-count expectation reads the active DB, so it passes
   only after R5. The exit criteria now say so.
4. **Cold start.** R5 originally said "regenerate wiki" without the command. It now
   names `python -m wiki_engine.from_db` (there is no `from-db` subcommand).
5. **Safety.** Restoring the frozen DB would hide GW's October data. R0 now archives
   the drifted DB, caches and snapshots, and F3 uses them.
6. **Decision.** The merge-style default changed from squash to a merge commit, because
   evidence SHAs and three follow-up branches depend on PR #75's history. Both paths
   are written out.
7. **Rollback.** Every step that changes data takes a backup before the change. The
   verification-only steps, R6 and R8, need no rollback.
8. **Open risk.** R7 depends on Docker Desktop recovering on this host. If it doesn't,
   insert R7a (diagnose WSL/socket) rather than skipping R7.
9. **Cold start.** R3 and R4 pointed at "the worker's selection" without naming files.
   Both now list the exact test files, taken from the worker XML: 314 and 193 cases.
10. **Verification.** R5 described the per-column check on `units`/`weapons` without
    giving a query. It now includes a script with the explicit allowed-ID sets.
11. **Safety.** The F3 promotion procedure required stopping the API container
    before replacement. On Windows the bind mount can block the replace (compare
    the still-unexplained PermissionError).
12. **Cost.** The v3.6 benchmark run in R8 is now optional, since it is a second paid
    run.
13. **F2.1–F2.3 review, 2026-11-28.** Ported only the staged implementation and its
    tests from `4e820136a` onto release `c47a9bbf4`; the scheduler and its batch
    wrapper are unchanged. The portable regression replays all 43 losses from
    the prior CLI trial. The retained-input offline CLI completed pending review
    with `publication=false`; staged and direct builds produced the same 995
    exact alias rows, including the 43 losses, and pinned all 925 history pairs.
    MFM synced 3,635 equal ledger rows; exception controls verify byte-identical
    rollback for an unknown ID, a changed chapter and a missing generic source
    heading. The replay reported historical raw input unavailable, as expected
    before F2.4. Full native `_ev/full.xml`: 5,806 passed / 0 failed / 0 errors /
    0 skipped, with all 5,723 baseline nodes and 83 new cases. The first complete
    run (`_ev/full-memory-pressure.xml`) hit 24 NumPy allocation failures under
    concurrent host load; the unchanged full rerun passed. Task remains Disabled;
    external input closure, promotion instructions and the scheduled-run gate
    remain after F1.
    Follow-up fixes cover full outside-stage inventories, denied child paths and staged warnings.
