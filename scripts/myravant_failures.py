"""Seeded, isolated fault injections against live development checks, never campaigns."""
import argparse
from dataclasses import replace
import json
from pathlib import Path
from random import Random

import myravant_assist as a
import myravant_expect as oracle
import myravant_fixtures as fixtures
import myravant_measure as meter
import myravant_models as models
import myravant_reduce as reduction
import myravant_traces as traces

CASES = ('conservation', 'duplicate', 'restoration', 'time', 'ownership',
         'registration', 'visibility', 'evidence')


def specimen(key, seed):
    """A fixed trigger surrounded by irrelevant observations in reproducible order."""
    random = Random(seed)
    payload = {
        'conservation': dict(steps=['scoop', 'blot', 'wring'], extra=1),
        'duplicate': dict(steps=['join', 'work'], acknowledgments=['r1', 'r1']),
        'restoration': dict(steps=['scoop', 'blot'], missing='panel'),
        'time': dict(request='wait 3 steps', clock=10, elapsed=3, extra=7),
        'ownership': dict(steps=['join', 'pause', 'resume'], actors=['requester', 'worker'],
                          performer='worker', transfer='requester'),
        'registration': dict(profile='time', requires=['prepare', 'validate', 'REGISTRY']),
        'visibility': dict(terminal=['agreed', 'saved'], trace=['agreed', 'saved'], lost='agreed'),
        'evidence': dict(keys=['scope', 'head', 'receipt', 'receipt']),
    }[key]
    payload['notes'] = [random.randrange(200) for _ in range(5)]
    if 'steps' in payload:
        for _ in range(4):
            payload['steps'].insert(random.randrange(len(payload['steps'])+1), 'observe')
    return payload


def checker(key):
    if key == 'registration':
        raw, _ = fixtures.build('time')
    def valid(record):
        actions = [op for op in record.get('steps', ()) if op != 'observe']
        if key in ('conservation', 'restoration'):
            if not actions or actions[0] != 'scoop':
                return False
            if key == 'conservation':
                return record.get('extra', 0) > 0
            return record.get('missing') == 'panel'
        if key in ('duplicate', 'ownership'):
            if not actions or actions[0] != 'join':
                return False
            if key == 'duplicate':
                return 'work' in actions and record.get('acknowledgments') == ['r1', 'r1']
            return (record.get('performer') == 'worker' and record.get('transfer') == 'requester'
                    and set(record.get('actors', ())) == {'worker', 'requester'})
        if key == 'time':
            return (record.get('request') == 'wait 3 steps' and 'clock' in record
                    and record.get('elapsed') == 3 and 'extra' in record)
        if key == 'registration':
            return record.get('profile') == 'time' and 'REGISTRY' in record.get('requires', ())
        if key == 'visibility':
            return (record.get('trace') == record.get('terminal')
                    and record.get('lost') in record.get('terminal', []))
        return record.get('keys', []).count('receipt') == 2

    def run(record, inject=True):
        """Construct fresh state on every call, then damage only a returned copy."""
        actions = [op for op in record.get('steps', ()) if op != 'observe']
        if key in ('conservation', 'restoration'):
            model = models.Contact()
            state, _ = models.replay(model, actions)
            if key == 'conservation':
                values = tuple((k, n + record['extra'] if k == 'felt' else n) for k, n in state.water)
                model.read(replace(state, water=values) if inject else state)
            else:
                data = models.water.canonical_state(state)
                if inject:
                    data['adhered'] = [r for r in data['adhered'] if r[0] != record['missing']]
                decoded = models.water.state_from_canonical(json.loads(a.encoded(data)))
                oracle.require(decoded == state, 'restoration divergence')
        elif key in ('duplicate', 'ownership'):
            model = models.Participation(3)
            state, _ = models.replay(model, actions)
            if key == 'ownership':
                task, = state.records
                if inject:
                    task = replace(task, actor_id=record['transfer'])
                model.read(replace(state, records=(task,)))
            else:
                event = dict(pre_state_digest='a'*64, post_state_digest='b'*64,
                             receipt_id=state.records[0].contributions[0], result_type='work')
                journals = [dict(result=event) for _ in record['acknowledgments']]
                traces.link_history(dict(initial_state_digest='a'*64), event,
                                    [dict(event, authoritative_changed=True)], journals if inject else journals[:1])
        elif key == 'time':
            start = dict(history=0, total={}, clock=record['clock'])
            delta = record['elapsed'] + (record['extra'] if inject else 0)
            oracle.expected('time', start, dict(history=3, total={}, clock=start['clock']+delta))
        elif key == 'registration':
            candidate = b''.join(line for line in raw.splitlines(True) if not line.startswith(b'REGISTRY = '))
            result = fixtures.diagnose(candidate if inject else raw, raw)
            if result != 'intact':
                raise ValueError(result)
        elif key == 'visibility':
            shown = '\n'.join(k for k in record['terminal'] if not inject or k != record['lost'])
            offset = 0
            for feedback in record['trace']:
                offset = traces.check_feedback(feedback, shown, offset)
        elif key == 'evidence':
            keys = record['keys'] if inject else dict.fromkeys(record['keys'])
            raw_json = '{' + ','.join(f'"{field}":{i}' for i, field in enumerate(keys)) + '}'
            meter.strict_json(raw_json)
        else:
            raise ValueError('Unknown control')

    def classify(record):
        run(record, inject=False)
        try:
            run(record)
        except ValueError as error:
            return key + '/' + str(error)
        return None
    return valid, classify


def reduce_case(key, seed, head, *, budget=800):
    valid, classify = checker(key)
    source = specimen(key, seed)
    result = reduction.reduce_record(source, classify, revision=head, seed=seed, valid=valid,
        command=f'python scripts/myravant_failures.py --at {head} --seed {seed} --case {key} --budget {budget}',
        limit=budget, partial=True, coupled=('trace', 'terminal') if key == 'visibility' else ())
    oracle.require(valid(result['reduced']) and classify(result['reduced']) == result['signature'],
                   'Defect switch')
    return result


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--at', required=True)
    parser.add_argument('--output', type=Path)
    parser.add_argument('--case', choices=CASES)
    parser.add_argument('--seed', type=int, default=544)
    parser.add_argument('--budget', type=int, default=800)
    args = parser.parse_args()
    a.dev.require_assertions()
    before = a.dev.context()
    oracle.require(not before['dirty'] and before['head'] == args.at, 'Use a clean pinned revision')
    result = dict(source=before, control_only=True, rng='Python Random', certified=False,
                  cases={key: reduce_case(key, args.seed, args.at, budget=args.budget)
                         for key in ([args.case] if args.case else CASES)})
    oracle.require(before == a.dev.context(), 'Source drift')
    if args.output:
        a.write_report(args.output, result, a.ROOT)
    else:
        print(json.dumps(result, sort_keys=True))
