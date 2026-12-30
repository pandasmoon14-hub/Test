"""Paired production evidence analysis. Never substitutes for external acceptance."""
import argparse
from collections import Counter, defaultdict
import json
import math
from pathlib import Path
import random
import statistics

import myravant_assist as a
from myravant_queue import MIX


def require(value, message):
    if not value:
        raise ValueError(message)


def reference(value):
    return isinstance(value, str) and bool(value.strip())


def strict_json(raw):
    def unique(pairs):
        result = dict(pairs)
        require(len(result) == len(pairs), 'duplicate JSON key')
        return result
    def invalid(token):
        raise ValueError('invalid JSON number: ' + token)
    return json.loads(raw, object_pairs_hook=unique, parse_constant=invalid)


def number(value):
    return type(value) in (int, float) and 0 <= value <= 1e100 and math.isfinite(value)


def union(intervals):
    total = last = 0
    for start, end in sorted(intervals):
        require(number(start) and number(end) and end > start, 'invalid interval')
        total += max(0, end-max(start, last))
        last = max(last, end)
    return total


def estimate(rows, overhead):
    require(rows, 'empty arm')
    times, active, workload = [], [], []
    quality = True
    count = 0
    for row in rows:
        require(type(row['accepted']) is bool and type(row['quality']) is bool, 'missing review')
        require(reference(row['review']) and reference(row['evidence']), 'missing evidence reference')
        count += row['accepted']
        quality &= row['quality']
        start, end = row['window']
        require(number(start) and number(end) and end > start, 'invalid task window')
        require(row['active'] and all(start <= l < r <= end for l, r in row['active']), 'bad active time')
        active.extend(row['active'])
        times.append((start, end))
        attempts = row['attempts']
        require(isinstance(attempts, list) and attempts, 'attempts required')
        for attempt in attempts:
            value = attempt['direct_work']
            require(value is None or (number(value) and reference(attempt.get('meter'))), 'unattributed work')
            workload.append(value)
    require(overhead is None or number(overhead), 'invalid overhead')
    # The arm clock includes idle gaps, review waits and concurrent assignments only once.
    wall = max(r for _, r in times) - min(l for l, _ in times)
    busy = union(active)
    gross = sum(workload) if None not in workload else None
    net = gross + overhead if gross is not None and overhead is not None else None
    return dict(accepted=count, attempted=len(rows), acceptance=count/len(rows), quality=quality,
                attempts=len(workload), active=busy, elapsed=wall, external_or_idle=wall-busy,
                active_rate=count*3600/busy, end_to_end_rate=count*3600/wall,
                gross=None if not count or gross is None else gross/count,
                net=None if not count or net is None else net/count)


def ratio(n, d):
    return n/d if n is not None and d else None


def reduction(b, a):
    value = ratio(b, a)
    return None if value is None else 1-value


def validate_phases(plan, observations):
    """Rebuild derived values before aggregation. Raw evidence still needs review."""
    def instrumented(row):
        return any(k in row for k in ('events', 'phase_seconds', 'protocol_digest')) or any(
            isinstance(t, dict) and 'phase' in t for t in row.get('attempts', ()))

    if not any(instrumented(row) for row in observations):
        receipts = [t.get('receipt') for row in observations for t in row['attempts']]
        if any('receipt' in t for row in observations for t in row['attempts']):
            require(all(reference(s) for s in receipts) and len(set(receipts)) == len(receipts),
                    'missing or reused direct receipt')
        return
    raw = a.encoded(plan)
    pin = a.digest(raw)
    seen = set()
    for row in observations:
        events = row.get('events')
        require(row.get('protocol_digest') == pin and isinstance(events, list) and events,
                'mixed, incomplete or changed phase protocol')
        for event in events:
            receipt = event.get('receipt') if isinstance(event, dict) else None
            require(reference(receipt) and receipt not in seen, 'missing or reused phase receipt')
            seen.add(receipt)
        disposition = {k:row[k] for k in ('accepted', 'quality', 'evidence', 'review')}
        # Replay arithmetic only. Training exposure is checked at intake and
        # remains subject to independent review of the external register.
        rebuilt = _phase_row(plan, row['id'], row['arm'], events, disposition)
        require(a.encoded(rebuilt) == a.encoded(row), 'phase evidence disagrees with row')


def summarize(plan, observations, *, wall_overhead=None):
    observations = list(observations)
    validate_phases(plan, observations)
    definitions = plan['cases']
    keys = [c['id'] for c in definitions]
    require(keys and all(type(k) is int or reference(k) for k in keys)
            and len(set(keys)) == len(keys), 'duplicate or absent cases')
    if wall_overhead is not None:
        require(set(wall_overhead) == {'A','B'} and all(number(v) for v in wall_overhead.values()),
                'incomplete elapsed overhead')
    require(plan['work_unit'] in ('measured_model_tokens', 'model_execution_seconds', None),
            'proxies cannot measure direct workload')
    pairs = {}
    for row in observations:
        key = (row['id'], row['arm'])
        require(key not in pairs, 'duplicate result')
        pairs[key] = row
    require(set(pairs) == {(k, arm) for k in keys for arm in 'AB'}, 'incomplete or unplanned arms')
    for case in definitions:
        require(all(reference(case[key]) for key in ('source', 'criteria', 'cache', 'category')),
                'missing assignment reference')
        for arm in 'AB':
            record = pairs[case['id'], arm]
            require(all(a.encoded(record[k]) == a.encoded(case[k])
                        for k in ('id', 'source', 'criteria', 'cache', 'difficulty', 'cluster', 'category')),
                    'changed assignment')
            if record['unit'] == 'measured_model_tokens':
                require(all(t['direct_work'] is None or type(t['direct_work']) is int
                            for t in record['attempts']), 'whole token counts required')
            require(record['unit'] == plan['work_unit'] and
                    (record['unit'] or all(t['direct_work'] is None for t in record['attempts'])),
                    'mixed or unknown units')
    arms = [[pairs[k, arm] for k in keys] for arm in 'AB']
    left, right = [estimate(rows, plan['amortized_overhead'][arm]) for arm, rows in zip('AB', arms)]
    matched = [i for i, (x, y) in enumerate(zip(*arms)) if x['accepted'] and y['accepted']]
    changes = [(b['window'][1]-b['window'][0])-(a['window'][1]-a['window'][0])
               for a, b in zip(*arms)]
    equivalent = bool(matched) and all(x['accepted'] == y['accepted'] for x,y in zip(*arms))
    comparable = equivalent and left['quality'] and right['quality']
    gates = comparable and len(matched) == len(keys)
    net_throughput = None
    if wall_overhead is not None:
        for arm, row in zip('AB', (left,right)):
            row['allocated_seconds'] = wall_overhead[arm]
            row['net_rate'] = row['accepted']*3600/(row['elapsed'] + wall_overhead[arm])
        if comparable:
            net_throughput = ratio(right['net_rate'], left['net_rate'])
    result = dict(baseline=left, candidate=right, matched_pairs=len(matched),
                  matched_ids=[keys[i] for i in matched], quality_gate=gates,
                  active_multiplier=ratio(right['active_rate'], left['active_rate']) if comparable else None,
                  throughput_multiplier=ratio(right['end_to_end_rate'], left['end_to_end_rate']) if comparable else None,
                  net_throughput_multiplier=net_throughput,
                  comparable_scope=comparable,
                  net_reduction=reduction(right['net'], left['net']) if comparable else None,
                  gross_reduction=reduction(right['gross'], left['gross']) if comparable else None,
                  median_delta_s=statistics.median(changes), dispersion_s=statistics.pstdev(changes),
                  worst_delta_s=max(changes), bounds=None, certified=False)
    if not (gates and plan['phase']=='confirmatory' and plan['sampling']=='independent-serial-pairs'
            and Counter(c['category'] for c in definitions) == Counter(MIX)):
        return result
    # Serial, contiguous, independently sampled pairs only. Never resample overlapping clocks.
    if any(union([row['window'] for row in arm]) != record['elapsed']
           or sum(row['window'][1]-row['window'][0] for row in arm) != record['elapsed']
           for arm, record in zip(arms, (left, right))):
        return result
    if len({c['cluster'] for c in definitions}) != len(keys):
        return result
    groups = defaultdict(list)
    for i, c in enumerate(definitions):
        groups[c['category']].append(i)
    rng = random.Random(627)
    distributions = defaultdict(list)
    for _ in range(10000):
        indices = [i for group in groups.values() for i in rng.choices(group, k=len(group))]
        seconds = [sum(rows[i]['window'][1]-rows[i]['window'][0] for i in indices) for rows in arms]
        distributions['throughput'].append(seconds[0]/seconds[1])
        if wall_overhead is not None:
            distributions['net_throughput'].append((seconds[0]+wall_overhead['A']) /
                                                  (seconds[1]+wall_overhead['B']))
        if result['net_reduction'] is not None:
            work = [sum(t['direct_work'] for i in indices for t in rows[i]['attempts'])
                    + plan['amortized_overhead'][arm] for arm, rows in zip('AB', arms)]
            if work[0]:
                distributions['net_reduction'].append(1-work[1]/work[0])
    bounds = {key:sorted(values)[249] for key, values in distributions.items() if len(values)==10000}
    result.update(bounds=bounds, method='Experimental stratified paired percentile, lower 2.5% per family',
                  threshold_screen={str(n):bounds['throughput'] >= n for n in (3,4,5)},
                  net_threshold_screen=None if 'net_throughput' not in bounds else
                      {str(n):bounds['net_throughput'] >= n for n in (3,4,5)},
                  workload_screen=None if 'net_reduction' not in bounds else bounds['net_reduction'] >= .75,
                  limits='Requires independent sampling, review, meter provenance and approval. Small strata limit precision.')
    return result


def observation(raw, pin, case_id, arm, events, disposition, *, exposed=None):
    """Convert independently collected phase evidence to one analyzer row."""
    require(a.digest(raw) == pin, 'changed protocol')
    plan = strict_json(raw)
    require(arm in ('A','B') and events, 'expected an arm and its events')
    matches = [c for c in plan['cases'] if c['id']==case_id]
    require(len(matches)==1, 'unknown or ambiguous case')
    case = matches[0]
    if plan['phase']=='confirmatory':
        require(isinstance(exposed, (set, frozenset)), 'missing exposure review')
        require(case_id not in exposed and case['cluster'] not in exposed, 'training leakage')
    return _phase_row(plan, case_id, arm, events, disposition)


def _phase_row(plan, case_id, arm, events, disposition):
    require(arm in ('A', 'B') and events, 'expected an arm and its events')
    matches = [c for c in plan['cases'] if c['id'] == case_id]
    require(len(matches) == 1, 'unknown or ambiguous case')
    case = matches[0]
    phases = {'discovery','implementation','verification','rework','review','maintenance',
              'intervention','coordination','wait'}
    totals = defaultdict(float)
    active, attempts, seen = [], [], set()
    start = end = events[0]['start']
    for event in events:
        phase = event['phase']
        require(event['arm']==arm and a.encoded(event['id'])==a.encoded(case_id) and phase in phases,
                'foreign event')
        require(reference(event['receipt']) and event['receipt'] not in seen, 'duplicate receipt')
        seen.add(event['receipt'])
        require(number(event['start']) and number(event['end']) and event['start']==end
                and event['end']>end, 'missing time or overlapping records')
        end = event['end']
        totals[phase] += end-event['start']
        if phase!='wait':
            active.append([event['start'],end])
        else:
            require(event['direct_work'] is None, 'attributed idle time')
            continue
        require(event.get('unit')==plan['work_unit'], 'incompatible meter')
        require(event['direct_work'] is None or plan['work_unit'] is not None, 'proxy usage')
        attempts.append(dict(direct_work=event['direct_work'],meter=event.get('meter'),
                             receipt=event['receipt'],phase=phase))
    require(set(disposition)=={'accepted','quality','evidence','review'}, 'review fields required')
    row = dict(case, **disposition, arm=arm, unit=plan['work_unit'], window=[start,end],
               active=active, attempts=attempts, phase_seconds=dict(totals),
               protocol_digest=a.digest(a.encoded(plan)), events=events)
    estimate([row],None)
    return row


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('plan', type=Path)
    parser.add_argument('observations', type=Path)
    parser.add_argument('--plan-sha256', required=True)
    parser.add_argument('--output', required=True)
    args = parser.parse_args()
    raw = args.plan.read_bytes()
    require(a.digest(raw) == args.plan_sha256, 'changed protocol')
    observations = args.observations.read_bytes()
    result = summarize(strict_json(raw), strict_json(observations))
    result.update(plan_sha256=a.digest(raw), observations_sha256=a.digest(observations),
                  analyzer_sha256=a.digest(Path(__file__).read_bytes()))
    a.write_report(args.output, result, a.ROOT)
