"""DEC637 installed interface, version binding and non-authority controls."""
import os
import subprocess
import shutil

import pytest

from astra_runtime.myravant_native import create_native_fixture, native_request
from astra_runtime.myravant_play_application import MyravantPlayApplication


def play(commands, *args, ok=True):
    result = subprocess.run(
        [shutil.which("myravant-play"),
         '--locality', 'native', *args],
        input=commands, encoding="utf-8", env={**os.environ, "PYTHONIOENCODING": "utf-8"}, capture_output=True, timeout=30)
    assert (result.returncode == 0) is ok, result.stderr
    return result.stdout if ok else result.stderr


def test_installed_restore_and_wrong_binding(tmp_path):
    save = tmp_path / 'native'
    options = ('--native-seed', '3')
    output = play('profile self\ncheck self\ncheck partner\nsave\n', *options, '--checkpoint', save)
    assert '[8, 12, 15, 17, 15, 8]' in output
    assert 'outside the declared voltage' in output and 'Protected reserve' in output
    before = save.read_bytes()
    output = play('calibrate partner\ncalibrate self\ncheck shared sense\n', *options, '--load', save)
    assert '42 (+7)' in output and '60 (-11)' in output
    assert '0.59–0.61 V' in output and 'No measured sample' in output
    assert 'No charge' in output
    assert 'campaign identity' in play('', '--native-seed', '2', '--load', save, ok=False)
    assert save.read_bytes() == before


@pytest.mark.parametrize('seed', [None, 0, 1, 2, 3, 4, 5])
def test_same_methods_and_refusal_without_commit(seed):
    a, b = [MyravantPlayApplication.new(fixture=create_native_fixture(name, seed))
            for name in ('Ilen', 'Senn')]
    assert a.fixture.campaign_id != b.fixture.campaign_id
    before = a.authoritative_digest()
    for method in ('profile', 'check', 'calibrate'):
        assert native_request(a, method+' self').message == native_request(b, method+' partner').message
    for raw in ('wait', 'power Veyran', 'calibrate self then take lamp', 'check shared sense now',
                'grant B0', 'learn shared sense', 'set consent', 'move north'):
        result = native_request(a, raw)
        assert not result.authoritative_changed and 'only' in result.message
    assert a.authoritative_digest() == before


def test_no_legacy_intent_bypass():
    output = play('wait\ntake lamp then go north\ncheck self\ncheck partner\n', '--native-seed', '4')
    assert output.count('supports profile') == 2
    assert 'Exchange 4 mg/s' in output and 'Payload exceeds' in output


def test_unsupported_profile():
    with pytest.raises(ValueError):
        create_native_fixture('Veyran')
    with pytest.raises(ValueError):
        create_native_fixture('Ilen', True)


def test_interruption_preserves_last_checkpoint(tmp_path, monkeypatch):
    from astra_runtime.domain import persistent_world_component_checkpoint as checkpoint

    path = tmp_path / "session"
    fixture = create_native_fixture("Ilen")
    app = MyravantPlayApplication.new(fixture=fixture, checkpoint_path=path)
    assert app.save().checkpoint_digest
    before = path.read_bytes()

    def interrupt(*args):
        raise OSError("test interruption")

    monkeypatch.setattr(checkpoint, "_replace_checkpoint_durably", interrupt)
    with pytest.raises(checkpoint.PersistentWorldCheckpointWriteError):
        app.save()
    assert path.read_bytes() == before
    restored = MyravantPlayApplication.restore(fixture=fixture, checkpoint_path=path)
    assert app.authoritative_digest() == restored.authoritative_digest()


def test_rebinding_refused():
    from dataclasses import replace

    fixture = create_native_fixture("Senn")
    with pytest.raises(ValueError, match="binding"):
        replace(fixture, sample=1)
    with pytest.raises(ValueError, match="binding"):
        replace(fixture, allocations=fixture.allocations[::-1])
