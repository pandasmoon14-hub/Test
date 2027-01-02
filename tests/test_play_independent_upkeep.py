"""DEC635 opt-in application integration: no detached scheduler."""
import io

import pytest

from astra_runtime.domain import persistent_world_actor_participation as participation
from astra_runtime.myravant_activity_application import ActivityApplication
from astra_runtime.myravant_tarrow_activity import create_activity_fixture, execute_activity_request
from astra_runtime.myravant_tarrow import identity
from astra_runtime.myravant_terminal import run_terminal


def changed(result):
    assert result.authoritative_changed, result.message
    return result


def test_old_profile_not_independently_started():
    a = ActivityApplication.new(fixture=create_activity_fixture())
    changed(a.wait())
    changed(a.wait())
    assert not a.activity_records


@pytest.mark.parametrize("case", ["independent", "independent-disrupted"])
def test_independent_owner_history_and_restore(tmp_path, case):
    f = create_activity_fixture(activity_case=case)
    a = ActivityApplication.new(fixture=f, checkpoint_path=tmp_path / "activity.json")
    actor = identity("oren")
    panel = identity("practice-panel")
    brush = identity("cleaning-brush")
    player_place = a.current_place_id()
    assert not a.activity_records
    changed(a.wait())
    assert not a.activity_records  # first interval admits observations
    changed(a.wait())
    assert len(a.activity_records) == 1
    rid = a.activity_records[0].activity_id
    assert a.activity_records[0].source_actor_id == actor
    first_id = a.activity_records[0].task_id
    assert first_id
    timeout_tick = None
    for _ in range(30):
        before = a.runtime_state.logical_time_state.logical_position
        changed(a.wait())
        assert a.runtime_state.logical_time_state.logical_position == before + 1
        rec = a.activity_records[0]
        assert rec.activity_id == rid
        tasks = [t for t in a.participation_state.records if t.actor_id == actor]
        assert sum(t.status in {"active", "blocked", "paused"} for t in tasks) <= 1
        first = tasks[0]
        if first.status == "withdrawn" and timeout_tick is None:
            timeout_tick = a.runtime_state.logical_time_state.logical_position
            assert case == "independent-disrupted"
            assert first.blocked_due == a.actor_profile(actor).blocked_limit
            assert first.contributions and rec.task_id is None
            assert dict(a.water_state.adhered)[brush] == 1
            b = ActivityApplication.restore(fixture=f, checkpoint_path=a.checkpoint_path)
            assert b.authoritative_digest() == a.authoritative_digest()
            assert b.evidence_state == a.evidence_state
        if len(rec.task_ids) > 1 and timeout_tick is not None:
            second = tasks[1]
            assert second.tick >= timeout_tick
            assert second.method == "wipe"
        if rec.stages_finished:
            break
    assert a.activity_records[0].stages_finished
    assert dict(a.water_state.adhered)[panel] == 0
    assert a.current_place_id() == player_place
    assert a._actor_place_id(actor) != player_place
    assert (timeout_tick is not None) == (case == "independent-disrupted")
    assert ActivityApplication.restore(fixture=f, checkpoint_path=a.checkpoint_path).authoritative_digest() == a.authoritative_digest()


def test_terminal_runs_independent_profile_without_request():
    a = ActivityApplication.new(fixture=create_activity_fixture(activity_case="independent"))
    out = io.StringIO()
    run_terminal(a, input_stream=io.StringIO("help\nwait\nwait\nwait\nexit\n"),
                 output_stream=out, specialized_router=execute_activity_request)
    assert "DEC635 development profile" in out.getvalue()
    assert a.activity_records and a.activity_records[0].source_actor_id == identity("oren")


def test_undisclosed_independent_work_does_not_leak_remotely():
    a = ActivityApplication.new(fixture=create_activity_fixture(activity_case="independent"))
    before = a.activity_status("Oren Kesh")
    assert not before.authoritative_changed
    changed(a.wait())
    changed(a.wait())
    assert a.activity_records
    after = a.activity_status("Oren Kesh")
    assert not after.authoritative_changed
    assert after.message == before.message
    assert after.failure_class == before.failure_class
