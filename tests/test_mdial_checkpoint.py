"""Use an isolated Git fixture and one fixed child test. No worker-supplied commands."""
from pathlib import Path
import subprocess
import sys

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
import myravant_checkpoint as cp


def test_recover_with_checked_logs_and_revocation(tmp_path):
    repo = tmp_path / 'repo'
    (repo/'tests').mkdir(parents=True)
    (repo/'.gitignore').write_text('__pycache__/\n.pytest_cache/\n')
    (repo/'tests/test_fixture.py').write_text('def test_one(): assert 1 + 1 == 2\n')
    for args in [('init',), ('add', '.'), ('-c','user.name=Test','-c','user.email=t@example.invalid',
                                       'commit','-m','fixture')]:
        subprocess.run(['git', *args], cwd=repo, check=True)
    rev = cp.assist.dev.context(repo)['head']
    target = 'tests/test_fixture.py::test_one'
    specs = [dict(version=1, task=k, criteria=[dict(id='probe', kind='test', description=k,
              expected_nodes=['tests/test_fixture.py::test_one'], target=target)]) for k in ('first', 'second')]
    tasks = [cp.queue.Task(s['task'], rev, 'test-only', 'verification', (target,), (),
             cp.assist.digest(cp.assist.encoded(s)), needs=('first',) if i else ())
             for i, s in enumerate(specs)]
    scopes = {t.scope() for t in tasks}
    entries, stamps = [], []

    def restore():
        return cp.recover(tasks[::-1], scopes, set(stamps), entries[::-1], repo=repo)

    for task, spec in zip(tasks, specs):
        facts, errors = restore()
        assert not errors and cp.queue.ready(tasks, **facts) == [task]
        directory = tmp_path / task.key
        binding = cp.queue.execution_binding(task, spec, repo=repo, **facts)
        cp.assist.acceptance(spec, directory, repo, timeout=30, binding=binding)
        path = directory / 'proposal.json'
        stamp = cp.checkpoint(task, spec, directory/'acceptance.json', path, repo=repo, **facts)
        entries.append((task.key, spec, path))
        assert task.key in restore()[1]
        stamps.append(stamp)
    facts, errors = restore()
    assert not errors and not cp.queue.ready(tasks, **facts)
    first = stamps.pop(0)
    assert set(restore()[1]) == {'first','second'}
    stamps.append(first)
    assert not restore()[1]
    (tmp_path/'first/probe.log').write_text('tampered')
    facts, errors = restore()
    assert set(errors) == {'first','second'}
    assert cp.queue.state(tasks[1], **facts) == 'blocked-dependency'
    entries.append(entries[0])
    with pytest.raises(ValueError, match='Conflicting'):
        restore()
