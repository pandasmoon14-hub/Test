"""Stable node identities must not mask changed declared fixture bytes."""
from pathlib import Path
import sys
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
import myravant_assist as a


def test_mutable_inputs(tmp_path):
    from tests.test_mdial_selection import fixture, FILE, PAIR, NODES
    repo = fixture(tmp_path)
    data = repo/'parameters.txt'
    data.write_bytes(b'1 2')
    (repo/FILE).write_text("""import pytest
from pathlib import Path
@pytest.mark.parametrize('value', list(map(int, Path('parameters.txt').read_text().split())),
                         ids=['left','right'])
def test_pair(value):
    assert value > 0
""")
    spec = dict(version=1, task='values', external_inputs={data.name:a.digest(data.read_bytes())},
                criteria=[dict(id='pair', description='positive', kind='test',
                               target=PAIR, expected_nodes=NODES)])
    out = tmp_path/'evidence'
    assert a.acceptance(spec, out, repo)['all_criteria_passed']
    report = out/'acceptance.json'
    assert not a.resume(spec, report, repo)['evidence_stale']
    data.write_bytes(b'1 -2')
    with pytest.raises(ValueError, match='External input'):
        a.resume(spec, report, repo)
    with pytest.raises(ValueError, match='External input'):
        a.acceptance(spec, tmp_path/'stale', repo)
    spec['external_inputs'][data.name] = a.digest(data.read_bytes())
    with pytest.raises(ValueError):
        a.resume(spec, report, repo)
    assert not a.acceptance(spec, tmp_path/'new', repo)['all_criteria_passed']


@pytest.mark.parametrize('name', ['../secret', '/outside', '.git/config', 'a//b', 'file:alias'])
def test_bad_declaration(tmp_path, name):
    with pytest.raises(ValueError):
        a.declared_inputs({'external_inputs':{name:'0'*64}}, tmp_path)
