"""Trace output must never append evidence to a restored or future save."""

import io
import json
import sys
from pathlib import Path

import pytest

from astra_runtime.myravant_terminal import main
from astra_runtime.myravant_vsm14_application import MyravantVSM14Application


def _launch(monkeypatch, capsys, *args, commands="save\nexit\n"):
    monkeypatch.setattr(sys, "stdin", io.StringIO(commands))
    status = main([*map(str, args), "--repository-sha", "a" * 40])
    return status, capsys.readouterr()


def _symlink(link, target):
    try:
        link.symlink_to(target)
    except OSError as exc:
        if getattr(exc, "winerror", None) == 1314:
            pytest.skip("Windows requires permission to create symbolic links")
        raise


@pytest.mark.parametrize("flag", ["--load", "--checkpoint"])
def test_directory_as_save_file_refused_before_play(tmp_path, monkeypatch, capsys, flag):
    trace = tmp_path / "observed.jsonl"
    status, output = _launch(
        monkeypatch, capsys, "--locality", "tarrow-material", flag, tmp_path,
        "--trace", trace, commands="go east\nsave\nexit\n",
    )
    assert status == 2 and not output.out
    assert "checkpoint" in output.err.lower() and "file" in output.err.lower()
    assert not list(tmp_path.iterdir())


@pytest.mark.parametrize("profile", ["tarrow-material", "generated-worksite"])
def test_missing_source_does_not_start_another_campaign(
    tmp_path, monkeypatch, capsys, profile,
):
    status, output = _launch(
        monkeypatch, capsys, "--locality", profile, "--load", tmp_path / "missing.json",
        "--checkpoint", tmp_path / "new.json", "--trace", tmp_path / "observed.jsonl",
    )
    assert status == 2 and not output.out
    assert "Unable to restore checkpoint" in output.err
    assert not list(tmp_path.iterdir())


@pytest.mark.parametrize("protected", ["source", "destination"])
@pytest.mark.parametrize("alias", ["direct", "symlink", "hardlink"])
def test_trace_refused_before_play_preserves_both_saves(
    tmp_path, monkeypatch, capsys, protected, alias,
):
    source = tmp_path / "initial.json"
    destination = tmp_path / "continued.json"
    app = MyravantVSM14Application.new(checkpoint_path=source)
    app.save()
    assert app.move("south").authoritative_changed
    app.checkpoint_path = destination
    app.save()
    before = source.read_bytes(), destination.read_bytes()
    assert before[0] != before[1]

    path = source if protected == "source" else destination
    trace = tmp_path / "evidence.jsonl"
    if alias == "direct":
        trace = path
    elif alias == "symlink":
        _symlink(trace, path)
    else:
        trace.hardlink_to(path)

    status, output = _launch(
        monkeypatch, capsys, "--load", source, "--checkpoint", destination, "--trace", trace,
    )
    assert (source.read_bytes(), destination.read_bytes()) == before
    assert trace.samefile(path)
    assert status == 2 and not output.out
    assert "Trace path and checkpoint path must be different files" in output.err


def test_restore_source_alias_refused_without_creating_destination(tmp_path, monkeypatch, capsys):
    source = tmp_path / "initial.json"
    destination = tmp_path / "continued.json"
    MyravantVSM14Application.new(checkpoint_path=source).save()
    before = source.read_bytes()
    status, output = _launch(
        monkeypatch, capsys, "--load", source, "--checkpoint", destination, "--trace", source,
    )
    assert status == 2 and not output.out
    assert source.read_bytes() == before and not destination.exists()


def test_unresolvable_trace_link_refused_before_writing(tmp_path, monkeypatch, capsys):
    destination = tmp_path / "future.json"
    trace = tmp_path / "loop.jsonl"
    _symlink(trace, trace)
    status, output = _launch(monkeypatch, capsys, "--checkpoint", destination, "--trace", trace)
    assert status == 2 and not output.out
    assert "Unable to verify separate trace and checkpoint paths" in output.err
    assert not destination.exists()


@pytest.mark.parametrize("profile", [
    ("--development-body", "low-frame"),
    ("--locality", "generated-worksite"),
    ("--locality", "tarrow-investigation", "--investigation-case", "neutral-contended",
     "--prepare-investigation"),
])
def test_dangling_trace_link_refused_before_checkpoint_creation(
    tmp_path, monkeypatch, capsys, profile,
):
    destination = tmp_path / "future.json"
    trace = tmp_path / "evidence.jsonl"
    _symlink(trace, destination)
    status, output = _launch(
        monkeypatch, capsys, *profile, "--checkpoint", destination, "--trace", trace,
    )
    assert status == 2 and not output.out
    assert "Trace path and checkpoint path must be different files" in output.err
    assert not destination.exists() and trace.is_symlink()


def test_distinct_trace_continues_to_a_new_restorable_save(tmp_path, monkeypatch, capsys):
    source = tmp_path / "initial.json"
    destination = tmp_path / "continued.json"
    trace = tmp_path / "evidence.jsonl"
    app = MyravantVSM14Application.new(checkpoint_path=source)
    app.save()
    before = source.read_bytes()
    status, output = _launch(
        monkeypatch, capsys, "--load", source, "--checkpoint", destination, "--trace", trace,
        commands="move south\nsave\nexit\n",
    )
    assert status == 0 and not output.err
    assert source.read_bytes() == before
    restored = MyravantVSM14Application.restore(checkpoint_path=destination)
    assert restored.current_place_id() != app.current_place_id()
    records = [json.loads(line) for line in trace.read_text(encoding="utf-8").splitlines()]
    assert records[0]["restore_performed"]
    assert records[-1]["evidence_complete"]
    assert records[-1]["final_state_digest"] == restored.authoritative_digest()


def test_unavailable_distinct_trace_does_not_prevent_save(tmp_path, monkeypatch, capsys):
    invalid_parent = tmp_path / "file"
    invalid_parent.write_bytes(b"unchanged")
    destination = tmp_path / "future.json"
    status, output = _launch(
        monkeypatch, capsys, "--checkpoint", destination, "--trace", invalid_parent / "trace",
    )
    assert status == 0 and "Checkpoint written." in output.out
    assert "Trace evidence unavailable" in output.err
    assert invalid_parent.read_bytes() == b"unchanged" and destination.is_file()


@pytest.mark.parametrize("protected", ["source", "destination"])
def test_trace_retargeted_at_append_is_disabled_without_changing_saves(
    tmp_path, monkeypatch, capsys, protected,
):
    source = tmp_path / "initial.json"
    destination = tmp_path / "continued.json"
    trace = tmp_path / "evidence.jsonl"
    MyravantVSM14Application.new(checkpoint_path=source).save()
    path = source if protected == "source" else destination
    original_open = Path.open
    before = []

    def retarget_on_append(self, mode="r", *args, **kwargs):
        if self == trace and mode == "a" and trace.exists() and not before:
            # The header was written and the player has saved to the new path.
            before.append((source.read_bytes(), destination.read_bytes()))
            trace.unlink()
            trace.hardlink_to(path)
        return original_open(self, mode, *args, **kwargs)

    monkeypatch.setattr(Path, "open", retarget_on_append)
    status, output = _launch(
        monkeypatch, capsys, "--load", source, "--checkpoint", destination, "--trace", trace,
    )
    assert before == [(source.read_bytes(), destination.read_bytes())]
    assert status == 0 and "Checkpoint written." in output.out
    assert "Trace evidence incomplete" in output.err


@pytest.mark.parametrize("redirect_at", ["interaction", "exit"])
def test_automatic_recovery_save_is_protected_after_creation(
    tmp_path, monkeypatch, capsys, redirect_at,
):
    monkeypatch.setenv("MYRAVANT_SAVE_DIR", str(tmp_path))
    trace = tmp_path / "session.jsonl"
    original_open = Path.open
    before = []
    appends_after_save = 0

    def retarget(self, mode="r", *args, **kwargs):
        nonlocal appends_after_save
        if self == trace and mode == "a" and trace.exists():
            save, = tmp_path.glob("session-*.json")
            appends_after_save += 1
            if appends_after_save == (1 if redirect_at == "interaction" else 2):
                before.append(save.read_bytes())
                trace.unlink()
                trace.hardlink_to(save)
        return original_open(self, mode, *args, **kwargs)

    monkeypatch.setattr(Path, "open", retarget)
    status, output = _launch(monkeypatch, capsys, "--trace", trace, commands="move south\nexit\n")
    save, = tmp_path.glob("session-*.json")
    assert before == [save.read_bytes()]
    assert status == 0 and "Trace evidence incomplete" in output.err
    assert "Recovery checkpoint" in output.out
    restored = MyravantVSM14Application.restore(checkpoint_path=save)
    assert restored.current_place_id() != MyravantVSM14Application.new().current_place_id()
