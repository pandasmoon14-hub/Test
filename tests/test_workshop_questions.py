"""Ask about actual local prerequisites and release a named pair through the material owner."""
from tests.test_play_player_intentions import play, no_change, _SCREEN
from tests.test_play_functional_workshop import BOARD, WORK, YARD, STAGE, observed, restore


def test_ask_about_the_part_then_do_only_the_requested_work(tmp_path):
    cp, _, rows = play(tmp_path, "parts", WORK, (
        "How do I refit the crossbar?", *YARD, "What do I need to repair the crossbar?",
        "How can I refit it?", *STAGE, "take alignment tool", "How do I refit the crossbar?",
        "refit the crossbar with the alignment tool", "work on it", "How do I refit it?",
    ))
    no_change(rows[0])
    assert "Alignment Tool" not in rows[0]["player_visible_output"]
    observed(rows[3], "Refit", "Alignment Tool", "Barrier Spare", "Yard Work Trestle")
    observed(rows[4], "carry", "Alignment Tool")
    assert "replacement" not in rows[4]["player_visible_output"].lower()
    observed(rows[8], "ready", "Refit Barrier Crossbar")
    assert all(r["authoritative_changed"] for r in rows[9:11])
    observed(rows[11], "work on", "Barrier Crossbar")
    partial = restore(cp)
    assert partial.transform_state.work.stage == 1
    _, _, more = play(tmp_path, "return", WORK, (
        "How do I refit the crossbar?", "work on it", "test it",
    ), load=cp)
    observed(more[0], "work on", "Barrier Crossbar")
    assert more[1]["authoritative_changed"] and more[1]["receipt_id"]
    observed(more[2], "fit")
    assert len(restore(cp).transform_state.lineage) == 2


def test_two_connections_keep_their_methods_across_restart(tmp_path):
    flags = ("--locality", "tarrow-material")
    cp, _, rows = play(tmp_path, "joined", flags, (
        *_SCREEN, "How do I disconnect the screen cloth?",
        "Can I unfasten screen cloth from notice board?",
        "detach the screen cloth from the notice board", "unfasten the screen cloth from the sign",
        "PLEASE, unfasten the screen cloth from the notice board!",
        "unfasten the notice board from the screen cloth",
    ))
    observed(rows[8], "untie Screen Cord", "unfasten Screen Tie")
    for i in (9, 10, 11, 13):
        no_change(rows[i])
    assert rows[12]["authoritative_changed"] and rows[12]["receipt_id"]
    assert "unfasten and recover Screen Tie" in rows[12]["player_visible_output"]
    _, _, resumed = play(tmp_path, "release", flags, (
        "How do I disconnect the notice board?", "Untie the notice board from the screen cloth, please.",
        "untie the screen cloth from the notice board", "test screen cloth",
    ), load=cp)
    observed(resumed[0], "untie Screen Cord")
    assert "unfasten Screen Tie" not in resumed[0]["player_visible_output"]
    assert resumed[1]["authoritative_changed"] and "untie and recover Screen Cord" in resumed[1]["player_visible_output"]
    no_change(resumed[2])
    observed(resumed[3], "not connected")
    assert "blocks sight" not in resumed[3]["player_visible_output"]


def test_cleaning_advice_rechecks_the_actual_tool(tmp_path):
    _, _, rows = play(tmp_path, "wash", ("--locality", "tarrow-water"), (
        *YARD, "How can I clean the sorting board?", "take cleaning brush",
        "What do I need to clean the sorting board?", "scrub sorting board using cleaning brush",
        "How do I clean the brush?", "go west", "How do I clean the sorting board?",
    ))
    observed(rows[2], "scrub", "carry")
    observed(rows[4], "scrub", "ready now")
    assert rows[5]["authoritative_changed"]
    observed(rows[6], "Collect residue", "Debris Tray")
    assert "scrub" not in rows[6]["player_visible_output"].lower()
    no_change(rows[-1])
    assert "scrub" not in rows[-1]["player_visible_output"].lower()


def test_release_only_the_visible_tied_pair_after_repair(tmp_path):
    cp, _, rows = play(tmp_path, "barrier", WORK, (
        *YARD, "How do I refit the crossbar?", *STAGE, "take alignment tool",
        "refit the crossbar with the alignment tool", "work on it", "work on it", *BOARD,
        "tie barrier board to barrier crossbar using barrier cord",
        "How can I disconnect the crossbar?", "unfasten the board from the crossbar",
        "untie the barrier board from the crossbar if it is safe", "go north",
    ))
    observed(rows[2], "Yard Work Trestle", "Alignment Tool")
    observed(rows[13], "untie Barrier Cord", "blocks movement north")
    for row in rows[14:16]:
        no_change(row)
    assert rows[16]["failure_class"] == "material_passage_obstructed"
    _, _, more = play(tmp_path, "pass", WORK, (
        "test the crossbar", "Untie it from the barrier board, please!", "go north",
        "untie the barrier board from the crossbar",
    ), load=cp)
    observed(more[0], "fit", "untie Barrier Cord")
    assert more[1]["authoritative_changed"] and more[1]["receipt_id"]
    assert more[2]["authoritative_changed"]
    no_change(more[3])
    assert more[3]["failure_class"]
    assert len(restore(cp).transform_state.lineage) == 2
