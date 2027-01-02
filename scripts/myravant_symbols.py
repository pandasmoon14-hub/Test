"""Resolve direct Python imports without importing or executing project code."""
import ast
import sys
from pathlib import Path
from collections import Counter
from importlib.util import resolve_name

import myravant_assist as a

FUNCTION = (ast.FunctionDef, ast.AsyncFunctionDef)
DEFINITION = (*FUNCTION, ast.ClassDef)
SCOPE = (*DEFINITION, ast.Lambda, ast.ListComp, ast.SetComp, ast.DictComp, ast.GeneratorExp)


def module_name(path):
    return path.removeprefix('src/').removesuffix('.py').replace('/', '.').removesuffix('.__init__')


def bindings(scope):
    """Conservative local names, including rebinding later in the same scope."""
    pending = list(ast.iter_child_nodes(scope))
    names = Counter()
    while pending:
        node = pending.pop()
        if isinstance(node, DEFINITION):
            names[node.name] += 1
        elif isinstance(node, ast.arg):
            names[node.arg] += 1
        elif isinstance(node, ast.Name) and isinstance(node.ctx, (ast.Store, ast.Del)):
            names[node.id] += 1
        elif isinstance(node, ast.alias):
            names[node.asname or node.name.split('.')[0]] += 1
        elif isinstance(node, (ast.ExceptHandler, ast.MatchAs, ast.MatchStar)):
            names[node.name] += 1
        elif isinstance(node, ast.MatchMapping):
            names[node.rest] += 1
        if not isinstance(node, SCOPE):
            pending.extend(ast.iter_child_nodes(node))
    return names


def imports(tree, path, target, symbol, gaps):
    targets = {target}
    if path.startswith(('scripts/', 'tests/')) and target.startswith('scripts.') and target.count('.') == 1:
        targets.add(target.partition('.')[2])
    module = module_name(path)
    package = module if path.endswith('/__init__.py') else module.rpartition('.')[0]
    for node in tree.body:
        if not isinstance(node, (ast.Import, ast.ImportFrom)):
            continue
        prefix = ''
        if isinstance(node, ast.ImportFrom):
            try:
                prefix = resolve_name('.'*node.level + (node.module or ''), package)
            except ImportError:
                gaps.append([path, node.lineno, 'invalid relative import'])
                continue
        for alias in node.names:
            name = alias.asname or alias.name
            if alias.name == '*':
                gaps.append([path, node.lineno, 'wildcard import'])
            elif prefix in targets and alias.name == symbol:
                yield name, node.lineno
            elif (prefix + '.' if prefix else '') + alias.name in targets:
                yield name + '.' + symbol, node.lineno


def analyze(path, tree, target, symbol, gaps):
    candidates = list(imports(tree, path, target, symbol, gaps))
    if module_name(path) == target:
        candidates.append((symbol, 0))
    root = bindings(tree)
    references = []
    for spelling, line in candidates:
        key = spelling.split('.')[0]
        if root[key] != 1 or '*' in root:
            gaps.append([path, line, 'ambiguous global binding', spelling])
            continue
        if line:
            references.append([path, line, 'import', spelling, ''])
        stack = [(tree, None, None, '')]
        while stack:
            node, parent, outer, scope = stack.pop()
            if isinstance(node, SCOPE):
                if not isinstance(node, DEFINITION) or key in bindings(node):
                    if any(isinstance(n, ast.Name) and n.id == key for n in ast.walk(node)):
                        gaps.append([path, node.lineno, 'shadowed or implicit scope', spelling])
                    continue
                scope = (scope + '.' if scope else '') + node.name
            if isinstance(node, (ast.Name, ast.Attribute)) and isinstance(node.ctx, ast.Load):
                if isinstance(node, ast.Name):
                    match = node.id == spelling
                else:
                    match = node.attr == symbol and ast.unparse(node) == spelling
                if match:
                    kind = 'call' if isinstance(parent, ast.Call) and parent.func is node else 'read'
                    if (isinstance(parent, ast.Attribute) and parent.value is node
                            and isinstance(outer, ast.Call) and outer.func is parent):
                        references.append([path, node.lineno, 'member_call',
                                           spelling + '.' + parent.attr, scope])
                    else:
                        references.append([path, node.lineno, kind, spelling, scope])
            stack.extend((child, node, parent, scope) for child in ast.iter_child_nodes(node))
    return references


def writers(node):
    if not isinstance(node, ast.ClassDef):
        return []
    result = []
    for method in node.body:
        if not isinstance(method, FUNCTION):
            continue
        args = method.args.posonlyargs + method.args.args
        if not args or args[0].arg != 'self':
            continue
        pending = list(method.body)
        while pending:
            item = pending.pop()
            if isinstance(item, SCOPE):
                continue
            if (isinstance(item, ast.Attribute) and isinstance(item.ctx, (ast.Store, ast.Del))
                    and isinstance(item.value, ast.Name) and item.value.id == 'self'):
                result.append([item.lineno, method.name, item.attr, type(item.ctx).__name__])
            pending.extend(ast.iter_child_nodes(item))
    return sorted(result)


def resolve(path, symbol, repo=a.ROOT, cache=None):
    return _resolve(path, symbol, repo, cache, None)


def _resolve(path, symbol, repo, cache, graph, *, batch=None):
    before = a.dev.context(repo) if batch is None else batch.source
    if (before['dirty'] or not path.startswith(('src/', 'scripts/', 'tests/'))
            or not path.endswith('.py') or not symbol.isidentifier()):
        raise ValueError('Require clean source and one top-level Python symbol')
    names = a.tracked(repo) if batch is None else batch.names
    target = module_name(path)
    if [n for n in names if n.endswith('.py') and module_name(n) == target] != [path]:
        raise ValueError('Missing or ambiguous module')
    edges, unavailable = a.import_graph(repo, names, cache) if graph is None else graph
    scope = {path} | {caller for caller, dependency in edges if dependency == path}
    hashes = {name: a.digest(a.source(repo, name, names).read_bytes()) for name in sorted(scope)}
    cache_path = None
    if cache is not None:
        folder = a.outside(cache, repo)
        policy = [sys.version, sys.implementation.name, a.digest(Path(__file__).read_bytes()),
                  a.digest(Path(a.__file__).read_bytes()), str(Path(repo).resolve()), before['head'],
                  path, symbol, hashes]
        cache_path = folder/('calls-' + a.digest(a.encoded([path, symbol])) + '.json')
        if cache_path.is_symlink():
            raise ValueError('Unsafe symbol cache')
        try:
            if cache_path.stat().st_size <= a.MAX_SNAPSHOT:
                data = a.read_json(cache_path)
                if data['policy'] == policy and data['digest'] == a.digest(a.encoded([policy, data['rows']])):
                    definition, writes, refs, gaps = data['rows']
                    if batch is None and before != a.dev.context(repo):
                        raise RuntimeError('Source changed during cache read')
                    return _result(before, symbol, definition, writes, refs, gaps, hashes, unavailable)
        except (OSError, ValueError, KeyError, TypeError, RecursionError):
            pass
    gaps, refs = [], []
    for name in hashes:
        raw = a.source(repo, name, names).read_bytes()
        if a.digest(raw) != hashes[name]:
            raise ValueError('Changed symbol inputs')
        tree = ast.parse(raw, filename=name) if batch is None else batch.tree(name, raw, hashes[name])
        if name == path:
            matches = [n for n in tree.body if isinstance(n, DEFINITION) and n.name == symbol]
            if len(matches) != 1 or bindings(tree)[symbol] != 1:
                raise ValueError('Need exactly one unambiguous top-level definition')
            node = matches[0]
            first = min([node.lineno] + [d.lineno for d in node.decorator_list])
            definition = [path, first, node.end_lineno, type(node).__name__]
            writes = writers(node)
        refs.extend(analyze(name, tree, target, symbol, gaps))
    if batch is None and before != a.dev.context(repo):
        raise ValueError('Source changed while resolving')
    if cache_path is not None:
        facts = [definition, writes, refs, gaps]
        # The existing publisher uses the key "rows" for its atomic envelope.
        a.publish_facts(cache_path, policy, facts)
    return _result(before, symbol, definition, writes, refs, gaps, hashes, unavailable)


def _result(before, symbol, definition, writes, refs, gaps, hashes, unavailable):
    tests = sorted({p + '::' + s.replace('.', '::') for p, _, kind, _, s in refs
                    if p.startswith('tests/') and kind in {'call', 'member_call'}
                    and s.split('.')[-1].startswith('test_')})
    return dict(head=before['head'], symbol=symbol, definition=definition, references=sorted(refs),
                possible_receiver_writes=writes, test_nodes=tests, hashes=hashes,
                gaps=sorted(gaps), unavailable=unavailable, authorized=False,
                limits=['Direct module imports and explicit loads only. Conditional and local imports, '
                        're-exports, dynamic dispatch, implicit scopes and indirect mutation may be missing.',
                        'Check candidate pytest nodes against collection. No inference of write authority.'])
