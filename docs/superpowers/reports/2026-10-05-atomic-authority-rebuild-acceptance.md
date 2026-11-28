# Atomic authority rebuild acceptance checkpoint

The accepted increments cover retained metadata freeze/integrity, the raw builder's explicit retained prior, and read-only accepted body drift witnesses. The complete atomic restored-build phase is **not accepted yet**. This report is the continuation checkpoint and verified knowledge handoff for the remaining bounded work.

The owner checkout is `C:/Users/Administrator/.codex/worktrees/release-native-build-recovery/RAG`, branch `codex/release-authority-rebuild`, with initial exact clean baseline `534eba49b6c65c1593d8ddceb852850483a73718`. GNHF owns commits; this iteration made no Git commit, staging change, or external publication. The orchestrator must supply the eventual commit identifier after committing the intended source/tests/report. A clean committed phase is not claimed.

The controlling plan is `D:/Project/py/RAG/db_sources/release-check-20260930/host/source-metadata-rebuild-plan-20261004/architecture-plan.md`. Its frozen inspection and fixture hashes were reused; the original full asset audit was not repeated.

## Accepted increment

`db_compile/retained_metadata.py` supplies `freeze_retained_metadata(plan)`, `validate_retained_bundle(bundle, plan=...)`, deterministic `bundle_bytes`, and externally hash-pinned `load_retained_bundle`. The explicit versioned plan requires an absolute prior path, its whole-file SHA-256, and independent expected digests or explicit absence for each of five allowlisted metadata tables. There is no automatic private evidence path or new source authority.

The bundle preserves original table SQL, column metadata, rowids in their original order, and raw JSON strings. Source and coverage payloads are never reserialized inside the stored records. Empty tables and absent tables remain different. Null payloads, ambiguous JSON members, non-finite JSON, unsupported versions/members/schema, incomplete metadata families, duplicate keys, and unexpected pinned inventory reject honestly.

Every source-current/history record is validated with the existing source engine's validators. Current source provenance must equal the latest retained checkpoint, and all canonical targets must exist uniquely. Missing older history and unexpected checkpoints fail the separately supplied complete inventory pins. Translation invalidations retain their independent date/identity semantics; the helper does not change source chronology or row guards.

Every coverage registry/history record is structurally validated, including unmentioned identities and all older records. History digest, key and full identity must agree, and each current declaration requires exact raw-payload/digest history membership. Current identities use the existing exact identity/ledger checker. Historical declarations retain their own provenance; they are not recertified against today's ledger. This is metadata integrity only, without whole-category witnesses or body certification.

The freezer snapshots mutable caller configuration, opens SQLite with `mode=ro`, enables query-only operation, rejects any WAL/SHM/journal sidecar, and checks the original file hash before and after. Owned cursors and connections close on `Exception` and `BaseException`; a late close error rejects a result, while cleanup never masks an earlier cancellation. The caller must coordinate a quiescent single writer through freezing and eventual publication; before/after hashing alone is not a writer lock.

No build/update/CLI/shared-owner seam changed. No metadata adoption, candidate transaction, database mutation, or file publication is implemented in this increment.

## Verification

All evidence is under the owned directory:

`D:/Project/py/RAG/db_sources/authority-rebuild-owned/20261005/iteration-01/`

The authorized unchanged interpreter was:

`D:/Project/py/RAG/db_sources/release-check-20260930/python-security-worktree-environments/full-stack-windows-transformers5104/Scripts/python.exe`

Commands used UTF-8 output, `-B`, `PYTHONDONTWRITEBYTECODE=1`, disabled pytest's cache provider and explicit private pytest destinations. No environment change or install occurred.

Final narrow command:

```powershell
& 'D:/Project/py/RAG/db_sources/release-check-20260930/python-security-worktree-environments/full-stack-windows-transformers5104/Scripts/python.exe' -B -m pytest tests/test_retained_metadata.py -p no:cacheprovider --basetemp 'D:/Project/py/RAG/db_sources/authority-rebuild-owned/20261005/iteration-01/pytest-temp-04' --junitxml 'D:/Project/py/RAG/db_sources/authority-rebuild-owned/20261005/iteration-01/narrow-final.xml' -q
```

Final XML confirms **45 tests / 45 passed / 0 failures / 0 errors / 0 skips**. `final-verification.json` records every XML test identity and the proof/source hashes. Controls cover raw-byte/order round trips, explicit absent families, lost old history, unknown checkpoints, malformed/null source and coverage data, wrong keys/digests, missing current membership, corrupt unmentioned history, exact capture/hash drift, source-only canonical sibling drift, sidecars, nested Boolean versions, cancellation and real connection release on Windows. A late connection-close error is tested both alone and during an original `KeyboardInterrupt`.

The external proof script `verify_retained_bundles.py` reads all originals explicitly read-only. It independently prepares and saves exact expected table inventories, freezes each bundle, compares every raw metadata row/schema to independent SQLite reads, serializes/loads by external hash, and repeats the freeze to demonstrate no history loss or duplication. These are actual retained metadata checks, **not actual copied rebuild acceptance**.

| Fixture | Current source rows | History rows | Invalidation rows | Coverage registry/history | Bundle SHA-256 |
| --- | ---: | ---: | ---: | --- | --- |
| B | 272 | 272 | 18 | Both absent | `5be91b47794191f59aa2c02a28d696843eea969f001c095927296e5b9db710c3` |
| A | 272 | 273 | 127 | Both absent | `4d261970812268136eec2b93493d81fc6feaa42408164d1e33307e837dd4488a` |
| Actual source-only copy | 272 | 272 | 18 | 2 / 2 | `c58d8554bf503dbb4891c87542a4f740127d67f16a9b13129f6e874110f785b4` |

Both real source-only declarations preserve the exact capture string `2026-10-03T19:00:56.192123+00:00`, their raw JSON, digests, identities and order. Neither declares verified body scope. Full-category positive preservation remains unavailable without independently reviewed canonical declarations.

The script's `--failure-controls` mode also verifies that an original `KeyboardInterrupt` remains the same exception instance when final evidence hashing fails, a hash-drift result is injected, or proof writing fails. Secondary failures attach diagnostic notes. Actual inputs remain unchanged in these injected controls. The independent reviewers discovered the original masking bug; it was fixed before acceptance.

| Original input | Before and after SHA-256 |
| --- | --- |
| `D:/Project/py/RAG/db/wh40k.sqlite` | `afb9b99da103b61d25b0db82b824c5caf8aaeed1e7237b739ef0bbf15102b855` |
| `D:/Project/py/RAG/db_sources/rule-chronology-owned/host-chronology-code-review-c900/independent-copies/positive.sqlite` | `e13c668b4c0e94a4e0c631c83788319ffdf73bec9bf9a330bf99bc6506c6cd8b` |
| `D:/Project/py/RAG/db_sources/real-coverage-declarations-owned/20261004/source-only-positive.sqlite` | `0bf61136525aed4ee219775a31c79b319979c0288e943a58c5c514cb5273ddbe` |

| Final artifact | SHA-256 |
| --- | --- |
| `db_compile/retained_metadata.py` | `79f789e05df1f12a0e57956c451fd7a9bdcbe95ad39a8ad2eb6ff07be8b1b268` |
| `tests/test_retained_metadata.py` | `79a86302b4601839e8f3ede96f30a1b6fda98c439e96d4d34cab9bbb373ab3a5` |
| External `verify_retained_bundles.py` | `5e64bdc588f81dab8167d0c79f97bd3442b6b9744ac40c0103bb1a23ef1d29fe` |
| `narrow-final.xml` | `7fab4db0a2b922c74566873390f338d160e9304efde58b84efb3a21674f96eb5` |
| `actual-bundle-proof.json` | `201f899d0f525c68069fffe95835643af4aa4f8b75444d272a874c0baf085857` |
| `evidence-failure-controls.json` | `d35e2c4fdf4fb0ce8866ae888292e9639855fb898c82c40612dcd9faa0e19313` |
| `original-hashes.json` | `5400b3128b4978fbc03b3a1e14f4defd2a1c83c920dea3d5586cfdc23e213ca1` |

Independent `code-reviewer` and `python-reviewer` agents reviewed every changed Python file, including the external proof script and final controls. Both approve the latest narrow freeze/integrity scope with no blocking findings remaining. Python review independently reran the focused suite: 45 passed, zero skips. Their scoped approvals are retained in `independent-reviews.md` under the evidence directory. AST parsing of all three files passes. `git diff --check` passes; new files were also inspected directly because untracked files are not included by that command. Ruff, mypy, pylint and Black are unavailable in the fixed interpreter; none was installed. No broad suite was run.

Initial failed diagnostic logs/XML are preserved: `narrow-01.*` records the multiline-DDL validation mistake; `actual-bundle-proof-01.log` records the invalidation/source-history assumption. Neither is relabeled as final acceptance.

## Verified learning and continuation

Actual accepted A has independent translation invalidations that do not all have a same-date source-history entry. The source engine's `invalidate_translation_for` and `unit_sources` are separate declarations. Rebuild recovery must preserve both inventories without inferring a provenance checkpoint from an invalidation date. The frozen inventory pins detect unexpected entries; a new same-date-membership rule would reject valid retained input and manufacture a stronger contract than the existing engine.

The next smallest unit is guarded candidate metadata adoption using these bundles, with explicit caller transaction/savepoint and whole-category/current-ledger witnesses. The freezer's `metadata_integrity_only` purpose must not be treated as permission to adopt old body certification. Continue implementing the architecture plan without loosening source/coverage/MFM guards.

Remaining phase gates:

1. Final candidate identity/category mapping, complete current ledger/source/capture/marker and historical-projection/receipt checks; reject stale body certification rather than refreshing witnesses.
2. Guarded source and coverage recovery preserving raw bytes, digests, order and unmentioned records; declaration deltas through `apply_coverage` only after retained history exists.
3. Private outer candidate wrapper, required-stage success checks, single final replacement and all late-failure/cancellation/publication controls.
4. Additive raw-builder prior path, explicit pinned old390 bootstrap/source seam and build-only CLI dispatch, preserving other owners' shared regions.
5. Actual fresh CSV → old390 B → selected anchored A execution, complete copied B/A/source-only rebuild acceptance, first genuine absent-registry delta and all required phase failure controls.
6. Independent review of the later implementation, final source/proof hashes, GNHF-owned clean local commit and complete phase report.

No services, network/provider/model requests, Docker, GitHub, asset changes, wiki generation, active promotion, or background processes were started. Other owners' checkouts, staging and orchestrator notes remain untouched. Root retains external knowledge-note publication; this verified handoff adds no empty notes or unrelated repository edits.

## Hook knowledge handoff

The explicit stop hook requested the external handoff after the iteration result. Existing notes and templates were checked first. Append-only updates record this increment in `D:/Project/devlog/wh40k-oracle/{CHECKPOINT,ROADMAP}.md`; no commit explanation was created without a real GNHF commit. The existing source-chronology decision and SQLite ownership learning in `C:/Users/Administrator/learn-notes` were extended, preserving their template frontmatter rather than creating duplicates. Three separate resolved underlying errors were recorded under `C:/Users/Administrator/error-notes`: the invalidation/source-checkpoint assumption, multiline DDL identity validation, and proof-finalization exception masking. Both README indexes link the actual entries.

The owned `knowledge-handoff.ps1` performs duplicate-checked appends while retaining all existing note bytes and never touching Git staging. `knowledge-handoff-receipt.json` records original hashes/byte lengths and append sizes. Root still owns staging and publication after concurrent writers finish. Existing rules already cover exception ownership, and the invalidation finding is project-specific, so no private harness promotion was warranted.

## Iteration 2: explicit retained prior for the raw candidate

This increment adds the plan's optional keyword-only `build_database(..., prior_db_path=...)`. Both the reviewed historical-price helper and the deleted-source archive helper read this retained input, while CSV import writes only the selected private destination. Omission preserves the previous destination-as-prior behavior, including a genuinely absent first-build destination. An explicit missing prior or a prior resolving to the builder's scratch filename rejects before directory creation or scratch cleanup. There is no new private-path default, generic table copying, change to archive/MFM guards, or automatic metadata authority.

The outer wrapper must freeze/hash-bind the prior and coordinate a quiescent single writer; this low-level keyword does not perform that work. It must use unique same-volume candidate/scratch names and keep the prior separate from its candidate. Authority restoration and final active publication still require the pending outer boundary. Existing raw builds and `--no-restore` dispatch remain unchanged; no new restored-build or coverage/body claim is attached to a raw report.

The iteration started clean at the actual GNHF predecessor `71170126c09d8465187288c0138589823477422d` (following combined baseline `534eba49b6c65c1593d8ddceb852850483a73718`). Intended repository edits are limited to `db_compile/build.py`, `tests/test_mfm_rebuild_history.py`, and this report. No UPDATE/config/parser/dispatch regions changed. No Git commit or staging operation was performed by this agent; GNHF owns the subsequent intended commit. Its identifier cannot be reported before the orchestrator creates it. This is a verified incremental checkpoint, not the clean committed final phase.

Evidence directory: `D:/Project/py/RAG/db_sources/authority-rebuild-owned/20261005/iteration-02/`. The unchanged mandated Python 3.11 interpreter, UTF-8 output, `-B`, bytecode suppression, disabled pytest cache and explicit private pytest destinations were used throughout. The final command targeted only `tests/test_mfm_rebuild_history.py`, `tests/test_db_compile_build.py`, `tests/test_db_compile_build_lifecycle.py` and `tests/test_source_archive.py`. XML confirms **134 tests / 134 passed / zero failures / zero errors / zero skips**, including nine new parameterized cases. `final-verification.json` retains every XML test identity and final artifact hashes.

New controls exercise genuine preservation helpers: exact retained archive rows/raw JSON and dated historical projections on an absent candidate, newer retained current MFM preventing an older historical seed, explicit corrupt/null retained prices with both absent and existing destinations, late archive failure and the same injected KeyboardInterrupt instance preserving prior/private-target bytes, missing/scratch-prior rejection before scratch deletion, and byte-identical omitted-versus-explicit destination replay. The existing lifecycle suite also passes close/replacement failure and handle-release controls. The tests of newer current prices use explicitly synthetic source HTML; they are structural controls, not real-source body certification.

The final actual proof is `actual-f76cb82c81cf4209bc130282b6e4154c/actual-prior-proof.json`. `verify_prior_builds.py` freezes the exact pre-seam HEAD builder into a unique private evidence directory and runs it with private prior copies as an independent compatibility oracle. It runs the new builder against the actual hash-pinned B, A and source-only inputs with nonexistent private destinations and compares complete resulting SQLite bytes and structured reports to that oracle. All **32** consumed input/code/script hashes remain equal before/after; all original databases are read-only inputs. The bounded closure includes all 11 available CSVs, terms, corpus policy/manifest, the consumed historical MFM binding/manifest/HTML and actually imported local parser/build modules. No 19k-file audit, model/PDF load, authority pipeline, service, install, or network request was run.

| Actual raw-build fixture | Imported units | Retained archive rows | Reviewed historical projections | Candidate SHA-256, byte-equal to pre-seam default |
| --- | ---: | ---: | ---: | --- |
| B | 1,712 | 2 | 2 | `51803e337bc0bf2236ddfddf20a7b8cbd103a6e725fecb0d114f9da43c37c49c` |
| A | 1,712 | 2 | 2 | `51803e337bc0bf2236ddfddf20a7b8cbd103a6e725fecb0d114f9da43c37c49c` |
| Source-only-positive | 1,712 | 2 | 2 | `51803e337bc0bf2236ddfddf20a7b8cbd103a6e725fecb0d114f9da43c37c49c` |

All actual CSV reports have zero missing required CSVs, zero skipped rows and zero unreconciled audits. The known unavailable Wargear.csv retains existing accounting. Exact archive row serialization/order matches each retained input; both historical price payloads match the unchanged reviewed helper/binding, including source hashes/capture and non-current markers. Private candidates can be renamed immediately after completion, demonstrating released Windows handles. A separate first-build raw control with explicitly unavailable historical receipts remains byte/report-identical to the pre-change raw builder and gains no historical price authority.

The real pre-change absent-candidate control reproduces the missing-prior problem: the retained B database has **two** archive rows, but a raw build to an absent destination without a prior has **zero**. This confirms the seam prevents an actual loss, rather than merely passing a mock argument. This is **raw-builder parity and preservation acceptance only**: source/current/history/invalidation and coverage tables are not adopted in these raw candidates, and the complete current MFM ledger is not restored yet. The three raw trials must not be described as the required fully restored copied B/A/source-only acceptance.

Original before/after database hashes remain exactly B `afb9b99da103b61d25b0db82b824c5caf8aaeed1e7237b739ef0bbf15102b855`, A `e13c668b4c0e94a4e0c631c83788319ffdf73bec9bf9a330bf99bc6506c6cd8b`, and source-only-positive `0bf61136525aed4ee219775a31c79b319979c0288e943a58c5c514cb5273ddbe`. The original keyword CSV remains `3169e6aebbde9e3be3ede491bcc1c3b2af7213de1d44a4ae48b47e0fd2318179`. Full per-input hashes, row counts, candidate/paired before-and-after hashes and exact price payloads are in the final proof; no original asset changed.

| Final artifact | SHA-256 |
| --- | --- |
| `db_compile/build.py` | `8abd72cb1fcb8135086e3420dd17fe98fd8cf5938c2766fdc9b62b44c34c02c1` |
| `tests/test_mfm_rebuild_history.py` | `9084ee769c6a0e28adddadb70697768726a0ab2bd7d8378d0906e1bf6c1577be` |
| External `verify_prior_builds.py` | `d8870403532feb918201d25146ead968a3d209016954d3ae91e0be97cfecd95c` |
| `narrow-final.xml` | `3393ea60078d4d67b0836700dfc49994fa42615f1f28d01fb062d288b87d0f53` |
| Final `actual-prior-proof.json` | `c5175457d103f52a5c48a468180495e2f82853d51422d3e8b8d481ef38b4d1a2` |

Independent code-reviewer and python-reviewer approve these exact final Python artifacts with no blocking findings. Both checked the proof input hashes and scope. Python review independently ran the original 61 history tests and both final null controls; final main XML accounts for all 134. AST parsing and `git diff --check` pass. Ruff, mypy, pylint and Black remain unavailable in the mandated fixed interpreter and were not installed. Review receipts are retained in `iteration-02/independent-reviews.md`. Earlier narrow/actual runs remain preserved as intermediate evidence.

Remaining work stays bounded to the original plan: whole-category/current-ledger/historical-receipt witnesses, transactional exact source/coverage recovery, private outer build/restoration/publication wrapper, explicit hash-pinned bootstrap/source seam, build-only CLI routing, genuine fresh CSV A→old390 B→anchored A, complete copied B/A/source-only acceptance and all late failures, and the eventual intended GNHF commit/final report. No phase stop condition is met yet. No background processes remain from this increment; other owners' checkouts, staging and orchestrator notes remain untouched.

The deduplicated iteration-2 knowledge handoff appends these verified outcomes and remaining gates to the existing project checkpoint/roadmap and extends the existing SQLite publication lesson. `iteration-02/knowledge-handoff-receipt.json` verifies all three original note byte prefixes are unchanged. Shared notes/index staging are preserved; root owns external publication. No empty note, duplicate error record, new harness rule or unverified commit explanation was created.

## Iteration 3: complete canonical category drift witnesses

The smallest next prerequisite is implemented in the existing narrow metadata module: `capture_body_witnesses` reads a caller-owned stable SQLite transaction, and `validate_body_witnesses` compares it with an explicit externally pinned witness. The entire retained inventory and all history are revalidated before an equal-body comparison. The helper never edits SQL, commits, closes the caller's connection, adopts declarations, or publishes a database. A changed accepted category requires separately reviewed replacement evidence; the helper cannot silently refresh its witness. Caller bundle/plan inputs are snapshotted before validation.

The explicit versioned map covers all six canonical consumer categories: complete model rows/count options and damaged profiles; all weapon IDs/profiles/keywords; owned ability text/conditions/DSL/status plus all shared DSL payloads that the simulator validates; loadout/transport/leader restrictions and their weapon/rule dependencies; composition descriptors/model counts; and complete ordered unit/faction keywords. Exact canonical unit/datasheet/faction identities remain independent checks. SQL values retain storage type, null/empty distinctions, raw JSON, row multiplicity and order. Localization already present in canonical rows stays captured; it does not replace the English source body. Separately sourced `unit_zh_detail`/glossary projections still need their own final authority accounting.

The map deliberately over-binds two dependencies instead of guessing semantics. Composition captures the full `points_json` input, so a price/provenance-only change also rejects unchanged composition certification until a separately reviewed replacement is supplied. Ability coverage binds all non-null global ability/stratagem/enhancement DSL payloads because `profile.load_unit_dsl` validates every payload before faction filtering. An unrelated faction's DSL change therefore also rejects a retained ability witness. These conservative limits are explicit, not new declarations or effective-date claims.

Independent Python review reproduced an ordering defect in the first map: cards/wiki consume ability row order while the simulator sorts by ID. Reversing two unchanged ability records altered card order but passed an ID-sorted witness. The final map preserves row order and IDs for abilities and weapons in both direct and equipment categories; the ordered payload also determines ID-sorted consumer results. Four regression controls reject reordered exact IDs/bodies. This corrected finding is preserved in the Python review's private structural proof, rather than being credited to an actual canonical body certification.

The owner started clean at real predecessor `f153aea16` on `codex/release-authority-rebuild`, following the original combined `534eba49b6c65c1593d8ddceb852850483a73718` baseline. Owned repository changes are only the additive metadata functions, new focused tests, and this report. No shared BUILD/UPDATE/config/source-stage regions changed. No staging, commit, service, network, install, provider, model, Docker or external publication operation was performed. GNHF must supply the eventual intended commit; no new commit ID can be claimed yet.

Evidence is under `D:/Project/py/RAG/db_sources/authority-rebuild-owned/20261005/iteration-03/`. The fixed full Python 3.11 interpreter, UTF-8, `-B`, bytecode suppression, no pytest cache and unique private pytest directories were used. Final main XML `narrow-final-02.xml` confirms **83 passed / zero failures / zero errors / zero skips**: the original 45 inventory tests plus 38 category controls. The new controls cover second-model/weapon drift at unchanged headline T/S/price, added/removed rows, count/keyword order, null/text/blob distinctions, complete ability text/DSL status, transport/leader/loadout restrictions, damaged rules, equal-price changed composition, exact identities, historical/retained full scopes, fields-only scopes, history corruption before equality, external digest/scope binding, shared valid/malformed DSL, and the same injected KeyboardInterrupt preserving caller transaction ownership. Initial diagnostics remain preserved; the first new fixture used an incorrect registry key and was corrected to the existing canonical key contract without relaxing production validation.

The actual copied proof is `actual-a04f1060f6d44bf5a91a934405d6d502/actual-body-proof.json`. It reuses the exact independently frozen iteration-1 bundle pins rather than repeating the asset audit. All **13** original/code/bundle/plan/script hashes remain equal before/after. Every private copied database stays byte-identical through two replays; all raw source/coverage metadata and histories match the frozen images, caller transactions remain active, and immediate Windows rename after close succeeds.

| Actual fixture | Current coverage records | Declared body categories | Before/after copied SHA-256 |
| --- | ---: | ---: | --- |
| B | 0 | 0 | `afb9b99da103b61d25b0db82b824c5caf8aaeed1e7237b739ef0bbf15102b855` |
| A | 0 | 0 | `e13c668b4c0e94a4e0c631c83788319ffdf73bec9bf9a330bf99bc6506c6cd8b` |
| Source-only-positive | 2 | 0 | `0bf61136525aed4ee219775a31c79b319979c0288e943a58c5c514cb5273ddbe` |

A private rolled-back canonical-sibling injection rejects the actual source-only witness and returns to exact copied bytes. This is a structural negative control; it does not add real source evidence or certify a body. Neither B nor A has an accepted canonical body declaration, and the two real price-only declarations have empty scope. **Real full-body positive acceptance remains unavailable until independently reviewed declarations arrive.** The three copied trials are witness replay only, not the required fully restored fresh-CSV B/A/source-only acceptance.

| Final artifact | SHA-256 |
| --- | --- |
| `db_compile/retained_metadata.py` | `fb35807e5524b6b76cd1fb700cca3c4a5ab759f4a0f4d24eb0614586310984c7` |
| `tests/test_retained_body_witnesses.py` | `f41bff6066e339f7634440076234a276ebd41893b068a7dad0d7d90d16ca8408` |
| External `verify_body_witnesses.py` | `a9ff2681b9a76c0c83648b65f31e84efb7f28304984859b0d0a5b521668df002` |
| `narrow-final-02.xml` | `64c0617a197c3f46e2425b6a467759170b9a985245d07f18aebb0e8a7d277a4b` |
| Final `actual-body-proof.json` | `a7f75a7a98bc2fbe164e0ea6b78b34a6c810fbb707224584e73806cef9904422` |

The independent Python reviewer approves these exact final artifacts and independently passes 83 tests with zero skips in `python-final-review-88ff4f69a55a4167952bd4fd8f96a0b8/pytest.xml`. AST checks of all three Python artifacts and `git diff --check` pass. Ruff, mypy, pylint and Black remain unavailable in the mandated environment; none was installed. Final code review and knowledge-handoff receipts are recorded below after completion.

The run budget ends with the complete phase still pending. Continue through GNHF from the orchestrator's next intended commit: add complete ledger/source/capture/current-marker/historical-receipt and localization witnesses; caller-owned transactional exact source/coverage recovery and declaration deltas; the private outer build/authority/publication boundary; explicit hash-pinned old390 bootstrap and selected ordered-envelope integration; BUILD-only CLI routing; genuine fresh-CSV A→September14 B→anchored A; complete actual B/A/source-only copied restoration and late authority/source/metadata/close/replace/cancellation controls. Preserve source_reconcile guards, reviewed MFM history, all original inputs and other owners' regions. Final independent review, clean intended GNHF commit/report and full bounded acceptance remain required before stopping the objective. No background process remains from this iteration.
Code review approves the canonical English witness infrastructure and identifies the concrete remaining localization gate. This increment is **not a complete current card/wiki consumer-category boundary**. Cards can select `unit_zh_detail.abilities_json` and `intro_json`; wiki also consumes `stats_json`/`weapons_json`, and the glossary can alter displayed keywords while canonical SQL stays unchanged. Before any full-body metadata adoption, separately bind `unit_zh_detail` row presence and canonical/name/faction/stats/abilities/weapons/intro/source fields; `units.name_zh`; ordered glossary rows; invalidation decision metadata; and the exact guarded ability-localization implementation/bindings. The public API docstring now states this limitation directly. No localized record or runtime consumer changed.
Both independent reviewers approve the final documentation-only module hash shown in the artifact table, with no blocking findings. The final actual proof was rerun to bind that hash; no behavior changed after the 83-pass main and independent test runs. Review outcomes and scope are retained in `iteration-03/independent-reviews.md`. The completed append-only handoff updates the existing checkpoint, roadmap, SQLite lesson and error index, and records the resolved consumer-order issue once. `knowledge-handoff-receipt.json` verifies all four original note prefixes remain unchanged and each marker occurs once. Root retains all external-note staging/publication. Orchestrator notes are untouched. No commit explanation or final clean-commit claim was manufactured; the intended GNHF commit and complete phase remain pending.