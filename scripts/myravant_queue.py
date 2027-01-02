"""Offline advisory queue. No model clients, credentials, network or process execution."""
from contextlib import contextmanager
from dataclasses import asdict, dataclass
import json
import math
import re
import sqlite3
import time

import myravant_assist as assist


@dataclass(frozen=True)
class Task:
    key: str
    revision: str
    authority: str
    kind: str
    reads: tuple[str, ...]
    writes: tuple[str, ...]
    criteria: str
    needs: tuple[str, ...] = ()
    impact: int = 0
    measured_ms: int = 0

    def __post_init__(self):
        if not re.fullmatch('[a-f0-9]{64}', self.criteria):
            raise ValueError('Missing acceptance criteria digest')
        if self.kind not in {'deterministic', 'generation', 'delegation', 'reasoning',
                             'verification', 'review', 'integration'}:
            raise ValueError('Unknown kind')
        if not re.fullmatch('[a-f0-9]{40}', self.revision) or not self.authority.strip():
            raise ValueError('Missing revision or authority')
        if not self.key.strip() or not self.reads and not self.writes:
            raise ValueError('Explicit scope required')
        for field in (self.reads, self.writes, self.needs):
            if type(field) is not tuple or any(not isinstance(s, str) or not s.strip() for s in field):
                raise ValueError('Invalid resource identifier')
        if any(type(n) is not int or n < 0 for n in (self.impact, self.measured_ms)):
            raise ValueError('Invalid priority')

        if len(set(self.needs)) != len(self.needs):
            raise ValueError('Duplicate prerequisite')
        object.__setattr__(self, 'needs', tuple(sorted(self.needs)))

    def scope(self):
        return assist.digest(assist.encoded(['task-v2', asdict(self)]))

    def conflicts(self, other):
        if 'integration' in (self.kind, other.kind):
            return True
        return bool(set(self.writes).intersection(other.reads + other.writes)
                    or set(other.writes).intersection(self.reads))


@dataclass(frozen=True)
class Acceptance:
    key: str
    revision: str
    scope: str
    criteria: str
    evidence: str
    parents: tuple
    passed: bool
    version: int = 2

    def fingerprint(self):
        return assist.digest(assist.encoded(asdict(self)))


def unique(items, expected):
    result = {}
    for item in items:
        if type(item) is not expected:
            raise ValueError('Invalid record or legacy tuple. Reverify original evidence')
        if item.key in result:
            raise ValueError('Duplicate or conflicting record')
        result[item.key] = item
    return result


def resolve(current, approved, accepted, resources, definitions, verified):
    """Coordinator inputs only. No digest is trusted without independent verification."""
    from graphlib import TopologicalSorter, CycleError
    tasks = unique(definitions, Task)
    records = unique(accepted, Acceptance)
    approved, verified = frozenset(approved), frozenset(verified)
    graph = TopologicalSorter({k: tasks[k].needs for k in sorted(tasks)})
    completed, contexts = {}, {}
    try:
        order = tuple(graph.static_order())
    except CycleError as exc:
        raise ValueError('Cyclic prerequisites') from exc
    for key in order:
        task = tasks.get(key)
        if task is None:
            continue
        parents = tuple((k, completed[k]) for k in task.needs if k in completed)
        record = records.get(key)
        status = task.kind
        if task.revision != current or task.scope() not in approved:
            status = 'blocked-authority'
        elif len(parents) != len(task.needs):
            status = 'blocked-dependency'
        elif (record and record.passed is True and type(record.version) is int
              and type(record.evidence) is str and re.fullmatch('[a-f0-9]{64}', record.evidence)
              and record == Acceptance(key, current, task.scope(), task.criteria,
                                      record.evidence, parents, True)
              and record.fingerprint() in verified):
            completed[key] = record.fingerprint()
            status = 'accepted'
        elif resources is not True or task.kind == 'delegation':
            status = 'blocked-resources'
        contexts[key] = (task, status, parents)
    return contexts


def context(task, **facts):
    row = resolve(**facts).get(task.key)
    if not row or row[0] != task:
        return 'blocked-authority', ()
    return row[1:]


def state(task, **facts):
    return context(task, **facts)[0]


def execution_binding(task, spec, *, repo=assist.ROOT, **facts):
    """Issue before launch. A new scope or parent requires a new execution."""
    import os
    from pathlib import Path
    import myravant_journal as journal
    status, parents = context(task, **facts)
    repo = Path(repo).resolve()
    source = assist.dev.context(repo)
    if (status != task.kind or task.criteria != assist.digest(assist.encoded(spec))
            or source['dirty'] or source['head'] != task.revision):
        raise ValueError('Unavailable or stale execution scope')
    assist.validate_spec(spec, repo)
    return dict(version=1, key=task.key, scope=task.scope(), parents=parents,
                selection_inputs=assist.selection_inputs(spec, repo),
                criteria=task.criteria, source=source, root=str(repo),
                environment=journal.environment(os.environ), runtime=journal.runtime(repo, os.environ))


def from_report(task, spec, path, *, repo=assist.ROOT, **facts):
    """Validate a retained feedback report before independent coordinator attestation."""
    status, parents = context(task, **facts)
    if status != task.kind or task.criteria != assist.digest(assist.encoded(spec)):
        raise ValueError('Unapproved or unavailable criteria')
    assist.outside(path, repo)
    raw = path.read_bytes()
    report = assist.dev.strict_json(raw)
    expected = execution_binding(task, spec, repo=repo, **facts)
    if (assist.encoded(report.get('execution_binding')) != assist.encoded(expected)
            or assist.encoded(report['source']) != assist.encoded(expected['source'])):
        raise ValueError('Missing or changed pre-execution binding')
    result = assist.resume(spec, path, repo)
    if (path.is_symlink() or raw != path.read_bytes() or result['evidence_stale']
            or result['source']['head'] != task.revision or result['source']['dirty']
            or report['source'] != report['source_after'] or not result['criteria']
            or report['all_criteria_passed'] is not True
            or any(r['status'] != 'passed' for r in result['criteria'])):
        raise ValueError('Unverified report')
    return Acceptance(task.key, task.revision, task.scope(), task.criteria,
                      assist.digest(raw), parents, True)


def ready(tasks, **facts):
    candidates = unique(tasks, Task)
    snapshot = resolve(**facts)
    selected = []
    for task in sorted(candidates.values(), key=lambda t: (-t.impact, -t.measured_ms, t.key)):
        row = snapshot.get(task.key)
        if row and row[:2] == (task, task.kind) and not any(task.conflicts(x) for x in selected):
            selected.append(task)
    return selected


class Leases:
    """One local database per queue. No background renewal or acceptance."""
    def __init__(self, directory, clock=time.time):
        folder = assist.outside(directory, assist.ROOT)
        folder.mkdir(parents=True, exist_ok=True, mode=0o700)
        self.path = folder / 'mdial-leases.sqlite3'
        if self.path.is_symlink():
            raise ValueError('Unsafe lease database')
        self.clock = clock
        with self.transaction() as db:
            db.execute('CREATE TABLE IF NOT EXISTS lease_v1 '
                       '(key TEXT PRIMARY KEY, generation INTEGER, expires REAL, payload TEXT)')

    @contextmanager
    def transaction(self):
        db = sqlite3.connect(self.path, timeout=2)
        try:
            with db:
                db.execute('BEGIN IMMEDIATE')
                yield db
        finally:
            db.close()

    def claim(self, task, ttl, **facts):
        if type(ttl) is not int or not 1 <= ttl <= 3600:
            raise ValueError('TTL must be 1..3600 seconds')
        with self.transaction() as db:
            now = self.clock()
            status, parents = context(task, **facts)
            if status != task.kind:
                raise ValueError('Task unavailable')
            for key, payload in db.execute('SELECT key,payload FROM lease_v1 WHERE expires>?', (now,)):
                record = json.loads(payload)
                if 'task' not in record:
                    raise ValueError('Drain legacy leases before migration')
                row = record['task']
                for name in ('reads', 'writes', 'needs'):
                    row[name] = tuple(row[name])
                if key == task.key or task.conflicts(Task(**row)):
                    raise ValueError('Active conflict')
            db.execute('INSERT INTO lease_v1 VALUES (?,1,?,?) ON CONFLICT(key) DO UPDATE SET '
                       'generation=generation+1, expires=excluded.expires, payload=excluded.payload',
                       (task.key, now + ttl, assist.encoded(dict(task=asdict(task), parents=parents))))
            return db.execute('SELECT generation FROM lease_v1 WHERE key=?', (task.key,)).fetchone()[0]

    def release(self, task, generation, changed, **facts):
        if not set(changed).issubset(task.writes) or type(generation) is not int:
            raise ValueError('Invalid return scope')
        with self.transaction() as db:
            status, parents = context(task, **facts)
            if status != task.kind:
                raise ValueError('Revalidate authority')
            changed = db.execute('UPDATE lease_v1 SET expires=0 WHERE key=? AND generation=? '
                                 'AND expires>? AND payload=?',
                                 (task.key, generation, self.clock(), assist.encoded(dict(task=asdict(task), parents=parents))))
            if changed.rowcount != 1:
                raise ValueError('Expired or stale lease')
        return 'review-required'


class FakeBudget:
    """Exercise stops using synthetic local outcomes only. Never dispatch."""
    limits = {'deterministic-only': 0, 'economy': 1, 'approved-external': 0,
              'complex-implementation': 2, 'certification': 0}

    def __init__(self, profile='deterministic-only'):
        self.remaining = self.limits[profile]
        self.failed = 0

    def simulate(self, route, cents, successful):
        if (route != 'local-fake' or type(cents) is not int or cents != 0
                or type(successful) is not bool or self.remaining <= 0 or self.failed):
            raise ValueError('Disabled, unpriced, exhausted or open circuit')
        self.remaining -= 1
        self.failed += int(not successful)
        return 'simulated'


PILOT = ('discovery', 'resumption', 'test writing', 'integration', 'debugging',
         'persistence', 'ambiguity', 'original design')
MIX = dict(discovery=4, implementation=6, integration=6, generation=4, testing=4,
           diagnosis=4, persistence=4, authority=3, public=3, architecture=2)


def design(expanded=False):
    labels = [k for k, n in MIX.items() for _ in range(n)] if expanded else PILOT
    return [dict(case=i + 1, category=k, order='BA' if i % 2 else 'AB',
                 cache='warm' if (i // 2) % 2 else 'cold', accepted=None)
            for i, k in enumerate(labels)]


def compare(pairs, build=0, maintenance=0):
    """Paired aggregate. Workload must include retries, failures and coordination."""
    if not pairs:
        raise ValueError('Empty comparison')
    def number(n):
        return type(n) in (int, float) and math.isfinite(n) and n >= 0
    if not all(number(x) for x in (build, maintenance)):
        raise ValueError('Invalid overhead')
    counts, elapsed, workloads = [0, 0], [0, 0], [0, 0]
    changes = []
    seen = set()
    equal = True
    for a, b in pairs:
        key = (a['case'], a['start'], a['criterion'], a['cache'])
        if (not all(key) or key in seen or any(a[k] != b[k] for k in
                ('case', 'start', 'criterion', 'cache', 'unit'))):
            raise ValueError('Repeated or unpaired case')
        seen.add(key)
        if not a['unit'] or a['unit'] != pairs[0][0]['unit']:
            raise ValueError('Mixed workload units')
        for i, row in enumerate((a, b)):
            if type(row['accepted']) is not bool or not number(row['seconds']) or not row['seconds']:
                raise ValueError('Missing acceptance or elapsed time')
            counts[i] += row['accepted']
            elapsed[i] += row['seconds']
            if row['work'] is None:
                workloads[i] = None
            elif not number(row['work']):
                raise ValueError('Invalid work')
            elif workloads[i] is not None:
                workloads[i] += row['work']
        equal &= a['accepted'] == b['accepted']
        changes.append(b['seconds'] - a['seconds'])
    throughput = counts[1] * elapsed[0] / (counts[0] * elapsed[1]) if counts[0] else None
    reduction = capacity = payback = None
    if equal and counts[0] and workloads[0] and workloads[1] is not None:
        saving = (workloads[0] - workloads[1]) / len(pairs) - maintenance
        cost = workloads[1] + build + maintenance * len(pairs)
        reduction = 1 - cost / workloads[0]
        capacity = workloads[0] / cost if cost else None
        payback = math.ceil(build / saving) if saving > 0 else None
    costs = [None if not n or w is None else w / n for w, n in zip(workloads, counts)]
    if costs[1] is not None:
        costs[1] += (build + maintenance * len(pairs)) / counts[1]
    import statistics
    return dict(work_per_accepted=costs, unit=pairs[0][0]['unit'],
                median_delta_seconds=statistics.median(changes),
                dispersion_seconds=statistics.pstdev(changes), accepted=counts, completion=[n / len(pairs) for n in counts],
                elapsed=elapsed, throughput=throughput, equivalent=equal,
                targets={n: None if throughput is None or not equal else throughput >= n
                         for n in (3, 4, 5)}, reduction=reduction, capacity=capacity,
                break_even_uses=payback, worst_delta_seconds=max(changes))
