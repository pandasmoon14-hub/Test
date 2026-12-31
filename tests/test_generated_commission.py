"""Two-annex commission: actual custody, independent work and replay."""
from pathlib import Path
import json
import os
import shutil
import subprocess
import sys

import pytest

from astra_runtime.domain.persistent_world_material import placement
from astra_runtime.domain.persistent_world_water_cleaning import total_water, total_residue
from astra_runtime.myravant_generated_annex import GeneratedAnnexApplication as App
from astra_runtime.myravant_generated_commission import create_generated_commission


def stock(app):
    return (total_water(app.water_state) + sum(dict(app.environment_state.evaporated).values()),
            total_residue(app.water_state) + sum(dict(app.environment_state.deposits).values()))


def advance(app, method, *args):
    result = getattr(app, method)(*args)
    assert result.authoritative_changed and not result.failure_class, result.message
    for actor in app.fixture.actor_order:
        assert sum(t.actor_id == actor and t.status in {"active", "paused", "blocked"}
                   for t in app.participation_state.records) <= 1


@pytest.mark.parametrize("seed,exposed", [(17, True), (6, False)])
def test_transfer_absence_and_restore(tmp_path, seed, exposed):
    fixture = create_generated_commission(seed=seed, exposed=exposed)
    path = tmp_path / "commission.json"
    app = App.new(fixture=fixture, checkpoint_path=path)
    initial = stock(app)
    brush = fixture.resolve_object_reference("brush")
    for method, args in [
        ("move", ("east",)), ("move", ("east",)), ("pickup", ("brush",)),
        ("move", ("west",)), ("move", ("west",)), ("move", ("south",)),
        ("drop", ("brush",)),
    ]:
        advance(app, method, *args)
        assert stock(app) == initial
    assert placement(app.state.representation, brush).relation_type == "located_at"
    for _ in range(3):
        advance(app, "wait")
    app.save()
    resumed = App.restore(fixture=fixture, checkpoint_path=path)
    assert resumed.authoritative_digest() == app.authoritative_digest()
    prefix = app.journal
    for _ in range(15):
        advance(app, "wait")
        advance(resumed, "wait")
        assert stock(app) == stock(resumed) == initial
        assert resumed.authoritative_digest() == app.authoritative_digest()
    assert resumed.journal[:len(prefix)] == prefix
    tasks = {t.task_id: t for t in app.participation_state.records}
    second = next(r for r in app.activity_records if r.program_key == "second annex upkeep")
    assert any(tasks[t].method == "scrub" and tasks[t].status == "completed"
               for t in second.task_ids)
    assert second.status == "withdrawn"  # shared frame unavailable after the scrub
    assert any(r.status == "completed" for r in app.activity_records)
    with pytest.raises(ValueError):
        App.restore(fixture=create_generated_commission(seed=seed, exposed=not exposed),
                    checkpoint_path=path)


def test_visible_work_is_local_and_current():
    app = App.new(fixture=create_generated_commission(seed=17, exposed=True))
    advance(app, "move", "east")
    advance(app, "wait")
    advance(app, "wait")
    scene = app.look().view.description
    assert "Just observed: Jun wiped Panel A" in scene
    assert "Wing 1 Worker" not in scene
    advance(app, "wait")
    advance(app, "move", "west")
    assert "Just observed:" not in app.look().view.description


def test_installed_commission_resume(tmp_path):
    path = tmp_path / "play.json"
    root = Path(__file__).resolve().parents[1]
    env = dict(os.environ, PYTHONPATH=str(root / "src"))
    base = [sys.executable, "-m", "astra_runtime.myravant_generated_commission",
            "--seed", "17", "--exposed"]
    first = subprocess.run([*base, "--checkpoint", str(path)],
        input="go east\nwait\nwait\nlook\nsave\nexit\n", text=True,
        capture_output=True, env=env, timeout=90)
    assert first.returncode == 0, first.stderr
    assert "Just observed: Jun wiped Panel A" in first.stdout
    fixture = create_generated_commission(seed=17, exposed=True)
    before = App.restore(fixture=fixture, checkpoint_path=path)
    resumed = subprocess.run([*base, "--load", str(path)],
        input="go east\ntake brush\ngo west\ngo west\ngo south\ndrop brush\n"
              + "wait\n" * 4 + "save\nexit\n",
        text=True, capture_output=True, env=env, timeout=90)
    assert resumed.returncode == 0, resumed.stderr
    assert "You drop the Brush." in resumed.stdout
    after = App.restore(fixture=fixture, checkpoint_path=path)
    assert after.journal[:len(before.journal)] == before.journal
    assert stock(after) == stock(before)


def test_public_launcher_commission_preserves_custody_and_rejects_wrong_profile(tmp_path):
    launcher = shutil.which("myravant-play")
    assert launcher
    path = tmp_path / "commission.json"
    trace = tmp_path / "first.jsonl"
    flags = [launcher, "--locality", "generated-worksite", "--generated-case", "commission",
             "--generated-scale", "2", "--generated-seed", "17", "--annex-exposed"]
    fixture = create_generated_commission(seed=17, exposed=True)
    brush = fixture.resolve_object_reference("brush")

    def play(args, commands="exit\n"):
        return subprocess.run(args, input=commands, text=True, capture_output=True, timeout=120)

    for invalid in ([*flags, "--annex-local-brush"], [*flags[:-4], "3"]):
        assert play([*invalid, "--checkpoint", str(path)]).returncode == 2
        assert not path.exists()
    first = play([*flags, "--checkpoint", str(path), "--trace", str(trace)],
                 "take brush\ngo east\ngo east\ntake brush\ngo west\nsave\nexit\n")
    assert first.returncode == 0, first.stderr
    rows = [json.loads(line) for line in trace.read_text(encoding="utf-8").splitlines()]
    assert rows[-1]["evidence_complete"]
    attempts = [r for r in rows if r.get("raw_player_input", "").strip() == "take brush"]
    assert len(attempts) == 2 and attempts[0]["failure_class"]
    assert attempts[0]["pre_state_digest"] == attempts[0]["post_state_digest"]
    assert attempts[1]["authoritative_changed"]
    held = App.restore(fixture=fixture, checkpoint_path=path)
    assert placement(held.state.representation, brush).object_entity_id == fixture.player_entity_id
    assert not next(r for r in held.activity_records if r.program_key == "second annex upkeep").task_ids
    prefix = path.read_bytes()
    for invalid in ([*flags, "--checkpoint", str(path)],
                    [*flags[:-1], "--load", str(path)],
                    [*flags, "--load", str(path), "--trace", str(path)]):
        assert play(invalid).returncode == 2
        assert path.read_bytes() == prefix
    second = play([*flags, "--load", str(path)],
                  "go west\ngo south\ndrop brush\n" + "wait\n" * 12 + "look\nsave\nexit\n")
    assert second.returncode == 0, second.stderr
    resumed = App.restore(fixture=fixture, checkpoint_path=path)
    assert resumed.journal[:len(held.journal)] == held.journal
    assert stock(resumed) == stock(held)
    worker = next(r for r in resumed.activity_records if r.program_key == "second annex upkeep")
    jobs = [t for t in resumed.participation_state.records if t.task_id in worker.task_ids]
    assert len([t for t in jobs if t.method == "scrub" and t.status == "completed"
                and t.actor_id == worker.actor_id and brush in t.participants]) == 1
