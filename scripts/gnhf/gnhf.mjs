import { spawnSync } from 'node:child_process';
import { createHash } from 'node:crypto';
import { readFileSync } from 'node:fs';
import { fileURLToPath } from 'node:url';

function sha256(url) {
  return createHash('sha256').update(readFileSync(url)).digest('hex');
}

try {
  const root = new URL('../../', import.meta.url);
  const install = new URL('.gnhf-local/install/', root);
  const pin = JSON.parse(readFileSync(new URL('pin.json', import.meta.url), 'utf8'));
  const receipt = JSON.parse(readFileSync(new URL('receipt.json', install), 'utf8'));
  const patch = new URL('iteration-summary.patch', import.meta.url);
  if (receipt.commit !== pin.commit || receipt.patchSha256 !== pin.patchSha256 ||
      sha256(patch) !== pin.patchSha256) {
    throw new Error('The installed source or reviewed patch does not match the project pin.');
  }

  const cliPath = 'dist/cli.mjs';
  if (sha256(new URL('package.json', install)) !== receipt.packageSha256 ||
      !receipt.files.some(file => file.path === cliPath) || receipt.files.some(file =>
    !/^dist\/(?:[\w.-]+\/)*[\w.-]+$/.test(file.path) ||
    file.path.split('/').some(segment => segment === '.' || segment === '..') ||
    sha256(new URL(file.path, install)) !== file.sha256
  )) {
    throw new Error('The local GNHF build does not match its setup receipt.');
  }

  const cli = fileURLToPath(new URL(cliPath, install));
  const result = spawnSync(process.execPath, [cli, ...process.argv.slice(2)], {
    cwd: fileURLToPath(root),
    env: { ...process.env, GNHF_TELEMETRY: '0' },
    stdio: 'inherit',
  });
  if (result.error) throw result.error;
  process.exitCode = result.status ?? 1;
} catch (error) {
  console.error(`Project-local GNHF: ${error.message}`);
  console.error('Build it with scripts/gnhf/setup.ps1. See docs/operations/f8-drift-archive.md.');
  process.exitCode = 1;
}
