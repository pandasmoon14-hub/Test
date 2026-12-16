"""DEC637 installed interface, version binding and non-authority controls."""
from dataclasses import replace
from hashlib import sha256
from io import StringIO
import json
import os
import subprocess
import shutil

import pytest

from astra_runtime.myravant_native import create_native_fixture, native_request
from astra_runtime.myravant_native_selection import ORIGINALS, SUPPLY
from astra_runtime.myravant_play_application import MyravantPlayApplication
from astra_runtime.myravant_terminal import run_terminal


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


@pytest.mark.parametrize('history', ['wait', 'lamp_cycle'])
def test_same_campaign_world1_history_refused_before_view_or_save(tmp_path, history):
    save, trace = tmp_path / 'history.json', tmp_path / 'trace.jsonl'
    fixture = create_native_fixture('Ilen')
    app = MyravantPlayApplication.new(fixture=fixture, checkpoint_path=save)
    # Create real, replayable WORLD-1 receipts outside the calibration route.
    initial_digest = app.authoritative_digest()
    if history == 'wait':
        assert app.wait().logical_time_after == 1
    else:
        assert app.light_object('lamp').receipt_id
        assert app.extinguish_object('lamp').receipt_id
        assert app.authoritative_digest() == initial_digest
    assert app.save().checkpoint_digest
    before = save.read_bytes()
    restored = MyravantPlayApplication.restore(fixture=fixture, checkpoint_path=save)
    assert restored.authoritative_digest() == app.authoritative_digest()
    if history == 'lamp_cycle':
        assert len(restored.runtime_state.committed_object_lit_transitions) == 2
    with pytest.raises(ValueError, match='original campaign placement and no actions'):
        native_request(restored, 'profile self')

    error = play('save\n', '--load', save, '--trace', trace, ok=False)
    assert 'original campaign placement and no actions' in error
    assert not trace.exists() and save.read_bytes() == before

    restored.checkpoint_path = tmp_path / 'copy.json'
    output = StringIO()
    with pytest.raises(ValueError, match='original campaign placement and no actions'):
        run_terminal(restored, input_stream=StringIO('save\n'), output_stream=output, resumed=True)
    assert output.getvalue() == '' and not restored.checkpoint_path.exists()


@pytest.mark.parametrize('player,role', [('Senn', 'self'), ('Ilen', 'partner')])
def test_installed_peak_load_and_read_only_trace(tmp_path, player, role):
    save, trace = tmp_path / 'room.json', tmp_path / 'trace.jsonl'
    flags = ('--native-player', player)
    commands = (
        'profile self', 'profile partner', 'calibrate self', 'calibrate partner',
        '  ChEck   SELF ', 'check partner', 'check shared sense',
        'wait', 'check shared sense now', 'check self then take lamp', 'save',
    )
    output = play('help\n' + '\n'.join(commands) + '\nexit\nwait\n',
                  *flags, '--checkpoint', save, '--trace', trace)
    assert 'Noncanonical calibration only' in output
    assert output.count('No extraordinary source') == 2
    assert 'initial 120 J, 8 episodes, 4 associations' in output
    assert 'AQ-A capacity 1200 mg' in output
    assert 'Resistance 25, target 49' in output
    assert '42 (+7) third notch distinct' in output
    assert '60 (-11) two grooves clear third uncertain' in output
    assert 'Predicted 0.59–0.61 V, above 0.50 V. No measured sample' in output
    assert 'Conditioning cannot start. No charge' in output
    assert 'Exchange 8 mg/s, demand 8 mg/s' in output
    records = [json.loads(line) for line in trace.read_text(encoding='utf-8').splitlines()]
    header, *rows, end = records
    assert end['record_type'] == 'session_end'
    assert [row['raw_player_input'] for row in rows] == [cmd + '\n' for cmd in commands]
    assert [(row['parsed_action'], row['parsed_argument']) for row in rows[:7]] == [
        ('native_profile', 'self'), ('native_profile', 'partner'),
        ('native_calibrate', 'self'), ('native_calibrate', 'partner'),
        ('native_check', 'self'), ('native_check', 'partner'), ('native_check', 'shared sense'),
    ]
    assert all(row['result_type'] == 'locality_context' and row['failure_class'] is None
               for row in rows[:7])
    for row in rows[7:-1]:
        assert row['parsed_action'] == 'unsupported'
        assert row['result_type'] == 'unsupported_input'
        assert row['failure_class'] == 'unsupported_input_no_executable_route'
    assert rows[-1]['parsed_action'] == 'save' and rows[-1]['checkpoint_digest']
    for row in rows:
        assert row['pre_state_digest'] == row['post_state_digest'] == header['initial_state_digest']
        assert not row['authoritative_changed']
        assert all(row[key] is None for key in ('receipt_id', 'observation_evidence_id',
                                               'logical_time_after', 'command_id'))
    gait = next(row['player_visible_output'] for row in rows
                if row['parsed_action'] == 'native_check' and row['parsed_argument'] == role)
    assert '1.9 W against 2 W' in gait and '0.3 W for pickup and conditioning' in gait
    assert 'No simultaneous tap' in gait and '10 s and 19 J' in gait
    assert '18.05 J limits gait to 9.5 s (0.095 m)' in gait
    assert 'dry firm level ground, 3 stable contacts' in gait
    assert 'live core' in gait and 'actor-specific traction' in gait
    before = save.read_bytes()
    if player == 'Senn':
        # Golden WORLD-1 checkpoint from the original a433a44 installed client.
        assert sha256(before).hexdigest() == 'dee227443893728989ef3e388b4207ac7097bbf3c46e1f85486e678863505d54'
    restored = play(f'check {role}\nsave\n', *flags, '--load', save)
    assert 'Calibration room restored' in restored and 'Recorded sightings' not in restored
    assert gait in restored and save.read_bytes() == before
    assert 'already exists' in play('', *flags, '--checkpoint', save, ok=False)
    assert save.read_bytes() == before


@pytest.mark.parametrize('seed', [None, 0, 1, 2, 3, 4, 5, 2**32 - 1])
def test_same_methods_and_refusal_without_commit(seed):
    a, b = [MyravantPlayApplication.new(fixture=create_native_fixture(name, seed))
            for name in ('Ilen', 'Senn')]
    assert a.fixture.campaign_id != b.fixture.campaign_id
    before = a.authoritative_digest()
    senn, ilen = (a, b) if (seed or 0) % 2 else (b, a)
    assert 'Senn (' in native_request(senn, 'profile self').message
    assert 'Ilen (' in native_request(ilen, 'profile self').message
    gait = native_request(senn, 'check self').message
    exchange = native_request(ilen, 'check self').message
    case = ((seed or 0) // 2) % 3
    assert ('1.9 W', 'outside the declared voltage', 'Payload exceeds')[case] in gait
    assert ('Exchange 8 mg/s', 'Protected reserve', 'Exchange 4 mg/s')[case] in exchange
    if case:
        assert '19 J' not in gait and '9.5 s' not in gait
    if case == 2:
        assert 'warning level' in exchange
    for method in ('profile', 'check', 'calibrate'):
        assert native_request(a, method+' self').message == native_request(b, method+' partner').message
        assert native_request(b, method+' self').message == native_request(a, method+' partner').message
    for raw in ('wait', 'power Veyran', 'calibrate self then take lamp', 'check shared sense now',
                'grant B0', 'learn shared sense', 'set consent', 'move north'):
        result = native_request(a, raw)
        assert not result.authoritative_changed and 'only' in result.message
        assert result.failure_class == 'unsupported_input_no_executable_route'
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
    for bad in ('-1', str(2**32)):
        assert 'unsigned 32-bit' in play('', '--native-seed', bad, ok=False)
    assert 'invalid choice' in play('', '--native-player', 'Veyran', ok=False)
    assert 'Save unavailable' in play('save\n')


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
    fixture = create_native_fixture("Senn")
    with pytest.raises(ValueError, match="binding"):
        replace(fixture, sample=1)
    with pytest.raises(ValueError, match="binding"):
        replace(fixture, allocations=fixture.allocations[::-1])
    other = create_native_fixture("Ilen")
    with pytest.raises(ValueError, match="binding"):
        replace(fixture, allocations=other.allocations, provenance=other.provenance)
    with pytest.raises(ValueError, match="binding"):
        replace(fixture, actor_presentations=other.actor_presentations)
    with pytest.raises(ValueError, match="binding"):
        replace(fixture, sample=False)

    app = MyravantPlayApplication.new(fixture=fixture)
    before = app.authoritative_digest()
    app.fixture = other
    with pytest.raises(ValueError, match="original campaign"):
        native_request(app, 'profile self')
    assert app.authoritative_digest() == before


@pytest.mark.parametrize('table,key,value', [
    (ORIGINALS['Senn'], 'extraordinary', ['B0']),
    (ORIGINALS['Ilen'], 'attributes', [18, 14, 10, 9, 20, 8]),
    (SUPPLY, 'pickup_W', 0),
])
def test_altered_inputs_cannot_admit_a_new_binding(monkeypatch, table, key, value):
    app = MyravantPlayApplication.new(fixture=create_native_fixture('Ilen'))
    before = app.authoritative_digest()
    monkeypatch.setitem(table, key, value)
    with pytest.raises(ValueError, match="selection"):
        create_native_fixture('Senn')
    with pytest.raises(ValueError, match="selection"):
        native_request(app, 'check partner')
    assert app.authoritative_digest() == before
