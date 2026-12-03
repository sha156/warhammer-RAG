# F4 Custodes source audit

Slice A · 2 December 2026 · re-pinned against the 3 December F3 promotion

## Post-F3 re-pin

The installed SQLite SHA-256 matches the F3 promotion receipt (`d676a56611e195e1b7075000e3b38ea3781fe136414c8d1a92057b0f3cda662b`). A read-only comparison with the receipt's F12 backup found the same 13 matched-play membership losses, taking Custodes from 31 to 18 active IDs. There were zero additions. All 13 historical rows remain, and all 11 gap titles are still absent.

The Praesidium Shield context is the one changed finding. The installed cache now agrees with the retained MFM bytes for all 97 price rows and all 13 detachment cards. Ordinal 66 shows `WARGEAR OPTIONS`, `per Praesidium Shield`, 25 points in both the cache and the installed SQLite ledger. This resolves the discrepancy recorded below for the earlier F3 trial.

The 11 reported gaps resolve to ten `verified` English mirror joins and one `conflict`. The 13 reported retirements resolve to four `verified` moves out of matched play into Legends, four `conflict` cases with evidence of roster continuity and five `no_evidence` cases for the exact old identity. These are coverage findings. Canonical IDs, lifecycle decisions and publication scope still require owner review.

## Sources and authority

| Evidence | Scope and limits |
| --- | --- |
| Oct 3 MFM and F12 SQLite inventory | Historical prices and IDs. The base is SQLite SHA-256 `ee24511401ce92bf6feebafb03de172a02a1b210ec38ea12e8332cd66ac0646d`. The local extract preserves historical ownership and page references. Audit replay reads the extract. |
| F3 Downloads triage and retained trial | The trial shows 13 Custodes ID removals from the current-price set and no additions. This establishes the local membership delta, with retirement classified independently. Trial DB SHA-256 `76275221dad963eb5306fa22f2c6f0909ce43a5ba1fc6dfce7089a055e0042bb`. Re-pin against the actual F3 promotion receipt before relying on the trial for release. |
| GW MFM | Raw default matched-play page and retained staged cache bind to `422daaadb1f1fb2d0000201a23fbdcbd101b69efaff5c31781818fd4bb3469db`. The Oct 3 raw page has a separate cache binding `f2a39ac11e1b24590f2ea0a042f2754c69c195dd80be736112537190242df328`. MFM covers roster titles, points, DP, dispositions and the displayed Leader attachments. Its effective date is unknown. [MFM Custodes](https://mfm.warhammer-community.com/en/adeptus-custodes) |
| Wahapedia | The 11e mirror identifies App v2.8.1, October 2026. `Last_update.csv:2` gives `2026-12-01 20:06:33` without a timezone. The pinned 10e export preserves earlier mirror evidence and has a separate revision. The 11e export supports exact English joins but its bodies are community-mirror evidence. [11e data export](https://wahapedia.ru/wh40k11ed/the-rules/data-export/) · [11e faction](https://wahapedia.ru/wh40k11ed/factions/adeptus-custodes/) |
| GW Faction Packs | Historical English v1.1 is retained with SHA-256 `2bd44272dd4abb2c4e44b77ecb3bac55cb21d14f3be9312ee4ca2591b8112427`. The v1.2 catalogue date is 30 September 2026. English pp. 9–34 give historical cards, pp. 35–36 give updates and FAQs. The v1.2 English and Chinese PDFs are pinned separately. The relationship between the Pack and the Codex still needs a scope and precedence ruling. [English v1.2](https://assets.warhammer-community.com/eng_30-09_wh40k_faction_pack_adeptus_custodes-xlscee8b1b-b1evo9u920.pdf) · [Chinese v1.2](https://assets.warhammer-community.com/chi_30-09_wh40k_faction_pack_adeptus_custodes-xxexnhdzsw-xkwsjtza4q.pdf) |
| GW Printed Product Updates | F5.4 supplies the English and Chinese v1.0 page 1 corrections. The PDFs are undated. 14 October 2026 is a catalogue date. English SHA-256 `1adb1ccfde5c11b2e521a6cbe740095ecf3340954c8b1fbfd19f09876afa2357`. Chinese SHA-256 `2394a43b3099d595c88c5c996a5a3f4e3eaabc8c3c7ae74b3cd01875eaf86482`. [English](https://assets.warhammer-community.com/eng_14-10_wh40k_printed_product_updates_adeptus_custodes_updates-fmj4bdwwhh-0qshh8eauk.pdf) · [Chinese](https://assets.warhammer-community.com/chi_14-10_wh40k_printed_product_updates_adeptus_custodes_updates-1fv0izscjd-piibatycec.pdf) |
| GW public previews | The roster article supports 27 Codex titles, two digital Imperial Armour titles and explicit Legends moves. The datasheet, detachment and army-rule previews cover selected bodies and may predate later changes. The public spread gives Aquilan Shield and Dread Host on pp. 94–95. [Roster](https://www.warhammer-community.com/en-gb/articles/axmsjwwa/new-custodes-what-you-need-to-know/) · [Datasheets](https://www.warhammer-community.com/en-gb/articles/2xxurx9j/first-look-adeptus-custodes-datasheets/) · [Detachments](https://www.warhammer-community.com/en-gb/articles/joz5iubm/your-first-look-at-13-new-adeptus-custodes-detachments/) · [Army rules](https://www.warhammer-community.com/en-gb/articles/vygelghy/new-army-rules-from-codex-adeptus-custodes/) |
| Full official sources | `no_evidence` for complete legally accessible current EN/ZH Codex or app bodies, directly verified digital Imperial Armour and Legends bodies, and current official Boarding Actions rules. Public previews and the two corrections have narrower scope. |

## Eleven reported datasheet gaps

Every row is an exact matched-play title with no same-title card in the frozen prior. `verified` means the retained mirror has a uniquely owned card body and both directions of the title/tier/model/price join agree with MFM. It does not certify each current official body. Raw CSV locators are physical start lines and MFM ordinals are zero-based.

| Reported title | Status | 11e mirror ID and `Datasheets.csv` line | MFM ordinals and notes |
| --- | --- | --- | --- |
| Aquilon Terminators with Solarite Power Gauntlets | `verified` | `000004254`, 28 | 33–34, own Gauntlet weapon profile |
| Aquilon Terminators with Solarite Power Talons | `verified` | `000004259`, 33 | 35–36, own Talon weapon profile |
| Caladius Annihilator Grav-Tank | `verified` | `000004261`, 35 | 41–42, separate from Caladius Grav-Tank |
| Custodian Guard Sodality | `verified` | `000004251`, 25 | 51–52, public preview independently supports selected card fields |
| Gyrfalcon Jetbike Sodality | `conflict` | `000004257`, 31 | 57–58 prices agree. `Datasheets_models.csv:1641` calls its model Agamatus Custodians, while its own card and composition identify Gyrfalcon. |
| Sentinel Guard Sodality | `verified` | `000004255`, 29 | 62–63, separately owned card and loadout |
| Venatari with Kinetic Destroyers | `verified` | `000004262`, 36 | 74–75, own Kinetic Destroyer profile |
| Venatari with Verutum Lances | `verified` | `000004253`, 27 | 76–77, own Verutum Lance profiles |
| Prosecutor Squad | `verified` | `000004252`, 26 | 85–88, Anathema Psykana section |
| Vigilator Squad | `verified` | `000004258`, 32 | 89–92, Anathema Psykana section |
| Witchseeker Squad | `verified` | `000004256`, 30 | 93–96, Anathema Psykana section |

## Thirteen reported retirements

All 13 exact old IDs lose matched-play membership in the retained F3 trial and their old titles have no row in the current MFM capture. Those facts alone provide `no_evidence` for retirement. Four `verified` rows have an explicit GW Legends announcement and the same IDs in the mirror Legends inventory. `conflict` flags continuity that contradicts a blanket retirement claim. Successor IDs remain undecided.

| Prior ID and unit | Status | Evidence |
| --- | --- | --- |
| `000000882` Custodian Guard | `conflict` | GW roster note describes the historical card’s weapon layouts continuing as two Sodalities. |
| `000000883` Venerable Contemptor Dreadnought | `verified` | GW Legends list and `Datasheets.csv:2`, Legends source `000000397`. |
| `000000884` Venerable Land Raider | `verified` | GW Legends list and `Datasheets.csv:3`, Legends source `000000397`. |
| `000001558` Aquilon Custodians | `no_evidence` | Historical Pack v1.2 pp. 13–14. Two new Aquilon titles have distinct MFM cards. No exact retirement or successor ruling. |
| `000001559` Custodian Guard With Adrasite And Pyrithite Spears | `no_evidence` | Historical Pack v1.2 pp. 9–10. GW names split Adrasite and Pyrithite Legends cards and the mirror gives them distinct IDs. Exact historical lifecycle mapping is open. |
| `000001560` Agamatus Custodians | `no_evidence` | Historical Pack v1.2 pp. 17–18. The Gyrfalcon model label conflict supplies no exact lifecycle evidence. |
| `000001561` Venatari Custodians | `no_evidence` | Historical Pack v1.2 pp. 19–20. Two new Venatari titles have distinct MFM cards. No exact retirement or successor ruling. |
| `000001563` Sagittarum Custodians | `no_evidence` | Historical Pack v1.2 pp. 11–12. GW names Sagittarum Custodian Sodality as Legends, with a different mirror ID from the historical ID. Exact historical lifecycle mapping is open. |
| `000002088` Aleya | `verified` | GW Legends list and `Datasheets.csv:19`, Legends source `000000397`. |
| `000002519` Valerian | `verified` | GW Legends list and `Datasheets.csv:21`, Legends source `000000397`. |
| `000002521` Prosecutors | `conflict` | GW lists Prosecutor Squad among units staying. The legacy key is separate from the new key. |
| `000002522` Vigilators | `conflict` | GW lists Vigilator Squad among units staying. The legacy key is separate from the new key. |
| `000002523` Witchseekers | `conflict` | GW lists Witchseeker Squad among units staying. The legacy key is separate from the new key. |

## Rules and points reconciliation

- All 29 default matched-play titles join to 29 distinct mirror cards. Seven more 11e mirror cards are Legends and have a separate mode. Ares Gunship and Orion Assault Dropship remain in the matched-play inventory as the two digital Imperial Armour titles. The audit checks the owning ID for the card, models, composition, loadout options, weapons, keywords, abilities and attachments. It retains 10e and Oct 3 history separately. The mirror supplies the bodies of six faction-level rule records. Official previews independently cover the six ka’tah ability boxes and selected faction rules. Complete official army-rule parity is open.
- All 13 matched-play containers bind to their exact mirror parent IDs, rule rows, MFM DP and dispositions. The reverse inventory includes 41 matched-play stratagems and 29 matched-play enhancements. Two Boarding Actions containers, two rules, eight stratagems and four enhancements are separate. Two detachment rule IDs, eight stratagem IDs and six enhancement IDs are reused with different scoped names. Preserve conflicting prior identities for review. The six Unique: Shield Host tags are visible in retained faction HTML while the corresponding CSV `type` fields are empty.
- All 97 raw price rows are accounted for, comprising 68 unit or wargear rows and 29 enhancement rows. Mirror tiers agree with the raw amounts and model/option labels in both directions. The six official ` (Upgrade)` suffixes agree with explicit mirror upgrade flags, with the separate `(one per army)` context retained. Scope and original labels stay in the output.
- At raw MFM ordinal 66, `per Praesidium Shield` costs 25 under `WARGEAR OPTIONS`. The same-byte retained F3 cache labels it `YOUR 2ND + UNIT COSTS`. Every other row’s compared fields and all 13 detachment cards agree. Resolve the context in the F3/F4 handoff before signing off on the promoted points baseline.
- Auric Champions **Superior Creation** is verified at English and Chinese Printed Product Update p. 1, 11e `Enhancements.csv:28` and MFM ordinal 4, 30 pts. The amended rule returns with three wounds and is limited to once per battle per army. Historic Lions of the Emperor **Superior Creation** `000009987002` is a distinct entry, Faction Pack p. 5. The mirror now uses that ID for *Lightning Descent*.
- **Leader** on the Shield-Captain on Dawneagle Jetbike is verified at English and Chinese Printed Product Update p. 1, 11e `Datasheets_abilities.csv:2905`, `Datasheets_leader.csv:877,928` and the official MFM Leader card. It lists Vertus Praetors and Gyrfalcon Jetbike Sodality. This confirms the scoped addition and attachment list. The wider current official base card remains open.

## Offline replay and owner decisions

The scratch bundle `D:/Project/f-scratch/f4/sliceA-20261202/` holds `sources.json`, pinned inputs, HTTP and F5.4 receipts, and both audit outputs. Source IDs resolve to authority, edition, URL or reference, SHA-256, date fields and mode. Each coverage row carries the relevant line, page, ordinal or exact record locator. Audit input drift returns a nonzero exit before creating an output. `--out` must name a new file.

```powershell
$Py = 'D:/Project/py/RAG/.venv/Scripts/python.exe'
$R = 'D:/Project/f-scratch/f4/sliceA-20261202'
& $Py -I -X utf8 -B scripts/audit_f4_custodes_sources.py --manifest "$R/sources.json" --out "$R/audit-replay.json"
```

Both retained-byte replays produced identical JSON (SHA-256 `130b4d858510d5c73c107093f3f92947e533c321d7b65bd08cd743faf7ac399e`). The live SQLite hash matched the Oct 3/F12 base before, between and after the replays, and no SQLite WAL, shared-memory or journal sidecars were present. All sources came from prior captures. The two focused tests failed before the CLI existed and both passed after implementation. The neighboring MFM and Custodes lifecycle suites passed 31 tests, with three deprecation warnings.

The remaining owner decisions cover full official source access and permitted derived content, approval for a bounded mirror-backed release, exact variant and historical identity mappings, the scope of Legends and Boarding Actions, official precedence and effective dates, and the MFM wargear context. Official Chinese coverage beyond the retained Pack and scoped corrections needs source evidence and review. The actual F3 promotion receipt is required before repinning these findings for release.
