# F3 official data baseline verification

The database, MFM cache, Black Library list cache and matching raw Munitorum Field Manual (MFM) snapshot were promoted on December 3. The December 7 inspection matched all three active asset hashes and all 31 raw files to the promotion receipt. It also verified the three F12 rollback backups. The installed database SHA-256 is `d676a56611e195e1b7075000e3b38ea3781fe136414c8d1a92057b0f3cda662b`. The owner decisions shipped in [PR #112](https://github.com/sha156/wh40k-oracle/pull/112).

## Offline replay

Replayed the November 29 MFM capture and December 1 English downloads catalogue from the frozen F12 baseline using main at `b3915e8f7`, which includes PRs #116 and #117. All 3,226 non-code input fingerprints matched the historical F3 stages. The replay passed staged verification against the copied inputs. Its database SHA-256 is `631e3a59c2d7fb467ec1716aae1c8d71332e061568497680a6c292fcd9ee3c7a` and its output manifest SHA-256 is `1a8ec9e8834bdcb316fce85158f70414d4c80bd9d83d344e65e3f1a27321292e`. These digests identify this rehearsal only.

- All 45 schema entries and 22 tables were compared. The only row differences against the installed December 3 database are 13 T’au historical aliases. They exist only in the scratch replay and match the rules from PR #114 exactly. All seven F12 identity aliases and both owner-retained F3 stored alias rows were preserved. [PR #114](https://github.com/sha156/wh40k-oracle/pull/114)
- Current membership went from 1,010 to 997 across 1,721 canonical units. Thirteen older Custodes identities retain their rows and lost current pricing. Invader ATV `000001158` remains current at 65/130 for the first two units and 75/140 subsequently, with +5 Multi-melta as a separate option. Shield-captain `000001447` costs 180 first and 200 subsequently, with +25 Praesidium Shield separate in the unit tiers and price ledger.
- Raw MFM verification matched all 3,627 ledger rows and 1,272 projected comparisons, with zero unmatched chapter contexts. An independent cross-check matched all 130 corrected wargear placements to the per-row source review. The September 14 historical prices for Marneus Calgar in Armour of Antilochus and Pedro Kantor were retained.
- The installed baseline differs from F12 by 49 Chinese display-name replacements and four fills. No names were lost. The alias diff includes 111 additions and 14 removals. The prior F3 review covers the retained name rulings and alias collisions.
- The item review records 474 verdicts covering 99 canonical unit entries, 11 enhancement changes, 162 MFM ledger groups, 25 detachment changes, 130 wargear placements and 47 English catalogue entries. The catalogue showed 12 additions, 26 revisions, eight removals and one unchanged listing. All 46 changed listings still need owner decisions on PDF adoption or retirement. The catalogue evidence covers listing metadata.
- The copy-based rollback restored the three original F12 asset hashes, passed SQLite integrity, and moved the 31 captured raw files to the scratch backup. Docker and API-image checks were skipped as agreed.

## Alias canary

PR #116 already checks that both F17 homonyms return the two reviewed candidates and that existing retired-alias overlaps preserve every stored identity. This follow-up pins three pairs of canonical IDs and source rows carried by the December 3 baseline. Deleting the reviewed Aeldari row for `虚空裂痕海盗` from a disposable copy made the upstream test pass through a unique match. The added assertion failed on that missing row. [PR #106](https://github.com/sha156/wh40k-oracle/pull/106) · [PR #116](https://github.com/sha156/wh40k-oracle/pull/116)

## Verification on the Unicode checkout

Python extraction preserved all 4,978 tracked wiki paths, including their Unicode names, and their contents matched the Git tree byte-for-byte. The retirement test with the three pair pins matched this PR's test file. The copied database and both caches matched the installed hashes. The saved pytest receipts cover three disjoint selections.

| Selection | Passed | Failed | Errors | Skipped |
|---|---:|---:|---:|---:|
| Focused F3/F12 pricing, aliases, restoration and staged update | 654 | 0 | 0 | 0 |
| Offline benchmark and wiki-lint unit tests | 438 | 0 | 0 | 0 |
| Targeted staged authority and offline CLI smoke tests | 2 | 0 | 0 | 0 |

The two targeted tests verified the F12-to-F3 Chinese projection order and the successful offline CLI trial. The other 61 cases from those two suites lack completed receipts. The full native suite remains unverified here. Lint on the committed wiki reported four duplicate enhancement IDs (`000008877005`, `000009991004`, `000010443002`, `000010364004`), one alias-conflict warning and 711 info findings.

## Retrieval checks

- The retained index used for R8 held 3,404 entries, including 1,128 Black Library documents. The frozen F12 and installed F3 databases both render the same 1,127 Black Library documents by canonical ID, source ID and text. A scratch refresh replaced legacy metadata, reused 1,125 embeddings and embedded two changed documents. It verified all 2,276 non-Black-Library documents and vectors and yielded 3,403 entries.
- The December 7 diagnostic run used a Windows `tar.exe` extraction with 4,800 distorted wiki paths. It scored 88.7% (102 correct, eight partial, five wrong) and qualified 14 of 21 dated-source checks. The first Unicode attempt exited with code 1 during BGE-M3 embedding initialization and produced no score. A later offline smoke check on that checkout loaded all 3,404 retained vectors and returned eight passages for one hybrid retrieval query.
- The subsequent Unicode R8 run tested PR #119 at `9bb9814bd`. It verified the exact paths and bytes of all 4,978 committed wiki files and loaded the copied BGE-M3 snapshot and retained 3,404-vector index offline. The one-worker agent run completed 115 of 115 questions with exit code 0 on unchanged v3.7 expectations. It scored 82.6% with 95 correct, 15 partial and five wrong. Twenty-six answers fell back to the classic route. Eight of 21 dated-source contracts qualified and 13 were missing. All 9,035 pinned code and asset files matched their pre-run hashes, with zero added files in the input directory. The result JSON SHA-256 is `9436260f8d3669a3a56936a1498a0c15b750c01d0e23e157dfe1886c610d7c06`. [PR #119](https://github.com/sha156/wh40k-oracle/pull/119)
- Questions #87 and #89 remained wrong. The Calgar and Kantor answers omitted the reviewed historical point values. The SQLite copy verifies Calgar at 155 and Kantor at 80 in the September 14 historical snapshot. The scores record separate model runs and do not isolate the effect of Unicode paths or worker count.
- The six generated World Eaters wiki handoff files have separate December 3 evidence on `chore/f3-promotion-wiki` at `c2c67fee6`. The handoff branch is outside main. This follow-up exercised the committed wiki on copies.

The December 3 installation is verified and the requested Unicode benchmark execution is complete. F3 acceptance remains open for the recorded answer and source-coverage gaps, the full native suite, the four wiki lint errors and the owner’s PDF decisions. The scratch replay and index refresh are verification artifacts.

## Proposed F3 plan row

```markdown
| F3 | Adopt current official data (re-baseline) | F2 | — | strongest | L | Database, MFM and Black Library caches, and raw MFM snapshot already installed December 3 after PR #112. December 7 verified installed hashes and rollback backups, rehearsed rollback, and replayed the frozen F12 inputs on a copy. The 13 reviewed F6 aliases are present only in the replay. English catalogue review confirmed 12 additions, 26 revisions and eight removals, with all 46 PDF decisions pending. The Unicode checkout passed 1,094 selected tests. One-worker Unicode R8 at `9bb9814bd` completed 115 of 115 with exit code 0, scored 82.6% (95 correct, 15 partial, five wrong), and logged 26 fallbacks. Eight of 21 dated-source contracts qualified and 13 were missing. All 9,035 pinned files matched. Answer and source-coverage gaps, full native verification and four wiki lint errors remain open. Docker and deployed API-image checks were skipped by agreement. |
```
