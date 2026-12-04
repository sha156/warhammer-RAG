# F4 Custodes Slice B — history checkpoint

This checkpoint is for review, not promotion. The installed F3 database and MFM cache were not modified. The [source audit](f4-custodes-sources.md) records the post-F3 re-pin: 18 priced matched-play IDs, 13 retained old identities and 11 missing current cards. The corrected Praesidium Shield row is a 25-point wargear option. There was no further baseline drift.

## Implemented

- Ruling 2a: four verified Legends moves are marked as historical in matched play. The existing IDs and card rows are retained. No new Legends cards or Boarding Actions records are added.
- Ruling 2c: the five IDs that already lost official pricing retain their old cards and are marked `successor unproven`, with no successor link and no new active alias. Exact historical names and existing aliases can retrieve the history; the agent's current resolver no longer returns a canonical ID for those terms.
- The authority restore pipeline reapplies the decisions after the base build. It rejects changed identities before writing any lifecycle rows. The wiki generator can regenerate only selected IDs; archived pages resolve known term links during generation because the normal crosslink pass skips those pages.

## Evidence

The retained scratch bundle is `D:/Project/f-scratch/f4/sliceB-20261204T035457Z/`. The candidate adds exactly nine `entity_lifecycle` rows. All other SQLite row multisets and schema objects are unchanged, as is the set of matched-play priced IDs. `integrity_check` returned `ok`. SHA-256:

| Database | SHA-256 |
|---|---|
| Post-F3 live baseline | `d676a56611e195e1b7075000e3b38ea3781fe136414c8d1a92057b0f3cda662b` |
| `history-candidate.sqlite` | `9bf80c578fe776828d030180fe457b7fc730bd35f5269947ac030cf4a1272c6a` |

See `receipt.json`, `row-diff.json` and `build-history-checkpoint.py` in the bundle. To replay, pass the branch worktree, the post-F3 baseline and a fresh existing output directory to the script; it opens the baseline read-only and runs the restore stage on its copy. There is no promotion command for the incomplete slice.

```powershell
$Py = 'D:/Project/py/RAG/.venv/Scripts/python.exe'
& $Py -B -m pytest -q tests/test_f4_custodes_history.py tests/test_f4_custodes_sources.py tests/test_custodes_lifecycle.py tests/test_db_compile_update_stages.py tests/test_db_compile_build_lifecycle.py
```

Focused result: 43 passed, 0 failed, 0 errors, 0 skipped; three deprecation warnings (`focused-final.xml`). Full pytest was not run due to the concurrent worker. In the copied wiki, nine pages were regenerated with no hand-edit conflicts. The final lint reported 4 errors, 1 warning, 720 info, 0 fixes. All four errors are the pre-existing duplicate enhancements assigned to the separate cleanup; no F4 page has a lint error.

## Before release

- Ruling 4 requires official numbers. MFM prices all 11 missing cards, but it does not provide model or weapon profiles. The retained GW Guard Sodality preview independently supports its profile (not full released Codex parity); the other ten new cards' numerical profiles are only in the mirror. Obtain official Codex/app evidence or an explicit owner ruling that permits those mirror-backed numbers with honest disclosure. Do not publish them as official.
- Apply 2b with the successor cards in the same promotion candidate, not with dangling targets: Custodian Guard must show both Sodalities; Prosecutors, Vigilators and Witchseekers each map to their approved new ID. The current alias lookup needs to preserve both same-faction candidates for the split.
- Record the Gyrfalcon model-name correction and mirror error at `Datasheets_models.csv:1641` when importing that card. Import only the matched-play Codex and official errata layer, with mirror rule text conspicuously marked `社区镜像，非 GW 官方`; the older Faction Pack is historical. The detachment/rule/stratagem/enhancement import, reused-ID policy, and the two official scoped errata still need integration. Regenerate and lint the final wiki after the separate duplicate cleanup, then verify Chinese coverage, DSL, benchmark and release gates.
