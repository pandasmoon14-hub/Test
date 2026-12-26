import json
import os
from pathlib import Path
import subprocess
import sys

import pytest

SCRIPTS = Path(__file__).resolve().parents[1]/'scripts'
sys.path.insert(0, str(SCRIPTS))
import myravant_journal as j
import myravant_witness as w


@pytest.fixture
def case(tmp_path):
    repo, out = tmp_path/'repository', tmp_path/'records'
    (repo/'scripts').mkdir(parents=True)
    (repo/'.github/workflows').mkdir(parents=True)
    (repo/'.github/workflows/ci.yml').write_text(''.join(
        f'  run: python scripts/report_myravant_{name}.py --output {name}.json\n'
        for name in ('first', 'second')))
    for name in ('first', 'second'):
        (repo/f'scripts/report_myravant_{name}.py').write_text("""
from pathlib import Path
import sys
p = Path(sys.argv[-1])
print(p.name)
with (p.parent/'calls').open('a') as f:
    print(p.name, file=f)
if (p.parent.parent/'fail').exists():
    p.write_text('partial')
    sys.exit(7)
if not (p.parent.parent/'omit').exists():
    p.write_text('{"valid":true}')
""")
    for args in (['init', '-q'], ['add', '.'], ['-c', 'user.name=Fixture',
                 '-c', 'user.email=fixture@example.invalid', 'commit', '-qm', 'fixture']):
        subprocess.run(['git', *args], cwd=repo, check=True)
    return repo, out


def test_interrupted_after_receipt(case):
    repo, out = case
    script = """
import sys, os
sys.path.insert(0,sys.argv[1])
import myravant_journal as j
save = j.save
def interrupt(path, state):
    save(path, state)
    if state['receipts']:
        os._exit(27)
j.save = interrupt
j.run(*sys.argv[2:])
"""
    assert subprocess.run([sys.executable, '-c', script, SCRIPTS, repo, out]).returncode == 27
    assert not (out/'verification.json').exists()
    restart = script.split('save =')[0] + 'sys.exit(j.run(*sys.argv[2:], resume=True))'
    for _ in range(2):
        subprocess.run([sys.executable, '-c', restart, SCRIPTS, repo, out], check=True)
    assert (out/'calls').read_text().splitlines() == ['first.json', 'second.json']
    evidence = w.witness(out, repo)
    assert evidence['commands'] == 2 and evidence['certified'] is False


@pytest.mark.parametrize('cause', ['source', 'environment', 'missing', 'output', 'log',
                                   'journal', 'old', 'injected', 'receipt'])
def test_no_stale_promotion(case, monkeypatch, cause):
    repo, out = case
    assert j.run(repo, out, stop_after=1) == 3
    journal = out/'journal.json'
    if cause == 'source':
        (repo/'scripts/report_myravant_first.py').write_text('pass')
        j.dev.git(repo, '-c', 'user.name=Fixture', '-c', 'user.email=a@b.invalid',
                  'commit', '-qam', 'drift')
    elif cause == 'environment':
        monkeypatch.setenv('PYTHONHASHSEED', '793')
    elif cause == 'missing':
        (out/'first.json').unlink()
    elif cause == 'old':
        journal.unlink()
    elif cause == 'receipt':
        state = json.loads(journal.read_bytes())['state']
        state['receipts'][0]['step']['argv'][1] = 'other.py'
        j.save(journal, state)
    else:
        target = {'journal': journal, 'log': next(out.glob('*.log')),
                  'output': out/'first.json', 'injected': out/'second.json'}[cause]
        target.write_bytes(target.read_bytes() + b'!' if target.exists() else b'{}')
    with pytest.raises(ValueError):
        j.run(repo, out, resume=True)
    assert not (out/'verification.json').exists()
    assert (out/'calls').read_text().splitlines() == ['first.json']


@pytest.mark.parametrize('flag', ['fail', 'omit'])
def test_failed_attempt_retried(case, flag):
    repo, out = case
    marker = repo.parent/flag
    marker.touch()
    assert j.run(repo, out) == 1
    assert not (out/'verification.json').exists()
    marker.unlink()
    assert j.run(repo, out, True) == 0
    assert list(out.glob('attempt-00-*/*.log'))
    assert (out/'calls').read_text().splitlines() == ['first.json', 'first.json', 'second.json']
    (out/'verification.json').write_text('{}')
    with pytest.raises(ValueError):
        j.run(repo, out, True)


@pytest.mark.skipif(os.name != 'posix', reason='inherited flock is POSIX only')
def test_lost_worker_result(case, monkeypatch):
    repo, out = case
    real = j.dev.run_step

    def interrupt(*args, **kwargs):
        real(*args, **kwargs)
        raise KeyboardInterrupt

    with monkeypatch.context() as patch:
        patch.setattr(j.dev, 'run_step', interrupt)
        with pytest.raises(KeyboardInterrupt):
            j.run(repo, out)
    with j.lock(out, True), pytest.raises(BlockingIOError):
        j.run(repo, out, True)
    assert j.run(repo, out, True) == 0
    assert list(out.glob('attempt-00-*/first.json'))
    assert (out/'calls').read_text().splitlines() == ['first.json', 'first.json', 'second.json']


def test_final_publish_loss_and_relocation(case, monkeypatch):
    import shutil
    import myravant_archive as archive
    repo, out = case
    publish = j.publish

    def interrupt(path, value):
        if path.name == 'verification.json':
            raise KeyboardInterrupt
        publish(path, value)

    with monkeypatch.context() as patch:
        patch.setattr(j, 'publish', interrupt)
        with pytest.raises(KeyboardInterrupt):
            j.run(repo, out)
    assert j.run(repo, out, True) == 0
    assert len((out/'calls').read_text().splitlines()) == 2
    pin = w.assist.digest(w.assist.encoded(w.witness(out, repo)))
    copy = shutil.copytree(out, out.parent/'relocated')
    assert archive.verify_retained(copy, pin, repo)['commands'] == 2
    with (copy/'journal.json').open('ab') as f:
        f.write(b' ')
    with pytest.raises(ValueError, match='journal'):
        archive.verify_retained(copy, pin, repo)


def test_wrong_revision(case, monkeypatch):
    repo, out = case
    original = j.dev.run_step

    def wrong(argv, *args, **kwargs):
        result = original(argv, *args, **kwargs)
        Path(argv[-1]).write_text('{"repository_sha":"wrong"}')
        return result

    monkeypatch.setattr(j.dev, 'run_step', wrong)
    with pytest.raises(ValueError, match='revision'):
        j.run(repo, out)
    assert not (out/'verification.json').exists()


def test_resource_stops_and_recovered_history(case, monkeypatch):
    import sqlite3
    from contextlib import closing
    import myravant_runs as runs
    repo, folder = case
    history = repo.parent/'stats'
    with pytest.raises(ValueError):
        j.run(repo, folder, seconds=-1)
    assert j.run(repo, folder, reserve=2**62) == 3
    assert not (folder/'calls').exists()
    assert runs.record(repo, folder, history)['completed'] == 0
    with monkeypatch.context() as patch:
        # Patch the journal clock only. Git and subprocess timeouts retain real time.
        from types import SimpleNamespace
        patch.setattr(j, 'time', SimpleNamespace(monotonic=iter([10, 11]).__next__))
        assert j.run(repo, folder, True, seconds=1) == 3
    assert not (folder/'calls').exists()
    assert j.run(repo, folder, True, stop_after=1, seconds=60, reserve=1) == 3
    first = runs.record(repo, folder, history)
    assert first['completed'] == 1 and first['successful_seconds'] > 0
    assert first['next_command'].endswith('second.py') and not first['assembled']
    previous = (folder/'journal.json').read_bytes()
    assert j.run(repo, folder, True) == 0
    final = runs.record(repo, folder, history)
    assert final['assembled'] and final['output_bytes'] > first['output_bytes']
    assert final == runs.record(repo, folder, history)
    with closing(sqlite3.connect(history/'retained.sqlite3')) as db:
        assert db.execute('SELECT count,tip FROM observations').fetchall() == [(2, final['tip'])]
    (folder/'verification.json').unlink()
    (folder/'journal.json').write_bytes(previous)
    with pytest.raises(ValueError, match='Regression'):
        runs.record(repo, folder, history)


def test_measurement_keeps_failures(case):
    import myravant_runs as runs
    repo, folder = case
    history = repo.parent/'stats'
    (repo.parent/'fail').touch()
    assert j.run(repo, folder) == 1
    failed = runs.record(repo, folder, history)
    assert failed['pending'] == 0 and failed['failed_seconds'] > 0
    (repo.parent/'fail').unlink()
    assert j.run(repo, folder, True) == 0
    assert runs.record(repo, folder, history)['recorded_failures'] == 1
    with pytest.raises(ValueError):
        runs.record(repo, folder, folder)
    (folder/'first.json').unlink()
    with pytest.raises(ValueError):
        runs.record(repo, folder, history)


def test_optional_parent_stubs_do_not_describe_child_dependencies(monkeypatch, tmp_path):
    import types
    monkeypatch.syspath_prepend(str(tmp_path))
    expected = j.environment({})
    for stub in (types.SimpleNamespace(csRGB=None, Page=object), types.ModuleType('fitz')):
        monkeypatch.setitem(sys.modules, 'fitz', stub)
        assert j.environment({}) == expected
    module = tmp_path/'fitz.py'
    module.write_text("raise AssertionError('observation must not import dependencies')")
    assert j.environment({})['modules']['fitz'] == str(module)
    assert j.environment({}) != expected
