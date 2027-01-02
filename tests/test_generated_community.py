"""Generated DEC635 worksite integration over the existing runtime owners."""
from dataclasses import replace
from pathlib import Path
import os
import subprocess
import sys

import pytest

from astra_runtime.domain.persistent_world_material import placement
from astra_runtime.domain.persistent_world_water_cleaning import total_residue, total_water
from astra_runtime.myravant_generated_community import (
    GeneratedCommunityApplication as App, create_generated_community,
)


def changed(result):
    assert result.authoritative_changed, result.message
    assert result.failure_class is None


def named(fixture, name):
    return next(p.entity_id for p in (*fixture.object_presentations, *fixture.actor_presentations)
                if p.name == name)


def conserved(app):
    return (total_water(app.water_state) + sum(dict(app.environment_state.evaporated).values()),
            total_residue(app.water_state) + sum(dict(app.environment_state.deposits).values()))


def assert_one_selected(app):
    for actor in app.fixture.actor_order:
        assert sum(t.actor_id == actor and t.status in {"active", "paused", "blocked"}
                   for t in app.participation_state.records) <= 1


@pytest.mark.parametrize("seed,scale", [(6, 1), (7, 2)])
def test_generated_disruption_adaptation_restore(tmp_path, seed, scale):
    fixture = create_generated_community(seed=seed, scale=scale)
    path = tmp_path / "community.json"
    app = App.new(fixture=fixture, checkpoint_path=path)
    stock = conserved(app)
    changed(app.move("east"))
    changed(app.pickup("Brush"))
    assert placement(app.state.representation, named(fixture, "Brush")).object_entity_id == fixture.player_entity_id
    ids = {r.actor_id: r.activity_id for r in app.activity_records}
    assert len(ids) == 2
    for _ in range(5):
        changed(app.wait())
        assert_one_selected(app)
    app.save()
    resumed = App.restore(fixture=fixture, checkpoint_path=path)
    assert resumed.authoritative_digest() == app.authoritative_digest()
    assert resumed.activity_records == app.activity_records
    assert resumed.evidence_state == app.evidence_state
    for _ in range(12):
        changed(app.wait())
        changed(resumed.wait())
        assert_one_selected(app)
    assert resumed.authoritative_digest() == app.authoritative_digest()
    assert conserved(app) == stock
    assert {r.actor_id: r.activity_id for r in app.activity_records} == ids
    jun = named(fixture, "Jun")
    record = next(r for r in app.activity_records if r.actor_id == jun)
    tasks = [t for t in app.participation_state.records if t.task_id in record.task_ids]
    assert record.status == "completed"
    assert [(t.method, t.status) for t in tasks[:2]] == [
        ("scrub", "withdrawn"), ("wipe", "completed")]
    assert tasks[0].blocked_due == app.actor_profile(jun).blocked_limit
    assert tasks[0].task_id != tasks[1].task_id
    assert [t.kind for t in tasks[2:]] == ["assembly", "recovery"]
    assert next(r for r in app.activity_records if r.actor_id != jun).status == "withdrawn"
    assert placement(app.state.representation, named(fixture, "Brush")).object_entity_id == fixture.player_entity_id


def test_generated_ordinary_and_distinct_bindings(tmp_path):
    fixture = create_generated_community(seed=10, scale=1)
    other = create_generated_community(seed=11, scale=2)
    assert fixture.campaign_id != other.campaign_id
    app = App.new(fixture=fixture, checkpoint_path=tmp_path / "ordinary.json")
    stock = conserved(app)
    assert not app.activity_records
    for _ in range(15):
        changed(app.wait())
        assert_one_selected(app)
    assert any(r.status == "completed" for r in app.activity_records)
    assert conserved(app) == stock
    app.save()
    with pytest.raises(ValueError):
        App.restore(fixture=other, checkpoint_path=app.checkpoint_path)
    altered = replace(fixture, activity_programs=tuple(reversed(fixture.activity_programs)))
    with pytest.raises(ValueError):
        App.restore(fixture=altered, checkpoint_path=app.checkpoint_path)


def test_terminal_save_and_resume(tmp_path):
    path = tmp_path / "terminal.json"
    env = {**os.environ, "PYTHONPATH": str(Path(__file__).resolve().parents[1] / "src")}
    command = [sys.executable, "-m", "astra_runtime.myravant_generated_community",
               "--seed", "6", "--scale", "1"]
    first = subprocess.run([*command, "--checkpoint", str(path)],
                           input="go east\npick up brush\nwait\nsave\nexit\n",
                           capture_output=True, text=True, env=env, timeout=60)
    assert first.returncode == 0, first.stderr
    assert path.exists()
    resumed = subprocess.run([*command, "--load", str(path)], input="wait\nsave\nexit\n",
                             capture_output=True, text=True, env=env, timeout=60)
    assert resumed.returncode == 0, resumed.stderr
    collision = subprocess.run([*command, "--checkpoint", str(path)], input="",
                               capture_output=True, text=True, env=env, timeout=60)
    assert collision.returncode == 2
    assert "--load" in collision.stderr
