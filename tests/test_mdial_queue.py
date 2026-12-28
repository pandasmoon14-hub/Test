from concurrent.futures import ThreadPoolExecutor
from dataclasses import replace
from pathlib import Path
import sys

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
import myravant_queue as q


SHA = 'a' * 40
A = q.Task('a', SHA, 'owner', 'verification', ('contract',), ('report',), '1' * 64)
B = replace(A, key='b', reads=('report',), writes=('test',), impact=1)
C = replace(A, key='c', writes=('independent',))
FACTS = dict(current=SHA, approved={t.scope() for t in (A, B, C)},
             accepted=(), resources=True, definitions=(A, B, C), verified=())


def test_ready_honors_conflicts_and_blocks_unknowns():
    assert q.ready([C, A, B], **FACTS) == [B, C]
    assert q.ready([A, B, C], **FACTS) == [B, C]
    assert q.ready([A, B, C], **dict(FACTS, resources=False)) == []
    assert q.ready([replace(A, needs=('unknown',)), replace(B, kind='delegation')], **FACTS) == []
    assert q.ready([replace(A, revision='b' * 40)], **FACTS) == []
    assert not q.ready([replace(A, writes=('unreviewed',))], **FACTS)
    blocked = replace(A, needs=('missing',))
    assert q.state(blocked, **dict(FACTS, approved={blocked.scope()}, definitions=(blocked,))) == 'blocked-dependency'
    with pytest.raises(ValueError, match='legacy'):
        q.ready([A], **dict(FACTS, accepted={('a', SHA)}))


def test_expired_lease_and_stale_returns(tmp_path):
    now = [100]
    db = q.Leases(tmp_path, lambda: now[0])
    old = db.claim(A, 1, **FACTS)
    with pytest.raises(ValueError):
        db.claim(B, 2, **FACTS)
    now[0] += 1
    db = q.Leases(tmp_path, lambda: now[0])
    new = db.claim(A, 2, **FACTS)
    assert new == old + 1
    for gen, paths, facts in [(old, [], FACTS), (new, ['other'], FACTS),
                              (new, [], dict(FACTS, approved=set()))]:
        with pytest.raises(ValueError):
            db.release(A, gen, paths, **facts)
    with pytest.raises(ValueError):
        integration = replace(C, kind='integration')
        db.claim(integration, 1, **dict(FACTS, approved={integration.scope()}, definitions=(A, B, integration)))
    assert db.release(A, new, ['report'], **FACTS) == 'review-required'
    with pytest.raises(ValueError):
        db.release(A, new, [], **FACTS)


def test_duplicate_dispatch(tmp_path):
    db = q.Leases(tmp_path)

    def attempt(_):
        try:
            return db.claim(A, 60, **FACTS)
        except ValueError:
            return 0

    with ThreadPoolExecutor(2) as pool:
        assert sorted(pool.map(attempt, range(2))) == [0, 1]


def test_no_paid_or_unknown_route():
    for profile in q.FakeBudget.limits:
        budget = q.FakeBudget(profile)
        for route, price in [('external', 0), ('local-fake', None), ('local-fake', 1),
                             ('local-fake', False), ('native', 0)]:
            with pytest.raises(ValueError):
                budget.simulate(route, price, True)
        if budget.remaining:
            budget.simulate('local-fake', 0, False)
        with pytest.raises(ValueError):
            budget.simulate('local-fake', 0, True)


def test_missing_cost_is_unknown_and_capacity_distinct():
    assert len(q.design()) == 8 and len(q.design(True)) == 40
    a = dict(case='A', start=SHA, criterion='oracle', cache='cold', unit='requests',
             accepted=True, seconds=90, work=100)
    b = dict(a, seconds=30, work=20)
    result = q.compare([(a, b)], build=4, maintenance=1)
    assert result['capacity'] == 4 and result['throughput'] == 3
    assert result['targets'] == {3: True, 4: False, 5: False}
    assert result['reduction'] == .75 and result['break_even_uses'] == 1
    assert q.compare([(a, dict(b, work=None))])['reduction'] is None
    assert q.compare([(a, dict(b, accepted=False))])['capacity'] is None
    for key in ('case', 'unit', 'criterion', 'cache', 'start'):
        with pytest.raises(ValueError):
            q.compare([(a, dict(b, **{key: 'different'}))])


@pytest.mark.parametrize('dependent', [False, True])
def test_scope_reproduction(dependent):
    other = replace(A, writes=('replacement',))
    child = replace(B, needs=('a',))
    facts = snapshot((other, child), (receipt(A),))
    facts['approved'].add(A.scope())
    if dependent:
        assert q.state(child, **facts) == 'blocked-dependency'
    else:
        assert q.state(other, **facts) == 'verification'


def receipt(t, *parents, evidence='2' * 64):
    links = tuple(sorted((r.key, r.fingerprint()) for r in parents))
    return q.Acceptance(t.key, SHA, t.scope(), t.criteria, evidence, links, True)


def snapshot(tasks, records=()):
    return dict(FACTS, definitions=tasks, accepted=records,
                approved={t.scope() for t in tasks},
                verified={r.fingerprint() for r in records})


def test_replacement_propagates_and_unrelated_survives():
    b = replace(B, needs=('a',))
    c = replace(C, needs=('b',))
    d = replace(A, key='d')
    tasks = (c, d, b, A)
    a1, a2 = receipt(A), receipt(A, evidence='3' * 64)
    b1 = receipt(b, a1)
    c1 = receipt(c, b1)
    old = snapshot(tasks, (a1, b1, c1, receipt(d)))
    assert not q.ready(tasks, **old)
    assert all(q.state(t, **old) == 'accepted' for t in tasks)
    new = snapshot(tasks, (a2, b1, c1, receipt(d)))
    assert q.ready(tasks, **new) == [b]
    assert q.state(c, **new) == 'blocked-dependency'
    assert q.state(d, **new) == 'accepted'
    fresh = snapshot(tasks, (a2, receipt(b, a2), c1, receipt(d)))
    assert q.ready(tasks, **fresh) == [c]


def test_changes_and_legacy():
    for t in (replace(A, criteria='9'*64), replace(A, reads=('new',)),
              replace(A, revision='b'*40), replace(A, authority='other')):
        facts = snapshot((t,), (receipt(A),))
        assert q.state(t, **dict(facts, approved={A.scope()})) == 'blocked-authority'
        assert q.state(t, **dict(facts, current=t.revision)) == t.kind
    assert replace(B, needs=('c','a')) == replace(B, needs=('a','c'))
    for tasks, records in [((A,A),()), ((replace(A,needs=('b',)),replace(B,needs=('a',))),()),
                           ((A,), (receipt(A), receipt(A, evidence='3'*64)))]:
        with pytest.raises(ValueError):
            q.state(A, **snapshot(tasks, records))


def test_evidence_and_lease(tmp_path):
    b = replace(B, needs=('a',))
    first = receipt(A)
    valid = snapshot((A,b), (first,))
    for facts in [snapshot((b,), (first,)), snapshot((A,b)),
                  snapshot((A,b), (replace(first, passed=False),)),
                  dict(valid, verified=set()), dict(valid, approved={b.scope()}),
                  dict(valid, accepted=(replace(first, evidence='9'*64),))]:
        assert q.state(b, **facts) == 'blocked-dependency'
        with pytest.raises(ValueError):
            q.Leases(tmp_path).claim(b, 2, **facts)
    now = [1]
    db = q.Leases(tmp_path, lambda: now[0])
    lease = db.claim(b, 2, **valid)
    fresh = snapshot((A,b), (receipt(A, evidence='5'*64),))
    assert q.ready([b], **fresh) == [b]
    with pytest.raises(ValueError):
        db.release(b, lease, [], **fresh)
    for changed in (replace(b, criteria='4'*64), replace(b, authority='changed'),
                    replace(b, writes=('changed',))):
        with pytest.raises(ValueError):
            db.release(changed, lease, [], **snapshot((A,changed), (first,)))
    now[0] += 2
    gen = db.claim(b, 2, **fresh)
    assert db.release(b, gen, [], **fresh) == 'review-required'
    assert q.state(b, **fresh) == b.kind


def test_real_report_requires_attestation_and_intact_log(tmp_path):
    import subprocess
    repo = tmp_path / 'repo'
    (repo / 'tests').mkdir(parents=True)
    (repo / '.gitignore').write_text('__pycache__/\n.pytest_cache/\n')
    (repo / 'tests/test_ok.py').write_text('def test_ok(): assert True\n')
    for args in [('init',), ('add', '.'), ('-c', 'user.name=Test', '-c',
                 'user.email=test@example.invalid', 'commit', '-m', 'fixture')]:
        subprocess.run(['git', *args], cwd=repo, check=True)
    spec = dict(version=1, task='verify', criteria=[dict(id='ok', description='probe',
                kind='test', expected_nodes=['tests/test_ok.py::test_ok'], target='tests/test_ok.py')])
    output = tmp_path / 'out'
    sha = q.assist.dev.context(repo)['head']
    task = replace(A, revision=sha, criteria=q.assist.digest(q.assist.encoded(spec)))
    facts = dict(snapshot((task,)), current=sha)
    binding = q.execution_binding(task, spec, repo=repo, **facts)
    q.assist.acceptance(spec, output, repo, binding=binding)
    path = output / 'acceptance.json'
    record = q.from_report(task, spec, path, repo=repo, **facts)
    assert q.state(task, **dict(facts, accepted=(record,))) == task.kind
    assert q.state(task, **dict(facts, accepted=(record,), verified={record.fingerprint()})) == 'accepted'
    (output / 'ok.log').write_text('tampered')
    with pytest.raises(ValueError):
        q.from_report(task, spec, path, repo=repo, **facts)
