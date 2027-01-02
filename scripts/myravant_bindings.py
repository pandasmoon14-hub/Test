"""Generate local development adapters from an exact, reviewed selection."""
import argparse
from pathlib import Path
import myravant_assist as assist
import myravant_contracts as contracts
from myravant_review import plan


# No user-supplied source code, method names, arguments or output filenames.
PROFILES = {
    'water': ('#544', 'WaterApplication', 'water',
              ('rinse', 'cleaning brush', 'pouring jug'), 'carry brush, visible bath',
              'clock-free', 'transfer residue only', 'inspect bath'),
    'material': ('#542', 'MaterialApplication', 'material',
                 ('tie', 'screen cloth', 'notice board', 'screen cord'),
                 'qualified endpoints and carried cord', 'clock-free',
                 'reserve whole fastener', 'inspect connection'),
    'time': ('#546', 'TimedApplication', 'duration_results', ('wait', 3),
             'durable checkpoint', 'one logical tick per acknowledged interval',
             'retain acknowledged prefix', 'read interval results'),
}


def specification(key):
    if type(key) is not str or key not in contracts.BY_KEY:
        raise ValueError('Unknown fixture')
    if key not in PROFILES:
        profile = contracts.BY_KEY[key]
        checked = contracts.select(key)
        if not checked['selected']:
            raise ValueError('Unqualified fixture: ' + str(checked['gaps']))
        return dict(version=profile.version, key=key, contract=profile.decision,
                    interface=checked['interface']['provider'].split('.')[-1], method=profile.method,
                    participants=list(profile.args), preconditions=profile.pre, cost=profile.time,
                    transition=profile.post, visible=profile.visibility, evidence=checked,
                    persistence='restore same fixture checkpoint', output='adapter.py')
    decision, owner, method, args, requires, cost, transition, visible = PROFILES[key]
    test = plan(dict(version=1, mode='test-only', output='plan',
                     steps=[dict(id=key, requires=[])]))['steps'][0]
    return dict(version=1, key=key, contract=decision, interface=owner, method=method,
                participants=list(args), preconditions=requires, cost=cost,
                transition=transition, visible=visible, evidence=test,
                persistence='restore same fixture checkpoint', output='adapter.py')


def render(spec):
    if type(spec) is not dict:
        raise ValueError('Expected record')
    key = spec.get('key')
    canonical = specification(key)
    if assist.encoded(spec) != assist.encoded(canonical):
        raise ValueError('Unreviewed combination')
    owner, method, args = spec['interface'], spec['method'], tuple(spec['participants'])
    module = {'time': 'timed', 'actors': 'actor'}.get(key, key.replace('-', '_'))
    # The public routers record explicit defaults in the chronological journal.
    defaults = {'water': ', amount=None', 'surface-water': ', amount=None',
                'actors': ', tool_reference=None, method=None'}.get(key, '')
    source = f'''"""Disposable {key} probe. Application retains all qualification and persistence."""
from astra_runtime.myravant_{module}_application import {owner}


def apply(app):
    if type(app) is not {owner}:
        raise TypeError("Wrong fixture owner")
    return app.{method}(*{args!r}{defaults})


def reload(app):
    if type(app) is not {owner}:
        raise TypeError("Wrong fixture owner")
    return {owner}.restore(fixture=app.fixture, checkpoint_path=app.checkpoint_path)
'''
    compile(source, 'adapter.py', 'exec')
    return source.encode('utf-8')


def generate(spec, directory):
    data = render(spec)
    folder = assist.outside(directory, assist.ROOT)
    folder.mkdir(mode=0o700)
    path = folder / 'adapter.py'
    with path.open('xb') as stream:
        stream.write(data)
    return path


def restore_missing(spec, directory, expected_digest):
    """Recover only a missing disposable adapter from independently retained bytes digest."""
    folder = assist.outside(directory, assist.ROOT)
    if not folder.is_dir() or Path(directory).is_symlink():
        raise ValueError('Missing or aliased review directory')
    data = render(spec)
    if assist.digest(data) != expected_digest:
        raise ValueError('Generator drift')
    path = folder / 'adapter.py'
    if path.is_symlink():
        raise ValueError('Aliased output')
    if path.exists():
        if not path.is_file() or path.read_bytes() != data:
            raise ValueError('Preserve edits for review')
        return False
    with path.open('xb') as stream:
        stream.write(data)
    return True


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('key', choices=sorted(contracts.BY_KEY))
    parser.add_argument('directory', type=Path)
    options = parser.parse_args()
    print(generate(specification(options.key), options.directory))
