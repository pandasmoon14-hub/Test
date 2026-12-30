import ast
from pathlib import Path
import subprocess
import sys

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]/'scripts'))
import myravant_symbols as symbols
import myravant_task as task


def test_aliases_scope_and_nested_writers():
    source = """from .module import advance as step
from . import module as m
import pkg.module as full
def valid():
    step()
    m.advance()
    full.advance()
def shadow(step):
    step()
def local():
    step = print
    step()
"""
    gaps = []
    path = 'src/pkg/client.py'
    refs = symbols.analyze(path, ast.parse(source), 'pkg.module', 'advance', gaps)
    assert sorted((r[1], r[3]) for r in refs if r[2] == 'call') == [
        (5, 'step'), (6, 'm.advance'), (7, 'full.advance')]
    assert sorted(r[1] for r in gaps) == [8, 10]
    cls = ast.parse("""class Example:
    def change(self, other):
        self.amount += 1
        other.amount = 0
        del self.old
        def nested(self):
            self.other = 0
""").body[0]
    assert symbols.writers(cls) == [[3, 'change', 'amount', 'Store'], [5, 'change', 'old', 'Del']]


def test_task_uses_failed_evidence_and_rejects_stale(tmp_path, monkeypatch):
    repo = tmp_path/'repo'
    files = {'src/pkg/m.py': 'def apply():\n    return 2\n',
             'tests/test_a.py': 'def test_a(): assert False\n',
             'tests/test_b.py': 'from pkg.m import apply as run\ndef test_b(): assert run() == 2\n',
             '.gitignore': '__pycache__/\n.pytest_cache/\n',
             task.a.CATALOG: '{"version":1,"routes":[]}'}
    for path, text in files.items():
        (repo/path).parent.mkdir(parents=True, exist_ok=True)
        (repo/path).write_text(text)
    spec = dict(version=1, task='fixture', criteria=[
        dict(id='first', description='check example', kind='test', target='tests/test_a.py'),
        dict(id='review', description='ask reviewer', kind='manual')])
    (repo/'spec.json').write_bytes(task.a.encoded(spec))

    def commit():
        for args in (['init', '-q'], ['add', '.'], ['-c', 'user.name=Fixture',
                     '-c', 'user.email=fixture@example.invalid', 'commit', '-qm', 'fixture']):
            subprocess.run(['git', *args], cwd=repo, check=True)
    commit()
    evidence = tmp_path/'run'/'acceptance.json'
    task.a.acceptance(spec, evidence.parent, repo)
    args = ('spec.json', 'src/pkg/m.py', 'apply', 'HEAD')
    kwargs = dict(evidence=evidence, cache=tmp_path/'cache', repo=repo)
    dest = tmp_path/'bundle'
    original = task.a.import_graph
    invocations = []

    def measured(*values):
        invocations.append(1)
        return original(*values)

    with monkeypatch.context() as patch:
        patch.setattr(task.a, 'import_graph', measured)
        task.write(dest, *args, **kwargs)
    assert invocations == [1]
    view = task.a.read_json(dest/'task.json')
    assert view['condition'] == spec['criteria'][0]
    assert view['tests'] == ['tests/test_b.py::test_b']
    assert (dest/'definition.py.txt').read_text() == files['src/pkg/m.py']
    assert view['permitted_writes'] is None
    assert task.compile_task(*args, **kwargs)[2] == symbols.resolve(args[1], args[2], repo)
    requests = [dict(criterion=k, path=args[1], symbol=args[2]) for k in ('first', 'review')]
    with monkeypatch.context() as patch:
        patch.setattr(task.a, 'import_graph', measured)
        group = task.compile_many(args[0], requests, 'HEAD', repo=repo, cache=tmp_path/'cache')
    assert len(invocations) == 2
    assert group == [task.compile_task(args[0], base='HEAD', repo=repo, **r) for r in requests]
    group[0][3]['source']['head'] = 'mutated'
    assert group[1][3]['source']['head'] != 'mutated'
    with pytest.raises(ValueError):
        task.compile_many(args[0], [dict(requests[0], evidence='forged')], 'HEAD', repo=repo)
    with monkeypatch.context() as patch:
        path = repo / 'tests/test_b.py'
        initial = path.read_bytes()
        resolve = task._resolve
        def drift(*values, **options):
            result = resolve(*values, **options)
            path.write_bytes(initial + b'# drift\n')
            return result
        patch.setattr(task, '_resolve', drift)
        try:
            with pytest.raises(ValueError):
                task.compile_many(args[0], requests[:1], 'HEAD', repo=repo)
        finally:
            path.write_bytes(initial)
    with pytest.raises(FileExistsError):
        task.write(dest, *args, **kwargs)
    with pytest.raises(ValueError):
        symbols.resolve(args[1], 'missing', repo)
    (repo/'tests/test_a.py').write_text('def test_a(): assert True\n')
    with pytest.raises(ValueError, match='clean'):
        task.compile_task(*args, **kwargs)
    commit()
    with pytest.raises(ValueError, match='Stale'):
        task.compile_task(*args, **kwargs)
    task.a.acceptance(spec, tmp_path/'passed', repo)
    kwargs['evidence'] = tmp_path/'passed'/'acceptance.json'
    assert task.compile_task(*args, **kwargs)[0]['condition']['id'] == 'review'


@pytest.mark.parametrize('module,symbol,expected', [
    ('material_application', 'parse_material', 'tests/test_play_material.py::test_legacy_locality_remains_unchanged'),
    ('water_application', 'WaterApplication', 'tests/test_play_water_cleaning.py::'),
    ('terminal', 'parse_terminal_command', 'tests/test_play_help_topics.py::')])
def test_repository_bindings(module, symbol, expected):
    path = f'src/astra_runtime/myravant_{module}.py'
    test_file = expected.partition('::')[0]
    tree = ast.parse((symbols.a.ROOT/test_file).read_bytes())
    refs = symbols.analyze(test_file, tree, symbols.module_name(path), symbol, [])
    assert any((test_file + '::' + name).startswith(expected) and name.startswith('test_')
               and kind in ('call', 'member_call') for _, _, kind, _, name in refs)
    if symbol == 'WaterApplication':
        assert any(row[2:4] == ['member_call', 'WaterApplication.restore'] for row in refs)


def test_symbol_cache_recomputes_after_corruption_and_movement(tmp_path, monkeypatch):
    repo = tmp_path/'fixture'
    folder = tmp_path/'cache'
    (repo/'src/pkg').mkdir(parents=True)
    (repo/'src/pkg/model.py').write_text('def make(): return 1\n')
    client = repo/'src/pkg/client.py'
    client.write_text('from .model import make\nmake()\n')

    def commit():
        for args in (['init', '-q'], ['add', '.'], ['-c','user.name=Test',
                     '-c','user.email=t@example.invalid','commit','-qm','source']):
            subprocess.run(['git', *args], cwd=repo, check=True)

    def compute(cache):
        return symbols.resolve('src/pkg/model.py', 'make', repo, cache)

    commit()
    first = compute(None)
    assert compute(folder) == first
    with monkeypatch.context() as patch:
        def miss(*args):
            raise AssertionError('unexpected recalculation')
        patch.setattr(symbols, 'analyze', miss)
        assert compute(folder) == first
    record = next(folder.glob('calls-*.json'))
    record.write_text('{')
    assert compute(folder) == first
    unchanged = record.read_bytes()
    client.rename(client.with_name('moved.py'))
    commit()
    assert compute(folder) == compute(None) != first
    record.write_bytes(unchanged)
    client.with_name('moved.py').unlink()
    commit()
    assert compute(folder) == compute(None)
    assert not compute(folder)['references']
