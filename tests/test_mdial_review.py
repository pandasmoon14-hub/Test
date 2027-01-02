import json
from pathlib import Path
import sys

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
import myravant_review as review


def test_navigation_keeps_failures_and_omissions(monkeypatch):
    assist = review.assist
    monkeypatch.setattr(assist, 'import_graph', lambda *a: ([], []))
    packet = assist.packet('water cleaning', 'HEAD')
    nav = review.compact(packet, 'Check rinse recipient')
    assert not nav['complete'] and nav['routes'] == packet['routes']
    assert nav['routes'][0]['failures']
    assert 'AGENTS.md' in nav['sha256_bytes_lines']
    assert all(x['path'] in nav['sha256_bytes_lines'] for x in packet['extracts'])
    packet['catalog_sha256'] = 'altered'
    with pytest.raises(ValueError):
        review.compact(packet, 'Check residue')


def test_symbol_search_and_path_boundaries():
    path = 'src/astra_runtime/myravant_water_application.py'
    row = review.query([path], 'water_for_actor')['results'][0]
    assert {x[1] for x in row['matches']} >= {'call', 'definition'}
    with pytest.raises(ValueError):
        review.query(['../outside'], 'water')


def test_matrix_does_not_certify_case_mappings(tmp_path):
    register = dict(version='38.1', scope='test', families=[
        dict(id=f'M{i:02}', title='family', source='test', decisions='', exit='unknown',
             transfer='', action='', readers=[], cases=[]) for i in range(1, 73)],
        practices=[dict(id=f'P{i:03}', title='practice', source='test', family='M01',
                        decision='', probe='unknown', limit='') for i in range(1, 121)],
        cases=[dict(id='case', mapped=['M01', 'M02'])])
    path = tmp_path / 'register.json'
    path.write_text(json.dumps(register))
    matrix = review.matrix(path)
    assert len(matrix['rows']) == 198
    assert all(row[axis] is None for row in matrix['rows'] for axis in matrix['axes'])
    register['practices'].pop()
    path.write_text(json.dumps(register))
    with pytest.raises(ValueError):
        review.matrix(path)


def test_test_plan_uses_existing_oracles_and_transfers_to_help():
    spec = dict(version=1, mode='test-only', output='plan', steps=[
        dict(id='water', requires=['material']), dict(id='material', requires=[])])
    plan = review.plan(spec)
    assert [row['id'] for row in plan['steps']] == ['material', 'water']
    assert 'screen cord' in plan['steps'][0]['refusal']
    assert '3 water' in plan['steps'][1]['outcome']
    assert review.assist.encoded(plan) == review.assist.encoded(review.plan(spec))
    spec['steps'] = [dict(id='interface', requires=[])]
    assert 'checkpoint' in review.plan(spec)['steps'][0]['outcome']
    assert review.plan(spec)['steps'][0]['test'].endswith('do_not_advance_time_or_make_checkpoint')


@pytest.mark.parametrize('steps', [
    [('water', ['unknown'])], [('water', []), ('water', [])],
    [('water', ['time']), ('time', ['water'])], [('shell', [])], [('water', 'time')]])
def test_unsupported_plans_fail(steps):
    spec = dict(version=1, mode='test-only', output='plan',
                steps=[dict(id=i, requires=r) for i, r in steps])
    with pytest.raises(ValueError):
        review.plan(spec)
