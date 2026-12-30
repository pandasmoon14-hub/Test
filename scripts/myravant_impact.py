"""Read-only impact leads. Never narrows certification or determines authority."""
import argparse
from collections import defaultdict
import re

import myravant_assist as a
from myravant_review import query


def callers(path, edges):
    reverse = defaultdict(set)
    for caller, dependency in edges:
        reverse[dependency].add(caller)
    pending, visited = [path], {path}
    while pending:
        for caller in reverse[pending.pop()] - visited:
            visited.add(caller)
            pending.append(caller)
    return sorted(visited - {path})


def inspect_change(path, symbol, *, repo=a.ROOT, cache=None):
    before = a.dev.context(repo)
    names = a.tracked(repo)
    a.source(repo, path, names)
    catalog = a.read_json(a.source(repo, a.CATALOG, names))
    if catalog['version'] != 1:
        raise ValueError('Unknown catalog')
    edges, gaps = a.import_graph(repo, names, cache)
    downstream = callers(path, edges)
    scope = {path, *downstream}
    tests = {p for p in scope if p.startswith('tests/test_')}
    contracts = set()
    for route in catalog['routes']:
        if scope.intersection(route['sources'] + route['tests']):
            tests.update(route['tests'])
            contracts.update(p for p in route['sources'] if p.startswith('docs/'))
    references = query([path], symbol, repo)['results'][0]
    leads = defaultdict(list)
    for file in sorted(contracts | {path}):
        try:
            lines = a.source(repo, file, names).read_text(encoding='utf-8-sig').splitlines()
        except (OSError, ValueError) as exc:
            gaps.append(dict(path=file, reason=type(exc).__name__))
            continue
        for number, line in enumerate(lines, 1):
            for label, pattern in (
                ('persistence', r'checkpoint|restore|replay|journal|serializ'),
                ('owner', r'\bowns\b|owner|AFQR-|RT-\d+'),
                ('decision', r'approval|approved|DEC-?\d+'),
                ('supersession', r'supersed|replac|withdraw|obsolete'),
                ('dynamic', r'getattr\(|__import__|import_module\(')):
                if re.search(pattern, line, re.I):
                    leads[label].append((file, number))
    if before != a.dev.context(repo):
        raise ValueError('Source drift')
    return dict(source=before, path=path, symbol=references, callers=downstream,
                dependencies=sorted(y for x, y in edges if x == path),
                affected_tests=sorted(tests), contracts=sorted(contracts),
                persistence=leads['persistence'], owner=leads['owner'],
                decisions=leads['decision'], supersession=leads['supersession'],
                dynamic=leads['dynamic'], unavailable=gaps, authorized=False,
                limits='Static imports and lexical leads only. Check dynamic calls, aliases, '
                       'owner approvals and later decisions. Run full certification separately.')


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('path')
    parser.add_argument('symbol')
    parser.add_argument('--cache-dir')
    parser.add_argument('--output', required=True)
    args = parser.parse_args()
    a.write_report(args.output, inspect_change(args.path, args.symbol, cache=args.cache_dir), a.ROOT)
