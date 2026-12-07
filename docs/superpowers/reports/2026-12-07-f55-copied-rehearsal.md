# F5.5 copied rehearsal — 2026-12-07

**Fix A (#105) and Fix B (#111) were already merged.** This run retested them against main `b91c6aac2` and rehearsed the explicitly selected, unpublished F5 overlays and DSL inputs from `bf61eaf8f`. This is evidence only: it does not land the overlay branch, change a default manifest, promote runtime assets, or certify current full-Codex parity.

## Guarded database rehearsal

The F3 baseline was `d676a56611e195e1b7075000e3b38ea3781fe136414c8d1a92057b0f3cda662b`; the scratch candidate was `91fb1aee16529b481f77f154ba742bae89ebec207b9f794dce06a4ed5aee5a39`. The selected envelope SHA-256 was `e603f3f706c520e5d46ede24720a6230e12765acfa8ad882b3d84ea30072e405`. Fifteen retained source PDFs matched their previous SHA-256 and page counts; no fresh catalogue fetch or literal PDF audit was performed.

| Guard state before restore | Rows | Cells |
| --- | ---: | ---: |
| A — exact prior | 306 | 418 |
| B — already at target | 1 | 1 |
| C — neither prior nor target | 0 | 0 |

All 307 rows reached their expected targets; SQLite integrity passed. A deliberately wrong last October prior aborted `stage_source_reconcile` and left the copy byte-identical. A second negative control changed the actual last row to state C while preserving the manifest: it aborted at the same stage and preserved both the drifted copy's bytes and an earlier A row. Source replay reported 698 already-current transitions, zero applied and zero inserted, with no byte change. A full second authority restore preserved every logical row; it was not byte-identical.

The MFM comparison covered 3,627 ledger rows with zero point differences. No units were added or deleted. The DSL stage applied 25 updates, found 2,876 current, and reported zero fingerprint mismatches or skips.

### Final changed cells by table

Counts below compare the candidate to the starting F3 DB. An inserted-row count includes every stored column in the row, including nulls. The 13 alias inserts also appear in an otherwise identical no-F5 restore (the already-merged F6 alias changes); they are not caused by the optional F5 overlay. The other final row differences match the preceding rehearsal on `bf61eaf8f`.

| Table | Updated / inserted rows | Changed columns (cells) |
| --- | ---: | --- |
| `abilities` | 36 / 0 | `text_zh` 36, `effect_dsl_json` 6, `dsl_status` 3 |
| `aliases` | 0 / 13 | `alias`, `canonical_id`, `lang`, `source`: 13 inserts each (F6) |
| `datasheets` | 7 / 0 | `leader_footer` 6, `transport` 1 |
| `detachments` | 6 / 0 | `rule_text` 6 |
| `enhancements` | 7 / 0 | `description` 7, `effect_dsl_json` 7 |
| `models` | 69 / 0 | `t` 60, `oc` 6, `m` 2, `w` 2 |
| `official_profile_revisions` | 0 / 166 | `unit_id`, `section`, `source_date`: 166 inserts each; table added |
| `official_rule_revisions` | 0 / 34 | `unit_id`, `source_date`: 34 inserts each |
| `official_weapon_pairing_references` | 0 / 157 | `weapon_id`, `prior_json`, `current_json`, `zh_capture_sha256`: 157 inserts each; table added |
| `stratagems` | 15 / 0 | `effect_dsl_json` 12, `text_zh` 12, `cp_cost` 3, `name_en` 1, `phase` 1 |
| `units` | 10 / 0 | `keywords_json` 10 |
| `weapons` | 157 / 0 | `s` 151, `ap` 109, `bs_ws` 4, `name_zh` 3, `a` 1, `keywords_json` 1 |

No rows were deleted. Of the 157 pairing references, 152 are bound to an exact Chinese capture and five have no binding. Three `name_zh` values become null and use the English names: `000002750_w1`, `000004088_w5`, and `000004089_w1`. Bolt pistol and Laspistol (`000004190_w2`, `_w3`) keep their respective Chinese names, not each other's.

## Wiki and tests

Ran `from_db`, `entities`, `crosslinks`, `build`, `keywords`, and read-only `lint` on separate F3 control and F5 candidate wiki copies. Both lint runs reported **0 errors / 1 warning / 724 info / 0 fixes**. The F5-only comparison changed **187 Markdown and 2 JSON files**, with no paths added or removed. `RAPTUROUS AGONY` keeps the published `thieves-of-pain.md` path and does not have a duplicate canonical page. Direct comparison to the pre-generation tree also includes routine regeneration: 1,852 existing Markdown and two JSON files changed, and two Markdown paths were added to both copies (the drift report and the pre-existing Dreadherder preview from the DB). Do not attribute that broader diff to F5.

The 4,978 tracked seed files were byte-identical to their installed equivalents. All 4,984 installed wiki files and the live database were unchanged after the run.

| Test scope | Passed | Failed | Errors | Skipped |
| --- | ---: | ---: | ---: | ---: |
| Fix B regression file on main | 16 | 0 | 0 | 0 |
| F5-related run with the F3 copy and initially incomplete localization fixtures | 447 | 0 | 29 | 0 |
| Chinese weapon suite with the exact pinned sources and the F3 copy | 44 | 2 | 0 | 0 |
| Chinese weapon suite with the exact pinned sources and frozen release DB | 46 | 0 | 0 | 0 |
| Current F3 reviewed projection tests | 13 | 0 | 0 | 0 |
| Complete F5-related rerun with the frozen release DB and pinned sources | 476 | 0 | 0 | 0 |
| Reviewed overlay tests and real-corpus DSL check on candidate copy | 6 | 0 | 0 | 0 |
| Negative control: Fix B regression file on the parent of the merge | 1 | 15 | 0 | 0 |
| Negative control: fallback-detachment lint test before its specific fix | 0 | 1 | 0 | 0 |

The 29 initial errors all stopped at the localization fixture's missing-evidence check. The isolated retry supplied the exact three pinned source files. The two remaining failures were `test_pending_name_recoveries_keep_accepted_sources_and_unchanged_names[000000019]` and `[000000044]`: the historical fixture expects null names, but the F3 baseline already carries the approved Burna Boyz and Lootas names from `b6434d55d`. Both rows are identical on the input, no-F5 control, and F5 candidate. The historical test passes on its release-era input; the test was not weakened or skipped. The full repository suite was not rerun.

## Source follow-up, not fixed here

- Both October Imperial Agents PDFs remove the Aquila Kill Team pages, but the promoted MFM still lists the unit. The candidate leaves its complete stored row unchanged; decide its lifecycle before promoting.
- The 17 prepared Custodes rows refer to the superseded Faction Pack. F4 owns the current Codex and Printed Product Update: bind Auric Champions' Superior Creation and the Dawneagle Shield-Captain's Leader entry to their actual carriers. Do not patch the same-named Lions of the Emperor enhancement by inference.
- Five prepared changes target existing Legends history and were withheld. The newer Terrax cover drops the FRAME notice but the retained Legends datasheet did not print FRAME; no membership change was made. The contradictory Chinese Desperate for Redemption timing remains a source issue; the rehearsal uses the unambiguous English wording. The three unbound weapon-name fallbacks need independently verified Chinese evidence before restoring those names.
- Before promotion, pin the optional envelope for future restores and review the backup/installation steps separately. No FAISS refresh, app/browser check, scheduler change, or runtime promotion was attempted.

**Proposed F5 plan-row status (plan unchanged):** F5.1–F5.4 complete within the reviewed scope. Fix A (#105) and Fix B (#111) merged. F5.5 copied rehearsal: 307 guarded rows / 419 cells, no drift, rollback and replay verified. Optional overlays and production promotion remain pending; resolve Aquila lifecycle and keep Custodes current-Codex work in F4.
