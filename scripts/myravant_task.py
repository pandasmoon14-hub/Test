"""Compile acceptance, navigation and direct symbol context from current sources."""
import argparse
import ast
import copy
from pathlib import Path

import myravant_assist as a
from myravant_review import compact, _compact
from myravant_symbols import _resolve


def compact_source(repo, path):
    data = a.source(repo, path).read_bytes()
    return [a.digest(data), len(data), len(data.splitlines())]


def compile_task(spec_path, path, symbol, base, *, evidence=None, cache=None, repo=a.ROOT, criterion=None):
    return _compile_task(spec_path, path, symbol, base, evidence=evidence, cache=cache,
                         repo=repo, criterion=criterion)


def _compile_task(spec_path, path, symbol, base, *, evidence=None, cache=None, repo=a.ROOT,
                  criterion=None, group=None):
    before = a.dev.context(repo) if group is None else group.source
    if before['dirty']:
        raise ValueError('Require a clean checkout')
    if group is None:
        spec = a.read_json(a.source(repo, spec_path))
        a.validate_spec(spec, repo)
    else:
        spec = group.spec
    todo = spec['criteria']
    original = None
    if evidence is not None:
        evidence = a.outside(evidence, repo)
        original = a.digest(evidence.read_bytes())
        result = a.resume(spec, evidence, repo)
        if result['evidence_stale']:
            raise ValueError('Stale acceptance evidence')
        todo = [c for c, r in zip(todo, result['criteria'], strict=True) if r['status'] != 'passed']
    if criterion is not None:
        if evidence is not None:
            raise ValueError('Cannot override evidence selection')
        todo = [item for item in todo if item['id'] == criterion]
        if len(todo) != 1:
            raise ValueError('Unknown criterion')
    unmet = todo[0] if todo else None
    condition = unmet['description'] if unmet else 'Check independent and platform gates'
    target = unmet['target'] if unmet and unmet['kind']=='test' else None
    task = spec['task'] + ' ' + condition
    if group is None:
        packet, graph = a.packet_with_graph(task, base, repo, cache_dir=cache, target=target)
        nav = compact(packet, condition, repo)
    else:
        packet, graph = a._packet(task, repo, 32000, target, group.inputs, before, stationary=True)
        nav = _compact(packet, condition, repo, group.names)
    facts = _resolve(path, symbol, repo, cache, graph, batch=group)
    _, start, end, _ = facts['definition']
    data = a.source(repo, path, group.names if group else None).read_bytes()
    text = ''.join(data.decode('utf-8-sig').splitlines(keepends=True)[start-1:end])
    if original:
        again = a.resume(spec, evidence, repo)
        if again != result or original != a.digest(evidence.read_bytes()):
            raise ValueError('Evidence changed during compilation')
    if (group is None and before != a.dev.context(repo)) or a.digest(data) != facts['hashes'][path]:
        raise ValueError('Source drift')
    calls = [row for row in facts['references'] if row[2] in {'call', 'member_call'}]
    tests = list(facts['test_nodes'])
    missing = []
    if target:
        file = target.partition('::')[0]
        if file not in nav['sha256_bytes_lines']:
            nav['sha256_bytes_lines'][file] = compact_source(repo, file)
        nav['required_test'] = target
        if target in tests:
            tests = [target] + [node for node in tests if node != target]
        if not any(file in r['tests'] or any(x['test']==target for x in r['examples'])
                   for r in packet['routes']):
            missing.append('No registered test route for ' + target)
        if not any(node == target or node.startswith(target + '::') for node in tests):
            missing.append('Direct call from selected test to subject unconfirmed')
    missing.extend('Missing source: ' + name for name, value in nav['sha256_bytes_lines'].items()
                   if value is None)
    if group is None and before != a.dev.context(repo):
        raise ValueError('Task sources changed')
    view = dict(version=1, head=before['head'], base=nav['base'], task=spec['task'],
                condition=unmet, next_step=condition, remaining=[c['id'] for c in todo],
                criteria=spec_path, criteria_sha256=a.digest(a.encoded(spec)),
                evidence=str(evidence) if evidence else None, evidence_sha256=original,
                authority_reference_unverified=spec.get('authorization_reference'),
                permitted_writes=None, defined=facts['definition'], symbol=symbol,
                file_sha256=a.digest(data), definition_sha256=a.digest(text.encode()), calls=calls[:12], call_count=len(calls),
                required_test=target, tests=tests[:12], test_count=len(tests),
                routes=[r['id'] for r in packet['routes']],
                gaps=len(facts['gaps']) + len(facts['unavailable']) + len(missing),
                unresolved=missing,
                expansion=['definition.py.txt', 'symbols.json', 'packet.json', 'navigation.json'],
                limits=facts['limits'] + nav['missing'], certified=False)
    return view, text, facts, packet, nav


class _Group:
    """Ephemeral read-only facts. A group cannot span an edit or a test launch."""
    def __init__(self, spec_path, base, cache, repo):
        self.source = a.dev.context(repo)
        if self.source['dirty']:
            raise ValueError('Require a clean checkout')
        self.spec_path = a.source(repo, spec_path)
        self.raw = self.spec_path.read_bytes()
        self.spec = a.dev.strict_json(self.raw)
        a.validate_spec(self.spec, repo)
        self.inputs = a.packet_inputs(repo, base, cache)
        self.names = self.inputs[0]
        self.trees = {}

    def tree(self, name, raw, digest):
        key = name, digest
        if key not in self.trees:
            value = ast.parse(raw, filename=name)
            if len(self.trees) < 256:
                self.trees[key] = value
            return value
        return self.trees[key]

    def check(self, repo, base, views):
        # Check every retained source, not just the first subject in the group.
        hashes = {}
        for _, _, facts, packet, nav in views:
            def record(path, value):
                if hashes.setdefault(path, value) != value:
                    raise ValueError('Inconsistent read within context group')
            record(a.CATALOG, packet['catalog_sha256'])
            for entry in packet['extracts']:
                record(entry['path'], entry['sha256'])
            for path, item in nav['sha256_bytes_lines'].items():
                if item is not None:
                    record(path, item[0])
            for path, value in facts['hashes'].items():
                record(path, value)
        read = a._module_reader(repo, self.names)
        if (self.spec_path.read_bytes() != self.raw or a.tracked(repo) != self.names
                or a.changed_paths(repo, base) != self.inputs[2:4]
                or any(a.digest(read(k)) != v for k, v in hashes.items())
                or self.source != a.dev.context(repo)):
            raise ValueError('Drift during context group')


def compile_many(spec_path, requests, base, *, cache=None, repo=a.ROOT):
    """Equivalent previews for one tracked spec. Resume each evidence run separately."""
    if (type(requests) is not list or not 1 <= len(requests) <= 32
            or any(type(r) is not dict or set(r) != {'criterion', 'path', 'symbol'}
                   or not all(isinstance(v, str) and v for v in r.values()) for r in requests)):
        raise ValueError('Expected 1 to 32 explicit source requests')
    repo = Path(repo).resolve()
    group = _Group(spec_path, base, cache, repo)
    views = [_compile_task(spec_path, base=base, repo=repo, group=group, cache=cache, **request)
             for request in requests]
    group.check(repo, base, views)
    return [copy.deepcopy(row) for row in views]


def write(folder, *args, repo=a.ROOT, **kwargs):
    folder = a.outside(folder, repo)
    return write_view(folder, compile_task(*args, repo=repo, **kwargs), repo)


def write_view(folder, compiled, repo=a.ROOT):
    folder = a.outside(folder, repo)
    view, text, facts, packet, nav = compiled
    view = dict(view)
    folder.mkdir(parents=True, exist_ok=False)
    (folder/'definition.py.txt').write_bytes(text.encode())
    for name, data in [('symbols', facts), ('packet', packet), ('navigation', nav)]:
        a.write_report(folder/(name+'.json'), data, repo)
    view['artifacts'] = {name: a.digest((folder/name).read_bytes()) for name in view['expansion']}
    a.write_report(folder/'task.json', view, repo)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('spec')
    parser.add_argument('path', nargs='?')
    parser.add_argument('symbol', nargs='?')
    parser.add_argument('--requests', type=Path)
    parser.add_argument('--criterion')
    parser.add_argument('--base', required=True)
    parser.add_argument('--output', required=True, type=Path)
    parser.add_argument('--evidence', type=Path)
    parser.add_argument('--cache-dir', type=Path)
    args = parser.parse_args()
    if args.requests:
        if args.path or args.symbol or args.evidence or args.criterion:
            parser.error('Use a request list by itself')
        result = compile_many(args.spec, a.read_json(args.requests), args.base, cache=args.cache_dir)
        root = a.outside(args.output, a.ROOT)
        root.mkdir(parents=True)
        for number, view in enumerate(result, 1):
            write_view(root/f'{number:02d}', view)
        a.write_report(root/'index.json', [a.read_json(p) for p in sorted(root.glob('*/task.json'))], a.ROOT)
    else:
        if not args.path or not args.symbol:
            parser.error('Supply a path and symbol or a request list')
        write(args.output, args.spec, args.path, args.symbol, args.base, criterion=args.criterion,
              evidence=args.evidence, cache=args.cache_dir)
