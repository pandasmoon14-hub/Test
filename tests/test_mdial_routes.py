"""Compare generated calls to player requests on independently prepared worlds."""
from dataclasses import replace
import pytest

from astra_runtime import myravant_material_application as material
from astra_runtime import myravant_water_application as water
from astra_runtime.myravant_tarrow_water import execute_water_locality_request
from astra_runtime.myravant_tarrow_material import execute_material_locality_request
from tests.test_mdial_bindings import adapter
from tests.test_mdial_water import setup_yard
from tests.test_play_material import app, go, put


def prepare(key, directory):
    directory.mkdir()
    if key == 'water':
        world = setup_yard(directory/'water.json')
        assert world.water('scrub', 'sorting board', 'cleaning brush').authoritative_changed
        return world
    world = app(directory)
    go(world, 'east', 'east')
    put(world, 'screen cloth', 'document box')
    assert world.pickup('screen cord').authoritative_changed
    return world


def observe(world, invoke, reload_world):
    before = world.authoritative_digest()
    history = len(world.journal)
    result = invoke(world)
    assert result is not None, 'missing application route'
    assert result.authoritative_changed and result.pre_state_digest == before, 'qualification'
    assert result.post_state_digest == world.authoritative_digest() != before, 'transition'
    assert len(world.journal) == history + 1, 'commit count'
    receipt = world.journal[-1]['result']
    assert result.receipt_id and result.receipt_id == receipt['receipt_id'], 'receipt'
    assert result.message.strip(), 'feedback'
    assert result.checkpoint_digest, 'persistence'
    saved = reload_world(world)
    assert saved is not world and saved.journal == world.journal, 'replay'
    assert saved.authoritative_digest() == result.post_state_digest, 'restart'
    refusal = invoke(saved)
    assert not refusal.authoritative_changed and refusal.failure_class, 'expected refusal'
    assert saved.authoritative_digest() == result.post_state_digest, 'refusal changed state'
    assert saved.journal == world.journal, 'refusal changed journal'
    return receipt, result.message, refusal.failure_class, refusal.message


@pytest.mark.parametrize('key,dispatch,request_text,owner,symbol', [
    ('water', execute_water_locality_request, 'rinse cleaning brush in pouring jug',
     water, 'execute'),
    ('material', execute_material_locality_request, 'tie screen cloth to notice board using screen cord',
     material, 'execute_material'),
])
def test_request_and_generated_call_agree_after_restart(
        tmp_path, monkeypatch, key, dispatch, request_text, owner, symbol):
    module = adapter(tmp_path, key)
    player = prepare(key, tmp_path/'player')
    generated = prepare(key, tmp_path/'generated')
    assert generated.authoritative_digest() == player.authoritative_digest()
    calls = []
    original = getattr(owner, symbol)

    def trace(*args, **kwargs):
        calls.append(symbol)
        return original(*args, **kwargs)

    def request(world):
        parsed = dispatch(world, request_text)
        assert parsed and parsed[0] == key
        return parsed[1]

    def reload_player(world):
        return type(world).restore(fixture=world.fixture, checkpoint_path=world.checkpoint_path)

    def traced(invoke):
        def run(world):
            index = len(calls)
            result = invoke(world)
            if result.authoritative_changed:
                assert len(calls) == index + 1, 'owner invocation'
            return result
        return run

    monkeypatch.setattr(owner, symbol, trace)
    expected = observe(player, traced(request), reload_player)
    assert observe(generated, traced(module.apply), module.reload) == expected


@pytest.mark.parametrize('field,invalid,reason', [
    ('receipt_id', '', 'receipt'), ('message', '', 'feedback'),
    ('checkpoint_digest', None, 'persistence'), ('post_state_digest', 'stale', 'transition')
])
def test_broken_result_links_fail(tmp_path, field, invalid, reason):
    world = prepare('water', tmp_path/'world')
    module = adapter(tmp_path, 'water')
    with pytest.raises(AssertionError, match=reason):
        observe(world, lambda w: replace(module.apply(w), **{field: invalid}), module.reload)


def test_live_object_cannot_substitute_for_restoration(tmp_path):
    world = prepare('material', tmp_path/'world')
    module = adapter(tmp_path, 'material')
    with pytest.raises(AssertionError, match='replay'):
        observe(world, module.apply, lambda w: w)


def test_material_history_keeps_qualification_and_exact_defect():
    from scripts.myravant_reduce import minimize

    def classify(history):
        world = app()
        go(world, 'east', 'east')
        put(world, 'screen cloth', 'document box')
        for raw in history:
            if raw == 'carry':
                if not world.pickup('screen cord').authoritative_changed:
                    return None
                continue
            result = execute_material_locality_request(world, raw)[1]
            if not result.authoritative_changed:
                return None
            if raw.startswith('untie'):
                # Fault limited to the observed result, never the owner.
                result = replace(result, receipt_id='')
            if not result.receipt_id:
                return ('missing receipt', raw)
        return None

    tie = 'tie screen cloth to notice board using screen cord'
    untie = 'untie screen cord'
    steps = ['carry', tie, untie, tie, untie]
    assert minimize(steps, classify) == ['carry', tie, untie]
    assert steps == ['carry', tie, untie, tie, untie]


def test_reducer_preserves_failure_type_and_bounds_attempts():
    from scripts.myravant_reduce import minimize
    calls = []

    def classify(history):
        calls.append(history)
        return 'A' if 'a' in history else 'B'

    assert minimize(['b', 'a'], classify) == ['a']
    calls.clear()
    with pytest.raises(TimeoutError):
        minimize(['b', 'a'], classify, limit=2)
    assert len(calls) == 2
    outcomes = iter(["first", "different"])
    with pytest.raises(ValueError, match='reproduce'):
        minimize([], lambda _: next(outcomes))
