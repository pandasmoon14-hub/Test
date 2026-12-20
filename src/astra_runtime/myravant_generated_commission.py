"""A bounded, noncanonical two-annex commission using existing activity owners.

Each worker has a distinct local goal. The shared brush starts in the first
annex. Moving it changes the second worker's opportunities through custody and
witnessed placement, with no new time, task, material or physiological owner.
"""
from dataclasses import asdict, replace

from astra_runtime import myravant_play_fixture as fixture_owner
from astra_runtime.domain.persistent_world_material import digest
from astra_runtime.myravant_actor_activity import ActivityMethod, ActivityProgram, ActivityStage
from astra_runtime.myravant_generated_annex import GeneratedAnnexApplication, create_generated_annex
from astra_runtime.myravant_generated_community import GeneratedCommunityFixture


def create_generated_commission(*, seed=0, exposed=False):
    """Compose two existing annex profiles. No successful work is seeded."""
    if type(exposed) is not bool:
        raise ValueError("An explicit exposure choice is required.")
    root = create_generated_annex(seed=seed, scale=2, exposed=exposed, local_brush=True)
    ids = {p.entity_id for p in (*root.place_presentations, *root.object_presentations,
                                 *root.actor_presentations)}
    def uid(key):
        found = [x for x in ids if x.endswith("-" + key)]
        if len(found) != 1:
            raise ValueError("The generated commission has no unique " + key + ".")
        return found[0]

    wing, panel, worker, brush = map(uid, ("wing-2", "wing-2-panel", "wing-2-worker", "brush"))
    assembly = root.assemblies[0]
    program = ActivityProgram("second annex upkeep", worker, (
        ActivityStage((ActivityMethod("cleaning", "scrub", (panel, brush), wing),)),
        ActivityStage((ActivityMethod("assembly", assembly.name,
                       (assembly.left, assembly.right, assembly.fastener), assembly.place),)),
        ActivityStage((ActivityMethod("recovery", "drop", (brush,), wing),)),
    ))
    programs = (*root.activity_programs, program)
    version = "generated-commission-1-" + digest([
        root.actors_version, seed, exposed, [asdict(p) for p in programs]])[:20]
    campaign = "astra:campaign:generated-commission-" + digest([root.campaign_id, version])[:20]
    representation = replace(root.initial_state.representation, campaign_id=campaign)
    movement = fixture_owner.create_persistent_world_movement_runtime_state(representation=representation)
    opened = fixture_owner.create_persistent_world_object_open_close_runtime_state(
        custody_state=fixture_owner.create_persistent_world_object_custody_runtime_state(
            movement_state=movement), object_open_states=root.initial_object_open_states)
    lit = fixture_owner.create_persistent_world_object_lit_runtime_state(
        open_close_state=opened, object_lit_states=root.initial_object_lit_states)
    provenance = replace(root.provenance, fixture_version=version,
        initial_state_digest=fixture_owner.digest_persistent_world_entity_location_representation(representation),
        initial_world_state_digest=fixture_owner.digest_persistent_world_composite_state(
            representation, root.initial_object_open_states),
        initial_int2_world_state_digest=fixture_owner.digest_persistent_world_lit_composite_state(
            opened, root.initial_object_lit_states),
        initial_int3_world_state_digest=fixture_owner.digest_persistent_world_storage_composite_state(lit))
    fixture = GeneratedCommunityFixture(**{**vars(root), "campaign_id": campaign,
        "initial_state": movement, "provenance": provenance, "actors_version": version,
        "checkpoint_qualification": {**root.checkpoint_qualification, "fixture_campaign_id": campaign},
        "activity_programs": programs})
    GeneratedAnnexApplication.new(fixture=fixture)
    return fixture


def main(argv=None):
    import argparse
    from pathlib import Path
    import sys
    from astra_runtime.myravant_generated_community import route_request
    from astra_runtime.myravant_terminal import run_terminal

    parser = argparse.ArgumentParser(description="Generated two-annex commission")
    parser.add_argument("--seed", type=int, default=0)
    parser.add_argument("--exposed", action="store_true")
    paths = parser.add_mutually_exclusive_group(required=True)
    paths.add_argument("--checkpoint", type=Path)
    paths.add_argument("--load", type=Path)
    args = parser.parse_args(argv)
    try:
        fixture = create_generated_commission(seed=args.seed, exposed=args.exposed)
        if args.load is not None:
            app = GeneratedAnnexApplication.restore(fixture=fixture, checkpoint_path=args.load)
        else:
            if args.checkpoint.exists():
                raise ValueError("Existing checkpoints must be opened with --load.")
            app = GeneratedAnnexApplication.new(fixture=fixture, checkpoint_path=args.checkpoint)
            saved = app.save()
            if saved.failure_class:
                raise ValueError(saved.message)
    except (ValueError, OSError) as exc:
        parser.exit(2, str(exc) + "\n")
    return run_terminal(app, input_stream=sys.stdin, output_stream=sys.stdout,
                        specialized_router=route_request, resumed=args.load is not None)


if __name__ == "__main__":
    raise SystemExit(main())
