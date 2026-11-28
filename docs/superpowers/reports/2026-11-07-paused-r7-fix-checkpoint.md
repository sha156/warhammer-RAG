# Paused R7 fix checkpoint — 2026-11-07

The user requested **save and stop** on 2026-11-07. Supersedes the 2026-11-05 checkpoint.
Since 2026-11-06 the user rule is **workers run on Codex only** (`codex exec`), never Claude
subagents; when Codex runs out, checkpoint and stop. Codex at stop: 5h 87%, 7d 98%
(weekly window resets Mon 2026-11-09 22:18). The one subscription reset was not spent.

## Baseline (verified at stop)

- Branch `codex/review-answer-provenance`, HEAD `b662e3bc7` (R7a, committed, **not pushed**).
- `db/wh40k.sqlite` hash `f6f901656e4fe70b…` = R5 pin. Scheduled task `wh40k-oracle-update`
  is **Disabled**; keep it so before Sunday 2026-11-08 04:00.
- Docker: engine up; `rag-api-1`/`rag-web-1` exited. Nothing built or started.
- Devlog: `8309436` + `1e653e4` (R7a entry) pushed.

## Done

- **R7a** `b662e3bc7`: DeepSeek DSML tool-call markup is recovered as a JSON step only for an
  explicitly named, registered tool; JSON is still parsed first. Host-reviewed; 143 focused
  tests pass; compile/secret/whitespace checks clean.
- **R7e** diagnosed (Codex, read-only): `db_sources/release-check-20260930/host/finish/R7/R7e/REPORT.md`.
  Verdict: the verbatim-question miss is **pre-existing** (same miss on main and Sept 30 code,
  and on the pre-retirement index). The Oct 1 retirement caused a **narrow** regression: for
  the first two agent queries, p34 now lands in the final eight, so the rules floor is
  skipped and p16 is lost. Root cause: unscoped RRF over cross-language candidates
  (`app.py:227`, final 8 at `app.py:505`) plus a floor that checks layer presence, not rule
  coverage (`app.py:518`–`534`). Prototype (`R7e/prototype.py`, scratch only): an
  intent-scoped official rule-heading lane puts p16/p17 at ranks 1/2 for all five 07b rows,
  English control and ten gold #85–94 Chinese queries unchanged. Also flags tool-message
  truncation (`agent/llm_client.py:229`–`235`) as an evidence-loss risk. **Host decision
  pending**: fix before R8 (narrow regression is branch-caused) or move to F6.
- Plan: R7a–R7f and F9 rows plus a log entry added (uncommitted).

## Uncommitted working tree (saved as-is, NOT reviewed)

R7b/R7c/R7d partial fix by Codex, stopped mid-run. Recovery copy:
`db_sources/release-check-20260930/host/finish/R7/R7bcd/stop-20261107/` (`tracked.patch` +
`untracked/`).

| Files | Notes |
|---|---|
| `agent/loop.py`, `agent/tools.py`, `agent/answer_notes.py` (new) | note cleaning, archived-price identity, qualified re-query |
| `db_compile/entity_resolver.py`, `db_compile/source_archive.py` | faction-qualified resolution, archive identity |
| `web_api/formatter.py`, `web_api/structurer.py`, `web_api/trace.py` | presentation |
| `tests/test_r7_answer_defects.py` (new) + 4 edited test files | edited existing expectations — review each change |
| `docs/superpowers/plans/2026-10-29-finish-release-and-followups.md` | host edit (R7 rows) |
| `docs/superpowers/reports/2026-11-05-…`, this file | host checkpoints |

Worker evidence in `R7/R7bcd/`: `tests-before.log` 32 failed / 4 passed (new tests, before
fix); `focused-after.log` 1,497 passed. **Not done:** live replay (`live_replay.py` failed at
import — `ChatRequest` is not in `web_api/contract.py`; `live/` is empty, so no LLM calls
were made), full native suite, `REPORT.md`. Leftover temporary worktree
`C:/Users/Administrator/AppData/Local/Temp/wh40k-r7bcd-head` (detached at `b662e3bc7`, one
untracked test file) — remove with `git worktree remove --force` on resume.

## Resume order

1. Review the R7b/c/d diff at max effort (especially the four edited existing tests and the
   #63/#109/#118/#119 guards), fix the live-replay import, replay chats 01–03, run the full
   native suite, then `/verify` and commit.
2. Decide R7e (fix the narrow regression before R8, or F6), and implement if fixing.
3. R7f: rebuild the API image, re-run the 11 chats + Playwright + error checks, re-judge
   against `R7/judge/VERDICTS.md`.
4. R8 (paid benchmark) and R9 (merge PR #75) need the user's explicit yes.

## 2026-11-08 host review of the partial R7b/c/d tree (no code changed)

Codex 7d is at 100% until 2026-11-09 22:18, so no worker ran. The host reviewed the diff and ran one read-only resolver probe (old HEAD resolver against the new one, 20 queries, active DB `f6f90165`, unchanged).

**Probe result:** no query moved from exact to a different id, and none moved from ambiguous/none to a wrong exact. The changes are: faction-qualified re-queries now resolve (`Priest (AS)`, `Priest (修女会)`, `Helbrute (World Eaters)` none→exact), and whole-word abbreviation ambiguity lists widen (`Priest` 2→15, `Terminators` 2→6, `Intercessor` 2→3). `坦克指挥官` (#63) and `Flamestorm Drake` (#119) are unchanged. This sample is too small to prove there is no regression; see item 1.

**Direction accepted.** Moving model-facing guidance into `model_note`, the public note rewriting, restoring missing qualifications instead of degrading the whole answer, and refusing to join the archived ordinary Calgar to a current price by name alone all address the R7 verdicts.

**Must fix or check before commit:**
1. Resolver blast radius was not measured. `_FACTION_QUALIFIED` now accepts any parenthesized suffix, and `resolve_faction_qualified` returns early, so parenthesized queries no longer fall through to the alias chain or fuzzy matching. The abbreviation pass also runs before difflib. Re-run the earlier ~2,590-query three-class sample (see the 2026-07-27 fuzzy report) and diff old against new. A Chinese base with a qualifier (`牧师（修女会）`) still returns none, because `_abbreviation_keys` accepts English only. Decide whether that is acceptable.
2. In `tests/test_runtime_whole_qualification.py`, `nested_qualifications()` now copies production's substring dedup, so the test shares the premise it is supposed to check. Hard-code the four expected note strings instead.
3. `archive_price_identity_matches`: `r.get("section", "ULTRAMARINES")` passes when a row has no section (fail-open). It should require the section to be present.
4. `public_note` returns "" for a dict that has no composition or variant fields, so such a qualification disappears silently. Prefer an explicit error or a generic visible marker.
5. The test edits were reviewed. The fixture changes (`1 model`→`3 models`, section `ULTRAMARINES`, the second-unit tier) and the ambiguous-price expectation (no `official_prices` without a proven unique identity) are consistent with the R7c intent. The degraded→not-degraded flips follow the new restore-don't-degrade policy and are accepted.
6. Still not done: fix the live replay script (ImportError `ChatRequest`), run the full native suite, write the R7b/c/d REPORT, then R7f. Remove `%TEMP%/wh40k-r7bcd-head`.
