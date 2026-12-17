"""Generated annex conditions use the existing material and activity owners."""
from dataclasses import replace

import pytest

from astra_runtime.domain.persistent_world_water_cleaning import total_residue, total_water
from astra_runtime.myravant_generated_annex import GeneratedAnnexApplication as App, create_generated_annex


def conserved(app):
    return (total_water(app.water_state) + sum(dict(app.environment_state.evaporated).values()),
            total_residue(app.water_state) + sum(dict(app.environment_state.deposits).values()))


def advance(app):
    result = app.wait()
    assert result.authoritative_changed and result.failure_class is None
    for actor in app.fixture.actor_order:
        assert sum(t.actor_id == actor and t.status in {"active", "paused", "blocked"}
                   for t in app.participation_state.records) <= 1


@pytest.mark.parametrize("exposed,brush,status,methods", [
    (False, False, "withdrawn", [("wipe", "completed"), ("joining frame", "withdrawn")]),
    (True, False, "withdrawn", [("wipe", "withdrawn")]),
    (True, True, "completed", [("wipe", "withdrawn"), ("scrub", "completed"),
                              ("joining frame", "externally_satisfied"),
                              ("drop", "completed"), ("drop", "completed")]),
])
def test_generated_annex_conditions_restore(tmp_path, exposed, brush, status, methods):
    fixture = create_generated_annex(seed=17, scale=2, exposed=exposed, local_brush=brush)
    path = tmp_path / "annex.json"
    app = App.new(fixture=fixture, checkpoint_path=path)
    stock = conserved(app)
    assert not app.activity_records
    for _ in range(5):
        advance(app)
        assert conserved(app) == stock
    app.save()
    resumed = App.restore(fixture=fixture, checkpoint_path=path)
    assert resumed.authoritative_digest() == app.authoritative_digest()
    for _ in range(9):
        advance(app)
        advance(resumed)
        assert resumed.authoritative_digest() == app.authoritative_digest()
        assert conserved(app) == stock
    record = next(r for r in app.activity_records if r.program_key == "annex upkeep")
    tasks = {t.task_id: t for t in app.participation_state.records}
    assert record.status == status
    assert [(tasks[t].method, tasks[t].status) for t in record.task_ids] == methods
    assert len(set(record.task_ids)) == len(record.task_ids)
    assert all(tasks[t].actor_id == record.actor_id for t in record.task_ids)
    if exposed and brush:
        assert tasks[record.task_ids[0]].due_intervals
        assert tasks[record.task_ids[0]].task_id != tasks[record.task_ids[1]].task_id
    with pytest.raises(ValueError):
        App.restore(fixture=create_generated_annex(seed=17, scale=2, exposed=not exposed,
                                                  local_brush=brush), checkpoint_path=path)


def test_annex_bindings_and_validation(tmp_path):
    f = create_generated_annex(seed=6, scale=1)
    other = create_generated_annex(seed=7, scale=3)
    assert f.campaign_id != other.campaign_id
    assert len(other.actor_order) > len(f.actor_order)
    path = tmp_path / "annex.json"
    app = App.new(fixture=f, checkpoint_path=path)
    advance(app)
    app.save()
    with pytest.raises(ValueError):
        App.restore(fixture=other, checkpoint_path=path)
    altered = replace(f, activity_programs=f.activity_programs[:-1])
    with pytest.raises(ValueError):
        App.restore(fixture=altered, checkpoint_path=path)
    for kwargs in ({"exposed": 1}, {"local_brush": 1}, {"seed": True}, {"scale": 0}):
        with pytest.raises(ValueError):
            create_generated_annex(**kwargs)
