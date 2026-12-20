"""Public generated community entry, evidence rendering and restart."""
import os
from pathlib import Path
import subprocess
import sys

import pytest

from astra_runtime.myravant_generated_annex import (
    GeneratedAnnexApplication, create_generated_annex,
)
from astra_runtime.domain.persistent_world_water_cleaning import total_water, total_residue


def play(args, commands):
    root = Path(__file__).resolve().parents[1]
    env = dict(os.environ, PYTHONPATH=str(root / "src"))
    return subprocess.run(
        [sys.executable, "-m", "astra_runtime.myravant_terminal", *map(str, args)],
        input=commands, text=True, capture_output=True, env=env, timeout=90,
    )


@pytest.mark.parametrize("exposed,brush", [(False, False), (True, True)])
def test_installed_annex_scene_and_restart(tmp_path, exposed, brush):
    path = tmp_path / "community.json"
    fixture = create_generated_annex(seed=17, scale=2, exposed=exposed, local_brush=brush)
    options = ["--locality", "generated-worksite", "--generated-case", "annex",
               "--generated-seed", "17", "--generated-scale", "2"]
    if exposed:
        options.append("--annex-exposed")
    if brush:
        options.append("--annex-local-brush")
    first = play([*options, "--checkpoint", path],
                 "go east\nlook\nask Jun about activity\nwait\nsave\nexit\n")
    assert first.returncode == 0, first.stderr
    assert "Visible conditions:" in first.stdout
    assert "Nearby conversation:" in first.stdout
    assert "Checkpoint written." in first.stdout
    app = GeneratedAnnexApplication.restore(fixture=fixture, checkpoint_path=path)
    before = app.authoritative_digest()
    journal = app.journal
    water = total_water(app.water_state) + sum(dict(app.environment_state.evaporated).values())
    residue = total_residue(app.water_state) + sum(dict(app.environment_state.deposits).values())
    resumed = play([*options, "--load", path], "wait\nlook\nsave\nexit\n")
    assert resumed.returncode == 0, resumed.stderr
    assert "Checkpoint written." in resumed.stdout
    final = GeneratedAnnexApplication.restore(fixture=fixture, checkpoint_path=path)
    assert final.authoritative_digest() != before
    assert final.journal[:len(journal)] == journal
    assert total_water(final.water_state) + sum(dict(final.environment_state.evaporated).values()) == water
    assert total_residue(final.water_state) + sum(dict(final.environment_state.deposits).values()) == residue
    wrong = [arg for arg in options if arg != "--annex-exposed"]
    if not exposed:
        wrong.append("--annex-exposed")
    rejected = play([*wrong, "--load", path], "exit\n")
    assert rejected.returncode == 2
    assert "Unable to restore checkpoint" in rejected.stderr


def test_community_entry_and_invalid_options(tmp_path):
    result = play(["--locality", "generated-worksite", "--generated-case", "community",
                   "--generated-scale", "1", "--checkpoint", tmp_path / "community.json"],
                  "go east\nlook\nexit\n")
    assert result.returncode == 0, result.stderr
    assert "Generated noncanonical community" in result.stdout
    bad = play(["--locality", "generated-worksite", "--generated-case", "annex",
                "--checkpoint", tmp_path / "invalid.json"], "exit\n")
    assert bad.returncode == 2
    assert not (tmp_path / "invalid.json").exists()
    bad = play(["--annex-exposed"], "exit\n")
    assert bad.returncode == 2


def test_existing_checkpoint_is_not_overwritten(tmp_path):
    path = tmp_path / "existing.json"
    path.write_text("keep this checkpoint")
    result = play(["--locality", "generated-worksite", "--generated-case", "annex",
                   "--generated-scale", "1", "--checkpoint", path], "exit\n")
    assert result.returncode == 2
    assert path.read_text() == "keep this checkpoint"


def test_scene_changes_are_witnessed_and_survive_restore(tmp_path):
    fixture = create_generated_annex(seed=17, scale=2, exposed=True, local_brush=True)
    path = tmp_path / "scene.json"
    app = GeneratedAnnexApplication.new(fixture=fixture, checkpoint_path=path)
    app.move("east")
    initial = app.look().view.description
    assert "Panel A has visible residue." in initial
    for _ in range(5):
        app.wait()
    scene = app.look().view.description
    assert "Panel A: residue was present" in scene
    assert "now clear" in scene
    assert "objective" not in scene and "private" not in scene
    app.save()
    restored = GeneratedAnnexApplication.restore(fixture=fixture, checkpoint_path=path)
    assert restored.look().view.description == scene


def test_scene_does_not_render_in_darkness(monkeypatch):
    from astra_runtime import myravant_actor_knowledge as knowledge
    fixture = create_generated_annex(seed=17, scale=1)
    app = GeneratedAnnexApplication.new(fixture=fixture)
    app.move("east")
    app.look()
    monkeypatch.setattr(knowledge, "_lit", lambda *_: False)
    scene = app.look().view.description
    assert "Visible conditions:" not in scene
    assert "Observed changes:" not in scene
    assert "Nearby conversation:" not in scene
