"""Real, small pytest children and deliberate interruptions on a disposable checkout."""
from copy import deepcopy
from pathlib import Path
import sys

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
import myravant_schedule as s
from tests.test_mdial_selection import fixture, NODES


def job(key, target, needs=(), exclusive=()):
    return dict(key=key, target=target, nodes=[target], needs=list(needs), exclusive=list(exclusive),
                impact=1, measured_ms=0, external_inputs={})


def setup(tmp_path, body='assert value'):
    repo = fixture(tmp_path, body=body)
    head = s.a.dev.context(repo)['head']
    plan = dict(version=1, authority='reviewed fixture', base=head, head=head, tasks=[
        job('parent', NODES[0]), job('child', NODES[1], ('parent',))])
    folder = tmp_path/'queue'
    return plan, repo, folder


def test_crash_after_publication_and_parent_revocation(tmp_path, monkeypatch):
    plan, repo, folder = setup(tmp_path)
    def run(**kw):
        return s.run(plan, folder, repo=repo, **kw)
    pin = run()['approval']
    with monkeypatch.context() as patch:
        real = s.publish_record
        def crash(path, state):
            if state['attempts'][-1]['status'] == 'passed':
                raise RuntimeError('lost coordinator')
            return real(path, state)
        patch.setattr(s, 'publish_record', crash)
        with pytest.raises(RuntimeError, match='lost coordinator'):
            run(approve=pin)
    observed = run()
    assert observed['pending'] == ['parent']
    with pytest.raises(ValueError, match='tip'):
        run(approve=pin)
    recovered = run(approve=pin, tip=observed['tip'], recover=True)
    assert recovered['launched'] == [] and recovered['recovered'] == ['parent']
    assert recovered['attempts'] == 1 and recovered['waiting'] == ['child']
    review = [recovered['proposals']['parent']]
    second = run(approve=pin, tip=recovered['tip'], reviewed=review)
    assert second['launched'] == ['child']
    assert set(second['proposals']) == {'child', 'parent'}
    both = list(second['proposals'].values())
    done = run(approve=pin, tip=second['tip'], reviewed=both)
    assert done['launched'] == [] and done['tip'] == second['tip']
    for approvals in ([], review*2, ['b'*64]):
        with pytest.raises(ValueError):
            run(approve=pin, tip=done['tip'], reviewed=approvals)
    plan['authority'] = 'changed'
    with pytest.raises(ValueError):
        run(approve=pin, tip=done['tip'], reviewed=both)
    plan['authority'] = 'reviewed fixture'
    (folder/'run-0001'/'check.log').write_text('changed')
    with pytest.raises(ValueError, match='corrupted'):
        run(approve=pin, tip=done['tip'], reviewed=both)


def test_failure_isolation_and_bounded_retry(tmp_path, monkeypatch):
    plan, repo, folder = setup(tmp_path, 'assert value > 1')
    plan['tasks'][1]['needs'] = []
    monkeypatch.setattr(s, 'admission', lambda *args: (2, None))
    def run(**kw):
        return s.run(plan, folder, repo=repo, **kw)
    pin = run()['approval']
    first = run(approve=pin)
    assert first['latest'] == {'parent':'failed', 'child':'passed'}
    assert not (repo/'.pytest_cache').exists()
    assert (folder/'run-0001'/'check.pytest').is_dir()
    log = folder/'run-0002'/'check.log'
    saved = log.read_bytes()
    assert first['retryable'] == ['parent']
    assert run(approve=pin, tip=first['tip'])['attempts'] == 2
    with pytest.raises(ValueError):
        run(approve=pin, tip=first['tip'], retry=['child'])
    last = first
    for n in (3, 4):
        last = run(approve=pin, tip=last['tip'], retry=['parent'])
        assert last['attempts'] == n and last['launched'] == ['parent']
    assert not last['retryable'] and log.read_bytes() == saved
    with pytest.raises(ValueError):
        run(approve=pin, tip=last['tip'], retry=['parent'])


def test_plan_constraints_and_resource_stops(tmp_path):
    plan, repo, folder = setup(tmp_path)
    for override in (dict(key='parent'), dict(needs=['missing']), dict(needs=['child']),
                     dict(nodes=[]), dict(command=['sh']), dict(key='../outside'), dict(impact=True),
                     dict(target='../file.py'), dict(nodes=[NODES[0]]), dict(exclusive=['a','a'])):
        bad = deepcopy(plan)
        bad['tasks'][1].update(override)
        with pytest.raises(ValueError):
            s.run(bad, folder, repo=repo)
    for job_spec in plan['tasks']:
        job_spec.update(needs=[], exclusive=['fixture'])
    first = s.run(plan, folder, repo=repo)
    assert first['ready'] == ['child']
    with pytest.raises(ValueError):
        s.run(plan, folder, approve=first['approval'], workers=3, repo=repo)
    result = s.run(plan, folder, approve=first['approval'], reserve=10**22, repo=repo)
    assert result['stop'] == 'disk reserve' and not result['launched']
    with s.journal.lock(folder, True), pytest.raises(OSError):
        s.run(plan, folder, repo=repo)


def test_launch_intent_never_becomes_a_pass(tmp_path, monkeypatch):
    plan, repo, folder = setup(tmp_path)
    def run(**kw):
        return s.run(plan, folder, repo=repo, **kw)
    pin = run()['approval']
    with monkeypatch.context() as patch:
        def fail(*args, **kwargs):
            raise RuntimeError('no child')
        patch.setattr(s.a, 'acceptance', fail)
        with pytest.raises(RuntimeError):
            run(approve=pin)
    state = run()
    assert state['pending'] == ['parent'] and not state['proposals']
    with pytest.raises(ValueError, match='expire'):
        run(approve=pin, tip=state['tip'], recover=True)
    with s.q.Leases(folder).transaction() as db:
        db.execute('UPDATE lease_v1 SET expires=1')
    resumed = run(approve=pin, tip=state['tip'], recover=True)
    assert resumed['latest'] == {'parent':'interrupted'} and not resumed['proposals']
    assert resumed['retryable'] == ['parent'] and not resumed['launched']
