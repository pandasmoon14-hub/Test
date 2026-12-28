"""Handwritten contracts for disposable review adapters. Never derive expected values."""
import importlib.util
from pathlib import Path
import sys
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
import myravant_bindings as gen


def adapter(tmp_path, key):
    spec = gen.specification(key)
    path = gen.generate(spec, tmp_path/'first')
    assert path.read_bytes() == gen.generate(spec, tmp_path/'second').read_bytes()
    module = importlib.util.spec_from_file_location('temporary_probe', path)
    obj = importlib.util.module_from_spec(module)
    module.loader.exec_module(obj)
    return obj


def refused(app, attempt):
    before = app.authoritative_digest()
    result = attempt()
    assert not result.authoritative_changed
    assert before == app.authoritative_digest()
    assert result.message


def restored(module, app):
    saved = module.reload(app)
    assert saved.authoritative_digest() == app.authoritative_digest()
    return saved


def test_rinse(tmp_path):
    from tests.test_mdial_water import setup_yard
    from astra_runtime.myravant_tarrow import identity
    binding = adapter(tmp_path, 'water')
    app = setup_yard(tmp_path/'water.json')
    assert app.water('scrub', 'sorting board', 'cleaning brush').authoritative_changed
    result = binding.apply(app)
    assert result.authoritative_changed and result.receipt_id
    saved = restored(binding, app)
    jug = identity('pouring-jug')
    assert dict(saved.water_state.water)[jug] == 3
    assert dict(saved.water_state.suspended)[jug] == 2
    refused(saved, lambda: binding.apply(saved))


def test_tie(tmp_path):
    from tests.test_play_material import app, go, put
    binding = adapter(tmp_path, 'material')
    a = app(tmp_path)
    go(a, 'east', 'east')
    put(a, 'screen cloth', 'document box')
    refused(a, lambda: binding.apply(a))
    assert a.pickup('screen cord').authoritative_changed
    assert binding.apply(a).authoritative_changed
    a = restored(binding, a)
    refused(a, lambda: binding.apply(a))
    assert a.material('untie', 'screen cord').authoritative_changed


def test_interval_prefix(tmp_path, monkeypatch):
    from tests.test_play_tarrow_time import app, tick
    import astra_runtime.myravant_material_application as material
    binding = adapter(tmp_path, 'time')
    a = app(tmp_path)
    steps = binding.apply(a)
    assert next(steps).authoritative_changed
    assert tick(a) == 1
    def fail(**kwargs):
        raise OSError('write failed')
    monkeypatch.setattr(material, '_write_envelope', fail)
    refused(a, lambda: next(steps))
    assert tick(restored(binding, a)) == 1
    assert list(steps) == []


def test_no_arbitrary_generation(tmp_path):
    spec = gen.specification('water')
    for key in spec:
        with pytest.raises(ValueError):
            gen.generate(dict(spec, **{key: '../override'}), tmp_path/'unsafe')
    assert not (tmp_path/'unsafe').exists()
    gen.generate(spec, tmp_path/'safe')
    with pytest.raises(FileExistsError):
        gen.generate(spec, tmp_path/'safe')


def test_missing_adapter_only(tmp_path):
    spec = gen.specification('material')
    folder = tmp_path/'review'
    path = gen.generate(spec, folder)
    expected = path.read_bytes()
    digest = gen.assist.digest(expected)
    path.unlink()
    with pytest.raises(FileNotFoundError):
        path.read_bytes()
    with pytest.raises(ValueError):
        gen.restore_missing(spec, folder, '0'*64)
    assert gen.restore_missing(spec, folder, digest)
    assert path.read_bytes() == expected
    assert not gen.restore_missing(spec, folder, digest)
    path.write_bytes(b'hand edit')
    with pytest.raises(ValueError):
        gen.restore_missing(spec, folder, digest)
    assert path.read_bytes() == b'hand edit'
