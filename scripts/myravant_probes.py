"""Compile isolated contract probes. Only approved fixture operations are emitted."""
import ast
import difflib
import os
from pathlib import Path
import tempfile

import myravant_assist as a
import myravant_bindings as bindings


def compile_probe(key):
    spec = bindings.specification(key)
    source = bindings.render(spec)
    module = {'time': 'timed', 'actors': 'actor'}.get(key, key.replace('-', '_'))
    owner = 'src/astra_runtime/myravant_' + module + '_application.py'
    raw = a.source(a.ROOT, owner).read_bytes().replace(b'\r\n', b'\n')
    classes = [n for n in ast.parse(raw).body if isinstance(n, ast.ClassDef)
               and n.name == spec['interface']]
    if len(classes) != 1:
        raise ValueError('Review owner change')
    steps = 'apply(app)' if key == 'time' else '(apply(app),)'
    code = source + f'''

def observe(app):
    """Yield checked transitions, including each acknowledged duration prefix."""
    before = app.authoritative_digest()
    for result in {steps}:
        after = app.authoritative_digest()
        changed = after != before
        if changed != result.authoritative_changed:
            raise ValueError("Digest and reported transition disagree")
        if not changed and not result.message:
            raise ValueError("Unexplained refusal")
        restored = reload(app).authoritative_digest()
        if restored != after:
            raise ValueError("Checkpoint divergence")
        yield dict(before=before, after=after, restored=restored,
                   changed=changed, message=result.message)
        before = after
'''.encode()
    compile(code, 'probe.py', 'exec')
    return code, dict(spec=spec, owner=owner, owner_sha256=a.digest(raw),
                      output_sha256=a.digest(code), generator=a.digest(Path(__file__).read_bytes()))


def repair(key, directory, pin, *, apply=False, rollback=False):
    """Create only missing derived files. Never overwrite a manual edit."""
    if type(apply) is not bool or type(rollback) is not bool:
        raise ValueError("Explicit boolean repair flags required")
    folder = a.outside(directory, a.ROOT)
    path = folder/'probe.py'
    data, manifest = compile_probe(key)
    if (a.digest(a.encoded(manifest)) != pin or not folder.is_dir()
            or Path(directory).is_symlink() or path.is_symlink()):
        raise ValueError('Stale or unsafe generation')
    exists = path.exists()
    if exists and path.read_bytes() != data:
        raise ValueError('Preserve manual changes')
    change = exists == rollback
    lines = data.decode().splitlines(keepends=True)
    patch = ''.join(difflib.unified_diff(lines if exists else [], [] if rollback else lines,
                                         'a/probe.py','b/probe.py'))
    if change and apply:
        if rollback:
            path.unlink()
        else:
            fd, name = tempfile.mkstemp(dir=folder)
            try:
                with os.fdopen(fd,'wb') as stream:
                    stream.write(data)
                    stream.flush()
                    os.fsync(stream.fileno())
                os.link(name, path)
            finally:
                os.unlink(name)
            if a.digest(path.read_bytes()) != manifest['output_sha256']:
                raise ValueError('Generation postcondition failed')
    return dict(manifest=manifest, patch=patch, applied=change and apply)
