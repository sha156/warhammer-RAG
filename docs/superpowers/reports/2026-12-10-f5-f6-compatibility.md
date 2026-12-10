# F5 and F6 copied release rehearsal

The December source review and proposed subset are recorded in the
[December F5 stage report](2026-12-10-f5-december-stage.md). The November
ledger and the wider overlays below document the historical compatibility run.

The coordinator published the existing F6 DB and detail-cache pair on
December 10. The promotion receipt `f6-20261210T120916Z-a9a9ef66/PROMOTION-RECEIPT.json`
records SHA-256 `7f6c9ec6f72cc538189f38c39a4838167212fe229ca93474b01a136e4938f58c`
for the database and `5b1fbe256a21862a5e33a20cfbfcef5cecea1c2df19800e99e0443abced46bdd`
for the cache. The scheduled task returned to Ready. F5, wiki, FAISS and
code stayed outside the maintenance scope.

The recommended sequence is now at its F6 checkpoint. A later, separately
approved F5 stage must start with that exact F6 pair and restore the reviewed
F5 envelope, its staged DSL directory and the F6 detail cache together.
Copying either older standalone database over the other would discard
reviewed rows. The F5 rollback target is the verified F6 pair.

The two restore orders converged to the exact union of the prior reviewed
candidates. The overlap was 13 identical historical T’au aliases. The
comparison covered all database tables, the 3,627-row November points ledger,
F6 source identity `2904`, its two Chinese weapon names, and F17's ambiguous
and qualified Repulsor and Strike aliases. All 307 approved F5 patch rows
reached their targets. The 17 superseded Custodes and five Legends history
rows remained unchanged. The two order arms have different SQLite file hashes
and identical logical rows. Repeating the selected restore made zero logical
changes. The scratch swap rejected a standalone F5 package on the F6
predecessor and proved rollback byte-identical for both file pairs.

## Explicit F5 inputs

From the worktree, use the project Python to run
`-m db_compile.f5_stage <new-scratch-directory>`. The command exports the
reviewed September and October overlays between the existing bootstrap and
Dreadherder revisions. It adds the three October DSL revisions in the exported
directory, with exact guards on the target default entries. The project's
default manifests and DSL inputs require no edits.

Use the exported `source-reconcile.json` and `dsl_payloads/` with an explicit,
offline restore. An authority rebuild that accepts a coverage plan can consume
`coverage-delta.json` as its `coverage_delta` after binding the November ledger,
the supported prior coverage state and the other staged inputs. The declaration
targets exactly the Aquila canonical identity and the existing ledger receipt.
Preserve the coverage metadata in subsequent rebuilds. A later ledger may
require a reviewed coverage provenance rebind.

## Aquila Kill Team

The December English and Chinese Imperial Agents packs omit the Aquila
datasheet. The December MFM v1.7 lists 110 points for five models and 210 for
ten, both in Imperial Agents and for the Imperium ally context. The English
pack's Legends section also omits it. The June GW datasheet is historical.
The owner ruled to retain the priced unit and stored card with an explicit
**Current rule body unverified** disclosure. The staged coverage declaration
retains the existing inventory and price data and presents the card for
historical reference. Current public points alone cannot establish the body
or eligibility. [English December pack](https://assets.warhammer-community.com/eng_09-12_warhammer_40000_faction_pack_imperial_agents-a078mjjkhs-7aqwf9mpbr.pdf)
· [Chinese December pack](https://assets.warhammer-community.com/chi_09-12_warhammer_40000_faction_pack_imperial_agents-qpzif1ip29-wwua4bpnwf.pdf)
· [GW December points](https://40k-rules.warhammer-community.com/en/imperial-agents)
· [June datasheet](https://assets.warhammer-community.com/eng_11-06_warhammer40000_faction_pack_imperial_agents-qhp2xzepry-gapdknla3x.pdf#page=6)

The combined candidate with Aquila's disclosure adds one coverage registry
row and one coverage history row. The copied-card check confirmed its
disclosure in the datasheet, web card and generated wiki page. The two price
tiers and stored body remain intact. The unsupported-body guard blocks
simulation from that stored body. The combined candidate requires separate
approval. It uses the retained November price ledger and the scoped
September and October edits. Games Workshop released a new balance update
December 9, so any later F5 production review must account for the changed
rules and points. [December balance update](https://www.warhammer-community.com/en-gb/articles/hinyh1uu/update-to-the-warhammer-40000-rules-site/)

## F6 source follow-up

The December official points and update pages, new Chinese T’au pack, and
targeted new Agents packs supplied no additional exact historical spellings,
Captain on Bike weapon names, or independently verifiable full Ork rule bodies
among the December 7 open items. The published points clarify some adjacent
facts. Gunwagon and Runtherd maintain their distinct prices, Dreadherder
remains 30, and Targetin’ Gizmos moves to 35. The December Orks errata for
Grab It is a distinct rule. The Space Marines update names Chaplain on Bike
and its twin bolt rifle. The previous 25 of 47 historical spelling count and
all four quarantine exclusions stand. [Orks points](https://40k-rules.warhammer-community.com/en/orks)
· [Orks updates](https://40k-rules.warhammer-community.com/en/orks/updates)
· [Chinese T’au pack](https://assets.warhammer-community.com/chi_09-12_warhammer_40000_faction_pack_tau_empire-vxehlrlggt-ht163a5nw1.pdf)
· [Chinese Space Marines updates](https://40k-rules.warhammer-community.com/zh/space-marines/updates)
