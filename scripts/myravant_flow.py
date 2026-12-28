"""Local, explicit execution of the six reviewed portable verification assignments."""
import argparse
from contextlib import contextmanager
import importlib.util
import json
import os
from pathlib import Path
import re
import sys
import shutil
import tempfile
import time

import myravant_assist as a
import myravant_journal as j
import myravant_queue as q
import myravant_task as compiler

SPEC = 'docs/development/feedback_acceptance.json'
SPEC_HASH = '3a68f46e671d702558882544685dac2ee61c11386d70867f810fa44b4cb848d9'
SUBJECTS = {
    'tooling': ('scripts/myravant_assist.py', 'acceptance'),
    'existing-portability': ('scripts/myravant_dev.py', 'verify'),
    'water-example': ('src/astra_runtime/myravant_water_application.py', 'WaterApplication'),
    'material-example': ('src/astra_runtime/myravant_material_application.py', 'MaterialApplication'),
    'time-example': ('src/astra_runtime/myravant_timed_application.py', 'TimedApplication'),
    'interface-example': ('src/astra_runtime/myravant_terminal.py', 'parse_terminal_command'),
}


def fingerprint(value):
    return a.digest(a.encoded(value))


def position(repo, base):
    source = a.dev.context(repo)
    if source['dirty']:
        raise ValueError('Clean and pin the checkout before starting')
    raw = a.source(repo, SPEC).read_bytes().replace(b'\r\n', b'\n')
    if a.digest(raw) != SPEC_HASH:
        raise ValueError('Review changed acceptance criteria before execution')
    spec = json.loads(raw)
    a.validate_spec(spec, repo)
    base_sha, changes = a.changed_paths(repo, base)
    identity = dict(version=1, source=source, base=base_sha, spec=SPEC_HASH,
                    environment=j.environment(os.environ), runtime=j.runtime(repo, os.environ),
                    root=str(repo))
    return spec, identity, changes


def artifact_key(folder, path):
    """Keep receipt keys compatible with the fixed context inventory on both platforms."""
    return path.relative_to(folder).as_posix()


def verify_entry(entry, folder, identity, criterion, repo):
    # Never execute an argv supplied by a checkpoint.
    check = folder/'check'/'acceptance.json'
    single = dict(a.read_json(repo/SPEC), criteria=[criterion])
    report = a.resume(single, check, repo)
    saved = a.read_json(check)
    row = report['criteria'][0]
    if (report['evidence_stale'] or saved['source'] != identity['source']
            or saved['source_after'] != saved['source'] or row['status'] != 'passed'
            or row.get('error') is not None or row['log'] != criterion['id']+'.log'
            or saved.get('all_criteria_passed') is not True or not row.get('pytest')):
        raise ValueError('Missing positive pytest evidence')
    files = {artifact_key(folder, p): a.digest(j.regular(p).read_bytes())
             for p in folder.rglob('*') if p.is_file()}
    required = {'context/' + name for name in ('task.json', 'symbols.json', 'definition.py.txt',
                                              'packet.json', 'navigation.json')}
    if not required.issubset(files):
        raise ValueError('Incomplete context in receipt')
    value = dict(key=criterion['id'], files=files, input=fingerprint(identity))
    if entry is not None and entry != value:
        raise ValueError('Stored evidence or context changed')
    return value


def read_record(path):
    def unique(items):
        data = dict(items)
        if len(data) != len(items):
            raise ValueError('duplicate receipt or identity field')
        return data
    return json.loads(j.regular(path).read_bytes(), object_pairs_hook=unique)


def recover(directory, identity, spec, repo):
    tip = fingerprint(identity)
    completed = []
    for i, criterion in enumerate(spec['criteria']):
        path = directory/f'{i:02d}.json'
        if not j.present(path):
            break
        record = read_record(path)
        if (not isinstance(record, dict) or set(record) != {'previous', 'key', 'attempt', 'result'}
                or not isinstance(record['result'], dict)
                or not isinstance(record['attempt'], str)):
            raise ValueError('Invalid receipt structure')
        if (record['previous'] != tip or record['key'] != criterion['id']
                or not re.fullmatch(r'job-[a-zA-Z0-9_-]+', record['attempt'])):
            raise ValueError('Wrong run, task or prerequisite')
        folder = directory/record['attempt']
        if folder.is_symlink() or not folder.is_dir() or any(p.is_symlink() for p in folder.rglob('*')):
            raise ValueError('Unsafe attempt directory')
        verify_entry(record['result'], folder, identity, criterion, repo)
        tip = fingerprint(record)
        completed.append(criterion['id'])
    if len(list(directory.glob('[0-9][0-9].json'))) != len(completed) or len(completed) > len(SUBJECTS):
        raise ValueError('Missing receipt')
    return completed, tip


class CheckedImports:
    """Compile fresh source in memory for one invocation. Never import an existing cache."""
    def __init__(self, paths):
        import py_compile
        a.dev.require_assertions()
        self.entries = {}
        total = 0
        with tempfile.TemporaryDirectory() as temp:
            file = Path(temp)/'one.pyc'
            for path in sorted(paths):
                if path.is_symlink() or path.resolve() != path or not path.is_file():
                    continue
                name = Path(importlib.util.cache_from_source(str(path))).name
                local = Path(*path.parent.parts[1:])/name
                if local in self.entries or not path.is_absolute() or '..' in local.parts:
                    raise ValueError('Ambiguous cache path')
                py_compile.compile(str(path), str(file), doraise=True,
                                   invalidation_mode=py_compile.PycInvalidationMode.CHECKED_HASH)
                data = file.read_bytes()
                if (int.from_bytes(data[4:8], 'little') != 3 or
                        data[8:16] != importlib.util.source_hash(path.read_bytes())):
                    raise ValueError('Changed compilation input')
                total += len(data)
                if total > 32*1024**2 or len(self.entries) >= 768:
                    raise ValueError('Use ordinary execution for this installation')
                self.entries[local] = data
        self.summary = dict(files=len(self.entries), bytes=total,
                            digest=fingerprint({str(k):a.digest(v) for k,v in self.entries.items()}))

    @classmethod
    def prepare(cls, repo):
        import sysconfig
        import pytest  # include the installed pytest dependencies, without collecting tests
        if sys.implementation.name != 'cpython' or sys.pycache_prefix is not None:
            raise ValueError('Use the ordinary runner without a preconfigured cache prefix')
        roots = [Path(sysconfig.get_path(k)).resolve() for k in ('stdlib','purelib')]
        paths = set((repo/'src/astra_runtime').rglob('*.py'))
        for module in tuple(sys.modules.values()):
            name = getattr(module, '__file__', None)
            if isinstance(name, str) and name.endswith('.py'):
                path = Path(name).absolute()
                if any(path.is_relative_to(root) for root in roots) and not path.is_relative_to(repo):
                    paths.add(path)
        return cls(paths)

    @contextmanager
    def stage(self, prefix):
        prefix.mkdir(mode=0o700)
        try:
            for name, data in self.entries.items():
                path = prefix/name
                path.parent.mkdir(parents=True, exist_ok=True)
                with path.open('xb') as handle:
                    handle.write(data)
            yield
        finally:
            shutil.rmtree(prefix)


def run(directory, base, head=None, limit=1, seconds=180, reserve=0, repo=a.ROOT,
        expected_tip=None, *, grouped=True, checked_imports=False):
    if head is not None:
        a.dev.require_assertions()
    repo = Path(repo).resolve()
    folder = a.outside(directory, repo)
    if (not all(type(v) is int for v in (limit, seconds, reserve))
            or not (1 <= limit <= 6 and 1 <= seconds <= 600 and reserve >= 0)
            or type(grouped) is not bool or type(checked_imports) is not bool):
        raise ValueError('Invalid command, time or disk budget')
    deadline = time.monotonic() + seconds
    spec, identity, changes = position(repo, base)
    sha = identity['source']['head']
    if head is not None and head != sha:
        raise ValueError('Changed assignment revision')
    folder.mkdir(parents=True, exist_ok=True)
    with j.lock(folder, j.present(folder/'.lock')) as fds:
        marker = folder/'identity.json'
        if j.present(marker):
            if read_record(marker) != identity:
                raise ValueError('Stale source, base or environment')
        elif any(folder.glob('[0-9][0-9].json')):
            raise ValueError('Missing identity for stored receipts')
        elif head:
            j.publish(marker, identity)
        done, tip = recover(folder, identity, spec, repo)
        if expected_tip is not None and tip != expected_tip:
            raise ValueError('Checkpoint does not match saved tip')
        initial = len(done)
        status = 'preview'
        prepared = {}
        imports = None
        while head and len(done)-initial < limit:
            row = spec['criteria'][len(done)]
            key = row['id']
            if key not in SUBJECTS:
                status = 'external-observation'
                break
            if any(shutil.disk_usage(p).free < reserve for p in (folder, tempfile.gettempdir())):
                status = 'insufficient-space'
                break
            if deadline <= time.monotonic():
                status = 'time-limit'
                break
            path, symbol = SUBJECTS[key]
            task = q.Task(key, sha, spec['authorization_reference'], 'verification',
                          (SPEC, path, row['target'], tip), ('local-verification',), fingerprint(row))
            facts = dict(current=head, approved={task.scope()}, definitions=(task,),
                         resources=True, accepted=(), verified=set())
            leases = q.Leases(folder)
            token = leases.claim(task, seconds+60, **facts)
            try:
                attempt = Path(tempfile.mkdtemp(prefix='job-', dir=folder))
                if grouped and limit > 1 and not prepared:
                    requests = []
                    for c in spec['criteria'][initial:initial+limit]:
                        if c['id'] not in SUBJECTS:
                            break
                        subject, name = SUBJECTS[c['id']]
                        requests.append(dict(criterion=c['id'], path=subject, symbol=name))
                    views = compiler.compile_many(SPEC, requests, base, cache=folder/'facts', repo=repo)
                    prepared = {r['criterion']: v for r, v in zip(requests, views, strict=True)}
                if prepared:
                    if (prepared[key][0]['head'] != sha or prepared[key][0]['base'] != identity['base']
                            or a.dev.context(repo) != identity['source']):
                        raise ValueError('Stale prepared context')
                    compiler.write_view(attempt/'context', prepared[key], repo)
                else:
                    compiler.write(attempt/'context', SPEC, path, symbol, base,
                                   cache=folder/'facts', repo=repo, criterion=key)
                if checked_imports and imports is None:
                    imports = CheckedImports.prepare(repo)
                remaining = int(deadline-time.monotonic())
                if remaining < 1:
                    status = 'time-limit'
                    break
                result = a.acceptance(dict(spec, criteria=[row]), attempt/'check', repo, remaining,
                                      pass_fds=fds, imports=imports)
                if not result['all_criteria_passed']:
                    status = 'failed'
                    break
                entry = verify_entry(None, attempt, identity, row, repo)
                if position(repo, base)[1] != identity:
                    raise ValueError('Source drift')
            finally:
                leases.release(task, token, (), **facts)
            record = dict(previous=tip, key=key, attempt=attempt.name, result=entry)
            j.publish(folder/f'{len(done):02d}.json', record)
            done.append(key)
            tip = fingerprint(record)
            status = 'paused'
        next_row = spec['criteria'][len(done)]
        if next_row['kind'] == 'manual':
            status = 'external-observation'
        return dict(head=sha, base=identity['base'], changed_files=len(changes),
                    scope='portable verification only', completed=done, executed=len(done)-initial,
                    status=status, next=next_row, tip=tip, certified=False, accepted=False,
                    limits=['Local only. Recheck live authority and externally reviewed acceptance.'])


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('directory', type=Path)
    parser.add_argument('--base', required=True)
    parser.add_argument('--run-at', help='Explicitly run at this full clean commit SHA')
    parser.add_argument('--expected-tip', help='Compare the last independently saved receipt tip')
    parser.add_argument('--limit', type=int, default=1)
    parser.add_argument('--seconds', type=int, default=180)
    parser.add_argument('--reserve-bytes', type=int, default=0)
    parser.add_argument('--checked-imports', action='store_true',
                        help='Compile source once per invocation for repeated isolated pytest launches')
    args = parser.parse_args()
    outcome = run(args.directory, args.base, args.run_at, args.limit, args.seconds, args.reserve_bytes,
                  expected_tip=args.expected_tip, checked_imports=args.checked_imports)
    print(json.dumps(outcome, indent=2))
    raise SystemExit({'failed': 1, 'time-limit': 3, 'insufficient-space': 3}.get(outcome['status'], 0))
