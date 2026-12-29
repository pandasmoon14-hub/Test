"""Admit pinned observations into the paired analyzer. No dispatch or certification."""
import argparse
from collections import Counter
import json
from pathlib import Path
import re

import myravant_assist as a
import myravant_journal as journal
import myravant_measure as measure
from myravant_measure import require, reference, number
from myravant_queue import design


COSTS = ('implementation', 'maintenance')
OTHER = ('context_bytes', 'local_seconds', 'human_seconds', 'estimated_work', 'subscription_units')
FIELDS = {'id', 'category', 'source', 'criteria', 'assignment', 'difficulty', 'cluster', 'order', 'cache'}
CLOCK = 'serial arm seconds including waits and rework, excluding the other arm'
SAMPLING = 'independent-serial-pairs'


def template(phase):
    require(phase in ('pilot', 'confirmatory'), 'Unrecognized phase')
    rows = []
    for item in design(phase == 'confirmatory'):
        row = {k: None for k in sorted(FIELDS)}
        row.update(id=item['case'], category=item['category'], order=item['order'], cache=item['cache'])
        rows.append(row)
    return dict(version=2, phase=phase, sampling=SAMPLING, clock=CLOCK, model=None, policy=None,
                work_unit=None, estimate_unit=None, subscription_unit=None,
                allocation={arm: {k: None for k in COSTS} for arm in 'AB'}, cases=rows)


def pin(value):
    return isinstance(value, str) and re.fullmatch('[0-9a-f]{64}', value)


class Objects:
    """Read exact regular bytes. Pins detect changes, never authorship."""
    def __init__(self, root):
        require(not Path(root).is_symlink(), 'Untrusted evidence folder')
        self.root = a.outside(root, a.ROOT)
        self.pins = set()

    def get(self, key):
        require(pin(key), 'Missing external digest')
        target = journal.regular(self.root/key)
        require(0 < target.stat().st_size <= 32*1024**2, 'Missing or oversized object')
        raw = target.read_bytes()
        require(a.digest(raw) == key, 'Changed external bytes')
        self.pins.add(key)
        return raw

    def row(self, key, fields):
        value = a.dev.strict_json(self.get(key))
        require(type(value) is dict and set(value) == set(fields), 'Unexpected evidence fields')
        return value


def verify_design(plan, objects):
    shape = template(plan['phase'])
    require(plan.keys() == shape.keys() and type(plan['version']) is int and plan['version'] == 2
            and plan['sampling'] == SAMPLING and plan['clock'] == CLOCK, 'Changed study protocol')
    require(plan['work_unit'] in ('measured_model_tokens','model_execution_seconds',None)
            and all(plan[k] is None or reference(plan[k]) for k in ('estimate_unit','subscription_unit')),
            'Unrecognized measurement unit')
    for field in ('model', 'policy'):
        objects.get(plan[field])
    require(len(plan['cases']) == len(shape['cases']), 'Incomplete assignment mix')
    for item, slot in zip(plan['cases'], shape['cases'], strict=True):
        require(set(item) == FIELDS and type(item['id']) is int
                and all(item[k] == slot[k] for k in ('id','order','category','cache')),
                'Changed order, cache or assignment mix')
        require(all(reference(item[k]) for k in ('cluster','difficulty')), 'Missing difficulty or cluster')
        for k in ('source','assignment','criteria'):
            objects.get(item[k])
    for field in ('assignment','cluster'):
        require(len({c[field] for c in plan['cases']}) == len(plan['cases']), 'Repeated '+field)
    require(set(plan['allocation']) == set('AB'), 'Missing cost allocation')
    for share in plan['allocation'].values():
        require(set(share) == set(COSTS), 'Incomplete amortization')
        for fraction in share.values():
            require(type(fraction) is list and len(fraction) == 2 and all(type(n) is int for n in fraction)
                    and 0 < fraction[0] <= fraction[1] <= 10**9, 'Use a positive frozen allocation fraction')


def total(values):
    return None if None in values else sum(values)


def direct(work, unit):
    return work is None or (unit is not None and number(work) and
                           (unit != 'measured_model_tokens' or type(work) is int))


def costs(plan, digest, refs, objects, reserve):
    """Allocate only work outside measured windows. Unknown is never zero."""
    allocated = {}
    require(set(refs) == set('AB'), 'Both arms require costs')
    for arm in 'AB':
        require(set(refs[arm]) == set(COSTS), 'Missing cost class')
        allocated[arm] = {}
        for kind in COSTS:
            charge = objects.row(refs[arm][kind], ('protocol','arm','class','raw','work','seconds',
                                                   'outside_windows','unit','receipt'))
            require(charge['protocol'] == digest and charge['arm'] == arm and charge['class'] == kind
                    and charge['outside_windows'] is True and charge['unit'] == plan['work_unit']
                    and direct(charge['work'], charge['unit'])
                    and (charge['seconds'] is None or number(charge['seconds'])), 'Invalid charge')
            reserve(charge['receipt'], charge['raw'])
            objects.get(charge['raw'])
            n, d = plan['allocation'][arm][kind]
            allocated[arm][kind] = {key: None if charge[key] is None else charge[key]*n/d
                                    for key in ('work','seconds')}
    totals = {k:{arm:total([allocated[arm][c][k] for c in COSTS]) for arm in 'AB'}
              for k in ('work','seconds')}
    return allocated, totals


def execution(item, plan, case, arm, digest, objects, reserve):
    """Recompute phase rows from pinned records. Retry identities are local to one arm and case."""
    result = objects.row(item, ('protocol','arm','id','source','assignment','criteria','model','started_at',
                                'accepted','quality','review','evidence','events'))
    require(result['arm'] == arm and result['protocol'] == digest and result['model'] == plan['model']
            and all(a.encoded(result[k]) == a.encoded(case[k]) for k in ('id','source','assignment','criteria'))
            and type(result['started_at']) is int and number(result['started_at']), 'Changed matched assignment')
    require(type(result['accepted']) is bool and type(result['quality']) is bool, 'Missing disposition')
    objects.get(result['evidence'])
    review = objects.row(result['review'], ('protocol','id','arm','evidence','quality','accepted',
                                           'reviewer','raw','criteria'))
    require(reference(review['reviewer']) and all(a.encoded(result[k]) == a.encoded(review[k])
            for k in ('protocol','id','arm','evidence','quality','accepted','criteria')), 'Changed review')
    objects.get(review['raw'])
    keys = result['events']
    require(isinstance(keys, list) and 1 <= len(keys) <= 4096, 'Missing or excessive event inventory')
    history, statuses, auxiliary, attempts = [], Counter(), [], 0
    final_work = None
    for key in keys:
        e = objects.row(key, {'protocol','receipt','raw','arm','id','attempt','start','end','phase','outcome',
                             'unit','direct_work','meter', *OTHER})
        require(e['protocol'] == digest and type(e['attempt']) is int
                and all(type(e[k]) is int and number(e[k]) for k in ('start','end')),
                'Bad receipt context or whole-second arm clock')
        reserve(e['receipt'], e['raw'])
        objects.get(e['raw'])
        require(e['outcome'] in ('success','failed','rejected','interrupted','wait')
                and (e['phase'] == 'wait') == (e['outcome'] == 'wait'), 'Unknown attempt outcome')
        if e['phase'] == 'wait':
            require(e['unit'] is None and e['meter'] is None and e['direct_work'] is None
                    and e['attempt'] == attempts, 'Wait cannot carry direct usage')
        else:
            attempts += 1
            final_work = e['outcome']
            require(e['attempt'] == attempts and e['unit'] == plan['work_unit']
                    and direct(e['direct_work'],e['unit']), 'Missing attempt or mismatched meter')
            if e['direct_work'] is not None:
                meter = objects.row(e['meter'], ('receipt','unit','direct_work','raw','model'))
                require(meter['model'] == plan['model'] and all(a.encoded(meter[k]) == a.encoded(e[k])
                        for k in ('receipt','unit','direct_work')), 'Usage disagrees with receipt')
                reserve(e['receipt'], meter['raw'], usage=True)
                objects.get(meter['raw'])
            else:
                require(e['meter'] is None, 'Missing usage for reported meter')
        require(all(e[k] is None or number(e[k]) for k in OTHER)
                and (e['context_bytes'] is None or type(e['context_bytes']) is int)
                and (e['estimated_work'] is None or plan['estimate_unit'] is not None)
                and (e['subscription_units'] is None or plan['subscription_unit'] is not None),
                'Mixed or unspecified auxiliary unit')
        auxiliary.append({k:e[k] for k in OTHER})
        statuses[e['outcome']] += 1
        history.append({k:e[k] for k in ('receipt','id','arm','phase','start','end','unit','direct_work','meter')})
    require(attempts and (not result['accepted'] or final_work == 'success'),
            'No successful final work for acceptance')
    return result, history, dict(outcomes=dict(statuses), phases=attempts,
                                 totals={k:total([event[k] for event in auxiliary]) for k in OTHER})



def analyze(raw_plan, plan_pin, ledger, ledger_pin, folder):
    """A content-addressed evidence graph, supplied with independently retained root pins."""
    require(a.digest(raw_plan) == plan_pin and a.digest(ledger) == ledger_pin, 'Changed protocol or observations')
    plan = a.dev.strict_json(raw_plan)
    catalog = a.dev.strict_json(ledger)
    require(set(catalog) == {'protocol','exposure','costs','runs'} and catalog['protocol'] == plan_pin,
            'Wrong study manifest')
    objects = Objects(folder)
    verify_design(plan, objects)
    exposure = objects.row(catalog['exposure'], ('protocol','reviewer','raw','ids','clusters'))
    require(exposure['protocol'] == plan_pin and reference(exposure['reviewer'])
            and type(exposure['ids']) is list and all(type(i) is int for i in exposure['ids'])
            and type(exposure['clusters']) is list and all(reference(k) for k in exposure['clusters']),
            'Missing exposure review')
    objects.get(exposure['raw'])
    excluded = set(exposure['ids'] + exposure['clusters'])
    receipts, originals, meters = set(), {}, set()
    def reserve(receipt, raw, *, usage=False):
        if usage:
            # An execution and its own meter can share a source record. A
            # second receipt cannot relabel it under a new wrapper.
            require(receipt in receipts and pin(raw) and raw not in meters
                    and (raw not in originals or originals[raw] == receipt),
                    'Duplicate raw meter record')
            meters.add(raw)
            originals[raw] = receipt
            return
        require(reference(receipt) and receipt not in receipts
                and pin(raw) and raw not in originals, 'Duplicate receipt or raw record')
        receipts.add(receipt)
        originals[raw] = receipt

    allocated, overhead = costs(plan, plan_pin, catalog['costs'], objects, reserve)
    # #638 phase rows bind the *derived* analyzer plan too. Retain both roots.
    derived = dict(plan, amortized_overhead=overhead['work'])
    input_bytes = a.encoded(derived)
    derived_pin = a.digest(input_bytes)
    ordering = [(case, arm) for case in plan['cases'] for arm in case['order']]
    require(type(catalog['runs']) is list and len(catalog['runs']) == len(ordering), 'Incomplete arms')
    clocks = dict(A=0, B=0)
    last = 0
    rows, extras, seen = [], [], set()
    for (case, arm), item in zip(ordering, catalog['runs'], strict=True):
        result, events, detail = execution(item, plan, case, arm, plan_pin, objects, reserve)
        require(result['evidence'] not in seen and result['review'] not in seen
                and result['review'] != result['evidence'], 'Reused review or result')
        seen.update((result['evidence'], result['review']))
        outcome = {k:result[k] for k in ('accepted','quality','evidence','review')}
        row = measure.observation(input_bytes, derived_pin, case['id'], arm, events, outcome,
                                  exposed=excluded)
        left, right = row['window']
        require(left == clocks[arm] and result['started_at'] >= last, 'Missing time or overlapping arms')
        last = result['started_at'] + right - left
        clocks[arm] = right
        rows.append(row)
        extras.append(dict(id=case['id'], arm=arm, record=item, **detail))
    wall = overhead['seconds']
    result = measure.summarize(derived, rows, wall_overhead=None if None in wall.values() else wall)
    by_arm = {}
    for arm in 'AB':
        stats = [e for e in extras if e['arm'] == arm]
        outcomes = Counter()
        for s in stats:
            outcomes.update(s['outcomes'])
        by_arm[arm] = dict(outcomes=dict(outcomes),
                           totals={k:total([r['totals'][k] for r in stats]) for k in OTHER},
                           rework_seconds=sum(row['phase_seconds'].get('rework',0) for row in rows
                                              if row['arm'] == arm))
    limits = ['Hashes check supplied bytes, not identity, blinding, independence or missing off-ledger attempts.',
              'Review sampling, allocations, source equality, clocks, meters, acceptance and uncertainty externally.',
              'Gross throughput is descriptive. Screen net throughput and net workload only with complete costs.']
    return dict(version=1, protocol=plan_pin, ledger=ledger_pin, analyzer_protocol=derived_pin,
                objects=sorted(objects.pins), receipts=len(receipts), rows=rows, auxiliary=extras,
                totals=by_arm, allocations=allocated, analysis=result, limits=limits, authenticated=False,
                independently_validated=False, certified=False,
                tool={Path(m).name:a.digest(Path(m).read_bytes()) for m in (__file__,measure.__file__)})


def reopen(report, raw, pin, ledger, ledger_pin, folder):
    expected = analyze(raw, pin, ledger, ledger_pin, folder)
    require(a.encoded(expected) == a.encoded(a.dev.strict_json(report)), 'Changed study aggregates')
    return expected


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--template', choices=('pilot','confirmatory'))
    parser.add_argument('--plan', type=Path)
    parser.add_argument('--plan-sha256')
    parser.add_argument('--ledger', type=Path)
    parser.add_argument('--ledger-sha256')
    parser.add_argument('--objects', type=Path)
    parser.add_argument('--verify', type=Path)
    parser.add_argument('--output', type=Path)
    args = parser.parse_args()
    if bool(args.verify) == bool(args.output):
        parser.error('Use either --output or --verify')
    if args.template:
        if not args.output or any((args.plan, args.ledger, args.objects, args.plan_sha256, args.ledger_sha256)):
            parser.error('Template and output only')
        report = template(args.template)
    else:
        if not all((args.plan,args.plan_sha256,args.ledger,args.ledger_sha256,args.objects)):
            parser.error('Supply both files, both independent pins and the evidence directory')
        inputs = (args.plan.read_bytes(),args.plan_sha256,args.ledger.read_bytes(),args.ledger_sha256,args.objects)
        report = reopen(args.verify.read_bytes(), *inputs) if args.verify else analyze(*inputs)
    if args.output:
        a.write_report(args.output, report, a.ROOT)
    else:
        print('All supplied records and aggregates agree. External verification remains separate.')
