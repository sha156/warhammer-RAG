[CmdletBinding()]
param(
    [string]$SourceCheckout,
    [string]$PnpmCli,
    [string]$StoreDir,
    [switch]$Offline
)

$ErrorActionPreference = 'Stop'
Set-StrictMode -Version Latest

function Invoke-Checked {
    param([string]$Command, [string[]]$Arguments)

    & $Command @Arguments
    if ($LASTEXITCODE -ne 0) {
        throw "$Command exited with code $LASTEXITCODE."
    }
}

$pin = Get-Content -LiteralPath (Join-Path $PSScriptRoot 'pin.json') -Raw | ConvertFrom-Json
$patch = Join-Path $PSScriptRoot 'iteration-summary.patch'
if ((Get-FileHash -LiteralPath $patch -Algorithm SHA256).Hash -ne $pin.patchSha256) {
    throw 'The GNHF patch does not match its reviewed SHA-256.'
}
if ($Offline -and (-not $SourceCheckout -or -not $PnpmCli -or -not $StoreDir)) {
    throw 'Offline setup requires -SourceCheckout, -PnpmCli, and -StoreDir.'
}

$source = $pin.upstream
if ($SourceCheckout) { $source = (Resolve-Path -LiteralPath $SourceCheckout).Path }
if ($PnpmCli) { $PnpmCli = (Resolve-Path -LiteralPath $PnpmCli).Path }
$projectRoot = (Resolve-Path -LiteralPath (Join-Path $PSScriptRoot '../..')).Path
$cache = Join-Path $projectRoot '.gnhf-local'
$install = Join-Path $cache 'install'
if (Test-Path -LiteralPath $install) {
    throw "A local install already exists at $install. Use the launcher, or move that install aside before rebuilding."
}
if ($StoreDir) {
    $StoreDir = (Resolve-Path -LiteralPath $StoreDir).Path
} else {
    $StoreDir = Join-Path $cache 'pnpm-store'
}

$staging = Join-Path $cache ('setup-' + [Guid]::NewGuid().ToString('N'))
New-Item -ItemType Directory -Path $staging -Force | Out-Null
Write-Host "Preparing GNHF in $staging"

Push-Location -LiteralPath $staging
$previousEnvironment = @{}
try {
    $environment = @{
        GIT_NO_LAZY_FETCH = $(if ($Offline) { '1' } else { $null })
        GNHF_TELEMETRY = '0'
        GNHF_UMAMI_HOST = $null
        GNHF_UMAMI_WEBSITE_ID = $null
    }
    foreach ($name in $environment.Keys) {
        $previousEnvironment[$name] = [Environment]::GetEnvironmentVariable($name, 'Process')
        [Environment]::SetEnvironmentVariable($name, $environment[$name], 'Process')
    }

    # Read committed objects only. Prepared worktree edits are never copied.
    Invoke-Checked git @('init', '--quiet')
    Invoke-Checked git @('fetch', '--quiet', '--depth=1', '--no-tags', $source, $pin.commit)
    $fetched = Invoke-Checked git @('rev-parse', 'FETCH_HEAD^{commit}')
    if ($fetched -cne $pin.commit) { throw "Unexpected GNHF commit $fetched." }
    Invoke-Checked git @('-c', 'core.autocrlf=false', 'checkout', '--quiet', '--detach', $pin.commit)
    Invoke-Checked git @('apply', '--check', '--index', $patch)
    Invoke-Checked git @('apply', '--index', $patch)

    $package = Get-Content -LiteralPath 'package.json' -Raw | ConvertFrom-Json
    if ($package.packageManager -cne "pnpm@$($pin.pnpmVersion)") {
        throw 'The upstream package manager does not match the setup pin.'
    }
    $manager = 'node'
    $managerArgs = @($PnpmCli)
    if (-not $PnpmCli) {
        $manager = 'npm.cmd'
        $managerArgs = @('--cache', (Join-Path $cache 'npm-cache'), 'exec', '--yes',
            '--package', "pnpm@$($pin.pnpmVersion)", '--', 'pnpm')
    }
    $actualVersion = Invoke-Checked $manager ($managerArgs + @('--version'))
    if ($actualVersion -cne $pin.pnpmVersion) { throw "Unexpected pnpm version $actualVersion." }

    $installArgs = $managerArgs + @('install', '--frozen-lockfile', '--store-dir', $StoreDir)
    if ($Offline) { $installArgs += '--offline' }
    Invoke-Checked $manager $installArgs
    Invoke-Checked $manager ($managerArgs + @('run', 'build'))
    Invoke-Checked $manager ($managerArgs + @('exec', 'vitest', 'run',
        'src/templates/iteration-prompt.test.ts', 'src/core/commit-message.test.ts'))

    $buildFiles = @(Get-ChildItem -LiteralPath 'dist' -File -Recurse | ForEach-Object {
        @{
            path = $_.FullName.Substring($staging.Length + 1).Replace('\', '/')
            sha256 = (Get-FileHash -LiteralPath $_.FullName -Algorithm SHA256).Hash.ToLowerInvariant()
        }
    })
    if ($buildFiles.path -cnotcontains 'dist/cli.mjs') { throw 'The GNHF build did not produce dist/cli.mjs.' }
    $receipt = @{
        commit = $pin.commit
        patchSha256 = $pin.patchSha256
        packageSha256 = (Get-FileHash -LiteralPath 'package.json' -Algorithm SHA256).Hash.ToLowerInvariant()
        files = $buildFiles
    }
    $receipt | ConvertTo-Json -Depth 4 | Set-Content -LiteralPath 'receipt.json' -Encoding ASCII
} finally {
    foreach ($name in $previousEnvironment.Keys) {
        [Environment]::SetEnvironmentVariable($name, $previousEnvironment[$name], 'Process')
    }
    Pop-Location
}

[IO.Directory]::Move($staging, $install)
Write-Host "Project-local GNHF $($package.version) is ready. Run node scripts/gnhf/gnhf.mjs --help."
