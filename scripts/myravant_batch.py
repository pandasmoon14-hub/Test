"""Run only fixed local engineering checks. A pass never authorizes other work."""
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing
from graphlib import TopologicalSorter
import argparse
import json
import os
from pathlib import Path
import shutil
import sqlite3
import tempfile
import time

import myravant_assist as a
import myravant_journal as journal

CHECKS = {
    'index': ('index', 'test_delta', ()),
    'inputs': ('inputs', 'test_mutable_inputs', ()),
    'water': ('probes', 'test_generated_contract[water]', ('inputs',)),
    'material': ('probes', 'test_generated_contract[material]', ('inputs',)),
    'time': ('probes', 'test_generated_contract[time]', ('inputs',)),
    'register': ('index', 'test_graph_and_register', ('index',)),
}


def route(work, *, minimum='FAST', uncertain=False):
    levels = ('FAST','STANDARD','COMPREHENSIVE')
    if not work or type(uncertain) is not bool:
        raise ValueError('Explicit scope required')
    tiers = {'lookup':0,'status':0,'documentation':0,'focused':1,'generation':1,
             'implementation':1,'persistence':2,'authority':2,'integration':2,'acceptance':2}
    reasons = sorted(set(work))
    rank = max(levels.index(minimum), 2 if uncertain else 0, *(tiers.get(k,2) for k in reasons))
    return dict(workflow=levels[rank], reasons=reasons, minimum=minimum, uncertain=uncertain)


def specification(key):
    suite, case, _ = CHECKS[key]
    target = f'tests/test_mdial_{suite}.py::{case}'
    return dict(version=1, task='Local MDIAL probe '+key, criteria=[
        dict(id=key, kind='test', description=case, target=target, expected_nodes=[target])])


def fingerprint(value):
    return a.digest(a.encoded(value))


def snapshot(repo):
    src = a.dev.context(repo)
    if src['dirty']:
        raise ValueError('Clean checkout required')
    specs = {k:specification(k) for k in CHECKS}
    return dict(source=src, runtime=journal.runtime(repo, os.environ),
                environment=journal.environment(os.environ),
                tests={k:a.selection_inputs(s,repo) for k,s in specs.items()},
                definitions=fingerprint(CHECKS), specs=fingerprint(specs))


def eligible(done, workers):
    graph = {k:v[2] for k,v in CHECKS.items()}
    order = tuple(TopologicalSorter(graph).static_order())
    if set(order) != set(graph) or not set(done) <= set(graph):
        raise ValueError('Unregistered dependency')
    return [k for k in order if k not in done and set(graph[k]) <= set(done)][:workers]


def publish(path, data):
    fd, tmp = tempfile.mkstemp(dir=path.parent)
    try:
        with os.fdopen(fd,'wb') as stream:
            stream.write(a.encoded(data))
            stream.flush()
            os.fsync(stream.fileno())
        os.replace(tmp,path)
    finally:
        Path(tmp).unlink(missing_ok=True)


def verify(folder, records, repo):
    done = set()
    for row in records:
        key = row['key']
        if key not in eligible(done,len(CHECKS)):
            raise ValueError('Duplicate or premature check')
        root = folder/row['directory']
        if root.parent != folder or root.is_symlink() or not root.name.startswith(key+'-'):
            raise ValueError('Invalid evidence directory')
        report = root/'acceptance.json'
        if a.digest(report.read_bytes()) != row['sha256']:
            raise ValueError('Changed report')
        if a.resume(specification(key),report,repo)['evidence_stale']:
            raise ValueError('Stale evidence')
        passed = a.read_json(report)['all_criteria_passed']
        if row['passed'] is not passed:
            raise ValueError('Contradictory completion')
        if passed:
            done.add(key)
    return done


def run(folder, head, *, tip=None, workers=2, repo=a.ROOT):
    """One wave per invocation. Retain orphan attempts but never infer their success."""
    a.dev.require_assertions()
    if type(workers) is not int or workers not in (1,2):
        raise ValueError('One or two workers')
    folder = a.outside(folder,repo)
    folder.mkdir(mode=0o700,parents=True,exist_ok=True)
    state = folder/'state.json'
    lock = folder/'lease.sqlite'
    if state.is_symlink() or lock.is_symlink():
        raise ValueError('Unsafe storage')
    with closing(sqlite3.connect(lock,timeout=0)) as db:
        db.execute('BEGIN IMMEDIATE')
        start = time.monotonic()
        identity = snapshot(repo)
        if identity['source']['head'] != head:
            raise ValueError('Wrong source')
        records = []
        if state.exists():
            old = a.read_json(state)
            if not tip or fingerprint(old)!=tip or old['identity']!=identity:
                raise ValueError('Check independently retained tip and source')
            records = old['attempts']
        elif tip is not None:
            raise ValueError('Missing state')
        done = verify(folder,records,repo)
        if not records and any(p.name.startswith(tuple(k+'-' for k in CHECKS)) for p in folder.iterdir()):
            raise ValueError('Preserve orphan evidence and restart in a new directory')
        keys = eligible(done,min(workers,os.cpu_count() or 1))
        if keys and shutil.disk_usage(folder).free < 512*1024**2:
            raise ValueError('Insufficient disk reserve')
        def execute(key):
            output = Path(tempfile.mkdtemp(dir=folder,prefix=key+'-'))
            clock = time.monotonic()
            report = a.acceptance(specification(key),output,repo,timeout=120)
            return dict(key=key,directory=output.name,passed=report['all_criteria_passed'],
                        seconds=time.monotonic()-clock,
                        sha256=a.digest((output/'acceptance.json').read_bytes()))
        if keys:
            with ThreadPoolExecutor(max_workers=workers) as pool:
                records.extend(pool.map(execute,keys))
            done = verify(folder,records,repo)
            if identity != snapshot(repo):
                raise ValueError('Inputs drifted')
            history = old['waves'][:] if tip else []
            history.append(dict(keys=keys, elapsed=time.monotonic()-start,
                                workers=workers, previous=tip))
            old = dict(identity=identity, attempts=records, parent=tip, waves=history)
            publish(state,old)
        known = {r['directory'] for r in records}
        return dict(head=head,tip=fingerprint(old),executed=keys,passed=sorted(done),
                    orphans=sorted(p.name for p in folder.iterdir() if p.is_dir() and p.name not in known),
                    next_checks=eligible(done,workers),failed_attempts=sum(not r['passed'] for r in records),
                    seconds=time.monotonic()-start, direct_work=None, certified=False,
                    route=route(['focused','persistence'] if set(keys)&{'time','material','water'}
                                else ['focused'] if keys else ['status']))


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('folder',type=Path)
    parser.add_argument('--head',required=True)
    parser.add_argument('--tip')
    parser.add_argument('--workers',type=int,default=2)
    args=parser.parse_args()
    print(json.dumps(run(args.folder,args.head,tip=args.tip,workers=args.workers)))
