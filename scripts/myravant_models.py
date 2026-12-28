"""Compare bounded owner executions with the separate developer reference models."""
import argparse
from collections import Counter
from dataclasses import asdict
from fractions import Fraction
import json
from pathlib import Path
import tempfile

import myravant_assist as a
import myravant_contracts as contracts
import myravant_fixtures as fixtures
from myravant_expect import require
import myravant_reference as ref

from astra_runtime.domain import persistent_world_actor_participation as actor
from astra_runtime.domain import persistent_world_material as stock
from astra_runtime.domain import persistent_world_water_cleaning as water


class Contact:
    profile = 'surface-water'
    assumptions = 'RT-010 only. No passive interval, evaporation, movement or implicit cleaning.'
    names = ('panel', 'jug', 'cloth', 'felt')
    operations = {
        'blot': ('blot', 'panel', 'cloth'), 'scoop': ('scoop', 'panel', 'jug'),
        'felt': ('blot', 'panel', 'felt'), 'wring': ('wring', 'cloth', 'jug'),
        'press': ('press', 'felt', 'cloth'), 'spill': ('spill', 'jug', 'panel'),
        'overflow': ('spill', 'jug', 'panel')}
    actions = tuple(operations)
    failure = water.WaterCleaningRefusal
    initial = ref.Liquid()
    cuts = [('blot', 'blot', 'scoop', 'wring', 'spill'),
            ('felt', 'press', 'scoop', 'press', 'wring'),
            ('scoop', 'scoop', 'blot'), ('blot', 'felt', 'press', 'wring')]
    law = water.WaterCleaningProfile((
        water.WaterCleaningAsset('jug', 'vessel', 3),
        water.WaterCleaningAsset('panel', 'surface', 3, 3, 2),
        water.WaterCleaningAsset('cloth', 'absorbent', 2, 2, 1),
        water.WaterCleaningAsset('felt', 'absorbent', 3, 3, 2)),
        tuple(dict.fromkeys(operations.values())))

    def start(self):
        return water.WaterCleaningState(
            (('panel', 3), ('jug', 0), ('felt', 0), ('cloth', 0)),
            (('panel', 1), ('jug', 0), ('felt', 0), ('cloth', 0)),
            (('panel', 2), ('jug', 0), ('felt', 0), ('cloth', 0)))

    def read(self, value):
        water.validate(value, self.law)
        require(sum(v for _, v in value.water) == 3 and
                sum(v for _, v in value.suspended + value.adhered) == Fraction(3), 'conservation')
        return ref.Liquid(*(tuple(dict(rows)[name] for name in self.names)
                            for rows in (value.water, value.suspended, value.adhered)))

    def apply(self, state, action, step):
        which, left, right = self.operations[action]
        return water.execute(state, self.law, which, (left, right), {'spill': 1, 'overflow': 4}.get(action))

    def expected(self, state, action, step):
        return ref.contact(state, action)

    def reopen(self, value):
        raw = a.encoded(water.canonical_state(value))
        restored = water.state_from_canonical(json.loads(raw))
        water.validate(restored, self.law)
        require(raw == a.encoded(water.canonical_state(restored)), 'serialization divergence')
        return restored


class Participation:
    profile = 'actors'
    assumptions = 'AFQR-11/12. Explicit consent and due flags. One participant and task. No scheduling claim.'
    actions = ('join', 'decline', 'pause', 'resume', 'denied', 'block', 'work', 'finish',
               'cancel', 'not-due', 'predecessor', 'satisfied', 'retry')
    failure = actor.ParticipationRefusal
    initial = ref.Duty()

    def __init__(self, limit):
        self.limit = limit
        self.law = actor.ParticipationProfile('worker', limit)
        self.cuts = [*ref.withdrawal_boundary(limit),
                     ('join', 'work', 'retry', 'block', 'work', 'block', 'finish', 'work'),
                     ('join', 'pause', 'block', 'denied', 'resume', 'not-due', 'cancel', 'work'),
                     ('join', 'block', 'work', 'pause', 'resume', 'satisfied', 'finish')]

    def start(self):
        return actor.ParticipationState()

    def read(self, value):
        actor.canonical_state(value, actor_ids={'worker', 'requester'}, participant_ids={'panel'})
        if not value.records:
            require(not value.commands, 'orphaned command')
            return ref.Duty()
        task, = value.records
        require(value.commands == ('request',) and task.actor_id == 'worker'
                and task.source_actor_id == 'requester' and task.task_id == 'task'
                and task.kind == 'cleaning' and task.method == 'blot' and task.participants == ('panel',)
                and task.eligible_after == 'prior' and task.place_id == 'shop'
                and task.tick == 0 and task.accepted_receipt == 'accepted', 'state ownership')
        return ref.Duty(task.status, task.blocked_due, task.contributions, task.due_intervals, task.reason)

    def apply(self, state, action, step):
        if action in ('join', 'decline'):
            task = actor.Participation('task', 'worker', 'requester', 'cleaning', 'blot',
                                       ('panel',), 'shop', 'accepted', 'prior', 0)
            return actor.accept(state, task, 'request', qualified=action == 'join')
        if action == 'pause':
            return actor.pause(state, 'worker')
        if action in ('resume', 'denied'):
            return actor.resume(state, 'worker', qualified=action == 'resume')
        if action == 'cancel':
            return actor.withdraw(state, 'worker', reason='consent')
        receipt = f'work{step}'
        if action == 'retry':
            prior = state.records[0].contributions if state.records else ()
            receipt = prior[0] if prior else 'shared'
        kw = dict(outcome='contributed', receipt_id=receipt, completed=action == 'finish')
        if action == 'block':
            kw = dict(outcome='blocked', reason='busy')
        if action == 'satisfied':
            kw = dict(outcome='satisfied', reason='observed')
        return actor.resolve_due(state, 'worker', 'prior' if action == 'predecessor' else f'i{step}', step,
                                 qualified=action != 'not-due', profile=self.law, **kw)

    def expected(self, state, action, step):
        return ref.participation(state, action, step, self.limit)

    def reopen(self, value):
        # Reducer has no checkpoint loader. Exercise a canonical data round trip
        # and compare fresh command replay separately from application restore.
        data = json.loads(a.encoded(actor.canonical_state(value)))
        records = tuple(actor.Participation(**{k: tuple(v) if isinstance(v, list) else v
                                               for k, v in task.items()}) for task in data['records'])
        return actor.ParticipationState(records, tuple(data['commands']))


class Reservations:
    profile = 'material'
    assumptions = 'RT-010 and AFQR-18. Carried cord, cloth on document box. Explicit visible set.'
    actions = ('tie', 'lift', 'untie', 'put', 'stale', 'hidden')
    failure = stock.MaterialError
    initial = ref.Stock()
    cuts = [('tie', 'tie', 'lift', 'untie', 'lift', 'put', 'tie'),
            ('lift', 'tie', 'put', 'stale', 'hidden', 'tie', 'untie')]

    def __init__(self, root):
        app = fixtures.load(*fixtures.build('material')).prepare(root / 'start')
        self.law = app.material_profile
        self.names = tuple(map(app.fixture.resolve_object_reference,
                               ('screen cloth', 'notice board', 'screen cord', 'document box')))
        self.record = app.state.representation
        self.actor = app.fixture.player_entity_id

    def start(self):
        return self.record, (), ()

    def read(self, value):
        rep, links, receipts = value
        cloth, board, cord, box = self.names
        stock.validate_joint(rep, links, self.law)
        require(len(receipts) == len(set(receipts)), 'duplicate settlement')
        if links:
            sole, = links
            require((sole.left, sole.right, sole.fastener, sole.method) == (cloth, board, cord, 'tie'),
                    'reservation participants')
        def fixed(r):
            return tuple(x for x in r.relations if x.subject_entity_id not in (cord, cloth))
        require(fixed(rep) == fixed(self.record), 'unrelated relationship changed')
        def placement(item):
            binding = stock.placement(rep, item)
            return binding.relation_type, binding.object_entity_id, binding.semantic_owner
        held = ('carried_by', self.actor, 'RT-010')
        supported = placement(cloth) == ('supported_by', box, 'AFQR-18')
        require(supported or placement(cloth) == held, 'support ownership')
        require(placement(cord) == (('reserved_by', cloth, 'RT-010') if links else held),
                'fastener custody')
        return ref.Stock(supported, bool(links))

    def apply(self, value, action, step):
        rep, links, receipts = value
        cloth, board, cord, box = self.names
        op = {'lift': 'lift_from', 'put': 'put_on', 'stale': 'tie', 'hidden': 'tie'}.get(action, action)
        participants = {'tie': (cloth, board, cord), 'untie': (cord, cloth, board)}.get(op, (cloth, box))
        pre = a.digest(a.encoded([asdict(rep), [asdict(c) for c in links], receipts]))
        after, new, proof = stock.execute_material(
            rep=rep, connections=links, profile=self.law, operation=op, participants=participants,
            visible_ids=self.names[:2] if action == 'hidden' else self.names,
            command_id=f'mdial-{step}', expected_pre_digest='stale' if action == 'stale' else pre,
            pre_digest=pre)
        require(proof['receipt_id'] and proof['command_id'] == f'mdial-{step}', 'receipt attribution')
        return after, new, receipts + (proof['receipt_id'],)

    def expected(self, state, action, step):
        return ref.inventory(state, action)

    def reopen(self, value):
        # Fresh replay below is the persistence check at the reducer boundary.
        return value



def check_step(model, state, expected, actions):
    action = actions[-1]
    target = model.expected(expected, action, len(actions))
    try:
        observed = model.apply(state, action, len(actions))
    except model.failure:
        require(target is None, 'qualified action refused')
        observed = state
    else:
        require(target is not None, 'unqualified action committed')
    require(model.read(state) == expected, 'predecessor mutated')
    projected = model.read(observed)
    require(projected == (expected if target is None else target), 'differential result')
    restored = model.reopen(observed)
    require(restored == observed and model.read(restored) == projected, 'restoration divergence')
    outcome = 'rejected' if target is None else 'unchanged' if expected == target else 'settled'
    return restored, projected, outcome


def replay(model, actions):
    """Each retry begins at the immutable root, including after prior refusals."""
    state = model.start()
    expected = model.initial
    require(model.read(state) == expected, 'incorrect initial state')
    outcomes = []
    for step in range(1, len(actions) + 1):
        state, expected, result = check_step(model, state, expected, actions[:step])
        outcomes.append(result)
    return state, outcomes


def explore(model, depth, *, budget=50000):
    """Every word up to depth, plus explicit interruption and boundary words.

    Share only immutable prefixes. Every target case also replays its complete
    acknowledged prefix from the original owner state after each interruption.
    """
    if type(depth) is not int or not 1 <= depth <= 6 or type(budget) is not int or not 1 <= budget <= 100000:
        raise ValueError('Use a reviewed positive search bound')
    total = sum(len(model.actions)**i for i in range(1, depth+1))
    extra = sum(len(word)*(len(word)+3)//2 for word in model.cuts)
    if total + extra > budget:
        raise ValueError('Requested enumeration exceeds budget')
    initial = model.start()
    require(model.read(initial) == model.initial, 'initial contract')
    valid = {k for k in model.actions if model.expected(model.initial, k, 1) is not None}
    counts, examples, seen = Counter(), {}, {model.initial}
    def visit(state, expected, path):
        if len(path) == depth:
            return
        for action in model.actions:
            now = path + (action,)
            try:
                result, after, outcome = check_step(model, state, expected, now)
            except Exception as exc:
                raise ValueError((model.profile, now, str(exc))) from exc
            seen.add(after)
            counts[outcome] += 1
            if len(now) == 2 and set(now) <= valid and now[0] != action and outcome == 'rejected':
                examples[' + '.join(now)] = 'each permitted at root, second refused in sequence'
            visit(result, after, now)
    visit(initial, model.initial, ())
    cuts = []
    for word in model.cuts:
        state, expected = model.start(), model.initial
        sequence = []
        for i in range(1, len(word)+1):
            state, expected, outcome = check_step(model, state, expected, word[:i])
            sequence.append(outcome)
            restarted, decisions = replay(model, word[:i])
            require(restarted == state and sequence == decisions, 'replay divergence')
            state = restarted
        cuts.append(dict(actions=word, results=sequence, replayed_prefixes=len(word)))
    require(sum(counts.values()) == total, 'incomplete exploration')
    return dict(profile=model.profile, bounds=dict(depth=depth, alphabet=model.actions, budget=budget,
                blocked_limit=getattr(model, 'limit', None)), assumptions=model.assumptions,
                enumerated=total, outcomes=counts, targeted_and_replay_steps=extra,
                distinct_projections=len(seen), conflicts=examples, interrupted_cases=cuts,
                limits='Only listed inputs. Shared immutable prefixes. No schedule, client or platform inference.')


def campaign(output, depth):
    a.dev.require_assertions()
    source = a.dev.context()
    require(not source['dirty'], 'Use a clean checkout')
    authorities = {key: contracts.select(key) for key in ('actors', 'surface-water', 'material')}
    require(all(item['selected'] for item in authorities.values()), 'Changed reference contract')
    with tempfile.TemporaryDirectory() as temp:
        profiles = [Contact(), Reservations(Path(temp)), Participation(2), Participation(3)]
        results = [explore(model, depth) for model in profiles]
    require(source == a.dev.context(), 'Changed execution source')
    report = dict(source=source, contracts={k: v['authority_sha256'] for k, v in authorities.items()},
                  author='developer', independent_assessment=None, certified=False, results=results)
    a.write_report(output, report, a.ROOT)
    return [r['enumerated'] for r in results]


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('output', type=Path)
    parser.add_argument('--depth', type=int, default=3)
    args = parser.parse_args()
    print(campaign(args.output, args.depth))
