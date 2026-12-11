# F8 drift archive and GNHF handoff

## Drift archive receipt

The November 1 drift tree was archived on December 10, 2026. The F3 promotion receipt records `promoted` and SQLite integrity `ok` for the December 3 install. The authenticated R8 rerun subsequently completed all 115 questions with exit code 0 and scored 82.6%. F3 answer and source coverage, wiki publication, and PDF adoption remain open. Retiring the original drift tree requires a separate owner decision. [F3 verification PR](https://github.com/sha156/wh40k-oracle/pull/119)

The repository's ignored `archive/f8-drift-20261210/` directory holds `drift.tar`, `MANIFEST.sha256`, and `RECEIPT.json`. The tar contains the full original `archive/drift-20261101/` tree, including the R0 receipt and manifest and the two R1 snapshots. The original tree and earlier bundles remain in place. The tar and the original are on the same volume.

| Measurement | Value |
| --- | --- |
| Free space before archiving | 80,295,215,104 bytes |
| Original and restored tree | 130 files, 9 directories, 48,895,571 bytes each |
| Tar size | 49,152,000 bytes |
| Tar SHA-256 | `cdfc624ab0ae9998a53be00b2107690cc7da955522967c5d1612fedcaf617a2d` |
| Original tree manifest SHA-256 | `4a77ef7d05a3391939c1a9c738b1d1fb0bbb27c2c296112ba4cf52289fe64e35` |
| Restored tree manifest SHA-256 | `4a77ef7d05a3391939c1a9c738b1d1fb0bbb27c2c296112ba4cf52289fe64e35` |

Python created the PAX tar and the full UTF-8 manifest. Each manifest line is a lowercase SHA-256, two spaces, and the relative file path, sorted by path with LF line endings. The original tree matched all 35 entries in its historical R0 manifest and all 130 entries in the retained December 3 staging manifest. Windows `tar.exe` extracted the archive into a new empty scratch directory. The restored tree matched every relative filename, size, and hash, plus all directory names. A separate PowerShell check with `Get-FileHash` matched all 130 restored file hashes. A final source walk matched the pre-archive inventory.

For a recovery check, verify `drift.tar` against the receipt, then run `tar.exe -xf <absolute-path-to-drift.tar> -C <new-empty-scratch-directory>`. Compare the scratch file count and every SHA-256 against `MANIFEST.sha256`. Restore into the live project only with a separate operational decision.

## GNHF commit subjects

The project's `CLAUDE.md` already requires descriptive GNHF commit subjects. Upstream `kunchenguid/gnhf` still used generic summary instructions on the checked default-branch tip, `gnhf-v0.1.53` at `98d6a5f3d588ee6e241558f06dfc0d495e6354d6`. The installed CLI was v0.1.41 at `208c4248d1991ef32e1a5eb9d317624bf1239b06`. Both versions have identical blobs for the prompt, prompt tests, and commit formatter. [Upstream prompt at the checked tip](https://github.com/kunchenguid/gnhf/blob/98d6a5f3d588ee6e241558f06dfc0d495e6354d6/src/templates/iteration-prompt.ts)

The local owner patch is `D:/Project/f-scratch/f8/drift-20261210/gnhf-iteration-summary.patch`. Its SHA-256 is `c98f5e58031370cf01831e1dc4232c776932c445336c225edea0c3ef45fd0732`. It updates `buildIterationPrompt` in `src/templates/iteration-prompt.ts` and adds regression coverage beside it. The new prompt asks the worker to write an imperative subject describing the actual diff, name the report for a report-only diff, and lead with the material code change when a handoff accompanies it. For an iteration without file changes, the worker summarizes a meaningful finding if there is one and sets `success=false` otherwise. `src/core/commit-message.ts` owns the prefix for both presets.

From a clean upstream checkout pinned to `gnhf-v0.1.53`, run `git apply --check <absolute-patch-path>` and `git apply <absolute-patch-path>`. With Node 24 and pnpm 11.1.1, run `pnpm install --frozen-lockfile` and `pnpm exec vitest run src/templates/iteration-prompt.test.ts src/core/commit-message.test.ts`. The new prompt test failed on the original and all 18 focused tests passed with the patch. Type checking and formatting also passed. The selected rollout is project-local only. Use the launcher below; this handoff neither submits the patch upstream nor changes the global installation.

## Run the project-local GNHF

From this repository's root on Windows with Git and Node 24 with npm, run:

```powershell
& .\scripts\gnhf\setup.ps1
node .\scripts\gnhf\gnhf.mjs --version
node .\scripts\gnhf\gnhf.mjs --help
```

Setup fetches the exact upstream commit in `scripts/gnhf/pin.json`, checks the SHA-256 of the tracked patch, applies it, installs from the upstream frozen lockfile with pnpm 11.1.1, and builds and runs the focused prompt and commit-message tests. Upstream source, generated dependencies, npm and pnpm caches, and the built CLI live in the ignored `.gnhf-local/` directory. The upstream MIT license accompanies the patch and the fetched source.

For an offline build with prepared inputs, pass `-Offline -SourceCheckout <path-to-upstream-checkout> -PnpmCli <path-to-pnpm.cjs> -StoreDir <path-to-populated-pnpm-store>`. The checkout must have the pinned commit and its source objects locally. Setup reads committed Git objects, so it does not inherit edits in that checkout. The store must already contain the locked packages.

Use `node .\scripts\gnhf\gnhf.mjs` followed by the usual GNHF arguments. The launcher runs from the repository root, checks the patch and the local build receipt, and disables GNHF telemetry for the launched process. The bare `gnhf` command continues to use the installation on your `PATH`. Each checkout has its own installation. To rebuild, move `.gnhf-local/install` aside and rerun setup. If setup fails, the printed staging directory retains the failure for diagnosis.
