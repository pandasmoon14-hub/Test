"""Locate recurring engineering work in first-parent patches, without inferring permission."""
import argparse
import ast
from collections import Counter, defaultdict
import io
from pathlib import Path
import re
import subprocess

import myravant_assist as assist

# Vocabulary is a retrieval aid. Recurrence also requires executable structure
# and distinct source changes. Semantic equivalence is assessed separately.
FAMILIES = {
    'transition': 'transition commit apply execute settle delta',
    'resource': 'water residue transfer debit credit resource consume capacity',
    'inventory': 'inventory placement pickup custody carry drop reserve material',
    'qualification': 'qualify qualified eligible available capability opportunity validate',
    'time': 'interval duration clock tick time advance wait',
    'evidence': 'evidence receipt trace report register record',
    'serialization': 'serialize canonical checkpoint save dumps encode payload',
    'restore': 'restore load decode loads recover rebuild',
    'replay': 'replay journal history predecessor',
    'routing': 'parse route request dispatch command',
    'actor': 'actor participation consent willing task npc',
    'environment': 'environment exposure drying surface movement passage locality',
    'verification': 'assert test check verify assess compare',
}
WORDS = {k: set(v.split()) for k, v in FAMILIES.items()}


def symbols(raw):
    """Compare bodies as ASTs, ignoring comments, variable locations and whitespace."""
    tree = ast.parse(raw)
    out = {}
    for parent in [tree, *(n for n in tree.body if isinstance(n, ast.ClassDef))]:
        for fn in parent.body:
            if not isinstance(fn, (ast.FunctionDef, ast.AsyncFunctionDef)):
                continue
            name = (parent.name + '.' if parent is not tree else '') + fn.name
            # Same-name overloads are not safe evidence of a unique interface.
            if name in out:
                out[name] = None
                continue
            out[name] = (assist.digest(ast.dump(fn).encode()), fn)
    return out


def features(fn):
    nodes = list(ast.walk(fn))
    calls = sorted({getattr(n.func, 'attr', getattr(n.func, 'id', '<dynamic>'))
                    for n in nodes if isinstance(n, ast.Call)})
    writes = sorted({n.attr for n in nodes if isinstance(n, ast.Attribute)
                     and isinstance(n.ctx, (ast.Store, ast.Del))})
    flags = {name for name, kind in [('guard', (ast.If, ast.Match, ast.Assert)),
                                     ('iterate', (ast.For, ast.While, ast.comprehension)),
                                     ('refuse', (ast.Raise, ast.ExceptHandler)),
                                     ('yield', (ast.Yield, ast.YieldFrom)),
                                     ('check', ast.Assert), ('return', ast.Return)]
             if any(isinstance(n, kind) for n in nodes)}
    if writes:
        flags.add('write')
    if calls:
        flags.add('call')
    names = {n.attr for n in nodes if isinstance(n, ast.Attribute)}
    names.update(n.id for n in nodes if isinstance(n, ast.Name))
    words = set(re.findall('[a-z]+', ' '.join([fn.name, *names, *calls]).lower()))
    if 'check' in flags:
        words.add('assert')
    if len(flags) < 2 or not (calls or writes or 'check' in flags):
        return None
    return dict(signature=ast.unparse(fn.args), lines=[fn.lineno, fn.end_lineno],
                roles=sorted(k for k, terms in WORDS.items() if terms & words),
                shape=sorted(flags), calls=calls, writes=writes)


def blobs(repo, ids):
    """Read historical blobs in fixed-size groups. Never import historical code."""
    for start in range(0, len(ids), 16):
        group = ids[start:start + 16]
        result = subprocess.run(['git', 'cat-file', '--batch'], cwd=repo, check=True,
                                input=(''.join(s + '\n' for s in group)).encode(), stdout=subprocess.PIPE)
        stream = io.BytesIO(result.stdout)
        for oid in group:
            name, kind, size = stream.readline().decode().strip().split()
            if name != oid or kind != 'blob':
                raise ValueError('Unresolved history object')
            data = stream.read(int(size))
            if len(data) != int(size) or stream.read(1) != b'\n':
                raise ValueError('Incomplete history object')
            yield oid, data


def describe(raw):
    return {name: (value[0], features(value[1])) for name, value in symbols(raw).items() if value}


def history(revision, *, count=36, repo=assist.ROOT):
    if not re.fullmatch('[0-9a-f]{40}', revision) or type(count) is not int or not 1 <= count <= 100:
        raise ValueError('Supply a pinned revision and 1..100 assignments')
    raw = assist.dev.git(repo, 'log', '--first-parent', '--diff-merges=first-parent',
                         '--format=@@%H %s', '--raw', '--no-abbrev', '--no-renames',
                         '-n', str(count), revision, '--', 'src/astra_runtime', 'tests', 'scripts')
    patches, objects, titles = [], set(), {}
    for line in raw.decode().splitlines():
        if line.startswith('@@'):
            current, title = line[2:].split(' ', 1)
            titles[current] = title
        elif line.startswith(':'):
            info, path = line.split('\t', 1)
            _, mode, old, new, status = info.split()
            if status in ('M', 'A') and mode.startswith('100') and path.endswith('.py'):
                patches.append((current, path, old, new))
                objects.add(new)
                if status == 'M':
                    objects.add(old)
    if len(objects) > 3000:
        raise ValueError('Narrow the history range')
    facts, gaps = {}, []
    for oid, data in blobs(repo, sorted(objects)):
        try:
            facts[oid] = describe(data)
        except (UnicodeError, SyntaxError, RecursionError) as error:
            gaps.append([oid, type(error).__name__])
    groups = defaultdict(list)
    records = []
    for commit, path, old, new in patches:
        if new not in facts or (old.strip('0') and old not in facts):
            continue
        for name, (digest, feature) in facts[new].items():
            prior = facts.get(old, {}).get(name)
            if not feature or not feature['roles'] or (prior and prior[0] == digest):
                continue
            index = len(records)
            records.append(dict(commit=commit, path=path, symbol=name, blob=new,
                                previous=old, body=digest, **feature))
            for role in feature['roles']:
                groups[role, tuple(feature['shape'])].append(index)
    recurring = []
    for (role, shape), ids in sorted(groups.items()):
        rows = [records[i] for i in ids]
        counts = {k: len({row[k] for row in rows}) for k in ('commit', 'path', 'body')}
        if min(counts.values()) < 2:
            continue
        common = set.intersection(*(set(r['calls']) for r in rows))
        recurring.append(dict(role=role, shape=list(shape), members=ids, distinct=counts,
                              shared_calls=sorted(common), semantic_reuse='requires reviewed interface'))
    return dict(revision=revision, assignments=titles, observations=records, recurring=recurring,
                frequency=dict(sorted(Counter(g['role'] for g in recurring).items())), gaps=gaps,
                limits='First-parent changed Python bodies. Spelling and control shape are leads only.')


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('revision')
    parser.add_argument('output', type=Path)
    parser.add_argument('--count', type=int, default=36)
    args = parser.parse_args()
    assist.write_report(args.output, history(args.revision, count=args.count), assist.ROOT)
