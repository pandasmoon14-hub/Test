"""Generated annex upkeep on the existing community and material owners.

This bounded world extension admits a local worker and a finite exposed or
sheltered cleaning stock. It declares no physiology or time/resource owner.
"""
from dataclasses import asdict, replace
from fractions import Fraction

from astra_runtime import myravant_play_fixture as fixture_owner
from astra_runtime.domain.persistent_world_material import digest
from astra_runtime.domain.persistent_world_material import placement
from astra_runtime.domain.persistent_world_water_cleaning import canonical_state
from astra_runtime.domain.persistent_world_timed_environment import canonical_profile
from astra_runtime.myravant_actor_activity import ActivityMethod, ActivityProgram, ActivityStage
from astra_runtime.myravant_generated_community import (
    GeneratedCommunityApplication, GeneratedCommunityFixture, create_generated_community,
)


def create_generated_annex(*, seed=0, scale=1, exposed=False, local_brush=False):
    if type(exposed) is not bool or type(local_brush) is not bool:
        raise ValueError("A boolean annex exposure is required.")
    root = create_generated_community(seed=seed, scale=scale)
    ids = {p.entity_id for p in (*root.place_presentations, *root.object_presentations,
                                 *root.actor_presentations)}
    def uid(key):
        return next(x for x in ids if x.endswith("-" + key))
    wing, panel, cloth, worker, brush = map(uid, (
        "wing-1", "wing-1-panel", "wing-1-cloth", "wing-1-worker", "brush"))
    assembly = root.assemblies[0]
    profiles = tuple(replace(p, methods=("wipe", "scrub") if local_brush else ("wipe",),
                         cleaning_pairs=((panel, cloth, "wipe"),)
                         + (((panel, brush, "scrub"),) if local_brush else ()))
                     if p.actor_id == worker else p for p in root.actor_profiles)
    tools = (cloth, brush) if local_brush else (cloth,)
    program = ActivityProgram("annex upkeep", worker, (
        ActivityStage((ActivityMethod("cleaning", "wipe", (panel, cloth), wing),)
                      + ((ActivityMethod("cleaning", "scrub", (panel, brush), wing),)
                         if local_brush else ())),
        ActivityStage((ActivityMethod("assembly", assembly.name,
                       (assembly.left, assembly.right, assembly.fastener), assembly.place),)),
        ActivityStage(tuple(ActivityMethod("recovery", "drop", (tool,), wing) for tool in tools)),
    ))
    programs = (*root.activity_programs, program)
    water_profile = replace(root.water_profile, allowed_pairs=(
        *root.water_profile.allowed_pairs, ("wipe", panel, cloth)))
    water_initial = replace(root.water_initial, adhered=tuple(
        (key, Fraction(1 + seed % 2) if key == panel else amount)
        for key, amount in root.water_initial.adhered))
    environment = replace(root.environment_profile, exposures=tuple(
        (place, Fraction(1, 2) if exposed else Fraction(0),
         "exposed" if exposed else "sheltered") if place == wing else (place, rate, label)
        for place, rate, label in root.environment_profile.exposures))
    version = "generated-annex-1-" + digest([
        root.actors_version, seed, scale, exposed, local_brush, [asdict(p) for p in profiles],
        [asdict(p) for p in programs], canonical_state(water_initial),
        canonical_profile(environment)])[:20]
    campaign = "astra:campaign:generated-annex-" + digest([root.campaign_id, version])[:20]
    representation = replace(root.initial_state.representation, campaign_id=campaign)
    if local_brush:
        # Initial placement only. Subsequent custody and movement stay with
        # their established owners.
        original = placement(representation, brush)
        if original.relation_type != "located_at":
            raise ValueError("The generated brush has no qualified initial location.")
        representation = replace(representation, relations=tuple(
            replace(r, object_entity_id=wing) if r.subject_entity_id == brush else r
            for r in representation.relations))
    movement = fixture_owner.create_persistent_world_movement_runtime_state(representation=representation)
    opened = fixture_owner.create_persistent_world_object_open_close_runtime_state(
        custody_state=fixture_owner.create_persistent_world_object_custody_runtime_state(movement_state=movement),
        object_open_states=root.initial_object_open_states)
    lit = fixture_owner.create_persistent_world_object_lit_runtime_state(
        open_close_state=opened, object_lit_states=root.initial_object_lit_states)
    provenance = replace(root.provenance, fixture_version=version,
        initial_state_digest=fixture_owner.digest_persistent_world_entity_location_representation(representation),
        initial_world_state_digest=fixture_owner.digest_persistent_world_composite_state(
            representation, root.initial_object_open_states),
        initial_int2_world_state_digest=fixture_owner.digest_persistent_world_lit_composite_state(
            opened, root.initial_object_lit_states),
        initial_int3_world_state_digest=fixture_owner.digest_persistent_world_storage_composite_state(lit))
    fixture = GeneratedCommunityFixture(**{**vars(root), "actor_profiles": profiles,
        "campaign_id": campaign, "initial_state": movement, "provenance": provenance,
        "checkpoint_qualification": {**root.checkpoint_qualification, "fixture_campaign_id": campaign},
        "actors_version": version, "water_profile": water_profile, "water_initial": water_initial,
        "environment_profile": environment, "activity_programs": programs})
    GeneratedAnnexApplication.new(fixture=fixture)
    return fixture


class GeneratedAnnexApplication(GeneratedCommunityApplication):
    """Execute through the existing community activity and environmental owners."""
    checkpoint_format = "myravant.generated-annex-1"


def main(argv=None):
    import argparse
    from pathlib import Path
    import sys

    from astra_runtime.myravant_generated_community import route_request
    from astra_runtime.myravant_terminal import run_terminal

    parser = argparse.ArgumentParser(description="Generated annex development worksite")
    parser.add_argument("--seed", type=int, default=0)
    parser.add_argument("--scale", type=int, choices=(1, 2, 3), default=1)
    parser.add_argument("--exposed", action="store_true")
    parser.add_argument("--local-brush", action="store_true")
    paths = parser.add_mutually_exclusive_group(required=True)
    paths.add_argument("--checkpoint", type=Path)
    paths.add_argument("--load", type=Path)
    args = parser.parse_args(argv)
    try:
        fixture = create_generated_annex(seed=args.seed, scale=args.scale,
                                         exposed=args.exposed, local_brush=args.local_brush)
        if args.load is not None:
            app = GeneratedAnnexApplication.restore(fixture=fixture, checkpoint_path=args.load)
        else:
            if args.checkpoint.exists():
                raise ValueError("Existing checkpoints must be opened with --load.")
            app = GeneratedAnnexApplication.new(fixture=fixture, checkpoint_path=args.checkpoint)
            app.save()
    except (ValueError, OSError) as exc:
        parser.exit(2, str(exc) + "\n")
    return run_terminal(app, input_stream=sys.stdin, output_stream=sys.stdout,
                        specialized_router=route_request, resumed=args.load is not None)


if __name__ == "__main__":
    raise SystemExit(main())
