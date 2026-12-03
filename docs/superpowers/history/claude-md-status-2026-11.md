# November 2026 CLAUDE.md status snapshot

The first entry includes the November 30 follow-up. The original release checkpoint follows it. See the [release plan](../plans/2026-10-29-finish-release-and-followups.md#status) for current status.

## Current status — 2026-11-28 (release R0–R9 done, follow-ups updated 2026-11-30)

<!-- Original source line
[Release plan and Status table](docs/superpowers/plans/2026-10-29-finish-release-and-followups.md) · [Dated checkpoints](docs/superpowers/history/claude-md-checkpoints.md)
-->

[Release plan and Status table](../plans/2026-10-29-finish-release-and-followups.md) · [Dated checkpoints](claude-md-checkpoints.md)

- R0–R9 shipped in PR #75. The active database uses the frozen October 3 inputs and reviewed Chinese projection. F12 re-pinned it at SHA-256 `ee24511401ce92bf6feebafb03de172a02a1b210ec38ea12e8332cd66ac0646d`.
- Merged follow-ups: F1 authority rebuild, F6 long-tail audit and tests, F9 English ability rows, F10 Core Rules retrieval and evidence excerpts, F11 entity substring matching, F12 historical aliases, F14 weapon-name lookup (PR #96), F15 fallback evidence retention, and F16 source dates.
- F2 awaits a completed scheduled staged update; the weekly task is enabled and stage-only, its 2026-11-29 run failed without publishing, and the next is due 2026-12-06 04:00. F3's Chinese name and alias review is closed (owner rulings recorded through round 5 in the staged run's `review/`), but nothing is published: that stage predates F12, so it must be rebuilt on the active database, and its price and current-unit changes are not yet reviewed. F4 Custodes and F13 database corrections follow F3.
- F5.4 completed the field-ledger catalogue check. Literal PDF re-verification and F5.5 rehearsal and promotion remain open. F7.3 verified Docker restart durability after the unplanned 2026-11-30 reboot; the web runs on 127.0.0.1:3001 on this host because Soccer HOT holds 3000.
- F8 archives dated checkpoints and cleans up integrated branches and worktrees. Archiving `archive/drift-20261101/` follows F3.
- Known limits: Custodes data is still October 3 (F3/F4); the FAISS index dates from 2026-09-30 and F3 refreshes it; four Black Library identities stay quarantined; 47 historical names lack support in the retained sources (F6 evidenced 13); points-only Ork entries and the Gunwagon and Runtherd rules are unverified; no full current-Codex parity is claimed.

## Current status — 2026-11-28 (release R0–R9 done)

The release plan `docs/superpowers/plans/2026-10-29-finish-release-and-followups.md` is the
single source of truth for status and next steps; R0–R9 are done and PR #75 is released to
`main` as a merge commit (Decision D), so SHAs cited in reports stay reachable.

- Data baseline: Oct 3 frozen inputs plus R5's reviewed Chinese projection, built offline.
  DB SHA-256 `ee24511401ce92bf6feebafb03de172a02a1b210ec38ea12e8332cd66ac0646d`
  (F12 receipt `db_sources/release-check-20260930/host/finish/F12/live-reapply-20261130T060942Z/RECEIPT.json`). The weekly
  online task `wh40k-oracle-update` stays **disabled** until F2 makes it staged and safe.
- Verification: full native pytest 5,723 passed / 0 failed / 0 errors / 0 skipped
  (`finish/R8/R8ab/full.xml`); hosted CI at `820951454` Python 5,101 passed / 586
  local-asset skips, frontend tsc/eslint/build green; Playwright 12/12; benchmark v3.7
  77.4 (89 ✅ / 15 ⚠️ / 11 ❌, `finish/R8/R8c/REPORT.md`).
- Known limits: Custodes reflects Oct 3 data (F3/F4); FAISS not refreshed after the
  projection; 47 unsupported historical names unproven; 4 Black Library identities
  quarantined; Docker restart durability unverified (F7); no full current-Codex parity.
- Next: follow-ups F1–F16 in the plan, each on its own branch and PR off `main`. F8 trims
  the dated sections below into `docs/superpowers/history/`; they are historical.
