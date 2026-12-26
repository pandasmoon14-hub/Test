"""Compile acceptance, navigation and direct symbol context from current sources."""
import argparse
from pathlib import Path

import myravant_assist as a
from myravant_review import compact
from myravant_symbols import _resolve


def compile_task(spec_path, path, symbol, base, *, evidence=None, cache=None, repo=a.ROOT, criterion=None):
    before = a.dev.context(repo)
    if before['dirty']:
        raise ValueError('Require a clean checkout')
    file = a.source(repo, spec_path)
    spec = a.read_json(file)
    a.validate_spec(spec, repo)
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
    packet, graph = a.packet_with_graph(spec['task'] + ' ' + condition, base, repo, cache_dir=cache)
    nav = compact(packet, condition, repo)
    facts = _resolve(path, symbol, repo, cache, graph)
    _, start, end, _ = facts['definition']
    data = a.source(repo, path).read_bytes()
    text = ''.join(data.decode('utf-8-sig').splitlines(keepends=True)[start-1:end])
    if original:
        again = a.resume(spec, evidence, repo)
        if again != result or original != a.digest(evidence.read_bytes()):
            raise ValueError('Evidence changed during compilation')
    if before != a.dev.context(repo) or a.digest(data) != facts['hashes'][path]:
        raise ValueError('Source drift')
    calls = [row for row in facts['references'] if row[2] in {'call', 'member_call'}]
    view = dict(version=1, head=before['head'], base=nav['base'], task=spec['task'],
                condition=unmet, next_step=condition, remaining=[c['id'] for c in todo],
                criteria=spec_path, criteria_sha256=a.digest(a.encoded(spec)),
                evidence=str(evidence) if evidence else None, evidence_sha256=original,
                authority_reference_unverified=spec.get('authorization_reference'),
                permitted_writes=None, defined=facts['definition'], symbol=symbol,
                file_sha256=a.digest(data), definition_sha256=a.digest(text.encode()), calls=calls[:12], call_count=len(calls),
                tests=facts['test_nodes'][:12], test_count=len(facts['test_nodes']),
                routes=[r['id'] for r in packet['routes']],
                gaps=len(facts['gaps']) + len(facts['unavailable']),
                expansion=['definition.py.txt', 'symbols.json', 'packet.json', 'navigation.json'],
                limits=facts['limits'] + nav['missing'], certified=False)
    return view, text, facts, packet, nav


def write(folder, *args, repo=a.ROOT, **kwargs):
    folder = a.outside(folder, repo)
    view, text, facts, packet, nav = compile_task(*args, repo=repo, **kwargs)
    folder.mkdir(parents=True, exist_ok=False)
    (folder/'definition.py.txt').write_bytes(text.encode())
    for name, data in [('symbols', facts), ('packet', packet), ('navigation', nav)]:
        a.write_report(folder/(name+'.json'), data, repo)
    view['artifacts'] = {name: a.digest((folder/name).read_bytes()) for name in view['expansion']}
    a.write_report(folder/'task.json', view, repo)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('spec')
    parser.add_argument('path')
    parser.add_argument('symbol')
    parser.add_argument('--base', required=True)
    parser.add_argument('--output', required=True, type=Path)
    parser.add_argument('--evidence', type=Path)
    parser.add_argument('--cache-dir', type=Path)
    args = parser.parse_args()
    write(args.output, args.spec, args.path, args.symbol, args.base,
          evidence=args.evidence, cache=args.cache_dir)
