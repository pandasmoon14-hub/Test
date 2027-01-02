"""DEC635 opt-in application integration: no detached scheduler."""
from dataclasses import replace
import io
import json

import pytest

from astra_runtime.domain import persistent_world_actor_participation as participation
from astra_runtime.domain import persistent_world_continuing_work as work
from astra_runtime.domain.persistent_world_material import MaterialError, digest, placement
from astra_runtime.myravant_activity_application import ActivityApplication
from astra_runtime.myravant_tarrow_activity import create_activity_fixture, execute_activity_request
from astra_runtime.myravant_tarrow import identity
from astra_runtime.myravant_terminal import run_terminal


def changed(result):
    assert result.authoritative_changed, result.message
    return result


def tick(app):
    return app.runtime_state.logical_time_state.logical_position


def replay(app):
    restored = ActivityApplication.restore(fixture=app.fixture, checkpoint_path=app.checkpoint_path)
    assert restored.authoritative_digest() == app.authoritative_digest()
    assert restored.activity_records == app.activity_records
    assert restored.participation_state == app.participation_state
    assert restored.evidence_state == app.evidence_state
    assert restored.actor_events == app.actor_events
    assert restored.journal == app.journal
    return restored


def at_bench(tmp_path, *, limit=3):
    fixture = create_activity_fixture(activity_case="independent-disrupted")
    profiles = tuple(replace(p, blocked_limit=limit) for p in fixture.actor_profiles)
    app = ActivityApplication.new(fixture=replace(fixture, actor_profiles=profiles),
                                  checkpoint_path=tmp_path / "disrupted.json")
    for direction in ("south", "west", "west", "west"):
        changed(app.move(direction))
    return app


def position(app, key):
    relation = placement(app.state.representation, identity(key))
    return relation.relation_type, relation.object_entity_id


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
            assert second.tick > timeout_tick
            assert second.method == "wipe"
        if (case == "independent-disrupted" and tasks[-1].kind == "recovery"
                and rec.status == "active"):
            assert rec.stage_index == 2 and rec.task_id is None
            assert position(a, "cleaning-brush") == ("located_at", identity("work-bench"))
            assert position(a, "cleaning-cloth") == ("carried_by", actor)
            a = replay(a)
        if rec.status == "completed":
            break
    assert rec.status == "completed" and rec.stage_index == 3 and rec.task_id is None
    assert [x[2] for x in rec.stages_finished] == ["completed"] * 3
    assert [x[3] for x in rec.stages_finished] == [
        next(t for t in tasks if t.task_id == row[1]).contributions[-1]
        for row in rec.stages_finished]
    assert any((c.left, c.right, c.fastener) == (
        identity("repair-board"), identity("repair-peg"), identity("repair-cord"))
        for c in a.connections)
    assert position(a, "cleaning-brush") == ("located_at", identity("work-bench"))
    assert position(a, "cleaning-cloth") == ("located_at", identity("work-bench"))
    physical = {rid: (intent, t) for rid, kind, who, intent, t in a.actor_events
                if kind == "physical_contribution" and who == actor}
    assert len({t for _, t in physical.values()}) == len(physical)
    assert set(physical) == {rid for task in tasks for rid in task.contributions}
    recovered = [payload for _, kind, _, payload, _ in a.actor_events
                 if kind == "activity_tool_resolved"]
    tools = [brush] if timeout_tick is None else [brush, identity("cleaning-cloth")]
    assert [event[2] for event in recovered] == tools
    for activity_id, task_id, tool, source, status, receipt in recovered:
        assert activity_id == rid and status == "completed"
        assert physical[source][0] == ("physical", "pickup", (tool,))
        assert physical[receipt][0] == ("physical", "drop", (tool,))
        assert physical[source][1] < physical[receipt][1]
        assert next(t for t in tasks if t.task_id == task_id).contributions == (receipt,)
    assert dict(a.water_state.adhered)[brush] == (1 if timeout_tick else 3)
    assert dict(a.water_state.adhered)[panel] == 0
    assert a.current_place_id() == player_place
    assert a._actor_place_id(actor) != player_place
    assert (timeout_tick is not None) == (case == "independent-disrupted")
    b = replay(a)
    changed(b.wait())
    assert b.activity_records == a.activity_records
    assert b.participation_state == a.participation_state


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


def test_last_timeout_withdraws_durably_before_new_consent(tmp_path, monkeypatch):
    a = at_bench(tmp_path, limit=2)
    actor = identity("oren")
    # The brush times out. Leave one later observation before the cloth
    # attempt, then take it in the very interval Oren prepares his pickup.
    changed(a.wait())
    first = participation.selected(a.participation_state, actor)
    assert first.status == "withdrawn" and first.blocked_due == 2
    assert len(first.contributions) == 2
    changed(a.wait())
    assert len(a.participation_state.records) == 1
    changed(a.pickup("cleaning cloth"))
    selected = participation.selected(a.participation_state, actor)
    assert selected.method == "wipe" and selected.blocked_due == 1
    assert selected.status == "blocked" and not selected.contributions
    assert first.task_id != selected.task_id
    prefix = a.authoritative_digest()
    assert not a.cancel_activity("Oren Kesh").authoritative_changed
    assert not a.participation_control("Oren Kesh", "cancel").authoritative_changed
    assert not a.request_activity("Oren Kesh", "bench upkeep").authoritative_changed
    assert a.authoritative_digest() == prefix

    def fail():
        raise OSError("failed to record last timeout")

    monkeypatch.setattr(a, "save", fail)
    assert a.wait().failure_class == "material_checkpoint_write_failed"
    assert a.authoritative_digest() == prefix
    a = replay(a)
    changed(a.wait())
    second = participation.selected(a.participation_state, actor)
    assert second.blocked_due == 2 and len(second.due_intervals) == 2
    assert second.status == "withdrawn" and not second.contributions
    record, = a.activity_records
    assert record.status == "withdrawn" and record.task_id is None
    assert record.task_ids == (first.task_id, second.task_id)
    assert not record.stages_finished
    assert "no untried" in record.reason.lower()
    assert position(a, "cleaning-brush") == ("carried_by", actor)
    assert position(a, "cleaning-cloth") == ("carried_by", a.fixture.player_entity_id)
    assert dict(a.water_state.adhered)[identity("practice-panel")] == 2
    assert "Cleaning Brush" in changed(a.activity_status("Oren Kesh")).message
    a = replay(a)
    changed(a.drop("cleaning cloth"))
    changed(a.wait())
    assert a.activity_records == (record,)
    assert a.participation_state.records == (first, second)

    # Fresh local consent can complete the same program. The old brush is
    # still owed, but the previous attempts never serve as new work.
    start = tick(a)
    changed(a.request_activity("Oren Kesh", "bench upkeep"))
    assert tick(a) == start
    assert a.activity_records[-1].activity_id != record.activity_id
    assert a.participation_state.records == (first, second)
    for _ in range(18):
        changed(a.wait())
        if a.activity_records[-1].status != "active":
            break
    later = a.activity_records[-1]
    assert later.status == "completed" and a.activity_records[0] == record
    assert not set(record.task_ids).intersection(later.task_ids)
    assert a.participation_state.records[:2] == (first, second)
    assert position(a, "cleaning-brush") == ("located_at", identity("work-bench"))
    assert position(a, "cleaning-cloth") == ("located_at", identity("work-bench"))
    assert dict(a.water_state.adhered)[identity("cleaning-brush")] == 1
    assert dict(a.water_state.adhered)[identity("cleaning-cloth")] == 2
    replay(a)


def test_unavailable_alternative_waits_for_fresh_witness_not_a_report(tmp_path):
    a = at_bench(tmp_path)
    changed(a.pickup("cleaning cloth"))
    changed(a.wait())
    timeout = tick(a)
    first = a.participation_state.records[0]
    assert first.status == "withdrawn" and first.blocked_due == 3
    changed(a.tell_actor("Oren Kesh", "practice panel", "residue", "clear"))
    changed(a.advance_duration(kind="wait", steps=4))
    assert a.activity_records[0].status == "active" and a.activity_records[0].task_id is None
    assert a.participation_state.records == (first,)
    assert not a.activity_records[0].stages_finished
    a = replay(a)
    changed(a.drop("cleaning cloth"))
    assert a.participation_state.records == (first,)
    observed = tick(a)
    changed(a.wait())
    second = a.participation_state.records[-1]
    assert second.method == "wipe" and second.tick == observed > timeout
    assert second.blocked_due == 0 and len(second.contributions) == 1
    assert position(a, "cleaning-cloth") == ("carried_by", identity("oren"))
    event, = [event for event in a.actor_events
              if event[1] == "activity_local_method" and event[3][1] == "wipe"]
    witnesses = {e.event_id: e for e in a.evidence_state.events}
    goal, tool = (witnesses[eid] for eid in event[3][2:])
    assert goal.receipt_id == tool.receipt_id
    assert goal.tick == tool.tick == observed
    assert goal.kind == tool.kind == "witnessed"
    assert goal.actor_id == tool.actor_id == identity("oren")
    assert goal.value == "present" and tool.value == ("located_at", identity("work-bench"))


def test_external_cleaning_seen_without_access_to_players_cloth(tmp_path):
    a = at_bench(tmp_path)
    changed(a.pickup("cleaning cloth"))
    changed(a.water("soak", "wash bucket", "cleaning cloth"))
    changed(a.start_cleaning("practice panel", "cleaning cloth", method="wipe"))
    changed(a.work_step())
    changed(a.work_step())
    player = work.selected(a.work_state)
    assert player.status == "completed" and len(player.contributions) == 2
    assert not a.activity_records[0].stages_finished
    a = replay(a)
    changed(a.wait())
    first, second = a.participation_state.records
    assert first.status == "withdrawn" and len(first.contributions) == 2
    assert second.status == "externally_satisfied" and not second.contributions
    assert a.activity_records[0].stages_finished == ((0, second.task_id, second.status, None),)
    assert not any(e[1] == "activity_local_method" and e[3][1] == "wipe" for e in a.actor_events)
    observation, = [e for e in a.actor_events if e[1] == "activity_local_goal_observed"]
    evidence = next(e for e in a.evidence_state.events if e.event_id == observation[3][1])
    assert (evidence.actor_id, evidence.kind, evidence.target_id, evidence.facet, evidence.value) == (
        identity("oren"), "witnessed", identity("practice-panel"), "residue", "clear")
    assert evidence.receipt_id == player.contributions[-1]
    assert position(a, "cleaning-cloth") == ("carried_by", a.fixture.player_entity_id)
    changed(a.activity_status("Oren Kesh"))
    changed(a.move("east"))
    remote = a.activity_status("Oren Kesh")
    assert not remote.authoritative_changed and "1 resolved" in remote.message
    changed(a.advance_duration(kind="wait", steps=7))
    assert a.activity_records[0].status == "completed"
    assert a.activity_status("Oren Kesh").message == remote.message
    assert position(a, "cleaning-cloth") == ("carried_by", a.fixture.player_entity_id)
    assert position(a, "cleaning-brush") == ("located_at", identity("work-bench"))
    assert [t.participants for t in a.participation_state.records if t.kind == "recovery"] == [
        (identity("cleaning-brush"),)]
    assert work.selected(a.work_state) == player
    replay(a)


def test_policy_version_rejects_previous_independent_journal(tmp_path):
    a = at_bench(tmp_path)
    envelope = json.loads(a.checkpoint_path.read_text())
    payload = envelope["payload"]
    payload["profile"]["independent_policy"] = "DEC635-witnessed-maintenance-fresh-alternate-1"
    payload["profile"]["recovery_policy"] = "owner-qualified-drop-at-admitted-place-1"
    envelope["integrity_digest"] = digest(payload)
    a.checkpoint_path.write_text(json.dumps(envelope))
    with pytest.raises(MaterialError, match="binding"):
        ActivityApplication.restore(fixture=a.fixture, checkpoint_path=a.checkpoint_path)
