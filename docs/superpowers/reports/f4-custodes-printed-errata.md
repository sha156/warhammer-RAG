# Custodes Printed Product Update preparation

The opt-in check prepares a receipt for the two page 1 changes on the promoted F3 baseline. A successful run sets `ready_to_apply` to `false` and records the missing carriers. It reads pinned scratch files, inspects SQLite in memory, and creates one new JSON receipt in the scratch directory. The default restore does not call it.

The checked baseline is main `b3915e8f7` with the [#117 copied rehearsal](2026-12-07-f55-copied-rehearsal.md). The historical identity work in PR #120 and the 17 superseded Custodes Faction Pack rows are outside this slice. [Slice A source audit](f4-custodes-sources.md)

## Verified entries

Both official PDFs are v1.0, page 1. The document and effective dates are unknown. The catalogue date is 2026-10-14. English SHA-256 is `1adb1ccfde5c11b2e521a6cbe740095ecf3340954c8b1fbfd19f09876afa2357` and Chinese SHA-256 is `2394a43b3099d595c88c5c996a5a3f4e3eaabc8c3c7ae74b3cd01875eaf86482`. The receipt checks the F5.4 excerpts against the original pages and carries separate `en` and `zh` references. [Official English PDF](https://assets.warhammer-community.com/eng_14-10_wh40k_printed_product_updates_adeptus_custodes_updates-fmj4bdwwhh-0qshh8eauk.pdf) · [Official Chinese PDF](https://assets.warhammer-community.com/chi_14-10_wh40k_printed_product_updates_adeptus_custodes_updates-1fv0izscjd-piibatycec.pdf)

| Entry | Current evidence | Stored identities and required carriers |
| --- | --- | --- |
| Auric Champions **Superior Creation** (`000008930003`, parent `000000863`) | The correction returns the model with three wounds and limits use to once per battle per army. F3 MFM ordinal 4 gives 30 points in the raw page, promoted cache, and DB ledger. The IDs are corroborated by the Wahapedia **community mirror**, `Enhancements.csv:28` and `Detachments.csv:3`. | F3 still uses `000008930003` for **Inspirational Exemplar**, on the same parent, at 10 points (Oct 3 MFM ordinal 1). The exact current enhancement is missing. The stored Auric parent carries the old Assemblage of Might rule. Preparation requires an authorized current parent and enhancement carrier plus a decision on the existing ID. |
| Historical Lions of the Emperor **Superior Creation** (`000009987002`, parent `000001029`) | The English and Chinese historical Faction Pack v1.2 pages 5 give the full-wounds rule. Oct 3 MFM ordinal 7 and the stored historical row give 25 points. | The retained row preserves its ID, parent, and rule. The current community mirror gives `000009987002` to **Lightning Descent** (`Enhancements.csv:3`). That reuse supplies no authorization to overwrite the historical row. |
| **Leader**, Shield-Captain on Dawneagle Jetbike (`000001449`) | The correction adds `Leader` / `领袖` to Core Abilities. The F3 raw MFM Leader card lists **Vertus Praetors** and **Gyrfalcon Jetbike Sodality**. The community mirror supplies the ID joins (`Datasheets.csv:7,10,31`, `Datasheets_abilities.csv:2905`, `Datasheets_leader.csv:877,928`). | F3 has a 10e-linked Dawneagle card with an empty Leader footer and no owned Leader ability. Vertus exists. Gyrfalcon (`000004257`) and the attachment table are absent. Applying this entry requires an authorized current Dawneagle card, a current Gyrfalcon target, and an attachment carrier. |

The receipt uses mirror rows for identities and line locators. All points come from official MFM or its promoted ledger. Each missing carrier remains an explicit dependency, including the two scoped card and rule identities that already have older same-ID rows.

## Reproduce on copies

Run from the checkout root with the project Python 3.11 environment. The command tests the pinned F3 database SHA-256 `d676a56611e195e1b7075000e3b38ea3781fe136414c8d1a92057b0f3cda662b`. The retained rehearsal's carrier inventory is checked against that copy and the promoted F3 MFM points cache. The retained Oct 3 page provides the prior price evidence.

```powershell
$Py = 'D:/Project/py/RAG/.venv/Scripts/python.exe'
$F4 = 'D:/Project/f-scratch/f4'
$Slice = Join-Path $F4 'sliceA-20261202'
$History = Join-Path $F4 'history-main-20261207'
$F3 = 'D:/Project/f-scratch/f3/20261207T092658Z/installed'
$Work = Join-Path $F4 "printed-errata-$([guid]::NewGuid().ToString('N'))"
$Stage = Join-Path $Work 'stage'
New-Item -ItemType Directory -Path $Stage -ErrorAction Stop | Out-Null

$Inputs = (Get-Content -Raw -Encoding UTF8 scripts/f4_custodes_printed_errata_sources.json | ConvertFrom-Json).sources
$OutsideSlice = @{
    'f3-db' = Join-Path $History 'f3-seed.sqlite'
    'carrier-review' = Join-Path $History 'f5-errata-carriers.json'
    'f3-mfm-cache' = Join-Path $F3 'db_sources/mfm/mfm_points.json'
}
foreach ($Asset in $Inputs.PSObject.Properties) {
    $RelativePath = $Asset.Value.path
    $From = $OutsideSlice[$Asset.Name]
    if (!$From) { $From = Join-Path $Slice $RelativePath }
    $To = Join-Path $Stage $RelativePath
    New-Item -ItemType Directory -Path (Split-Path -Parent $To) -Force | Out-Null
    Copy-Item -LiteralPath $From -Destination $To -ErrorAction Stop
}

& $Py -I -X utf8 -B scripts/check_f4_custodes_printed_errata.py --stage $Stage
$env:F4_CUSTODES_ERRATA_STAGE = $Stage
& $Py -B -m pytest -q -p no:cacheprovider --basetemp "$Work/focused-tmp" --junitxml "$Work/focused.xml" tests/integration/f4_custodes_printed_errata.py
& $Py -B -m pytest -q -rs -p no:cacheprovider --basetemp "$Work/adjacent-tmp" --junitxml "$Work/adjacent.xml" tests/test_f4_custodes_sources.py tests/test_custodes_lifecycle.py tests/test_db_compile_fp_errata.py tests/test_db_compile_mfm.py tests/test_mfm_sync.py tests/test_source_reconcile.py tests/test_db_compile_update_stages.py
```

The integration file is selected explicitly because it uses the retained host assets. It checks both scoped payloads, refusal on hash drift, preservation of an existing receipt, and a byte-identical replay. Run the check in a fresh stage to generate another receipt.

## Verification

The first integration run failed all 7 cases while the command was absent. The final focused JUnit XML records **9 passed, 0 failures, 0 errors, 0 skips**. Adjacent JUnit XML records **131 passed, 0 failures, 0 errors, 0 skips** with three existing deprecation warnings. Seventeen source originals and their 17 staged copies matched their manifest hashes before and after the run. The generated receipt SHA-256 is `d7dc1b9d3ff10d6c2cf1a67b0a3c97d8bdfe6fe08646ddcc094977c87c26f5a4`. Verification artifacts are in `D:/Project/f-scratch/f4/printed-errata-20261210/`.
