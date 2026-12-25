from concurrent.futures import ThreadPoolExecutor
from dataclasses import replace
from pathlib import Path
import sys

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
import myravant_queue as q


SHA = 'a' * 40
A = q.Task('a', SHA, 'owner', 'verification', ('contract',), ('report',))
B = replace(A, key='b', reads=('report',), writes=('test',), impact=1)
C = replace(A, key='c', writes=('independent',))
FACTS = dict(current=SHA, approved={t.scope() for t in (A, B, C)},
             accepted=set(), resources=True)


def test_ready_honors_conflicts_and_blocks_unknowns():
    assert q.ready([C, A, B], **FACTS) == [B, C]
    assert q.ready([A, B, C], **FACTS) == [B, C]
    assert q.ready([A, B, C], **dict(FACTS, resources=False)) == []
    assert q.ready([replace(A, needs=('unknown',)), replace(B, kind='delegation')], **FACTS) == []
    assert q.ready([replace(A, revision='b' * 40)], **FACTS) == []
    assert not q.ready([replace(A, writes=('unreviewed',))], **FACTS)
    blocked = replace(A, needs=('missing',))
    assert q.state(blocked, **dict(FACTS, approved={blocked.scope()})) == 'blocked-dependency'
    assert not q.ready([A], **dict(FACTS, accepted={('a', SHA)}))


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
        db.claim(integration, 1, **dict(FACTS, approved={integration.scope()}))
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
