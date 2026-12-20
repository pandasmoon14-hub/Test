"""Retain engineering evidence from the installed text client and owner replay.

Run after installation. Output must be a new directory. These scripted inputs
exercise the client; inhabitant decisions remain owned by the simulation.
"""
import argparse
import hashlib
import json
from pathlib import Path
import subprocess

from astra_runtime.domain.persistent_world_water_cleaning import total_residue, total_water
from astra_runtime.myravant_generated_annex import GeneratedAnnexApplication, create_generated_annex
from astra_runtime.myravant_generated_locality import LocalityRecipe, create_generated_locality_fixture


def stock(app):
    return (total_water(app.water_state) + sum(dict(app.environment_state.evaporated).values()),
            total_residue(app.water_state) + sum(dict(app.environment_state.deposits).values()))


def run_client(client, options, commands, directory, phase, sha):
    trace = directory / (phase + ".trace.jsonl")
    args = [client, *options, "--trace", str(trace), "--repository-sha", sha]
    result = subprocess.run(args, input=commands, text=True, capture_output=True, timeout=120)
    (directory / (phase + ".input.txt")).write_text(commands, encoding="utf-8")
    (directory / (phase + ".output.txt")).write_text(result.stdout, encoding="utf-8")
    (directory / (phase + ".stderr.txt")).write_text(result.stderr, encoding="utf-8")
    if result.returncode:
        raise RuntimeError(f"{phase}: client exited {result.returncode}: {result.stderr}")
    return result.stdout


def copy_checkpoint(path, directory, phase):
    data = path.read_bytes()
    (directory / (phase + ".checkpoint.json")).write_bytes(data)
    return hashlib.sha256(data).hexdigest()


def annex(client, directory, sha, exposed, brush):
    fixture = create_generated_annex(seed=17, scale=2, exposed=exposed, local_brush=brush)
    options = ["--locality", "generated-worksite", "--generated-case", "annex",
               "--generated-seed", "17", "--generated-scale", "2"]
    if exposed:
        options.append("--annex-exposed")
    if brush:
        options.append("--annex-local-brush")
    path = directory / "live.json"
    run_client(client, [*options, "--checkpoint", str(path)],
               "go east\nlook\nwait\nwait\nwait\nwait\nwait\nlook\nsave\nexit\n", directory, "before", sha)
    app = GeneratedAnnexApplication.restore(fixture=fixture, checkpoint_path=path)
    initial, prefix = stock(app), app.journal
    first_hash = copy_checkpoint(path, directory, "before")
    run_client(client, [*options, "--load", str(path)],
               "wait\n" * 9 + "look\nsave\nexit\n", directory, "after", sha)
    final = GeneratedAnnexApplication.restore(fixture=fixture, checkpoint_path=path)
    assert stock(final) == initial and final.journal[:len(prefix)] == prefix
    final_hash = copy_checkpoint(path, directory, "after")
    tasks = {t.task_id: t for t in final.participation_state.records}
    activities = [{"program": r.program_key, "status": r.status,
                   "attempts": [{"id": t, "method": tasks[t].method, "status": tasks[t].status}
                                for t in r.task_ids]} for r in final.activity_records]
    annex_activity = next(a for a in activities if a["program"] == "annex upkeep")
    expected = "completed" if exposed and brush else "withdrawn"
    assert annex_activity["status"] == expected
    return {"campaign": fixture.campaign_id, "exposed": exposed, "local_brush": brush,
            "stock_including_environment": list(map(str, initial)), "activities": activities,
            "journal_prefix_preserved": True, "before_sha256": first_hash,
            "after_sha256": final_hash, "final_digest": final.authoritative_digest()}


def transport(client, directory, sha, seed, scale):
    recipe = LocalityRecipe("drying", seed, scale_level=scale)
    fixture = create_generated_locality_fixture(recipe)
    options = ["--locality", "generated-worksite", "--generated-case", "drying",
               "--generated-seed", str(seed), "--generated-scale", str(scale)]
    path = directory / "live.json"
    before_output = run_client(client, [*options, "--checkpoint", str(path)],
               "go east\ntake basin\ntake cloth\ntake brush\ngo east\n"
               "soak cloth from basin\nscrub wing 1 panel using brush\nsave\nexit\n",
               directory, "before", sha)
    app = recipe.application_type.restore(fixture=fixture, checkpoint_path=path)
    initial, prefix = stock(app), app.journal
    before_hash = copy_checkpoint(path, directory, "before")
    assert "Soak:" in before_output and "Scrub:" in before_output
    after_output = run_client(client, [*options, "--load", str(path)],
               "collect residue from brush into tray\ngo west\ngo west\ngo west\n"
               "collect residue from brush into tray\nsave\nexit\n", directory, "after", sha)
    assert "Collect:" in after_output, after_output
    final = recipe.application_type.restore(fixture=fixture, checkpoint_path=path)
    assert stock(final) == initial and final.journal[:len(prefix)] == prefix
    tray = fixture.resolve_object_reference("tray")
    brush = fixture.resolve_object_reference("brush")
    assert dict(final.water_state.adhered)[tray] == 2
    assert dict(final.water_state.adhered)[brush] == 0
    return {"campaign": fixture.campaign_id, "seed": seed, "scale": scale,
            "stock_including_environment": list(map(str, initial)), "journal_prefix_preserved": True,
            "before_sha256": before_hash, "after_sha256": copy_checkpoint(path, directory, "after"),
            "final_digest": final.authoritative_digest()}


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--client", default="myravant-play")
    parser.add_argument("--repository-sha", required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    args.output.mkdir(parents=True, exist_ok=False)
    results = {}
    for name, exposed, brush in (("sheltered", False, False), ("exposed", True, False),
                                 ("exposed-brush", True, True)):
        directory = args.output / name
        directory.mkdir()
        results[name] = annex(args.client, directory, args.repository_sha, exposed, brush)
    for seed, scale in ((0, 1), (1, 2)):
        directory = args.output / f"transport-{seed}"
        directory.mkdir()
        results[f"transport-{seed}"] = transport(args.client, directory, args.repository_sha, seed, scale)
    (args.output / "results.json").write_text(json.dumps({
        "classification": "engineering evidence", "repository_sha": args.repository_sha,
        "histories": results}, indent=2) + "\n", encoding="utf-8")


if __name__ == "__main__":
    main()
