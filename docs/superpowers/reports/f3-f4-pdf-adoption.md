# F3 and F4 PDF adoption decisions

The 46 English catalogue changes comprise 26 revisions, 12 additions and eight removals. All 26 revisions have before-and-after English bodies. The seven withdrawn Faction Packs have retained old bodies. Only three have a directly evidenced Legends replacement, and that replacement covers Legends only. The eighth removal, Terrain Area Footprints, is the same Armageddon asset under a new listing. The two Custodes errata are verified, but both require current data carriers. The Guard preview is ready for source staging.

The comparison is against the catalogue baseline in the December 7 F3 item review. The December 1 observation, September reference files, printed effective dates and December 10 body retrievals have separate provenance. The scratch inventory records 139 distinct filenames and SHA-256 values. Eighty-nine files came from retained captures and 50 were obtained from the exact public asset URLs that the retained listings name. Twenty-eight changed listings have same-ID Chinese catalogue pairs. Seven older Chinese Faction Pack bodies also cover the withdrawn listings. A Chinese cover date or document version can differ from its English counterpart.

[Decision register with PDF URLs and hashes](/D:/Project/f-scratch/f4/source-adoption-20261210/decision-packet.csv) · [Full per-listing evidence and one-based page diffs](/D:/Project/f-scratch/f4/source-adoption-20261210/listing-body-diffs.json) · [PDF inventory and copies](/D:/Project/f-scratch/f4/source-adoption-20261210/inventory.json) · [Public retrieval receipts](/D:/Project/f-scratch/f4/source-adoption-20261210/download-receipts.jsonl) · [December 7 F3 item review](/D:/Project/f-scratch/f3/20261207T092658Z/integrated/REVIEW.md)

## Custodes first

### Faction Pack versus current sources

The historical Pack moved from EN v1.0 (20 June, 35 pages) through v1.1 (22 July, 35 pages) to v1.2 (30 September, 36 pages). At EN v1.2 pp. 29–32, the Orion and Ares cards lack the June `Frame` keyword, and the Ares Infernus Firebombs at p. 31 switches from a flyover trigger to a visible target at the end of the Movement phase. Those card changes were already present in v1.1. The September delta at EN pp. 35–36 adds the weapon change table, expands the two jetbike gun profiles, and limits the `Frame` addition there to the Rhino and Venerable Land Raider. Quicksilver Execution and the two FAQs move from p. 35 to p. 36. EN p. 35 gives the Vertus Hurricane Bolter S5 in the summary table and S4 in the full profile. Keep both anchors as a source conflict. In ZH the July v1.1 Rules Updates p. 9 becomes pp. 9–10 in v1.2. These are historical Pack citations. The current MFM separately lists Ares and Orion, and the public roster announcement assigns them to digital Imperial Armour.

| Historical Pack body | SHA-256 |
| --- | --- |
| EN June v1.0 | `e0865cb1f28d3b0623effda2fd2b38b9ba3811d9d79aa5841bb9f0843f2db3ce` |
| EN July v1.1 | `2bd44272dd4abb2c4e44b77ecb3bac55cb21d14f3be9312ee4ca2591b8112427` |
| EN September v1.2 | `251e919b0d12e7aa09fe15e9136fd6fd13040c76d1bfc751677fc02fba7b7a7a` |
| ZH July v1.1 | `16f63f3ca697b8160130672e0ff117f1b0a831e8cc65b9278afce87fd86910ca` |
| ZH September v1.2 | `3999fd1ac357e25e9fbe0c4f68854718d54ff1e6661d1ff4cc8d87ee9190360e` |

[EN v1.2 PDF](https://assets.warhammer-community.com/eng_30-09_wh40k_faction_pack_adeptus_custodes-xlscee8b1b-b1evo9u920.pdf) · [ZH v1.2 PDF](https://assets.warhammer-community.com/chi_30-09_wh40k_faction_pack_adeptus_custodes-xxexnhdzsw-xkwsjtza4q.pdf) · [Public roster](https://www.warhammer-community.com/en-gb/articles/axmsjwwa/new-custodes-what-you-need-to-know/)

### Printed corrections and carrier decisions

Both corrections are on p. 1 of the official EN and ZH v1.0 Printed Product Updates. EN SHA-256 is `1adb1ccfde5c11b2e521a6cbe740095ecf3340954c8b1fbfd19f09876afa2357` and ZH SHA-256 is `2394a43b3099d595c88c5c996a5a3f4e3eaabc8c3c7ae74b3cd01875eaf86482`. October 14 is the listing date. The PDFs give no effective date. The separate preparation at `642e37a24` already pins these pages and emits the two blocked candidates.

- **Auric Champions, Superior Creation.** The correction supports returning the model with three wounds and a once-per-battle-per-army limit. Current MFM ordinal 4 confirms 30 points. The same page lists **Inspirational Exemplar** at 10 points (ordinal 2) and **Shroud of the Hidden Blade** at 20 (ordinal 3). The copied F3 and F4-history databases store the older *Inspirational Exemplar* at `000008930003` and *Martial Philosopher* at `000008930004`. The current mirror assigns those IDs to *Superior Creation* and *Inspirational Exemplar*, respectively (lines 28 and 32). The current Exemplar body requires its own source even though the title and price carry forward. Both ID assignments would collide. The stored parent `000000863` still has the older *Assemblage of Might*. Keep the historical Lions of the Emperor *Superior Creation* `000009987002`, 25 points, separately. Its full-wounds version is at EN/ZH historical Pack p. 5, and the mirror's current *Lightning Descent* also reuses that ID. Stage the official correction and current price under the exact scoped title. A current canonical enhancement carrier requires an authorized parent and an identity rule that preserves all three historical meanings.
- **Shield-Captain on Dawneagle Jetbike, `000001449`.** The bilingual correction adds *Leader* to Core Abilities. The current official MFM card's Leader section gives *Vertus Praetors* and *Gyrfalcon Jetbike Sodality*. In both copies, the stored 10e-linked Dawneagle has an empty Leader footer and no owned Leader row. Vertus `000001454` exists, Gyrfalcon `000004257` is absent, and there is no attachment table. Stage the Leader correction and attachment names as an evidence record. A current canonical carrier requires the authorized 11e Dawneagle and Gyrfalcon cards, confirmation of the current Vertus identity, and an approved representation for attachment edges. Earlier Pack p. 35 supplies historical ranged/profile amendments. The Gyrfalcon community model-name error at `Datasheets_models.csv:1641` remains excluded from the projection.

[EN Printed Product Update](https://assets.warhammer-community.com/eng_14-10_wh40k_printed_product_updates_adeptus_custodes_updates-fmj4bdwwhh-0qshh8eauk.pdf) · [ZH Printed Product Update](https://assets.warhammer-community.com/chi_14-10_wh40k_printed_product_updates_adeptus_custodes_updates-1fv0izscjd-piibatycec.pdf) · [MFM Custodes](https://mfm.warhammer-community.com/en/adeptus-custodes) · [Copied carrier comparison](/D:/Project/f-scratch/f4/source-adoption-20261210/copy-carrier-comparison.json) · [Existing errata verification](/D:/Project/f-scratch/f4/printed-errata-20261210/verification.json)

### One preview staging candidate

Custodian Guard Sodality has a public English GW image with the profile, the two Guardian Spear weapon lines, three-model composition, Vexilla option, ability references and keyword blocks. The opt-in command stages the reviewed transcription with distinct source references. It reads MFM ordinals 51–52 for 240/270 points for three models, verifies those rows against the promoted MFM cache, and binds community mirror line 25 for the candidate ID `000004251`. The output uses the `official_public_preview` label and `ready_to_apply: false`. Its effective date is unverified. The prior `000000882` card stays historical for this decision. The existing split ruling also needs Sentinel Guard Sodality `000004255`. Both successors need to be present before projecting that lifecycle relationship. No current unit, price, alias or simulator import follows from this receipt. The public Telemon and Trajann image excerpts and Aquilan Shield/Dread Host spread remain scoped preview references for their own cards and pp. 94–95.

Telemon and Trajann are existing identities. Their preview images support their respective profiles, weapons, ability boxes and listed composition. Trajann's image shows Leader in Core Abilities and provides no attachment panel. The spread labels Aquilan Shield and Dread Host as Unique: Shield Host and covers their named rules, favoured ka’tah, enhancements and stratagems. These previews supply citations for those particular fields. A current-card overwrite would need the final revision and exact carrier mapping.

[Official Guard, Telemon and Trajann previews](https://www.warhammer-community.com/en-gb/articles/2xxurx9j/first-look-adeptus-custodes-datasheets/) · [Official detachment preview](https://www.warhammer-community.com/en-gb/articles/joz5iubm/your-first-look-at-13-new-adeptus-custodes-detachments/) · [Guard receipt](/D:/Project/f-scratch/f4/source-adoption-20261210/guard-preview/custodian-guard-sodality-preview.json) · [Merged F4 source audit](f4-custodes-sources.md)

## Decision register

Page numbers refer to physical PDF pages. Each row's exact previous and proposed asset identity, full digest, alternate September comparator and available Chinese match are keyed by the same number in the evidence file. The anchors below identify the material changes that drive the decision. Extracted text equality covers text and order after whitespace normalization. Graphics were inspected for the illustrated terrain and assembly samples.

| # | English listing | Body evidence | Recommended disposition |
| --- | --- | --- | --- |
| 01 | Adeptus Custodes | EN/ZH Printed Product Updates v1.0 p. 1 adds the Superior Creation and Leader corrections. | Retain as current scoped errata. Reuse the two blocked receipts described above. |
| 02 | Armageddon | Same official URL and three-page artwork as #41. | Record the listing rename as a single terrain reference. |
| 03 | Battlefields: Armageddon instructions | P. 1 multilingual cover, p. 2 assembly guidance, p. 19 illustrated component/assembly reference. The same asset was listed in September. | Keep as a product instruction reference outside the gameplay corpus. |
| 04 | Blood Angels legends | v1.2 p. 1 explicitly removes non-Legends content. September mixed Pack pp. 11–30 align with Legends pp. 2–21 by extracted text. | Adopt as Legends only. Preserve #15 as historical. |
| 05 | Dark Angels legends | v1.3 p. 1 removes non-Legends content. September mixed Pack pp. 12–17 align with Legends pp. 2–7. | Adopt as Legends only. Preserve #19 as historical. |
| 06 | Death World Jungle | Printable terrain footprint artwork pp. 1–3 with jungle surface markings. | Keep as a terrain asset. |
| 07 | Death World Snow | Printable terrain footprint artwork pp. 1–3 with snow surface markings. | Keep as a terrain asset. |
| 08 | Faction Pack: Adepta Sororitas | EN v1.0 → v1.4. Versus v1.3, EN pp. 13–14 move Desperate for Redemption's timing to the Command phase and carry the Devout Fanaticism block across pages. ZH p. 13 retains both timing phrases, and p. 14 changes the Triumph of Saint Katherine timing. | Reuse F5.4/F5.5 field review. Keep the EN and ZH timing evidence distinct. |
| 09 | Faction Pack: Adeptus Custodes | EN v1.0 → v1.2, pp. 29–32 and 35–36. ZH v1.1 p. 9 → v1.2 pp. 9–10. | Retain the older Pack lineage with historical labels. Use current source scope for future card changes. |
| 10 | Faction Pack: Adeptus Mechanicus | EN v1.0 → v1.4. Versus v1.3, EN pp. 4 and 8 change Cyber-Static Canticles eligibility and Eradication Protocols timing/effects. P. 19 adds the Thulia Ghuld FAQ. ZH pp. 4, 8, 18–19 differ versus its prior capture. | Reuse F5.4/F5.5 scoped evidence. Review any previously unbound fields against their exact carriers. |
| 11 | Faction Pack: Adeptus Titanicus | EN v1.0 → v1.1 pp. 1–2. Towering Example gains the Take and Hold disposition alongside editorial lore changes. | Adopt the explicit army-rule revision as an EN reference. |
| 12 | Faction Pack: Aeldari | EN v1.0 → v1.4 expands card coverage, including EN pp. 12–15 and 26–29. Versus v1.3, EN pp. 30 and 32 revise Sudden Strike/first-turn ingress and add the Windrider FAQ. ZH pp. 26 and 28 cover the same changes. | Stage the scoped October rule changes. Verify canonical card coverage separately from the old Pack. |
| 13 | Faction Pack: Astra Militarum | EN v1.0 → v1.3 changes card coverage. EN v1.2 → v1.3 pp. 15–22 adds Officer/Frame in named keyword blocks and pp. 86–87 removes Frame from Legends Sentinel Powerlifter. ZH Dec listing matches the September revision bytes. | Reuse the September field ledger with explicit matched-play/Legends scope. |
| 14 | Faction Pack: Black Templars | Old EN v1.0 and July v1.1 pp. 1–5 contain detachments and rules updates. December listing absent. | Keep historic Pack. Hold current replacement pending evidence. |
| 15 | Faction Pack: Blood Angels | June EN v1.0 and July v1.1 survive. July pp. 2–10 are outside the later Legends body. | Mark mixed Pack historical. Adopt #04 for Legends coverage only. |
| 16 | Faction Pack: Chaos Daemons | EN v1.0 → v1.2. Versus v1.1, EN p. 120 changes a 1CP cost to 2CP and p. 130 replaces Thieves of Pain with Rapturous Agony. Also lines shift among enhancement pages. | Reuse September ledger and pinned ZH v1.2. Keep the replaced stratagem identity historical. |
| 17 | Faction Pack: Chaos Knights | EN v1.0 → v1.2 pp. 25–26 adds Storm of Darkness timing/effects and the Ruinator's Darkflame Lance update. ZH v1.2 retained. | Adopt as scoped rules and weapon evidence. Keep historical profile link. |
| 18 | Faction Pack: Chaos Space Marines | EN v1.0 → v1.3. Versus v1.2, pp. 17 and 23–35 change weapon lines, pp. 37–39 revise update text including Vashtorr. ZH v1.3 retained. | Reuse September overlay and preserve fields outside reviewed mappings. |
| 19 | Faction Pack: Dark Angels | June EN v1.0 and August v1.2 survive. August pp. 2–11 are outside the later Legends body. | Mark mixed Pack historical. Adopt #05 for Legends coverage only. |
| 20 | Faction Pack: Death Guard | EN v1.0 → v1.3 pp. 7–8 changes weapon lines and Mortarion's Inflamed Reprisal. Both December bodies match the September capture. | Reuse the F5.5/Death Guard evidence and avoid a duplicate import. |
| 21 | Faction Pack: Deathwatch | EN v1.0 28 pp., cover contents p. 1. Official ZH historical body retained. December listing absent. | Keep historic Pack. Hold current replacement pending evidence. |
| 22 | Faction Pack: Drukhari | EN v1.0 → v1.2 pp. 7–8 revises the army rules section and adds Venom Aerialists text. Shifted Legends pp. 9–14 lose Frame on three cards. | Stage rule and keyword sources with separate modes. Retain the v1.2 ZH reference. |
| 23 | Faction Pack: Emperor's Children | EN v1.0 → v1.3. Versus v1.2, EN p. 3 changes Frantic Focus from a Strength bonus to a Battleline Sustained Hits effect. EN pp. 9–10 revise stratagem/datasheet updates. | Reuse reviewed September field mappings and record ZH's different printed date. |
| 24 | Faction Pack: Genestealer Cults | EN v1.0 → v1.1 pp. 7–8 changes Cult Ambush exclusions and stratagem timings/distances. ZH v1.1 retained. | Adopt as scoped army-rule and stratagem evidence. |
| 25 | Faction Pack: Grey Knights | EN v1.0 → v1.2. Since v1.1, EN pp. 9–10 change toughness/weapon profiles, Voldus, Stormraven and a Sigil FAQ. Shifted Legends pp. 13–14 add Frame to the Relic Razorback. ZH v1.2 retained. | Reuse the verified September amendment ledger with its mode labels. |
| 26 | Faction Pack: Imperial Agents | EN v1.0 → v1.3. Compared with v1.2, EN/ZH pp. 6–7 Aquila removed, old pp. 10–11 → new pp. 8–9 include Neural Shredder, Immolator and Vindicare changes. | Owner decision preserves Aquila `000004174`, official current MFM tiers and the EN/ZH historical card. Current Aquila rule body is unverified. F5 owns newer scoped evidence and the other Imperial Agents fields. |
| 27 | Faction Pack: Imperial Knights | EN v1.0 → v1.2 p. 5 changes Freeblade Company enhancement text, and p. 27 adds Dauntless Defenders marker/defensive-line rules. | Adopt as scoped detachment/enhancement evidence. |
| 28 | Faction Pack: Leagues of Votann | EN v1.0 → v1.2. Compared with v1.1, EN/ZH p. 11 changes a transport stratagem trigger, Dêlvewerke Navigator and the Arkanyst Evaluator FAQ. | Stage October p. 11 fields with their exact owners. |
| 29 | Faction Pack: Necrons | EN v1.0 → v1.3. Compared with v1.2, EN pp. 32–35 add Frame to Seraptek and Gauss Pylon. ZH remains v1.2. | Reuse EN keyword evidence. Keep ZH separately versioned. |
| 30 | Faction Pack: Orks | EN v1.0 85 pp., cover contents p. 1. Official ZH historical body retained. December listing absent. | Keep historic Pack. Current F6 prices establish pricing only. |
| 31 | Faction Pack: Space Marines | EN v1.0 217 pp. and v1.2 219 pp., cover contents p. 1. #39 contains only targeted Codex corrections. | Keep historic mixed Pack. Adopt #39's corrections within their own scope. |
| 32 | Faction Pack: Space Wolves | June EN v1.0 and August v1.2 survive. August pp. 2–9 are outside the later Legends body. | Mark mixed Pack historical. Adopt #40 for Legends coverage only. |
| 33 | Faction Pack: T'au Empire | EN v1.0 → v1.2 pp. 13–16 and 21–58 remove Frame on specified Imperial Armour/Legends cards. P. 19 changes Strike Swiftly. ZH remains v1.1. | Stage scoped English updates and keep the older ZH version label. |
| 34 | Faction Pack: Thousand Sons | EN v1.0 → v1.3. Versus v1.2, EN pp. 9–11 change stratagem cost/effects, toughness and weapon lines. ZH v1.3 retained. | Reuse the September literal ledger with separate stratagem and profile scope. |
| 35 | Faction Pack: Tyranids | EN v1.0 → v1.3. Compared with v1.2, EN p. 21 and ZH p. 17 add the Biovore Seed Spore Mines hidden-status FAQ. | Stage that FAQ under v1.3. |
| 36 | Faction Pack: World Eaters | EN v1.0 → v1.3. Compared with v1.2, EN pp. 7–8 changes Relentless Rage, profiles and named abilities. ZH v1.3 retained. | Reuse F13 and the copied World Eaters wiki handoff. |
| 37 | Imperial World | Printable industrial-terrain footprint artwork pp. 1–3. | Keep as a terrain asset. |
| 38 | Maelstrom World | Printable rust-toned footprint artwork pp. 1–3. | Keep as a terrain asset. |
| 39 | Space Marines | EN/ZH v1.1 p. 1 gives Titus healing/Strength, Feirros and Techmarine Lone Operative, and Shrike and Terminator Librarian keyword changes. | Adopt as scoped Codex errata evidence. Bind each exact current card before field projection. |
| 40 | Space Wolves legends | v1.3 p. 1 removes non-Legends content. September mixed Pack pp. 10–45 align with Legends pp. 2–37. | Adopt as Legends only. Preserve #32 as historical. |
| 41 | Terrain Area Footprints | Removed title and #02 share one official URL. The retained Armageddon body has three illustrated pages. | Replace the catalogue title reference with #02 and retain a single asset. |
| 42 | Universal Rules Updates | EN/ZH v1.1 p. 1 applies to stratagem discounts/reuse, targeting distance, returned units and disembark move types. Both were already listed in September under their exact locale URLs. | Adopt as universal rules guidance and retain the v1.1 citation. |
| 43 | Warhammer Dominatus - Event Companion | EN v1.0 → v1.1 p. 1 adds the non-Core CP cap. ZH p. 1 has the updated section. | Adopt for Dominatus event mode. |
| 44 | Warhammer Doubles - Event Companion | EN v1.0 → v1.1 p. 2 adds a recommended sequential layout rotation, with layout procedure present in ZH p. 2. | Adopt for Doubles event mode. |
| 45 | Warhammer Event Companion | EN October vs previous body pp. 7, 54 and 83 revises layout guidance and the Wazbom Blastajet base size from 150×95 mm to 120×92 mm. ZH has matching page loci. | Adopt as event/layout and base-size reference after field review. |
| 46 | Warhammer Teams - Event Companion | EN p. 1 adds a non-Core CP cap, p. 2 replaces pairing-based attacker/defender assignment with a roll-off. ZH pp. 1–2 carry both sections. | Adopt for Teams event mode. |

## Owner source requests

1. **Resolved titles and unresolved bodies for the eleven Custodes gaps.** Supply the final official 11e Custodian Guard Sodality card and its official ZH localization if available. Supply the full profile/card pages for Aquilon Terminators with Solarite Power Gauntlets, Aquilon Terminators with Solarite Power Talons, Caladius Annihilator Grav-Tank, Gyrfalcon Jetbike Sodality, Sentinel Guard Sodality, Venatari with Kinetic Destroyers, Venatari with Verutum Lances, Prosecutor Squad, Vigilator Squad and Witchseeker Squad. Include the profile, weapon, composition, options, keywords and attachment panels for each applicable card and edition/revision evidence. Their page numbers are unavailable without the final book or app body. MFM establishes official prices for these titles. The ten other new numerical profiles remain community-mirror-only.
2. **Current Auric Champions.** Supply the authorized current detachment rule and enhancement pages, including both *Superior Creation* and *Inspirational Exemplar*, plus *Martial Philosopher*'s historical disposition if supported. To resolve reused `000009987002`, include the current Lions of the Emperor *Lightning Descent* page. The owner needs to approve a versioned identity mapping preserving the three historical stored IDs. Both Printed Product Update p. 1 corrections are already available in EN/ZH.
3. **Current Dawneagle attachment carriers.** Supply the current official Dawneagle full card including Core Abilities and Leader panel, current Vertus and Gyrfalcon cards, and their official localized names/cards where available. Specify the authorized attachment projection before changing existing stored identity. Current MFM already verifies the two attachment names and their separately scoped points.
4. **Custodes scope and historical ambiguities.** Supply the current official digital Imperial Armour pages for Orion and Ares, the official Legends sheets for the named roster moves, and the current Boarding Actions rules and mode precedences if in scope. Supply the controlling current Vertus Hurricane Bolter profile or official clarification of historical Pack EN p. 35's contradictory S values. Confirm the current Codex/app effective revision and material licensed for derived content.
5. **Withdrawn Pack successors and translations.** For #14, #21, #30 and #31, supply the authorized current matched-play replacement or explicit scope/withdrawal notice. For #15, #19, #32 the EN Legends replacement is verified. The current non-Legends sections and any corresponding official ZH Legends bodies remain open. Supply the official ZH Titanicus rule page and any newer localized Necrons and T’au pages if bilingual revision parity is required. To resolve Sororitas #08's mixed Command-phase/battle-round wording, supply the corrected ZH Desperate for Redemption entry or an official clarification. For Aquila, supply the controlling current EN/ZH datasheet. The owner has ruled on preservation of the unit and its official price, and the October Pack removal and current MFM retention are both evidenced.
6. **Downstream adoption scope.** For newly reviewed non-Custodes rules supply any required carrier mapping decisions, precedence where versions conflict and owner approval for the selected PDF/retrieval rules. Same-URL historical comparisons use the retained bytes. An earlier body is necessary for any claimed content change in additions that lack an earlier source, including a comparison against Space Marines Printed Product Updates v1.0 if requested.

## Verification and integration

The local Git baseline was `b3915e8f7`, confirmed against the remote branch. The read-through used #118 `a7989056f`, #119 `0e6936477`, #120 `599206f76` and the separate printed-errata branch at `642e37a24`. The report does not assume the open branches' changes are in main. Two copied SQLite baselines passed integrity checks and kept their hashes. Their stored Custodes carrier inventory was identical for this slice. Nine previously accepted #120 decisions remain to be integrated through that branch with their existing history semantics: four Legends and five successor-unproven. Labels for future retrieval should distinguish **historical Pack**, **Legends only**, **successor unproven**, **official public preview**, **current MFM points**, **current scoped printed errata**, and **community mirror identity**.

The targeted preview, source-audit and lifecycle suites passed **26 tests**. The new verifier reads five exact copies in the supplied scratch directory and exclusively creates a new receipt there. It verifies drift rejection for every input, refusal to replace an existing receipt and byte-identical replay. From the checkout root, with copies of `guard.jpg`, `article-2.html`, `adeptus-custodes.html` and `Datasheets.csv` from Slice A and `mfm_points.json` from the installed-baseline copy:

```powershell
$Py = 'D:/Project/py/RAG/.venv/Scripts/python.exe'
$env:F4_CUSTODIAN_GUARD_STAGE = 'D:/Project/f-scratch/f4/source-adoption-20261210/guard-preview'
& $Py -B -m pytest -q -p no:cacheprovider tests/integration/f4_custodian_guard_preview.py tests/test_f4_custodes_sources.py tests/test_custodes_lifecycle.py
```

Invoke `scripts/stage_f4_custodian_guard_preview.py --stage` with a fresh input directory to produce another receipt. The existing F3 rehearsal showed the 3,403-entry candidate FAISS index with 1,127 Black Library documents and the copied wiki handoffs. Those receipts remain the integration baseline. A later adoption can regenerate only affected scoped wiki pages with their source labels, compare the diff on copies, and verify that historical material stays out of current retrieval. The scratch work in this slice did not require a new wiki build, FAISS rebuild, live benchmark or scheduler run.

[Packet verification](/D:/Project/f-scratch/f4/source-adoption-20261210/verification.json) · [Focused JUnit](/D:/Project/f-scratch/f4/source-adoption-20261210/focused.xml) · [F3 copied wiki replay](/D:/Project/f-scratch/f3/wiki-handoff-replay-t3-c5ba9dbd/clean-replay.log) · [F3 copied index check](/D:/Project/f-scratch/f3/20261207T092658Z/integrated/vector-refresh-verification.txt) · [F4 history acceptance](/D:/f4i-a5fa6fe2-20261210/REPORT.md)

## Approved staging on copies

The stage verifies the pinned decision packet and all 139 retained PDF bodies, then materializes a new standalone corpus under the scratch directory. Each listing records its disposition, archived old and new sources and locale-specific output counts. The archive preserves the PDF bytes, original scope and printed version or effective date where available. The original page diffs remain alongside the decisions. Default keyword search selects only general rules in the requested language. Historical Packs, Legends, Imperial Armour, matched-play excerpts, errata, points, previews and each event mode require explicit selection before BM25 scoring. Querying an event mode selects that mode alone.

| Search scope | EN | ZH |
| --- | ---: | ---: |
| General rules | 1 | 1 |
| Historical Packs and Aquila card | 466 | 159 |
| Legends | 70 | 0 |
| Scoped matched play | 15 | 13 |
| Imperial Armour | 2 | 0 |
| Errata and separately tagged official Leader-panel evidence | 6 | 5 |
| Points | 3 | 0 |
| Public preview | 1 | 0 |
| Event companions, across four modes | 6 | 6 |
| **Total** | **570** | **184** |

The 754 query documents come from 51 PDFs and supplemental evidence. Two image-only Deathwatch p. 7 bodies remain available in the archive. Six reference listings (02, 03, 06, 07, 37, 38), eleven reuse listings (08, 10, 13, 16, 18, 20, 23, 25, 29, 34, 36), and the Armageddon alias (41) produce zero query documents. The affected excerpts cover reviewed changes. The archive carries the surrounding pages and earlier revisions. The Imperial Knights *Run Them Through!* target differs between EN p. 27 and ZH p. 9. Votann's Hekaton transport requirement differs between locales at p. 11. The Space Marines Eradicator weapon update is present only on ZH p. 1. Those fields remain unbound pending official clarification or authorized current card mapping.

Aquila's F3 identity binds to the frozen DB copy. MFM primary ordinals 20–21 give 110 points for five models and 210 points for ten models. Allied ordinals 57–58 carry the same prices in their own section. The prior v1.2 EN/ZH card is searchable in history at pp. 6–7. Guard is searchable as an official public preview, with official prices in points and the community-mirror candidate ID confined to the receipt and manifest. Auric and Dawneagle have searchable corrections and MFM evidence. Their current canonical carriers remain blocked. The stage inserts zero current cards and zero mirror-only numerical profiles.

Run from the checkout root. `dry-run` verifies and calculates the prospective manifest. `stage` requires a fresh scratch destination and publishes it after successful verification. A failed stage leaves the destination absent. The query command consumes an explicitly selected bundle.

```powershell
$Py = 'D:/Project/py/RAG/.venv/Scripts/python.exe'
$Packet = 'D:/Project/f-scratch/f4/source-adoption-20261210'
$Inputs = @(
    '--evidence', $Packet,
    '--agents-mfm', 'D:/Project/f-scratch/f3/answer-quality-20261210/mfm-nov29/imperial-agents.html',
    '--errata-receipt', 'D:/Project/f-scratch/f4/printed-errata-20261210/stage/custodes-printed-errata.json'
)
& $Py -B -m scripts.stage_f3_f4_source_adoption dry-run @Inputs
& $Py -B -m scripts.stage_f3_f4_source_adoption stage @Inputs --output "$Packet/replay"
& $Py -B -m scripts.stage_f3_f4_source_adoption query --bundle "$Packet/replay" --locale en --scope points --listing 26 'Aquila Kill Team'
& $Py -B -m scripts.stage_f3_f4_source_adoption query --bundle "$Packet/replay" --locale zh --scope history --listing 26 '天鹰杀戮小队'
```

One proposed integration is to feed the verified bundle selector into the existing copied F3 retrieval rehearsal, with locale and scope selection before ranking. Use the packet's exact same-asset and replacement mappings to avoid duplicate citations. Keep pricing and history independently selectable. A copied wiki replay can use affected verified excerpts and their labels after the relevant carrier and precedence decisions. The standalone BM25 query provides the copy acceptance for this stage. The earlier F3 wiki and FAISS rehearsals remain the comparison baseline. Any runtime routing, index replacement, or canonical import requires its own review.

The original run passed 90 focused tests and verified seven command-line queries. The final 20-test source-staging run rechecked the original inputs and archive hashes, the query scopes and the drift failures. The checkout policy uses LF line endings. The replay matches the saved manifest apart from the policy file hash, with identical policy content after line-ending normalization and identical corpus bytes.

[Staged per-listing manifest](/D:/Project/f-scratch/f4/source-adoption-20261210/approved-stage-v1/adoption-manifest.json) · [Stage receipt](/D:/Project/f-scratch/f4/source-adoption-20261210/approved-stage-v1-receipt.json) · [Query and frozen-copy verification](/D:/Project/f-scratch/f4/source-adoption-20261210/approved-stage-v1-query-verification.json) · [Original focused JUnit](/D:/Project/f-scratch/f4/source-adoption-20261210/approved-stage-v1-focused.xml) · [Final source-staging JUnit](/D:/Project/f-scratch/f4/source-adoption-20261210/approved-stage-v1-resume-final-focused.xml)
