"""Independent expectations from the time contract and handchecked fixture cases."""
from fractions import Fraction

from astra_runtime.myravant_tarrow import identity
from astra_runtime.myravant_timed_application import TimedApplication
from tests.test_play_tarrow_time import app, changed, quantity, tick, wet_cloth, workshop
from astra_runtime.domain.persistent_world_water_cleaning import total_water, total_residue


def prepare(world, key):
    if key == 'assemble':
        workshop(world)
        for part in ('repair board', 'repair peg', 'repair cord'):
            changed(world.pickup(part))
        changed(world.start_assembly('workshop assembly'))
        return 'work 4 steps', 3
    wet_cloth(world)
    if key == 'interrupt':
        for _ in range(3):
            changed(world.wait())
        changed(world.start_cleaning('practice panel', 'cleaning cloth'))
        return 'work 2 steps', 1
    assert key == 'dry'
    return 'wait 4 steps', 4


def water_balance(world):
    return total_water(world.water_state) + sum(dict(world.environment_state.evaporated).values())


def check_progress(world, key, progress, panel):
    assert quantity(world, 'adhered', 'practice-panel') == panel, 'unearned cleaning'
    if key == 'assemble':
        task = world.work_state.tasks[-1]
        assert len(task.contributions) == progress, 'unearned contribution'
        assert len(world.connections) == int(progress == 3), 'connection timing'
        assert task.status == ('completed' if progress == 3 else 'active')
    else:
        elapsed = progress + (3 if key == 'interrupt' else 0)
        assert quantity(world, 'water', 'cleaning-cloth') == int(elapsed < 4), 'drying boundary'
        if elapsed < 4:
            assert dict(world.environment_state.credits).get(identity('cleaning-cloth'), 0) == Fraction(elapsed, 4)
        if key == 'interrupt':
            assert not world.work_state.tasks[-1].contributions, 'false cleaning receipt'


def exercise(folder, key, cut):
    world = app(folder)
    request, bound = prepare(world, key)
    origin = tick(world)
    panel = quantity(world, 'adhered', 'practice-panel')
    water, residue = water_balance(world), total_residue(world.water_state)
    stream = world.interval_results_for_request(request)
    assert stream is not None
    receipts = set()
    for progress in range(bound+1):
        if progress == cut:
            digest = world.authoritative_digest()
            stream.close()
            world = TimedApplication.restore(fixture=world.fixture, checkpoint_path=world.checkpoint_path)
            assert world.authoritative_digest() == digest, 'restart drift'
            if progress < bound:
                kind, count, _ = request.split()
                stream = world.interval_results_for_request(f'{kind} {int(count)-progress} steps')
        assert tick(world) == origin + progress
        check_progress(world, key, progress, panel)
        assert water_balance(world) == water and total_residue(world.water_state) == residue
        if progress == bound:
            break
        before = world.authoritative_digest()
        result = next(stream)
        assert result.authoritative_changed and result.checkpoint_digest and result.message.strip()
        assert result.pre_state_digest == before and result.post_state_digest == world.authoritative_digest()
        assert result.logical_time_before == origin+progress and result.logical_time_after == origin+progress+1
        assert result.receipt_id and result.receipt_id not in receipts
        assert result.receipt_id == world.journal[-1]['result']['receipt_id']
        receipts.add(result.receipt_id)
        if key == 'interrupt':
            assert result.failure_class == 'timed_action_interrupted', 'missing timed_action_interrupted'
        else:
            assert not result.failure_class
    assert list(stream) == [], 'continued after stop'
    assert len(receipts) == bound
    before = world.authoritative_digest()
    checkpoint = world.checkpoint_path.read_bytes()
    result = (world.work_step() if key == 'assemble' else
              world.water('wipe', 'practice panel', 'cleaning cloth'))
    assert not result.authoritative_changed and result.message.strip()
    assert world.authoritative_digest() == before and tick(world) == origin+bound
    assert world.checkpoint_path.read_bytes() == checkpoint, 'refusal rewrote checkpoint'
