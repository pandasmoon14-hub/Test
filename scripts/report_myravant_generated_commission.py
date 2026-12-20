"""Run the public commission client and retain engineering replay evidence."""
import argparse
import hashlib
import json
from pathlib import Path
import subprocess
import sys

from astra_runtime.domain.persistent_world_material import placement
from astra_runtime.domain.persistent_world_water_cleaning import total_residue, total_water
from astra_runtime.myravant_generated_annex import GeneratedAnnexApplication
from astra_runtime.myravant_generated_commission import create_generated_commission


def stock(app):
    return (total_water(app.water_state) + sum(dict(app.environment_state.evaporated).values()),
            total_residue(app.water_state) + sum(dict(app.environment_state.deposits).values()))


def session(directory, label, args, commands):
    result = subprocess.run(
        [sys.executable, "-m", "astra_runtime.myravant_generated_commission", *args],
        input=commands, capture_output=True, text=True, timeout=180)
    (directory / (label + ".input.txt")).write_text(commands)
    (directory / (label + ".output.txt")).write_text(
        "\n".join(line.rstrip() for line in result.stdout.split("\n")))
    if result.returncode:
        raise RuntimeError(result.stderr)


def run(directory, seed, exposed, transfer):
    directory.mkdir()
    fixture = create_generated_commission(seed=seed, exposed=exposed)
    options = ["--seed", str(seed)] + (["--exposed"] if exposed else [])
    path = directory / "live.json"
    initial = GeneratedAnnexApplication.new(fixture=fixture)
    conserved = stock(initial)
    commands = ("go east\ngo east\ntake brush\ngo west\n" if transfer else "wait\n" * 3)
    session(directory, "before", [*options, "--checkpoint", str(path)], commands + "save\nexit\n")
    first = GeneratedAnnexApplication.restore(fixture=fixture, checkpoint_path=path)
    assert stock(first) == conserved
    if transfer:
        brush = fixture.resolve_object_reference("brush")
        assert placement(first.state.representation, brush).object_entity_id == fixture.player_entity_id
    prefix = first.journal
    (directory / "before.checkpoint.json").write_bytes(path.read_bytes())
    continuation = ("go west\ngo south\ndrop brush\n" if transfer else "") + "wait\n" * 18
    session(directory, "after", [*options, "--load", str(path)],
            continuation + "look\nsave\nexit\n")
    final = GeneratedAnnexApplication.restore(fixture=fixture, checkpoint_path=path)
    assert stock(final) == conserved and final.journal[:len(prefix)] == prefix
    (directory / "after.checkpoint.json").write_bytes(path.read_bytes())
    path.unlink()
    tasks = {t.task_id: t for t in final.participation_state.records}
    activities = [{"program": r.program_key, "actor": r.actor_id, "status": r.status,
                   "attempts": [{"id": t, "method": tasks[t].method, "status": tasks[t].status}
                                for t in r.task_ids]} for r in final.activity_records]
    second = next(r for r in final.activity_records if r.program_key == "second annex upkeep")
    if transfer:
        assert any(tasks[t].method == "scrub" and tasks[t].status == "completed"
                   for t in second.task_ids)
    else:
        assert not second.task_ids
    return {"campaign": fixture.campaign_id, "seed": seed, "exposed": exposed,
            "transferred_brush": transfer, "stock_with_environment": list(map(str, conserved)),
            "journal_prefix_preserved": True, "final_digest": final.authoritative_digest(),
            "activities": activities}


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--repository-sha", required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    actual = subprocess.check_output(["git", "rev-parse", "HEAD"], text=True).strip()
    if actual != args.repository_sha:
        raise ValueError("Source identity differs.")
    if subprocess.check_output(["git", "status", "--porcelain"], text=True).strip():
        raise ValueError("Use a clean source checkout for retained evidence.")
    args.output.mkdir(parents=True, exist_ok=False)
    results = {}
    for name, seed, exposed, transfer in (
        ("absent", 17, True, False), ("transfer", 17, True, True),
        ("sheltered", 6, False, True),
    ):
        results[name] = run(args.output / name, seed, exposed, transfer)
    (args.output / "results.json").write_text(json.dumps({
        "classification": "engineering evidence", "source": actual, "histories": results,
    }, indent=2) + "\n")


if __name__ == "__main__":
    main()
