"""Incremental local observations for MDIAL. No inference of authority or acceptance."""
import argparse
import ast
from collections import defaultdict
from contextlib import closing
import json
from pathlib import Path
import sqlite3
import sys
import warnings
import zlib

import myravant_assist as a
from myravant_impact import callers

REGISTER = 'docs/development/mdial_register.json'
KINDS = {'find_symbol': {'definition'}, 'find_references': {'reference', 'call', 'base'},
         'get_state_writers': {'store', 'delete', 'mutator'}, 'get_interface_contract': {'definition', 'base'},
         'get_persistence_impact': {'persistence'}, 'get_registrations': {'registration', 'dynamic'}}


def facts(tree):
    rows = []
    for node in ast.walk(tree):
        def add(kind, name):
            rows.append([kind, name, node.lineno, node.end_lineno])
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
            add('definition', node.name)
            if isinstance(node, ast.ClassDef):
                for base in node.bases:
                    add('base', ast.unparse(base))
            for decorator in node.decorator_list:
                add('registration', ast.unparse(decorator).split('(')[0])
        if isinstance(node, (ast.Attribute, ast.Name)):
            name = node.attr if isinstance(node, ast.Attribute) else node.id
            add({ast.Store:'store', ast.Del:'delete'}.get(type(node.ctx), 'reference'), name)
        if isinstance(node, ast.Call):
            name = getattr(node.func, 'attr', getattr(node.func, 'id', ''))
            add('call', name)
            if name in ('append', 'extend', 'update', 'pop', 'remove', 'clear', 'add', 'discard', 'setdefault'):
                if isinstance(node.func, ast.Attribute):
                    add('mutator', ast.unparse(node.func.value))
            if name in ('getattr','setattr','__import__','import_module','eval','exec') or not name:
                add('dynamic', name)
            if any(word in name.lower() for word in ('register','provide','bind')):
                add('registration', name)
            if any(word in name.lower() for word in ('restore','checkpoint','save','replay','commit','settle')):
                add('persistence', name)
    return rows


def cache_checksum(key, payload, imports):
    # The fixed-width key binds both the parsing policy and source bytes.
    return a.digest(key.encode('ascii') + len(payload).to_bytes(8, 'big') + payload + imports)


def scan(db, key, data):
    result = db.execute('SELECT payload, imports, checksum FROM facts WHERE key=?', (key,)).fetchone()
    if result and all(type(v) is bytes for v in result[:2]) and cache_checksum(key, result[0], result[1]) == result[2]:
        return result[0], json.loads(result[1]), False
    tree = ast.parse(data.decode('utf-8-sig'))
    imports = a.syntax_facts(data, tree=tree)
    raw = a.encoded(imports)
    payload = zlib.compress(a.encoded(facts(tree)))
    db.execute('INSERT OR REPLACE INTO facts(key,payload,imports,checksum) VALUES (?,?,?,?)',
               (key, payload, raw, cache_checksum(key, payload, raw)))
    return payload, imports, True


def inventory(root, repo=a.ROOT):
    root = a.outside(root, repo)
    root.mkdir(exist_ok=True, parents=True, mode=0o700)
    dbfile = root/'syntax.sqlite'
    if dbfile.is_symlink():
        raise ValueError('Aliased cache')
    try:
        return _inventory(dbfile, repo)
    except sqlite3.DatabaseError as exc:
        # Never repair or replace a damaged store in place. Propagate lock,
        # quota, schema and permission failures instead of masking them.
        if (getattr(exc, 'sqlite_errorcode', 0) & 255) not in (sqlite3.SQLITE_CORRUPT, sqlite3.SQLITE_NOTADB):
            raise
        warnings.warn('Syntax cache damaged. Rebuilding in memory.', RuntimeWarning, stacklevel=2)
        return _inventory(':memory:', repo)


def _inventory(dbfile, repo):
    before = a.dev.context(repo)
    if before['dirty']:
        raise ValueError('Clean tracked snapshot required')
    names = a.tracked(repo)
    policy = a.digest(Path(__file__).read_bytes() + Path(a.__file__).read_bytes() + sys.version.encode())
    read = a._module_reader(repo, names)
    imports = {}
    indexed, hashes, misses, gaps = {}, {}, [], []
    with closing(sqlite3.connect(dbfile)) as db, db:
        db.execute('CREATE TABLE IF NOT EXISTS facts(key TEXT PRIMARY KEY,payload BLOB,imports BLOB,checksum TEXT)')
        # Missing import bytes in v1 are always a miss. Never reuse old syntax
        # as a complete new record or alter the checkout during an upgrade.
        if 'imports' not in {row[1] for row in db.execute('PRAGMA table_info(facts)')}:
            db.execute('ALTER TABLE facts ADD COLUMN imports BLOB')
        for path in sorted(names):
            if not path.endswith('.py') or not path.startswith(('scripts/', 'tests/', 'src/')):
                continue
            data = read(path)
            hashes[path] = a.digest(data)
            try:
                indexed[path], imports[path], changed = scan(db, policy + hashes[path], data)
                if changed:
                    misses.append(path)
            except (SyntaxError, UnicodeError, RecursionError):
                gaps.append(path)
        edges, unresolved = a.link_imports(a.module_paths(names), imports)
        # Bound persistent rows to the verified inventory in this transaction.
        db.execute('CREATE TEMP TABLE live(key TEXT PRIMARY KEY)')
        db.executemany('INSERT OR IGNORE INTO live VALUES (?)', ((policy + hashes[p],) for p in indexed))
        db.execute('DELETE FROM facts WHERE key NOT IN (SELECT key FROM live)')
        if before != a.dev.context(repo) or names != a.tracked(repo) or any(
                a.digest(read(p)) != h for p, h in hashes.items()):
            raise ValueError('Source changed during indexing')
    return dict(source=before, hashes=hashes, edges=edges, indexed=indexed,
                parsed=misses, gaps=gaps + unresolved)


def register(repo=a.ROOT):
    import graphlib
    raw = a.read_json(repo/REGISTER)
    rows = raw['obligations']
    graph = {row['id']:row['depends'] for row in rows}
    expected = {f'{i:02}' for i in range(14)} | {f'X{i:02}' for i in range(1,15)}
    if len(rows) != 28 or set(graph) != expected or any(set(d)-expected for d in graph.values()):
        raise ValueError('Incomplete obligation graph')
    order = list(graphlib.TopologicalSorter(graph).static_order())
    status, uses = {}, defaultdict(list)
    tracked = a.tracked(repo)
    for key in order:
        r = next(x for x in rows if x['id']==key)
        paths = sorted(set(r['implementation'] + r['tests']))
        for p in paths:
            uses[p].append(key)
        status[key] = dict(scope=r['original_scope'], historical_remaining=r['remaining'],
                           remaining=r.get('current', {}).get('next_action', r['remaining']),
                           missing=[p for p in paths if p not in tracked or not (repo/p).is_file()],
                           dependencies=graph[key], acceptance='requires separate evidence')
    return dict(order=order, obligations=status, shared={p:v for p,v in uses.items() if len(v)>1})


def query_many(index, requests, *, repo=a.ROOT, limit=30):
    """Decode each selected file once for multiple AST questions in one checkout."""
    if (type(limit) is not int or not 1 <= limit <= 200 or type(requests) is not list
            or not 1 <= len(requests) <= 64):
        raise ValueError('Bounded syntax questions required')
    if a.dev.context(repo) != index['source']:
        raise ValueError('Refresh stale index')
    targets = defaultdict(list)
    results = []
    for item in requests:
        if (not isinstance(item, dict) or item.keys() - {'operation', 'path', 'symbol'}
                or not all(isinstance(v, str) for v in item.values()) or item.get('operation') not in KINDS):
            raise ValueError('Unsupported fact query')
        path, symbol, operation = item.get('path',''), item.get('symbol',''), item['operation']
        if path and path not in index['hashes']:
            raise ValueError('Unknown subject')
        result = dict(head=index['source']['head'], operation=operation, path=path,
                      digest=index['hashes'].get(path), unresolved=index['gaps'][:limit],
                      authority=False, certified=False, matches=[], total=0)
        results.append(result)
        for kind in KINDS[operation]:
            targets[kind, symbol].append(result)
    paths = {r['path'] for r in results}
    for p, blob in index['indexed'].items():
        if '' not in paths and p not in paths:
            continue
        for kind, name, line, end in json.loads(zlib.decompress(blob)):
            for key in ((kind, ''), (kind, name)) if name else ((kind, ''),):
                for row in targets.get(key, ()):
                    if not row['path'] or row['path'] == p:
                        if row['total'] < limit:
                            row['matches'].append([p, line, end, kind, name])
                        row['total'] += 1
    if a.dev.context(repo) != index['source']:
        raise ValueError('Source drift during query')
    return results


def query(index, operation, path='', symbol='', *, repo=a.ROOT, limit=30):
    if type(limit) is not int or not 1 <= limit <= 200:
        raise ValueError('Bounded result required')
    if a.dev.context(repo) != index['source']:
        raise ValueError('Refresh stale index')
    if path and path not in index['hashes']:
        raise ValueError('Unknown subject')
    result = dict(head=index['source']['head'], operation=operation, path=path,
                  digest=index['hashes'].get(path), unresolved=index['gaps'][:limit],
                  authority=False, certified=False)
    if operation in KINDS:
        hits = []
        for p, blob in index['indexed'].items():
            if path and p != path:
                continue
            for kind,name,line,end in json.loads(zlib.decompress(blob)):
                if kind in KINDS[operation] and (not symbol or name==symbol):
                    hits.append([p,line,end,kind,name])
        result.update(matches=hits[:limit], total=len(hits))
    elif operation == 'get_production_status':
        result.update(register(repo))
    elif path and operation in ('get_dependencies','get_affected_tests','get_change_impact',
                                'get_task_context','get_semantic_owner','get_canon_constraints'):
        affected = callers(path, index['edges'])
        dependencies = callers(path, [(b,a_) for a_,b in index['edges']])
        catalog = a.read_json(repo/a.CATALOG)
        routes = [r for r in catalog['routes'] if path in r['sources'] + r['tests']]
        tests = sorted({p for p in affected if p.startswith('tests/test_')} |
                       {p for r in routes for p in r['tests']})
        result.update(dependencies=dependencies[:limit], callers=affected[:limit],
                      counts=[len(dependencies),len(affected),len(tests)], tests=tests[:limit],
                      contract_leads=sorted({p for r in routes for p in r['sources']
                                             if p.startswith('docs/')})[:limit],
                      owner='unresolved until reviewed', dynamic_coverage='manual')
        if operation == 'get_task_context':
            requests = [dict(operation=op, path=path) for op in
                        ('get_state_writers','get_registrations','get_persistence_impact')]
            result['observations'] = {row['operation']:row['matches']
                                      for row in query_many(index, requests, repo=repo, limit=limit)}
    else:
        raise ValueError('Unsupported operation or missing path')
    return result


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('cache', type=Path)
    parser.add_argument('operation', nargs='?')
    parser.add_argument('--requests', type=Path)
    parser.add_argument('--path', default='')
    parser.add_argument('--symbol', default='')
    args = parser.parse_args()
    if bool(args.operation) == bool(args.requests) or args.requests and (args.path or args.symbol):
        parser.error('Choose a single operation or a list of fact queries')
    index = inventory(args.cache)
    result = (query_many(index, a.read_json(args.requests)) if args.requests
              else query(index,args.operation,args.path,args.symbol))
    print(json.dumps(dict(parsed=len(index['parsed']), result=result)))
