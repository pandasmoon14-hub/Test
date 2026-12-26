import json
from pathlib import Path
import sys

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
import myravant_archive as archive
import myravant_witness as witness


def test_trusted_full_witness_survives_relocation_only(tmp_path, monkeypatch):
    repo = tmp_path/'repo'
    repo.mkdir()
    current = dict(head='a'*40, dirty=False, tracked_diff_sha256='d',
                   guidance_sha256={}, environment=dict(executable=sys.executable))
    monkeypatch.setattr(archive.dev, 'context', lambda repo: current)
    original = tmp_path/'old'
    original.mkdir()
    name = '00-pytest.log'
    (original/name).write_text('3 passed')
    step = dict(log=str(original/name), argv=archive.dev.pytest_command(),
                exit_code=0, launch_error=None)
    report = dict(source=current, source_after=current, source_unchanged=True,
                  profile='full', planned_steps=1, steps=[step], report_version=1,
                  kind='local_verification', all_commands_passed=True)
    (original/'verification.json').write_text(json.dumps(report))
    digest = archive.assist.digest(archive.assist.encoded(witness.witness(original, repo)))
    moved = original.rename(tmp_path/'new')
    current['environment'] = dict(executable='other')
    result = archive.verify_full(moved, digest, repo)
    assert not result['certified'] and not result['rerun']
    assert result['original_environment']['executable'] == sys.executable
    with pytest.raises(ValueError):
        witness.compare(moved, digest, repo)
    for key, bad in [('dirty', True), ('head', 'b'*40), ('guidance_sha256', {'x': 'y'})]:
        before = current[key]
        current[key] = bad
        with pytest.raises(ValueError):
            archive.verify_full(moved, digest, repo)
        current[key] = before
    for bad_digest in (None, '', '0'*64):
        with pytest.raises(ValueError):
            archive.verify_full(moved, bad_digest, repo)
    (moved/name).write_text('4 passed')
    with pytest.raises(ValueError, match='drift'):
        archive.verify_full(moved, digest, repo)
    (moved/name).write_text('3 passed')
    for key, value in [('profile', 'retained'), ('all_commands_passed', False), ('steps', [])]:
        (moved/'verification.json').write_text(json.dumps({**report, key: value}))
        with pytest.raises(ValueError):
            archive.verify_full(moved, digest, repo)


def test_retained_relocation_matches_original_and_rejects_partial(tmp_path, monkeypatch):
    repo = tmp_path/'repo'
    repo.mkdir()
    current = dict(head='a'*40, dirty=False, tracked_diff_sha256='d',
                   guidance_sha256={}, environment=dict(executable=sys.executable))
    monkeypatch.setattr(archive.dev, 'context', lambda repo: current)
    jobs = [('scripts/a.py', 'one.json'), ('scripts/b.py', 'two.json')]
    monkeypatch.setattr(archive.dev, 'retained_commands', lambda repo: jobs)
    original = tmp_path/'old'
    original.mkdir()
    steps = []
    for i, (script, name) in enumerate(jobs):
        log = original/f'{i:02d}-{Path(script).stem}.log'
        log.write_text('success')
        (original/name).write_text(json.dumps({'source_sha': current['head']} if i else {'ok': True}))
        steps.append(dict(argv=[sys.executable, script, '--output', str(original/name)],
                          log=str(log), exit_code=0, launch_error=None, output_present=True))
    report = dict(source=current, source_after=current, source_unchanged=True, profile='retained',
                  planned_steps=2, steps=steps, report_version=1,
                  kind='local_verification', all_commands_passed=True)
    (original/'verification.json').write_text(json.dumps(report))
    digest = archive.assist.digest(archive.assist.encoded(witness.witness(original, repo)))
    moved = original.rename(tmp_path/'new')
    current['environment'] = dict(executable='other')
    result = archive.verify_retained(moved, digest, repo)
    assert result['commands'] == 2 and result['bound_by_runner_only'] == ['one.json']
    assert not result['certified'] and not result['rerun']
    with pytest.raises(ValueError):
        archive.verify_full(moved, digest, repo)
    jobs.reverse()
    with pytest.raises(ValueError, match='command'):
        archive.verify_retained(moved, digest, repo)
    jobs.reverse()
    (moved/'two.json').write_text(json.dumps({'source_sha': 'b'*40}))
    with pytest.raises(ValueError, match='revision'):
        archive.verify_retained(moved, digest, repo)
    (moved/'two.json').write_text(json.dumps({'ok': False}))
    with pytest.raises(ValueError, match='drift'):
        archive.verify_retained(moved, digest, repo)
    (moved/'two.json').unlink()
    with pytest.raises(ValueError, match='missing'):
        archive.verify_retained(moved, digest, repo)
