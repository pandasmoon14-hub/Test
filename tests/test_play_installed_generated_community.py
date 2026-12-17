"""Public terminal entry point for the existing generated community profiles."""
import os
from pathlib import Path
import subprocess
import sys

from astra_runtime.myravant_generated_annex import GeneratedAnnexApplication, create_generated_annex
from astra_runtime.myravant_generated_community import (
    GeneratedCommunityApplication, create_generated_community,
)


def play(options, commands):
    env = dict(os.environ)
    root = str(Path(__file__).resolve().parents[1] / "src")
    env["PYTHONPATH"] = os.pathsep.join((root, env.get("PYTHONPATH", "")))
    return subprocess.run([sys.executable, "-m", "astra_runtime.myravant_terminal", *map(str, options)],
                          input=commands, text=True, capture_output=True, env=env)


def test_public_annex_restart_and_profile_binding(tmp_path):
    path = tmp_path / "annex.json"
    options = ["--locality", "generated-worksite", "--generated-case", "annex",
               "--generated-seed", 17, "--generated-scale", 2,
               "--annex-exposed", "--annex-local-brush"]
    first = play([*options, "--checkpoint", path], "wait\nwait\nsave\nexit\n")
    assert first.returncode == 0, first.stderr
    fixture = create_generated_annex(seed=17, scale=2, exposed=True, local_brush=True)
    before = GeneratedAnnexApplication.restore(fixture=fixture, checkpoint_path=path)
    prefix = before.journal
    second = play([*options, "--load", path], "wait\nsave\nexit\n")
    assert second.returncode == 0 and "Recorded sightings" in second.stdout
    after = GeneratedAnnexApplication.restore(fixture=fixture, checkpoint_path=path)
    assert after.journal[:len(prefix)] == prefix
    assert after.runtime_state.logical_time_state.logical_position == 3
    wrong = play([*options[:-1], "--load", path], "exit\n")
    assert wrong.returncode == 2 and "restore" in wrong.stderr.lower()


def test_public_community_and_invalid_annex_options(tmp_path):
    path = tmp_path / "community.json"
    options = ["--locality", "generated-worksite", "--generated-case", "community",
               "--generated-seed", 6, "--generated-scale", 1]
    first = play([*options, "--checkpoint", path], "wait\nexit\n")
    assert first.returncode == 0, first.stderr
    app = GeneratedCommunityApplication.restore(
        fixture=create_generated_community(seed=6, scale=1), checkpoint_path=path)
    assert app.runtime_state.logical_time_state.logical_position == 1
    invalid = play([*options, "--annex-exposed", "--load", path], "exit\n")
    assert invalid.returncode == 2 and "Annex options require" in invalid.stderr
    invalid_scale = play(["--locality", "generated-worksite", "--generated-case", "community",
                          "--checkpoint", tmp_path / "invalid.json"], "exit\n")
    assert invalid_scale.returncode == 2
