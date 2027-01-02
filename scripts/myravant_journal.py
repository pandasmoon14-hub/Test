"""Append retained receipts by atomically replacing a checksummed journal snapshot."""
from contextlib import contextmanager
import hashlib
from importlib.machinery import PathFinder
import importlib.metadata
import importlib.util
import json
import os
from pathlib import Path
import re
import shutil
import sys
import tempfile
import time

import myravant_dev as dev


def encode(data):
    return (json.dumps(data, sort_keys=True, allow_nan=False, indent=2) + '\n').encode()


def digest(raw):
    return hashlib.sha256(raw).hexdigest()


def sync_dir(folder):
    if os.name == 'posix':
        fd = os.open(folder, os.O_RDONLY)
        try:
            os.fsync(fd)
        finally:
            os.close(fd)


def publish(path, value):
    with tempfile.NamedTemporaryFile(dir=path.parent, delete=False, prefix='.writing-') as stream:
        stream.write(encode(value))
        stream.flush()
        os.fsync(stream.fileno())
    os.replace(stream.name, path)
    sync_dir(path.parent)


def regular(path):
    if path.is_symlink() or not path.is_file() or path.stat().st_nlink != 1:
        raise ValueError('Unsafe or missing evidence: ' + path.name)
    return path


@contextmanager
def lock(folder, resume):
    path = folder / '.lock'
    if resume:
        regular(path)
    elif any(folder.iterdir()):
        raise ValueError('Start with an empty directory')
    with path.open('r+b' if resume else 'x+b') as stream:
        if os.name == 'posix':
            import fcntl
            fcntl.flock(stream, fcntl.LOCK_EX | fcntl.LOCK_NB)
            # An orphaned report process keeps the same lock until it exits.
            yield (stream.fileno(),)
        else:
            import msvcrt
            msvcrt.locking(stream.fileno(), msvcrt.LK_NBLCK, 1)
            yield ()


def environment(env):
    packages = sorted((d.name, d.version) for d in importlib.metadata.distributions())
    keys = {'PATH', 'TZ', 'LANG', 'HOME', 'VIRTUAL_ENV', 'TMP', 'TEMP', 'TMPDIR'}
    options = {k: v for k, v in env.items()
               if k in keys or k.startswith(('LC_', 'PYTHON', 'PYTEST_', 'MYRAVANT_'))}
    modules = {}
    for name in ('astra_runtime', 'fitz', 'pymupdf', 'onnxruntime'):
        # Reports start fresh interpreters. Optional modules injected into
        # the parent test process do not describe the child search path.
        spec = PathFinder.find_spec(name)
        modules[name] = spec.origin if spec else None
    return dict(packages=digest(encode(packages)), options=digest(encode(options)),
                modules=modules, executable=digest(Path(sys.executable).read_bytes()))


def runtime(repo, env):
    tracked = repo/'src/astra_runtime'
    if not tracked.is_dir():
        return None
    spec = importlib.util.find_spec('astra_runtime')
    launcher = shutil.which('myravant-play', path=env['PATH'])
    if not spec or not spec.origin or not launcher:
        raise ValueError('Install the current runtime and its launcher first')
    installed = Path(spec.origin).parent

    def files(root):
        return {p.relative_to(root).as_posix(): digest(p.read_bytes()) for p in root.rglob('*.py')}

    expected = files(tracked)
    if not expected or files(installed) != expected:
        raise ValueError('Installed runtime differs from checkout')
    return dict(code=digest(encode(expected)), launcher=launcher,
                launcher_hash=digest(Path(launcher).read_bytes()))


def identify(repo, folder, env):
    source = dev.context(repo)
    if source['dirty']:
        raise ValueError('Journal requires a clean checkout')
    jobs = dev.retained_commands(repo)
    names = [name.casefold() for _, name in jobs]
    if len(set(names)) != len(names) or {'journal.json', 'verification.json'} & set(names):
        raise ValueError('Conflicting retained output')
    return dict(version=1, source=source, root=str(repo), output=str(folder),
                tree=dev.git(repo, 'rev-parse', 'HEAD^{tree}').decode().strip(),
                environment=environment(env), runtime=runtime(repo, env),
                jobs=[list(job) for job in jobs],
                runner=[digest(Path(p).read_bytes()) for p in (__file__, dev.__file__)])


def command(identity, i):
    folder = Path(identity['output'])
    script, name = identity['jobs'][i]
    return ([sys.executable, script, '--output', str(folder/name)],
            folder/f'{i:02d}-{Path(script).stem}.log', folder/name)


def receipt(identity, i, step, previous):
    argv, log, output = command(identity, i)
    if (step.get('argv') != argv or step.get('log') != str(log)
            or type(step.get('exit_code')) is not int or step['exit_code'] != 0
            or step['launch_error'] is not None or step.get('output_present') is not True):
        raise ValueError('Unexpected retained command or failure')
    hashes = {}
    for path in (log, output):
        with regular(path).open('rb') as stream:
            raw = stream.read()
            if os.name == 'posix':
                os.fsync(stream.fileno())
        hashes[path.name] = digest(raw)
    data = dev.strict_json(raw)
    if not isinstance(data, dict) or not data:
        raise ValueError('Invalid retained report')
    for key in ('source_sha', 'repository_sha', 'source'):
        if key == 'source' and not re.fullmatch('[0-9a-f]{40}', str(data.get(key))):
            continue
        if key in data and data[key] != identity['source']['head']:
            raise ValueError('Wrong report revision')
    payload = dict(index=i, previous=previous, step=step, hashes=hashes)
    return dict(payload, digest=digest(encode(payload)))


def save(path, state):
    publish(path, snapshot(state))


def snapshot(state):
    return dict(state=state, checksum=digest(encode(state)))


def failed_files(folder, state):
    """Verify the archived attempt names and bytes, including after relocation."""
    hashes = {}
    for failure in state['failures']:
        index, archive = failure.get('index'), failure.get('attempt')
        if (type(index) is not int or not 0 <= index < len(state['identity']['jobs'])
                or not isinstance(archive, str) or not re.fullmatch(f'attempt-{index:02d}-[a-zA-Z0-9_-]+', archive)):
            raise ValueError('Unbound failure history')
        directory = folder/archive
        if directory.is_symlink() or not directory.is_dir():
            raise ValueError('Missing failure archive')
        script, output = state['identity']['jobs'][index]
        log = f'{index:02d}-{Path(script).stem}.log'
        expected = {log} | ({output} if failure['output_present'] else set())
        if (set(failure['hashes']) != expected
                or failure['log'].replace(chr(92), '/').rsplit('/',2)[-2:] != [archive,log]):
            raise ValueError('Inconsistent failure archive')
        for name in expected:
            if not re.fullmatch(r'[a-zA-Z0-9_.-]+', name) or name in ('.', '..'):
                raise ValueError('Invalid failure artifact')
            key = archive + '/' + name
            actual = digest(regular(directory/name).read_bytes())
            if actual != failure['hashes'][name] or key in hashes:
                raise ValueError('Missing or changed failed attempt')
            hashes[key] = actual
    return hashes


def archive_failure(folder, index, step, log, output):
    # Remain pending through the moves. A crash leaves an uncommitted attempt,
    # never a new successful receipt or a reference to the next attempt's log.
    archive = Path(tempfile.mkdtemp(dir=folder, prefix=f'attempt-{index:02d}-'))
    hashes = {}
    for path in [log] + ([output] if step['output_present'] else []):
        target = regular(path).rename(archive/path.name)
        with target.open('rb') as stream:
            hashes[path.name] = digest(stream.read())
            if os.name == 'posix':
                os.fsync(stream.fileno())
    sync_dir(archive)
    sync_dir(folder)
    return dict(step, index=index, attempt=archive.name, log=str(archive/log.name), hashes=hashes)


def validate(path, identity):
    raw = regular(path).read_bytes()
    wrapper = dev.strict_json(raw)
    state = wrapper['state']
    if raw != encode(snapshot(state)):
        raise ValueError('Noncanonical or altered journal')
    failed_files(path.parent, state)
    if wrapper['checksum'] != digest(encode(state)) or state['identity'] != identity:
        raise ValueError('Changed journal, source or environment')
    previous = digest(encode(identity))
    receipts = state['receipts']
    if len(receipts) > len(identity['jobs']):
        raise ValueError('Unexpected receipt count')
    for i, item in enumerate(receipts):
        if item != receipt(identity, i, item['step'], previous):
            raise ValueError('Changed receipt or evidence')
        previous = item['digest']
    if state['pending'] is not None and state['pending'] != len(receipts):
        raise ValueError('Invalid attempted command')
    return state, previous


def assemble(state, tip):
    identity = state['identity']
    source = identity['source']
    if state['pending'] is not None or len(state['receipts']) != len(identity['jobs']):
        raise ValueError('Incomplete evidence')
    return dict(kind='local_verification', report_version=dev.REPORT_VERSION,
                source=source, source_after=source, source_unchanged=True,
                profile='retained', steps=[r['step'] for r in state['receipts']],
                planned_steps=len(identity['jobs']), all_commands_passed=True,
                certified=False, journal_tip=tip, journal_sha256=digest(encode(snapshot(state))),
                limits=['Local command evidence only. Review, CI and acceptance remain separate.'])


def present(path):
    return path.is_symlink() or path.exists()


def run(repo, output, resume=False, stop_after=None, *, seconds=None, reserve=None):
    dev.require_assertions()
    if any(n is not None and (type(n) is not int or n < 1)
           for n in (seconds, reserve, stop_after)):
        raise ValueError('Positive integer limits required')
    deadline = None if seconds is None else time.monotonic() + seconds
    repo, folder = Path(repo).resolve(), Path(output).resolve()
    if folder.is_relative_to(repo):
        raise ValueError('Use external evidence and a positive pause interval')
    folder.mkdir(parents=True, exist_ok=True)
    journal, final = folder/'journal.json', folder/'verification.json'
    env = dict(os.environ, PYTHONUTF8='1', PYTEST_ADDOPTS='')
    with lock(folder, resume) as inherited:
        identity = identify(repo, folder, env)
        if not resume:
            save(journal, dict(identity=identity, receipts=[], pending=None, failures=[]))
        state, previous = validate(journal, identity)
        start = len(state['receipts'])
        count = len(identity['jobs'])
        if present(final):
            if regular(final).read_bytes() != encode(assemble(state, previous)):
                raise ValueError('Altered final verification')
            return 0
        for i in range(start, count):
            if deadline is not None and time.monotonic() >= deadline:
                print('Paused before next command at elapsed time limit', flush=True)
                return 3
            if reserve and any(shutil.disk_usage(p).free < reserve
                               for p in (folder, tempfile.gettempdir())):
                print('Paused before next command at free space limit', flush=True)
                return 3
            argv, log, report = command(identity, i)
            if state['pending'] is not None:
                if os.name != 'posix' and not state.get('worker_exited'):
                    raise ValueError('Unconfirmed worker exit on Windows. Start fresh.')
                leftovers = [path for path in (log, report) if present(path)]
                if leftovers:
                    archive = Path(tempfile.mkdtemp(dir=folder, prefix=f'attempt-{i:02d}-'))
                    for path in leftovers:
                        regular(path).rename(archive/path.name)
                    sync_dir(archive)
            elif present(log) or present(report):
                raise ValueError('Unexpected pre-existing command evidence')
            state['worker_exited'] = False
            state['pending'] = i
            save(journal, state)
            step = dev.run_step(argv, log, repo, env, pass_fds=inherited)
            step['output_present'] = report.is_file()
            print(f'{i+1}/{count} {argv[1]} exit {step["exit_code"]} '
                  f'{step["elapsed_seconds"]:.2f}s', flush=True)
            if identity != identify(repo, folder, env):
                raise ValueError('Changed source or environment during verification')
            if step['exit_code'] or not step['output_present']:
                state['worker_exited'] = True
                state['failures'].append(archive_failure(folder, i, step, log, report))
                save(journal, state)
                return 1
            item = receipt(identity, i, step, previous)
            previous = item['digest']
            state['receipts'].append(item)
            state['pending'] = None
            save(journal, state)
            if stop_after == i+1-start and i+1 < count:
                return 3
        state, tip = validate(journal, identify(repo, folder, env))
        publish(final, assemble(state, tip))
        return 0
