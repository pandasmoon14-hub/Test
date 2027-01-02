"""Offline derived review views. No dispatch, certification or owner inference."""
import argparse
import ast
from collections import defaultdict
from itertools import combinations
from pathlib import Path

import myravant_assist as assist


def compact(packet, condition, repo=assist.ROOT):
    if not condition.strip() or not assist.freshness(packet, repo)['fresh']:
        raise ValueError('Need a current packet and an explicit unmet condition')
    base, changes = assist.changed_paths(repo, packet['base'])
    if base != packet['base'] or changes != packet['changed_paths']:
        raise ValueError('Comparison changed')
    names = assist.tracked(repo)
    return _compact(packet, condition, repo, names)


def _compact(packet, condition, repo, names):
    base, changes = packet['base'], packet['changed_paths']
    catalog = assist.source(repo, assist.CATALOG, names)
    if assist.digest(catalog.read_bytes()) != packet['catalog_sha256']:
        raise ValueError('Catalog drift')
    paths = {'AGENTS.md', 'docs/development/START_HERE.md', assist.CATALOG,
             'docs/development/runtime_delivery_protocol.md',
             'docs/doctrine/control/post_r2a_transition_manifest.yaml',
             'docs/doctrine/control/post_r2a_transition_program.md'}
    for route in packet['routes']:
        paths.update(route['sources'] + route['tests'])
    paths.update(changes)
    paths.update(x['path'] for x in packet['extracts'])
    references = {}
    for name in sorted(paths):
        try:
            raw = assist.source(repo, name, names).read_bytes()
            references[name] = [assist.digest(raw), len(raw), len(raw.splitlines())]
        except (ValueError, OSError):
            references[name] = None
    return dict(version=1, kind='navigation', source=packet['source'], base=base,
                task=packet['task'], unmet=condition, routes=packet['routes'],
                tests=packet['suggested_tests'], changes=changes, impact=packet['impact'],
                unavailable=packet['unavailable_sources'], sha256_bytes_lines=references,
                expand=[(x['path'], x['first_line'], len(x['excerpt'].splitlines()))
                        for x in packet['extracts']],
                omitted='All excerpt text. Read controlling sources and expand before edits.',
                missing=['remote currency', 'permitted writes', 'independent evidence'],
                complete=False, certified=False, limits=assist.LIMITS)


def query(paths, symbol, repo=assist.ROOT):
    """Search explicitly selected tracked files. Spelling matches are not bindings."""
    if not symbol or not symbol.strip():
        raise ValueError('Empty search')
    names = assist.tracked(repo)
    source = assist.dev.context(repo)
    results = []
    for name in sorted(set(paths)):
        data = assist.source(repo, name, names).read_bytes()
        row = dict(path=name, sha256=assist.digest(data), matches=[])
        results.append(row)
        try:
            text = data.decode('utf-8-sig')
            if not name.endswith('.py'):
                row['matches'] = [(i, 'text') for i, line in enumerate(text.splitlines(), 1)
                                  if symbol in line]
                continue
            tree = ast.parse(text)
        except (UnicodeError, SyntaxError, ValueError) as error:
            row['unknown'] = type(error).__name__
            continue
        for node in ast.walk(tree):
            if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
                if node.name == symbol:
                    row['matches'].append((node.lineno, 'definition', node.end_lineno,
                                           ast.unparse(node.args) if hasattr(node, 'args') else None))
            elif isinstance(node, (ast.Attribute, ast.Name)):
                if getattr(node, 'attr', getattr(node, 'id', None)) == symbol:
                    kind = 'reference' if isinstance(node.ctx, ast.Load) else 'possible write'
                    row['matches'].append((node.lineno, kind))
            elif isinstance(node, ast.Call) and isinstance(node.func, (ast.Name, ast.Attribute)):
                if getattr(node.func, 'attr', getattr(node.func, 'id', None)) == symbol:
                    row['matches'].append((node.lineno, 'call'))
        row['matches'].sort()
    if source != assist.dev.context(repo):
        raise ValueError('Source changed')
    return dict(source=source, symbol=symbol, results=results, certified=False,
                limits='Static spelling only. Dynamic calls and authority require review.')


STAGES = [
    ('First Week, First Absence', 'three lives, work, scarcity, relationships and absence'),
    ('What Cultivation Buys', 'mastery, refinement, Technique, Paths, breakthrough and retraining'),
    ('The Expedition Goes Wrong', 'cargo, transport, hazards, conflict, intervention and rescue'),
    ('The Person Returns Changed', 'injured handler, two missed deliveries, 4 AU and recovery'),
    ('Work That Survives Its Maker', 'changed workplace, trained clerk, obligations and succession'),
]


def matrix(path):
    raw = Path(path).read_bytes()
    import json
    register = json.loads(raw)
    if register['version'] != '38.1':
        raise ValueError('Review changed register schema')
    axes = 'representation generation execution refusal persistence transfer installed blind human'.split()
    rows = []

    def add(key, scope, **fields):
        rows.append(dict(id=key, scope=scope, **fields, **dict.fromkeys(axes)))

    def inventory(group, prefix, size, width):
        items = register[group]
        ids = {f'{prefix}{i:0{width}d}' for i in range(1, size + 1)}
        if len(items) != size or {x['id'] for x in items} != ids:
            raise ValueError('Incomplete or duplicate ' + group)
        return sorted(items, key=lambda x: x['id'])

    families = inventory('families', 'M', 72, 2)
    valid = {f['id'] for f in families}
    for f in families:
        add(f['id'], f['title'], source=f['source'], decision_lead=f['decisions'],
            criterion=f['exit'], transfer_probe=f['transfer'], remaining=f['action'],
            reader_leads=f['readers'], case_leads=f['cases'])
    for p in inventory('practices', 'P', 120, 3):
        if p['family'] not in valid:
            raise ValueError('Unresolved family')
        add(p['id'], p['title'], family=p['family'], source=p['source'],
            decision_lead=p['decision'] or None, criterion=p['probe'], remaining=p['limit'])
    pairs = defaultdict(set)
    for case in register['cases']:
        group = set(case['mapped'])
        if group - valid:
            raise ValueError('Unknown case mapping')
        for pair in combinations(sorted(group), 2):
            pairs[pair].add(case['id'])
    for pair in sorted(pairs):
        add('+'.join(pair), 'Co-mapped case only', case_leads=sorted(pairs[pair]))
    for i, (title, criterion) in enumerate(STAGES, 1):
        add('S' + str(i), title, criterion=criterion, source='Owner acceptance scenario')
    return dict(version=1, source_sha256=assist.digest(raw), register=register['version'],
                limits=register['scope'], axes=axes, rows=rows,
                missing='Null means unverified. No runtime or approval inferred from the index.')


# These are hand-reviewed expectations for existing tests, never runtime operations.
BINDINGS = {
    'material': ('screen cloth, notice board, screen cord', 'tie', 'whole fastener',
                 'Reserved connection', 'fasten with screen cord or duplicate tie', 'digest unchanged'),
    'water': ('cleaning brush, pouring jug', 'rinse', 'water and residue separately',
              'Jug retains 3 water and receives 2 residue', 'not covered', 'not covered'),
    'time': ('waiting actor, checkpoint writer', 'wait', 'logical interval',
             'First tick survives restore', 'second write fails', 'retain acknowledged prefix'),
    'interface': ('installed client, actor', 'help', 'logical time',
                  'No time advance or checkpoint', 'unknown topic', 'read only'),
}


def plan(spec, repo=assist.ROOT):
    """Only order independent tests. A dependency is never runtime composition."""
    if (not isinstance(spec, dict) or set(spec) != {'version', 'mode', 'output', 'steps'}
            or type(spec['version']) is not int or spec['version'] != 1
            or spec['mode'] != 'test-only' or spec['output'] != 'plan'
            or not isinstance(spec['steps'], list) or not spec['steps']):
        raise ValueError('Expected v1 test-only plan')
    pending = {}
    for step in spec['steps']:
        if (not isinstance(step, dict) or set(step) != {'id', 'requires'}
                or not isinstance(step['id'], str) or step['id'] not in BINDINGS
                or step['id'] in pending or type(step['requires']) is not list
                or any(type(x) is not str for x in step['requires'])
                or len(set(step['requires'])) != len(step['requires'])):
            raise ValueError('Unknown, duplicate or malformed binding')
        pending[step['id']] = sorted(step['requires'])
    if any(set(deps) - pending.keys() for deps in pending.values()):
        raise ValueError('Missing prerequisite')
    names = assist.tracked(repo)
    acceptance = assist.source(repo, 'docs/development/feedback_acceptance.json', names)
    if assist.digest(acceptance.read_bytes().replace(b'\r\n', b'\n')) != '3a68f46e671d702558882544685dac2ee61c11386d70867f810fa44b4cb848d9':
        raise ValueError('Acceptance changed. Review bindings before reuse')
    criteria = {x['id']: x for x in assist.read_json(acceptance)['criteria']}
    catalog = assist.read_json(assist.source(repo, assist.CATALOG, names))
    if catalog['version'] != 1:
        raise ValueError('Unsupported catalog')
    rows = []
    while pending:
        ready = sorted(k for k, deps in pending.items() if pending.keys().isdisjoint(deps))
        if not ready:
            raise ValueError(f'Cyclic prerequisites {pending}')
        key = ready[0]
        target = criteria[key + '-example']['target']
        routes = [route for route in catalog['routes'] if route['id'] == key]
        if len(routes) != 1 or target not in [x['test'] for x in routes[0]['examples']]:
            raise ValueError('Stale registration ' + key)
        file, test = target.split('::')
        source = assist.source(repo, file, names).read_bytes()
        definitions = [n for n in ast.parse(source).body
                       if isinstance(n, ast.FunctionDef) and n.name == test]
        if len(definitions) != 1:
            raise ValueError('Missing or ambiguous test ' + target)
        fields = ('participants', 'method', 'units', 'outcome', 'refusal', 'interruption')
        rows.append(dict(id=key, requires=pending.pop(key), test=target,
                         sha256=assist.digest(source), line=definitions[0].lineno,
                         sources=routes[0]['sources'], **dict(zip(fields, BINDINGS[key], strict=True))))
    return dict(version=1, kind='candidate-test-plan', steps=rows, certified=False,
                limits='Existing checks only. Review authority, missing boundaries and supersession.')


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest='op', required=True)
    sub.add_parser('plan').add_argument('--spec', required=True)
    nav = sub.add_parser('compact')
    nav.add_argument('--packet', required=True)
    nav.add_argument('--condition', required=True)
    find = sub.add_parser('query')
    find.add_argument('symbol')
    find.add_argument('paths', nargs='+')
    sub.add_parser('matrix').add_argument('--register', required=True)
    for p in sub.choices.values():
        p.add_argument('--output', required=True)
    args = parser.parse_args()
    if args.op == 'plan':
        result = plan(assist.read_json(args.spec))
    elif args.op == 'compact':
        result = compact(assist.read_json(args.packet), args.condition)
    elif args.op == 'query':
        result = query(args.paths, args.symbol)
    else:
        result = matrix(args.register)
    assist.write_report(args.output, result, assist.ROOT)


if __name__ == '__main__':
    main()
