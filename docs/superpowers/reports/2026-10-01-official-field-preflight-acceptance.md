# Official field preflight acceptance

## F5.3 consolidated overlay ledger

All **13 September 30 overlays** have finite preparation evidence. **Two are
integrated, 11 are prepared, and none are unstarted.** Integrated here means
that the Daemons/Necrons preparation report is incorporated in `main`
(`6552314b5`, `b30ad297d`). Production promotion remains open. F5.1
(`feat/f5-sororitas-dg-reconcile`, tip `06fc304a6`) is on `main` through PR #86
(`4e9bfa377`). F5.2 is on `main` through PR #90 (`b4de4dce8`). Both deltas are
tracked test fixtures. The active `db_compile/source_reconcile_patches.json`
still contains the 390 September 14 patches.

Counts cover proposed canonical rows and changed cells, including historical
holds. The fixture SHA-256 is the raw digest of the named file. Paired fixtures
share a digest. Owned evidence paths are relative to
`db_sources/official-field-audit-owned/completion-20261001/` in the original
checkout. The World Eaters artifact is relative to the repository root.

| Overlay | Status | Rows / cells | Fixture SHA-256 | Evidence path | Deferred Chinese, DSL and storage findings | Promotion gates beyond the common checks below |
| --- | --- | ---: | --- | --- | --- | --- |
| World Eaters | Prepared | 24 / 38 | `7f396d8d58457813b6d1cbfaced56f48012ddcf46d8ea44f527252dcd1dec96d` | `db_sources/release-check-20260930/official-field-audit/host-we-chapter-review-3680440f3/iteration-01/world-eaters-provisional-revision.json` | Chinese Slaughter frequency, Warp Stalkers Charge clause and recipient mismatches. Relentless Rage DSL still encodes the old charge-dependent effect. | Approve the Murderous Charge ability key and guarded insertion. Review five changed text rows and 11 translation targets. |
| Grey Knights | Prepared | 44 / 64 | `f5fba6b448d4012ff4e2b7a41b0685589a4ef9bc9645493df71420e1a6f2049b` | `gk-ec-correction-01/corrected-gk-ec-provisional-revision.json` | Chinese storm-bolter recipient omissions and no Relic Razorback Legends counterpart. Techmarine is `not_modeled`. Chaplain Leader and aircraft Hover lack carriers. | Resolve or explicitly defer the printed Inceptor/Interceptor identity and missing carriers. Review the Techmarine fingerprint. |
| Emperor’s Children | Prepared | 28 / 40 | `f5fba6b448d4012ff4e2b7a41b0685589a4ef9bc9645493df71420e1a6f2049b` | `gk-ec-correction-01/corrected-gk-ec-provisional-revision.json` | Chinese cover date conflicts with the catalogue and some trigger and geometry clauses differ. Partial Frantic Focus DSL still grants S+1. The detachment container is null and the Kakophanist profile identity is unresolved. | Review or re-encode Frantic Focus for Sustained Hits 1 and Battleline models. Carry the independently approved Dark Apparitions correction through the rehearsal. |
| Adeptus Mechanicus | Prepared | 8 / 8 | `7443a2ebac36374cad5389c69177779d17371eeeb1aa632afd19bc4ff1f15689` | `batch-02-adm-am/adm-v3/provisional-revision.json` | Frozen Chinese was older and Tactica Obliqua differs in movement and geometry. Five text/DSL candidates. Doctrina, Support and Firing Deck carriers are missing. Terrax FRAME differs between cover and body. | Follow up Chant of Electrotraction, Guided Retreat and the Icon of War FAQ. Resolve or explicitly defer the Terrax conflict and missing carriers. |
| Astra Militarum | Prepared | 17 / 18 | `bb93a4adfe81149523f8a721c289c5f36d7511dcdf14e13b20e5d60fffbc8be2` | `batch-02-adm-am/am-provisional-revision.json` | Chinese Tanglefoot Grenades is −2 versus English −1 and the Sentinel Legends counterpart is absent. Six text/DSL candidates. Kasrkin deletion, Krieg options and missing core carriers need storage decisions. | Include the reviewed explicit Sentinel Powerlifter date anchor for the held FRAME reversal in the full rehearsal. |
| Adeptus Custodes | Prepared | 17 / 22 | `5e962509fafc3b7f2dfd0513c683661903afc05f2d38c6285973c6dd1235a180` | `batch-03-ac-csm/verified-01/ac-provisional-revision.json` | Both languages print S5 and S4 for Vertus Hurricane Bolters. Review 11 changed-unit snapshots and weapon fingerprints. No text/DSL changes are proposed. Valerian Deep Strike lacks a carrier. | Resolve Superior Creation’s detachment identity and the Dawneagle Jetbike Leader carrier with F3/F4. Resolve or explicitly defer the conflicting profiles and missing carrier. |
| Chaos Space Marines | Prepared | 82 / 118 | `17d972166cc6d69aaed9c0994b9bd82950d53db28a258cde59bd76f1434f5674` | `batch-03-ac-csm/verified-01/csm-provisional-revision.json` | Chinese Maelstrom W5 versus English W4, plus target and timing differences. Five changed bodies have `not_modeled` DSL and Chaos Rhino transport has no DSL carrier. Several exact names, core abilities and wargear options lack carriers. | Exercise exact empty model names for Kravek Morne, Red Corsairs Raiders and Reave-Captain in the full rehearsal. |
| Thousand Sons | Prepared | 37 / 43 | `b2ef769ff185469a61d0e1b501d5fe251eebacd7036a5e7922875b82ed87014a` | [Tracked pair fixture](../../../tests/data/ts_agents_field_delta.json) and `batch-04-ts-ia-complete/final-04/` | Fourteen weapon rows have no Chinese fingerprint match and changed text has no reviewed Chinese counterpart. Rhino Firing Deck and a Leader carrier are missing. Several titles and Bray Lord’s full body remain unresolved. | Re-encode Unwavering Phalanx `000010206007`, review other affected DSL provenance and obtain final independent semantic approval. Preserve Kairos’s earlier dated guard. |
| Imperial Agents | Prepared | 6 / 8 | `b2ef769ff185469a61d0e1b501d5fe251eebacd7036a5e7922875b82ed87014a` | [Tracked pair fixture](../../../tests/data/ts_agents_field_delta.json) and `batch-04-ts-ia-complete/final-04/` | Changed text has no reviewed Chinese counterpart. Ensnaring Trap has unmatched `not_modeled` provenance. Some Leader/core carriers and the exact Dead Shot title remain unresolved. | Carry forward the five page 8 citations, follow up Neural Shredder and Aquila Kill Team, and obtain final independent semantic approval. |
| Chaos Daemons | Integrated | 3 / 5 | `26a90b4926ecd766192257b228347159cd3e83ece8d0d8b65fce5506e8efda6b` | `batch-parallel-daemons-necrons/verified-02/pair-delta-provisional-revision.json` and [pair report](2026-10-04-daemons-necrons-field-preparation.md) | Chinese timing, obligation and recipients differ. Two bodies have changed fingerprints. Rapturous Agony retains an older damage-transfer DSL note. | Review the replaced stratagem’s encoding, provenance and Chinese wording. |
| Necrons | Integrated | 22 / 22 | `26a90b4926ecd766192257b228347159cd3e83ece8d0d8b65fce5506e8efda6b` | `batch-parallel-daemons-necrons/verified-02/pair-delta-provisional-revision.json` and [pair report](2026-10-04-daemons-necrons-field-preparation.md) | Chinese model/weapon qualifiers differ and two Legends cards have no counterpart. Thirteen bodies have changed fingerprints. Cryptek Support, Scythe Hover/Deep Strike and model-scoped Silent King keywords lack storage. | Review DSL/provenance and resolve or explicitly defer the five source/storage findings and leading-dependent bodies. |
| Adepta Sororitas | Prepared | 8 / 8 | `4eb766b84728cfff0b286a7b45177d558d6d144611fb27766210792b25ecc115` | [Tracked pair fixture](../../../tests/data/sororitas_deathguard_field_delta.json) and `batch-parallel-sororitas-deathguard/iteration-04/` | Chinese recipient, modal, FAQ and Legends gaps remain, and three community rows are absent. Blinding Radiance has an enforced fingerprint mismatch and Catechism has an empty `not_modeled` payload. Four Leader→Support carriers are missing and the Retributor reroll is held. | Follow up the `as-13` and `as-22` timing changes and resolve the Blinding Radiance DSL mismatch. |
| Death Guard | Prepared | 27 / 46 | `4eb766b84728cfff0b286a7b45177d558d6d144611fb27766210792b25ecc115` | [Tracked pair fixture](../../../tests/data/sororitas_deathguard_field_delta.json) and `batch-parallel-sororitas-deathguard/iteration-04/` | Chinese Worldblight/Mortarion wording differs and Legends counterparts are absent. Five CSM-labelled snapshots give no DG wording authority, and Icon Bearer has no community row. Worldblight has empty `not_modeled` DSL. Plagueburst Crawler has the exact carrier and its FAQ changes zero cells. | Review Worldblight DSL provenance, Chinese wording and exact changed weapon fingerprints. |
| **Total** | **2 integrated / 11 prepared / 0 not started** | **323 / 440** | | | | |

The totals count 323 unique canonical keys across these nine fixtures. The old
255-row prefix already includes 35 Thousand Sons/Agents numeric rows. Use the
full pair fixture in place of that slice when assembling the rehearsal. The
[chronology review](2026-10-04-rule-chronology-acceptance.md#complete-retained-proposal-and-copied-application)
covers the engine support for the Sentinel reversal and three blank-name CSM
model keys. The common promotion gates are F3 source triage, literal review of
current PDFs, and an all-13 copied A/B/C rehearsal on the current release
baseline with rollback, replay, and preservation checks before applying data,
Chinese, DSL and wiki changes. F4 also covers current Custodes Codex content.

### F5.4 read-only official downloads check

On **2026-11-30 UTC**, the project venv ran `python -m db_compile downloads
--check --manifest <temporary Sept 30 manifest>` with the configured FlClash
proxy and the CLI’s Python 3.11/Scrapling renderer. The temporary manifest
indexed the 38 records from the frozen
`db_sources/release-check-20260930/official/download-catalogue.json` by title.
The default local manifest dates to July 8. The check exited **0** with **2
added, 7 changed, 1 removed and 30 unchanged** English catalogue entries. A
separate read-only request to the official Chinese downloads search endpoint
compared the frozen `zh-catalogue-api-response.json` by stable record ID because
two entries share a slug. It returned **HTTP 200**, with **2 added, 7 changed
and 20 unchanged** Chinese records. Both catalogues agree on the following F5
changes.

- **Adepta Sororitas** has a replacement Faction Pack in both languages. [English](https://assets.warhammer-community.com/eng_14-10_wh40k_-faction_pack_adepta_sororitas-kby0nywexj-dg7kvr3iiy.pdf) · [Chinese](https://assets.warhammer-community.com/chi_14-10_wh40k_-faction_pack_adepta_sororitas-57xpheaehw-izv3dmqrnl.pdf)
- **Adeptus Mechanicus** has a replacement Faction Pack in both languages. [English](https://assets.warhammer-community.com/eng_14-10_wh40k_-faction_pack_adeptus-mechanicus-g0jwiuyz3x-f5itnst9j9.pdf) · [Chinese](https://assets.warhammer-community.com/chi_14-10_wh40k_-faction_pack_adeptus-mechanicus-n5txj8at0a-aogomrkitz.pdf)
- **Imperial Agents** has a replacement Faction Pack in both languages. [English](https://assets.warhammer-community.com/eng_14-10_wh40k_-faction_pack_imperial_agents-5bv5lemlti-phvkqckp17.pdf) · [Chinese](https://assets.warhammer-community.com/chi_14-10_wh40k_-faction_pack_imperial_agents-zjfsk8o0ef-eb9kincxyx.pdf)
- **Adeptus Custodes** has a new Printed Product Update in both languages. Its Faction Pack links are unchanged. [English](https://assets.warhammer-community.com/eng_14-10_wh40k_printed_product_updates_adeptus_custodes_updates-fmj4bdwwhh-0qshh8eauk.pdf) · [Chinese](https://assets.warhammer-community.com/chi_14-10_wh40k_printed_product_updates_adeptus_custodes_updates-1fv0izscjd-piibatycec.pdf)

The other nine F5 pack links are unchanged in both languages, including Death
Guard and Thousand Sons. The English check also lists the new Space Marines
Printed Product Update and removal of the separately titled Space Marines
Faction Pack, both outside the 13-overlay tally. These results identify changed
catalogue links. The December 1 verification below records the PDF text and
printed dates for the replacement packs and the undated Custodes update.

### F5.4 literal PDF verification

On **2026-12-01 UTC**, F5.4 compared the English and Chinese Sororitas v1.4,
Mechanicus v1.4 and Imperial Agents v1.3 packs against their frozen counterparts.
All three replacement packs print October 14, 2026 as the matched-play date.
Both Custodes Printed Product Updates are undated v1.0 PDFs. The catalogue lists
October 14 for all eight PDFs. Evidence is in
`D:/Project/f-scratch/f5/f54-20261201/` (`REPORT.md`, `sources.json`,
`decisions.json`, `source-decisions.json`, `uncovered-changes.json`,
`custodes-update.json` and `SHA256SUMS`).

- **Host-checked.** All 102/102 artifact checksums matched. All 22 guarded rows
  (24 cells) had their current quotes on the cited pages. Sororitas contributed
  8 rows, Mechanicus 8 and Agents 6. Verdicts were 17 `UNCHANGED` and 5 `MOVED`,
  all five from Agents page 10 to page 8 in both languages. Sororitas `as-25`
  and `as-26` have English evidence only. The host checked fixture hashes and
  exact prior values against active DB SHA-256
  `ee24511401ce92bf6feebafb03de172a02a1b210ec38ea12e8332cd66ac0646d`
  and confirmed the consolidated total of 323 rows / 440 cells. The host also
  checked the rendered Chant of Electrotraction cover strikethrough, the two
  timings printed in one sentence on Chinese `as-13` page 13, and the text of
  both Custodes updates.
- **Second worker recheck.** A separate Codex worker rehashed the 14 PDFs (eight
  current, six frozen), extracted the text again, checked the saved receipts and
  catalogue records and repeated the database lookups. Its output is in
  `D:/Project/f-scratch/f5/f54-recheck-20261201/` (`REPORT.md`, `comparison.json`
  and the sealed `phase1.json`). It reports agreement on all 22 guarded rows, 99
  source decisions, 5 uncovered changes and 2 Custodes entries. The host
  confirmed the seal hash and the two cover diffs, read the report, the sealed
  change list and the control script, and sampled the comparison rows.
- **Limits of the recheck.** The tally follows one correction made after the first
  worker's results were open: the sealed ledger named the wrong ability for
  `as-22`, which is Solemn Procession on page 14 in both languages. That the
  ledger was sealed blind rests on the worker's own record. `adm-46` appears in
  its raw page diff but not in its 20 listed changes. The raster, vector and
  red-mark inventories and that ledger come from an earlier run that crashed and
  were not regenerated.
- **Negative controls.** Three English cases on frozen and current packs alter
  extracted page text, not the PDFs. They reuse the first worker's text matcher
  and bypass a guard in the recheck's own wrapper. They show that the matcher
  rejects altered quotes. They do not test the entry point of the first worker's
  `verify_decisions.py` or any Chinese text.
- **Wider source decisions.** Of 99 decisions, 74 were `UNCHANGED`, 20 `MOVED`,
  4 `CHANGED` and 1 `MISSING`. `as-13` moves Desperate for Redemption from
  battle-round to own Command-phase timing in English. The Chinese page prints
  both starting timings in the new entry and retains the earlier entry.
  `as-22` changes Solemn Procession to the start of your turn. `adm-32` and
  `adm-33` change only the Chinese inch glyphs. The Terrax FRAME cover notice
  (`adm-46`) is missing and the English datasheet still lacks FRAME. The current
  Sororitas English cover also drops its FRAME notice for Battle Sanctum and
  Repressor. Their datasheets still print Frame, so `as-25` and `as-26` now rest
  on the body text alone. None of the three packs has a Chinese Legends section
  in either snapshot, by the second worker's finding.
- **Follow-up before F5.5.** Four changes fall outside the 99 prepared scopes.
  Chant of Electrotraction broadens eligibility to ELECTRO-PRIESTS. Guided
  Retreat now triggers on selection for Fall Back and lets HALO OVERRIDE re-roll
  hazard rolls in place of Desperate Escape tests. The Icon of War FAQ says to
  select the unit when choosing the ability. Neural Shredder loses PRECISION
  and gains BLAST 2. Both Agents packs remove Aquila Kill Team's frozen pages
  6–7. The unit remains stored as `000004174`. Both Custodes update entries
  need F3/F4 follow-up. For Auric Champions, Superior Creation returns an
  Adeptus Custodes Infantry model on 2+ with 3 wounds at the end of the phase
  it was destroyed, once per battle per army. The other entry adds Leader to the
  Shield-Captain on Dawneagle Jetbike (`000001449`), which has no exact owned
  Leader ability row. The worker found no Superior Creation row under Auric
  Champions. The host identified the sole stored row, `enhancements` `000009987002`,
  under Lions of the Emperor, where the frozen Sept 30 English Faction Pack
  prints it on page 5. Do not apply the Auric Champions update to that row by
  name match. F3/F4 still needs to verify whether the current Codex lists the
  enhancement in both detachments or moved it.

The other ten overlays were checked for catalogue link continuity only. Their
current PDF bytes, browser rendering, full Codex and app parity, DSL and
translation promotion, and the guarded F5.5 rehearsal were outside this run.
The verification was read-only. Production promotion remains open.

## October 4 historical checkpoint

This is a **partial preparation checkpoint** for independent review. **Seven of thirteen finite overlay ledgers remain complete; six remain incomplete.** The next-pair numeric sub-slice adds **35 exact proposed rows / 43 cells**, bringing cumulative proposals to **255 rows / 351 cells**, with the required corrected Dark Apparitions body retained. Four earlier rows remain held from actual c7 controls: Sentinel repeated-state chronology and three CSM empty stored model-name keys. The eligible cumulative copy passes at **251 rows / 347 cells**, including byte-stable replay, late-prior rollback, complete original-cell preservation and isolated critical-stage abort controls. The full 255-proposal payload does **not** pass c7 and is not promotion-ready. This is neither complete thirteen-overlay acceptance nor production promotion, deployment or full faction/Codex certification. The semantic baseline remains preserved **3fd**; the independently protected live database remains **AFB**. Earlier counts and hashes below are historical.

Thousand Sons and Imperial Agents now have exact numeric decisions for **four of their 60 bound source records**, with actual English/Chinese page 10 support, unchanged recipient identity guards and downstream snapshots for **16 units / 24 weapons**. Their **56 other body/keyword/FAQ records** still require canonical and Chinese/DSL decisions. The whole pair is not counted as complete. Current evidence is at `D:/Project/py/RAG/db_sources/official-field-audit-owned/completion-20261001/batch-04-ts-ia-numeric-guards/`. The preceding source-audit artifacts remain immutable and reusable.

The worktree is `C:/Users/Administrator/.codex/worktrees/release-official-revisions/RAG`, branch `codex/release-official-field-audit`, starting at exact main `a9304f41f3686959a726f5e9e80513507a6293a6`. The orchestrator notes were read first and were empty beyond their header. They were not edited. No application, requirements, security, coverage, gold, active manifest, production asset, other worktree or service was changed. No staging, commit, push, merge, network acquisition, environment install or model/provider call was performed.

## Evidence and input integrity

All evidence and helpers are under this ignored directory:

`C:/Users/Administrator/.codex/worktrees/release-official-revisions/RAG/db_sources/official-field-audit/iteration-01/`

The completed root catalogue/download/freshness audits were reused. The staged **16 English PDFs, 205,836,912 bytes and 730 pages** were rebound to their recorded URL/raw SHA-256/byte/page declarations, including all thirteen previous English PDF bindings. This was local input integrity verification only. All thirteen staged Chinese PDF hashes, sizes and page counts were also rebound; the eight matching metadata classes, two printed-date conflicts, three older sources and three absent chapter counterparts remain distinct.

`sources.json` binds every English source to its saved recommendation and page extraction. `literal-source-scope-inventory.json` binds all **13 overlay amendment sets / 30 rules-update pages** and preserves full old/new raw-page differences, including changes outside those sections. Raw text extraction and a changed-page count do not establish field correctness. Representative English and Chinese World Eaters page 7 were rendered and inspected; English text was independently read directly from the PDF before producing field proposals.

The copied canonical snapshot, `canonical-before.sqlite`, has the exact production bytes. SQLite source reads used `mode=ro`; writes occurred only to our rehearsal and negative-control copies.

| Protected input | SHA-256 | Bytes / scope |
| --- | --- | --- |
| Main `D:/Project/py/RAG/db/wh40k.sqlite`, before and after | `3fd7d812807517dae290dc1eb7477537b7e1a490493b3352dcc49ab6885e1e49` | 16,388,096 bytes; all 18 original tables inventoried |
| Our untouched canonical snapshot | `3fd7d812807517dae290dc1eb7477537b7e1a490493b3352dcc49ab6885e1e49` | Exact byte copy |
| September 14 `source_reconcile_patches.json`, before and after | `29b0838504b1e5e1486646f6dcb4466c46d2c68513bcd06e963e4ed174ae34f7` | All 390 prior transitions retained |

`input-preservation.json` records exact digests for the reused promotion recommendation, verified English manifest, download comparison, balance context, Chinese comparison/freshness report and the local c7 reconciliation implementation. It also records row counts, columns and stable content hashes for every snapshot table. `evidence-manifest.json` binds the preparation artifacts and helpers; diagnostic finalizer logs are separately preserved.

## World Eaters literal findings

The reviewed source is [Faction Pack: World Eaters v1.3](https://assets.warhammer-community.com/eng_30-09_wh40k_faction_pack_world_eaters-rxxj1fzeoh-kfx1cectxb.pdf), raw SHA-256 `93e29f1b166d2a06fafa37a543890e56ae59c712b73b5a1e26f0a1c1ecf6a8e9`. Its page 1 explicitly states legal for matched play from **30 September 2026**. Proposed changes cite one-based page 7, version 1.3 and source date `2026-09-30`; unchanged/source-only findings also cite page 8 where applicable. The previous/current raw-text changes occur on pages 1, 7 and 8; the remaining body pages have identical extracted text, without claiming their rendering or full rules were separately certified.

`world-eaters-amendment-ledger.json` accounts for **30 literal amendment groups plus 3 FAQs**:

| Finding | Groups |
| --- | ---: |
| Exact proposed changes | 10 |
| Unchanged scoped rule bodies | 13 |
| Unchanged bodies with unresolved printed identity labels | 3 |
| Unchanged scoped model/weapon/keyword fields | 3 |
| Source-only new ability lacking an approved canonical key | 1 |
| FAQs without an inferred scalar transition | 3 |

The ten changed groups expand to **24 exact row transitions / 38 field changes**. Every target is restricted to the exact canonical `WE` faction, unit/model or weapon identity. These are provisional proposals under ignored evidence, not a tracked active manifest.

| Exact canonical target | Proposed scalar transition | Citation |
| --- | --- | --- |
| `models(unit_id=000002629, name=Chaos Terminators)` | `t: "5" → "6"` | English p7 |
| `models(unit_id=000002622, name=Khârn The Betrayer)` | `t: "4" → "5"` | English p7 |
| `models(unit_id=000002627, name=Khorne Berzerkers)` | `t: "4" → "5"`; **M8 unchanged** | English p7 |
| `models(unit_id=000002626, name=Master of Executions)` | `t: "4" → "5"` | English p7 |
| Bolt pistols `000002627_w1`, `000002623_w1`, `000002626_w1` | Each `s: "4" → "5"`, `ap: "0" → "-1"` | English p7 |
| Berzerkers Chainblade `000002627_w4` | `s: "4" → "5"` | English p7 |
| Combi-bolters `000002634_w1`, `000002637_w1`, `000002636_w1`, `000002640_w1`, `000002629_w1`, `000002632_w1` | Each `s: "4" → "5"`, `ap: "0" → "-1"` | English p7 |
| Combi-weapons `000002634_w2`, `000002637_w2`, `000002636_w2`, `000002640_w2`, `000002629_w2` | Each `s: "4" → "5"`, `ap: "0" → "-1"` | English p7 |
| Relentless Rage `detachments.id=000008430`, plus its materialized `abilities.id=det000008430` | Exact prior charge-dependent A+1/S+2 text → `Friendly WORLD EATERS units’ melee attacks have +1 A.` in both copies | English p7 |
| Butcher Lord `enhancements.id=000010074003` | Exact prior attachment-dependent description → `WORLD EATERS INFANTRY model only. The bearer has the Infiltrators ability.` | English p7 |
| Disciple of Khorne `enhancements.id=000010078004` | Exact prior attachment/leading-dependent description → the literal Deep Strike and faction-keyword replacement paragraph | English p7 |
| Angron `abilities.id=000002621_a6` | Exact prior modifier-ignoring aura → the literal melee hit-one/wound-one reroll paragraph within 6 inches | English p7 |

`world-eaters-provisional-revision.json` contains the complete exact `table/key/from/to/source` objects; text guards retain all original HTML/text bytes. Each citation has URL, raw SHA-256, one-based page, version and explicit source date. The envelope has `source_date`, `patches` and eleven exact `invalidate_translation_for` IDs. It does not claim full unit/source coverage, rewrite current source lists, infer source dates, introduce acceptable-from sets or change prices.

Heldrake already has M12/OC0 and lacks AIRCRAFT. Slaughterbound’s exact Lacerator and daemonic claw already has S10. All five named WE vehicle FRAME additions are present. The unchanged army-rule subsection, enhancement-independent stratagem bodies and unit abilities are accounted for individually in the ledger; no full faction agreement rate is inferred from those matches.

Two identity distinctions remain visible. The source calls the Chaos Terminator ability **Blood Fury**, while the exact owner’s matching canonical body is named **Bloody Fury**. The source’s **Possessed Slaughterbound** detachment heading differs from canonical **Possessed Slaughterband**, although the named Warp Stalkers, Rapid Manifestation and Brazen Fury bodies match. Neither spelling was silently adopted or used to replace a historical identity.

The new **Murderous Charge** ability is absent from the exact Berzerkers-owned ability rows. Its literal page 8 paragraph grants conditional melee S+1 after a charge. It requires an independently approved new ability key/scope and a guarded insertion; no canonical ID was invented. It must remain separate from the unconditional Chainblade S5 transition. The three FAQs are retained as cited source findings, with no guessed composition, equipment, leader or numerical rewrites.

## Chinese and DSL impacts

The [Chinese World Eaters v1.3 counterpart](https://assets.warhammer-community.com/chi_30-09_wh40k_faction_pack_world_eaters-y3l8quems7-apizzbd304.pdf), SHA-256 `ce823195a906703f36646d90f3538415526a4ca358e91393c7887dbb7aa27d9c`, prints the same September 30 legal date. Its actual body is not fully equivalent:

- English Summoned by Slaughter p7 allows **once per battle round**; Chinese p7 says `本计谋在每场战斗中不能被使用超过一次` — once per battle. Both actual pages were inspected.
- English Warp Stalkers p7 lists **Normal, Advance, Fall Back or Charge**; Chinese p7 lists `常规、突进或后撤移动`, omitting Charge, although its next qualification mentions charge moves.
- English combi-weapon tables name both **Chaos Predator Annihilator** and **Chaos Predator Destructor**. The Chinese table has the single different printed label `混沌维护者战车`; no one-to-two identity mapping was inferred.
- Icon of Khorne p8 differs in its bearer/unit qualification. The translation’s semantic equivalence is unproven; this is retained as a review caveat.

The Chinese numerical table supports the displayed T6/T5 and S5/AP−1 values, and the changed Relentless Rage/Butcher Lord/Disciple/Angron paragraphs have corresponding Chinese passages. This establishes only those observed passages. It does not certify the disputed frequencies, recipient identities, whole book or all grouped abilities/composition.

`world-eaters-chinese-dsl-impact.json` preserves the eleven changed units’ current Chinese detail rows and exact changed profile/weapon keys. Their grouped abilities and composition must be rechecked before later promotion, and weapon localization must be revalidated against changed numerical fingerprints. Names are not broadly cleared. A pre-existing WE Chaos Terminators Chinese row names `帝皇之子混沌终结者`; it is recorded as an identity caveat, not corrected or recertified by this task.

The five changed text rows include the materialized Relentless Rage ability. Its stored DSL still models charge-dependent A+1/S+2; the proposed new body is unconditional A+1. Exact current DSL bodies/statuses and invalidation candidates are saved. The c7 field whitelist does not clear/re-encode those DSL columns. The copied apply therefore demonstrates transaction guards only; later semantic promotion must explicitly handle these fingerprints and the missing conditional Murderous Charge ability. No production Chinese or DSL row was cleared or encoded.

## Copied rehearsal and preservation

The actual local `db_compile.source_reconcile` chain compiled the immutable September 14 revision plus the new provisional September 30 revision. First apply on our copy reported **24 applied / 390 already / 0 inserted / 414 total**. A second apply reported **0 applied / 414 already** and was byte-identical. A deliberately wrong prior value on the final Angron transition raised:

```text
Official patch prior-value mismatch: abilities/{'id': '000002621_a6'}
```

The negative copy remained byte-identical, demonstrating rollback of earlier writes in that transaction. `world-eaters-rehearsal-results.json` records the exact outcomes. `copied-cell-preservation.json` independently compares every original table: precisely the proposed **24 rows / 38 canonical cells** differ, with no identity insertion/deletion and every other column/row preserved. Eleven translation revision targets are declared. Their metadata produces ten new revision rows and one advanced prior row on the copy; cached Chinese bodies remain intact.

The c7 baseline metadata adoption also creates `official_unit_source_revisions` with **272 dated September 14 records**, each exactly matching the pre-existing `official_unit_sources` source list. This is a verified copied contract side effect, not 272 newly acquired/promoted sources. Existing source lists, all 3,893 MFM ledger rows, 348 MFM detachment rows, aliases and original canonical unit/name/price fields are preserved. Production and the original snapshot remain byte-identical.

Focused native verification: **18 source-reconciliation tests + 46 official revision-chain tests = 64 passed, zero skips**. XML and console results are saved in the evidence directory. No full application, browser, Docker, benchmark, hosted CI or release acceptance is claimed.

Failed diagnostics remain in `failed-attempts.md`, the numbered World Eaters attempt logs and finalizer attempt logs. Chinese line wraps split individual words, so presence checks remove whitespace only; no semantic equivalence is inferred from that normalization. The first finalizer incorrectly expected the new c7 history table to be empty. Inspection showed the 272 exact baseline source-history records, and the finalizer now verifies their date and byte-exact source lists explicitly.

## Next bounded iteration

Continue from the exact copied snapshot and `literal-source-scope-inventory.json`. Reconcile the remaining twelve full literal amendment sets with canonical fields, including all raw body-page differences outside the 30 rules-update pages; preserve unchanged and unresolved findings. The iteration-2 chapter ledger below closes the three Legends-only unit inventories and five withdrawn-book identity inventories for this bounded publication delta. Assess the remaining thirteen-overlay Chinese bodies per changed rule/profile, maintaining the eight matched-date/two conflict/three lag classes without substituting cover metadata for semantic review. Extend the provisional revision and copied positive/negative rehearsals, then update this report with the finite total ledger and final preservation hashes.

The missing full current Space Marines Codex, unavailable full-rule identities, historical names and source-only records remain honest gaps. MFM prices, global chapter keywords, Legends prose and titles cannot fill them. Catalogue/MFM research, source-coverage implementation and the other source-retirement work must not be repeated or mutated. Root retains independent semantic review, publication and all actual main promotion/integration/deployment decisions; GNHF owns scoped commits.

## Explicit stop-hook knowledge handoff

The subsequent explicit stop hook authorized local knowledge notes outside the preparation ownership scope. Duplicate checks found no existing official-field-preflight handoff. The existing GBK input/output record already covers that encoding diagnostic, so no duplicate was created.

Updated `D:/Project/devlog/wh40k-oracle/CHECKPOINT.md` and `ROADMAP.md` with the actual partial result, why the bilingual/DSL findings matter, 64-test/copied-preservation evidence and the remaining twelve overlay/chapter tasks. Added `C:/Users/Administrator/learn-notes/decisions/20261001-check-bilingual-bodies-before-matched-date-refresh.md` using the repository frontmatter/template, and `C:/Users/Administrator/error-notes/rag/20261001-error-24-copied-preflight-assumes-empty-source-history.md` with the exact failed assertion, reproduction, attempted verification and proven 272-record resolution. Both README indexes link their new entry exactly once.

Every existing checkpoint/roadmap/index byte remains an exact suffix after the new entry, and all three repositories' staged index hashes are unchanged. Evidence is in `iteration-01/knowledge-handoff/verification.json`, with pre-edit note copies. No current commit explanation was invented, because the preflight report is still uncommitted. No harness promotion, staging, commit or push was performed; root retains knowledge publication and independent semantic review. This handoff does not complete the broader field-audit objective.

## Iteration 2 — finite chapter publication and identity reconciliation

Iteration 2 read `.gnhf/runs/objective-complete-t-8f72f0/notes.md` first and left it untouched. Its individually verifiable scope is the **three limited Legends publications and five withdrawn chapter-book identity inventories**. The ignored evidence directory is:

`C:/Users/Administrator/.codex/worktrees/release-official-revisions/RAG/db_sources/official-field-audit/iteration-02/`

`chapter-publication-ledger.json` contains the literal front/reverse card text, exact unit/model/weapon/ability/datasheet/Chinese snapshots, old/new page bindings, historical container identities, source-bound canonical rows, negative identity controls and unresolved scope findings. `chapter-proposal-decision.json` records **zero new English body-field patches and zero new body-based Chinese/DSL invalidations** from this publication delta. The existing World Eaters provisional payload remains exact; no empty revision was passed through c7 or treated as additional rehearsal evidence.

### Current Legends source bindings and literal preservation

| Limited publication | Raw SHA-256 | Version / explicit cover date | Complete body inventory | Historical source pages |
| --- | --- | --- | --- | --- |
| [Blood Angels Legends](https://assets.warhammer-community.com/eng_30-09_wh40k_faction_pack_blood_angels-klcdcz9zip-wgf7iqk1vd.pdf) | `99de0e9915c80ca8a5d6ae92b139410c58be0277ea86dd70bfe791f5916e04fe` | 1.2 / 2026-09-30 | 10 cards, p2–21 | July 22 v1.1, p11–30 |
| [Dark Angels Legends](https://assets.warhammer-community.com/eng_30-09_wh40k_faction_pack_dark_angels-grkkeaxdr3-zkavqgpgvq.pdf) | `bc8bfe4283f4ab7d1dd9a999cf3a9ba0b1f541d980b5282a0bcb4ccc5619e3b4` | 1.3 / 2026-09-30 | 3 cards, p2–7 | August 26 v1.2, p12–17 |
| [Space Wolves Legends](https://assets.warhammer-community.com/eng_30-09_wh40k_faction_pack_space_wolves-zb02n7jqrg-4gggpsmndk.pdf) | `92fc19b10921780df34c18fde470e9dcba9bc232d5ac1890f2fc4eaae877c1cb` | 1.3 / 2026-09-30 | 18 cards, p2–37 | August 26 v1.2, p10–45 |

Each new cover explicitly says **“Non-Legends content removed (see the Warhammer 40,000 app for this faction’s rules support).”** The inventories account for every body page in both directions, with no missing/added card. All **62 body-page pairs have byte-identical extracted UTF-8 text**. This covers the displayed textual model/weapon profiles, ability bodies, equipment, composition, keywords, leader/transport clauses and supporting prose as a publication comparison. It does not establish that every existing canonical field already implements those older texts.

Representative actual PDF pages were inspected before scaling: Blood Angels p6, Dark Angels p4 and Space Wolves p22. An additional old/new rendered comparison inspected Blood Angels p11 versus historical p20. At a fixed MuPDF scale of 1, **61 pairs have identical rendered pixel samples**. The remaining pair differs by **16 pixels** within pixel bounds `(473,125)–(476,129)`, around the unchanged composition span `5-10 Death Company Marines with Jump Packs`. All 70 text spans match except that span’s right bounding-box edge (`476.5075378417969` versus `476.5068359375`, about 0.000702 points); its words/font/size/origin and embedded image information match. Both full pages were visually inspected. This retained rendering exception does not supply a textual amendment, and complete pixel equality is not claimed.

### Exact Legends canonical identities

Every printed title resolves to **one distinct existing canonical unit**, with case-only name matching, `faction_id=SM` and the exact chapter in `faction_keywords`. No fuzzy matching, singular/plural coercion, price identity, global chapter substitution or new canonical ID was used. All 31 front pages are listed; their reverse pages are the immediately following one-based pages of the same cited source.

| Chapter | Printed datasheet identity | Exact canonical unit ID | Front page |
| --- | --- | --- | ---: |
| Blood Angels | Brother Corbulo | `000000160` | 2 |
| Blood Angels | Captain Tycho | `000000152` | 4 |
| Blood Angels | Death Company Dreadnought with Magna-grapple | `000003835` | 6 |
| Blood Angels | Death Company Marines with Boltguns | `000003836` | 8 |
| Blood Angels | Death Company Marines with Boltguns and Jump Packs | `000003837` | 10 |
| Blood Angels | Furioso Dreadnought | `000000167` | 12 |
| Blood Angels | Gabriel Seth | `000000169` | 14 |
| Blood Angels | Librarian Dreadnought | `000000154` | 16 |
| Blood Angels | Tycho the Lost | `000000153` | 18 |
| Blood Angels | Sanguinary Priest with Jump Pack | `000002738` | 20 |
| Dark Angels | Ravenwing Talonmaster | `000001423` | 2 |
| Dark Angels | Deathwing Strikemaster | `000002468` | 4 |
| Dark Angels | Deathwing Command Squad | `000002302` | 6 |
| Space Wolves | Canis Wolfborn | `000000288` | 2 |
| Space Wolves | Cyberwolf | `000002805` | 4 |
| Space Wolves | Harald Deathwolf | `000000287` | 6 |
| Space Wolves | Hounds of Morkai | `000002806` | 8 |
| Space Wolves | Krom Dragongaze | `000000286` | 10 |
| Space Wolves | Logan Grimnar on Stormrider | `000000283` | 12 |
| Space Wolves | Long Fangs | `000000326` | 14 |
| Space Wolves | Lukas the Trickster | `000000304` | 16 |
| Space Wolves | Skyclaws | `000000324` | 18 |
| Space Wolves | Stormfang Gunship | `000000325` | 20 |
| Space Wolves | Stormwolf | `000000321` | 22 |
| Space Wolves | Wolf Guard | `000000315` | 24 |
| Space Wolves | Wolf Guard Battle Leader in Terminator Armour | `000000300` | 26 |
| Space Wolves | Wolf Guard Battle Leader on Thunderwolf | `000000301` | 28 |
| Space Wolves | Wolf Guard Pack Leader | `000002804` | 30 |
| Space Wolves | Wolf Guard Pack Leader in Terminator Armour | `000002803` | 32 |
| Space Wolves | Wolf Guard Pack Leader with Jump Pack | `000002802` | 34 |
| Space Wolves | Wolf Lord on Thunderwolf | `000000284` | 36 |

The six displayed `M/T/SV/W/LD/OC` fields were independently compared for all 31 canonical model rows: **186 examined / 184 literal matches / two pre-existing literal differences**. Stormfang Gunship p20 and Stormwolf p22 print OC `-`, while their canonical model rows store `"0"`. Their historical pages print the same dash. No dash-to-zero semantic equivalence was inferred, and no September scalar transition was proposed from those differences. Invulnerable saves, weapons and full rule bodies are retained in the literal/snapshot ledger, without extending the 186-field comparison count to fields that were not compared independently.

The Magna-grapple card remains `000003835`; it does not replace current Death Company Dreadnought `000000166`, whose T10/W12 profile differs from the Legends T9/W8 card. Canis’s p2 weapon label `Crushing teeth and claws` differs from the p3 equipment wording `crushing teeth and jaws`, with both already present in the historical source; neither wording was used to invent a weapon rename. The BA p8/p9 printed keyword typo `Death Compamy Marines with Boltguns` is also retained as source text, without changing its exact correctly named canonical unit. Wrong-chapter, truncated-variant and invented-title negative controls all return no accepted target.

### Five withdrawn books and finite historical impact inventories

The five saved old PDFs were rebound to the exact root catalogue audit hashes and sizes and read locally. Their actual covers identify them as Codex supplements; describing the catalogue withdrawal does not turn them into newly acquired complete Codices. All source URLs/raw hashes/one-based cited pages/version/explicit historical dates are preserved in the ledger.

| Withdrawn saved book | Historical raw SHA-256 | Version / printed legal date / pages | Canonical chapter-keyword impact candidates | Units with an exact existing URL/hash source binding | Candidates outside the new Legends cards |
| --- | --- | --- | ---: | ---: | ---: |
| Deathwatch | `698b7063a71e3f10301aab1498effcb88ad2be41f3f491e24737c2abc9f988ce` | 1.0 / 2026-06-20 / 28 | 11 | 1 | 11 |
| Dark Angels | `b33b79c207d910a8e6aec4abfa8042507154e7ff17cb88d8e9a77d4c02c78bb1` | 1.2 / 2026-08-26 / 17 | 19 | 4 | 16 |
| Blood Angels | `75aad2a44b40db3dbc6c0fa7786d1a7c76f878f34f15aa7e69b9b80d66caeed1` | 1.1 / 2026-07-22 / 30 | 26 | 2 | 16 |
| Space Wolves | `0d3424b0c258b3faa11b82b45eba709c11b3380e43bc1b24f3a66edc2bd8fc72` | 1.2 / 2026-08-26 / 45 | 41 | 0 | 23 |
| Black Templars | `9cba4d7699499c58e71062182a8eb0639f7caee7171a1e41cea9316b2c0550e2` | 1.1 / 2026-07-22 / 5 | 19 | 14 | 19 |

The keyword inventory has **116 distinct impact candidates**, of which **85 are outside these 31 Legends cards**. These are candidates for later source-scope review, not a claim that every candidate is printed in the withdrawn book or that all 85 lack another retained source. The separate exact-binding inventory finds **21 existing `official_unit_sources` rows** naming one of these five URL/hash pairs. All current source lists remain unchanged. Black Templars accounts for fourteen bindings across seven pairs of base/variant vehicle IDs; their source association does not authorize merging those identities.

The old PDFs contain **eleven explicitly inventoried non-Legends datasheets**: ten Deathwatch cards on p8,10,12,14,16,18,20,22,24,26 (Watch Master, Watch Captain Artemis, Deathwatch Veterans, Deathwatch Terminator Squad, Corvus Blackstar, Talonstrike, Fortis, Indomitor, Spectrus and Decimus Kill Teams) and Wolf Scouts on Space Wolves p7/p8. Each has an exact canonical candidate recorded, with current full-body support left unverified by this publication slice. Corvus’s rearranged extracted model header is accounted for explicitly; a contiguous `M/T` regex alone would have missed it.

All **18 printed historical detachment containers** are accounted for with source pages and exact scoped canonical candidates:

- Deathwatch: Black Spear Task Force.
- Dark Angels: Dark Age Arsenal, Darkflight Pursuit, Interrogation Conclave, Lion’s Blade Task Force, Wrath of the Rock.
- Blood Angels: Legacy of Grace, Encarmine Speartip, Wrath of the Doomed, Angelic Inheritors, Rage-cursed Onslaught.
- Space Wolves: Champions of Fenris, Legends of Saga and Song, Veterans of the Fang, Saga of the Great Wolf.
- Black Templars: Marshal’s Household, The Living Miracle, Wrathful Procession.

Ten printed container names have no exact `detachments.detachment_name` row under the scoped SM selector, although some have exact stratagem/enhancement rows; those row IDs and missing targets remain explicit in the ledger. Other containers have multiple canonical rule rows. No container ID was inferred from adjacency, a same-name rule, a title or an MFM price, and no current-body certification follows from a historical name match. The unchanged September 14 manifest still contains its original book-bound transitions: Deathwatch 1, Dark Angels 6, Blood Angels 4, Space Wolves 1 and Black Templars 15. These are preservation facts, not newly proposed removals.

BA/DA/SW have the three explicitly limited catalogue replacements. Deathwatch and Black Templars have no replacement in the reused observed catalogue. The missing new full Space Marines/chapter bodies remain gaps. Catalogue absence, Legends-only publication, a global chapter keyword and numerical MFM support do not establish unit deletion or a replacement rule identity. Later MAIN source-scope promotion must use the separately owned `source_coverage` contract; no duplicate filtering or implementation was introduced here.

### Limited Chinese/DSL impact and verification

The completed Chinese audit’s three **no-current-Chinese-counterpart** findings were rebound. The retained BA/DA/SW Chinese books remain their July 22 v1.1 historical supplements (10/11/9 pages), with hashes and covers rechecked. They do not supply the current English Legends-only bodies. The eight matched-date/two date-conflict/three lag classes for the thirteen other Chinese sources remain unchanged and still require amendment-level semantic review. No Chinese grouped ability/composition/weapon localization or DSL was recertified or cleared. Since this slice observes no new Legends textual rule/profile amendment, it introduces no new body-based invalidation; source-scope validity and existing older canonical mismatches remain separate review concerns.

Verification used the explicitly selected read-only Python 3.11 environment, without installations/provider calls. Both ignored helpers compile. The separate `verify_chapter_evidence.py` read the saved outputs, reopened the actual PDFs and read the copied SQLite in `mode=ro`: **62 page pairs / 31 canonical identities / 186 model-field records verified**, all **43 protected inputs** exact, and all **57 artifacts in the prior iteration-1 evidence manifest** preserved. Production and untouched snapshot remain SHA-256 `3fd7d812807517dae290dc1eb7477537b7e1a490493b3352dcc49ab6885e1e49`, 16,388,096 bytes; all eighteen original snapshot table counts/columns/content hashes match iteration 1. The September 14 390-transition manifest remains SHA-256 `29b0838504b1e5e1486646f6dcb4466c46d2c68513bcd06e963e4ed174ae34f7`.

Saved evidence includes `input-and-db-preservation.json`, `independent-output-verification.json`, `chapter-summary.json`, the proposal decision and the exact ledger. The failed pixel-equality assertion and incorrect `unit_zh_detail.unit_id` assumption remain in numbered logs; the latter was corrected to the actual `canonical_id` schema. No native application code changed, so iteration 1’s 64 focused tests and copied positive/negative c7 rehearsals remain the applicable unchanged contract evidence; no new application-suite pass is claimed.

Only this report and ignored preparation evidence were changed. No production asset, application implementation, other worktree, service or orchestrator note was mutated; no staging, commit, push, merge or background process was started. This local report records the new verified learnings within the authorized ownership scope; external knowledge repositories were not edited by iteration 2. GNHF retains scoped commit ownership and root retains independent semantic review/publication. The complete thirteen-overlay stop condition remains **unmet**, with twelve overlay ledgers still open.

## Iteration 2 explicit stop-hook knowledge handoff

The subsequent explicit stop hook authorized the external knowledge handoff. Duplicate searches covered 206 existing Markdown notes. The earlier World Eaters/bilingual decision and copied-history error remain intact; they do not already record this chapter publication slice. Existing PowerPoint renderer-variation evidence was read and linked as related guidance, with no new cross-project harness rule.

Prepended verified chapter-slice entries to `D:/Project/devlog/wh40k-oracle/CHECKPOINT.md` and `ROADMAP.md`, recording the actual inventories, zero new body proposals, checks and twelve remaining overlay ledgers. Added `C:/Users/Administrator/learn-notes/decisions/20261001-separate-publication-scope-from-body-deltas.md` using the existing frontmatter/category template. Added two distinct resolved-error records under `C:/Users/Administrator/error-notes/rag/`: `20261001-error-28-chapter-audit-assumes-pixel-identity.md` and `20261001-error-29-chinese-detail-selector-uses-wrong-key.md`. Each preserves its exact exception, environment, reproduction, attempted diagnosis and verified resolution. Both repository indexes contain their new links exactly once.

A pre-write equality guard detected another owner's concurrent benchmark checkpoint edit and stopped before writing any shared file. The latest checkpoint/roadmap/index versions were reread and retained in retry backups. Verification proves all four latest pre-edit files remain exact suffixes after our new entries and all three repositories' staged index hashes remain unchanged. Evidence and before/retry snapshots are in `iteration-02/knowledge-handoff/`, especially `verification.json` and `handoff-attempt-01.txt`. Note/index whitespace checks pass; Git only reports existing line-ending conversion advisories.

No manual staging, commit, push, harness promotion or production/service mutation occurred. The chapter report has no new commit yet, so no chapter commit explanation was invented. GNHF owns the scoped preparation commit and root retains intended knowledge publication and semantic review. This handoff does not change the incomplete thirteen-overlay stop condition.

## Completion batch 1 — Grey Knights and Emperor’s Children

This continuation starts from clean `3680440f3e7f433f435baac18a919777a8985cf9` on `codex/release-official-field-audit`. It read `.gnhf/runs/objective-finish-the-52c607/notes.md` first, found only the run header, and left it untouched. Its bounded scope is the complete **two-overlay literal amendment/FAQ ledgers and all old/current body-page differences**, their actual Chinese passages and exact stored Chinese/DSL impacts, plus the cumulative c7 copied rehearsal. Catalogue/MFM research, World Eaters semantics, the earlier 62 chapter Legends comparisons and five withdrawn-book inventories were reused without repetition. Both prior ignored evidence manifests and their bound artifacts were verified before use and remain exact; the report is the sole authorized tracked change.

Ignored evidence and preparation helpers are at:

`C:/Users/Administrator/.codex/worktrees/release-official-revisions/RAG/db_sources/official-field-audit/completion-20261001/`

Private database copies, rendered pages and test temporary files are at:

`D:/Project/py/RAG/db_sources/official-field-audit-owned/completion-20261001/batch-01/`

Only the required read-only full-stack Windows Transformers 5.10.4 environment's `Scripts/python.exe` was used. SQLite source/copy inspection uses `mode=ro`; reconciliation writes only these owned D copies. No production application/test source, database, index, wiki, PDFs, Chinese rows, DSL, active manifest, source-coverage declaration, gold, dependency, other worktree, environment installation, provider, network download or Docker service was changed. No background process was started and no manual commit/stage/push was performed. GNHF owns the scoped report commit; independent semantic review remains pending.

### Finite source and body reconciliation

| Overlay | Current source binding | Explicit English legal date | Amendment/FAQ decisions | Additional body-delta decisions | Proposed rows / cells |
| --- | --- | --- | ---: | ---: | ---: |
| [Grey Knights v1.2](https://assets.warhammer-community.com/eng_30-09_wh40k_faction_pack_grey_knights-jnrahwb1qf-ubjtmdlivm.pdf) | SHA-256 `590f56119f9618063a5543b1170895162a157089c88f35693ad7083eb8c305e2`; update pp9–10 | 2026-09-30 | 21 amendments + 1 FAQ | 1, Relic Razorback FRAME | 44 / 64 |
| [Emperor’s Children v1.3](https://assets.warhammer-community.com/eng_30-09_wh40k_faction_pack_emperors_children-xp2mhzppxs-1cvykicdxu.pdf) | SHA-256 `18a192a36c22468368d957aac3eb230a40c8f7bbfaefa46372d8918422b0b49a`; update pp9–10 | 2026-09-30 | 26 amendments + 3 FAQs | 1, Frantic Focus | 28 / 40 |
| **This batch** | Literal decisions retain full cited text and exact canonical identities | | **51** | **2** | **72 / 104** |

The Grey Knights comparison accounts for all **19 old and 20 current pages**. Current Legends pp11–20 explicitly align with old pp10–19 because the updates gain a page. Eight of those ten body-page pairs have byte-identical extracted text. The exact Relic Razorback front/reverse keyword lists (current pp13–14, old pp12–13) add **Frame** only. Body pp2–8 are byte-identical; the cover publication/content changes are retained separately. Relic Razorback’s other fields and its old S4/AP0 storm bolter are not changed by the active-unit table. The source’s limited Legends scope is preserved.

Emperor’s Children accounts for all **ten old/current pages**. Body pp2 and 4–8 have byte-identical extracted text. Body p3 changes Frantic Focus from **the unit’s attacks S+1** to **that unit’s BATTLELINE models’ attacks [SUSTAINED HITS 1]** after the specified advance/fall-back selection, until the end of the turn. Both the exact existing detachment-rule row `fp11e-ec-host-det` and its materialized ability `detfp11e-ec-host-det` receive that literal provisional change. Their existing HOST exclusion remains exact. The canonical detachment container name/id are null; neither is populated from the page title or adjacency. The same published change on the cover is corroborating evidence, not a second patch.

`batch-01-body-page-ledger.json` retains every aligned old/current body text, bindings and diffs, with update-page accounting. The prior same-number raw-page differences remain exact in iteration 1; page shifts are not classified as new card bodies. Unchanged publication text does not certify all canonical body fields or full Codex freshness.

`batch-01-gk-amendment-ledger.json` and `batch-01-ec-amendment-ledger.json` contain **53 complete decisions**, including per-recipient changed, unchanged, missing-carrier and unresolved-identity outcomes. `batch-01-provisional-revision.json` supplies exact guarded `from/to` objects for the 72 demonstrated transitions only. Every transition has full source URL, raw SHA-256, one-based page, version and explicit English legal/source date; cover text and old bindings remain in `batch-01-bilingual-pages.json`.

Material English changes include the unambiguous T6/T5/T9 and W3 recipients and named weapon S5/AP−1/S5 profiles; Grey Knights aircraft OC `0 → -`, Stormraven’s stale **Aircraft** removal, Relic Razorback FRAME, Techmarine’s stale **0CP → -1 CP** intervention paragraph, Emperor’s Children Fulgrim MOBILE, Dark Apparitions and Vengeful Surge trigger/recipient. **Correction after independent review:** Dark Apparitions must change both effect-section 9-inch occurrences to 8, including the parenthetical Deep Strike baseline and the friendly wholly-within condition, while preserving the enemy setup distance of 6 inches. The original batch-1 payload incorrectly retained the parenthetical at 9; its frozen evidence remains recoverable, and the explicit corrected version is below. Vengeful Surge changes from a selected-targets trigger to **after the enemy has shot at an unengaged friendly CHARACTER unit**, preserving the D6 move and Favoured Champions reroll qualification.

Four numerical recipient occurrences remain explicitly unresolved: Grey Knights prints **Inceptor Squad** in its T5 and storm-bolter tables, while canonical GK has **Interceptor Squad**; Emperor’s Children prints **Lord Kakophanist** in its T6 and close-combat tables, while canonical EC has **Lord Kakophonist**. Candidate snapshots are retained but no spelling correction, title mapping or candidate patch is adopted. Grey Knights’ separately exact *Interceptor Squad* close-combat entry is proposed only for that literal weapon entry, not for the unresolved T/storm-bolter entries. `Brother Captain` versus canonical `Brother-captain` is an explicitly documented punctuation distinction within the exact GK owner; no cross-faction or named-character substitution occurs.

The Chaplain **Leader** addition has no represented owned core-ability carrier or approved insertion/attachment key in this snapshot. Its literal source finding, owned ability rows and empty `leader_head` remain visible; no fake ID or guessed attachment list is inserted. Both aircraft lack a stored Hover carrier; that storage observation does not certify a whole core-ability list or authorize unrelated deletion. All four FAQs are cited source decisions without inferred scalar transitions. These finite source-only and scope gaps remain subject to independent review.

### Actual Chinese bodies and stored impact decisions

The Grey Knights [Chinese v1.2 source](https://assets.warhammer-community.com/chi_30-09_wh40k_faction_pack_grey_knights-mnmswxxp8p-op1kd9edga.pdf), SHA-256 `92d7dbc782689b5fe0c2f33630883e24c965a4c6826fef19b169dd7de007019d`, prints September 30. Its actual update pp7–8 contain the numerical and scoped rule passages. Its storm-bolter recipient table omits **Grand Master Voldus and ordinary Land Raider** relative to English, and its Chinese Interceptor label cannot resolve English’s Inceptor spelling. The Techmarine CP/phase clauses correspond, with exact `该模型所属单位` versus English `this unit` qualifications retained. The eight-page Chinese pack contains no counterpart for the ten English Legends body pages; Relic Razorback parity is explicitly absent.

The Emperor’s Children [Chinese v1.3 source](https://assets.warhammer-community.com/chi_30-09_wh40k_faction_pack_emperors_children-eqswuzvxgp-lpchw2r1mk.pdf), SHA-256 `7cd88d9802db3051639cbfd7ce840e196ea04c875311c87314f66dc9cb20ede0`, still prints **August 26** despite its September 30 catalogue/URL. The actual p3 Frantic Focus passage correctly includes `那个单位中的战线模型` and `[连击1]`, with the advance/fall-back trigger and end-of-turn duration. The actual p9 Vengeful Surge body includes the after-shot/unengaged CHARACTER qualification, although its heading still says “effect section.” These observed bodies do not resolve the printed-date conflict or certify the rest of the book.

Additional Chinese caveats are retained literally: its close-combat table prints `极乐领主` twice rather than naming a distinct Kakophanist recipient; **On to the Next** omits English **wholly** in the 6-inch geometry; **Refusal to be Outdone** omits **declares a charge** from WHEN; and **Armour of Abhorrence** phrases the event as selecting the target unit rather than each attack targeting your unit. No grouped translation is recertified from cover dates or numerical agreement. Recipient, phase, turn/frequency, model and weapon qualifiers remain in each source decision.

Six representative actual English/Chinese pages were rendered and inspected: GK English p9/Chinese p7 and EC English/Chinese pp3 and 9. The source spelling and recipient omissions are visible on those pages. `batch-01-chinese-dsl-impact.json` retains all literal Chinese decision passages plus **37 additional changed-unit snapshots**, their exact grouped-column hashes and old/proposed weapon fingerprints; four lack an existing Chinese detail row. No Chinese names or bodies were cleared. The cumulative provisional invalidation declaration is now **48 units**, including the unchanged eleven World Eaters targets.

Five additional text-row impact candidates retain exact current bodies/statuses: GK Techmarine (`not_modeled`), EC Dark Apparitions (`not_modeled`), Vengeful Surge (`not_modeled`), Frantic Focus’s rule row (no DSL columns), and its materialized ability (`partial`). The last DSL still contains **S+1** with `advanced_or_fell_back`, so it needs later re-encoding/invalidation for **SUSTAINED HITS 1 and BATTLELINE-model eligibility**. Unmodeled rows also need exact prose-fingerprint/timing revalidation. c7 preserves their stored DSL and active Chinese cells; transaction success does not demonstrate semantic promotion readiness. Across all thirteen overlays, the prior **eight matched-metadata / two printed-date conflicts / three older-source** classes remain unchanged.

### Cumulative copied guard and preservation evidence

The immutable September 14 390-transition manifest and unchanged 24 World Eaters proposals are combined with this batch in `cumulative-provisional-revision.json`, with a stable batch-1 snapshot. The actual local c7 implementation compiles **486 row chains**. On an untouched D copy:

- Positive apply: **96 applied / 390 already / 0 inserted / 486 total**.
- Exact replay: **0 applied / 486 already**; the database file is byte-identical.
- Wrong final Frantic Focus ability prior: raises `Official patch prior-value mismatch: abilities/{'id': 'detfp11e-ec-host-det'}` after **95 actual UPDATE statements**, followed by observed ROLLBACK; the negative copy is byte-identical to its start.
- Real `restore_authority_layers` and `run_update` abort loops stop at the actual reconciliation stage and call no downstream stages. All other stages are isolated no-op observers, including preceding build/field stages; no full build or global pipeline transaction is claimed.

`cumulative-copied-cell-preservation.json` independently enumerates every original table/cell. Exactly **96 canonical rows / 142 cells** change; canonical identity sets and all other original cells remain exact, including every Chinese/DSL/name/price/MFM/source-list cell. The declared 48 translation revision targets advance/create only their source-date metadata. c7 adopts the same **272 September 14 source-history rows** from existing source lists, without treating them as newly acquired sources. The positive copy SHA-256 is `600324d586f8a2c9025c7ac75d9a0db04f31ec44b39cd813ff5c7ef148d4ffe2`.

Production SQLite and both untouched snapshots remain SHA-256 `3fd7d812807517dae290dc1eb7477537b7e1a490493b3352dcc49ab6885e1e49`. The prior 390-transition manifest remains `29b0838504b1e5e1486646f6dcb4466c46d2c68513bcd06e963e4ed174ae34f7`. All 16 staged English PDFs, thirteen previous English files, thirteen staged Chinese PDFs, saved raw/source recommendation manifests, previous preparation artifacts and actual c7 inputs remain exact. Input preservation, SQL trace, private-copy locations and artifact hashes are recorded under the ignored completion directory. Only this report has an authorized new tracked diff.

The unchanged four-file native check reports **135 passed / 4 failed / zero skips**. All four failures occur before reconciliation in the real CSV build CLI, at `db_compile/build.py:440` replacing a fixture SQLite file, with `PermissionError: [WinError 5] 拒绝访问。`; full XML, stderr diagnostics and failed attempts are retained. A direct original-bootstrap subprocess succeeds after parent pytest exits. A separately labeled test-only launcher calls `gc.collect()` before subprocess spawning and the same four native tests then pass **4/4**. This supports an unreachable parent SQLite-handle issue on Windows; no application/test file was fixed and no unmodified 139-pass result is claimed. The copied actual-asset c7 apply/rollback/abort/preservation checks pass independently of these CLI fixture failures. No full canonical rebuild, application/browser suite, benchmark, CI, deployment or latest full-Codex parity is claimed.

### Remaining completion batches

**Ten overlay sets remain:** Adeptus Mechanicus, Astra Militarum, Adeptus Custodes, Chaos Space Marines, Thousand Sons, Imperial Agents, Chaos Daemons, Necrons, Adepta Sororitas and Death Guard. A next useful batch is Adeptus Mechanicus plus Astra Militarum, reusing the saved source extractions/private baseline and extending the same-date cumulative provisional objects without rewriting earlier decisions. Keep batch-1 snapshots/failed attempts immutable, preserve exact prior transitions, and reconcile each additional faction’s literal amendments/FAQs, outside-update body differences and actual Chinese/DSL impacts before rerunning cumulative checks.

Full current Space Marines/chapter Codex support remains unavailable within these inputs; historical/source-only identities and the 47 unsupported historical names stay unproven. Neither matching published prices nor these scoped field patches establish whole-body freshness. The loop stop condition is not met: all thirteen overlay ledgers and their final cumulative review report are still unfinished. No completion/deployment claim or independent semantic approval is made.


## Completion batch 1 explicit-hook knowledge handoff

The explicit stop hook authorized this local handoff after the batch. Duplicate inspection found existing bilingual-body/publication decisions and an existing SQLite error/success record, including newer separately owned fixture corrections. Those records were extended with this batch's exact evidence rather than creating duplicate SQLite or learning notes. Three new resolved preparation-error records cover unequal page indexing, null materialized-ability ownership and the assumed-current Stormraven keyword; their README links appear once.

Updated `D:/Project/devlog/wh40k-oracle/CHECKPOINT.md` and `ROADMAP.md` with 53 decisions, 72 new rows/104 cells, cumulative 96 rows/142 cells, 48 invalidation targets, actual native 135-pass/four-fail plus separate 4-pass diagnostic and ten remaining overlays. All pre-edit shared bytes are retained as exact prefixes/suffixes; all three repository staged-index hashes remain unchanged. Before copies and verification are in `completion-20261001/knowledge-handoff/`. The earlier batch hash manifest binds the report before this appended handoff; that exact pre-handoff report is preserved there and the handoff manifest binds the updated report separately.

No current report commit exists, so no commit explanation was created. No harness promotion, source/service mutation, manual staging/commit/push or outside-owner implementation occurred. GNHF owns report commits and root retains intended knowledge publication/independent semantic review. This handoff leaves three of thirteen overlays accounted for and does not meet the full stop condition.

## October 4 independent-review correction and protected baseline

This bounded iteration starts from exact clean `59f6fbcfc48b6828558225408bb715acb42ac61b`. It completes the independent review’s **single Dark Apparitions correction** and its copied controls. It adds no faction ledger and leaves the ten-overlay scope pending. The independent verdict is `D:/Project/py/RAG/db_sources/release-check-20260930/official-field-audit/host-gk-ec-review-59f6fbcfc/VERDICT.md`, with the exact expected whole body in `independent-semantic-proof.json`. The reviewer approved the other **71** batch-1 proposals; the corrected version still awaits independent review before promotion.

New evidence and private database copies are under:

`D:/Project/py/RAG/db_sources/official-field-audit-owned/completion-20261001/gk-ec-correction-01/`

`corrected-gk-ec-provisional-revision.json` and `cumulative-provisional-revision.json` explicitly supersede the **one proposed text value**, retaining its exact whole old-body guard and every other proposal/source/invalidation object. `corrected-ec-amendment-ledger.json`, `corrected-chinese-dsl-impact.json` and `correction-summary.json` bind the corrected decision and unchanged finite counts. No original batch-1 payload, cumulative snapshot, helper, positive copy, failed attempt or independent-review freeze was overwritten. The pre-edit committed report is preserved as `report-before-correction.md`; historical report entries are checked against their Git revision rather than mistaken for current-file guards.

### Exact source and correction

The target is **`stratagems.id=000010011007`, DARK APPARITIONS, EC, Carnival of Excess**, rather than an enhancement. Its current English v1.3 source is [Faction Pack: Emperor’s Children](https://assets.warhammer-community.com/eng_30-09_wh40k_faction_pack_emperors_children-xp2mhzppxs-1cvykicdxu.pdf), raw SHA-256 `18a192a36c22468368d957aac3eb230a40c8f7bbfaefa46372d8918422b0b49a`, **one-based page 9**. The cover explicitly prints “Legal for matched play from 30th September 2026.” The whole effect instruction is **“Change 9" to 8".”** There is no friendly-only restriction.

On the preserved exact prior body, both occurrences change:

- `(instead of more than 9")` becomes `(instead of more than 8")`.
- `wholly within 9" of one or more friendly Emperor’s Children units` becomes the same condition at `8"`.

The enemy setup condition **more than 6 inches**, original WHEN/TARGET, phase, recipient and every other clause remain exact. Retained official Core Rules **p80, §24.09**, raw SHA-256 `f6a2443a44627ac5f0ef08407d29aa5ec7e97339998f05bc35f3ae37bf276833`, independently specifies normal Deep Strike setup more than **8 inches**. `literal-source-proof.json` records fresh local extraction of both actual PDFs and the cover, with no new download or latest-as-of-October-4 claim.

Actual EC Chinese v1.3 **p9**, raw SHA-256 `7cd88d9802db3051639cbfd7ce840e196ea04c875311c87314f66dc9cb20ede0`, also instructs changing 9 inches to 8 in the effect section. `chinese-literal-proof.json` binds the literal passage to its actual page. Its conflicting **August 26** printed cover date remains unchanged; this fragment does not certify whole-book or grouped-body parity. The corrected impact record retains the existing whole row, prior body hash, stored DSL and `not_modeled` status, and adds the exact corrected proposed-body hash for later invalidation/revalidation. No active Chinese or DSL body is modified, cleared or recertified. All **37** additional unit snapshots, **five** text/DSL candidates and **48** cumulative translation targets remain unchanged in count; the thirteen-source metadata classes stay **8 matching / 2 conflicting / 3 older**.

### Rehearsal baseline and live protection

The old live-3fd preflight is superseded. Root’s three October 4 reconciliation JSON files attribute the legitimate live change to the existing `wh40k-oracle-update` scheduled task at **04:00 host time**. This owner does not restore the preserved database or rebind/promote proposals onto live. Root owns actual-AFB reconciliation and promotion, including the separately changed price and Chinese fields.

| Input or copied result | SHA-256 | Role |
| --- | --- | --- |
| Preserved `completion-20261001/batch-01/canonical-before.sqlite` | `3fd7d812807517dae290dc1eb7477537b7e1a490493b3352dcc49ab6885e1e49` | Exact immutable semantic/guard baseline, 16,388,096 bytes |
| Current live `D:/Project/py/RAG/db/wh40k.sqlite`, before/after | `afb9b99da103b61d25b0db82b824c5caf8aaeed1e7237b739ef0bbf15102b855` | Independently protected input, 16,273,408 bytes; no copied apply targets it |
| Corrected cumulative positive D copy | `60b8f74d666dbe160beaccee32df4e12dab7b08e7095a6422b2462b10170f6a1` | Preparation result only |
| Existing September 14 390-transition manifest | `29b0838504b1e5e1486646f6dcb4466c46d2c68513bcd06e963e4ed174ae34f7` | All prior objects and input bytes preserved |

The independently reviewed batch-1 runner is reused without editing it, with outputs and private copies redirected into the new D directory and its World Eaters lookup directed to the original immutable iteration-1 artifact. Actual local c7 reconciliation compiles **486 exact row chains**:

| Copied control | Corrected result |
| --- | --- |
| Positive application | **96 applied / 390 already / 0 inserted / 486 total** |
| Exact no-op replay | **0 applied / 486 already**; byte-identical positive file |
| Wrong final Frantic Focus whole prior | **95 observed earlier UPDATE statements**, then prior mismatch and actual ROLLBACK; byte-identical negative file |
| Real restore/update abort loops | Both stop at actual `stage_source_reconcile`, with no downstream calls and byte-identical negative copies; other stages remain isolated no-op observers |
| Every original table/cell | Exactly **96 canonical rows / 142 cells** changed from 3fd, with all other canonical identities/cells preserved |
| Old positive versus corrected positive | Exactly **one text cell** differs: Dark Apparitions parenthetical; every other table/cell is exact |

The batch remains **72 proposed rows / 104 cells**, cumulative World Eaters plus GK/EC **96 rows / 142 cells**. The correction adds no row, field, insertion, source identity or translation target. All **18 original tables** retain canonical membership. Active Chinese, stored DSL, names, prices, MFM, aliases and source lists remain exact on the copies. The same **272** September 14 source-history rows are adopted from unchanged existing source lists, and only the same **48** declared source-date revision metadata targets advance. These are scoped copied controls, not a full canonical rebuild or current-full certification.

The original input manifest’s other bindings, **16 staged English / 13 previous English / 13 staged Chinese PDFs**, saved raw/source manifests, both original evidence manifests, c7 inputs, old completion evidence/recovery copies and all **78** independent frozen files are independently checked and preserved. The only historical input exceptions are the already committed report and the user-specified new live AFB guard. `batch-01-input-preservation-after.json` records the copied-run checks; `final-verification.json` and `evidence-manifest.json` bind final artifacts, corrected report and final input protection separately.

Two initial diagnostic failures are retained verbatim: treating the iteration-2 `tracked_report` manifest entry as a filename, then expecting “30 September” when the cover prints “30th September.” Both stopped before payload generation or any copied application. The historical Git-blob check and exact ordinal cover literal resolve them without relaxing the source guard. Existing failed batch-02, interrupted source-body work and the four obsolete native Windows fixture failures remain unchanged; those failures were neither rerun nor reimplemented. Validation here is the actual copied controls and final literal/artifact checks. No full native suite, browser run, benchmark, Docker action, installation, provider call or production promotion is claimed.

### Remaining work and handoff

**Ten overlays remain:** Adeptus Mechanicus, Astra Militarum, Adeptus Custodes, Chaos Space Marines, Thousand Sons, Imperial Agents, Chaos Daemons, Necrons, Adepta Sororitas and Death Guard. Resume the existing **AdM/AM** pair in `completion-20261001/source-body-iteration-02/`, retaining its completed raw body-page comparisons and five isolated keyword candidates. Its old baseline-coordination blocker is superseded by the explicit preserved-3fd/current-AFB boundary above; the candidates still need explicit adoption with canonical amendment/FAQ and actual Chinese/DSL decisions. Do not repeat WE, chapters, GK/EC research, source downloads, or the failed old-live preflight.

The original full-current Space Marines/chapter limitation, source-only/unresolved identities and **47** unsupported historical canonical names remain unproven. Corrected semantic review, actual-AFB promotion and root’s separate publication-freshness check remain pending. Only this scoped report has an authorized tracked change. GNHF owns its commit; no manual staging, commit, push, external knowledge-repository edit, orchestrator-note edit or service operation is performed. This report is the in-scope durable preparation/learning/error handoff. No background process was started. The complete thirteen-overlay stop condition is **not met**.


## October 4 Adeptus Mechanicus and Astra Militarum finite preparation

This iteration read `.gnhf/runs/exact-independent-gk-defdea/notes.md` first and reused the completed independent GK/EC verdict and corrected payload. It starts from clean report commit `468a5de4a`, retaining the exact `59f6fbcfc` review freeze and all correction, failed batch-02 and interrupted source-body evidence. No World Eaters, chapter, GK/EC semantic research or source download was repeated. Only this report has a tracked change; GNHF owns its commit.

New helpers, ledgers, impact snapshots, failure logs and private database copies are under:

`D:/Project/py/RAG/db_sources/official-field-audit-owned/completion-20261001/batch-02-adm-am/`

The earlier `completion-20261001/source-body-iteration-02/` inventories remain immutable and are reused by reference. They account for every old/current raw page: AdM **27/27**, with only the cover changed and **26 identical body pages**; AM **155/155**, with **144 identical pages**, the cover and ten outside-update body pages changed. The AM ten body-page differences are the two faces each of Commissar Graves, Commissar Graves on Foot, Hippogriff AFV, Centaur RSV and Sentinel Powerlifter. All existing update-page and FAQ bilingual literal blocks are now assigned canonical decisions. Fresh checks find all **58 saved English/Chinese blocks** in the actual pinned PDFs, rather than inferring parity from their covers. AM English/Chinese page 24 was newly rendered and visually inspected, with the existing page-23 source render also inspected.

### Source bindings and finite counts

| Overlay | Pinned English version / raw SHA-256 | Legal/source date | Finite decisions | Proposed rows / cells |
| --- | --- | --- | --- | --- |
| Adeptus Mechanicus | v1.3 / `f01fb3cad6eab30e71ebea76c8217e8cb0ba591b221f0e86e8a7d07c8fe5c7f8` | Explicit cover: “Legal for matched play from 30th September 2026”; source date `2026-09-30` | 44 split amendment decisions from 26 compound blocks, 1 FAQ, 1 cover/body conflict: **46 records** | **8 / 8** |
| Astra Militarum | v1.3 / `909c055003341a6f45088825b84648adce72f69e97701e744cbe3b0fb41bfc8c` | Same explicit September 30 legal/source date | 25 compound update blocks, 6 FAQs, 5 outside-update keyword decisions: **36 records** | **17 / 18**, including **1 held row/cell** |

Official source URLs are [AdM](https://assets.warhammer-community.com/eng_30-09_wh40k_faction_pack_adeptus_mechanicus-7p0fj05rj2-fvax3wckco.pdf) and [AM](https://assets.warhammer-community.com/eng_30-09_wh40k_faction_pack_astra_militarum-1hevkhdpmv-stfkch2tsz.pdf). Every proposal retains an exact canonical key, full guarded prior for its changed field, literal replacement and URL/raw hash/one-based page/version/source date. The ledger binds the explicit legal cover separately. This is the pinned September 30 publication set, not a latest-as-of-October-4 acquisition claim.

AdM’s changes are the two stored Rad-bombardment taking-cover bodies (remove the obsolete battle-round duration), the two explicitly materialized Stealth Optimisation bodies (literal whole-rule replacement), Repulsor Grid’s unit-save/after-shot timing, Cawl’s MOBILE addition and the Fusilave/Stratoraptor OC dashes. Materialized detachment provenance is verified from its stored `from_table/from_id/from_column`; no container is inferred from adjacent IDs. All other inspected amended fields/bodies remain unchanged or explicitly unresolved. The cover’s Terrax Pattern Termite FRAME announcement conflicts with both unchanged body keyword lists and the exact hyphenated body/canonical identity; it remains held. Nine unit-specific Doctrina carriers, absent Support carriers for the Marshal/Technoarcheologist, and Dunerider Firing Deck 2 require separately approved storage/key decisions. Existing Datasmith Support is retained, as is separate historical attachment prose. Hover absence is only a storage observation. The FAQ preserves the BS-set-then-improve order as a source finding, not a fabricated SET carrier.

AM’s proposed changes are Reactive Command/Tripwires 9-to-8 ranges; exact Cadia Stands, Screening Line, Covert Stealth Team and Death Befitting an Officer bodies; two Kasrkin plasma-pistol BS changes; the Scions/Aquilons bolt-pistol BS changes; Valkyrie M14/OC dash/AIRCRAFT removal; and five body-supported keyword proposals. Four keyword additions concern the exact Graves/Graves on Foot/Hippogriff/Centaur RSV identities. **Centaur Light Carrier is a different canonical variant and is not changed.** All 28 update-list FRAME recipients already match. Swift Interception TARGET, Draw Them Out TARGET, Masters of Camouflage, Creeping Barrage, Earthshaker Rounds, Remote Mine, Final Duty, Leontus Orders and the two Aquilon ability bodies already match their bounded English amendments. The Catachan and Krieg added bolt profiles already exist; exact existing profiles are checked rather than inserted again.

Kasrkin’s literal **power-weapon deletion** remains a source-only, explicitly identified deletion requiring separately approved scope; c7 has no deletion operation. The two Krieg wargear-option amendments have no options column/table in this canonical schema. Starting loadout is distinct and remains unchanged. Missing Tempestus Command Voice of Command and Scions Deep Strike carriers require separately approved insertion keys; neither global rule presence nor the ORDERS row is substituted for a unit-specific carrier. Six FAQs retain complete literal answers and exact related current-row/DSL snapshots without inventing numerical rewrites or claiming enforcement parity.

### Actual Chinese bodies and DSL impact

AdM Chinese v1.2, raw SHA-256 `f875e8d11fc64810a7eb599e1c4f1b4a2510c3a46ae449215d047a977b1d71db`, prints **August 26** and has 19 pages; its older-source class remains. AM Chinese v1.3, raw SHA-256 `7537690118b033dd3a2dcc8eaf07bb618c10be78440b232334b740d1819a87fa`, prints **August 26** and has 25 pages; its printed-date-conflict class remains. Across thirteen overlays the original **8 matched metadata / 2 printed-date conflicts / 3 older sources** remain unchanged; none certifies body parity.

Actual passages retain their qualifications. AdM Tactica Obliqua’s Chinese trigger narrows “a move” to Normal/Advance/Fall Back, adds `一次机会` and omits the English **wholly** geometry. Its Shroudpsalm passage prints a different Stealth term, requiring terminology review. AM Tanglefoot Grenades is **−1** in English/canonical and **−2** in Chinese; no Chinese override is proposed. The Krieg Watchmaster translation refers to units, the Aquilon precision-drop translation refers to enemy models rather than units and says cannot charge rather than not eligible to declare a charge, and the Ogryn Deep Strike FAQ translates the English model qualification as a unit. Chinese Sentinel Powerlifter/AdM Legends counterparts are absent rather than inferred. These are passage findings, not automatic clearance of grouped prose.

The impact ledgers retain **4 AdM + 13 AM changed-unit snapshots**, exact current grouped Chinese column hashes, full current/proposed weapon fingerprints and **5 AdM + 6 AM text/DSL candidates** with stored bodies/statuses. The complete provisional invalidation list is **65 units**; the eligible control excludes the held Sentinel target and uses **64**. Both English rule copies and their DSL fingerprints remain explicit. No active Chinese, names or DSL bodies are cleared, rewritten or recertified. Exact before/after BS fingerprints prevent silently retaining obsolete weapon matching assumptions.

### Repeated-state blocker and explicitly eligible copied controls

`cumulative-provisional-revision.json` preserves the corrected 96 prior September 30 proposal objects unchanged and appends **25 rows/26 cells**, yielding **121 rows/168 cells**. It preserves the immutable September 14 **390-transition** manifest exactly. The first real c7 full-envelope compilation stops before any apply:

```text
ValueError: Ambiguous or duplicate reviewed state: units/{'id': '000000759'}
```

`sentinel-repeated-state-blocker.json` proves why: September 14 added FRAME to exact **Sentinel Powerlifter**; September 30 English body pages **86/87** remove it and return to the exact earlier guarded JSON value. c7 deliberately rejects revisiting a chain state because suffix selection is ambiguous. The literal proposal is retained; no keyword reordering, JSON whitespace escape, relaxed prior, modified baseline transition or production engine change disguises that return. Root must separately reconcile chronology support before this transition can be promoted. The original failed envelope, diagnostic and untouched failed-attempt positive copy are preserved. **The full proposed chronology does not pass, and no complete cumulative promotion readiness is claimed.**

`eligible-control-01/cumulative-provisional-revision.json` explicitly omits only that held row/cell and its invalidation target. The unchanged independently reviewed runner then exercises actual local c7 on new private D copies of preserved 3fd:

| Control | Actual result for the explicitly eligible payload |
| --- | --- |
| Compiled chains / positive apply | **510 chains; 120 applied / 390 already / 0 inserted / 510 total** |
| Exact replay | **0 applied / 510 already**; positive file byte-identical |
| Wrong final Leman Russ Commander whole prior | Prior mismatch after **119 observed UPDATE statements**, actual ROLLBACK, negative file byte-identical |
| Real restore/update abort loops | Both stop at actual `stage_source_reconcile`; no downstream calls; negative copies byte-identical; all other stages are isolated no-op observers |
| Every original table/cell | Exactly **120 canonical rows / 167 cells** change; all original identity sets and other cells preserved |

The eligible control’s positive SHA-256 is `d722d6187216482711f3199072c1bbae06b5a05f8134b967de4040a7ae50708a`. All **18 original tables**, active Chinese/DSL/name/alias/price/MFM/source-list cells remain exact outside the listed fields. The same **272** baseline source-history rows are adopted from existing September 14 source lists; only the **64** declared source-date revision metadata targets advance/create. Those metadata effects are not newly acquired sources or automatic body/DSL certification. The eligible batch increment is **24 rows/25 cells**, distinct from the complete proposed increment of **25/26**.

### Integrity, diagnostics and continuation

Fresh before/after guards preserve live SQLite **AFB** (`afb9b99da103b61d25b0db82b824c5caf8aaeed1e7237b739ef0bbf15102b855`, 16,273,408 bytes) and preserved semantic **3fd** (`3fd7d812807517dae290dc1eb7477537b7e1a490493b3352dcc49ab6885e1e49`, 16,388,096 bytes). All **545 bound existing files**, including the 16 staged English/13 previous English/13 Chinese PDFs, source/raw manifests, old preparation attempts/recovery copies, corrected evidence, review freeze and c7 inputs remain exact. The old report is recovered in `report-before-batch.md`; only its opening title/summary is refreshed and this section appended. Historical report entries are checked against their actual Git blob, not against the newly extended report. Final proof is `final-verification.json`; `evidence-manifest.json` binds new artifacts and the final report after console output closes.

Diagnostics remain visible: the initial inspection hit the known GBK encoding limitation and was rerun with UTF-8; the unfinished AdM helper omitted the PDF’s hollow bullet from presentation normalization, then omitted one canonical bullet-ending period in Tactica Obliqua’s comparison. The recovered helper versions/logs are retained. Hollow-bullet normalization and a narrowly labeled period-only comparison resolve these presentation checks without changing any source or rule value. The new full-envelope repeated-state failure remains unresolved in this owner’s scope. All helpers compile and their literal/identity/fingerprint assertions pass; every new proposal has exactly one ledger decision. No obsolete native fixture failures were rerun or reimplemented. No full rebuild/application/browser/benchmark/CI/Docker/provider/network acceptance is claimed.

**Eight overlay sets remain:** Adeptus Custodes, Chaos Space Marines, Thousand Sons, Imperial Agents, Chaos Daemons, Necrons, Adepta Sororitas and Death Guard. The next useful pair is **Adeptus Custodes plus Chaos Space Marines**, reusing the original source inventories and corrected full-proposal prefix. Keep the Sentinel proposal/engine limitation explicit while extending preparation; root separately owns actual-AFB reconciliation, chronology support and public-source freshness. Full-current Space Marines/chapter availability and the **47 unsupported historical names** remain unproven. Independent semantic review remains required for this batch and the corrected GK/EC version. The full thirteen-overlay stop condition is not met. No Git index, orchestrator note or production service was modified; no background process was started.

## October 4 Adeptus Custodes and Chaos Space Marines finite preparation

This iteration read `.gnhf/runs/exact-independent-gk-defdea/notes.md` first and left it untouched. It starts from clean report commit `5642ac000`, reusing the completed independent GK/EC verdict, its explicit Dark Apparitions correction and the AdM/AM prefix. The exact `59f6fbcfc` review freeze, original batch-1 recovery artifacts, failed/interrupted attempts and all prior preparation evidence remain unchanged. Only this scoped report is a tracked change; GNHF owns its commit.

New owned helpers, diagnostics and recoverable draft evidence are under:

`D:/Project/py/RAG/db_sources/official-field-audit-owned/completion-20261001/batch-03-ac-csm/`

**Final version:** `verified-01/`. Its `cumulative-provisional-revision.json`, `ac-final-amendment-ledger.json`, `csm-final-amendment-ledger.json`, `summary.json`, `independent-literal-verification.json` and `bilingual-semantic-findings.json` supersede the draft outputs in the parent directory. No parent draft, first copied result, old batch or input is silently overwritten. `superseded-draft-correction.json` records the one removed draft proposal and the additional accounted body page.

### Pinned sources and finite accounting

| Overlay | Pinned English version / raw SHA-256 | Exact legal/source date | Final finite decisions | Proposed rows / cells |
| --- | --- | --- | --- | --- |
| Adeptus Custodes | v1.2 / `251e919b0d12e7aa09fe15e9136fd6fd13040c76d1bfc751677fc02fba7b7a7a` | Cover: “Legal for matched play from 30th September 2026”; source date `2026-09-30` | **22 amendment decisions + 2 FAQs = 24** | **17 / 22** |
| Chaos Space Marines | v1.3 / `237a44973f019f0bf72def98f747a0fcf2d5644a559b815a64987bdb468a7cf9` | Same explicit September 30 legal/source date | **47 amendment decisions + 15 FAQs + 8 outside-update body decisions = 70** | **82 / 118**, including **3 held rows/cells** |

Official URLs are [Custodes](https://assets.warhammer-community.com/eng_30-09_wh40k_faction_pack_adeptus_custodes-xlscee8b1b-b1evo9u920.pdf) and [CSM](https://assets.warhammer-community.com/eng_30-09_wh40k_faction_pack_chaos_space_marines-xlmrglqa2b-zd2fzntrqu.pdf). Every proposal retains a literal changed field, complete exact prior, canonical stored key and URL/raw hash/one-based page/version/source date. The printed legal cover is bound separately. These are the pinned September 30 staged publications, not latest-as-of-October-4 evidence.

All **36 current / 35 previous Custodes** and **102 current / 102 previous CSM** raw pages are independently re-extracted from the preserved PDFs and match the original saved text. Custodes has **33 identical non-update body pages**, only cover metadata changes outside pp35–36. CSM has **90 identical non-update body pages**, a changed cover and **eight changed body pages: 17, 23, 25, 27, 29, 31, 33 and 35**. Their reverse card pages remain text-identical. Exact parsed current model/weapon tables bind every outside-update scalar difference; no whole-canonical-profile or rendered-page identity is inferred from text equality. The original full thirteen-source inventories remain unchanged and are reused by reference.

### Literal decisions and unresolved scope

Custodes’ 17 proposals are the exact **ranged** Boltgun, Castellan axe, Combi-bolter, Gnosis, Guardian spear, Master-crafted boltgun, Sentinel blade and Storm bolter recipients. The S5/AP−1 instructions are applied only to their displayed fields; melee counterparts and unrelated profile values remain exact. Martial Philosopher’s third sentence, Shoulder the Mantle, Assemblage of Might and its materialized ability, Martial Mastery’s first paragraph and its materialized ability, Castellan’s Mark, Taloned Pincer TARGET, Champion of the Imperium’s range, both jetbike T/W profiles, Salvo Launchers, Quicksilver Execution and both FRAME recipients already match their bounded amendments. Materialization is verified through actual stored `from_table/from_id/from_column`, without adjacency inference. Layout-only “see left,” singular keyword-class grammar and “Normal Move” variants are explicitly disclosed rather than claimed as exact whole-source wording. Both FAQs retain their literal answers and related current rows/DSL.

**Vertus Hurricane Bolter strength remains unresolved on both exact recipients.** Actual English p35’s new table says **S5**, but the complete replacement profile on the same page says **S4**. Actual Chinese p9 reproduces both values. Stored S4 and all matching non-conflicting profile fields remain unchanged; no inferred amendment precedence resolves the conflict. **Valerian’s new Deep Strike core carrier is absent** and needs a separately approved insertion key/scope; no ID or Leader list is invented.

CSM’s proposals cover the exact named T6/T5 model recipients, Havocs W3, **50 existing weapon rows**, and six text cells: Dark Destiny’s literal leadership-roll wording, Chirurgeon’s complete replacement without the old extra attachment sentence, Cypher’s optional once-per-turn Agent of Discord paragraph, Obliterators’ explicit per-unit/your-Shooting/selected-to-shoot trigger, Chaos Rhino’s exact transport paragraph, and Twisted Defence Force’s objective-dependent **+1 Sv against ranged attacks** replacing Benefit of Cover. Cypher’s unique owned `Agent of Discord (Aura)` mapping is explicitly disclosed; its stored name remains unchanged, and the source’s `tht` typo is preserved in the literal proposal. No cross-faction or fuzzy title match is used.

The three named Masters of the Maelstrom T5 recipients map exactly to the existing **GARLON SOULEATER, GARREON THE CORPSEMASTER, KATAR GARRIX** model row. **CAPTAIN SARGOTTA, THE ENFORCER** stays T3; the exact bolt pistol is Katar’s starting weapon rather than Garreon’s absolvor or the Captain’s laspistol. Dark Apostle’s Dark Disciple and Fabius Bile’s Surgeon Acolyte remain explicit secondary-model scope gaps without full current Codex profile proof. Three exact scalar proposals target existing empty model-name keys; their c7 limitation is recorded below.

The remaining CSM update paragraphs already match their scoped English instructions, including the two Marks of Chaos restriction bullets in both stored copies, Screaming Descent’s retained 6-inch setup/9-inch battle-shock selection, three Soulforged TARGET paragraphs, CP1/Fight WHEN for Bringers of Despair, seven FRAME recipients, Heldrake M12/OC0/no AIRCRAFT, Lord Discordant’s full compound amendment, all Vashtorr paragraphs/profiles, Warp Strike and Land Raider transport. No current-full body claim follows from these local matches.

Exact source-only/unresolved findings remain visible: the printed weapon recipient **Chaos Terminators** differs from canonical **Chaos Terminator Squad** (both combi occurrences held); Chaos Lord has `Astartes chainblade`, with no exact `Astartes chainsword` row; Havocs has no exact Bolt pistol row; Master of Executions has neither stored Leader nor Support core carrier; **Howling Horde** is absent on Accursed Cultists, whose differently named **Accursed Horde** is not silently replaced; and Chaos Rhino has no canonical wargear-options carrier. These need separately approved identity/storage/insertion scope, not fabricated IDs, title coercion or starting-loadout substitutes. All fifteen FAQs preserve complete literal answers and relevant current row/DSL snapshots without guessed enforcement changes.

### Chinese body and downstream impact evidence

Custodes Chinese v1.2 has **10 pages**, raw SHA-256 `3999fd1ac357e25e9fbe0c4f68854718d54ff1e6661d1ff4cc8d87ee9190360e`; CSM Chinese v1.3 has **39 pages**, raw SHA-256 `54507cbfc8ed3d68d280eede01a28caebbbef3ed316b1cf081a49c4ed10e0227`. Both covers explicitly print September 30. The original thirteen-overlay metadata classes remain **8 matched / 2 conflicting / 3 older**; matching metadata does not certify body semantics.

All **94** records are rebound to actual English and Chinese passages/pages. Six actual pages were rendered and inspected: English/Chinese Custodes pp35/9, CSM pp38/38 and Masters of the Maelstrom pp25/25. `bilingual-semantic-findings.json` binds ten explicit findings, including the Hurricane conflict and these CSM differences:

- Unstoppable Rampage and Predatory Pursuit Chinese TARGET omit **DAEMON** before VEHICLE.
- Eager for Vengeance’s first Chinese shoot/charge benefit names the **bearer**, while English names the **bearer’s unit**.
- Daemon Prince Lord of Chaos Chinese nearby recipient omits **INFANTRY**; Corrupt Machine Spirits selects a Chinese enemy **VEHICLE model** versus English **VEHICLE unit**.
- Brutal Example’s English FAQ removes the casualty **before resolving** Fire Overwatch; Chinese says **after resolution**. Soul Link’s exhausted-frequency meaning and Chinese general-Reserves addition remain unproven.
- The Maelstrom **GARLON/GARREON/KATAR** group is English **W4**, Chinese **W5** on actual p25, despite matching covers. Canonical W4 remains untouched; the proposed T5/bolt-pistol S5 changes do not certify the Chinese W5 body.

Every one of the **six changed text candidates** is separately bound to its actual Chinese body heading/page, including the complete Vashtorr counterpart across pp38–39 for the unchanged compound decision. The impact ledger retains **11 Custodes + 36 CSM changed-unit snapshots**, full grouped Chinese column hashes and **67 changed-weapon fingerprints**. CSM has **six exact text/body candidates**, five ability candidates with stored `not_modeled` DSL and one Chaos Rhino datasheet transport cell with no DSL carrier. These fingerprints require later prose/Chinese/DSL review, with no automatic clearing or recertification. Complete cumulative translation targets are **112**; eligible controls use **111**, excluding only the prior Sentinel target. The three held CSM model owners retain their targets because they also have eligible weapon changes.

### Four explicit c7 holds and verified private controls

Final complete proposals append **99 rows / 140 cells** to the unchanged corrected **121 rows / 168 cells** prefix, yielding **220 rows / 308 cells**. All September 14 **390** objects remain unchanged. Actual full c7 compilation rejects **`A complete canonical identity is required`** because these exact existing CSM model rows have `name=""`:

- Kravek Morne, `unit_id=000004205`, **T5→T6**.
- Red Corsairs Raiders, `unit_id=000004191`, **T4→T5**.
- Red Corsairs Reave-Captain, `unit_id=000004192`, **T4→T5**.

The exact empty strings are retained in proposals and row snapshots, not replaced with invented names. An isolated compile omitting only those three again reproduces the previously documented **`Ambiguous or duplicate reviewed state: units/{'id': '000000759'}`** Sentinel chronology error. `complete-cumulative-compile-blocker.json` and `identity-valid-cumulative-chronology-blocker.json` keep both limitations separate. Root must resolve approved identity/chronology support before complete promotion.

`verified-01/eligible-control-01/` explicitly omits only these **four rows/cells** and the Sentinel translation target. The previously independently reviewed runner is reused with one disclosed test-only adaptation: the late wrong-prior control selects an existing field from the final proposal instead of assuming that field is `text_zh`. Production reconciliation code and all transaction/preservation assertions remain exact.

| Final eligible copied control | Actual result |
| --- | --- |
| Compile / positive apply | **606 chains; 216 applied / 390 already / 0 inserted / 606 total** |
| Exact replay | **0 applied / 606 already**; positive file byte-identical |
| Wrong final Twisted Defence Force prior | **215 observed earlier UPDATE statements**, actual ROLLBACK; negative file byte-identical |
| Real restore/update abort loops | Both stop at actual `stage_source_reconcile`, no downstream calls, negative copies byte-identical; all other stages are isolated no-op observers |
| Every original table/cell | Exactly **216 canonical rows / 304 cells** differ; all original identities and other cells remain exact |

Final eligible positive SHA-256 is **`9d293b51c1242f2f5ab82cf5bb0c15dd2f3af87734f8907241a5c9e104fb38e5`**. The eligible increment for this pair is **96 rows / 137 cells**. All **18 original tables**, Chinese/DSL/name/alias/price/MFM/source-list cells remain exact outside the proposed fields and the **111** declared source-date metadata targets. The same **272** baseline source-history rows adopt unchanged September 14 source lists; these are not newly acquired sources or full-body certifications.

### Verification, recovered diagnostics and next pair

An independent recipient matrix reproduces all **67 changed weapon rows**, plus the explicit missing Havocs Bolt pistol finding. An independent raw-card matrix reproduces all **eight outside-update body differences** and their exact model/weapon assignments. Every final proposal has exactly one owning decision and an exact 3fd prior; all changed Chinese grouped snapshots and fingerprints match preserved rows. All owned helpers parse successfully and the real copied controls pass. No obsolete native metadata/handle failures were rerun or reimplemented; no full rebuild/application/browser/benchmark/CI/Docker/provider/network acceptance is claimed.

The draft verification caught an unsupported **Nemesis Claw Close combat weapon S5** proposal: actual p31 still prints **S4**, and p38 omits Nemesis Claw from that weapon’s S5 recipient list. `verified-01/` removes exactly that draft row/cell; all other proposal/translation objects remain exact. The parent draft’s **100/141**, **221/309** complete and **217/305** copied counts are **superseded diagnostic evidence**, not final acceptance. Its original payload, helper recovery copy, console and private result remain recoverable. The initial inspection also omitted CSM p35 because it used the other faction’s update-page numbers; the independent complete-page inventory caught it, and final CSM accounting includes Warp Talons p35. Full source-table binding prevents layout-adjacent values from being adopted without literal support.

Other retained diagnostic logs cover the initial `inspect.py` standard-library shadow/circular import, saved extraction objects’ extra red-span fields, generic repeated heading delimiters, absent exact weapon/army-rule ownership, and Chinese-row key assumptions. These were helper diagnostics, not production defects. Empty model-name c7 rejection and Sentinel chronology remain unresolved. `failed-attempts.md` records reproduction and final disposition; originals are not deleted.

Fresh final before/after verification preserves independently protected live **AFB** (`afb9b99da103b61d25b0db82b824c5caf8aaeed1e7237b739ef0bbf15102b855`, 16,273,408 bytes) and immutable semantic **3fd** (`3fd7d812807517dae290dc1eb7477537b7e1a490493b3352dcc49ab6885e1e49`, 16,388,096 bytes). All **625 bound pre-existing files**, including staged/previous/Chinese PDFs, both original evidence manifests, raw/source inventories, review freeze, all correction/AdM-AM recovery inputs and actual c7 inputs remain exact; the changed report’s old bytes are preserved in `report-before-batch.md`. `final-verification.json` and `evidence-manifest.json` bind final evidence after console output closes.

**Six overlays remain:** Thousand Sons, Imperial Agents, Chaos Daemons, Necrons, Adepta Sororitas and Death Guard. The next bounded pair is **Thousand Sons plus Imperial Agents**, starting from `verified-01/cumulative-provisional-revision.json`, carrying all four explicit holds. Root owns actual-AFB reconciliation/promotion, engine/identity/chronology resolution and its separate public-source freshness check. Full-current Space Marines/chapter availability and **47 unsupported historical canonical names** remain unproven. Independent semantic review is required for this pair and the corrected GK/EC preparation. No manual staging/commit/push, orchestrator-note edit, external knowledge-repository edit or production service operation occurs in this scope. No background process was started. The thirteen-overlay stop condition is **not met**.

## October 4 — Thousand Sons/Imperial Agents literal source sub-slice

This iteration completes the source inventory and numeric recipient precomparison for the next two factions. It does **not** complete their canonical amendment ledgers. The exact starting report and all prior corrected evidence remain recoverable; neither the complete **220 rows / 308 cells** provisional objects nor the eligible **216 rows / 304 cells** copied payload changed. The four existing c7 holds remain explicit. No copied application was run or claimed for this sub-slice.

Evidence is under:

`D:/Project/py/RAG/db_sources/official-field-audit-owned/completion-20261001/batch-04-ts-ia-source-audit/`

### Finite source and page accounting

All six current English, previous English and current Chinese PDFs were measured directly against their existing raw hashes and sizes. Both English extractions reproduce the saved current/previous page inventories exactly. Every current/previous English page is represented in a body-page ledger, and the changed-page lists exactly reproduce the retained source-scope inventory. No acquisition or claim of public-source freshness beyond the pinned September 30 publication set is made.

| Pinned source | Version / explicit legal date | Actual pages | SHA-256 |
| --- | --- | ---: | --- |
| Thousand Sons English | 1.3 / September 30, 2026 | 11 | `5fdaea586b13dcfdc3254cd763de5a7af1d0851490b035322fc257a33a58049a` |
| Thousand Sons Chinese | 1.3 / September 30, 2026 | 11 | `f6d021cc93e7d6da0b9a3899832d3b361f30a07aa30d1ce79e9297d340eebc62` |
| Imperial Agents English | 1.2 / September 30, 2026 | 46 | `baa95417b0fa4148e982a520d7e0cb924edff416ceea12f8f0f6fce571b16192` |
| Imperial Agents Chinese | 1.2 / September 30, 2026 | 11 | `8044a24920c8eee30dc9559afaf61e51906f752cc865495e9b3307baebe00875` |

The previous English hashes are `886bc73de0af878511bd0de2023010ec1a1e424f83ee439c095e2a7e5968eccf` for Thousand Sons and `bd8486b44d14c4e409bd1d9e1676cd7732ce73c251b3d484c75df8ce35810bd7` for Imperial Agents. Their paths, bytes, URLs and actual pages are in the bound-page artifacts. Each current passage separately carries URL, raw SHA-256, one-based page, version and the printed legal date. Both factions retain their original matching-cover-date Chinese class; the overall thirteen-source eight-match/two-conflict/three-lag classification is unchanged.

Thousand Sons changes only its cover and update pages **9–11**. All seven body pages **2–8** have identical extracted text. Much of the update-page diff is movement between pages, including Ensorcelled Infusion, the Lord of Change profiles and the beginning of Marked by Fate; page movement is not counted as a new rule. Imperial Agents changes its cover, update pages **10–11** and body page **3**. Its other **42** non-cover/non-update body pages retain identical extracted text, including all English Legends pages **12–46**. The eleven-page Chinese publication supplies no counterpart to those Legends pages; date agreement cannot certify them.

The p3 **Ensnaring Trap** effect removes exactly the old clause denying a Charge bonus. Both covers explicitly list that removal, and actual Chinese p3 also omits it. The end-of-opponent-Charge-phase trigger, eligible friendly infantry recipient, mandatory selected enemy charge targets and Callidus melee wound bonus until turn end remain. The ledger preserves old/current bodies; exact stored-body and DSL reconciliation is still required.

### Literal passages and numeric recipients

The bilingual inventories contain **60 records**: **33 Thousand Sons amendment groups plus seven FAQs**, and **18 Imperial Agents amendment groups plus one FAQ and the Ensnaring Trap body decision**. The counting convention is explicit: one named amendment heading is one group, CP/effect pairs and multiple profiles within that heading stay together, each complete model or weapon table is one group, and FAQs are individual records. All actual paragraphs, tables and FAQs are retained without invented carrier IDs or scalar changes inferred from FAQs.

The numeric precomparison binds the printed Thousand Sons T6/T5 recipients and its five weapon classes, plus the Imperial Agents Grey Knights Terminator T6 and two Storm Bolter recipients, to exact faction-owned names on preserved **3fd**. It accounts for **11 model rows and 24 weapon rows**, all with differing printed fields, totaling **43 cells**. Every result preserves the full original row and exact key; weapon results include the complete original profile/keyword fingerprint. All numeric recipients resolve uniquely and all eleven model names are nonempty. Unit matching folds case only; weapon matching additionally discloses whitespace and Unicode hyphen/apostrophe normalization. No fuzzy, variant, title or cross-faction coercion is used. In particular, the Agents Grey Knights Terminator row is matched within `AoI`, not the separate `GK` faction.

These **35 rows / 43 cells** are observations in `numeric-recipient-precomparison.json`, not a new provisional revision. The complete faction-owned snapshots retain model, weapon, unit, ability, stratagem, enhancement, detachment and Chinese detail rows for the next exact comparison. They certify storage bytes, not scope, semantic parity, invalidation eligibility or whole-body freshness.

Four passage-specific Chinese findings are recorded with exact source quotes:

- **Chronosorcerous Bleed:** English selects one visible **enemy unit** within 12 inches; actual Chinese repeats “visible” where the selected-recipient noun should occur. The PDF render confirms the malformed wording.
- **Incandaeum:** English triggers when selecting a **Ritual for the bearer to attempt**; Chinese describes selecting the **bearer to attempt a Ritual**. The once-per-battle and Doombolt exception remain, while the literal trigger wording is held for exact comparison.
- **Ensorcelled Infusion:** the Chinese target and CP headings use different titles, `迷惑关注` and `迷惑灌注`, for the same English heading. No canonical title is silently changed.
- **Etheric Emergence:** English uses the Deep Strike **ability** and distance from enemy **units**; Chinese calls it a **stratagem** and names enemy **models**, while also changing a subsequent subject from model to unit. The turn-end charge prohibition remains.

All five English update pages, their five actual Chinese update/FAQ counterparts and both p3 Ensnaring Trap pages were rendered and visually inspected: **12 inspected page renders**. Raw text and actual table layout agree on the numeric recipient assignments. The additional saved Imperial Agents Chinese p9 render is not counted as inspected update evidence.

### Validation and exact continuation boundary

`final-verification.json` records direct rechecks of every saved literal, finite counts, complete page coverage, numeric keys/rows/fields/fingerprints and the faction-owned snapshots against a fresh `mode=ro` connection to preserved **3fd**. Of **675** bound files, **674** remain unchanged; they include staged/previous/Chinese inputs, prior evidence, actual c7 controls, corrected GK/EC artifacts, old batch-1 recovery evidence and orchestrator notes. The sole changed bound file is this report, whose preceding bytes are preserved separately. Live **AFB** remains `afb9b99da103b61d25b0db82b824c5caf8aaeed1e7237b739ef0bbf15102b855`; preserved **3fd** remains `3fd7d812807517dae290dc1eb7477537b7e1a490493b3352dcc49ab6885e1e49`. `evidence-manifest.json` binds this sub-slice after validation.

No application/test/helper source file changed; checks validate the actual data artifacts directly. No obsolete native failures, full native suite, canonical rebuild, copied apply, browser, benchmark, Docker, provider, network or installation operation was run or claimed. No background process was started; no Git staging, commit, push, external knowledge edit or orchestrator-note mutation occurred.

Resume this same pair from its bound literal inventory and preserved snapshots. Finish every exact canonical changed/unchanged/unresolved/source-only decision, Chinese grouped and DSL impact binding, provisional guards and actual cumulative c7 controls, carrying all four earlier holds. **Seven overlay ledgers remain complete and six remain incomplete**; four of those six have not yet received the next-pair audit. Root still owns actual-AFB reconciliation/promotion and the separate public-source freshness check. Full-current Space Marines/chapter availability and the **47 unsupported historical canonical names** remain unproven. This sub-slice is an incremental preparation result, and the thirteen-overlay stop condition is **not met**.


## October 4 — Thousand Sons/Imperial Agents numeric guards and copied controls

This bounded continuation converts the prior numeric precomparison into exact guarded proposals for **both factions**. It leaves every prior source inventory, original batch-1 recovery artifact, corrected GK/EC object and verified Custodes/CSM object unchanged. The full pair remains incomplete. This slice writes preparation artifacts and this report only; source text, production assets, application/test/helper code and orchestrator notes are unchanged.

Evidence is under:

`D:/Project/py/RAG/db_sources/official-field-audit-owned/completion-20261001/batch-04-ts-ia-numeric-guards/`

### Literal support, exact identities and finite increment

The English and Chinese **page 10** numeric tables were re-extracted directly from the pinned PDFs and checked against their saved page text and exact fragment spans. The printed legal-date text was checked directly on each cover. The existing hashes/URLs/versions remain the preceding source-audit bindings: Thousand Sons English v1.3 `5fdaea586b13dcfdc3254cd763de5a7af1d0851490b035322fc257a33a58049a`, Chinese v1.3 `f6d021cc93e7d6da0b9a3899832d3b361f30a07aa30d1ce79e9297d340eebc62`; Imperial Agents English v1.2 `baa95417b0fa4148e982a520d7e0cb924edff416ceea12f8f0f6fce571b16192`, Chinese v1.2 `8044a24920c8eee30dc9559afaf61e51906f752cc865495e9b3307baebe00875`. Each proposal carries its full URL, raw SHA-256, one-based page 10, version and explicit September 30 legal/source date. This verifies the pinned publication set, without a new public-source freshness claim.

An independent recipient specification reproduces all 35 exact stored keys from preserved **3fd**, separately from the saved precomparison. Unit matching folds case only; weapon matching additionally normalizes disclosed whitespace and Unicode hyphen/apostrophe forms. All model keys are nonempty. No variant, title, faction, container or fuzzy identity is inferred. In particular, Agents Grey Knights Terminators belong to **AoI**, independently of the **GK** rows audited earlier. Unnamed model keys from CSM remain held and are not repaired here.

| Numeric table group | Exact proposals | Changed cells |
| --- | ---: | ---: |
| Thousand Sons unit T6/T5 table (`ts-amendment-16`) | 10 model rows | 10 |
| Thousand Sons five weapon classes (`ts-amendment-17`) | 22 weapon rows | 28 |
| Agents Grey Knights Terminators T6 (`ia-amendment-05`) | 1 model row | 1 |
| Agents two Storm Bolter recipients S5/AP−1 (`ia-amendment-06`) | 2 weapon rows | 4 |
| **Increment** | **35 rows** | **43** |

Thousand Sons T6 applies to both Scarab Occult model rows and the exact Terminator Sorcerer row. T5 applies to Ahriman, Exalted Sorcerer, its separately named Disc variant, Infernal Master, both Rubric model rows and Sorcerer. The weapon table gives Rubric Close combat weapon **S4→5**; six Inferno bolt pistols **S4/AP−1→S5/AP−2**; Rubric Inferno boltgun, eight exact Inferno combi-bolters and six exact Inferno combi-weapons **S4→5**. Only printed changed fields enter the guards; existing range, attack count, skill, AP where unspecified, damage, keywords and all other cells remain preserved.

The prior **220 rows / 308 cells** remain an exact prefix of `cumulative-provisional-revision.json`. The new total is **255 rows / 351 cells** across the completed ledgers plus this numeric sub-slice; this count is not a completed-overlay count. All original September 14 **390** objects are retained in the copied envelope. Dark Apparitions still corrects **both** nine-to-eight occurrences while retaining enemy setup at six inches. Its independently frozen incorrect batch-1 recovery evidence remains unchanged. `numeric-guard-ledger.json` supplies separate current numeric-group decisions while retaining original source-record pending statuses as historical inventory data; it does not rewrite that immutable inventory.

### Chinese and DSL preservation and future impact

Actual Chinese page 10 tables support these numerical targets and their listed recipients. Their matching cover-date classes remain separate from stored community details and grouped prose. All **16 changed units** have existing Chinese detail rows, preserved with complete row/column hashes, stats, grouped abilities, weapons and composition. All **11** model rows have a matching old six-characteristic numerical candidate in those stored stats; the candidate carries the raw model name and array position without silently replacing it with an English title.

Exactly **10 of 24 changed weapon rows** have an old six-field numerical candidate in their stored Chinese weapons; **14 have none**, with zero ambiguous numerical candidates. The absent matches comprise the Sorcerer Inferno bolt pistol and thirteen Inferno combi-bolter/combi-weapon recipients. Their stored community lists include generic bolt/combi profiles that differ from the preserved canonical Inferno profile. This is an explicit fingerprint gap, not proof that the weapon or unit does not exist. No title coercion, automatic Chinese-row clearing or grouped parity certification is performed. Full prior/proposed canonical fingerprints and every observed candidate’s raw name, keywords and body are retained in `numeric-chinese-dsl-impact.json` for later review/invalidation.

The same impact artifact binds all **30 exact current unit ability/DSL rows** owned by these 16 units; all are presently `not_modeled`. This numeric slice changes no ability body and does not invent a new DSL encoding. The remaining army-rule, enhancement, stratagem, ability, keyword and FAQ comparisons still need their own body-specific invalidation/re-encoding decisions. Chinese metadata remains **eight match / two conflict / three lag** across the thirteen overlays. Neither the numerical support nor successful transaction controls certifies the surrounding Chinese prose, all source bodies or full-current Codex parity.

### Actual cumulative c7 controls and four retained holds

The complete 255-row compile still raises **`A complete canonical identity is required`** because the same three stored CSM model names are empty. Omitting only those keys still reproduces the Sentinel **`Ambiguous or duplicate reviewed state: units/{'id': '000000759'}`** chronology hold. Both failures are retained as machine-readable blocker artifacts. All **four rows/cells** remain in the complete provisional payload; no new hold was added by this slice.

`eligible-control-01/` omits exactly those four previously documented rows and the Sentinel translation target. It uses the already reviewed numeric-negative-control runner **without source modification**, with recorded runtime output/owned/worktree paths and the original WE evidence load binding. The real local c7 implementation runs only on owned D copies of preserved 3fd.

| Actual eligible copied control | Result |
| --- | --- |
| Compile and first apply | **641 chains; 251 applied / 390 already / 0 inserted / 641 total** |
| Exact replay | **0 applied / 641 already**; file byte-identical |
| Wrong final Imperial Rhino Storm Bolter prior | **250 earlier UPDATE statements**, actual ROLLBACK; entire negative file byte-identical |
| Real restore/update pipeline abort loops | Both abort at actual `stage_source_reconcile`; no downstream calls; all other stages isolated as no-op observers; copies byte-identical |
| Every original table/cell | Exactly **251 canonical rows / 347 cells** differ; all other original identities and cells remain exact |

The eligible positive SHA-256 is **`b34aa0f1e0b9b7fbeb824096faa845ef7561966080214887ab878e63ddb25144`**. All **18 original tables** preserve identity membership and all other cells, including Chinese/DSL/name/alias/price/MFM/source-list fields. Exactly **127** eligible source-date revision metadata targets are declared (**128** complete targets). The unchanged c7 provenance adoption adds the same **272 September 14 source-history rows**, with exact pre-existing source lists. They are copied metadata effects, not newly acquired sources or whole-unit certifications. The full 255-row payload remains blocked and is not represented by the eligible-copy success.

### Verification and exact continuation boundary

Before/after checks bind **705 existing files**. The **704 protected files** remain exact, including the original evidence manifests, pinned PDFs/raw inventories, all prior frozen/recovery artifacts, actual c7 inputs and orchestrator notes. The changed report’s original bytes are separately preserved in `report-before-numeric-guards.md`. Historical bindings for the already completed report update and automatically maintained iteration notes were explicitly rebound before work, with both old/current hashes and reasons retained; no legacy live-3fd preflight was repeated. Live **AFB** remains `afb9b99da103b61d25b0db82b824c5caf8aaeed1e7237b739ef0bbf15102b855` (16,273,408 bytes), while semantic **3fd** remains `3fd7d812807517dae290dc1eb7477537b7e1a490493b3352dcc49ab6885e1e49` (16,388,096 bytes).

`final-verification.json` independently rechecks all proposal keys/from/to/source objects, Chinese/DSL snapshots and fingerprint candidates against fresh read-only preserved3fd reads; `evidence-manifest.json` binds the final artifacts and closed console output. The report diff passes whitespace checking. No application/test/helper source changed, so no new source-code test suite was required. The actual copied real-asset controls above were executed; no obsolete metadata/handle fixture failures, full native suite, canonical rebuild, browser, benchmark, CI, Docker, provider, network or installation operation was run or claimed.

Two preparation-only diagnostics remain in `failed-attempts.md`: an inspection used the wrong saved-inventory key, and a manually expected 17-unit count was corrected to the independently enumerated **16-unit union**, retaining all 35 rows. Neither altered earlier evidence, caused a production failure or became a fabricated passing copied-control result. The c7 controls passed on their first actual run.

Resume from this slice’s **complete cumulative provisional revision** and the immutable preceding **60-record source inventory**. Complete the remaining **56** text/keyword/FAQ records with exact changed/unchanged/unresolved/source-only decisions, Chinese grouped/DSL impact and extended copied controls. Then audit Chaos Daemons, Necrons, Adepta Sororitas and Death Guard. **Seven overlays remain complete and six incomplete.** Carry all four holds; root owns identity/chronology resolution, actual-AFB reconciliation/promotion and separate public-source freshness. Full-current Space Marines/chapter availability and the **47 unsupported historical canonical names** remain unproven. No manual staging, commit, push, external knowledge edit or orchestrator-note mutation occurred. No background process was started. GNHF owns the report commit; the thirteen-overlay stop condition is **not met**.

## November 28 — Adepta Sororitas and Death Guard reconciliation

**Preparation complete for this pair. Not promoted.** The historical report above
ends at the October 4 numeric checkpoint. The pair's final, independently approved
preparation comes from `gnhf/objective-finish-eve-d1d51d` at `cf72f4e1b`. The
[owned preparation report](2026-10-04-sororitas-deathguard-field-preparation.md)
retains all decision IDs, source and storage qualifications, and historical controls.

| Overlay | Reviewed decisions | Guarded rows / cells | Pinned official source |
| --- | ---: | ---: | --- |
| Adepta Sororitas | 33 (`as-01`–`as-33`) | 8 / 8 | [English v1.3, Sep 30](https://assets.warhammer-community.com/eng_30-09_wh40k_faction_pack_adepta_sororitas-zdvzxpr2rq-aljwir7fcg.pdf), [Chinese v1.2, Aug 26](https://assets.warhammer-community.com/chi_wh40k_faction_pack_adepta_sororitas-l8fuep4cqx-depnmjll8o.pdf) |
| Death Guard | 19 (`dg-01`–`dg-19`) | 27 / 46 | [English v1.3, Sep 30](https://assets.warhammer-community.com/eng_30-09_wh40k_faction_pack_death_guard-bp5c8lcjq6-i4ew7urwyk.pdf), [Chinese v1.3, Sep 30](https://assets.warhammer-community.com/chi_30-09_wh40k_faction_pack_death_guard-jshscvfhq8-c7xhob5rrv.pdf) |
| **Pair** | **52** | **35 / 54** | September 30 frozen source set |

Sororitas changes cover Light of the Emperor's CP, both Blinding Radiance
recipient clauses, the complete Catechism replacement, the Daemonifuge,
Dominion and Junith abilities, and FRAME for Repressor and Battle Sanctum.
The Catechism guard retains the exact old text, including `REPENTIA SOUAD`,
and its replacement removes the entire old attachment permission. Death Guard
changes cover both Worldblight copies, 22 exact weapon profiles (41 S/AP cells),
Death Approaches' own-Movement restriction, Diseased Influence's 8-inch trigger,
and Inflamed Reprisal's BS worsening. The full guards and changed statuses govern
`dg-15`–`dg-17`, superseding the inherited “already agrees” reason strings.

**`dg-19` storage correction.** Both preserved `3fd7d812` and current `f6f90165`
contain identical `abilities.id=000001376_a1`, owned by DG Plagueburst Crawler
`000001376` and named exactly **Spore-laced Shock Waves**. Its body resolves the
mortal wounds after the mortar attacks. The English and Chinese p8 FAQ answers
reject damage recurring every turn, which agrees with the stored trigger. The
FAQ remains a scoped decision with zero canonical changes. The earlier
missing-carrier finding is superseded. The FAQ does not verify the whole ability
body, the community projection or a DSL encoding.

The current `2d5f53c78` reconciliation re-extracted **105 pages from six pinned
PDFs**, checked **101 literal slices** and accounted for **364 bilingual axes**.
All **80 canonical row decisions**, the four source-only Sororitas unit identities,
**36 Chinese groups** (32 present, four absent) and **80 DSL bindings** were checked
against the frozen evidence and the release copy. Only out-of-scope points JSON
and Plagueburst Crawler `000001376`'s Chinese display name differed among the
historical canonical snapshots. All 35 changed-row priors match exactly. The
[preparation test fixture](../../../tests/data/sororitas_deathguard_field_delta.json)
contains the sealed delta with LF line endings. The original files and approval
remain in `db_sources/official-field-audit-owned/completion-20261001/batch-parallel-sororitas-deathguard/`
under `iteration-02/` and `iteration-04/`.

On the isolated `f6f90165` copy, the existing reconciler reported **35 applied /
390 already / 0 inserted**. Replay reported **0 applied / 425 already** with
identical file bytes. A wrong last Catechism prior rolled back byte-for-byte.
Every original row and cell across **20 tables** was accounted for, with exactly
54 changed canonical cells and the declared 20 translation revision targets.
The historical cumulative envelopes share the same 255-proposal prefix. Combining
that prefix once with Daemons/Necrons and Sororitas/Death Guard and using the
[reviewed Sentinel anchor](2026-10-04-rule-chronology-acceptance.md#complete-retained-proposal-and-copied-application)
compiles **702 chains / 705 transitions**, including the 390 originals. This
was a compile check. The pair rehearsal and source receipts are in
`D:/Project/f-scratch/f5-sororitas-dg/pair-reconciliation-final.json`. The live release
DB retains SHA-256 `f6f901656e4fe70b2b94f965a1ea0e2ad79e8dfad5bd9867971533ffaae4ffe1`.

### Open for later F5 stages

- **Canonical storage.** The four Sororitas Leader→Support changes still lack
  exact stored ability carriers. The Retributor reroll's stored imperative is
  deferred against the source's optional wording. The FAQ decisions remain
  scoped to their literal answers.
- **Chinese projection.** Retain the Sororitas recipient, modal and FAQ gaps and
  the Death Guard Worldblight and Mortarion wording differences. The five
  CSM-labeled community snapshots under DG keys supply no DG wording authority.
  Three Sororitas community rows and the Death Guard Icon Bearer row are missing.
  Icon Bearer has two changed weapons. Both packs lack Chinese Legends counterparts.
- **DSL.** Blinding Radiance `000009038005` is the single enforced fingerprint
  mismatch after the proposed body change. Catechism and materialized Worldblight
  have changed bodies with existing empty `not_modeled` payloads. Their evidence
  is retained for the later DSL review.
- **Integration.** See the [consolidated ledger](#f53-consolidated-overlay-ledger)
  for the completed Thousand Sons/Agents preparation, the source check and the
  remaining full promotion rehearsal. The three blank CSM model keys and the
  Sentinel chronology are historical c7 failures. Main has the separately
  reviewed engine support and the compile check uses the explicit Sentinel anchor.

## November 28 — Thousand Sons and Imperial Agents reconciliation

**Preparation complete for this pair. Not promoted.** The numeric section above
stopped with 56 text, keyword and FAQ records open. Those decisions are now
complete. The decision files from `gnhf/objective-finish-onl-ce6398` are kept
read-only in
`db_sources/official-field-audit-owned/completion-20261001/batch-04-ts-ia-complete/final-04/`:
`finite-pair-decision-coverage.json`, `remaining-16-decision-ledger.json`,
`pair-delta-from-255.json` and `cumulative-provisional-revision.json`.
That branch's worktree was not modified. The coverage file still records
`independent_final_semantic_approval: false`, so the final promotion review
remains open.

| Overlay | Source records | Changed decisions | Guarded rows / cells | Pinned official source (Sept 30 frozen set) |
| --- | ---: | ---: | ---: | --- |
| Thousand Sons | 40 | 5 text/profile + 2 numeric groups | 37 / 43 | English Faction Pack v1.3, SHA-256 `5fdaea58…049a` |
| Imperial Agents | 20 | 2 text/keyword/profile + 2 numeric groups | 6 / 8 | English Faction Pack v1.2, SHA-256 `baa95417…6192` |
| **Pair** | **60** (56 decisions + 4 numeric groups) | **7 + 4** | **43 / 51** | `release-check-20260930/official/english-pdfs/` |

The pinned PDFs are the copies under
`db_sources/release-check-20260930/official/english-pdfs/`. The files with the
same names under `data/` are the September 13 releases. Do not use them to check
this ledger.

**Changed and guarded.**

- **Numeric slice (35 rows).**
  - Thousand Sons: 22 weapon profiles get S5: six Inferno bolt pistols, the
    Inferno boltgun, eight Inferno combi-bolters, six Inferno combi-weapons and
    the Rubric Marines close combat weapon. The six pistols also get AP -2.
  - Thousand Sons: 10 model Toughness values.
  - Imperial Agents: two Storm bolters get S5 AP -1, and Grey Knights
    Terminators get T6.
- **Imperial Agents.**
  - Corvus Blackstar: M becomes 14", and the AIRCRAFT keyword is removed, with
    no other keyword changes (p10).
  - Ensnaring Trap `000009758007`: the no-Charge-bonus clause is removed (p3).
- **Thousand Sons.**
  - Umbralefic Crystal `000010193004`: the description is replaced (p9).
  - Infernal Fusillade `000010206004`: costs 1CP (p9).
  - Unwavering Phalanx `000010206007`: the effect body changes (p9).
  - Twisted Mirage `000010202007`: 9" becomes 8" (p10).
  - Kairos's Infernal Gateway `000004123_w2`: A becomes D3+6 (p10). This was
    decided against the full profiles, and it is the only cell guarded on top of
    a unit with an earlier revision (2026-09-14).

**Decided without a patch.**

- **Unchanged or scoped (31 records).** The source agrees with the stored fields,
  within the scope recorded for each record.
- **Clarification only, no new field.** TS FAQ 01, 02 and 04–07, and one IA FAQ.
- **Source only, no carrier.**
  - `ia-amendment-12/14/18`: the structured leader roster or core ability carrier
    is missing.
  - `ts-amendment-19`: Rhino Firing Deck.
  - `ts-faq-03`: the leader carrier is missing.
- **Unresolved titles.** The candidate bodies agree, but these titles are not
  confirmed: `ia-amendment-16` (Dead Shot), `ts-amendment-21` (Aetherstride) and
  `ts-amendment-25/27/32`.
- **Unresolved body scope.** `ts-amendment-13`: Bray Lord's full body is not
  confirmed.

**Fixture and source metadata.** The sealed delta is the
[preparation test fixture](../../../tests/data/ts_agents_field_delta.json), stored
with LF line endings, SHA-256
`b2ef769ff185469a61d0e1b501d5fe251eebacd7036a5e7922875b82ed87014a`. It has 43
patches, 51 cells and 18 translation-revision targets, all at `source_date`
2026-09-30.

Eight rows that came from the remaining-decision ledger had no `title` or `kind`
in their source record. These were copied from rows that cite the same PDF
SHA-256. No values, pages or guards changed. With and without this fix, the
positive rehearsal database produces the same bytes.

`tests/test_ts_agents_field_preparation.py` tests:

- compilation separate from the active manifest
- exact apply and byte-identical replay
- rollback of a wrong late `000004123_w2` prior
- five literal official anchors read from the pinned PDFs
- the Corvus keyword set
- the Unwavering Phalanx fingerprint gate

**Rehearsal on a copy of the release DB.** The release copy was `f6f90165`.

| Check | Result |
| --- | --- |
| Compilation | 390 active chains, 433 combined |
| First apply | 43 applied, 390 already, 0 inserted |
| Replay | 0 applied, 433 already, file bytes identical |
| Positive copy | SHA-256 `fb31b56229251729bbaaeebb62b2e79f23cc80c8405d380fffd5d5063d57e7fe` |
| Translation revisions | All 18 units at `2026-09-30` |
| Late prior | A wrong final prior on `000004123_w2` raised `Official patch prior-value mismatch: weapons/{'id': '000004123_w2'}` and rolled back byte-for-byte |

All 43 `from` guards matched the release copy exactly. The live release DB still
has SHA-256 `f6f901656e4fe70b2b94f965a1ea0e2ad79e8dfad5bd9867971533ffaae4ffe1`.
The receipt is in `D:/Project/f-scratch/f5ts/rehearsal-receipt.json`.

Verification on the branch worktree: full native `tests/` run, 5,521 passed / 0 failed /
0 errors / 482 skipped (junit `db_sources/release-check-20260930/host/finish/F5/ts-agents/full.xml`).
All 482 skips report absent local assets (`db/wh40k.sqlite`, retained PDFs under `data/`,
generated wiki sections), because the worktree holds no gitignored assets. They are not a
zero-skip acceptance. All 11 F5.1/F5.2 preparation tests pass. `wiki_engine lint`: 0 errors /
1 warning / 711 info.

### Open for later F5 stages (Thousand Sons / Imperial Agents)

- **DSL.** Unwavering Phalanx `000010206007` is encoded with effects. Its
  provenance matches the old body and not the new one (new fingerprint
  `546c4717…7da3`), so it must be re-encoded before promotion. Four other
  changed entries have `not_modeled` payloads whose provenance matches neither
  body: `000009758007`, `000010206004`, `000010202007` and `000010193004`.
- **Chinese projection.** The Chinese findings from the numeric section still
  apply. The changed weapon rows without a Chinese fingerprint match stay in
  English. The new text bodies have no reviewed Chinese counterpart.
- **Canonical storage.** The source-only records and the unresolved titles and
  bodies listed above need a stored carrier or a confirmed title before they can
  change any field.
- **Integration.** All 13 preparation ledgers are accounted for in the
  [consolidated ledger](#f53-consolidated-overlay-ledger). The scoped
  [F5.4 literal review](#f54-literal-pdf-verification) is complete. The guarded
  full promotion rehearsal is open.
  The four historical c7 holds stay with their own factions: the three blank CSM
  model keys and the Sentinel `000000759` chronology.
