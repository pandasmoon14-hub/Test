"""Run generated annex conditions and retain owner histories and a restore checkpoint.

Run with PYTHONPATH=src python tools/evidence/generated_annex.py OUTPUT_DIRECTORY.
"""
from dataclasses import asdict
from fractions import Fraction
import json
from pathlib import Path
import sys

from astra_runtime.domain.persistent_world_timed_environment import canonical_environment
from astra_runtime.domain.persistent_world_water_cleaning import canonical_state, total_residue, total_water
from astra_runtime.myravant_generated_annex import GeneratedAnnexApplication, create_generated_annex


def conserved(app):
    return (total_water(app.water_state) + sum(dict(app.environment_state.evaporated).values()),
            total_residue(app.water_state) + sum(dict(app.environment_state.deposits).values()))


def encode(value):
    if isinstance(value, Fraction):
        return str(value)
    raise TypeError(type(value).__name__)


def run(output):
    output.mkdir(parents=True, exist_ok=True)
    results = []
    for label, seed, scale, exposed, brush in (
            ("sheltered", 6, 1, False, False),
            ("exposed", 17, 2, True, False),
            ("exposed-local-brush", 17, 2, True, True)):
        fixture = create_generated_annex(seed=seed, scale=scale, exposed=exposed, local_brush=brush)
        path = output / (label + "-checkpoint.json")
        if path.exists():
            raise ValueError("Use an empty output directory for a fresh run.")
        app = GeneratedAnnexApplication.new(fixture=fixture, checkpoint_path=path)
        stock = conserved(app)
        initial = {"water": canonical_state(app.water_state),
                   "environment": canonical_environment(app.environment_state)}
        frames, resumed = [], None
        for tick in range(1, 15):
            result = app.wait()
            assert result.authoritative_changed and result.failure_class is None
            assert conserved(app) == stock
            for actor in fixture.actor_order:
                assert sum(t.actor_id == actor and t.status in {"active", "paused", "blocked"}
                           for t in app.participation_state.records) <= 1
            if resumed is not None:
                other = resumed.wait()
                assert other.authoritative_changed
                assert resumed.authoritative_digest() == app.authoritative_digest()
            frames.append({"tick": tick, "digest": app.authoritative_digest(),
                           "activities": [asdict(r) for r in app.activity_records],
                           "water_plus_evaporation": conserved(app)[0],
                           "residue_plus_deposits": conserved(app)[1]})
            if tick == 5:
                app.save()
                resumed = GeneratedAnnexApplication.restore(fixture=fixture, checkpoint_path=path)
                assert resumed.authoritative_digest() == app.authoritative_digest()
        results.append({"condition": label, "seed": seed, "scale": scale, "exposed": exposed,
                        "local_brush": brush, "campaign": fixture.campaign_id,
                        "profile": fixture.actors_version, "initial": initial,
                        "final_water": canonical_state(app.water_state),
                        "final_environment": canonical_environment(app.environment_state),
                        "activities": [asdict(r) for r in app.activity_records],
                        "tasks": [asdict(t) for t in app.participation_state.records],
                        "actor_events": app.actor_events, "frames": frames,
                        "restored_at": 5, "continued_intervals": 9,
                        "final_digest": app.authoritative_digest()})
    (output / "histories.json").write_text(json.dumps(results, default=encode, indent=2) + "\n")


if __name__ == "__main__":
    run(Path(sys.argv[1]))
