"""Replay the reviewed F3 wiki handoff into a separate directory."""
from __future__ import annotations

import argparse
import hashlib
from pathlib import Path
import shutil
import stat
from tempfile import TemporaryDirectory

from db_compile.lifecycle import Lifecycle
from wiki_engine._io import atomic_write_text, load_gen_hashes, save_gen_hashes, text_sha256
from wiki_engine.build_outputs import build_all_outputs
from wiki_engine.crosslinks import inject_all
from wiki_engine.entity_pages import generate_all as generate_entities
from wiki_engine.from_db import generate_all as generate_units
from wiki_engine.lint import generate_alias_conflicts_report, generate_lint_report, run_lint
from wiki_engine.models import WikiPage, WikiPageFrontmatter


# Sorted UTF-8 lines of "SHA-256  relative/path\n", hashed as a single manifest.
BASELINE = 'cd625c13d22919694533a25277be16a8ed40794ada01a2588ab9cb8819c2a7ac'  # b3915e8f7
HANDOFF = '09410a27496e000fd831fc95862ee5ef2ae8447120cd9d17c7bcb91750f27767'   # f3ed255fd
DATABASE = 'd676a56611e195e1b7075000e3b38ea3781fe136414c8d1a92057b0f3cda662b'

ENHANCEMENTS = (
    ('000008877005', '兽人', 'supa-glowy-fing', 'supa-glowy-fing-dread-mob'),
    ('000009991004', '兽人', 'targetin-squigs', 'targetin-squigs-more-dakka'),
    ('000010443002', '灰暗联盟', 'dêlvwerke-navigator', 'dêlvewerke-navigator'),
    ('000010364004', '灰骑士', 'a-foot-in-the-future', 'one-foot-in-the-future'),
)
WORLD_EATERS = (
    ('000002637', 'chaos-predator-annihilator'),
    ('000002636', 'chaos-predator-destructor'),
    ('000002640', 'chaos-rhino'),
)


def _sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open('rb') as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b''):
            digest.update(chunk)
    return digest.hexdigest()


def _plain_stat(path: Path):
    info = path.lstat()
    if stat.S_ISLNK(info.st_mode) or getattr(info, 'st_file_attributes', 0) & stat.FILE_ATTRIBUTE_REPARSE_POINT:
        raise ValueError(f'Linked paths are outside the F3 replay: {path}')
    return info


def _inventory(root: Path) -> dict[str, str]:
    pending = [root]
    files = {}
    while pending:
        path = pending.pop()
        mode = _plain_stat(path).st_mode
        if stat.S_ISDIR(mode):
            pending.extend(path.iterdir())
        elif stat.S_ISREG(mode) and path != root:
            files[path.relative_to(root).as_posix()] = _sha256(path)
        else:
            raise ValueError(f'Expected a wiki directory containing regular files: {path}')
    return files


def _manifest_digest(files: dict[str, str]) -> str:
    return text_sha256(''.join(f'{files[rel]}  {rel}\n' for rel in sorted(files)))


def _entity(text: str, identity: str, kind: str, faction: str, path: str) -> WikiPage:
    page = WikiPage.from_markdown(text)
    if page is None or (page.fm.id, page.fm.type, page.fm.faction) != (identity, kind, faction):
        raise ValueError(f'Unexpected F3 entity for {path}: expected {identity}, {kind}, {faction}')
    return page


def _stage_handoff(baseline: Path, db: Path, refined: Path, workspace: Path) -> Path:
    entities, units, result = (workspace / name for name in ('entities', 'units', 'wiki'))
    for stage in (entities, units, result):
        shutil.copytree(baseline, stage)

    entity_report = generate_entities(db, entities)
    unit_reports = generate_units(db, units, only='WE')
    if entity_report['conflicts'] or any(report['conflicts'] for report in unit_reports):
        raise ValueError('The F3 generators reported protected page conflicts')
    policy = Lifecycle.from_path(db)
    inject_all(entities, entities / 'terms.json', policy=policy)
    inject_all(units, units / 'terms.json', units_only=True, policy=policy)

    hashes = load_gen_hashes(result)
    entity_hashes, unit_hashes = load_gen_hashes(entities), load_gen_hashes(units)

    def read_registered(root, registry, rel):
        text = (root / rel).read_text(encoding='utf-8')
        if registry.get(rel) != text_sha256(text):
            raise ValueError(f'Unregistered or edited page in {root.name}: {rel}')
        return text

    def write_page(rel, text):
        atomic_write_text(result / rel, text, newline='\r\n')
        hashes[rel] = text_sha256(text)

    for identity, faction, old_slug, new_slug in ENHANCEMENTS:
        directory = f'factions/{faction}/enhancements'
        old, new = f'{directory}/{old_slug}.md', f'{directory}/{new_slug}.md'
        original = _entity(read_registered(baseline, hashes, old), identity, 'enhancement', faction, old)
        _entity(read_registered(baseline, hashes, new), identity, 'enhancement', faction, new)
        current = read_registered(entities, entity_hashes, new)
        page = _entity(current, identity, 'enhancement', faction, new)
        stub = read_registered(entities, entity_hashes, old)
        redirect = f'已移至 [[{new}|{page.fm.name_en}]]。'
        expected_stub = WikiPage(WikiPageFrontmatter(id='', type='redirect'), redirect).to_markdown()
        if stub != expected_stub:
            raise ValueError(f'The entity generator did not produce the reviewed redirect for {old}')
        write_page(old, expected_stub + '\n\n## 历史规则（旧版）\n\n' + original.body)
        write_page(new, current)

    for identity, slug in WORLD_EATERS:
        rel = f'factions/吞世者/units/{slug}.md'
        _entity(read_registered(baseline, hashes, rel), identity, 'unit', '吞世者', rel)
        current = read_registered(units, unit_hashes, rel)
        _entity(current, identity, 'unit', '吞世者', rel)
        write_page(rel, current)

    save_gen_hashes(result, hashes, newline='\r\n')
    build_all_outputs(result, policy=policy)
    lint = run_lint(result, refined, auto_fix=False)
    if any(issue.severity == 'error' for issue in lint.issues):
        raise ValueError('The staged F3 wiki contains lint errors')
    reports = (generate_lint_report(lint, result), generate_alias_conflicts_report(lint, result))
    indexes = [result / 'index.md', *result.glob('factions/*/index.md')]
    for path in (*indexes, *reports):
        # Keep the original line endings on unchanged files and the released CRLF on changes.
        previous = baseline / path.relative_to(result)
        text = path.read_text(encoding='utf-8')
        if previous.read_text(encoding='utf-8') == text:
            shutil.copyfile(previous, path)
        else:
            atomic_write_text(path, text, newline='\r\n')
    return result


def replay(wiki: Path, db: Path, refined: Path, out: Path) -> bool:
    """Generate a fresh copy or verify that the existing output already matches."""
    out = out.parent.resolve(strict=True) / out.name
    if any(out.is_relative_to(path.resolve(strict=True)) for path in (wiki, refined)):
        raise ValueError('Choose an output directory outside the input trees')
    if _manifest_digest(_inventory(wiki)) != BASELINE:
        raise ValueError('Unexpected pre-handoff wiki SHA-256 (use a clean b3915e8f7 wiki)')
    if not stat.S_ISREG(_plain_stat(db).st_mode) or _sha256(db) != DATABASE:
        raise ValueError('Unexpected source database SHA-256 (use the installed F3 snapshot)')
    if any(db.with_name(db.name + suffix).exists() for suffix in ('-wal', '-shm', '-journal')):
        raise ValueError('Expected a standalone F3 database snapshot without SQLite sidecars')
    if out.exists() or out.is_symlink():
        if _manifest_digest(_inventory(out)) != HANDOFF:
            raise ValueError('The existing output differs from the reviewed F3 wiki')
        return False

    with TemporaryDirectory(prefix='f3-wiki-', dir=out.parent) as temp:
        workspace = Path(temp)
        snapshot = workspace / 'f3.sqlite'
        shutil.copyfile(db, snapshot)
        if _sha256(snapshot) != DATABASE:
            raise ValueError('The source database changed during the copy')
        baseline = workspace / 'baseline'
        shutil.copytree(wiki, baseline)
        if _manifest_digest(_inventory(baseline)) != BASELINE:
            raise ValueError('The pre-handoff wiki changed during the copy')
        result = _stage_handoff(baseline, snapshot, refined, workspace)
        digest = _manifest_digest(_inventory(result))
        if digest != HANDOFF:
            raise ValueError(f'Generated wiki differs from the reviewed F3 bytes (SHA-256 {digest})')
        if out.exists() or out.is_symlink():
            raise ValueError('The destination appeared during generation')
        result.rename(out)
    return True


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ('wiki', 'db', 'refined', 'out'):
        parser.add_argument(f'--{name}', type=Path, required=True)
    args = parser.parse_args()
    try:
        written = replay(args.wiki, args.db, args.refined, args.out)
    except (OSError, ValueError) as exc:
        parser.exit(1, f'F3 wiki replay: {exc}\n')
    print('F3 wiki handoff generated' if written else 'Output already matches the reviewed F3 wiki')


if __name__ == '__main__':
    main()
