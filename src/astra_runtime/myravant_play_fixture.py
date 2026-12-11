"""Bounded native fixture for the first human-playable Myravant terminal slice.

This module contains only fixture-local world facts and qualification material
needed to exercise already-implemented R4-B, R4-C, R4-D, and R4-E behavior. It is not
a generalized topology, legality, opportunity, persistence, visibility, or
content system.
"""

from __future__ import annotations

from astra_runtime.myravant_posture import (
    PostureProfile, PostureMovementLicense, PostureEvent, digest_posture_profile,
)


import hashlib
import json
from dataclasses import dataclass
from types import MappingProxyType
from typing import Mapping

from astra_runtime.domain.persistent_world_entity_location_representation import (
    CARRIED_BY_RELATION_TYPE,
    CONTAINED_BY_RELATION_TYPE,
    LOCATED_AT_RELATION_TYPE,
    PersistentWorldEntityLocationRepresentation,
    create_located_at_relation,
    create_persistent_world_entity,
    create_persistent_world_entity_location_representation,
)
from astra_runtime.domain.persistent_world_movement_integration import (
    MovementOpportunityEvidence,
    MovementSpatialEvidence,
    PersistentWorldMovementRuntimeState,
    create_movement_opportunity_evidence,
    create_movement_spatial_evidence,
    create_persistent_world_movement_runtime_state,
    digest_persistent_world_entity_location_representation,
)
from astra_runtime.domain.persistent_world_actor_object_handoff import (
    ActorObjectHandoffOpportunityEvidence,
    ActorObjectHandoffQualificationEvidence,
    ActorObjectHandoffSpatialEvidence,
    create_actor_object_handoff_opportunity_evidence,
    create_actor_object_handoff_qualification_evidence,
    create_actor_object_handoff_spatial_evidence,
)
from astra_runtime.domain.persistent_world_object_custody_transfer import (
    CustodyOpportunityEvidence,
    CustodyQualificationEvidence,
    create_persistent_world_object_custody_runtime_state,
    create_custody_opportunity_evidence,
    create_custody_qualification_evidence,
)
from astra_runtime.domain.persistent_world_object_displacement import (
    ObjectDisplacementOpportunityEvidence,
    ObjectDisplacementQualificationEvidence,
    ObjectDisplacementSpatialEvidence,
    create_object_displacement_opportunity_evidence,
    create_object_displacement_qualification_evidence,
    create_object_displacement_spatial_evidence,
)
from astra_runtime.domain.persistent_world_object_open_close import (
    ObjectOpenCloseOpportunityEvidence,
    ObjectOpenCloseQualificationEvidence,
    PersistentWorldObjectOpenState,
    create_persistent_world_object_open_close_runtime_state,
    create_object_open_close_opportunity_evidence,
    create_object_open_close_qualification_evidence,
    create_persistent_world_object_open_state,
    digest_persistent_world_composite_state,
)
from astra_runtime.domain.persistent_world_object_lit_state import (
    ObjectLitStateOpportunityEvidence,
    ObjectLitStateQualificationEvidence,
    PersistentWorldObjectLitState,
    create_object_lit_state_opportunity_evidence,
    create_object_lit_state_qualification_evidence,
    create_persistent_world_object_lit_state,
    create_persistent_world_object_lit_runtime_state,
    digest_persistent_world_lit_composite_state,
    digest_persistent_world_object_lit_states,
)
from astra_runtime.domain.persistent_world_object_storage_transfer import (
    ObjectStorageOpportunityEvidence,
    ObjectStorageQualificationEvidence,
    create_object_storage_opportunity_evidence,
    create_object_storage_qualification_evidence,
    digest_persistent_world_storage_composite_state,
)
from astra_runtime.kernel.record_identity import build_record_id


FIXTURE_ID = "myravant-native-terminal-g1"
FIXTURE_VERSION = "0.2.1"
FIXTURE_AMBIENT_VISUAL_PROFILE_VERSION = "comp1-v1"
FIXTURE_AMBIENT_VISUAL_CONDITION_DIGEST = (
    "2cb0800bc31c0e4844b25b82fad5c0ed421898b59c3d13c109ea475f05ddfb34"
)
AFQR17_FIXTURE_ENVIRONMENT_OWNER = "AFQR-17"
AFQR20_FIXTURE_SENSING_OWNER = "AFQR-20"
AMBIENT_VISUAL_CONDITIONS = frozenset({"sufficient", "insufficient"})
FIXTURE_STATUS = "development_validation_content"
FIXTURE_CANON = False
FIXTURE_DEFAULT_WORLD = False
FIXTURE_ORIGIN_WORKSTREAM = "TERMINAL-PLAY-G1"
FIXTURE_ORIGIN_MERGE_COMMIT = "5429cdddf9dc71831fbb5ceab302e83e7f6e0f0c"
FIXTURE_ORIGIN_MERGED_AT = "2026-09-22T05:39:13Z"
FIXTURE_G1_BASELINE_SHA = "55461eb5ab9ac373cca9fa7b978ce71d0a11669c"
FIXTURE_INITIAL_STATE_DIGEST = (
    "6034a438607cfbe096a8ef7e7c11f7912bf02b4dc92b23c9cecd89ccf26fd35c"
)
FIXTURE_INITIAL_WORLD_STATE_DIGEST = (
    "46d1a4b67b1045a87efbba4f79429ae2370d35aeff8de2954c78f6580265cfe7"
)
FIXTURE_INITIAL_OBJECT_LIT_STATE_DIGEST = (
    "db500e8154586baef322759b6c12690326a52beb79762b40019fd4f06f4d8679"
)
FIXTURE_INT2_INITIAL_WORLD_STATE_DIGEST = (
    "a5e5f5ad8f1295a787219e10f27401e3dbcf6a12e725a97230cb618245353f2f"
)
FIXTURE_INT3_INITIAL_WORLD_STATE_DIGEST = (
    "15d06c3da065020878792cc774d4cf51998094ddd9b76a68eb5da77b26380094"
)
FIXTURE_PLAYABLE_NEED_REFS = (
    "R4-B",
    "R4-C",
    "R4-D",
    "TERMINAL-PLAY-G1",
    "TERMINAL-PLAY-OBS-1",
    "TERMINAL-PLAY-INT-1",
    "TERMINAL-PLAY-INT-2",
    "TERMINAL-PLAY-INT-3",
    "TERMINAL-PLAY-COMP-1",
    "TERMINAL-PLAY-COMP-2",
    "TERMINAL-PLAY-WORLD-1",
    "TERMINAL-PLAY-WORLD-2",
    "R4-E-readiness",
)
FIXTURE_REQUIREMENT_REFS = (
    "REQ-PROD-002",
    "REQ-PROD-003",
    "REQ-PROD-004",
    "REQ-PROD-006",
    "REQ-PROD-012",
    "REQ-PROD-013",
    "REQ-PROD-017",
)
FIXTURE_DIRECT_EXTERNAL_CONTENT_CONSULTED_DURING_G1 = False
FIXTURE_ORIGINALITY_REVIEW_STATUS = (
    "g0_review_complete_no_specific_source_derivation_detected"
)

CAMPAIGN_ID = "astra:campaign:myravant-terminal-g1"
PLAYER_ID = "astra:entity:terminal-traveler"
WORKSHOP_ID = "astra:entity:workshop"
YARD_ID = "astra:entity:yard"
ORCHARD_PATH_ID = "astra:entity:orchard-path"
GATEHOUSE_ID = "astra:entity:gatehouse"
LANTERN_ID = "astra:entity:brass-lantern"
TOOL_CHEST_ID = "astra:entity:tool-chest"
WAYSTONE_ID = "astra:entity:weathered-waystone"
GROUNDSKEEPER_ID = "astra:entity:groundskeeper"

CARDINAL_DIRECTIONS = frozenset({"north", "south", "east", "west"})


class MyravantPlayFixtureError(ValueError):
    """Base error for bounded terminal-fixture operations."""


class UnknownFixturePlaceError(MyravantPlayFixtureError):
    """Raised when fixture presentation is requested for an unknown place."""


class UnavailableFixtureMovementError(MyravantPlayFixtureError):
    """Raised when the bounded fixture has no route for a requested direction."""


class UnavailableFixtureObservationError(MyravantPlayFixtureError):
    """Raised when a directional observation request is structurally invalid."""


class UnavailableFixtureDisplacementError(MyravantPlayFixtureError):
    """Raised when no bounded object-displacement route is qualified."""


class UnavailableFixtureCustodyError(MyravantPlayFixtureError):
    """Raised when bounded fixture custody policy cannot qualify a request."""


class UnavailableFixtureHandoffError(MyravantPlayFixtureError):
    """Raised when no bounded voluntary actor-object handoff is qualified."""


@dataclass(frozen=True, kw_only=True)
class PublicEntityPresentation:
    entity_id: str
    name: str
    description: str = ""


@dataclass(frozen=True, kw_only=True)
class FixtureMovementRoute:
    source_place_id: str
    direction: str
    destination_place_id: str


@dataclass(frozen=True, kw_only=True)
class FixtureMovementMethodRoute:
    """Noncanonical clearance for a specific technique on one real corridor.

    A technique never changes AFQR-18 spatial route ownership; the fixture
    qualifies method-specific AFQR-19 opportunity. Obstruction bypass must
    be explicitly licensed, not inferred from the verb 'crawl'.
    """

    source_place_id: str
    direction: str
    method: str
    bypass_obstruction: bool = False


@dataclass(frozen=True, kw_only=True)
class FixtureMovementObstructionLicense:
    """One explicitly licensed route obstruction, never generic co-location."""

    source_place_id: str
    direction: str
    blocking_object_entity_id: str
    blocking_object_place_id: str


@dataclass(frozen=True, kw_only=True)
class FixtureObjectDisplacementRoute:
    object_entity_id: str
    source_place_id: str
    direction: str
    destination_place_id: str
    method: str = "throw"
    # Noncanonical route opportunity, not an intrinsic law of containers.
    required_open_state: str | None = None


@dataclass(frozen=True, kw_only=True)
class FixtureActorObjectHandoffRoute:
    object_entity_id: str
    source_actor_entity_id: str
    recipient_actor_entity_id: str
    method: str = "handoff"


@dataclass(frozen=True, kw_only=True)
class FixtureRequestedObjectStateRoute:
    actor_entity_id: str
    object_entity_id: str
    operation: str


@dataclass(frozen=True, kw_only=True)
class FixtureDirectionalObservationLicense:
    """Fixture-local sensing fact; it is not movement reachability."""

    source_place_id: str
    direction: str
    target_place_id: str


@dataclass(frozen=True, kw_only=True)
class FixtureDirectionalObservationEvidence:
    """Derived AFQR-20 directional evidence; never authoritative state."""

    evidence_id: str
    observer_entity_id: str
    source_place_id: str
    direction: str
    target_place_id: str | None
    observable: bool
    basis: str
    semantic_owner: str = AFQR20_FIXTURE_SENSING_OWNER


@dataclass(frozen=True, kw_only=True)
class FixtureActorContactEvidence:
    """Read-only, fixture-licensed nonvisual contact; not a memory event."""

    evidence_id: str
    observer_entity_id: str
    target_entity_id: str
    place_id: str
    contacted: bool
    basis: str
    semantic_owner: str = AFQR20_FIXTURE_SENSING_OWNER


@dataclass(frozen=True, kw_only=True)
class FixtureVisualObservationEvidence:
    """Derived AFQR-20 evidence; never authoritative state or actor knowledge."""

    evidence_id: str
    observer_entity_id: str
    target_entity_id: str
    place_id: str
    ambient_condition: str
    local_light_available: bool
    observable: bool
    basis: str
    semantic_owner: str = AFQR20_FIXTURE_SENSING_OWNER


def digest_fixture_ambient_visual_conditions(
    conditions: Mapping[str, str],
) -> str:
    normalized = dict(sorted(conditions.items()))
    if any(value not in AMBIENT_VISUAL_CONDITIONS for value in normalized.values()):
        raise MyravantPlayFixtureError(
            "ambient visual conditions must be sufficient or insufficient"
        )
    material = {
        "state_family": "afqr17_fixture_ambient_visual_condition",
        "semantic_owner": AFQR17_FIXTURE_ENVIRONMENT_OWNER,
        "conditions": normalized,
    }
    canonical = json.dumps(
        material,
        sort_keys=True,
        separators=(",", ":"),
        ensure_ascii=True,
        allow_nan=False,
    )
    return hashlib.sha256(canonical.encode("utf-8")).hexdigest()


@dataclass(frozen=True, kw_only=True)
class FixtureProvenanceReceipt:
    fixture_id: str
    fixture_version: str
    fixture_status: str
    canon: bool
    default_world: bool
    origin_workstream: str
    origin_merge_commit: str
    origin_merged_at: str
    g1_baseline_sha: str
    playable_need_refs: tuple[str, ...]
    requirement_refs: tuple[str, ...]
    direct_external_content_consulted_during_g1: bool
    originality_review_status: str
    initial_state_digest: str
    initial_world_state_digest: str
    initial_object_lit_state_digest: str
    initial_int2_world_state_digest: str
    initial_int3_world_state_digest: str
    ambient_visual_profile_version: str
    ambient_visual_condition_digest: str


@dataclass(frozen=True, kw_only=True)
class EmbodimentPresentation:
    name: str
    configuration_commands: tuple[tuple[str, str], ...]

    @property
    def primary_commands(self) -> dict[str, str]:
        commands = {}
        for phrase, configuration in self.configuration_commands:
            commands.setdefault(configuration, phrase)
        return commands


@dataclass(frozen=True, kw_only=True)
class MyravantPlayFixture:
    campaign_id: str
    player_entity_id: str
    initial_state: PersistentWorldMovementRuntimeState
    initial_object_open_states: tuple[PersistentWorldObjectOpenState, ...]
    initial_object_lit_states: tuple[PersistentWorldObjectLitState, ...]
    ambient_visual_conditions: Mapping[str, str]
    ambient_visual_profile_version: str
    place_presentations: tuple[PublicEntityPresentation, ...]
    object_presentations: tuple[PublicEntityPresentation, ...]
    actor_presentations: tuple[PublicEntityPresentation, ...]
    movement_routes: tuple[FixtureMovementRoute, ...]
    checkpoint_qualification: Mapping[str, object]
    provenance: FixtureProvenanceReceipt
    directional_observation_licenses: tuple[
        FixtureDirectionalObservationLicense, ...
    ] = ()
    object_displacement_routes: tuple[
        FixtureObjectDisplacementRoute, ...
    ] = ()
    actor_object_handoff_routes: tuple[
        FixtureActorObjectHandoffRoute, ...
    ] = ()
    requested_object_state_routes: tuple[
        FixtureRequestedObjectStateRoute, ...
    ] = ()
    movement_obstruction_licenses: tuple[
        FixtureMovementObstructionLicense, ...
    ] = ()
    movement_method_routes: tuple[FixtureMovementMethodRoute, ...] = ()
    posture_profile: PostureProfile | None = None
    posture_movement_licenses: tuple[PostureMovementLicense, ...] = ()
    embodiment: EmbodimentPresentation | None = None
    # Explicit scenario qualifications; defaults preserve the historical fixture.
    fixed_object_ids: tuple[str, ...] = ()
    light_source_id: str = LANTERN_ID
    storage_pairs: tuple[tuple[str, str], ...] = ((LANTERN_ID, TOOL_CHEST_ID),)
    stock_world_routine: bool = True
    specialist_routes: tuple[str, ...] | None = None
    # Presentation grouping only. Current position remains an AFQR-18 place.
    position_areas: tuple[tuple[str, str], ...] = ()
    # Presentation-only aliases and locally readable exit signs.
    signposted_routes: tuple[tuple[str, str], ...] = ()
    public_input_aliases: tuple[tuple[str, tuple[str, ...]], ...] = ()

    def __post_init__(self) -> None:
        if type(self.stock_world_routine) is not bool:
            raise MyravantPlayFixtureError("world routine admission must be explicit bool")
        if len(set(self.fixed_object_ids)) != len(self.fixed_object_ids) or not set(self.fixed_object_ids) <= {p.entity_id for p in self.object_presentations}:
            raise MyravantPlayFixtureError("fixed objects must be distinct declared objects")
        profile = self.posture_profile
        if profile is not None and (
            type(profile) is not PostureProfile or profile.actor_id != self.player_entity_id
            or not set(profile.places) <= {p.entity_id for p in self.place_presentations}
        ):
            raise MyravantPlayFixtureError("posture profile escaped its actor or places")
        if self.embodiment is not None:
            if type(self.embodiment) is not EmbodimentPresentation or profile is None:
                raise MyravantPlayFixtureError("embodiment presentation requires a posture profile")
            commands = self.embodiment.configuration_commands
            if (
                not isinstance(self.embodiment.name, str) or not self.embodiment.name.strip()
                or type(commands) is not tuple
                or any(
                    type(pair) is not tuple or len(pair) != 2
                    or any(type(value) is not str for value in pair)
                    for pair in commands
                )
                or len({phrase for phrase, _ in commands}) != len(commands)
                or {configuration for _, configuration in commands} != set(profile.configurations)
                or any(
                    not phrase or phrase != " ".join(phrase.casefold().split())
                    or not all(word.isalpha() for word in phrase.split())
                    or {"then", "and", "while"}.intersection(phrase.split())
                    for phrase, _ in commands
                )
            ):
                raise MyravantPlayFixtureError("invalid embodiment configuration commands")
        for license in self.posture_movement_licenses:
            if (
                type(license) is not PostureMovementLicense or profile is None
                or license.profile_id != profile.profile_id
                or type(license.version) is not int or license.version != profile.version
                or license.method != "walk" or not license.configurations
                or type(license.configurations) is not tuple
                or not set(license.configurations) <= set(profile.configurations)
                or not any(r.source_place_id == license.source_place_id
                           and r.direction == license.direction for r in self.movement_routes)
                or not any(o.source_place_id == license.source_place_id
                           and o.direction == license.direction
                           for o in self.movement_obstruction_licenses)
            ):
                raise MyravantPlayFixtureError("unqualified posture movement declaration")
        object.__setattr__(
            self,
            "checkpoint_qualification",
            MappingProxyType(dict(self.checkpoint_qualification)),
        )
        object.__setattr__(
            self,
            "ambient_visual_conditions",
            MappingProxyType(dict(self.ambient_visual_conditions)),
        )
        if self.ambient_visual_profile_version != FIXTURE_AMBIENT_VISUAL_PROFILE_VERSION:
            raise MyravantPlayFixtureError(
                "ambient visual profile version disagrees with fixture constant"
            )
        place_ids = {
            presentation.entity_id
            for presentation in self.place_presentations
        }
        if set(self.ambient_visual_conditions) != place_ids:
            raise MyravantPlayFixtureError(
                "ambient visual conditions must cover every bounded fixture place"
            )
        if any(
            value not in AMBIENT_VISUAL_CONDITIONS
            for value in self.ambient_visual_conditions.values()
        ):
            raise MyravantPlayFixtureError(
                "ambient visual conditions must be sufficient or insufficient"
            )
        declared_ids = [
            *(item.entity_id for item in self.place_presentations),
            *(item.entity_id for item in self.object_presentations),
            *(item.entity_id for item in self.actor_presentations),
        ]
        if len(declared_ids) != len(set(declared_ids)):
            raise MyravantPlayFixtureError(
                "place/object/actor presentation identities must be disjoint"
            )

        route_keys = [(r.source_place_id, r.direction) for r in self.movement_routes]
        if (len(route_keys) != len(set(route_keys))
            or any(r.source_place_id not in place_ids or r.destination_place_id not in place_ids
                   or r.direction not in CARDINAL_DIRECTIONS
                   or r.source_place_id == r.destination_place_id for r in self.movement_routes)):
            raise MyravantPlayFixtureError("movement corridors require unique declared endpoints and directions")
        if (len(set(self.signposted_routes)) != len(self.signposted_routes)
                or not set(self.signposted_routes) <= set(route_keys)):
            raise MyravantPlayFixtureError("navigation signs must refer to unique declared corridors")
        alias_ids = [entity for entity, _ in self.public_input_aliases]
        if (len(set(alias_ids)) != len(alias_ids) or not set(alias_ids) <= set(declared_ids)
                or any(not names or any(not isinstance(name, str) or not name.strip() for name in names)
                       for _, names in self.public_input_aliases)):
            raise MyravantPlayFixtureError("input aliases must describe declared public presentations")
        directional_keys: list[tuple[str, str]] = []
        for observation_license in self.directional_observation_licenses:
            if observation_license.source_place_id not in place_ids:
                raise MyravantPlayFixtureError(
                    "directional observation source must be a fixture place"
                )
            if observation_license.target_place_id not in place_ids:
                raise MyravantPlayFixtureError(
                    "directional observation target must be a fixture place"
                )
            if observation_license.direction not in CARDINAL_DIRECTIONS:
                raise MyravantPlayFixtureError(
                    "directional observation direction must be cardinal"
                )
            directional_keys.append((
                observation_license.source_place_id,
                observation_license.direction,
            ))
        if len(directional_keys) != len(set(directional_keys)):
            raise MyravantPlayFixtureError(
                "directional observation licenses must be unique by source/direction"
            )

        position_ids = [position for position,area in self.position_areas]
        if (len(position_ids) != len(set(position_ids))
            or any(position not in place_ids or area not in place_ids
                   or position == area or area in position_ids
                   for position,area in self.position_areas)):
            raise MyravantPlayFixtureError("positions require distinct declared presentation areas")
        object_ids = {
            presentation.entity_id
            for presentation in self.object_presentations
        }
        method_keys: list[tuple[str, str, str]] = []
        for license in self.movement_method_routes:
            if license.method not in {"crawl"}:
                raise MyravantPlayFixtureError(
                    "unqualified fixture traversal method"
                )
            if not any(
                route.source_place_id == license.source_place_id
                and route.direction == license.direction
                for route in self.movement_routes
            ):
                raise MyravantPlayFixtureError(
                    "fixture traversal method has no actual corridor"
                )
            if type(license.bypass_obstruction) is not bool:
                raise MyravantPlayFixtureError(
                    "traversal bypass qualification must be boolean"
                )
            if license.bypass_obstruction and not any(
                obstacle.source_place_id == license.source_place_id
                and obstacle.direction == license.direction
                for obstacle in self.movement_obstruction_licenses
            ):
                raise MyravantPlayFixtureError(
                    "method bypass must reference an explicit obstruction"
                )
            method_keys.append((
                license.source_place_id, license.direction, license.method,
            ))
        if len(method_keys) != len(set(method_keys)):
            raise MyravantPlayFixtureError(
                "duplicate fixture traversal method qualification"
            )

        obstruction_keys: list[tuple[str, str]] = []
        for license in self.movement_obstruction_licenses:
            if license.blocking_object_entity_id not in object_ids:
                raise MyravantPlayFixtureError(
                    "movement obstruction must identify an explicit fixture object"
                )
            if license.blocking_object_place_id not in place_ids:
                raise MyravantPlayFixtureError(
                    "movement obstruction must identify an explicit fixture place"
                )
            if not any(
                route.source_place_id == license.source_place_id
                and route.direction == license.direction
                for route in self.movement_routes
            ):
                raise MyravantPlayFixtureError(
                    "movement obstruction must identify an existing movement route"
                )
            obstruction_keys.append((license.source_place_id, license.direction))
        if len(obstruction_keys) != len(set(obstruction_keys)):
            raise MyravantPlayFixtureError(
                "movement obstruction licenses must be unique by route"
            )
        displacement_keys: list[tuple[str, str, str, str]] = []
        for route in self.object_displacement_routes:
            if route.object_entity_id not in object_ids:
                raise MyravantPlayFixtureError(
                    "object displacement route target must be a fixture object"
                )
            if (
                route.source_place_id not in place_ids
                or route.destination_place_id not in place_ids
            ):
                raise MyravantPlayFixtureError(
                    "object displacement route endpoints must be fixture places"
                )
            if route.direction not in CARDINAL_DIRECTIONS:
                raise MyravantPlayFixtureError(
                    "object displacement route direction must be cardinal"
                )
            if route.method not in {"throw", "push", "slide", "drag"}:
                raise MyravantPlayFixtureError(
                    "fixture displacement method is not registered"
                )
            if route.required_open_state not in {None, "closed"}:
                raise MyravantPlayFixtureError(
                    "fixture displacement condition must be absent or closed"
                )
            if (
                route.required_open_state is not None
                and route.object_entity_id not in {
                    item.object_entity_id for item in self.initial_object_open_states
                }
            ):
                raise MyravantPlayFixtureError(
                    "conditioned displacement object must support open/close state"
                )
            displacement_keys.append(
                (
                    route.object_entity_id,
                    route.source_place_id,
                    route.direction,
                    route.method,
                )
            )
        if len(displacement_keys) != len(set(displacement_keys)):
            raise MyravantPlayFixtureError(
                "object displacement routes must be unique by "
                "object/source/direction/method"
            )

        actor_ids = {
            self.player_entity_id,
            *(presentation.entity_id for presentation in self.actor_presentations),
        }
        handoff_keys: list[tuple[str, str, str, str]] = []
        for route in self.actor_object_handoff_routes:
            if route.object_entity_id not in object_ids:
                raise MyravantPlayFixtureError(
                    "actor-object handoff target must be a fixture object"
                )
            if (
                route.source_actor_entity_id not in actor_ids
                or route.recipient_actor_entity_id not in actor_ids
            ):
                raise MyravantPlayFixtureError(
                    "actor-object handoff actors must be fixture actors"
                )
            if route.source_actor_entity_id == route.recipient_actor_entity_id:
                raise MyravantPlayFixtureError(
                    "actor-object handoff actors must differ"
                )
            if route.method != "handoff":
                raise MyravantPlayFixtureError(
                    "VSM-6 fixture supports only handoff method"
                )
            handoff_keys.append(
                (
                    route.object_entity_id,
                    route.source_actor_entity_id,
                    route.recipient_actor_entity_id,
                    route.method,
                )
            )
        if len(handoff_keys) != len(set(handoff_keys)):
            raise MyravantPlayFixtureError(
                "actor-object handoff routes must be unique"
            )

        requested_state_keys: list[tuple[str, str, str]] = []
        for route in self.requested_object_state_routes:
            if route.actor_entity_id not in actor_ids:
                raise MyravantPlayFixtureError(
                    "requested object-state actor must be a fixture actor"
                )
            if route.object_entity_id not in object_ids:
                raise MyravantPlayFixtureError(
                    "requested object-state target must be a fixture object"
                )
            if route.operation not in {"open", "close"}:
                raise MyravantPlayFixtureError(
                    "requested object-state operation must be open or close"
                )
            requested_state_keys.append(
                (
                    route.actor_entity_id,
                    route.object_entity_id,
                    route.operation,
                )
            )
        if len(requested_state_keys) != len(set(requested_state_keys)):
            raise MyravantPlayFixtureError(
                "requested object-state routes must be unique"
            )

    def place_presentation(self, place_id: str) -> PublicEntityPresentation:
        for presentation in self.place_presentations:
            if presentation.entity_id == place_id:
                return presentation
        raise UnknownFixturePlaceError(f"unknown fixture place: {place_id!r}")

    def resolve_place_reference(self, reference: str) -> str:
        """Resolve declared presentation only; never infer a reachable route."""
        normalized = " ".join(reference.casefold().replace("-", " ").split())
        matches = []
        for item in self.place_presentations:
            name = " ".join(item.name.casefold().replace("-", " ").split())
            local = " ".join(item.entity_id.rsplit(":", 1)[-1].casefold().replace("-", " ").split())
            if normalized and normalized in {name, local, name.split()[0] if name else ""}:
                matches.append(item.entity_id)
        if len(matches) != 1:
            raise UnknownFixturePlaceError("place reference is unknown or ambiguous")
        return matches[0]

    def ambient_visual_condition_for(self, place_id: str) -> str:
        try:
            return self.ambient_visual_conditions[place_id]
        except KeyError as exc:
            raise UnknownFixturePlaceError(
                f"no bounded ambient visual condition for place: {place_id!r}"
            ) from exc

    def visual_observation_evidence(
        self,
        *,
        observer_entity_id: str,
        target_entity_id: str,
        place_id: str,
        local_light_available: bool,
    ) -> FixtureVisualObservationEvidence:
        """Preserve COMP-1's explicitly player-only visual observation route."""

        if observer_entity_id != self.player_entity_id:
            raise MyravantPlayFixtureError(
                "COMP-1 supports only the bounded fixture player observer"
            )
        return self._qualified_visual_evidence(
            observer_entity_id=observer_entity_id,
            target_entity_id=target_entity_id,
            place_id=place_id,
            local_light_available=local_light_available,
            evidence_prefix="comp1-visual",
        )

    def actor_visual_observation_evidence(
        self,
        *,
        observer_entity_id: str,
        target_entity_id: str,
        place_id: str,
        local_light_available: bool,
    ) -> FixtureVisualObservationEvidence:
        """C-3 Groundskeeper sensing qualification; no player-visibility proxy."""

        if observer_entity_id != GROUNDSKEEPER_ID:
            raise MyravantPlayFixtureError(
                "C-3 visual sensing supports only the declared Groundskeeper"
            )
        return self._qualified_visual_evidence(
            observer_entity_id=observer_entity_id,
            target_entity_id=target_entity_id,
            place_id=place_id,
            local_light_available=local_light_available,
            evidence_prefix="c3-actor-visual",
        )

    def _qualified_visual_evidence(
        self,
        *,
        observer_entity_id: str,
        target_entity_id: str,
        place_id: str,
        local_light_available: bool,
        evidence_prefix: str,
    ) -> FixtureVisualObservationEvidence:
        """Share visual qualification without sharing actor permissions."""

        observable_target_ids = {
            presentation.entity_id
            for presentation in (
                *self.object_presentations,
                *self.actor_presentations,
            )
        }
        if target_entity_id not in observable_target_ids:
            raise UnavailableFixtureCustodyError(
                "visual observation target is not a declared fixture entity"
            )
        if type(local_light_available) is not bool:
            raise MyravantPlayFixtureError(
                "local_light_available must be bool"
            )

        ambient_condition = self.ambient_visual_condition_for(place_id)
        observable = (
            ambient_condition == "sufficient"
            or local_light_available
        )
        basis = (
            "ambient_sufficient"
            if ambient_condition == "sufficient"
            else "local_light_source"
            if local_light_available
            else "insufficient_visual_signal"
        )
        token = hashlib.sha256(
            (
                f"{observer_entity_id}|{target_entity_id}|{place_id}|"
                f"{ambient_condition}|{int(local_light_available)}"
            ).encode("utf-8")
        ).hexdigest()[:20]
        return FixtureVisualObservationEvidence(
            evidence_id=build_record_id(
                "evidence",
                f"{evidence_prefix}-{token}",
            ),
            observer_entity_id=observer_entity_id,
            target_entity_id=target_entity_id,
            place_id=place_id,
            ambient_condition=ambient_condition,
            local_light_available=local_light_available,
            observable=observable,
            basis=basis,
        )

    def actor_contact_evidence(
        self,
        *,
        observer_entity_id: str,
        target_entity_id: str,
        place_id: str,
        target_grounded_here: bool,
    ) -> FixtureActorContactEvidence:
        """Qualify one near-field touch of an explicitly licensed fixture object.

        Caller must derive actual actor co-presence and current placement from
        authoritative state. Contact does not bypass storage or extend reach,
        identify a hidden remote target, or commit knowledge. The two exposed
        neutral objects are fixture licenses, not universal touch physics.
        """
        if observer_entity_id != GROUNDSKEEPER_ID:
            raise MyravantPlayFixtureError("C-3 contact actor is unqualified")
        if target_entity_id not in {TOOL_CHEST_ID, WAYSTONE_ID}:
            raise UnavailableFixtureCustodyError(
                "C-3 contact target is outside declared fixture affordances"
            )
        self.place_presentation(place_id)
        if type(target_grounded_here) is not bool:
            raise MyravantPlayFixtureError(
                "C-3 contact opportunity must be an explicit boolean"
            )
        token = hashlib.sha256((
            f"{observer_entity_id}|{target_entity_id}|{place_id}|"
            f"{int(target_grounded_here)}|near-field"
        ).encode("utf-8")).hexdigest()[:20]
        return FixtureActorContactEvidence(
            evidence_id=build_record_id("evidence", f"c3-contact-{token}"),
            observer_entity_id=observer_entity_id,
            target_entity_id=target_entity_id,
            place_id=place_id,
            contacted=target_grounded_here,
            basis=(
                "grounded_local_near_field"
                if target_grounded_here else "no_qualified_contact"
            ),
        )

    def player_contact_evidence(
        self,
        *,
        observer_entity_id: str,
        target_entity_id: str,
        place_id: str,
        target_grounded_here: bool,
    ) -> FixtureActorContactEvidence:
        """BREADTH-1: qualified near-field player sensing, never omniscience.

        A separate fixture permission preserves historical C-3 Groundskeeper
        evidence and its actor-specific scope. Ground contact is confirmed
        from current placement by the caller, not inferred from object identity,
        remembered reports, containment, custody or ambient illumination.
        """
        if observer_entity_id != self.player_entity_id:
            raise MyravantPlayFixtureError(
                "player contact requires the current player observer"
            )
        if target_entity_id not in {TOOL_CHEST_ID, WAYSTONE_ID}:
            raise UnavailableFixtureCustodyError(
                "target lacks a qualified near-field player contact affordance"
            )
        self.place_presentation(place_id)
        if type(target_grounded_here) is not bool:
            raise MyravantPlayFixtureError(
                "contact opportunity must be an explicit boolean"
            )
        token = hashlib.sha256((
            f"{observer_entity_id}|{target_entity_id}|{place_id}|"
            f"{int(target_grounded_here)}|near-field-player"
        ).encode("utf-8")).hexdigest()[:20]
        return FixtureActorContactEvidence(
            evidence_id=build_record_id("evidence", f"player-contact-{token}"),
            observer_entity_id=observer_entity_id,
            target_entity_id=target_entity_id,
            place_id=place_id,
            contacted=target_grounded_here,
            basis=(
                "grounded_local_near_field" if target_grounded_here
                else "no_qualified_contact"
            ),
        )

    def object_presentation(
        self,
        object_entity_id: str,
    ) -> PublicEntityPresentation:
        """Return declared public presentation without claiming observation authority."""

        for presentation in self.object_presentations:
            if presentation.entity_id == object_entity_id:
                return presentation
        raise UnavailableFixtureCustodyError(
            "object presentation is not declared in the bounded fixture"
        )

    def actor_presentation(
        self, actor_entity_id: str,
    ) -> PublicEntityPresentation:
        for presentation in self.actor_presentations:
            if presentation.entity_id == actor_entity_id:
                return presentation
        raise MyravantPlayFixtureError(
            "actor presentation is not declared in the bounded fixture"
        )

    def entity_name(self, entity_id: str) -> str:
        for presentation in (
            *self.place_presentations,
            *self.object_presentations,
            *self.actor_presentations,
        ):
            if presentation.entity_id == entity_id:
                return presentation.name
        if entity_id == self.player_entity_id:
            return "Traveler"
        return entity_id

    def exits_from(self, place_id: str) -> tuple[str, ...]:
        return tuple(
            route.direction
            for route in self.movement_routes
            if route.source_place_id == place_id
        )

    def destination_for(self, *, source_place_id: str, direction: str) -> str:
        normalized = direction.strip().lower()
        for route in self.movement_routes:
            if (
                route.source_place_id == source_place_id
                and route.direction == normalized
            ):
                return route.destination_place_id
        raise UnavailableFixtureMovementError(
            f"no bounded fixture route from {source_place_id!r} toward {normalized!r}"
        )

    def object_displacement_destination_for(
        self,
        *,
        object_entity_id: str,
        source_place_id: str,
        direction: str,
        method: str = "throw",
    ) -> str:
        normalized = direction.strip().casefold()
        for route in self.object_displacement_routes:
            if (
                route.object_entity_id == object_entity_id
                and route.source_place_id == source_place_id
                and route.direction == normalized
                and route.method == method
            ):
                return route.destination_place_id
        raise UnavailableFixtureDisplacementError(
            "no explicit fixture object-displacement route"
        )

    def object_displacement_evidence(
        self,
        *,
        command_id: str,
        object_entity_id: str,
        source_place_id: str,
        direction: str,
        destination_place_id: str,
        method: str = "throw",
        object_open_state: str | None = None,
    ) -> tuple[
        ObjectDisplacementQualificationEvidence,
        ObjectDisplacementSpatialEvidence,
        ObjectDisplacementOpportunityEvidence,
    ]:
        expected = self.object_displacement_destination_for(
            object_entity_id=object_entity_id,
            source_place_id=source_place_id,
            direction=direction,
            method=method,
        )
        if expected != destination_place_id:
            raise UnavailableFixtureDisplacementError(
                "requested displacement destination does not match explicit route"
            )
        route = next(
            route for route in self.object_displacement_routes
            if route.object_entity_id == object_entity_id
            and route.source_place_id == source_place_id
            and route.direction == direction
            and route.method == method
        )
        # AFQR-19 opportunity is qualified against the already-owned
        # object open/close state, not by the command parser or narration.
        permitted = (
            route.required_open_state is None
            or object_open_state == route.required_open_state
        )
        condition_key = (
            f"|open_state={object_open_state}"
            if route.required_open_state is not None else ""
        )
        token = hashlib.sha256(
            (
                f"{command_id}|{object_entity_id}|{source_place_id}|"
                f"{direction}|{destination_place_id}|{method}{condition_key}"
            ).encode("utf-8")
        ).hexdigest()[:20]
        actor_entity_id = self.player_entity_id
        return (
            create_object_displacement_qualification_evidence(
                evidence_id=build_record_id(
                    "evidence",
                    f"comp3-displacement-{token}-rt010",
                ),
                actor_entity_id=actor_entity_id,
                object_entity_id=object_entity_id,
                method=method,
                qualified=True,
            ),
            create_object_displacement_spatial_evidence(
                evidence_id=build_record_id(
                    "evidence",
                    f"comp3-displacement-{token}-afqr18",
                ),
                actor_entity_id=actor_entity_id,
                object_entity_id=object_entity_id,
                source_place_id=source_place_id,
                destination_place_id=destination_place_id,
                method=method,
                spatially_permitted=True,
            ),
            create_object_displacement_opportunity_evidence(
                evidence_id=build_record_id(
                    "evidence",
                    f"comp3-displacement-{token}-afqr19",
                ),
                actor_entity_id=actor_entity_id,
                object_entity_id=object_entity_id,
                source_place_id=source_place_id,
                destination_place_id=destination_place_id,
                method=method,
                opportunity_available=permitted,
                resolution_accepted=permitted,
            ),
        )

    def directional_observation_evidence(
        self,
        *,
        observer_entity_id: str,
        source_place_id: str,
        direction: str,
    ) -> FixtureDirectionalObservationEvidence:
        """Derive focused AFQR-20 evidence without movement or knowledge creation."""

        if observer_entity_id != self.player_entity_id:
            raise UnavailableFixtureObservationError(
                "VSM-5 supports only the bounded fixture player observer"
            )
        self.place_presentation(source_place_id)

        normalized = direction.strip().casefold()
        if normalized not in CARDINAL_DIRECTIONS:
            raise UnavailableFixtureObservationError(
                "directional observation requires a cardinal direction"
            )

        target_place_id = next(
            (
                observation_license.target_place_id
                for observation_license in self.directional_observation_licenses
                if (
                    observation_license.source_place_id == source_place_id
                    and observation_license.direction == normalized
                )
            ),
            None,
        )
        observable = target_place_id is not None
        basis = (
            "explicit_fixture_directional_observation"
            if observable
            else "no_explicit_fixture_directional_observation"
        )
        token = hashlib.sha256(
            (
                f"{observer_entity_id}|{source_place_id}|{normalized}|"
                f"{target_place_id or ''}|{int(observable)}"
            ).encode("utf-8")
        ).hexdigest()[:20]
        return FixtureDirectionalObservationEvidence(
            evidence_id=build_record_id(
                "evidence",
                f"vsm5-directional-{token}",
            ),
            observer_entity_id=observer_entity_id,
            source_place_id=source_place_id,
            direction=normalized,
            target_place_id=target_place_id,
            observable=observable,
            basis=basis,
        )

    def posture_movement_qualified(
        self, *, event, source_place_id, direction, method, representation,
    ) -> bool:
        profile = self.posture_profile
        if (
            type(event) is not PostureEvent or profile is None
            or event.actor_id != self.player_entity_id
            or event.profile_id != profile.profile_id
            or event.profile_version != profile.version
            or event.profile_digest != digest_posture_profile(profile)
            or event.after not in profile.configurations
            or representation.campaign_id != self.campaign_id
        ):
            return False
        licensed = any(
            x.source_place_id == source_place_id and x.direction == direction
            and x.method == method and x.profile_id == event.profile_id
            and x.version == event.profile_version and event.after in x.configurations
            for x in self.posture_movement_licenses
        )
        blocked = any(
            x.source_place_id == source_place_id and x.direction == direction
            and any(r.relation_type == LOCATED_AT_RELATION_TYPE
                    and r.subject_entity_id == x.blocking_object_entity_id
                    and r.object_entity_id == x.blocking_object_place_id
                    for r in representation.relations)
            for x in self.movement_obstruction_licenses
        )
        return licensed and blocked

    def movement_evidence(
        self,
        *,
        command_id: str,
        source_place_id: str,
        direction: str,
        destination_place_id: str,
        representation: PersistentWorldEntityLocationRepresentation | None = None,
        method: str = "walk",
        posture_event: PostureEvent | None = None,
        actor_entity_id: str | None = None,
    ) -> tuple[MovementSpatialEvidence, MovementOpportunityEvidence]:
        actor_id = self.player_entity_id if actor_entity_id is None else actor_entity_id
        expected_destination = self.destination_for(
            source_place_id=source_place_id,
            direction=direction,
        )
        if expected_destination != destination_place_id:
            raise UnavailableFixtureMovementError(
                "requested destination does not match the explicit fixture route"
            )

        # AFQR-18 defines the licensed spatial corridor. AFQR-19 qualifies
        # this particular opportunity against the current RT-010 placement.
        # Shared-room co-location alone NEVER implies a blocked passage.
        current = (
            representation
            if representation is not None
            else self.initial_state.representation
        )
        if current.campaign_id != self.campaign_id:
            raise UnavailableFixtureMovementError(
                "movement opportunity campaign identity differs from fixture"
            )
        obstruction = next((
            license for license in self.movement_obstruction_licenses
            if license.source_place_id == source_place_id
            and license.direction == direction
        ), None)
        blocked = obstruction is not None and any(
            relation.relation_type == LOCATED_AT_RELATION_TYPE
            and relation.subject_entity_id == obstruction.blocking_object_entity_id
            and relation.object_entity_id == obstruction.blocking_object_place_id
            for relation in current.relations
        )
        crawl_license = next((
            license for license in self.movement_method_routes
            if license.source_place_id == source_place_id
            and license.direction == direction
            and license.method == method
        ), None)
        # Walk retains its original opportunity semantics. Crawl requires
        # an explicit route-specific fixture clearance, and only the one
        # licensed underpass can bypass a currently obstructed walking route.
        allowed = (
            not blocked if method == "walk" else
            crawl_license is not None and (
                not blocked or crawl_license.bypass_obstruction
            ) if method == "crawl" else False
        )

        posture_qualified = (
            actor_id == self.player_entity_id
            and posture_event is not None
            and self.posture_movement_qualified(
                event=posture_event, source_place_id=source_place_id, direction=direction,
                method=method, representation=current,
            )
        )
        if posture_qualified:
            allowed = True

        # The spatial corridor does not change when the actor clears a
        # movable obstruction. Only the AFQR-19 opportunity evidence changes.
        spatial_token = hashlib.sha256(
            command_id.encode("utf-8")
        ).hexdigest()[:20]
        # Preserve the preexisting opportunity identity for unobstructed
        # travel; only a genuinely obstructed qualification needs a distinct
        # token. Historical baseline receipts must not drift on clear paths.
        material = (
            (f"{command_id}|method={method}|blocked={int(blocked)}"
             f"|allowed={int(allowed)}")
            if method != "walk" else
            f"{command_id}|route-obstruction=1"
            if blocked else command_id
        )
        if posture_qualified:
            material = f"{material}|posture={posture_event.receipt_id}"
        opportunity_token = hashlib.sha256(
            material.encode("utf-8")
        ).hexdigest()[:20]

        spatial = create_movement_spatial_evidence(
            evidence_id=build_record_id("evidence", f"g1-spatial-{spatial_token}"),
            actor_entity_id=actor_id,
            source_place_id=source_place_id,
            destination_place_id=destination_place_id,
            spatially_permitted=True,
        )
        opportunity = create_movement_opportunity_evidence(
            evidence_id=build_record_id("evidence", f"posture-opportunity-{opportunity_token}" if posture_qualified else f"g1-opportunity-{opportunity_token}"),
            actor_entity_id=actor_id,
            destination_place_id=destination_place_id,
            opportunity_available=allowed,
            resolution_accepted=allowed,
        )
        return spatial, opportunity

    def autonomous_movement_evidence(
        self,
        *,
        command_id: str,
        actor_entity_id: str,
        source_place_id: str,
        destination_place_id: str,
    ) -> tuple[MovementSpatialEvidence, MovementOpportunityEvidence]:
        if actor_entity_id != GROUNDSKEEPER_ID:
            raise UnavailableFixtureMovementError(
                "WORLD-1 autonomous movement is bounded to Groundskeeper"
            )
        if (source_place_id, destination_place_id) not in {
            (GATEHOUSE_ID, YARD_ID),
            (YARD_ID, GATEHOUSE_ID),
        }:
            raise UnavailableFixtureMovementError(
                "WORLD-1 autonomous movement must use the existing "
                "Yard/Gatehouse route"
            )
        token = hashlib.sha256(command_id.encode("utf-8")).hexdigest()[:20]
        return (
            create_movement_spatial_evidence(
                evidence_id=build_record_id(
                    "evidence", f"world1-spatial-{token}"
                ),
                actor_entity_id=actor_entity_id,
                source_place_id=source_place_id,
                destination_place_id=destination_place_id,
                spatially_permitted=True,
            ),
            create_movement_opportunity_evidence(
                evidence_id=build_record_id(
                    "evidence", f"world1-opportunity-{token}"
                ),
                actor_entity_id=actor_entity_id,
                destination_place_id=destination_place_id,
                opportunity_available=True,
                resolution_accepted=True,
            ),
        )

    def resolve_object_reference(self, reference: str) -> str:
        """Resolve a bounded player-facing object reference without authority."""

        normalized = " ".join(
            reference.strip().casefold().replace("-", " ").split()
        )
        if not normalized:
            raise UnavailableFixtureCustodyError(
                "object reference must be non-empty"
            )

        matches: list[str] = []
        for presentation in self.object_presentations:
            name = " ".join(
                presentation.name.casefold().replace("-", " ").split()
            )
            local_id = " ".join(
                presentation.entity_id.rsplit(":", 1)[-1]
                .casefold()
                .replace("-", " ")
                .split()
            )
            last_word = name.split()[-1]
            if normalized in {name, local_id, last_word}:
                matches.append(presentation.entity_id)

        if len(matches) != 1:
            raise UnavailableFixtureCustodyError(
                "object reference is unknown or ambiguous in the bounded fixture"
            )
        return matches[0]

    def resolve_inspection_reference(self, reference: str) -> str:
        'Resolve a bounded public object-or-actor reference without authority.'

        normalized = " ".join(
            reference.strip().casefold().replace("-", " ").split()
        )
        if not normalized:
            raise UnavailableFixtureCustodyError(
                "inspection reference must be non-empty"
            )

        matches: list[str] = []
        for presentation in (
            *self.object_presentations,
            *self.actor_presentations,
        ):
            name = " ".join(
                presentation.name.casefold().replace("-", " ").split()
            )
            local_id = " ".join(
                presentation.entity_id.rsplit(":", 1)[-1]
                .casefold()
                .replace("-", " ")
                .split()
            )
            last_word = name.split()[-1]
            if normalized in {name, local_id, last_word}:
                matches.append(presentation.entity_id)

        if len(matches) != 1:
            raise UnavailableFixtureCustodyError(
                "inspection reference is unknown or ambiguous in the bounded fixture"
            )
        return matches[0]

    def resolve_actor_reference(self, reference: str) -> str:
        """Resolve a bounded public actor reference without granting authority."""

        normalized = " ".join(
            reference.strip().casefold().replace("-", " ").split()
        )
        if not normalized:
            raise UnavailableFixtureHandoffError(
                "actor reference must be non-empty"
            )

        matches: list[str] = []
        for presentation in self.actor_presentations:
            name = " ".join(
                presentation.name.casefold().replace("-", " ").split()
            )
            local_id = " ".join(
                presentation.entity_id.rsplit(":", 1)[-1]
                .casefold()
                .replace("-", " ")
                .split()
            )
            last_word = name.split()[-1]
            if normalized in {name, local_id, last_word}:
                matches.append(presentation.entity_id)

        if len(matches) != 1:
            raise UnavailableFixtureHandoffError(
                "actor reference is unknown or ambiguous in the bounded fixture"
            )
        return matches[0]

    def actor_object_handoff_evidence(
        self,
        *,
        command_id: str,
        object_entity_id: str,
        source_actor_entity_id: str,
        recipient_actor_entity_id: str,
        place_id: str,
        method: str = "handoff",
    ) -> tuple[
        ActorObjectHandoffQualificationEvidence,
        ActorObjectHandoffSpatialEvidence,
        ActorObjectHandoffOpportunityEvidence,
    ]:
        route = next(
            (
                item
                for item in self.actor_object_handoff_routes
                if item.object_entity_id == object_entity_id
                and item.source_actor_entity_id == source_actor_entity_id
                and item.recipient_actor_entity_id == recipient_actor_entity_id
                and item.method == method
            ),
            None,
        )
        if route is None:
            raise UnavailableFixtureHandoffError(
                "no explicit fixture actor-object handoff route"
            )
        self.place_presentation(place_id)
        token = hashlib.sha256(
            (
                f"{command_id}|{object_entity_id}|{source_actor_entity_id}|"
                f"{recipient_actor_entity_id}|{place_id}|{method}"
            ).encode("utf-8")
        ).hexdigest()[:20]
        return (
            create_actor_object_handoff_qualification_evidence(
                evidence_id=build_record_id(
                    "evidence",
                    f"vsm6-handoff-{token}-rt010",
                ),
                source_actor_entity_id=source_actor_entity_id,
                recipient_actor_entity_id=recipient_actor_entity_id,
                object_entity_id=object_entity_id,
                method=method,
                qualified=True,
            ),
            create_actor_object_handoff_spatial_evidence(
                evidence_id=build_record_id(
                    "evidence",
                    f"vsm6-handoff-{token}-afqr18",
                ),
                source_actor_entity_id=source_actor_entity_id,
                recipient_actor_entity_id=recipient_actor_entity_id,
                object_entity_id=object_entity_id,
                place_id=place_id,
                method=method,
                spatially_permitted=True,
            ),
            create_actor_object_handoff_opportunity_evidence(
                evidence_id=build_record_id(
                    "evidence",
                    f"vsm6-handoff-{token}-afqr19",
                ),
                source_actor_entity_id=source_actor_entity_id,
                recipient_actor_entity_id=recipient_actor_entity_id,
                object_entity_id=object_entity_id,
                place_id=place_id,
                method=method,
                opportunity_available=True,
                resolution_accepted=True,
            ),
        )

    def requested_object_state_route_available(
        self,
        *,
        actor_entity_id: str,
        object_entity_id: str,
        operation: str,
    ) -> bool:
        'Return fixture-local acceptance without mutating authority.'

        return any(
            route.actor_entity_id == actor_entity_id
            and route.object_entity_id == object_entity_id
            and route.operation == operation
            for route in self.requested_object_state_routes
        )

    def custody_evidence(
        self,
        *,
        command_id: str,
        object_entity_id: str,
        operation: str,
        pickup_observation_evidence: FixtureVisualObservationEvidence | None = None,
    ) -> tuple[CustodyQualificationEvidence, CustodyOpportunityEvidence]:
        """Return bounded RT-010 qualification and AFQR-19 custody opportunity.

        Direct pickup requires the caller to supply the AFQR-20 observation
        candidate for the target. AFQR-19 consumes that evidence reference and
        decides whether the bounded pickup opportunity is currently available.
        Drop remains a custody/control operation and is not visual-gated here.
        R4-E still validates actor/object identity, placement, co-location,
        current carrier, command identity, and transition state.
        """

        known_objects = {
            presentation.entity_id
            for presentation in self.object_presentations
        }
        if object_entity_id not in known_objects:
            raise UnavailableFixtureCustodyError(
                "custody target is not a declared fixture object"
            )
        if operation not in {"pickup", "drop"}:
            raise UnavailableFixtureCustodyError(
                "custody operation must be pickup or drop"
            )

        input_evidence_refs: tuple[str, ...] = ()
        opportunity_available = True
        if operation == "pickup":
            if pickup_observation_evidence is None:
                raise UnavailableFixtureCustodyError(
                    "pickup requires bounded AFQR-20 observation evidence"
                )
            if (
                pickup_observation_evidence.semantic_owner
                != AFQR20_FIXTURE_SENSING_OWNER
                or pickup_observation_evidence.observer_entity_id
                != self.player_entity_id
                or pickup_observation_evidence.target_entity_id
                != object_entity_id
            ):
                raise UnavailableFixtureCustodyError(
                    "pickup observation evidence does not match the bounded target"
                )
            input_evidence_refs = (pickup_observation_evidence.evidence_id,)
            opportunity_available = pickup_observation_evidence.observable

        qualification_token = hashlib.sha256(
            f"{command_id}|{operation}|{object_entity_id}".encode("utf-8")
        ).hexdigest()[:20]
        opportunity_token_material = "|".join((
            command_id,
            operation,
            object_entity_id,
            *input_evidence_refs,
            str(int(opportunity_available)),
        ))
        opportunity_token = hashlib.sha256(
            opportunity_token_material.encode("utf-8")
        ).hexdigest()[:20]

        qualification = create_custody_qualification_evidence(
            evidence_id=build_record_id(
                "evidence",
                f"g2-custody-{operation}-{qualification_token}-rt010",
            ),
            actor_entity_id=self.player_entity_id,
            object_entity_id=object_entity_id,
            operation=operation,
            qualified=object_entity_id not in self.fixed_object_ids,
        )
        opportunity = create_custody_opportunity_evidence(
            evidence_id=build_record_id(
                "evidence",
                f"g2-custody-{operation}-{opportunity_token}-afqr19",
            ),
            actor_entity_id=self.player_entity_id,
            object_entity_id=object_entity_id,
            operation=operation,
            opportunity_available=opportunity_available,
            resolution_accepted=True,
            input_evidence_refs=input_evidence_refs,
        )
        return qualification, opportunity

    def object_open_close_evidence(
        self,
        *,
        command_id: str,
        object_entity_id: str,
        operation: str,
        actor_entity_id: str | None = None,
        opportunity_available: bool = True,
    ) -> tuple[
        ObjectOpenCloseQualificationEvidence,
        ObjectOpenCloseOpportunityEvidence,
    ]:
        'Return bounded RT-010/AFQR-19 evidence for INT-1/WORLD-2.'

        if object_entity_id not in {s.object_entity_id for s in self.initial_object_open_states}:
            raise UnavailableFixtureCustodyError(
                "target has no bounded fixture open/close state"
            )
        if operation not in {"open", "close"}:
            raise UnavailableFixtureCustodyError(
                "open/close operation must be open or close"
            )
        bounded_actor_id = (
            self.player_entity_id
            if actor_entity_id is None
            else actor_entity_id
        )
        if bounded_actor_id not in {
            self.player_entity_id,
            GROUNDSKEEPER_ID,
        }:
            raise UnavailableFixtureCustodyError(
                "open/close actor is outside the bounded fixture"
            )
        if type(opportunity_available) is not bool:
            raise UnavailableFixtureCustodyError(
                "opportunity_available must be bool"
            )

        token = hashlib.sha256(
            (
                f"{command_id}|{bounded_actor_id}|{operation}|"
                f"{object_entity_id}|{int(opportunity_available)}"
            ).encode("utf-8")
        ).hexdigest()[:20]
        qualification = create_object_open_close_qualification_evidence(
            evidence_id=build_record_id(
                "evidence",
                f"int1-{operation}-{token}-rt010",
            ),
            actor_entity_id=bounded_actor_id,
            object_entity_id=object_entity_id,
            operation=operation,
            qualified=True,
        )
        opportunity = create_object_open_close_opportunity_evidence(
            evidence_id=build_record_id(
                "evidence",
                f"int1-{operation}-{token}-afqr19",
            ),
            actor_entity_id=bounded_actor_id,
            object_entity_id=object_entity_id,
            operation=operation,
            opportunity_available=opportunity_available,
            resolution_accepted=True,
        )
        return qualification, opportunity

    def public_open_state_description(
        self,
        *,
        object_entity_id: str,
        state: str,
    ) -> str:
        if object_entity_id not in {s.object_entity_id for s in self.initial_object_open_states} or state not in {"open", "closed"}:
            raise UnavailableFixtureCustodyError(
                "no bounded public open-state presentation exists"
            )
        return f"Its heavy lid is {state}."

    def object_lit_state_evidence(
        self,
        *,
        command_id: str,
        object_entity_id: str,
        operation: str,
    ) -> tuple[
        ObjectLitStateQualificationEvidence,
        ObjectLitStateOpportunityEvidence,
    ]:
        """Return bounded RT-010/AFQR-19 evidence for the INT-2 lantern route."""

        if object_entity_id not in {s.object_entity_id for s in self.initial_object_lit_states}:
            raise UnavailableFixtureCustodyError(
                "target has no bounded fixture lit/unlit state"
            )
        if operation not in {"light", "extinguish"}:
            raise UnavailableFixtureCustodyError(
                "lit-state operation must be light or extinguish"
            )

        token = hashlib.sha256(
            f"{command_id}|{operation}|{object_entity_id}".encode("utf-8")
        ).hexdigest()[:20]
        qualification = create_object_lit_state_qualification_evidence(
            evidence_id=build_record_id(
                "evidence",
                f"int2-{operation}-{token}-rt010",
            ),
            actor_entity_id=self.player_entity_id,
            object_entity_id=object_entity_id,
            operation=operation,
            qualified=True,
        )
        opportunity = create_object_lit_state_opportunity_evidence(
            evidence_id=build_record_id(
                "evidence",
                f"int2-{operation}-{token}-afqr19",
            ),
            actor_entity_id=self.player_entity_id,
            object_entity_id=object_entity_id,
            operation=operation,
            opportunity_available=True,
            resolution_accepted=True,
        )
        return qualification, opportunity

    def public_lit_state_description(
        self,
        *,
        object_entity_id: str,
        state: str,
    ) -> str:
        if object_entity_id not in {s.object_entity_id for s in self.initial_object_lit_states} or state not in {"unlit", "lit"}:
            raise UnavailableFixtureCustodyError(
                "no bounded public lit-state presentation exists"
            )
        if state == "unlit":
            return "Its flame is out."
        return "A steady flame burns within it."

    def storage_pair_supported(
        self,
        *,
        object_entity_id: str,
        container_entity_id: str,
    ) -> bool:
        return (object_entity_id, container_entity_id) in self.storage_pairs

    def object_storage_evidence(
        self,
        *,
        command_id: str,
        object_entity_id: str,
        container_entity_id: str,
        operation: str,
    ) -> tuple[
        ObjectStorageQualificationEvidence,
        ObjectStorageOpportunityEvidence,
    ]:
        if not self.storage_pair_supported(
            object_entity_id=object_entity_id,
            container_entity_id=container_entity_id,
        ):
            raise UnavailableFixtureCustodyError(
                "object/container pair has no bounded fixture storage qualification"
            )
        if operation not in {"store", "retrieve"}:
            raise UnavailableFixtureCustodyError(
                "storage operation must be store or retrieve"
            )
        token = hashlib.sha256(
            f"{command_id}|{operation}|{object_entity_id}|{container_entity_id}".encode(
                "utf-8"
            )
        ).hexdigest()[:20]
        qualification = create_object_storage_qualification_evidence(
            evidence_id=build_record_id(
                "evidence",
                f"int3-{operation}-{token}-rt010",
            ),
            actor_entity_id=self.player_entity_id,
            object_entity_id=object_entity_id,
            container_entity_id=container_entity_id,
            operation=operation,
            qualified=True,
        )
        opportunity = create_object_storage_opportunity_evidence(
            evidence_id=build_record_id(
                "evidence",
                f"int3-{operation}-{token}-afqr19",
            ),
            actor_entity_id=self.player_entity_id,
            object_entity_id=object_entity_id,
            container_entity_id=container_entity_id,
            operation=operation,
            opportunity_available=True,
            resolution_accepted=True,
        )
        return qualification, opportunity

    def public_entities_contained_by(
        self,
        representation: PersistentWorldEntityLocationRepresentation,
        container_entity_id: str,
    ) -> tuple[PublicEntityPresentation, ...]:
        contained_ids = {
            relation.subject_entity_id
            for relation in representation.relations
            if (
                relation.relation_type == CONTAINED_BY_RELATION_TYPE
                and relation.object_entity_id == container_entity_id
            )
        }
        return tuple(
            presentation
            for presentation in self.object_presentations
            if presentation.entity_id in contained_ids
        )

    def public_entities_carried_by(
        self,
        representation: PersistentWorldEntityLocationRepresentation,
        carrier_entity_id: str,
    ) -> tuple[PublicEntityPresentation, ...]:
        carried_ids = {
            relation.subject_entity_id
            for relation in representation.relations
            if (
                relation.relation_type == CARRIED_BY_RELATION_TYPE
                and relation.object_entity_id == carrier_entity_id
            )
        }
        return tuple(
            presentation
            for presentation in self.object_presentations
            if presentation.entity_id in carried_ids
        )

    def public_actors_at(
        self,
        representation: PersistentWorldEntityLocationRepresentation,
        place_id: str,
    ) -> tuple[PublicEntityPresentation, ...]:
        actor_ids = {
            relation.subject_entity_id
            for relation in representation.relations
            if (
                relation.relation_type == LOCATED_AT_RELATION_TYPE
                and relation.object_entity_id == place_id
                and relation.subject_entity_id != self.player_entity_id
            )
        }
        return tuple(
            presentation
            for presentation in self.actor_presentations
            if presentation.entity_id in actor_ids
        )

    def public_entities_at(
        self,
        representation: PersistentWorldEntityLocationRepresentation,
        place_id: str,
    ) -> tuple[PublicEntityPresentation, ...]:
        visible_ids = {
            relation.subject_entity_id
            for relation in representation.relations
            if (
                relation.relation_type == LOCATED_AT_RELATION_TYPE
                and relation.object_entity_id == place_id
                and relation.subject_entity_id != self.player_entity_id
            )
        }
        return tuple(
            presentation
            for presentation in self.object_presentations
            if presentation.entity_id in visible_ids
        )


def _entity(entity_id: str, classification: str):
    return create_persistent_world_entity(
        entity_id=entity_id,
        classification=classification,
    )


def _located(relation_local_id: str, subject_id: str, place_id: str):
    return create_located_at_relation(
        relation_id=build_record_id("relation", relation_local_id),
        subject_entity_id=subject_id,
        object_entity_id=place_id,
    )


def create_terminal_play_fixture() -> MyravantPlayFixture:
    representation = create_persistent_world_entity_location_representation(
        campaign_id=CAMPAIGN_ID,
        entities=(
            _entity(PLAYER_ID, "character_or_creature"),
            _entity(WORKSHOP_ID, "place"),
            _entity(YARD_ID, "place"),
            _entity(ORCHARD_PATH_ID, "place"),
            _entity(GATEHOUSE_ID, "place"),
            _entity(LANTERN_ID, "object"),
            _entity(TOOL_CHEST_ID, "object"),
            _entity(WAYSTONE_ID, "object"),
            _entity(GROUNDSKEEPER_ID, "character_or_creature"),
        ),
        relations=(
            _located("g1-player-workshop", PLAYER_ID, WORKSHOP_ID),
            _located("g1-lantern-workshop", LANTERN_ID, WORKSHOP_ID),
            _located("g1-tool-chest-yard", TOOL_CHEST_ID, YARD_ID),
            _located("g1-waystone-orchard", WAYSTONE_ID, ORCHARD_PATH_ID),
            _located(
                "world1-groundskeeper-gatehouse",
                GROUNDSKEEPER_ID,
                GATEHOUSE_ID,
            ),
        ),
    )

    initial_state_digest = (
        digest_persistent_world_entity_location_representation(
            representation
        )
    )
    if initial_state_digest != FIXTURE_INITIAL_STATE_DIGEST:
        raise MyravantPlayFixtureError(
            "fixture authoritative initial state changed without updating "
            "FIXTURE_VERSION and FIXTURE_INITIAL_STATE_DIGEST"
        )

    initial_object_open_states = (
        create_persistent_world_object_open_state(
            object_entity_id=TOOL_CHEST_ID,
            state="closed",
        ),
    )
    initial_world_state_digest = digest_persistent_world_composite_state(
        representation,
        initial_object_open_states,
    )
    if initial_world_state_digest != FIXTURE_INITIAL_WORLD_STATE_DIGEST:
        raise MyravantPlayFixtureError(
            "fixture composite authoritative initial state changed without "
            "updating FIXTURE_VERSION and FIXTURE_INITIAL_WORLD_STATE_DIGEST"
        )

    initial_object_lit_states = (
        create_persistent_world_object_lit_state(
            object_entity_id=LANTERN_ID,
            state="unlit",
        ),
    )
    initial_object_lit_state_digest = digest_persistent_world_object_lit_states(
        initial_object_lit_states
    )
    if initial_object_lit_state_digest != FIXTURE_INITIAL_OBJECT_LIT_STATE_DIGEST:
        raise MyravantPlayFixtureError(
            "fixture lit-state digest changed without updating FIXTURE_VERSION "
            "and FIXTURE_INITIAL_OBJECT_LIT_STATE_DIGEST"
        )

    initial_int2_world_state_digest = digest_persistent_world_lit_composite_state(
        create_persistent_world_object_open_close_runtime_state(
            custody_state=create_persistent_world_object_custody_runtime_state(
                movement_state=create_persistent_world_movement_runtime_state(
                    representation=representation
                )
            ),
            object_open_states=initial_object_open_states,
        ),
        initial_object_lit_states,
    )
    if initial_int2_world_state_digest != FIXTURE_INT2_INITIAL_WORLD_STATE_DIGEST:
        raise MyravantPlayFixtureError(
            "fixture INT-2 authoritative initial state changed without updating "
            "FIXTURE_VERSION and FIXTURE_INT2_INITIAL_WORLD_STATE_DIGEST"
        )

    initial_int3_world_state_digest = digest_persistent_world_storage_composite_state(
        create_persistent_world_object_lit_runtime_state(
            open_close_state=create_persistent_world_object_open_close_runtime_state(
                custody_state=create_persistent_world_object_custody_runtime_state(
                    movement_state=create_persistent_world_movement_runtime_state(
                        representation=representation
                    )
                ),
                object_open_states=initial_object_open_states,
            ),
            object_lit_states=initial_object_lit_states,
        )
    )
    if initial_int3_world_state_digest != FIXTURE_INT3_INITIAL_WORLD_STATE_DIGEST:
        raise MyravantPlayFixtureError(
            "fixture INT-3 authoritative initial state changed without updating "
            "FIXTURE_VERSION and FIXTURE_INT3_INITIAL_WORLD_STATE_DIGEST"
        )

    ambient_visual_conditions = {
        WORKSHOP_ID: "sufficient",
        YARD_ID: "sufficient",
        ORCHARD_PATH_ID: "insufficient",
        GATEHOUSE_ID: "sufficient",
    }
    ambient_visual_condition_digest = digest_fixture_ambient_visual_conditions(
        ambient_visual_conditions
    )
    if (
        ambient_visual_condition_digest
        != FIXTURE_AMBIENT_VISUAL_CONDITION_DIGEST
    ):
        raise MyravantPlayFixtureError(
            "fixture ambient visual conditions changed without updating "
            "FIXTURE_VERSION and FIXTURE_AMBIENT_VISUAL_CONDITION_DIGEST"
        )

    routes = (
        FixtureMovementRoute(
            source_place_id=WORKSHOP_ID,
            direction="south",
            destination_place_id=YARD_ID,
        ),
        FixtureMovementRoute(
            source_place_id=YARD_ID,
            direction="north",
            destination_place_id=WORKSHOP_ID,
        ),
        FixtureMovementRoute(
            source_place_id=YARD_ID,
            direction="east",
            destination_place_id=ORCHARD_PATH_ID,
        ),
        FixtureMovementRoute(
            source_place_id=ORCHARD_PATH_ID,
            direction="west",
            destination_place_id=YARD_ID,
        ),
        FixtureMovementRoute(
            source_place_id=YARD_ID,
            direction="south",
            destination_place_id=GATEHOUSE_ID,
        ),
        FixtureMovementRoute(
            source_place_id=GATEHOUSE_ID,
            direction="north",
            destination_place_id=YARD_ID,
        ),
    )

    actor_object_handoff_routes = (
        FixtureActorObjectHandoffRoute(
            object_entity_id=LANTERN_ID,
            source_actor_entity_id=PLAYER_ID,
            recipient_actor_entity_id=GROUNDSKEEPER_ID,
            method="handoff",
        ),
        FixtureActorObjectHandoffRoute(
            object_entity_id=LANTERN_ID,
            source_actor_entity_id=GROUNDSKEEPER_ID,
            recipient_actor_entity_id=PLAYER_ID,
            method="handoff",
        ),
    )
    requested_object_state_routes = (
        FixtureRequestedObjectStateRoute(
            actor_entity_id=GROUNDSKEEPER_ID,
            object_entity_id=TOOL_CHEST_ID,
            operation="open",
        ),
        FixtureRequestedObjectStateRoute(
            actor_entity_id=GROUNDSKEEPER_ID,
            object_entity_id=TOOL_CHEST_ID,
            operation="close",
        ),
    )

    directional_observation_licenses = (
        FixtureDirectionalObservationLicense(
            source_place_id=YARD_ID,
            direction="south",
            target_place_id=GATEHOUSE_ID,
        ),
    )

    object_displacement_routes = (
        FixtureObjectDisplacementRoute(
            object_entity_id=LANTERN_ID,
            source_place_id=YARD_ID,
            direction="east",
            destination_place_id=ORCHARD_PATH_ID,
            method="throw",
        ),
        # Noncanonical, explicitly licensed ground-contact opportunities.
        # A route grants neither universal object pushability nor a
        # material/force/surface law beyond this validation fixture.
        FixtureObjectDisplacementRoute(
            object_entity_id=LANTERN_ID,
            source_place_id=WORKSHOP_ID,
            direction="south",
            destination_place_id=YARD_ID,
            method="slide",
        ),
        # The same corridor separately licenses a visible, grounded drag.
        # The qualification is not an assertion about all carried objects.
        FixtureObjectDisplacementRoute(
            object_entity_id=LANTERN_ID,
            source_place_id=WORKSHOP_ID,
            direction="south",
            destination_place_id=YARD_ID,
            method="drag",
        ),
        FixtureObjectDisplacementRoute(
            object_entity_id=LANTERN_ID,
            source_place_id=YARD_ID,
            direction="east",
            destination_place_id=ORCHARD_PATH_ID,
            method="push",
        ),
        FixtureObjectDisplacementRoute(
            object_entity_id=TOOL_CHEST_ID,
            source_place_id=YARD_ID,
            direction="north",
            destination_place_id=WORKSHOP_ID,
            method="push",
        ),
        # Unlike this fixture's northward push, a northward drag requires
        # the Chest to be closed. Actual open state belongs to RT-010.
        FixtureObjectDisplacementRoute(
            object_entity_id=TOOL_CHEST_ID,
            source_place_id=YARD_ID,
            direction="north",
            destination_place_id=WORKSHOP_ID,
            method="drag",
            required_open_state="closed",
        ),
        # Additional content-independent demonstration: this narrow path
        # allows a secured chest to transport its actual contained objects
        # into the unlit Orchard Path without inventing object transforms.
        FixtureObjectDisplacementRoute(
            object_entity_id=TOOL_CHEST_ID,
            source_place_id=YARD_ID,
            direction="east",
            destination_place_id=ORCHARD_PATH_ID,
            method="push",
            required_open_state="closed",
        ),
        # Separate, qualified sliding route to the same destination.
        # It has the same explicit closure requirement; no default
        # slideability, friction or geometry is inferred.
        FixtureObjectDisplacementRoute(
            object_entity_id=TOOL_CHEST_ID,
            source_place_id=YARD_ID,
            direction="east",
            destination_place_id=ORCHARD_PATH_ID,
            method="slide",
            required_open_state="closed",
        ),
        # The noncanonical Waystone is recoverable by dragging it along
        # one licensed ground-contact corridor. No general stone material,
        # weight, strength or surface-friction law is inferred from its name.
        FixtureObjectDisplacementRoute(
            object_entity_id=WAYSTONE_ID,
            source_place_id=ORCHARD_PATH_ID,
            direction="west",
            destination_place_id=YARD_ID,
            method="drag",
        ),
        # Once recovered to Yard, the same Waystone can be cleared
        # without taking custody by another explicitly qualified method.
        FixtureObjectDisplacementRoute(
            object_entity_id=WAYSTONE_ID,
            source_place_id=YARD_ID,
            direction="north",
            destination_place_id=WORKSHOP_ID,
            method="push",
        ),
        # The recovered Waystone can instead be slid from the Yard;
        # this has no license in the dark Orchard or other directions.
        FixtureObjectDisplacementRoute(
            object_entity_id=WAYSTONE_ID,
            source_place_id=YARD_ID,
            direction="north",
            destination_place_id=WORKSHOP_ID,
            method="slide",
        ),
    )

    places = (
        PublicEntityPresentation(
            entity_id=WORKSHOP_ID,
            name="Workshop",
            description="A narrow workroom opens onto the yard.",
        ),
        PublicEntityPresentation(
            entity_id=YARD_ID,
            name="Yard",
            description=(
                "A packed-earth yard links the workshop, orchard path, "
                "and gatehouse."
            ),
        ),
        PublicEntityPresentation(
            entity_id=ORCHARD_PATH_ID,
            name="Orchard Path",
            description=(
                "A worn path runs beside low fruit trees and returns "
                "toward the yard."
            ),
        ),
        PublicEntityPresentation(
            entity_id=GATEHOUSE_ID,
            name="Gatehouse",
            description=(
                "A small gatehouse marks the southern edge of the "
                "bounded test grounds."
            ),
        ),
    )

    objects = (
        PublicEntityPresentation(
            entity_id=LANTERN_ID,
            name="Brass Lantern",
            description="A plain brass lantern with a dulled, well-handled surface.",
        ),
        PublicEntityPresentation(
            entity_id=TOOL_CHEST_ID,
            name="Tool Chest",
            description="A scarred tool chest with worn fittings and a heavy wooden lid.",
        ),
        PublicEntityPresentation(
            entity_id=WAYSTONE_ID,
            name="Weathered Waystone",
            description=(
                "A small weathered waystone with a rough, timeworn surface."
            ),
        ),
    )

    actors = (
        PublicEntityPresentation(
            entity_id=GROUNDSKEEPER_ID,
            name="Groundskeeper",
            description=(
                "A quiet groundskeeper tends the bounded test grounds."
            ),
        ),
    )

    checkpoint_qualification = {
        "qualification_id": build_record_id(
            "evidence",
            "g1-player-checkpoint-policy",
        ),
        "semantic_owner": "AFQR-01",
        "qualified": True,
        "provenance": "TERMINAL-PLAY-G1 bounded native fixture policy",
        "fixture_campaign_id": CAMPAIGN_ID,
    }

    provenance = FixtureProvenanceReceipt(
        fixture_id=FIXTURE_ID,
        fixture_version=FIXTURE_VERSION,
        fixture_status=FIXTURE_STATUS,
        canon=FIXTURE_CANON,
        default_world=FIXTURE_DEFAULT_WORLD,
        origin_workstream=FIXTURE_ORIGIN_WORKSTREAM,
        origin_merge_commit=FIXTURE_ORIGIN_MERGE_COMMIT,
        origin_merged_at=FIXTURE_ORIGIN_MERGED_AT,
        g1_baseline_sha=FIXTURE_G1_BASELINE_SHA,
        playable_need_refs=FIXTURE_PLAYABLE_NEED_REFS,
        requirement_refs=FIXTURE_REQUIREMENT_REFS,
        direct_external_content_consulted_during_g1=(
            FIXTURE_DIRECT_EXTERNAL_CONTENT_CONSULTED_DURING_G1
        ),
        originality_review_status=FIXTURE_ORIGINALITY_REVIEW_STATUS,
        initial_state_digest=initial_state_digest,
        initial_world_state_digest=initial_world_state_digest,
        initial_object_lit_state_digest=initial_object_lit_state_digest,
        initial_int2_world_state_digest=initial_int2_world_state_digest,
        initial_int3_world_state_digest=initial_int3_world_state_digest,
        ambient_visual_profile_version=FIXTURE_AMBIENT_VISUAL_PROFILE_VERSION,
        ambient_visual_condition_digest=ambient_visual_condition_digest,
    )

    return MyravantPlayFixture(
        campaign_id=CAMPAIGN_ID,
        player_entity_id=PLAYER_ID,
        initial_state=create_persistent_world_movement_runtime_state(
            representation=representation
        ),
        initial_object_open_states=initial_object_open_states,
        initial_object_lit_states=initial_object_lit_states,
        ambient_visual_conditions=ambient_visual_conditions,
        ambient_visual_profile_version=FIXTURE_AMBIENT_VISUAL_PROFILE_VERSION,
        place_presentations=places,
        object_presentations=objects,
        actor_presentations=actors,
        movement_routes=routes,
        checkpoint_qualification=checkpoint_qualification,
        provenance=provenance,
        directional_observation_licenses=directional_observation_licenses,
        object_displacement_routes=object_displacement_routes,
        actor_object_handoff_routes=actor_object_handoff_routes,
        requested_object_state_routes=requested_object_state_routes,
        movement_obstruction_licenses=(
            # This deliberately narrow physical obstruction is part of the
            # Yard east exit only, and only when Waystone is placed in Yard.
            # It is NOT a generic "objects in rooms block exits" rule.
            FixtureMovementObstructionLicense(
                source_place_id=YARD_ID,
                direction="east",
                blocking_object_entity_id=WAYSTONE_ID,
                blocking_object_place_id=YARD_ID,
            ),
        ),
        posture_profile=PostureProfile(
            actor_id=PLAYER_ID, profile_id="noncanonical-humanoid-posture", version=1,
            configurations=("standing", "crouching", "kneeling", "sitting", "lying"),
            places=(GATEHOUSE_ID, YARD_ID, WORKSHOP_ID, ORCHARD_PATH_ID),
        ),
        posture_movement_licenses=(PostureMovementLicense(
            source_place_id=YARD_ID, direction="east", method="walk",
            profile_id="noncanonical-humanoid-posture", version=1,
            configurations=("crouching", "kneeling", "lying"),
        ),),
        movement_method_routes=(
            # Human-scale noncanonical corridor clearance is fixture evidence,
            # not a universal law that all body forms can crawl everywhere.
            FixtureMovementMethodRoute(
                source_place_id=WORKSHOP_ID, direction="south", method="crawl",
            ),
            # One specifically declared low clearance beneath the placed
            # Waystone admits crawling when ordinary walking is obstructed.
            FixtureMovementMethodRoute(
                source_place_id=YARD_ID, direction="east", method="crawl",
                bypass_obstruction=True,
            ),
        ),
    )
