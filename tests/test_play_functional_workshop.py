"""Installed P01 exercises. Inspect visible opportunities and then use real owners."""
import json

import pytest

from astra_runtime.domain.persistent_world_material import active_effects, placement, role
from astra_runtime.domain.persistent_world_water_cleaning import total_residue, total_water
from astra_runtime.myravant_tarrow_transformation import create_transformation_fixture
from astra_runtime.myravant_transformation_application import TransformationApplication
from astra_runtime.myravant_water_application import WaterApplication
from tests.test_play_player_intentions import play, no_change


WORK = ("--locality", "tarrow-transformation")
YARD = ("go south", "go west")
STAGE = ("take barrier crossbar", "put barrier crossbar on yard work trestle")
BOARD = ("take barrier board", "put barrier board on yard work trestle", "take barrier cord")


def restore(path, **fixture):
    return TransformationApplication.restore(
        fixture=create_transformation_fixture(**fixture), checkpoint_path=path,
    )


def observed(row, *fragments):
    no_change(row)
    assert not row["failure_class"], row["player_visible_output"]
    for fragment in fragments:
        assert fragment.casefold() in row["player_visible_output"].casefold()


def test_inspection_incompatible_fit_and_no_remote_evidence(tmp_path):
    path, _, rows = play(tmp_path, "inspect", WORK, (
        "diagnose barrier crossbar", "tie barrier board to barrier crossbar using barrier cord",
        *YARD, "examine the barrier crossbar", "What can I use on it?",
        "Compare the crossbar with the spare.", "compare crossbar with cleaning brush",
        "Could I refit the crossbar using the alignment tool?",
        "please replace the crossbar with the cleaning brush", "do not refit it with the tool",
        "diagnose barrier", "the barrier crossbar",
    ))
    for i in (0, 1):
        no_change(rows[i])
        assert rows[i]["failure_class"]
        assert not any(term in rows[i]["player_visible_output"].lower()
                       for term in ("unfit", "qualified for barrier", "spare", "alignment tool"))
    observed(rows[5], "unfit", "Alignment Tool", "Barrier Spare", "Yard Work Trestle")
    observed(rows[6], "replacement", "Barrier Spare")
    observed(rows[7], "no compatible")
    observed(rows[8], "carry", "Alignment Tool")
    no_change(rows[10])
    assert rows[10]["parsed_action"] == "intent_non_attempt"
    for i in (9, 11):
        no_change(rows[i])
        assert rows[i]["failure_class"]
    assert rows[11]["failure_class"] == "intent_clarification"
    observed(rows[12], "unfit")
    app = restore(path)
    assert app.transform_state.work is None and not app.transform_state.lineage
    assert len(app.intervals) == 2


def test_repair_interruption_test_and_release_across_restart(tmp_path):
    path, _, first = play(tmp_path, "partial", WORK, (
        *YARD, *STAGE, "please refit the crossbar with the alignment tool", "work on it",
        "take alignment tool", "can I refit the crossbar with it?",
        "work on the crossbar", "pause work on it", "test the crossbar",
    ))
    assert first[4]["authoritative_changed"]
    assert first[5]["failure_class"] == "timed_action_interrupted"
    assert first[5]["authoritative_changed"]
    observed(first[7], "ready")
    observed(first[10], "prepared", "paused", "1/2")
    partial = restore(path)
    assert partial.transform_state.work.stage == 1
    assert len(partial.transform_state.lineage) == 1
    _, _, second = play(tmp_path, "repair", WORK, (
        "resume work on barrier crossbar", "work on it", "test it", *BOARD,
        "tie barrier board to barrier crossbar using barrier cord",
        "test barrier board", "go north", "untie barrier cord", "test barrier board",
        "go north", "go south", "diagnose crossbar",
    ), load=path)
    observed(second[2], "fit")
    observed(second[7], "blocks movement north", "untie Barrier Cord")
    assert second[8]["failure_class"] == "material_passage_obstructed"
    observed(second[10], "not connected")
    assert second[11]["authoritative_changed"] and second[12]["authoritative_changed"]
    observed(second[13], "fit")
    app = restore(path)
    assert app.journal[:len(partial.journal)] == partial.journal
    assert role(app.transform_state, app.transform_profile.old) == "fit"
    assert len(app.transform_state.lineage) == 2
    assert not active_effects(app.state.representation, app.connections, app.material_profile)
    assert app.authoritative_digest() == second[-1]["post_state_digest"]


def test_split_resource_replacement_and_independent_spacer_join(tmp_path):
    flags = (*WORK, "--transformation-case", "split-spare")
    path, _, rows = play(tmp_path, "replace", flags, (
        *YARD, "diagnose crossbar", "compare crossbar with spare", *STAGE,
        "go west", "go west", "look", "take barrier spare", "go east", "go east",
        "can I replace the crossbar with the spare?", "replace the crossbar with the spare",
        "work on it", "work on it", "test the spare",
    ))
    observed(rows[2], "unfit", "refit")
    assert "Barrier Spare" not in rows[2]["player_visible_output"]
    no_change(rows[3])
    assert rows[3]["failure_class"] == "intent_context_blocked"
    observed(rows[12], "ready")
    observed(rows[16], "replacement installed")
    fixture = {"spare_at": "work-bench"}
    a = restore(path, **fixture)
    p = a.transform_profile
    assert placement(a.state.representation, p.old).object_entity_id == a.fixture.player_entity_id
    assert placement(a.state.representation, p.spare).object_entity_id == p.trestle
    _, _, reuse = play(tmp_path, "reuse", flags, (
        *BOARD, "tie barrier board to barrier spare using barrier cord", "test barrier spare",
        "take alignment tool", "go west", "go west", "diagnose crossbar",
        "repurpose the crossbar with the alignment tool", "work on it",
        "take repair board", "put repair board on workroom bench",
        "put barrier crossbar on workroom bench", "take repair cord",
        "tie repair board to barrier crossbar using repair cord", "test repair board",
    ), load=path)
    observed(reuse[4], "blocks movement north")
    observed(reuse[8], "repurpose")
    observed(reuse[-1], "connected", "Repair Cord")
    b = restore(path, **fixture)
    assert len(b.transform_state.lineage) == 3
    assert role(b.transform_state, p.old) == "spacer"
    assert {(c.left, c.right) for c in b.connections} == {
        (p.repair_board, p.old), (p.barrier_board, p.spare)}
    assert {e.entity_id for e in b.state.representation.entities} == {
        e.entity_id for e in a.state.representation.entities}


def test_actor_work_remains_actor_local(tmp_path):
    path, _, rows = play(tmp_path, "assistant", WORK, (
        *YARD, *STAGE, "please ask Tali to refit the crossbar using the alignment tool",
        "work on the crossbar", "wait", "go east", "inspect transformation",
        "go west", "inspect transformation", "test barrier crossbar",
    ))
    assert rows[4]["authoritative_changed"]
    no_change(rows[5])
    assert rows[5]["failure_class"]
    no_change(rows[8])
    assert rows[8]["failure_class"] == "transformation_status_unavailable"
    assert "fit" not in rows[8]["player_visible_output"].lower()
    observed(rows[10], "Tali", "completed")
    observed(rows[-1], "fit")
    app = restore(path)
    task = app.transform_state.work
    assert task.actor != app.fixture.player_entity_id and task.stage == 2
    assert placement(app.state.representation, task.resource).object_entity_id == task.actor


@pytest.mark.parametrize("case,tool,absent", [
    ("sorting-bay-work", "Alignment Tool", "Barrier Spare"),
    ("workshop-passage-work", "Barrier Spare", "Alignment Tool"),
])
def test_evidence_follows_site_resources(tmp_path, case, tool, absent):
    _, _, rows = play(tmp_path, case, (*WORK, "--transformation-case", case), (
        *YARD, "What's wrong with the crossbar?",
    ))
    observed(rows[-1], "unfit", tool)
    assert absent not in rows[-1]["player_visible_output"]


def test_screen_methods_and_current_support_are_distinct(tmp_path):
    _, _, rows = play(tmp_path, "screen", ("--locality", "tarrow-material"), (
        "go east", "go east", "diagnose screen cloth", "compare screen cloth with screen tie",
        "take screen cloth", "put screen cloth on document box", "take screen cord",
        "tie screen cloth to notice board using screen cord", "test screen cloth",
        "please unfasten screen cord", "test it", "untie screen cord", "test screen cloth",
    ))
    observed(rows[2], "Document Box", "Screen Cord", "Screen Tie")
    observed(rows[3], "fasten")
    observed(rows[8], "blocks sight", "untie Screen Cord")
    no_change(rows[9])
    observed(rows[10], "blocks sight")
    observed(rows[12], "not connected")
    assert "blocks sight" not in rows[12]["player_visible_output"]


def test_wet_and_dry_methods_recheck_custody_and_stock(tmp_path):
    flags = ("--locality", "tarrow-water")
    path, _, rows = play(tmp_path, "clean", flags, (
        *YARD, "diagnose sorting board", "take cleaning brush",
        "compare sorting board with cleaning brush", "scrub sorting board using cleaning brush",
        "go west", "go west", "take cleaning cloth", "compare practice panel with cleaning cloth",
        "soak cleaning cloth from wash bucket", "compare practice panel with cleaning cloth",
        "wipe practice panel using cleaning cloth", "test practice panel",
    ))
    observed(rows[2], "scrub", "carry")
    observed(rows[4], "scrub", "ready")
    observed(rows[9], "wipe", "retained water")
    observed(rows[11], "wipe", "ready")
    observed(rows[-1], "2 unit")
    a = WaterApplication.restore(fixture=WaterApplication.default_fixture(), checkpoint_path=path)
    assert total_water(a.water_state) == 12 and total_residue(a.water_state) == 7
    assert dict(a.water_state.adhered)[a.fixture.resolve_object_reference("cleaning brush")] == 2
    assert dict(a.water_state.adhered)[a.fixture.resolve_object_reference("cleaning cloth")] == 1
    assert json.loads(path.read_text())["payload"]["final"] == a.authoritative_digest()
