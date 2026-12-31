"""A halted owner must not erase a complete but unacknowledged checkpoint."""
from io import StringIO
import json

import pytest

from astra_runtime.domain import persistent_world_component_checkpoint as component
from astra_runtime.domain.persistent_world_water_cleaning import total_residue
from astra_runtime.myravant_generated_locality import LocalityRecipe, build_generated_locality
from astra_runtime.myravant_material_application import MaterialApplication
from astra_runtime.myravant_tarrow_investigation import execute_situated_worksite_request
from astra_runtime.myravant_terminal import run_terminal
from astra_runtime.myravant_water_application import WaterApplication


def _stock(app):
    adhered = dict(app.water_state.adhered)
    return tuple(adhered[app.fixture.resolve_object_reference(name)] for name in ("brush", "tray"))


@pytest.mark.parametrize("command", ["go east", "save"])
def test_directory_appearing_during_play_halts_without_acknowledgment(tmp_path, command):
    path = tmp_path / "play.json"
    app = MaterialApplication.new(fixture=MaterialApplication.default_fixture(), checkpoint_path=path)
    before = app.authoritative_digest()
    path.mkdir()
    output = StringIO()
    commands = StringIO(f"{command}\nwait\nsave\nexit\n")
    with pytest.raises(SystemExit) as closed:
        run_terminal(app, input_stream=commands, output_stream=output)
    assert closed.value.code == 3
    assert commands.read() == "wait\nsave\nexit\n"
    assert "restart" in output.getvalue().lower()
    assert "Checkpoint written" not in output.getvalue()
    assert "You move" not in output.getvalue()
    assert app.authoritative_digest() == before and not app.journal
    assert app.save().failure_class == app.wait().failure_class == "material_session_halted"
    assert path.is_dir() and not list(path.iterdir())


@pytest.mark.parametrize("after_replace", [False, True])
def test_save_after_failed_collection_cannot_reverse_or_duplicate_it(
    tmp_path, monkeypatch, after_replace,
):
    path = tmp_path / "supply.json"
    recipe = LocalityRecipe("drying", 0, scale_level=1)
    app, _ = build_generated_locality(recipe, path)
    # Carry real stock to the annex and return to the tray with the residue.
    run_terminal(
        app, output_stream=StringIO(), specialized_router=execute_situated_worksite_request,
        input_stream=StringIO(
            "go east\ntake basin\ntake cloth\ntake brush\ngo east\n"
            "soak cloth from basin\nscrub wing 1 panel using brush\n"
            "go west\ngo west\ngo west\nexit\n"
        ),
    )
    assert len(app.intervals) == 10 and _stock(app) == (2, 0)
    original = component._replace_checkpoint_durably
    surviving = []

    def interrupt_collection(source, destination):
        latest = json.loads(source.read_bytes())["payload"]["journal"][-1]
        if surviving or latest["args"] != ["collect", "brush", "tray"]:
            return original(source, destination)
        if after_replace:
            original(source, destination)
        surviving.append(path.read_bytes())
        raise OSError("lost acknowledgment")

    output = StringIO()
    commands = StringIO("collect residue from brush into tray\nwait\nsave\nexit\n")
    with monkeypatch.context() as patch:
        patch.setattr(component, "_replace_checkpoint_durably", interrupt_collection)
        with pytest.raises(SystemExit) as closed:
            run_terminal(
                app, output_stream=output, specialized_router=execute_situated_worksite_request,
                input_stream=commands,
            )
    assert commands.read() == "wait\nsave\nexit\n"
    assert surviving == [path.read_bytes()]
    assert "Collect: Brush to Tray" not in output.getvalue()
    assert "Checkpoint written" not in output.getvalue()
    assert "restart" in output.getvalue().lower()
    assert closed.value.code == 3
    assert _stock(app) == (2, 0) and len(app.intervals) == 10
    for refused in (app.wait(), app.save()):
        assert refused.failure_class == "material_session_halted"
        assert not refused.authoritative_changed and not refused.checkpoint_digest
    assert surviving == [path.read_bytes()]

    resumed = recipe.application_type.restore(fixture=app.fixture, checkpoint_path=path)
    assert _stock(resumed) == ((0, 2) if after_replace else (2, 0))
    assert len(resumed.intervals) == 10 + after_replace
    retry = resumed.water("collect", "brush", "tray")
    assert retry.authoritative_changed is (not after_replace)
    assert len(resumed.intervals) == 11 and _stock(resumed) == (0, 2)
    assert total_residue(resumed.water_state) == total_residue(app.water_state)
    assert sum(entry["args"] == ["collect", "brush", "tray"] for entry in resumed.journal) == 1
    assert resumed.save().checkpoint_digest
    final = recipe.application_type.restore(fixture=app.fixture, checkpoint_path=path)
    assert final.journal == resumed.journal and final.authoritative_digest() == resumed.authoritative_digest()


def test_failed_explicit_save_also_halts_future_writes(tmp_path, monkeypatch):
    path = tmp_path / "material.json"
    app = MaterialApplication.new(fixture=MaterialApplication.default_fixture(), checkpoint_path=path)
    assert app.wait().authoritative_changed
    prior = path.read_bytes()

    def fail(source, destination):
        raise OSError("unavailable storage")

    output = StringIO()
    with monkeypatch.context() as patch:
        patch.setattr(component, "_replace_checkpoint_durably", fail)
        with pytest.raises(SystemExit) as closed:
            run_terminal(
                app, input_stream=StringIO("save\nwait\nsave\nexit\n"), output_stream=output,
            )
        assert closed.value.code == 3
    assert "Checkpoint written" not in output.getvalue()
    assert "Time passes" not in output.getvalue()
    assert app.save().failure_class == app.wait().failure_class == "material_session_halted"
    assert path.read_bytes() == prior
    restored = MaterialApplication.restore(fixture=app.fixture, checkpoint_path=path)
    assert restored.wait().authoritative_changed and restored.save().checkpoint_digest


def test_actor_execution_cannot_issue_receipts_after_durability_failure(tmp_path, monkeypatch):
    path = tmp_path / "workshop.json"
    app = WaterApplication.new(fixture=WaterApplication.default_fixture(), checkpoint_path=path)
    for direction in ("south", "west", "west", "west"):
        assert app.move(direction).authoritative_changed
    for item in ("repair board", "cleaning cloth"):
        assert app.pickup(item).authoritative_changed
    before = app.authoritative_digest()
    actor = app.fixture.player_entity_id

    def fail(source, destination):
        raise OSError("storage failed")

    with monkeypatch.context() as patch:
        patch.setattr(component, "_replace_checkpoint_durably", fail)
        assert app.wait().failure_class == "material_checkpoint_write_failed"

    for result in (
        app.material_for_actor(actor, "put_on", "repair board", "workroom bench"),
        app.water_for_actor(actor, "soak", "wash bucket", "cleaning cloth"),
    ):
        assert result.failure_class == "material_session_halted"
        assert not result.receipt_id and not result.authoritative_changed
    assert app.authoritative_digest() == before
    restored = WaterApplication.restore(fixture=app.fixture, checkpoint_path=path)
    assert restored.authoritative_digest() == before
    assert restored.material("put_on", "repair board", "workroom bench").authoritative_changed
    assert restored.water("soak", "wash bucket", "cleaning cloth").authoritative_changed
