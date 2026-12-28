"""Reconcile private coverage separately from source-bound demonstration evidence."""
import argparse
from datetime import date
from graphlib import TopologicalSorter
from pathlib import Path
import tempfile

import myravant_assist as a
import myravant_contracts as contracts
import myravant_journal as journal
import myravant_review as review
import myravant_runtime_structure_audit as audit
import myravant_traces as traces
from myravant_expect import require
from myravant_study import Objects, reference

AXES = ('documented', 'specified', 'implemented', 'reachable', 'executed',
        'persistence_verified', 'player_visible', 'independent_review', 'human_acceptance')
GOALS = {
    'surface-water': 'Recover spilled water. Leave, return to the same campaign and see what remains possible.',
    'water': 'Clean up after working on the board and decide what to do with the bath.',
    'time': 'Let a short period pass. Leave and return, then describe what has changed.',
    'actors': 'Seek local help with a cleaning job. Return and find out what you can about the arrangement.',
    'material': 'Attach a cloth to a notice board. Revisit the fastening and account for your supplies.',
    'structures': 'Make an obstruction at the work trestle. Revisit the site and inspect your stock.',
    'transformation': 'Refit a component at the trestle. Continue your work after a break.',
}


def handoff():
    """Create briefs only. A coordinator must keep the solution and exposure lists separate."""
    before = a.dev.context()
    require(not before['dirty'] and GOALS.keys() == contracts.BY_KEY.keys(), 'Review handoff sources')
    client, engineering = [], []
    for key in sorted(GOALS):
        p = contracts.BY_KEY[key]
        match = contracts.select(key)
        require(match['selected'], 'No qualified contract for '+key)
        client.append(dict(goal=GOALS[key], locality=p.locality))
        engineering.append(dict(profile=key, contract=p.contract, decision=p.decision, owner=p.owner,
                                sources=match['sources'], criteria=[
            'Independently derive expected behavior before opening candidate outputs.',
            'Try a second valid configuration and a refused action. Compare the complete owner history.',
            'Check interrupted save, replay, duplicate settlement, clock, custody and audience limits.',
            'Record exact revision, environment, failures, raw logs, independent disposition and exceptions.']))
    require(before == a.dev.context(), 'Stale briefs')
    return dict(head=before['head'], engineering=engineering, prompts=client,
                administration=['Use fresh subjects and new campaigns. Record prior exposure and exclusions.',
                    'Keep the prompts separate from engineering material, recordings and expected outcomes.',
                    'Record exact client, input, output, comprehension, agency, persistence and confusion.',
                    'Assess without coaching. Preserve failures, later adjudication and disqualifying conditions.'],
                stages=[dict(order=i, title=t, status='design order only')
                        for i,(t,_) in enumerate(review.STAGES, 1)], accepted=False)


def index_by_id(rows):
    require(isinstance(rows,list) and rows, 'Missing inventory')
    result = {}
    for row in rows:
        key = row['id']
        require(reference(key) and key == key.strip() and key not in result, 'Duplicate or absent identifier')
        result[key] = row
    return result


def inventory(register_path, register_pin, supplement_path, supplement_pin, objects, *, repo=a.ROOT):
    """A 38.1 snapshot is usable only with separately reviewed current scope.

    Supplement entries are links into the private source, never repository law.
    A new register format requires explicit reconciliation. Neither pin is
    accepted from inside the document it covers.
    """
    source = a.dev.context(repo)
    require(not source['dirty'], 'Clean source required')
    path = journal.regular(a.outside(register_path, repo))
    src = path.read_bytes()
    fresh = journal.regular(a.outside(supplement_path, repo)).read_bytes()
    require(a.digest(src) == register_pin and a.digest(fresh) == supplement_pin, 'Changed inventory pins')
    snapshot, info = map(a.dev.strict_json, (src, fresh))
    require(set(info) == {'version','as_of','reviewer','register','ledger','head','decisions',
                         'extraordinary','experimental','journeys','mapping','counts','stages'}
            and type(info['version']) is int and info['version'] == 1
            and reference(info['reviewer']) and date.fromisoformat(info['as_of'])
            and info['head'] == source['head'] and info['register'] == register_pin,
            'Unreviewed source or revision')
    objects = Objects(objects)
    objects.get(info['ledger'])
    require(info['stages'] == [title for title,_ in review.STAGES], 'Reconcile stage changes')
    legacy = review.matrix(path)
    require(legacy['source_sha256'] == register_pin, 'Changed legacy source')
    decisions = index_by_id(info['decisions'])
    require('NCD-DEC-659' in decisions, 'Missing stage disposition')
    replacements = {}
    for key, row in decisions.items():
        objects.get(row['record'])
        require(row['superseded_by'] is None or row['superseded_by'] in decisions,
                'Missing successor authority')
        replacements[key] = [] if row['superseded_by'] is None else [row['superseded_by']]
    tuple(TopologicalSorter(replacements).static_order())
    groups = {k:index_by_id(snapshot[k]) for k in ('families','practices','cases')}
    for row in groups['cases'].values():
        mapped = row['mapped']
        require(isinstance(mapped,list) and mapped and len(set(mapped)) == len(mapped)
                and set(mapped) <= groups['families'].keys(), 'Unresolved case mapping')
    for group in ('extraordinary','experimental','journeys'):
        groups[group] = index_by_id(info[group])
        for item in groups[group].values():
            require(reference(item['title']), 'Missing reviewed title')
            objects.get(item['record'])
    groups['stages'] = {'S'+str(i):dict(title=v) for i,v in enumerate(info['stages'],1)}
    counts = {k:len(v) for k,v in groups.items()}
    require(a.encoded(counts) == a.encoded(info['counts']) and counts['journeys'] == 7,
            'Changed inventory or journey scope')
    mapping = info['mapping']
    expected = {group+'/'+key for group, items in groups.items() for key in items}
    require(expected == mapping.keys(), 'Missing or foreign mapping')
    rows = {}
    names = a.tracked(repo)
    for item in sorted(mapping):
        row = mapping[item]
        family = item.startswith('families/')
        fields = {'decisions','files','profiles','criteria','reviews'}
        require(set(row) == (fields | {'requirements'} if family else fields)
                and isinstance(row['decisions'],list) and row['decisions']
                and len(set(row['decisions'])) == len(row['decisions'])
                and all(replacements.get(k) == [] for k in row['decisions']), 'Unresolved supersession')
        if item.startswith('stages/'):
            require('NCD-DEC-659' in row['decisions'], 'Missing controlling stage decision')
        evidence = dict.fromkeys(AXES)
        evidence['documented'] = True
        if family:
            require(set(row['requirements']) == {'E1','E2','E3','E4','E5'}, 'Missing family axis')
            for ref in row['requirements'].values():
                if ref is not None:
                    objects.get(ref)
        if row['criteria'] is not None:
            objects.get(row['criteria'])
            evidence['specified'] = True
        require(isinstance(row['files'],dict) and isinstance(row['profiles'],list)
                and len(set(row['profiles'])) == len(row['profiles'])
                and set(row['profiles']) <= GOALS.keys(), 'Unreviewed link')
        for filename, checksum in row['files'].items():
            require(a.digest(a.source(repo,filename,names).read_bytes()) == checksum, 'Stale implementation link')
        # Even a reviewed pointer or a related journey is not proof of all the
        # requirements for an entire family. Keep external claims separate.
        claims = {}
        for axis, digest in row['reviews'].items():
            require(axis in AXES[2:], 'Unknown evidence dimension')
            value = objects.row(digest, ('item','axis','head','reviewer','disposition','evidence','criteria'))
            require(value['item'] == item and value['axis'] == axis and value['head'] == info['head']
                    and value['criteria'] == row['criteria'] and row['criteria'] is not None
                    and reference(value['reviewer']) and value['disposition'] in ('pass','fail','incomplete'),
                    'Unbound claim')
            objects.get(value['evidence'])
            claims[axis] = dict(reference=digest, disposition=value['disposition'], authenticated=False)
        rows[item] = dict(axes=evidence, claims=claims, related_profiles=row['profiles'],
                          requirements=row.get('requirements'), criterion=row['criteria'],
                          file_leads=row['files'], decisions=row['decisions'])
    require(source == a.dev.context(repo) and path.read_bytes() == src
            and Path(supplement_path).read_bytes() == fresh, 'Changed inventory source')
    return dict(head=source['head'], register=register_pin, current_review=supplement_pin,
                as_of=info['as_of'], reviewed_counts=counts, axes=AXES, rows=rows,
                family_requirements=['E1','E2','E3','E4','E5'], accepted=False, certified=False,
                limits='Private reviewed mappings only. Nulls and links do not establish coverage.')



def reconcile(directory, pins, *, roundtrips=False):
    """All seven profiles must be from a single revision, installation and live catalog."""
    before = a.dev.context()
    require(not before['dirty'] and set(pins) == GOALS.keys()
            and len(set(pins.values())) == len(GOALS), 'Missing, duplicate or extraneous trace')
    rows = {}
    for key in sorted(GOALS):
        trace = traces.reopen(key, Path(directory)/key, pins[key])
        result = trace['result']
        sessions = result['installed']
        p = contracts.BY_KEY[key]
        rows[key] = dict(scope='one reviewed prelude, action and repeat after restore',
                         authority=p.decision, contract=p.contract, owner=p.owner,
                         provider=contracts.BINDING_CLASSES[p.locality], method=p.method,
                         owner_function=p.settlement, command=p.command, test='tests/'+p.test,
                         active_calls=result['observed_calls'], pin=pins[key],
                         evidence=dict.fromkeys(AXES[:7], True) | dict.fromkeys(AXES[7:]),
                         states=[r['final'] for r in sessions],
                         outcomes=[r['expected'] for r in sessions[1:]],
                         player_text=[r['visible'] for r in sessions[1:]],
                         application_receipts=result['receipts'])
    backend = None
    if roundtrips:
        static = audit.structure_report()
        with tempfile.TemporaryDirectory() as tmp:
            backend = [audit.verify_binding_roundtrip(item['locality'], Path(tmp)/item['locality'])
                       for item in static['locality_bindings']]
        require(len(backend) == len(audit.BINDING_CLASSES) and all(r['equal'] for r in backend),
                'Incomplete binding round trips')
    require(before == a.dev.context(), 'Source drift during reconciliation')
    return dict(source=before, verification=rows, backend_roundtrips=backend, accepted=False,
                stage_coverage=None, private_inventory=None, certified=False,
                limitations=['Seven authored examples are not the seven integrated acceptance journeys.',
                             'Startup round trips check restored state only. Client evidence covers named commands.',
                             'Reachability is local to the observed calls. Independent and human review remain open.'])


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('operation', choices=('handoff','reconcile','inventory'))
    parser.add_argument('--output', type=Path, required=True)
    parser.add_argument('--traces', type=Path)
    parser.add_argument('--pins', type=Path)
    parser.add_argument('--expected')
    parser.add_argument('--roundtrips', action='store_true')
    parser.add_argument('--register', type=Path)
    parser.add_argument('--register-pin')
    parser.add_argument('--supplement', type=Path)
    parser.add_argument('--supplement-pin')
    parser.add_argument('--objects', type=Path)
    args = parser.parse_args()
    if args.operation == 'reconcile':
        if not args.traces or not args.pins or not args.expected:
            parser.error('Supply the trace folder, independent pins and their expected file digest')
        raw = journal.regular(args.pins).read_bytes()
        require(a.digest(raw) == args.expected, 'Changed trace manifest')
        result = reconcile(args.traces, a.dev.strict_json(raw), roundtrips=args.roundtrips)
    elif args.operation == 'inventory':
        fields = [args.register, args.register_pin, args.supplement, args.supplement_pin, args.objects]
        if not all(fields):
            parser.error('Supply the private snapshot, supplement, objects and both reviewed digests')
        result = inventory(*fields)
    else:
        result = handoff()
    a.write_report(args.output, result, a.ROOT)
