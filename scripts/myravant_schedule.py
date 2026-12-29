"""Resume approved, local, read-only pytest jobs. One trusted queue per worktree."""
import argparse
from concurrent.futures import ThreadPoolExecutor, as_completed
from dataclasses import asdict
from graphlib import TopologicalSorter
import json
import os
from pathlib import Path
import re
import shutil
import tempfile
import time

import myravant_assist as a
import myravant_batch as batch
import myravant_checkpoint as cp
import myravant_journal as journal
import myravant_queue as q
from myravant_plan import route
from myravant_expect import require

JOB = {'key', 'target', 'nodes', 'needs', 'external_inputs', 'exclusive', 'impact', 'measured_ms'}
MAX_TRIES = 3
RETRYABLE = ('failed', 'interrupted', 'late')


def safe(value):
    return isinstance(value, str) and re.fullmatch(r'[a-z][a-z0-9_-]{0,39}', value)


def snapshot(plan, folder, repo):
    """Bind the entire tracked checkout plus ignored selection and declared parameter bytes."""
    source = a.dev.context(repo)
    require(set(plan) == {'version', 'head', 'base', 'authority', 'tasks'}
            and type(plan['version']) is int and plan['version'] == 1, 'Unsupported plan')
    require(not source['dirty'] and source['head'] == plan['head'], 'Clean pinned worktree required')
    require(isinstance(plan['authority'], str) and plan['authority'].strip()
            and re.fullmatch(r'[a-f0-9]{40}', plan['base']), 'Explicit authority reference and base required')
    a.dev.git(repo, 'merge-base', '--is-ancestor', plan['base'], plan['head'])
    tree = a.dev.git(repo, 'rev-parse', 'HEAD^{tree}').decode().strip()
    jobs = plan['tasks']
    require(isinstance(jobs, list) and 1 <= len(jobs) <= 32, 'Expected one to 32 test assignments')
    specs, tasks, inputs, nodes = {}, {}, {}, set()
    for job in jobs:
        require(isinstance(job, dict) and set(job) == JOB, 'Unknown job fields')
        key = job['key']
        require(safe(key) and key not in tasks, 'Duplicate or invalid job')
        for field in ('needs', 'exclusive'):
            values = job[field]
            require(isinstance(values, list) and all(safe(k) for k in values)
                    and sorted(set(values)) == values, 'Use canonical unique names')
        require(isinstance(job['nodes'], list) and 1 <= len(job['nodes']) <= 128
                and all(isinstance(n, str) and '::' in n and n.isprintable()
                        and len(n) <= 600 for n in job['nodes']), 'Exact nodes required')
        require(not nodes.intersection(job['nodes']), 'Duplicate work')
        nodes.update(job['nodes'])
        criterion = dict(id='check', description=key, kind='test', private_cache=True,
                         target=job['target'], expected_nodes=job['nodes'])
        spec = dict(version=1, task='Approved local check ' + key,
                    criteria=[criterion], external_inputs=job['external_inputs'])
        a.validate_spec(spec, repo)
        selection = a.selection_inputs(spec, repo)
        inputs[key] = batch.fingerprint(selection)
        reads = ('tree/' + tree, 'selection/' + inputs[key], 'plan/' + batch.fingerprint(plan))
        writes = ('proposal/' + key, *('exclusive/' + label for label in job['exclusive']))
        tasks[key] = q.Task(key, source['head'], plan['authority'], 'verification', reads, writes,
                            batch.fingerprint(spec), tuple(job['needs']), job['impact'], job['measured_ms'])
        specs[key] = spec
    order = tuple(TopologicalSorter({k: t.needs for k, t in tasks.items()}).static_order())
    require(set(order) == tasks.keys(), 'Undefined prerequisite')
    identity = dict(version=1, root=str(repo), folder=str(folder), tree=tree, source=source,
                    plan=batch.fingerprint(plan), scopes={k: t.scope() for k, t in tasks.items()},
                    inputs=inputs, runtime=journal.runtime(repo, os.environ),
                    environment=journal.environment(os.environ))
    require(source == a.dev.context(repo), 'Plan changed during review')
    return identity, tasks, specs


def artifacts(root):
    if not root.exists() and not root.is_symlink():
        return {}
    require(root.is_dir() and not root.is_symlink(), 'Invalid attempt directory')
    files = {}
    for p in sorted(root.rglob('*')):
        require(not p.is_symlink(), 'Aliased evidence')
        if p.is_dir():
            require(p.relative_to(root).parts[0] == 'check.pytest', 'Unexpected output')
        else:
            files[p.relative_to(root).as_posix()] = a.digest(journal.regular(p).read_bytes())
    return files


def lease_state(leases, task, generation, facts):
    """A late or replaced lease never supplies a usable completion."""
    with leases.transaction() as db:
        row = db.execute('SELECT generation,expires,payload FROM lease_v1 WHERE key=?', (task.key,)).fetchone()
        status, parents = q.context(task, **facts)
        require(status == task.kind and row and row[0] == generation
                and row[2] == a.encoded(dict(task=asdict(task), parents=parents)), 'Stale generation')
        return 'released' if row[1] == 0 else 'active' if row[1] > leases.clock() else 'expired'


def publish_record(path, state):
    journal.publish(path, state)
    return batch.fingerprint(state)


def finish(root, record, task, spec, facts, leases, repo, *, recovering=False):
    """Finish a single job, including the window after atomic report publication."""
    status = lease_state(leases, task, record['generation'], facts)
    report = root/'acceptance.json'
    proposal = root/'proposal.json'
    result = 'interrupted'
    if journal.present(report):
        doc = a.read_json(journal.regular(report))
        require(not a.resume(spec, report, repo)['evidence_stale'], 'Changed job inputs')
        require(batch.fingerprint(doc['execution_binding']) == record['binding'], 'Foreign attempt')
        if doc['all_criteria_passed'] is True:
            if status == 'expired':
                # Keep the report. A stale return may never unlock downstream work.
                result = 'late'
            else:
                proof = q.from_report(task, spec, report, repo=repo, **facts)
                receipt = dict(version=1, record=asdict(proof))
                if journal.present(proposal):
                    require(a.encoded(a.read_json(journal.regular(proposal))) == a.encoded(receipt),
                            'Conflicting proposal')
                else:
                    journal.publish(proposal, receipt)
                record['proposal'] = proof.fingerprint()
                result = 'passed'
        else:
            result = 'failed'
    elif recovering:
        require(status != 'active', 'Wait for the launched child and its lease to expire')
    if status == 'active':
        leases.release(task, record['generation'], task.writes, **facts)
    record.update(status=result, files=artifacts(root))


def validate(folder, state, reviewed, tasks, specs, repo):
    passed, entries, latest, counts, pending = {}, [], {}, {}, []
    attempts = state['attempts']
    generations = {}
    require(isinstance(attempts, list) and len(attempts) <= len(tasks)*MAX_TRIES, 'Invalid attempt list')
    for i, row in enumerate(attempts, 1):
        key = row['key']
        require(key in tasks and key not in passed and latest.get(key) != 'pending'
                and row['directory'] == f'run-{i:04d}', 'Unknown, duplicate or reordered work')
        counts[key] = counts.get(key, 0) + 1
        require(counts[key] <= MAX_TRIES, 'Attempt budget')
        require(type(row['generation']) is int and row['generation'] > generations.get(key, 0),
                'Stale generation')
        generations[key] = row['generation']
        root = folder/row['directory']
        latest[key] = row['status']
        if row['status'] == 'pending':
            pending.append(row)
            continue
        require(row['status'] in ('passed', 'failed', 'interrupted', 'late')
                and artifacts(root) == row['files'], 'Lost or corrupted evidence')
        if row['status'] == 'passed':
            require(a.read_json(root/'acceptance.json')['all_criteria_passed'] is True, 'Missing pass')
            raw = a.read_json(root/'proposal.json')
            require(batch.fingerprint(raw['record']) == row['proposal'], 'Mismatched proposal')
            passed[key] = row['proposal']
            entries.append((key, specs[key], root/'proposal.json'))
    known = {r['directory'] for r in attempts}
    require(not any(p.name not in known for p in folder.glob('run-*')), 'Unrecorded attempt')
    require(len(set(reviewed)) == len(reviewed) and set(reviewed) <= set(passed.values()),
            'Unknown or duplicate coordinator review')
    facts, denied = cp.recover(tuple(tasks.values()), set(state['identity']['scopes'].values()),
                               reviewed, entries, repo=repo)
    require(all(reason == 'ValueError: No current independent attestation' for reason in denied.values())
            and facts['verified'] == set(reviewed), 'Revalidate scope, proposal and parent evidence')
    return facts, passed, latest, counts, pending



def admission(folder, workers, reserve, memory):
    """Admission checks, not OS-level containment. Unknown free memory means serial work."""
    if min(shutil.disk_usage(p).free for p in (folder, tempfile.gettempdir())) < reserve:
        return 0, 'disk reserve'
    free = None
    try:
        limit = Path('/sys/fs/cgroup/memory.max')
        used = Path('/sys/fs/cgroup/memory.current')
        if limit.is_file() and limit.read_text().strip().isdigit():
            free = int(limit.read_text()) - int(used.read_text())
        elif hasattr(os, 'sysconf'):
            free = os.sysconf('SC_AVPHYS_PAGES') * os.sysconf('SC_PAGE_SIZE')
    except (ValueError, OSError):
        pass
    available = 1 if free is None else max(0, free // memory)
    cap = min(workers, available, os.cpu_count() or 1)
    return cap, 'insufficient memory' if not cap else None


def run(plan, directory, *, approve=None, tip=None, reviewed=(), retry=(), recover=False,
        workers=2, seconds=180, reserve=512*1024**2, memory=1024**3, repo=a.ROOT):
    """One dependency wave. Preview by default. Never trust approvals from a worker."""
    a.dev.require_assertions()
    start = time.monotonic()
    require(type(workers) is int and workers in (1, 2) and type(seconds) is int and 1 <= seconds <= 600
            and type(reserve) is int and reserve >= 512*1024**2 and type(memory) is int
            and memory >= 1024**3 and type(recover) is bool, 'Invalid resource budget')
    require(not (retry or recover) or approve, 'Execution approval required')
    require(not recover or not retry, 'Reconcile pending work before retry')
    repo = Path(repo).resolve()
    folder = a.outside(directory, repo)
    require(not Path(directory).is_symlink(), 'Use a dedicated directory')
    folder.mkdir(parents=True, mode=0o700, exist_ok=True)
    with journal.lock(folder, journal.present(folder/'.lock')) as fds:
        identity, tasks, specs = snapshot(plan, folder, repo)
        pin = batch.fingerprint(identity)
        require(approve is None or approve == pin, 'Changed approval scope')
        path = folder/'schedule.json'
        saved = journal.present(path)
        state = a.read_json(journal.regular(path)) if saved else dict(identity=identity, attempts=[])
        require(a.encoded(state['identity']) == a.encoded(identity), 'Changed source, plan or environment')
        previous = batch.fingerprint(state) if saved else None
        require((approve is None and tip is None) or previous == tip, 'Check independently retained tip')
        facts, passed, latest, counts, pending = validate(folder, state, reviewed, tasks, specs, repo)
        leases = q.Leases(folder) if approve else None

        def ready(retries=()):
            candidates = (t for key, t in tasks.items() if key not in latest or
                          key in retries and latest[key] in RETRYABLE and counts[key] < MAX_TRIES)
            return q.ready(candidates, **facts)

        def stable():
            require(snapshot(plan, folder, repo)[0] == identity, 'Assignment drift during execution')

        def commit():
            stable()
            publish_record(path, state)

        launched, recovered = [], []
        capacity, stop = admission(folder, workers, reserve, memory)
        if pending and approve:
            require(recover, 'Reconcile unfinished publication first')
            for record in pending:
                key = record['key']
                finish(folder/record['directory'], record, tasks[key], specs[key], facts, leases, repo,
                       recovering=True)
                commit()
                recovered.append(key)
        elif approve:
            require(not recover, 'Nothing pending')
            eligible = ready(retry)
            require(len(set(retry)) == len(retry)
                    and all(latest.get(k) in RETRYABLE for k in retry)
                    and set(retry) <= {t.key for t in eligible[:workers]}, 'Unqualified retry')
            wave = eligible[:capacity]
            prepared = []
            for task in wave:
                key = task.key
                binding = q.execution_binding(task, specs[key], repo=repo, **facts)
                prepared.append((task, binding))
            if time.monotonic() - start >= seconds:
                prepared, stop = [], 'time limit'
            if prepared:
                stable()
                for task, binding in prepared:
                    token = leases.claim(task, seconds + 120, **facts)
                    require(all(token > row['generation'] for row in state['attempts']
                                if row['key'] == task.key), 'Stale generation')
                    directory = f'run-{len(state["attempts"])+1:04d}'
                    state['attempts'].append(dict(key=task.key, generation=token, status='pending',
                        directory=directory, binding=batch.fingerprint(binding),
                        budget_s=seconds, previous=previous))
                publish_record(path, state)  # launch intent is durable before either child starts
                def execute(record, task, binding):
                    left = seconds - (time.monotonic()-start)
                    if left < 1:
                        return False
                    a.acceptance(specs[task.key], folder/record['directory'], repo, timeout=int(left),
                                 binding=binding, pass_fds=fds)
                    return True
                with ThreadPoolExecutor(max_workers=len(prepared)) as pool:
                    pairs = zip(state['attempts'][-len(prepared):], prepared, strict=True)
                    futures = {pool.submit(execute, row, task, b): (row, task)
                               for row, (task, b) in pairs}
                    errors = []
                    for future in as_completed(futures):
                        row, task = futures[future]
                        try:
                            if future.result():
                                launched.append(task.key)
                            else:
                                stop = 'time limit'
                            finish(folder/row['directory'], row, task, specs[task.key], facts, leases, repo)
                            commit()  # preserve each completion even if a sibling is interrupted
                        except Exception as exc:
                            errors.append(exc)
                    if errors:
                        raise errors[0]
        if approve:
            facts, passed, latest, counts, pending = validate(folder, state, reviewed, tasks, specs, repo)
        stable()
        candidates = [t.key for t in ready()] if not pending else []
        paths = [specs[key]['criteria'][0]['target'].split('::')[0] for key in launched]
        routes = route(['integration'] if any(tasks[k].needs for k in launched)
                       else ['focused'] if launched else ['status'], paths)
        return dict(head=identity['source']['head'], approval=pin, previous=previous,
                    tip=batch.fingerprint(state) if path.exists() else None, preview=not approve,
                    launched=sorted(launched), recovered=recovered, pending=[r['key'] for r in pending],
                    proposals=passed, reviewed=sorted(facts['verified']), latest=latest, ready=candidates,
                    waiting=[k for k,t in tasks.items() if k not in latest and q.state(t, **facts) ==
                             'blocked-dependency'], attempts=len(state['attempts']),
                    retryable=sorted(k for k,v in latest.items() if v in RETRYABLE
                                     and counts[k] < MAX_TRIES), admitted=capacity, stop=stop,
                    routing=routes, seconds=time.monotonic()-start, human=None, external_spend=None,
                    authorized_writes='private evidence only', certified=False)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('plan', type=Path)
    parser.add_argument('directory', type=Path)
    parser.add_argument('--approve')
    parser.add_argument('--tip')
    parser.add_argument('--reviewed', action='append', default=[])
    parser.add_argument('--retry', action='append', default=[])
    parser.add_argument('--recover', action='store_true')
    parser.add_argument('--workers', type=int, default=2)
    parser.add_argument('--seconds', type=int, default=180)
    args = vars(parser.parse_args())
    args['plan'] = a.read_json(args['plan'])
    print(json.dumps(run(**args), sort_keys=True))
