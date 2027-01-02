"""Generate, exercise and repair reviewed verification code in external scratch space."""
import argparse
import ast
import difflib
import json
import os
from pathlib import Path
import tempfile
from types import SimpleNamespace

import myravant_assist as a
import myravant_bindings as bindings
import myravant_contracts as contracts
import myravant_expect as oracle
import myravant_probes as probes

# Immutable literals only. The installed and application forms are both checked.
YARD = (('go south', "move('south')"), ('go west', "move('west')"))
EAST = (('go east', "move('east')"),) * 2
WORKSHOP = YARD + (('go west', "move('west')"),) * 2
SETUP = {
    'water': WORKSHOP + (
        ('take pouring jug', "pickup('pouring jug')"),
        ('fill pouring jug from wash bucket', "water('fill', 'wash bucket', 'pouring jug', amount=None)"),
        *EAST, ('take cleaning brush', "pickup('cleaning brush')"),
        ('scrub sorting board using cleaning brush', "water('scrub', 'sorting board', 'cleaning brush', amount=None)")),
    'material': EAST + (
        ('take screen cloth', "pickup('screen cloth')"),
        ('put screen cloth on document box', "material('put_on', 'screen cloth', 'document box')"),
        ('take screen cord', "pickup('screen cord')")),
    'time': (),
    # The default actor owns a standing task. The player cannot cancel it.
    'actors': WORKSHOP + (('wait', 'wait()'),) * 4,
    'surface-water': WORKSHOP + (
        ('take wash bucket', "pickup('wash bucket')"), ('take pouring jug', "pickup('pouring jug')"),
        ('pour 3 units from wash bucket onto practice panel',
         "water('spill', 'wash bucket', 'practice panel', amount=3)")),
    'structures': YARD + (
        ('take work panel', "pickup('work panel')"),
        ('put work panel on yard work trestle', "material('put_on', 'work panel', 'yard work trestle')"),
        ('take barrier crossbar', "pickup('barrier crossbar')"),
        ('put barrier crossbar on yard work trestle', "material('put_on', 'barrier crossbar', 'yard work trestle')"),
        ('take work cord', "pickup('work cord')")),
    'transformation': YARD + (
        ('take barrier crossbar', "pickup('barrier crossbar')"),
        ('put barrier crossbar on yard work trestle', "material('put_on', 'barrier crossbar', 'yard work trestle')"),
        ('take alignment tool', "pickup('alignment tool')"),
        ('start refitting barrier crossbar using alignment tool',
         "begin_transformation('refit', 'barrier crossbar', 'alignment tool')")),
}


def build(key):
    match = contracts.select(key)
    if not match['selected']:
        raise ValueError('Unqualified binding: ' + str(match['gaps']))
    source, prior = probes.compile_probe(key)
    p = contracts.BY_KEY[key]
    spec = prior['spec']
    if (p.decision, p.method, p.args) != (spec['contract'], spec['method'], tuple(spec['participants'])):
        raise ValueError('Conflicting adapter and reviewed specification')
    cls = spec['interface']
    setup = ''.join(f'    require_change(app.{call})\n' for _, call in SETUP[key])
    code = source.decode().replace('from astra_runtime.', 'from pathlib import Path\nfrom astra_runtime.', 1)
    code += f'''

# {p.decision} / {p.contract}
# Interface fingerprint {match['authority_sha256']}
def require_change(result):
    if not result.authoritative_changed or result.failure_class:
        raise ValueError(result.message)


def prepare(directory: Path) -> {cls}:
    """A new disposable campaign only. Do not load earlier journals here."""
    directory.mkdir(mode=0o700)
    app = {cls}.new(fixture={cls}.default_fixture(), checkpoint_path=directory / "state.json")
{setup}    return app


def validate(app: {cls}) -> None:
    if type(app) is not {cls} or app.checkpoint_format != {match["interface"]["format"]!r}:
        raise ValueError("Incompatible campaign")
    if {p.journal_method!r} not in app.replay_methods:
        raise ValueError("Unregistered replay method")


REGISTRY = {{{key!r}: (prepare, validate, apply, observe, reload)}}
'''
    raw = code.encode()
    compile(raw, 'fixture.py', 'exec')
    manifest = dict(version=1, profile=key, owner=p.owner, source=match['sources'],
                    decision=p.decision, command=p.command, prerequisite_decisions=match['ancestry'],
                    contract=match['authority_sha256'], checkpoint=match['interface']['format'],
                    migration='reject foreign identity or version; no rewriting',
                    binding=prior['output_sha256'], output=a.digest(raw), generators={
                        Path(m.__file__).name: a.digest(Path(m.__file__).read_bytes())
                        for m in (contracts, bindings, probes, oracle)} |
                    {'myravant_fixtures.py': a.digest(Path(__file__).read_bytes())})
    return raw, manifest


def load(raw, manifest):
    # A caller-supplied checksum would also match a re-sealed, damaged file.
    if a.digest(raw) != manifest['output'] or (raw, manifest) != build(manifest['profile']):
        raise ValueError('Damaged generated output')
    space = {}
    exec(compile(raw, 'fixture.py', 'exec'), space)
    if list(space['REGISTRY']) != [manifest['profile']]:
        raise ValueError('Invalid generated registration')
    return SimpleNamespace(**space)


def render_set(keys):
    keys = list(keys)
    if not keys or len(set(keys)) != len(keys) or not set(keys) <= SETUP.keys():
        raise ValueError('Unrecognized or colliding fixture')
    return {k: build(k) for k in sorted(keys)}


def signature(raw):
    return ast.dump(ast.parse(raw), include_attributes=False)


def diagnose(current, expected):
    """Recognize exactly two structural losses in generated bytes. Never infer intent."""
    if current is None:
        return 'missing file'
    if current == expected:
        return 'intact'
    module = ast.parse(expected)
    found = []
    for node in module.body:
        if isinstance(node, ast.Assign) and ast.unparse(node.targets[0]) == 'REGISTRY':
            found.append(('missing registry', node))
        if isinstance(node, ast.FunctionDef) and node.name == 'validate':
            found.append(('missing validator', node))
    lines = expected.splitlines(keepends=True)
    matches = []
    for reason, node in found:
        reduced = b''.join(lines[:node.lineno-1] + lines[node.end_lineno:])
        remaining = ast.Module([n for n in module.body if n is not node], type_ignores=[])
        if current == reduced and signature(current) == ast.dump(remaining, include_attributes=False):
            matches.append(reason)
    if len(matches) != 1:
        raise ValueError('Manual changes, conflicting losses or unsupported transformation')
    return matches[0]


def publication_id(path, pin):
    stat = path.stat()
    return a.digest(a.encoded([str(path), pin, stat.st_dev, stat.st_ino, stat.st_mtime_ns]))


def repair(key, directory, expected, *, original=None, apply=False, rollback=False, publication=None):
    """Preview by default. Source is read-only, target is a separate generated copy."""
    a.dev.require_assertions()
    if type(apply) is not bool or type(rollback) is not bool:
        raise ValueError('Explicit repair flags required')
    raw, manifest = build(key)
    pin = a.digest(a.encoded(manifest))
    if pin != expected or Path(directory).is_symlink():
        raise ValueError('Changed preconditions or unsafe directory')
    folder = a.outside(directory, a.ROOT)
    target = folder / 'fixture.py'
    if (not folder.is_dir() or target.is_symlink()
            or any(p != target for p in folder.iterdir()) or (target.exists() and not target.is_file())):
        raise ValueError('Dedicated single-output directory required')
    previous = None
    if original is not None:
        old = a.outside(original, a.ROOT)
        if (Path(original).is_symlink() or old == target or old.name != target.name
                or not old.is_file() or old.stat().st_size > len(raw)):
            raise ValueError('Use a separate bounded derived artifact')
        previous = old.read_bytes()
    if target.exists() and target.read_bytes() != raw:
        raise ValueError('Preserve existing output')
    # A previous candidate cannot legitimize an unsupported manual change
    # to the incoming artifact, even when no write would be necessary.
    fault = diagnose(previous, raw)
    if target.exists():
        fault = 'intact'
    if rollback and original is not None or publication is not None and not rollback:
        raise ValueError('Rollback only the generated candidate')
    if rollback and target.exists() and publication != publication_id(target, pin):
        raise ValueError('Supply the publication receipt for this candidate')
    evidence = dict(manifest=manifest, pin=pin, classification=fault, applied=False,
                    original_digest=None if previous is None else a.digest(previous),
                    provisional=False, regression=None, rollback=rollback)
    if rollback and not target.exists() or not rollback and fault == 'intact':
        return dict(evidence, patch='', idempotent=True)
    left, right = (raw, b'') if rollback else (previous or b'', raw)
    evidence['patch'] = ''.join(difflib.unified_diff(
        left.decode().splitlines(True), right.decode().splitlines(True), 'a/fixture.py', 'b/fixture.py'))
    if not apply:
        return evidence
    if rollback:
        if (target.is_symlink() or target.read_bytes() != raw
                or publication != publication_id(target, pin)):
            raise ValueError('Changed publication')
        target.unlink()
        return dict(evidence, applied=True, idempotent=not target.exists())
    # Validate candidate in isolation. Never import or write an incoming file.
    with tempfile.TemporaryDirectory(dir=folder) as temp:
        root = Path(temp)
        staged = root / 'fixture.py'
        with staged.open('xb') as stream:
            stream.write(raw)
            stream.flush()
            os.fsync(stream.fileno())
        module = load(staged.read_bytes(), manifest)
        app = module.prepare(root / 'campaign')
        module.validate(app)
        try:
            module.validate(object())
        except ValueError:
            pass
        else:
            raise ValueError('Foreign owner admitted')
        before = oracle.read(app, key)
        rows = list(module.observe(app))
        if len(rows) != (3 if key == 'time' else 1) or not all(r['changed'] and r['message'] for r in rows):
            raise ValueError('Missing execution evidence')
        restored = module.reload(app)
        check = oracle.expected(key, before, oracle.read(restored, key))
        if (restored is app or restored.journal != app.journal or
                restored.authoritative_digest() != app.authoritative_digest()):
            raise ValueError('Replay diverged')
        if (staged.read_bytes() != raw or build(key) != (raw, manifest) or
                (original is not None and old.read_bytes() != previous)):
            raise ValueError('Generation inputs changed')
        os.link(staged, target)
        try:
            if target.read_bytes() != raw or diagnose(target.read_bytes(), raw) != 'intact':
                raise ValueError('Publication mismatch')
        except BaseException:
            if target.is_file() and not target.is_symlink() and target.samefile(staged):
                target.unlink()
            raise
    return dict(evidence, applied=True, idempotent=True, provisional=True, publication=publication_id(target, pin),
                regression=dict(checked_foreign_owner=True, transitions=rows, expected=check, replay_equal=True))


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('key', choices=sorted(SETUP))
    parser.add_argument('--directory', type=Path, help='Existing empty private candidate directory')
    parser.add_argument('--pin', help='Independently retained manifest digest')
    parser.add_argument('--original', type=Path)
    parser.add_argument('--apply', action='store_true')
    parser.add_argument('--rollback', metavar='PUBLICATION')
    parser.add_argument('--output', type=Path)
    args = parser.parse_args()
    if args.directory is None:
        if args.apply or args.rollback or args.original or args.pin:
            parser.error('Specify a separate candidate directory')
        _, definition = build(args.key)
        report = dict(manifest=definition, pin=a.digest(a.encoded(definition)))
    else:
        if not args.pin:
            parser.error('Supply the reviewed manifest digest')
        report = repair(args.key, args.directory, args.pin, original=args.original, apply=args.apply,
                        rollback=args.rollback is not None, publication=args.rollback)
    if args.output:
        a.write_report(args.output, report, a.ROOT)
    else:
        print(json.dumps(report, sort_keys=True, indent=2))
