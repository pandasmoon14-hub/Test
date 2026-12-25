"""Independent bounded expectations for #544. No runtime registrations."""
from fractions import Fraction
from itertools import product
import subprocess
import sys

import pytest

from astra_runtime.domain import persistent_world_water_cleaning as water
from astra_runtime.myravant_tarrow import identity
from astra_runtime.myravant_tarrow_water import create_water_fixture
from astra_runtime.myravant_water_application import WaterApplication, parse_water


def balances(state, names):
    return tuple(tuple(dict(column)[n] for n in names)
                 for column in (state.water, state.adhered, state.suspended))


def check_pour(state, profile, names, direction, amount, transition=water.execute):
    """Material balance oracle, computed from remaining fraction and total."""
    before = balances(state, names)
    liquid, adhered, suspended = before
    i, j = direction, 1 - direction
    remaining = liquid[i] - amount
    valid = 0 < amount <= liquid[i] and liquid[j] + amount <= 2
    try:
        after = transition(state, profile, 'pour', (names[i], names[j]), amount)
    except water.WaterCleaningRefusal:
        assert not valid, 'lawful pour refused'
        after = state
    else:
        assert valid, 'unlawful pour committed'
        units, fixed, mobile = balances(after, names)
        assert units[i] == remaining and sum(units) == sum(liquid), 'recipient water'
        assert fixed == adhered, 'wrong compartment'
        assert mobile[i] == suspended[i] * Fraction(remaining, liquid[i]), 'source residue'
        assert sum(mobile) == sum(suspended), 'recipient residue'
    assert before == balances(state, names), 'mutated input'
    return after


def model(names):
    a, b = names
    profile = water.WaterCleaningProfile(
        tuple(water.WaterCleaningAsset(n, 'vessel', 2) for n in names),
        (('pour', a, b), ('pour', b, a)))
    state = water.WaterCleaningState(((a, 2), (b, 0)), ((a, 0), (b, 0)), ((a, 1), (b, 0)))
    return profile, state


def test_all_three_step_histories_including_last_unit_contention():
    actions = list(product(range(2), range(4)))
    for history in product(actions, repeat=3):
        results = []
        for names in (('left', 'right'), ('z', 'a')):
            profile, state = model(names)
            for direction, amount in history:
                state = check_pour(state, profile, names, direction, amount)
                restored = water.state_from_canonical(water.canonical_state(state))
                assert restored == state
                state = restored
            results.append(balances(state, names))
        assert results[0] == results[1], history


def test_oracle_detects_threshold_and_lost_transfer():
    names = ('a', 'b')
    profile, state = model(names)

    def shifted(*args):
        if args[-1] >= 2:
            raise water.WaterCleaningRefusal('mutant')
        return water.execute(*args)

    with pytest.raises(AssertionError, match='lawful pour refused'):
        check_pour(state, profile, names, 0, 2, shifted)
    with pytest.raises(AssertionError, match='recipient water'):
        check_pour(state, profile, names, 0, 1, lambda *args: state)
    with pytest.raises(AssertionError, match='unlawful pour committed'):
        check_pour(state, profile, names, 0, 3, lambda *args: state)


def setup_yard(path):
    app = WaterApplication.new(fixture=create_water_fixture(), checkpoint_path=path)
    for direction in ('south', 'west', 'west', 'west'):
        assert app.move(direction).authoritative_changed
    assert app.pickup('pouring jug').authoritative_changed
    assert app.water('fill', 'wash bucket', 'pouring jug').authoritative_changed
    for direction in ('east', 'east'):
        assert app.move(direction).authoritative_changed
    assert app.pickup('cleaning brush').authoritative_changed
    return app


def test_lost_access_after_parsing_then_recovery(tmp_path):
    app = setup_yard(tmp_path / 'lost.json')
    op, participants, amount = parse_water('scrub sorting board using cleaning brush')
    assert (op, participants, amount) == parse_water('scrub sorting board with cleaning brush')
    assert app.drop('cleaning brush').authoritative_changed
    before = app.authoritative_digest()
    assert not app.water(op, *participants).authoritative_changed
    assert app.authoritative_digest() == before
    assert app.pickup('cleaning brush').authoritative_changed
    assert app.water(op, *participants).authoritative_changed


def test_restore_every_cut_retains_receipts_and_future_refusal(tmp_path):
    actions = [('scrub', 'sorting board', 'cleaning brush'),
               ('rinse', 'cleaning brush', 'pouring jug'),
               ('rinse', 'cleaning brush', 'pouring jug')]
    baseline = None
    for cut in (None, 0, 1, 2, 3):
        app = setup_yard(tmp_path / f'{cut}.json')
        observations = []
        for index in range(len(actions) + 1):
            if index == cut:
                app.save()
                app = WaterApplication.restore(fixture=app.fixture, checkpoint_path=app.checkpoint_path)
            if index < len(actions):
                before = app.authoritative_digest()
                result = app.water(*actions[index])
                assert result.authoritative_changed == (index < 2)
                if index == 2:
                    assert app.authoritative_digest() == before
                observations.append((result.message, result.receipt_id, app.authoritative_digest()))
        assert dict(app.water_state.water)[identity('pouring-jug')] == 3
        assert dict(app.water_state.suspended)[identity('pouring-jug')] == 2
        evidence = observations, app.authoritative_digest(), app.inspect('pouring jug').message
        if baseline is None:
            baseline = evidence
        assert evidence == baseline


def test_terminal_water_restart_and_help(tmp_path):
    path = tmp_path / 'yard.json'

    def terminal(flag, commands):
        return subprocess.run([sys.executable, '-m', 'astra_runtime.myravant_terminal',
                               '--locality', 'tarrow-water', flag, str(path)],
                              input=commands + '\nexit\n', text=True, capture_output=True,
                              cwd=tmp_path, timeout=90, check=True).stdout

    terminal('--checkpoint', 'help work')
    assert not path.exists()
    first = terminal('--checkpoint', 'go south\ngo west\ngo west\ngo west\ntake pouring jug\n'
                     'fill pouring jug from wash bucket\ngo east\ngo east\ntake cleaning brush\n'
                     'scrub sorting board using cleaning brush\nrinse cleaning brush in pouring jug\n'
                     'inspect pouring jug\nsave')
    assert 'Rinse: Cleaning Brush to Pouring Jug.' in first
    for output in (first, terminal('--load', 'inspect pouring jug')):
        assert 'Water: 3/3 unit(s).' in output
        assert 'Suspended residue: 2 unit(s).' in output


def test_hidden_quantity_does_not_change_remote_observation_or_refusal():
    from dataclasses import replace
    outputs = []
    for quantity in (1, 12):
        fixture = create_water_fixture()
        initial = fixture.water_initial
        changed = replace(initial, water=tuple(
            (name, quantity if name == identity('wash-bucket') else amount)
            for name, amount in initial.water))
        app = WaterApplication.new(fixture=replace(fixture, water_initial=changed))
        assert dict(app.water_state.water)[identity('wash-bucket')] == quantity
        before = app.authoritative_digest()
        hidden = app.inspect('wash bucket')
        refused = app.water('fill', 'wash bucket', 'pouring jug')
        assert not refused.authoritative_changed
        assert app.authoritative_digest() == before
        outputs.append((hidden.message, hidden.view, refused.message, refused.failure_class))
    assert outputs[0] == outputs[1]


def test_unresolved_alternative_does_not_choose_a_recipient(tmp_path):
    app = setup_yard(tmp_path / 'targets.json')
    assert app.water('scrub', 'sorting board', 'cleaning brush').authoritative_changed
    before = app.authoritative_digest()
    parsed = parse_water('rinse cleaning brush in pouring jug or rinse basin')
    assert parsed is not None
    assert not app.water(parsed[0], *parsed[1]).authoritative_changed
    assert app.authoritative_digest() == before
    assert app.water('rinse', 'cleaning brush', 'pouring jug').authoritative_changed


def minimize(history, classify, limit=100):
    """Delete one step at a time. Invalid prerequisites return no defect."""
    original = classify(history)
    if not original:
        raise ValueError('No defect to preserve')
    for _ in range(limit):
        for i in range(len(history)):
            candidate = history[:i] + history[i + 1:]
            if classify(candidate) == original:
                history = candidate
                break
        else:
            return history
    raise TimeoutError('Reduction incomplete')


def test_seeded_counterexample_keeps_required_pour_and_same_defect():
    from random import Random

    def classify(history):
        names = ('a', 'b')
        profile, state = model(names)
        for direction, amount in history:
            if amount > dict(state.water)[names[direction]]:
                return None

            def faulty(*args):
                if args[3] == ('b', 'a') and args[4] > 0:
                    return args[0]
                return water.execute(*args)

            try:
                state = check_pour(state, profile, names, direction, amount, faulty)
            except AssertionError as failure:
                return (str(failure).splitlines()[0], direction, amount)
        return None

    rng = Random(544)
    history = [(rng.randrange(2), 0) for _ in range(12)] + [(0, 1), (1, 1)]
    # Zero requests are refused in the real owner. The injected fault must
    # apply only to legal positive return transfers.
    assert classify(history) == ('recipient water', 1, 1)
    assert minimize(history, classify) == [(0, 1), (1, 1)]
    with pytest.raises(TimeoutError):
        minimize(history, classify, limit=1)
    with pytest.raises(ValueError):
        minimize([(1, 1)], classify)


def search_transfer(owner, unit, *, depth=3, budget=256):
    """Two vessels only. Seek one unit each with an even split of suspended residue."""
    if (owner, unit) != ('RT-010', 'water unit') or not 1 <= depth <= 3:
        return 'unsupported', None
    names = ('a', 'b')
    basic, state = model(names)
    profile = water.WaterCleaningProfile(basic.assets, basic.allowed_pairs +
                                         (('fill', 'a', 'b'), ('fill', 'b', 'a')))
    actions = sorted((op, i, n) for op in ('pour', 'fill') for i in (0, 1)
                     for n in ((1, 2) if op == 'pour' else (None,)))
    for length in range(2, depth + 1):
        for history in product(actions, repeat=length):
            if budget <= 0:
                return 'unknown', None
            budget -= 1
            if len({step[0] for step in history}) != 2:
                continue
            # Candidate generation uses only the finite volume model.
            units = [2, 0]
            for op, i, amount in history:
                n = amount if op == 'pour' else min(units[i], 2 - units[1-i])
                if n <= 0 or n > units[i] or n + units[1-i] > 2:
                    break
                units[i] -= n
                units[1-i] += n
            else:
                if units != [1, 1]:
                    continue
                # Replay against the actual bound owner and check both materials.
                current = state
                for op, i, amount in history:
                    current = water.execute(current, profile, op, (names[i], names[1-i]), amount)
                assert balances(current, names) == ((1, 1), (0, 0), (Fraction(1, 2),) * 2)
                return 'candidate', history
    return 'none-within-bound', None


def test_bounded_composition_has_no_authority_or_unbounded_fallback():
    assert search_transfer('RT-010', 'water unit') == ('candidate', (('fill', 0, None), ('pour', 1, 1)))
    assert search_transfer('RT-010', 'water unit', budget=1)[0] == 'unknown'
    assert search_transfer('RT-010', 'water unit', depth=1)[0] == 'none-within-bound'
    assert search_transfer('other', 'water unit')[0] == 'unsupported'
    assert search_transfer('RT-010', 'seconds')[0] == 'unsupported'
