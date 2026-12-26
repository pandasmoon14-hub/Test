import json
from pathlib import Path
import sys

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
import myravant_witness as w


@pytest.mark.parametrize('profile', ['full', 'retained'])
def test_original_and_altered_witness(tmp_path, monkeypatch, profile):
    repo = tmp_path / 'repo'
    repo.mkdir()
    folder = tmp_path / 'out'
    folder.mkdir()
    source = dict(head='a'*40, dirty=False)
    monkeypatch.setattr(w.dev, 'context', lambda repo: source)
    monkeypatch.setattr(w.dev, 'retained_commands', lambda repo: [('scripts/demo.py', 'demo.json')])
    label, argv = 'pytest', w.dev.pytest_command()
    if profile == 'retained':
        label = 'demo'
        argv = [sys.executable, 'scripts/demo.py', '--output', str(folder/'demo.json')]
        (folder/'demo.json').write_text(json.dumps(dict(repository_sha=source['head'])))
    log = folder/f'00-{label}.log'
    log.write_text('1 passed')
    step = dict(log=str(log), argv=argv, launch_error=None, output_present=True, exit_code=0)
    run = dict(source=source, source_after=source, source_unchanged=True, all_commands_passed=True,
               kind='local_verification', report_version=1, profile=profile, steps=[step], planned_steps=1)
    report = folder/'verification.json'
    report.write_text(json.dumps(run))
    digest = w.assist.digest(w.assist.encoded(w.witness(folder, repo)))
    assert w.compare(folder, digest, repo)['commands'] == 1
    log.write_text('2 passed')
    with pytest.raises(ValueError, match='drift'):
        w.compare(folder, digest, repo)
    log.unlink()
    with pytest.raises(ValueError):
        w.witness(folder, repo)
    report.write_text(json.dumps(dict(run, steps=[])))
    with pytest.raises(ValueError, match='Incomplete'):
        w.witness(folder, repo)
