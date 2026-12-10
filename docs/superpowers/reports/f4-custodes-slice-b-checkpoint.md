# F4 Custodes historical identities

The history slice was replayed on main `b3915e8f7` on 7 December 2026. PR #103 introduced the lifecycle ledger and PR #107 merged the source audit. Git and PR history showed that the nine decisions were still outstanding. This change carries forward the retained checkpoint at `93a69adab` and its post-F3 source re-pin at `9dd47b3a1`.

## Approved identities

The October 3 MFM inventory and retained F12 SQLite establish the old IDs. The promoted F3 MFM confirms that all nine left the priced matched-play pool. Owner ruling 2a records the four explicit GW Legends moves. The 11e mirror confirms the old ID bindings in its Legends inventory under source `000000397`. Owner ruling 2c records five exits with successor identity unproven. The page locators below refer to the historical English Faction Pack v1.2. [Source audit and source links](f4-custodes-sources.md)

| Old ID | Stored card | Matched-play disposition | Evidence |
| --- | --- | --- | --- |
| `000000883` | Venerable Contemptor Dreadnought | Legends, 2a | GW roster announcement, 11e mirror `Datasheets.csv:2` |
| `000000884` | Venerable Land Raider | Legends, 2a | GW roster announcement, 11e mirror `Datasheets.csv:3` |
| `000002088` | Aleya | Legends, 2a | GW roster announcement, 11e mirror `Datasheets.csv:19` |
| `000002519` | Valerian | Legends, 2a | GW roster announcement, 11e mirror `Datasheets.csv:21` |
| `000001558` | Aquilon Custodians | Successor unproven, 2c | Faction Pack pp. 13–14 |
| `000001559` | Custodian Guard With Adrasite And Pyrithite Spears | Successor unproven, 2c | Faction Pack pp. 9–10 |
| `000001560` | Agamatus Custodians | Successor unproven, 2c | Faction Pack pp. 17–18 |
| `000001561` | Venatari Custodians | Successor unproven, 2c | Faction Pack pp. 19–20 |
| `000001563` | Sagittarum Custodians | Successor unproven, 2c | Faction Pack pp. 11–12 |

Each decision preserves the existing card and page with a null successor ID. Existing spellings lead to historical lookup. The restore and update pipelines apply the decisions after MFM and alias restoration, rejecting changed identities or renewed current MFM pricing. The agent preserves a known archive result through fallback handling and keeps current points empty. Historical points remain available through an explicit history lookup.

## Current-main rehearsal

Evidence is stored in `D:/Project/f-scratch/f4/history-main-20261207/`. The live F3 DB, MFM and Black Library assets matched their promotion hashes before and after. The audit replay was byte-identical to the retained Slice A result (`130b4d858510d5c73c107093f3f92947e533c321d7b65bd08cd743faf7ac399e`).

- Used the same code, F3 seed and local authority inputs for both copies, omitting only the F4 stage from the control. The control added 13 approved F6 T’au aliases. The candidate differed from it by exactly nine `entity_lifecycle` inserts, with identical SQLite schema, all other table contents, 997 priced IDs overall and 18 priced Custodes IDs. All 11 current gap cards were absent. Both copies passed SQLite integrity checks. The final candidate SHA-256 was `f1de196c870b4a51464cfb31c021b7801140ec0f1f32464cb23e3dfd7776261a`. See `final-db/db-receipt.json` and the two row diffs.
- A direct replay preserved the candidate bytes. A complete authority replay preserved every logical row. Renaming the old Agamatus row caused the critical restore stage to stop without writing any of the nine decisions. Direct rejection left the drifted copy byte-identical. The focused suite also checks rejection when an old ID regains a current price.
- Ran the normal unit generator, entity generator, crosslink pass, index build, keyword generation and lint on each wiki copy. The F4-only diff changed the nine history pages, the two navigation indexes, the generation hashes and one link in Unleash the Lions. Its Aquilon Custodians mention remains as plain text. No paths were added or removed. Both normal lint runs returned **0 errors, 1 warning, 724 info, 0 fixes**.
- Ran targeted unit generation twice. It rewrote the nine pages and their generation hashes, then reproduced the same bytes. Read-only lint on the seed and targeted wiki returned the same four pre-existing `duplicate-id` errors (`000008877005`, `000009991004`, `000010443002`, `000010364004`). The seed had 711 info and the targeted copy had 720. Each had one warning and zero fixes. See `wiki-diff.json` and `targeted-lint-errors.json`.
- Exercised exact English and Chinese names and aliases (18 distinct spellings across nine cards), opt-in wiki history, history by ID, points, datasheet rejection, Codex listings/cards, and simulator eligibility. Both reviewed F17 homonyms still return both of their faction-qualified IDs. Ordinary Marneus Calgar still returns the existing 200-point historical archive. See `entry-points.json`.

## Tests

```powershell
$Py = 'D:/Project/py/RAG/.venv/Scripts/python.exe'
& $Py -B -m pytest -q -rs tests/test_f4_custodes_history.py tests/test_f4_custodes_sources.py `
  tests/test_custodes_lifecycle.py tests/test_db_compile_update_stages.py `
  tests/test_db_compile_build_lifecycle.py tests/test_reviewed_aliases.py `
  tests/test_retired_alias_identity.py tests/test_agent_source_archive.py `
  tests/test_agent_tools.py tests/test_agent_loop.py tests/test_wiki_from_db.py `
  tests/test_historical_card_points.py
```

The focused run passed 235 tests with 36 skips for missing local preparation fixtures and 12 warnings. Its exact command, XML and output are recorded in the scratch bundle.

A separate scratch regression bundle at `D:/Project/f-scratch/f4/asset-regression-20261207/` supplies read-only copies of the verified F3 database, candidate database (`f1de196c870b4a51464cfb31c021b7801140ec0f1f32464cb23e3dfd7776261a`), `data_refined/`, and the four September 30 retirement-preparation files matching `tests/fixtures/source_retirement_preparation.json`. Running `tests/test_retired_alias_identity.py` and `tests/test_community_alias_identity.py` against the copied F3 seed passed 69 tests with 0 skips and 0 failures (`f3-seed-assets.xml`). Running the focused 12-file list plus `tests/test_community_alias_identity.py` against the copied candidate database passed 285 tests with 0 skips and 0 failures (`candidate-focused-assets.xml`), exercising all 36 previously skipped cases across active, original, and cleaned states. Running `tests/test_db_compile_entity_resolver.py` on the same candidate copy passed 34 tests with 0 skips (`candidate-entity-resolver.xml`). Live source and database hashes matched before and after the runs. A repository-wide test run was not started concurrently with the active laptop full-suite worker. The earlier interrupted run at 83% in `broad.log` remains incomplete.

## December 9 review fixes

Current wiki lookup checks page frontmatter on demand. Exact ID lookup scans indexed headers and opens the verified page body. Text search ranks index entries before checking lifecycle and keeps up to ten eligible results in rank order. Both paths read the current file and policy on each call. The tests cover a stale index, page flags, inherited retirement, a Boarding Actions container, and ambiguous titles.

`get_entity` verifies an exact historical unit resolution against its canonical database row and checks competing identities before using the existing archive path. Explicit history returns the card for the verified ID. The three reviewed spellings return `historical_only` by default and the agent loop retains that response. The real-copy check exercised all nine archived IDs against a stale navigation index, both F17 homonyms, and the existing Calgar archive.

The same 4,938-entry wiki copy was used with the F4 candidate and its control. Each cell gives the median of three calls in seconds, with full-page reads and parses in parentheses.

| Lookup | Reviewed head, control | Reviewed head, candidate | Fix, control | Fix, candidate |
| --- | ---: | ---: | ---: | ---: |
| `get_entity('000002518')` | 1.068 (4,938 / 1) | 5.464 (9,867 / 4,939) | 1.344 (1 / 1) | 1.245 (1 / 1) |
| `search_wiki('Blade Champion')` | 0.961 (4,938 / 1) | 6.106 (9,867 / 4,939) | 1.258 (1 / 1) | 1.285 (1 / 1) |

Both measured inputs reached Blade Champion `000002518` by canonical ID. Each patched call opened 4,938 headers and one full page. Summary-only search on the 1,034-entry test index opened eight candidate headers with zero full-page reads or parses. Wall-clock figures include file I/O and are observational. The tests assert the operation counts.

Evidence is in `D:/Project/f-scratch/f4/review-fixes-20261209/`. On reviewed code `acbff14c5`, test tree `191ec184e1fa8b42e1e32e0069219829e0954394` reproduced all eight failures (`verified-red.xml`). The fixed focused run passed 15 tests (`green-final.xml`). The asset-backed source archive at `5241102ab15a8fac332b637ef70a958b48dc56ca`, tree `34c33e74b3853d44670485594f519a40bcf43316`, passed 69 tests on the F3 seed and 452 on the F4 candidate, with zero failures, errors or skips in either run. `verification-receipt.json` records the exact commands, JUnit counts and input digests. `before-real-wiki.json`, `after-real-wiki.json` and `verified-entry-points.json` record the real-copy checks. Full native `pytest tests/` remains a separate acceptance gate on the laptop.

## Retained checkpoint

The original rehearsal is preserved at `D:/Project/f-scratch/f4/sliceB-20261204T035457Z/`. Its `receipt.json`, `row-diff.json`, `build-history-checkpoint.py`, lint logs and 43-pass `focused-final.xml` cover the earlier run. The nine stored decisions are byte-for-byte identical in the two row-diff documents.

## Before release

- Ruling 4 requires official numbers. MFM supplies prices for all 11 missing cards. The retained GW Custodian Guard Sodality preview supplies a selected official profile, and the other ten numerical profiles remain mirror-only. Full current official Codex, app, Imperial Armour and Legends bodies and Boarding Actions remain source gaps.
- Apply 2b with the successor cards in the same promotion candidate, not with dangling targets: Custodian Guard must show both Sodalities; Prosecutors, Vigilators and Witchseekers each map to their approved new ID. The current alias lookup needs to preserve both same-faction candidates for the split.
- Record the Gyrfalcon model-name correction and mirror error at `Datasheets_models.csv:1641` when importing that card. The future matched-play Codex import uses Codex and official errata precedence and labels mirror rule bodies `社区镜像，非 GW 官方`. The detachment, rule, stratagem and enhancement imports, reused-ID policy, Chinese coverage, DSL, wiki completion, benchmarks and promotion remain open.
- Both F5.4 Printed Product Update corrections are verified at page 1 of the official English and Chinese PDFs and remain pending in F4. Auric Champions’ **Superior Creation** (mirror ID `000008930003`, MFM 30 points) requires the three-wound, once-per-battle-per-army amendment. The restored DB contains only the separate Lions of the Emperor entry `000009987002` at 25 points. The Shield-Captain on Dawneagle Jetbike, `000001449`, still has no stored Leader ability and has an empty Leader footer. Its verified amendment lists **Vertus Praetors** and **Gyrfalcon Jetbike Sodality**. See [F5.5 copied rehearsal](2026-12-07-f55-copied-rehearsal.md) and `f5-errata-carriers.json` in the scratch bundle.
