"""Bounded words, isolated real guard mutations and reduction stability."""
import inspect
from pathlib import Path
import sys

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
import myravant_failures as faults
import myravant_models as m
from myravant_reduce import reduce_record


def test_absorption_consent_and_exclusive_stock(tmp_path):
    contact = m.explore(m.Contact(), 2)
    assert contact['enumerated'] == 56 and all(contact['outcomes'][k] for k in ('settled', 'rejected'))
    for limit in (2, 3):
        model = m.Participation(limit)
        result = m.explore(model, 2)
        assert result['enumerated'] == 182 and result['outcomes']['unchanged']
        short, exact, long = [m.replay(model, word) for word in m.ref.withdrawal_boundary(limit)]
        assert model.read(short[0]).phase == 'blocked'
        assert model.read(exact[0]).phase == 'withdrawn'
        assert exact[0] == long[0] and long[1][-1] == 'rejected'
    stock = m.explore(m.Reservations(tmp_path), 2)
    assert set(stock['conflicts']) == {'lift + tie', 'tie + lift'}
    for d, budget in ((6, 100), (0, 100), (1, True)):
        with pytest.raises(ValueError):
            m.explore(m.Contact(), d, budget=budget)


def isolate(fn, old, new):
    """Use a copy of the tracked owner function, never edit a live binding."""
    text = inspect.getsource(fn)
    assert text.count(old) == 1
    scope = fn.__globals__.copy()
    exec(compile(text.replace(old, new), '<isolated guard control>', 'exec'), scope)
    return scope[fn.__name__]


def test_disable_actual_consent_and_rate_guards():
    allow = isolate(m.actor.accept, 'if not qualified:', 'if False:')
    class Permission(m.Participation):
        def apply(self, state, action, step):
            task = m.actor.Participation('task', 'worker', 'requester', 'cleaning', 'blot',
                                         ('panel',), 'shop', 'accepted', 'prior', 0)
            return allow(state, task, 'request', qualified=False)
    fast = isolate(m.water.execute, ' - water[target], rate)', ' - water[target], rate+1)')
    class Extra(m.Contact):
        def apply(self, state, action, step):
            return fast(state, self.law, 'scoop', ('panel', 'jug'))
    for control, mutant, action, failure in (
            (m.Participation(3), Permission(3), 'decline', 'unqualified action'),
            (m.Contact(), Extra(), 'scoop', 'differential result')):
        before = m.replay(control, [action])
        with pytest.raises(ValueError, match=failure):
            m.replay(mutant, [action])
        assert before == m.replay(control, [action])


def test_stable_reductions_and_budgets():
    signatures = set()
    for case in faults.CASES:
        result = faults.reduce_case(case, 544, 'e'*40)
        assert not result['exhausted'] and not result['globally_minimal']
        assert result['evaluations'] <= result['budget']
        assert 'notes' in result['original'] and 'notes' not in result['reduced']
        signatures.add(result['signature'].split('/')[1])
        if case == 'visibility':
            assert result['reduced']['trace'] == result['reduced']['terminal'] == ['agreed']
    assert len(signatures) == len(faults.CASES) == 8
    args = dict(revision='e'*40, command='pytest -k stable_reductions')
    def classify(s):
        return 'underflow' if s['position'] <= -5 else 'another failure'
    def valid(s):
        return 'position' in s
    data = dict(position=-27, history=['open', 'cancel'])
    r = reduce_record(data, classify, valid=valid, **args)
    assert r['reduced'] == dict(position=-5) and r['rejected'] == ['another failure']
    assert r['rejected_prerequisites']
    tiny = reduce_record(data, classify, limit=4, valid=valid, partial=True, **args)
    assert tiny['exhausted'] and tiny['evaluations'] == 4 and tiny['reduced'] == data
    with pytest.raises(ValueError):
        reduce_record(data, classify, coupled=('left', 'right'), **args)


def test_shared_stock_player_priority_order_and_replay(tmp_path):
    for n in (1, 2, 3):
        for reverse in (False, True):
            for scoop in (False, True):
                result = m.ref.shared_stock(n, reverse, scoop)
                assert result['panel'] == 0
                assert result['cloth'] + result['felt'] + result['jug'] == n
                assert result['jug'] == (min(n,2) if scoop else 0)
                assert (result['completion'] is None) == (scoop and n <= 2)
    for n in (False, 0, 4, 1.5):
        with pytest.raises(ValueError):
            m.ref.shared_stock(n, False, False)
    assert m.ref.shared_stock(1, False, False)['completion'] == 'oren'
    assert m.ref.shared_stock(1, True, False)['completion'] == 'tali'
    # The player takes two first. Only the first eligible participant gets the last unit.
    row = m.contest(tmp_path/'replay.json', 3, True, True)
    assert row['observed']['completion'] == 'tali' and row['observed']['increments'] == {'oren':0, 'tali':1}
    assert row['dispositions']['oren'] == 'externally_satisfied'
    assert [s['ticks'] for s in row['snapshots']] == [0, 1, 2]
