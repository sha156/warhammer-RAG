# F5 matched-play overlay candidate

**Status: staged and rehearsed; not promoted.** Fix A (#105) and Fix B (#111)
are already in the base. The new F5 manifests are selected explicitly for the
staged authority restore. The default manifest and scheduler are unchanged.

## Source scope

From the 323 prepared rows / 440 cells, the candidate includes 301 rows / 413
cells across 12 of 13 overlays. This includes Chaos Daemons and Necrons, whose
previously integrated preparation reports were not live data. The remaining
17 Custodes rows are based on the superseded Faction Pack v1.2 and are not used
as current Codex rules; the current Codex/official errata and F4's bounded
community mirror policy apply instead. Five other rows target existing Legends
history only: Grey Knights Relic Razorback, Sentinel Powerlifter, Gauss Pylon,
Repressor and Battle Sanctum. No Legends or Boarding Actions imports were added.

The September and October manifests cite 15 retained official PDFs checked for
hash and page bounds. Twenty approved rows from the changed Sororitas,
Mechanicus and Imperial Agents packs were rebound to the October PDFs after
checking their cited quotes. The Imperial Agents Storm bolter citations now
point to page 8. The older packs with unchanged catalogue entries retain their
frozen, reviewed source anchors; this is not a full current-Codex text audit.

Six additional October changes bring the total to **307 rows / 419 cells**:

- Sororitas: Desperate for Redemption uses the explicitly printed English
  Command-phase timing (the Chinese page gives conflicting timings); Solemn
  Procession triggers at the start of your turn, not the battle round.
- Mechanicus: Chant of Electrotraction drops BATTLECLADE; Guided Retreat moves
  to selection for Fall Back and re-rolls hazard rolls; Thulia Ghuld's Rod of
  the War Forge carries the Icon of War FAQ, with no change to the three
  selectable abilities.
- Imperial Agents: Callidus Assassin's Neural Shredder gains BLAST 2 and loses
  PRECISION. Its other keywords and profile numbers are unchanged.

Three October DSL variants pin the updated source text and keep their existing
simulation boundaries. Unsupported mechanics are still not modeled. Changed unit
bodies and weapon profiles carry the reviewed translation guards, rather than
using unverified Chinese prose or a different profile's name. The two Mechanicus
Chinese inch-glyph fixes have no semantic delta. No Terrax FRAME change is
applied: the newer cover drops the notice and the Legends body never showed it.

## Copied rehearsal and handoff

Evidence is in `D:/Project/f-scratch/f5/rehearsal-20261204T035110Z/`. The F3
promotion receipt pins the input DB to
`d676a56611e195e1b7075000e3b38ea3781fe136414c8d1a92057b0f3cda662b`.
The candidate database SHA-256 is
`0cdb5b1cf74477df7bacccbd2cc661d279c0815bf24cc35460dd97fd5b299865`.
The live DB was read only and its hash was unchanged.

- `assembly.json`: selected overlay counts, excluded row keys, PDF paths/hashes.
- `candidate.sqlite`, `RECEIPT.json`, `row-diff.json`: copied candidate,
  checksums, prior-value accounting and full database row diff. There were 306
  exact priors, one already current, no conflicts, and 306 updated rows. SQLite
  integrity passed. The MFM ledger checked 3,627 rows, with zero point differences;
  no unit points or membership changed. All 2,901 DSL entries accounted for, with
  25 updated, 2,876 already current, no fingerprint mismatches or skips.
- `rollback-receipt.json`: a bad prior in the last October patch aborted the
  source stage and rolled back the copy byte for byte. A guarded source replay
  matched 698 transitions, made zero writes and preserved the candidate bytes.
  `restore-replay-receipt.json`: a second full authority restore preserved every
  logical row, though other restore stages rewrote SQLite pages.
- `wiki-candidate/`: generated with the standard `from_db`, `entities`,
  `crosslinks`, `build` and `keywords` commands on the DB and wiki copies.
  `wiki-lint-retry.log`: **0 errors, 1 warning, 724 info, 0 fixes**. Rapturous
  Agony retains the published Thieves of Pain path and is not duplicated.
  Against an identically regenerated F3 control, `wiki-f5-only-diff.json`
  records 187 changed Markdown files and two changed JSON files, with no added
  or removed paths.
- `focused-final.xml`: **250 passed, 0 failed, 0 errors, 0 skipped** against
  the F3 baseline copy. `candidate-dsl.xml`: the real-corpus DSL check also
  passed separately against the candidate. The full native suite, FAISS refresh
  and live runtime verification were not run in this task.

From the code worktree, use the project Python to export the ordered manifest:

```text
python -m db_compile.source_reconcile --export-reviewed-f5
```

Save stdout as UTF-8 `source-reconcile.json`, then pass its path as
`source_reconcile_manifest` to `UpdateConfig` (or `--source-reconcile-manifest`
to the staged update). For the exact copied promotion rehearsal, run:

```text
D:/Project/py/RAG/.venv/Scripts/python.exe -I D:/Project/f-scratch/f5/rehearsal-20261204T035110Z/rehearse.py
```

The replay configuration uses the F3 sealed inputs, installed MFM and alias
cache, and this branch's DSL payloads. Before promotion, the coordinator must
pin this manifest as an input for subsequent restores; the old default does not
know the F5 target states. Promote only with the separate backup/receipt flow.

**Open owner decision:** both October Agents packs remove Aquila Kill Team
`000004174`, but the promoted MFM still lists current 110/210-point tiers. The
candidate preserves the unit; decide its lifecycle before claiming alignment.
F4 still owns the current Custodes import and exact carriers for the Printed
Product Update (Auric Champions Superior Creation and the Dawneagle Leader
entry). Missing carriers and unresolved identities from the preparation ledger
were not filled by name similarity or by extrapolation.
