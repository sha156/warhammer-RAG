# Review and promote a staged update

`scripts/run_db_update.bat` runs `db_compile update --stage-only` from the checkout root. The CLI creates a fresh UTC-stamped folder under `db_sources/staged-updates/`. `db_update.log` records the folder and the exit code, which the batch file returns to Task Scheduler.

## Run an offline replay

Run from the project root with a quiescent database, the retained MFM cache and the raw snapshot that produced it. Set `$rawSnapshot` to the matching directory under `db_sources/mfm/snapshots/` and `$catalogue` to the retained downloads catalogue JSON.

```powershell
.\.venv\Scripts\python.exe -m db_compile update --stage-only --offline `
  --mfm-raw "$rawSnapshot" --downloads-catalogue "$catalogue"
```

The September 14 historical MFM receipts are read from `db_sources/mfm/snapshots/2026-09-14` by default. Override that directory with `--historical-mfm-snapshot`. For an ordered source-reconciliation envelope, pass `--source-reconcile-manifest` and `--source-reconcile-bootstrap-manifest`. The optional `--retained-bundle` takes an F1 metadata-integrity bundle. Its database hash and expected table inventory must match the stage's retained database. Its embedded prior path is rebound to the private baseline, so a bundle from another checkout can be used with an exact copy of its prior.

To replay reviewed candidate caches, add `--candidate-mfm-json <candidate>` and/or `--candidate-blacklibrary-cache <candidate>` to the offline command. Use the raw snapshot that produced the candidate MFM cache. Run from the target checkout with the canonical active DB and cache paths. Each candidate gets a separate input-manifest entry under `authority-inputs/candidate-caches/`. The copied rebuild installs the candidate at its trial path and sanitizes the Black Library list there. Keep the candidate files, raw receipts, and active inputs available at their recorded paths through approval. Use the approved manifest hash in the read-only preflight below. The manual promotion procedure installs the approved caches and raw snapshot before the database.

## Review the evidence

Start with `run-status.json`. A candidate must have `status: complete_pending_review`, `promotable: true`, `publication: false`, `original_inputs_preserved: true` and `output_manifest_complete: true`. `promotable` records eligibility for operator review. The weekly job leaves the active checkout as it was.

| Evidence | Review |
| --- | --- |
| `input-manifest.json`, `output-manifest.json` | Original paths, retained input hashes, final evidence paths and hashes. `baseline/` contains the retained copies. `trial/` contains the private candidate. |
| `pipeline-result.json`, `pipeline-progress.json`, `authority-worker.log` | Build and restoration results, price verification, retained bundle and plan hashes, and failed stages. |
| `mfm-binding.json`, `database-diff.json` | Raw/cache binding and exact row changes. Review current membership, tiers, conditional prices, enhancements, the complete ledger and any unresolved context rows. Review changes to names, aliases, bodies and source history. |
| `source-diff.json`, `freshness-review.json` | Input changes and catalogue additions, revisions and removals. Review any changed body against its actual official source before accepting it. Catalogue entries provide metadata about the PDFs. |
| `access-trace.json`, `capture-access-trace.json` when present | Private worker paths, denied paths and the scope of the capture. |

Reject an incomplete stage, a missing or mismatched hash, an `mfm_apply` rollback, failed convergence, a denied path, or unresolved review changes. A failed MFM rebuild exits nonzero and records a reason in `run-status.json` and `pipeline-result.json`. The reviewed Invader ATV context exception is eligible only with its expected identity and non-current marker. Investigate warnings before signing off. Keep the stage directory intact throughout review.

The `f3_reviewed_zh_projection` stage replays the F3 Chinese name and alias rulings after `zh_details` and `retired_aliases`. The database diff and output manifest cover the replayed database. The pipeline result records the decision file SHA-256, the changes, and any skipped records by canonical ID. A missing unit, changed identity, unreviewed Chinese name, or an alias key owned by a different unit produces a warning. Resolve those warnings during review before approving the candidate.

The tracked projection contains 142 canonical name rulings and 112 exact alias rulings. Of the alias rulings, 98 keep a row and 14 drop a row with the `（即将传奇）` marker. The nine shared-spelling groups closed with their reviewed mappings intact. F12 owns Phantom Titan's canonical display name and the `retired_identity:*` rows. To reproduce the JSON, run `scripts/generate_f3_reviewed_zh_projection.py` with the review's `decisions.json`, the review-bound active SQLite file, the review-bound candidate SQLite file, and the output path, in that order. Use the retained active and candidate bytes from the reviewed run when regenerating.

## Promote manually

Use a maintenance window for the approved stage. Promotion can involve the database, its source caches and a raw MFM snapshot. Keep their versions together as follows.

1. Record the approved stage, output-manifest SHA-256, target checkout and approved changes. Use a stage created against the target checkout's active inputs. Pause the weekly task and quiesce all database and cache writers. Stop the API with `docker compose stop api` if it mounts the database. Confirm `db/wh40k.sqlite` has no `-wal`, `-shm` or `-journal` sidecar.
2. In the target checkout, set `$stage` to the absolute evidence path and `$approvedManifestHash` to the digest from step 1. Confirm the input manifest's `db/wh40k.sqlite` entry points to the target checkout's live database. Check that the selected source directories still have the recorded membership, including the CSVs, BSData catalogues and raw receipts.

   ```powershell
   .\.venv\Scripts\python.exe -m db_compile verify-staged-update `
     --project-root "$((Get-Location).Path)" --stage-dir "$stage" `
     --approved-manifest-sha256 "$approvedManifestHash"
   if ($LASTEXITCODE -ne 0) { throw 'Staged update verification failed' }
   ```

   For manual inspection, the manifest and file checks are also available in PowerShell. Check all three active destination bindings and the selected directory membership before using this inspection.

   ```powershell
   if ((Get-FileHash -LiteralPath "$stage/output-manifest.json" -Algorithm SHA256 -ErrorAction Stop).Hash -ne
       $approvedManifestHash) { throw 'Approved manifest changed' }
   $status = Get-Content -Raw -Encoding UTF8 -LiteralPath "$stage/run-status.json" | ConvertFrom-Json
   $result = Get-Content -Raw -Encoding UTF8 -LiteralPath "$stage/pipeline-result.json" | ConvertFrom-Json
   if ($status.status -ne 'complete_pending_review' -or !$status.promotable -or
       !$status.output_manifest_complete -or !$status.original_inputs_preserved -or
       $status.publication -ne $false -or !$result.ok -or !$result.promotable) { throw 'Stage blocked' }

   function Assert-StageHash($path, $row) {
       if ((Get-Item -LiteralPath $path -ErrorAction Stop).Length -ne $row.bytes -or
           (Get-FileHash -LiteralPath $path -Algorithm SHA256 -ErrorAction Stop).Hash -ne $row.sha256) {
           throw "Evidence or active asset changed: $path"
       }
   }

   $output = Get-Content -Raw -Encoding UTF8 -LiteralPath "$stage/output-manifest.json" | ConvertFrom-Json
   $root = (Resolve-Path -LiteralPath $stage).Path.TrimEnd('\') + '\'
   $actual = @(Get-ChildItem -LiteralPath $stage -Recurse -Force -File | ForEach-Object {
       $_.FullName.Substring($root.Length).Replace('\','/')
   } | Where-Object { $_ -ne 'output-manifest.json' })
   if (Compare-Object ($actual | Sort-Object) ($output.files.path | Sort-Object)) {
       throw 'Stage file inventory changed'
   }
   foreach ($row in $output.files) { Assert-StageHash (Join-Path $stage $row.path) $row }
   $inputManifest = Get-Content -Raw -Encoding UTF8 -LiteralPath "$stage/input-manifest.json" | ConvertFrom-Json
   foreach ($relative in 'db/wh40k.sqlite','db_sources/mfm/mfm_points.json','db_sources/blacklibrary/units.json') {
       $binding = @($inputManifest.files | Where-Object path -eq $relative)
       $active = (Resolve-Path -LiteralPath (Join-Path (Get-Location).Path $relative) -ErrorAction Stop).Path
       if ($binding.Count -ne 1 -or $binding[0].source -ne $active) {
           throw "Input manifest does not bind active destination: $relative"
       }
   }
   foreach ($row in $inputManifest.files) { Assert-StageHash $row.source $row }
   ```

3. Create a new directory under `db/backups/` for the promotion. Copy each live file that will be replaced there, mirroring its relative path. Hash the backups and match them to `input-manifest.json`. The files eligible for replacement are `db/wh40k.sqlite`, `db_sources/mfm/mfm_points.json` and `db_sources/blacklibrary/units.json`, each from the same relative path under `trial/`. Include the two caches only when changed and approved. Use the matching raw snapshot already in `db_sources/mfm/snapshots/` or copy `trial/db_sources/mfm/raw/` into a new snapshot directory after verifying its receipts. The F1 default plan needs exactly one matching snapshot for the promoted cache. Keep the reviewed downloads manifest and PDFs in their existing workflow.
4. For each approved replacement, copy the trial file to a fresh temporary file next to its active destination. Verify the temporary file against its `trial/` entry in the output manifest. Recheck the original destination against its input-manifest hash immediately before replacing it. Replace changed caches first and the database last using `[System.IO.File]::Replace($temporaryFile, $activeFile, $replaceBackup)` with absolute paths and a fresh `$replaceBackup` path on the same volume. Verify each installed hash against the trial hash. Run `PRAGMA integrity_check` on the installed SQLite database and require `ok`. If a verification or swap fails, keep services stopped and restore each replaced file from its verified backup using the same temporary-file and replace procedure. Move any newly installed raw snapshot back out of the active snapshot directory.
5. Write `promotion-receipt.json` in the backup directory. Record the UTC time, operator, reviewed stage and its output-manifest hash, old and new hashes for every replaced file, backup paths, added snapshot and hashes, and SQLite integrity result. Keep the receipt and stage for rollback. Restart the API with `docker compose start api` and verify readiness before restoring normal operation.
