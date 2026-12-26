from pathlib import Path
import sys
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
import myravant_impact as impact


def test_water_owner_is_a_lead():
    path = 'src/astra_runtime/myravant_water_application.py'
    result = impact.inspect_change(path, 'water_state')
    assert 'tests/test_play_water_cleaning.py' in result['affected_tests']
    assert any('water' in p for p in result['contracts'])
    assert any(m[1] == 'possible write' for m in result['symbol']['matches'])
    assert result['persistence'] and not result['authorized']


def test_transitive_and_cycle():
    assert impact.callers('a', [('b','a'), ('a','b'), ('c','b'), ('d','e')]) == ['b','c']


def test_escape():
    with pytest.raises(ValueError):
        impact.inspect_change('../outside', 'x')


def test_material_transfer_and_persistent_cache(tmp_path):
    path = 'src/astra_runtime/myravant_material_application.py'
    first = impact.inspect_change(path, 'material_for_actor', cache=tmp_path)
    assert first == impact.inspect_change(path, 'material_for_actor', cache=tmp_path)
    assert 'tests/test_play_material.py' in first['affected_tests']
    assert first['owner'] and first['persistence']
    assert first['symbol']['matches']
