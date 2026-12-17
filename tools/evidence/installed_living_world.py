"""Exercise the installed public client across checkpoint/restart boundaries.

Engineering evidence only. Run with an installed myravant-play on PATH.
The output directory must be new. Checkpoint inspection uses existing owners.
"""
import argparse
from dataclasses import asdict
from fractions import Fraction
import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess

from astra_runtime.domain.persistent_world_material import placement
from astra_runtime.domain.persistent_world_water_cleaning import total_residue, total_water
from astra_runtime.myravant_activity_application import ActivityApplication
from astra_runtime.myravant_generated_annex import GeneratedAnnexApplication, create_generated_annex
from astra_runtime.myravant_generated_locality import LocalityRecipe
from astra_runtime.myravant_tarrow_activity import create_activity_fixture
from astra_runtime.myravant_tarrow import identity
from astra_runtime.myravant_generated_locality import create_generated_locality_fixture


def encode(value):
    if isinstance(value, Fraction):
        return str(value)
    raise TypeError(type(value).__name__)


def write_json(path, data):
    path.write_text(json.dumps(data, default=encode, sort_keys=True, indent=2) + "\n")


def totals(app):
    return (total_water(app.water_state) + sum(dict(app.environment_state.evaporated).values()),
            total_residue(app.water_state) + sum(dict(app.environment_state.deposits).values()))


def source_identity():
    root = Path(__file__).resolve().parents[2]
    sha = subprocess.check_output(["git", "-C", str(root), "rev-parse", "HEAD"], text=True).strip()
    dirty = bool(subprocess.check_output(
        ["git", "-C", str(root), "status", "--porcelain", "--untracked-files=no"], text=True))
    return sha, dirty


class Journey:
    def __init__(self, directory, client, sha):
        self.directory, self.client, self.sha = directory, client, sha
        directory.mkdir()
        self.checkpoint = directory / "campaign.json"
        self.sessions = []

    def run(self, label, options, commands, *, load=False, expect=0, checkpoint=None):
        path = checkpoint or self.checkpoint
        trace = self.directory / (label + ".jsonl")
        cmd = [self.client, *options, "--load" if load else "--checkpoint", str(path),
               "--trace", str(trace), "--repository-sha", self.sha]
        transcript = "\n".join(commands) + "\n"
        result = subprocess.run(cmd, input=transcript, text=True, capture_output=True)
        (self.directory / (label + ".commands")).write_text(transcript)
        (self.directory / (label + ".txt")).write_text(result.stdout + result.stderr)
        self.sessions.append({"label": label, "load": load, "exit": result.returncode})
        if result.returncode != expect:
            raise AssertionError(f"{label}: expected {expect}, got {result.returncode}: {result.stderr}")
        if expect == 0:
            shutil.copyfile(path, self.directory / (label + "-checkpoint.json"))
        return result.stdout


def transport(output, client, sha, seed, scale):
    j = Journey(output / f"transport-{seed}", client, sha)
    opts = ["--locality", "generated-worksite", "--generated-case", "drying",
            "--generated-seed", str(seed), "--generated-scale", str(scale)]
    fixture = create_generated_locality_fixture(LocalityRecipe("drying", seed, scale_level=scale))
    app_type = LocalityRecipe("drying", seed, scale_level=scale).application_type

    def read():
        return app_type.restore(fixture=fixture, checkpoint_path=j.checkpoint)

    initial = app_type.new(fixture=fixture)
    stock = totals(initial)
    out = j.run("outbound", opts, ["soak cloth from basin", "go east", "take basin",
        "take cloth", "take brush", "go east", "soak cloth from basin",
        "scrub wing 1 panel using brush", "collect residue from brush into tray", "save", "exit"])
    assert "not currently accessible" in out and "Transferred 1 water" in out
    app = read()
    assert totals(app) == stock
    for name in ("basin", "cloth", "brush"):
        r = placement(app.state.representation, fixture.resolve_object_reference(name))
        assert (r.relation_type, r.object_entity_id) == ("carried_by", fixture.player_entity_id)
    prefix = app.journal
    out = j.run("return", opts, ["go west", "go west", "go west",
        "collect residue from brush into tray", "drop basin", "save", "exit"], load=True)
    assert "Collect: Brush to Tray" in out
    app = read()
    assert app.journal[:len(prefix)] == prefix and totals(app) == stock
    brush, tray = (fixture.resolve_object_reference(x) for x in ("brush", "tray"))
    assert dict(app.water_state.adhered)[brush] == 0
    assert dict(app.water_state.adhered)[tray] == 2
    j.run("continued", opts, ["wait", "save", "exit"], load=True)
    continued = read()
    assert totals(continued) == stock and continued.journal[:len(app.journal)] == app.journal
    return {"campaign": fixture.campaign_id, "stock": stock, "final": continued.authoritative_digest(),
            "sessions": j.sessions}


def annex(output, client, sha, exposed, brush):
    j = Journey(output / f"annex-{int(exposed)}-{int(brush)}", client, sha)
    opts = ["--locality", "generated-worksite", "--generated-case", "annex",
            "--generated-seed", "17", "--generated-scale", "2"]
    if exposed:
        opts.append("--annex-exposed")
    if brush:
        opts.append("--annex-local-brush")
    fixture = create_generated_annex(seed=17, scale=2, exposed=exposed, local_brush=brush)
    initial = GeneratedAnnexApplication.new(fixture=fixture)
    stock = totals(initial)
    j.run("before-restart", opts, ["wait"] * 5 + ["save", "exit"])
    restored = GeneratedAnnexApplication.restore(fixture=fixture, checkpoint_path=j.checkpoint)
    assert totals(restored) == stock
    # Reference execution must never write the client's live checkpoint.
    restored.checkpoint_path = None
    # The public client records its arrival view on every restart.
    assert restored.look().authoritative_changed
    for _ in range(9):
        assert restored.wait().authoritative_changed
    j.run("after-restart", opts, ["wait"] * 9 + ["save", "exit"], load=True)
    final = GeneratedAnnexApplication.restore(fixture=fixture, checkpoint_path=j.checkpoint)
    assert final.authoritative_digest() == restored.authoritative_digest() and totals(final) == stock
    record = next(r for r in final.activity_records if r.program_key == "annex upkeep")
    tasks = {t.task_id: t for t in final.participation_state.records}
    methods = [(tasks[t].method, tasks[t].status) for t in record.task_ids]
    assert record.status == ("completed" if exposed and brush else "withdrawn")
    for actor in fixture.actor_order:
        assert sum(t.actor_id == actor and t.status in {"active", "paused", "blocked"}
                   for t in tasks.values()) <= 1
    return {"campaign": fixture.campaign_id, "stock": stock, "activity": asdict(record),
            "methods": methods, "tasks": [asdict(tasks[t]) for t in record.task_ids],
            "final": final.authoritative_digest(), "sessions": j.sessions}


def upkeep(output, client, sha):
    j = Journey(output / "witnessed-upkeep", client, sha)
    opts = ["--locality", "tarrow-activities", "--activity-case", "independent-disrupted"]
    fixture = create_activity_fixture(activity_case="independent-disrupted")

    def read():
        return ActivityApplication.restore(fixture=fixture, checkpoint_path=j.checkpoint)

    j.run("first", opts, ["go south", "go west", "go west", "go west", "wait", "wait", "save", "exit"])
    j.run("exhaust", opts, ["wait", "take cleaning cloth", "wait", "wait", "wait", "save", "exit"], load=True)
    exhausted = read()
    record, = exhausted.activity_records
    first_tasks = exhausted.participation_state.records
    assert record.status == "withdrawn" and "no untried" in record.reason.lower()
    assert [(t.method, t.status) for t in first_tasks] == [("scrub", "withdrawn"), ("wipe", "withdrawn")]
    brush = placement(exhausted.state.representation, identity("cleaning-brush"))
    assert brush.relation_type == "carried_by" and brush.object_entity_id == identity("oren")
    j.run("fresh-consent", opts, ["drop cleaning cloth", "wait",
          "ask Oren Kesh to undertake bench upkeep", *(["wait"] * 20), "save", "exit"], load=True)
    final = read()
    assert final.activity_records[0] == record and final.activity_records[-1].status == "completed"
    assert final.participation_state.records[:2] == first_tasks
    for name in ("cleaning-brush", "cleaning-cloth"):
        r = placement(final.state.representation, identity(name))
        assert (r.relation_type, r.object_entity_id) == ("located_at", identity("work-bench"))
    assert len([e for e in final.actor_events if e[1] == "activity_tool_resolved"]) >= 2
    # Rehashing a forged receipt must not defeat owner replay.
    bad = json.loads(j.checkpoint.read_text())
    bad["payload"]["journal"][0]["result"]["receipt_id"] = "astra:receipt:forged"
    raw = json.dumps(bad["payload"], sort_keys=True, separators=(",", ":"), ensure_ascii=True).encode()
    bad["integrity_digest"] = hashlib.sha256(raw).hexdigest()
    forged = j.directory / "forged.json"
    write_json(forged, bad)
    j.run("reject-forged", opts, ["exit"], load=True, expect=2, checkpoint=forged)
    return {"withdrawn": asdict(record), "activities": [asdict(r) for r in final.activity_records],
            "tasks": [asdict(t) for t in final.participation_state.records],
            "final": final.authoritative_digest(), "sessions": j.sessions}


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--client", default="myravant-play")
    args = parser.parse_args()
    client = shutil.which(args.client)
    if not client:
        parser.error("installed client was not found")
    sha, dirty = source_identity()
    if dirty:
        parser.error("commit tracked changes before recording source-bound evidence")
    args.output.mkdir(parents=True, exist_ok=False)
    results = {"source": sha, "evidence_class": "engineering-authored", "journeys": [
        transport(args.output, client, sha, 0, 1), transport(args.output, client, sha, 1, 2),
        annex(args.output, client, sha, False, False), annex(args.output, client, sha, True, False),
        annex(args.output, client, sha, True, True), upkeep(args.output, client, sha)]}
    write_json(args.output / "results.json", results)


if __name__ == "__main__":
    main()
