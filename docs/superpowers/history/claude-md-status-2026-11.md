# November 2026 CLAUDE.md status snapshot

## Current status — 2026-11-28 (release R0–R9 done, follow-ups updated 2026-11-30)

[Release plan and Status table](docs/superpowers/plans/2026-10-29-finish-release-and-followups.md) · [Dated checkpoints](docs/superpowers/history/claude-md-checkpoints.md)

- R0–R9 shipped in PR #75. The active database uses the frozen October 3 inputs and reviewed Chinese projection. F12 re-pinned it at SHA-256 `ee24511401ce92bf6feebafb03de172a02a1b210ec38ea12e8332cd66ac0646d`.
- Merged follow-ups: F1 authority rebuild, F6 long-tail audit and tests, F9 English ability rows, F10 Core Rules retrieval and evidence excerpts, F11 entity substring matching, F12 historical aliases, F14 weapon-name lookup (PR #96), F15 fallback evidence retention, and F16 source dates.
- F2 awaits a completed scheduled staged update; the weekly task is enabled and stage-only, its 2026-11-29 run failed without publishing, and the next is due 2026-12-06 04:00. F3's Chinese name and alias review is closed (owner rulings recorded through round 5 in the staged run's `review/`), but nothing is published: that stage predates F12, so it must be rebuilt on the active database, and its price and current-unit changes are not yet reviewed. F4 Custodes and F13 database corrections follow F3.
- F5.4 completed the field-ledger catalogue check. Literal PDF re-verification and F5.5 rehearsal and promotion remain open. F7.3 verified Docker restart durability after the unplanned 2026-11-30 reboot; the web runs on 127.0.0.1:3001 on this host because Soccer HOT holds 3000.
- F8 archives dated checkpoints and cleans up integrated branches and worktrees. Archiving `archive/drift-20261101/` follows F3.
- Known limits: Custodes data is still October 3 (F3/F4); the FAISS index dates from 2026-09-30 and F3 refreshes it; four Black Library identities stay quarantined; 47 historical names lack support in the retained sources (F6 evidenced 13); points-only Ork entries and the Gunwagon and Runtherd rules are unverified; no full current-Codex parity is claimed.
