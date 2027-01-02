"""Opt-in generated worksite with DEC635 independent upkeep.

This bounded development instance composes the existing generated locality and
activity owners. It creates no ecological, physiological or institutional law.
"""
from dataclasses import asdict, dataclass, replace
from fractions import Fraction

from astra_runtime import myravant_play_fixture as fixture_owner
from astra_runtime.myravant_activity_application import ActivityApplication
from astra_runtime.myravant_investigation_application import InvestigationApplication
from astra_runtime.myravant_investigation_neutral import _build_neutral
from astra_runtime.myravant_actor_activity import ActivityMethod, ActivityProgram, ActivityStage
from astra_runtime.myravant_tarrow_activity import ActivityFixture
from astra_runtime.domain.persistent_world_material import digest
from astra_runtime.domain.persistent_world_water_cleaning import canonical_state
from astra_runtime.domain.persistent_world_timed_environment import canonical_profile


@dataclass(frozen=True)
class GeneratedCommunityFixture(ActivityFixture):
    @property
    def locality_help(self):
        return ("Generated development worksite. Use go east to enter the workshop. "
                "Wait to observe residents working. Ask <resident> about activity locally "
                "for their last communicated status. Inspect visible tools and panels, "
                "or pick up and drop a tool to change its availability. "
                "Save and resume with the same seed and scale.")


def create_generated_community(*, seed=0, scale=1):
    if type(seed) is not int or not 0 <= seed <= 65535 or type(scale) is not int or not 1 <= scale <= 3:
        raise ValueError("A bounded generated seed and connected scale are required.")
    root = _build_neutral(generated_case="resources", generated_seed=seed,
                          generated_scale=scale, reverse=bool(seed % 2), standing=False)
    uid = lambda key: next(p.entity_id for p in (
        *root.place_presentations, *root.object_presentations, *root.actor_presentations)
        if p.entity_id.endswith("-" + key))
    studio, brush, cloth = uid("studio"), uid("brush"), uid("cloth")
    assembly = root.assemblies[0]
    profiles, programs = [], []
    # Only the two workshop residents have this scoped activity. Annex workers
    # retain their generated profiles and have no implied knowledge of it.
    for profile in root.actor_profiles:
        panel = next((target for target, tool, method in profile.cleaning_pairs
                      if tool == brush and method == "scrub"), None)
        if panel is None or profile.actor_id not in {uid("jun"), uid("sol")}:
            profiles.append(profile)
            continue
        alternate = profile.actor_id == uid("jun")
        pairs = profile.cleaning_pairs + (((panel, cloth, "wipe"),) if alternate else ())
        profiles.append(replace(profile, methods=("scrub", "wipe") if alternate else ("scrub",), cleaning_pairs=pairs,
                                standing_kind=None, standing_method=None,
                                standing_participants=(), standing_place=None))
        programs.append(ActivityProgram("workshop upkeep", profile.actor_id, (
            ActivityStage((ActivityMethod("cleaning", "scrub", (panel, brush), studio),
                           *((ActivityMethod("cleaning", "wipe", (panel, cloth), studio),)
                             if alternate else ()))),
            ActivityStage((ActivityMethod("assembly", assembly.name,
                           (assembly.left, assembly.right, assembly.fastener), assembly.place),)),
            ActivityStage((ActivityMethod("recovery", "drop", (brush,), studio),
                           *((ActivityMethod("recovery", "drop", (cloth,), studio),)
                             if alternate else ()))),
        )))
    # Existing wipe transition, with an explicit local target/tool qualification.
    extra_pairs = tuple(("wipe", target, cloth) for p in profiles
                        for target, tool, method in p.cleaning_pairs if tool == cloth and method == "wipe")
    water_profile = replace(root.water_profile,
                            allowed_pairs=(*root.water_profile.allowed_pairs, *extra_pairs))
    # Local initial residue loads vary by recipe. These are finite surface
    # stocks in the existing water owner, with no implied replenishment.
    loads = {uid("panel-a"): Fraction(1 + seed % 2),
             uid("panel-b"): Fraction(2 - seed % 2)}
    water_initial = replace(root.water_initial, adhered=tuple(
        (key, loads.get(key, amount)) for key, amount in root.water_initial.adhered))
    environment = replace(root.environment_profile, exposures=tuple(
        (place, Fraction(0), "sheltered") if place == studio else (place, rate, label)
        for place, rate, label in root.environment_profile.exposures))
    # The owner profile and full recipe are bound into the checkpoint identity.
    version = "generated-community-dec635-1-" + digest([
        root.actors_version, seed, scale, [asdict(p) for p in profiles],
        [asdict(p) for p in programs], extra_pairs, canonical_state(water_initial),
        canonical_profile(environment)])[:20]
    # This is a new initial campaign, with a different stock/profile binding
    # from the source worksite. Keep all owner-generated entity identities.
    campaign = "astra:campaign:generated-community-" + digest([root.campaign_id, version])[:20]
    representation = replace(root.initial_state.representation, campaign_id=campaign)
    movement = fixture_owner.create_persistent_world_movement_runtime_state(representation=representation)
    opened = fixture_owner.create_persistent_world_object_open_close_runtime_state(
        custody_state=fixture_owner.create_persistent_world_object_custody_runtime_state(movement_state=movement),
        object_open_states=root.initial_object_open_states)
    lit = fixture_owner.create_persistent_world_object_lit_runtime_state(
        open_close_state=opened, object_lit_states=root.initial_object_lit_states)
    provenance = replace(root.provenance,
        fixture_version=version,
        initial_state_digest=fixture_owner.digest_persistent_world_entity_location_representation(representation),
        initial_world_state_digest=fixture_owner.digest_persistent_world_composite_state(
            representation, root.initial_object_open_states),
        initial_int2_world_state_digest=fixture_owner.digest_persistent_world_lit_composite_state(
            opened, root.initial_object_lit_states),
        initial_int3_world_state_digest=fixture_owner.digest_persistent_world_storage_composite_state(lit))
    qualification = {**root.checkpoint_qualification, "fixture_campaign_id": campaign}
    fixture = GeneratedCommunityFixture(**{**vars(root), "actor_profiles": tuple(profiles),
        "campaign_id": campaign, "initial_state": movement, "provenance": provenance,
        "checkpoint_qualification": qualification,
        "actors_version": version, "water_profile": water_profile, "water_initial": water_initial,
        "environment_profile": environment,
        "object_presentations": tuple(replace(p, name="Workshop Rag") if p.entity_id == cloth
                                      else p for p in root.object_presentations)},
        activity_case="independent", activity_programs=tuple(programs),
        structures_case="generated-community")
    # Construction is detached. Admission is through the same owner validation
    # used on execution and restore.
    GeneratedCommunityApplication.new(fixture=fixture)
    return fixture


class GeneratedCommunityApplication(ActivityApplication, InvestigationApplication):
    """Existing activity and evidence procedures on a generated root."""

    checkpoint_format = "myravant.generated-community-dec635-1"

    def look(self):
        from astra_runtime.myravant_generated_scene import describe_generated_scene
        return describe_generated_scene(self, super().look())

    def _checkpoint_profile(self):
        # No cover is declared for this root. Bind the same existing surface
        # and activity policies without requesting a structures cover profile.
        return {"investigation": InvestigationApplication._checkpoint_profile(self),
                "surface_policy": self.fixture.surface_policy,
                "activity_case": self.fixture.activity_case,
                "programs": [asdict(p) for p in self.fixture.activity_programs],
                "stage_policy": "finite-actor-local-alternatives-later-interval-1",
                "independent_policy": "DEC635-witnessed-maintenance-fresh-alternate-2",
                "recovery_policy": "handled-tools-in-receipt-order-2"}

    def _exposure_rate_overrides(self, exposures):
        # This generated root declares no qualified cover.
        return None


def route_request(application, raw):
    from astra_runtime.myravant_tarrow_investigation import (
        execute_investigation_request, parse_investigation_request,
    )
    from astra_runtime.myravant_tarrow_activity import execute_activity_request
    from astra_runtime.myravant_terminal_capabilities import execute_bounded_terminal_request
    import re

    command = " ".join(raw.strip().casefold().split())
    if (re.fullmatch(r"ask .+? to undertake .+|ask .+? about activity|ask .+? to cancel activity",
                     command)):
        return execute_activity_request(application, raw)
    if parse_investigation_request(raw) is not None:
        return execute_investigation_request(application, raw)
    return execute_bounded_terminal_request(application, raw)


def main(argv=None):
    import argparse
    import sys
    from pathlib import Path
    from astra_runtime.myravant_terminal import run_terminal

    parser = argparse.ArgumentParser(description="Generated development worksite")
    parser.add_argument("--seed", type=int, default=0)
    parser.add_argument("--scale", type=int, choices=(1, 2, 3), default=1)
    paths = parser.add_mutually_exclusive_group(required=True)
    paths.add_argument("--checkpoint", type=Path)
    paths.add_argument("--load", type=Path)
    args = parser.parse_args(argv)
    try:
        fixture = create_generated_community(seed=args.seed, scale=args.scale)
        if args.load is not None:
            app = GeneratedCommunityApplication.restore(fixture=fixture, checkpoint_path=args.load)
        else:
            if args.checkpoint.exists():
                raise ValueError("Existing checkpoints must be opened with --load.")
            app = GeneratedCommunityApplication.new(fixture=fixture, checkpoint_path=args.checkpoint)
            app.save()
    except (ValueError, OSError) as exc:
        parser.exit(2, str(exc) + "\n")
    return run_terminal(app, input_stream=sys.stdin, output_stream=sys.stdout,
                        specialized_router=route_request, resumed=args.load is not None)


if __name__ == "__main__":
    raise SystemExit(main())
