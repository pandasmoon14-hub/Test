"""Execute generated ordinary/disrupted histories and verify restored continuation."""
from dataclasses import asdict
import json
from pathlib import Path
from tempfile import TemporaryDirectory

from astra_runtime.domain.persistent_world_water_cleaning import total_residue, total_water
from astra_runtime.myravant_generated_community import (
    GeneratedCommunityApplication, create_generated_community,
)


def stock(app):
    return (total_water(app.water_state) + sum(dict(app.environment_state.evaporated).values()),
            total_residue(app.water_state) + sum(dict(app.environment_state.deposits).values()))


def run(seed, scale, disrupted, directory):
    fixture = create_generated_community(seed=seed, scale=scale)
    path = Path(directory) / "checkpoint.json"
    app = GeneratedCommunityApplication.new(fixture=fixture, checkpoint_path=path)
    initial_stock = stock(app)
    steps = []

    def advance(method, *args):
        result = getattr(app, method)(*args)
        assert result.authoritative_changed and not result.failure_class, result.message
        assert stock(app) == initial_stock
        steps.append({"tick": app.runtime_state.logical_time_state.logical_position,
                      "operation": method, "receipt": result.receipt_id,
                      "activities": [{"id": r.activity_id, "actor": r.actor_id,
                                      "stage": r.stage_index, "status": r.status,
                                      "attempts": list(r.task_ids)} for r in app.activity_records]})

    if disrupted:
        advance("move", "east")
        advance("pickup", "Brush")
    for _ in range(5):
        advance("wait")
    app.save()
    restored = GeneratedCommunityApplication.restore(fixture=fixture, checkpoint_path=path)
    assert restored.authoritative_digest() == app.authoritative_digest()
    restore_tick = app.runtime_state.logical_time_state.logical_position
    for _ in range(12):
        advance("wait")
        result = restored.wait()
        assert result.authoritative_changed and not result.failure_class
    assert restored.authoritative_digest() == app.authoritative_digest()
    return {"seed": seed, "scale": scale, "disrupted": disrupted,
            "campaign": fixture.campaign_id, "profile": fixture.actors_version,
            "restore_tick": restore_tick, "final_digest": app.authoritative_digest(),
            "stock_including_environment": [str(x) for x in initial_stock],
            "steps": steps, "tasks": [asdict(t) for t in app.participation_state.records]}


def main():
    results = []
    for seed, scale in ((6, 1), (7, 2)):
        for disrupted in (False, True):
            with TemporaryDirectory() as directory:
                results.append(run(seed, scale, disrupted, directory))
    print(json.dumps({"evidence": "native application development profiles",
                      "histories": results}, indent=2, default=str))


if __name__ == "__main__":
    main()
