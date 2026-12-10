"""Replay tests for the authenticated F3 release assets (see the runbook)."""
import hashlib
import importlib
import os
from pathlib import Path
import shutil
import sqlite3
import subprocess
import sys

import pytest
from fastapi.testclient import TestClient

from wiki_engine._io import load_gen_hashes, text_sha256
from wiki_engine.models import WikiPage


ROUTES = (
    ('兽人', 'supa-glowy-fing', 'supa-glowy-fing-dread-mob', '000008877005'),
    ('兽人', 'targetin-squigs', 'targetin-squigs-more-dakka', '000009991004'),
    ('灰暗联盟', 'dêlvwerke-navigator', 'dêlvewerke-navigator', '000010443002'),
    ('灰骑士', 'a-foot-in-the-future', 'one-foot-in-the-future', '000010364004'),
)
WE = ('chaos-predator-annihilator', 'chaos-predator-destructor', 'chaos-rhino')


@pytest.fixture(scope='module')
def assets():
    paths = tuple(os.environ.get(key) for key in ('F3_WIKI_BASELINE', 'F3_WIKI_DB', 'F3_WIKI_REFINED'))
    if not any(paths):
        pytest.skip('F3 release assets are required for the replay tests')
    assert all(paths), 'Set all three F3 release asset paths'
    return tuple(Path(path).resolve(strict=True) for path in paths)


def invoke(assets, out):
    wiki, db, refined = assets
    return subprocess.run(
        [sys.executable, '-B', '-X', 'utf8', '-m', 'wiki_engine.f3_handoff',
         '--wiki', str(wiki), '--db', str(db), '--refined', str(refined), '--out', str(out)],
        capture_output=True, text=True, encoding='utf-8',
    )


def inventory(root):
    return {p.relative_to(root).as_posix(): hashlib.sha256(p.read_bytes()).hexdigest()
            for p in root.rglob('*') if p.is_file()}


def test_clean_replay_preserves_history_and_is_a_second_run_noop(assets, tmp_path, monkeypatch):
    baseline, _, _ = assets
    out = tmp_path / 'wiki'
    result = invoke(assets, out)
    assert result.returncode == 0, result.stderr
    web_api = importlib.import_module('web_api.main')
    original_hashes = load_gen_hashes(baseline)
    generated_hashes = load_gen_hashes(out)
    paths = {'.gen_hashes.json', 'alias-conflicts.md', 'index.md', 'factions/吞世者/index.md'}
    monkeypatch.setattr(web_api, '__file__', str(tmp_path / 'web_api/main.py'))
    client = TestClient(web_api.app)
    for faction, old, new, identity in ROUTES:
        directory = f'factions/{faction}/enhancements'
        old_rel, new_rel = f'{directory}/{old}.md', f'{directory}/{new}.md'
        original = WikiPage.from_markdown((baseline / old_rel).read_text(encoding='utf-8'))
        assert original.fm.id == identity
        response = client.get('/wiki/' + old_rel.removesuffix('.md'))
        assert response.status_code == 200
        raw = response.json()['markdown']
        redirect = WikiPage.from_markdown(raw)
        assert redirect.fm.type == 'redirect' and not redirect.fm.id
        assert f'[[{new_rel}|' in redirect.body
        assert redirect.body.split('## 历史规则（旧版）\n\n')[1] == original.body
        assert generated_hashes[old_rel] == text_sha256(raw) != original_hashes[old_rel]
        target = client.get('/wiki/' + new_rel.removesuffix('.md'))
        assert target.status_code == 200
        assert WikiPage.from_markdown(target.json()['markdown']).fm.id == identity
        assert generated_hashes[new_rel] == text_sha256(target.json()['markdown'])
        assert old_rel not in (out / 'index.md').read_text(encoding='utf-8')
        paths.update((old_rel, f'factions/{faction}/index.md'))
        if faction != '兽人':
            paths.add(new_rel)
    paths.update(f'factions/吞世者/units/{slug}.md' for slug in WE)
    before, after = inventory(baseline), inventory(out)
    assert before.keys() == after.keys()
    assert {rel for rel in before if before[rel] != after[rel]} == paths
    assert after == inventory(Path(__file__).resolve().parents[1] / 'wiki')
    assert original_hashes.keys() == generated_hashes.keys()
    assert len([key for key in original_hashes if original_hashes[key] != generated_hashes[key]]) == 9

    mtimes = {p: p.stat().st_mtime_ns for p in out.rglob('*') if p.is_file()}
    result = invoke(assets, out)
    assert result.returncode == 0, result.stderr
    assert 'already matches' in result.stdout
    assert after == inventory(out)
    assert mtimes == {p: p.stat().st_mtime_ns for p in mtimes}

    page = out / old_rel
    page.write_bytes(page.read_bytes() + b'\r\nManual edit\r\n')
    edited = inventory(out)
    result = invoke(assets, out)
    assert result.returncode != 0 and 'existing output differs' in result.stderr, result.stderr
    assert edited == inventory(out)


@pytest.mark.parametrize('drift', ['manual', 'identity', 'registry', 'database'])
def test_drift_fails_before_creating_output(assets, tmp_path, drift):
    baseline, db, refined = assets
    wiki = tmp_path / 'wiki'
    shutil.copytree(baseline, wiki)
    faction, old, new, identity = ROUTES[-1]
    old_page = wiki / f'factions/{faction}/enhancements/{old}.md'
    new_page = wiki / f'factions/{faction}/enhancements/{new}.md'
    if drift == 'manual':
        old_page.write_bytes(old_page.read_bytes() + b'\r\nManual rule edit\r\n')
    elif drift == 'identity':
        new_page.write_bytes(new_page.read_bytes().replace(identity.encode(), b'000000000001'))
    elif drift == 'registry':
        registry = wiki / '.gen_hashes.json'
        registry.write_bytes(registry.read_bytes().replace(
            load_gen_hashes(wiki)[old_page.relative_to(wiki).as_posix()].encode(), b'0' * 64))
    else:
        changed_db = tmp_path / 'changed.sqlite'
        shutil.copyfile(db, changed_db)
        with sqlite3.connect(changed_db) as conn:
            conn.execute('UPDATE enhancements SET cost = cost + 1 WHERE id = ?', (identity,))
        db = changed_db

    expected_error = 'source database SHA-256' if drift == 'database' else 'pre-handoff wiki SHA-256'
    before = inventory(wiki)
    out = tmp_path / 'generated'
    result = invoke((wiki, db, refined), out)
    assert result.returncode != 0 and expected_error in result.stderr, result.stderr
    assert not out.exists()
    assert inventory(wiki) == before
