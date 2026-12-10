# December F5 stage and release gate

**Release decision: no-go for installation.** A copy-only candidate passed from
the published F6 predecessor. A publication package still needs a reviewed wiki
baseline and replay configuration that selects the December cache, selected
rules and coverage declaration together. The owner can approve this subset as
the scope for that package. Doing so would refresh official points across the
30 English faction pages and bring seven corroborated Imperial Agents rule rows
and the Aquila disclosure into scope. The other 300 dated F5 rule rows remain
separately reviewable. F6 is already installed and can operate independently.

## Source review

Games Workshop moved the points publication to its rules site on December 9.
The v1.7 snapshot includes all 30 faction pages, 3,699 point records and 335
detachment records. The copy converged for 1,271 unit comparisons, with zero
tier or context mismatches. It updates 325 unit price projections and 18
enhancement costs. The complete official ledger includes 18 unmatched unit
names and 98 unmatched enhancement contexts. These records establish prices.
Current bodies, keywords, roster legality and canonical carrier assignments
require separate evidence. The old 3,627-row ledger stays in the dated snapshot.
The existing Invader ATV mapping binds the published plural `INVADER ATVS` to
the reviewed generic identity and preserves chapter contexts in the ledger.
[Publisher announcement](https://www.warhammer-community.com/en-gb/articles/hinyh1uu/update-to-the-warhammer-40000-rules-site/)
· [Faction points](https://40k-rules.warhammer-community.com/en)

The December Imperial Agents v1.4 packs, pp. 3 and 8 in both languages,
reaffirm Ensnaring Trap, the Grey Knights Terminator Squad Toughness and Storm
Bolter changes, the Imperial Rhino Storm Bolter change, the Corvus Blackstar Move
and Aircraft keyword changes, and the Callidus Assassin Neural Shredder
keywords. These are seven exact rows and nine cells. The existing source
fingerprint already binds the Ensnaring Trap DSL entry, which projects as
`not_modeled`. The candidate records the Callidus weapon translation guard.
Other current Agents errata, including Strategic Commander and Tactical
Leader, are outside this field scope.
[English v1.4](https://assets.warhammer-community.com/eng_09-12_warhammer_40000_faction_pack_imperial_agents-a078mjjkhs-7aqwf9mpbr.pdf)
· [Chinese v1.4](https://assets.warhammer-community.com/chi_09-12_warhammer_40000_faction_pack_imperial_agents-qpzif1ip29-wwua4bpnwf.pdf)
· [December errata](https://40k-rules.warhammer-community.com/en/imperial-agents/updates)

The field register reconciles all 307 dated patch rows against the approved
F3 PDF dispositions and the December faction updates. It holds five directly
superseded rows, 12 Chaos Space Marines profile overlaps, and 283 other dated
rows pending a field-level carry-forward review. Direct conflicts include
Stealth Optimisation (two carriers), Dark Destiny, Reanimation Protocols and
Umbralefic Crystal. The new Custodes errata and preview and the Legends-only
replacement PDFs have separate F3/F4 dispositions. All 17 Custodes and five
Legends exclusion rows compare byte-for-byte with F6. The five historical
Legends price records are guarded against newly published matches. The
December ledger still records current Custodes prices independently.
[Official update log](https://40k-rules.warhammer-community.com/en/update-log)

## Aquila policy

Aquila Kill Team `000004174` remains in inventory with official 110/210 points
for five and ten models in both published contexts. The December packs omit
its card. The coverage declaration retains the stored card for historical
reference and displays **Current rule body unverified** in the datasheet,
web card and generated wiki. The body guard blocks calculations that require
verified profiles. The copy check found no lifecycle decision for Aquila.
[Official Agents points](https://40k-rules.warhammer-community.com/en/imperial-agents)
· [June card](https://assets.warhammer-community.com/eng_11-06_warhammer40000_faction_pack_imperial_agents-qhp2xzepry-gapdknla3x.pdf#page=6)

## Inputs and reproduction

Run `python -m db_compile.f5_december <new-dir> <retained-points-dir>
<retained-agents-en.pdf> <retained-agents-zh.pdf>` with the project Python, from
the review branch. The exporter binds the points manifest SHA-256
`bae847b6a25c5f35b7608579d21c4a0caa38a12b225551c0b163c119da4f8b75`
and the two PDF captures. It exports an explicit reconciliation envelope, the
December points cache and the Aquila coverage delta. The September and October
envelopes and all default DSL payloads remain available through the earlier
entry point. The default update entry point retains its existing behavior.

From the retained F6 copies, the reproduction script applies the explicit
envelope, synchronizes the v1.7 cache with the five historical protections,
applies the coverage delta and runs the default DSL projection. The script
checks every changed table, SQLite integrity, the 997-unit inventory, F6's
T’au aliases and detail ID `2904`, and both F17 ambiguity resolutions. It
renders and hashes 1,721 generated unit pages. The 1,716 changed pages are
listed in the scratch diff. These generated trees are the review baseline
for a later merge with the production wiki and corpus.

| Asset | F6 predecessor and rollback SHA-256 | December candidate SHA-256 |
| --- | --- | --- |
| SQLite | `7f6c9ec6f72cc538189f38c39a4838167212fe229ca93474b01a136e4938f58c` | `de7a738b7f62b50ba6bef29b9435f340efdd764fe307810f7c1767bfadf8f744` |
| Detail cache | `5b1fbe256a21862a5e33a20cfbfcef5cecea1c2df19800e99e0443abced46bdd` | `5b1fbe256a21862a5e33a20cfbfcef5cecea1c2df19800e99e0443abced46bdd` |
| MFM cache | `5ba6df9b5291c8fe2064e43eb3d94ee7aeb94b011fa44a8fda10276bf5712ef1` | `8ca734923eadb1db2aa58b5ea8194acb7fb81cf74084800316a2c697868bbfba` |

The existing F6 publication receipt binds the DB and detail cache. The
rehearsal additionally binds the retained November cache as the rollback
input. The archive detail-cache timestamp is `1790401785350573900` ns. Two
independent preparations reproduced the candidate bytes. The guarded copy
swap rejected a wrong predecessor and restored all three rollback hashes.
The coordinator's F6-only operation remains the last installation.
