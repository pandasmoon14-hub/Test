"""Gate source, change scope, proof of publication, routing and independent expectations."""
import ast
from pathlib import Path
import sys

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
import myravant_fixtures as f
import myravant_plan as plan
import myravant_expect as oracle


def omit(raw, *names):
    tree = ast.parse(raw)
    lines = raw.splitlines(keepends=True)
    for node in reversed(tree.body):
        if isinstance(node, ast.FunctionDef) and node.name in names or (
                isinstance(node, ast.Assign) and ast.unparse(node.targets[0]) in names):
            del lines[node.lineno-1:node.end_lineno]
    return b''.join(lines)


def test_recognized_damage_only():
    for key in ('actors', 'transformation'):
        raw, manifest = f.build(key)
        assert f.diagnose(omit(raw, 'REGISTRY'), raw) == 'missing registry'
        assert f.diagnose(omit(raw, 'validate'), raw) == 'missing validator'
        assert f.diagnose(raw, raw) == 'intact'
        for damaged in (omit(raw, 'prepare'), omit(raw, 'validate', 'REGISTRY'),
                        raw + b'\n# maintained by hand\n', b''):
            with pytest.raises(ValueError):
                f.diagnose(damaged, raw)
        with pytest.raises(ValueError):
            f.load(raw + b'\n', manifest)
    for keys in ((), ['material'] * 2, ['unapproved']):
        with pytest.raises(ValueError):
            f.render_set(keys)


def test_safe_isolation(tmp_path, monkeypatch):
    key = 'time'
    raw, manifest = f.build(key)
    pin = f.a.digest(f.a.encoded(manifest))
    old = tmp_path/'fixture.py'
    damage = omit(raw, 'REGISTRY')
    old.write_bytes(damage)
    target = tmp_path/'candidate'
    target.mkdir()
    def repair(**options):
        return f.repair(key, target, pin, **options)
    assert not repair(original=old)['applied']
    assert not list(target.iterdir())
    with pytest.raises(ValueError):
        f.repair(key, target, '0'*64, apply=True)
    with monkeypatch.context() as patch:
        def fault(*args, **kwargs):
            raise ValueError('regression detected')
        patch.setattr(oracle, 'expected', fault)
        with pytest.raises(ValueError, match='regression detected'):
            repair(original=old, apply=True)
        assert not list(target.iterdir())
    result = repair(original=old, apply=True)
    assert result['provisional'] and result['regression']['replay_equal']
    assert result['regression']['expected']['elapsed'] == 3
    assert (target/'fixture.py').read_bytes() == raw
    assert old.read_bytes() == damage
    assert not repair(apply=True)['applied']
    with pytest.raises(ValueError, match='flags'):
        repair(apply='false')
    old.write_bytes(omit(raw, 'prepare'))
    with pytest.raises(ValueError, match='unsupported'):
        repair(original=old, apply=True)
    old.write_bytes(damage)
    with pytest.raises(ValueError):
        repair(apply=True, rollback=True)
    assert repair(apply=True, rollback=True, publication=result['publication'])['applied']
    assert not list(target.iterdir())
    (target/'fixture.py').write_bytes(damage)
    with pytest.raises(ValueError):
        repair(original=old, apply=True)
    assert old.read_bytes() == damage


def test_floor_risks_and_proxy():
    assert plan.route(['status'])['workflow'] == 'FAST'
    assert plan.route(['focused'])['workflow'] == 'STANDARD'
    for details in (dict(work=['lookup'], minimum='COMPREHENSIVE'),
                    dict(work=['unknown']), dict(work=['generation'], gaps=['unresolved']),
                    dict(work=['focused'], paths=['docs/doctrine/control/x']),
                    dict(work=['lookup'], paths=['src/journal.py']),
                    dict(work=['implementation'], domains=['actors', 'material'])):
        decision = plan.route(**details)
        assert decision['workflow'] == 'COMPREHENSIVE' and not decision['authorized']
    example = plan.score('abc', 'acd', 'abcde')
    assert example['false_positive_rate'] == 0.5 and example['false_negative_rate'] == 1/3
    with pytest.raises(ValueError):
        plan.score([], [], 'ab')
    with pytest.raises(ValueError):
        plan.score('x', 'a', 'ab')



def test_real_file_inventory_and_staleness(tmp_path):
    import subprocess
    from tests.test_mdial_selection import fixture, FILE, PAIR
    repo = fixture(tmp_path)
    (repo / plan.a.CATALOG).parent.mkdir(parents=True)
    (repo / plan.a.CATALOG).write_text('{"version": 1, "routes": []}')
    (repo / plan.idx.REGISTER).write_text('{"obligations": []}')
    (repo / 'scripts').mkdir()
    (repo / 'scripts/probe.py').write_text('import sensor\n')
    (repo / 'scripts/sensor.py').write_text('value = True\n')
    (repo / 'tests/test_assessor.py').write_text(
        "import runpy\ndef test_probe(): runpy.run_path('scripts/probe.py')\n")
    for args in (['add', '.'], ['-c', 'user.name=Fixture', '-c', 'user.email=fixture@example.invalid',
                               'commit', '-qm', 'metadata']):
        subprocess.run(['git', *args], cwd=repo, check=True)
    planner = plan.Planner(tmp_path/'cache', repo=repo)
    result = planner.plan([FILE], required=[PAIR])
    assert not result['certified'] and result['tests'][FILE] and result['focused'][-1] == FILE
    assert not any('unresolved acceptance' in r for r in result['routing']['unresolved'])
    indirect = planner.plan(['scripts/sensor.py'])
    assert indirect['full_fallback']
    assert any('dynamic launcher scripts/probe.py' in reason
               for reason in indirect['tests']['tests/test_assessor.py'])
    for paths, required in [(['missing'], []), ([FILE], [FILE+'::test_lost'])]:
        check = planner.plan(paths, required=required)
        assert check['full_fallback'] and check['command'] == result['certification']
    (repo / FILE).write_bytes(b'')
    with pytest.raises(ValueError, match='stale'):
        planner.plan([FILE])
