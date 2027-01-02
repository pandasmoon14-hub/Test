"""Typed flat composition for the currently playable persistent-world state.

This module composes existing owner-controlled runtime state without acquiring
their semantic authority. WORLD-1 adds AFQR-04 logical time as another typed
component rather than restoring implementation chronology nesting.
"""

from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass, field
from typing import Sequence

from astra_runtime.domain.persistent_world_native_conditioning import NativeConditioningState
from astra_runtime.domain.persistent_world_logical_time import (
    PersistentWorldLogicalTimeState,
    QUALIFIED_WORLD1_PROFILE_ID,
    create_persistent_world_logical_time_state,
    digest_persistent_world_logical_time_state,
)
from astra_runtime.domain.persistent_world_movement_integration import (
    PersistentWorldMovementRuntimeState,
)
from astra_runtime.domain.persistent_world_actor_object_handoff import (
    PersistentWorldActorObjectHandoffCommittedTransition,
    PersistentWorldActorObjectHandoffRuntimeState,
)
from astra_runtime.domain.persistent_world_object_custody_transfer import (
    PersistentWorldObjectCustodyCommittedTransition,
    PersistentWorldObjectCustodyRuntimeState,
)
from astra_runtime.domain.persistent_world_object_displacement import (
    PersistentWorldObjectDisplacementCommittedTransition,
    PersistentWorldObjectDisplacementRuntimeState,
)
from astra_runtime.domain.persistent_world_object_lit_state import (
    PersistentWorldObjectLitRuntimeState,
    PersistentWorldObjectLitState,
    PersistentWorldObjectLitStateCommittedTransition,
)
from astra_runtime.domain.persistent_world_object_open_close import (
    PersistentWorldObjectOpenCloseCommittedTransition,
    PersistentWorldObjectOpenCloseRuntimeState,
    PersistentWorldObjectOpenState,
)
from astra_runtime.domain.persistent_world_object_storage_transfer import (
    PersistentWorldObjectStorageCommittedTransition,
    PersistentWorldObjectStorageRuntimeState,
    digest_persistent_world_object_storage_runtime_state,
)


@dataclass(frozen=True, kw_only=True)
class PersistentWorldRuntimeComposition:
    movement_state: PersistentWorldMovementRuntimeState
    committed_custody_transitions: tuple[
        PersistentWorldObjectCustodyCommittedTransition, ...
    ] = ()
    object_open_states: tuple[PersistentWorldObjectOpenState, ...] = ()
    committed_object_state_transitions: tuple[
        PersistentWorldObjectOpenCloseCommittedTransition, ...
    ] = ()
    object_lit_states: tuple[PersistentWorldObjectLitState, ...] = ()
    committed_object_lit_transitions: tuple[
        PersistentWorldObjectLitStateCommittedTransition, ...
    ] = ()
    committed_storage_transitions: tuple[
        PersistentWorldObjectStorageCommittedTransition, ...
    ] = ()
    committed_object_displacement_transitions: tuple[
        PersistentWorldObjectDisplacementCommittedTransition, ...
    ] = ()
    committed_actor_object_handoff_transitions: tuple[
        PersistentWorldActorObjectHandoffCommittedTransition, ...
    ] = ()
    native_conditioning: tuple[NativeConditioningState, ...] = ()
    native_competencies: tuple = ()
    logical_time_state: PersistentWorldLogicalTimeState = field(
        default_factory=create_persistent_world_logical_time_state
    )

    def __post_init__(self) -> None:
        object.__setattr__(
            self, "committed_custody_transitions",
            tuple(self.committed_custody_transitions),
        )
        object.__setattr__(
            self, "object_open_states", tuple(self.object_open_states)
        )
        object.__setattr__(
            self, "committed_object_state_transitions",
            tuple(self.committed_object_state_transitions),
        )
        object.__setattr__(
            self, "object_lit_states", tuple(self.object_lit_states)
        )
        object.__setattr__(
            self, "committed_object_lit_transitions",
            tuple(self.committed_object_lit_transitions),
        )
        object.__setattr__(
            self, "committed_storage_transitions",
            tuple(self.committed_storage_transitions),
        )
        object.__setattr__(
            self,
            "committed_object_displacement_transitions",
            tuple(self.committed_object_displacement_transitions),
        )
        object.__setattr__(
            self,
            "committed_actor_object_handoff_transitions",
            tuple(self.committed_actor_object_handoff_transitions),
        )
        if not isinstance(
            self.logical_time_state, PersistentWorldLogicalTimeState
        ):
            raise TypeError(
                "logical_time_state must be PersistentWorldLogicalTimeState"
            )

        if (self.logical_time_state.scheduler_profile_id == QUALIFIED_WORLD1_PROFILE_ID
            and self.logical_time_state.campaign_id != self.movement_state.representation.campaign_id):
            raise ValueError("qualified time belongs to another campaign")

        groups = tuple(self.native_conditioning)
        object.__setattr__(self, "native_conditioning", groups)
        sources, sessions, commands, active_actors, attempts = set(), set(), set(), set(), set()
        admissions = set()
        actors = {e.entity_id for e in self.movement_state.representation.entities
                  if e.classification == "character_or_creature"}
        for group in groups:
            if not isinstance(group, NativeConditioningState):
                raise TypeError("native conditioning must contain owner state")
            binding = group.stock.admission.binding
            if (self.logical_time_state.scheduler_profile_id != QUALIFIED_WORLD1_PROFILE_ID
                or binding.campaign_id != self.logical_time_state.campaign_id):
                raise ValueError("conditioning requires the matching qualified campaign")
            if binding.actor_id not in actors:
                raise ValueError("conditioning actor is not an admitted world actor")
            key = binding.source_id
            if key in sources:
                raise ValueError("duplicate B0 source owner")
            sources.add(key)
            admission = group.stock.admission.receipt_id
            if admission in admissions:
                raise ValueError("duplicate B0 source admission receipt")
            admissions.add(admission)
            for session in group.sessions:
                if session.session_id in sessions:
                    raise ValueError("duplicate conditioning session")
                sessions.add(session.session_id)
                if session.attempt_id in attempts:
                    raise ValueError("duplicate conditioning attempt")
                attempts.add(session.attempt_id)
                if session.status in ("active", "paused"):
                    if binding.actor_id in active_actors:
                        raise ValueError("learner already has a viable session")
                    active_actors.add(binding.actor_id)
            for transition in group.transitions:
                if transition.event.command_id in commands:
                    raise ValueError("duplicate conditioning command")
                commands.add(transition.event.command_id)

        from astra_runtime.domain.persistent_world_native_competency import NativeCompetencyState
        competencies = tuple(self.native_competencies)
        object.__setattr__(self, "native_competencies", competencies)
        seen = set()
        for item in competencies:
            if not isinstance(item, NativeCompetencyState) or item.receipt is None:
                raise ValueError("committed native competency required")
            if (self.logical_time_state.scheduler_profile_id != QUALIFIED_WORLD1_PROFILE_ID
                or item.campaign_id != self.logical_time_state.campaign_id or item.actor_id not in actors):
                raise ValueError("foreign native competency actor or campaign")
            if item.actor_id in seen:
                raise ValueError("duplicate native competency actor")
            seen.add(item.actor_id)

        storage_state = _compose_storage_state_unchecked(self)
        object.__setattr__(
            self,
            "committed_custody_transitions",
            storage_state.lit_state.open_close_state.custody_state
            .committed_custody_transitions,
        )
        object.__setattr__(
            self,
            "object_open_states",
            storage_state.lit_state.open_close_state.object_open_states,
        )
        object.__setattr__(
            self,
            "committed_object_state_transitions",
            storage_state.lit_state.open_close_state
            .committed_object_state_transitions,
        )
        object.__setattr__(
            self,
            "object_lit_states",
            storage_state.lit_state.object_lit_states,
        )
        object.__setattr__(
            self,
            "committed_object_lit_transitions",
            storage_state.lit_state.committed_object_lit_transitions,
        )
        object.__setattr__(
            self,
            "committed_storage_transitions",
            storage_state.committed_storage_transitions,
        )
        displacement_state = PersistentWorldObjectDisplacementRuntimeState(
            storage_state=storage_state,
            committed_object_displacement_transitions=(
                self.committed_object_displacement_transitions
            ),
        )
        object.__setattr__(
            self,
            "committed_object_displacement_transitions",
            displacement_state.committed_object_displacement_transitions,
        )
        handoff_state = PersistentWorldActorObjectHandoffRuntimeState(
            displacement_state=displacement_state,
            committed_actor_object_handoff_transitions=(
                self.committed_actor_object_handoff_transitions
            ),
        )
        object.__setattr__(
            self,
            "committed_actor_object_handoff_transitions",
            handoff_state.committed_actor_object_handoff_transitions,
        )

        existing_ids = {
            item.command_id
            for item in storage_state.lit_state.open_close_state
            .custody_state.movement_state.committed_transitions
        }
        existing_ids.update(
            item.command_id
            for item in storage_state.lit_state.open_close_state
            .custody_state.committed_custody_transitions
        )
        existing_ids.update(
            item.command_id
            for item in storage_state.lit_state.open_close_state
            .committed_object_state_transitions
        )
        existing_ids.update(
            item.command_id
            for item in storage_state.lit_state.committed_object_lit_transitions
        )
        existing_ids.update(
            item.command_id
            for item in storage_state.committed_storage_transitions
        )
        existing_ids.update(
            item.command_id
            for item in self.committed_object_displacement_transitions
        )
        existing_ids.update(
            item.command_id
            for item in self.committed_actor_object_handoff_transitions
        )
        time_ids = {
            item.command_id
            for item in self.logical_time_state.committed_transitions
        }
        if existing_ids & time_ids:
            raise ValueError(
                "logical-time command IDs must not collide with existing "
                "domain command IDs"
            )


def _compose_custody_state_unchecked(state):
    return PersistentWorldObjectCustodyRuntimeState(
        movement_state=state.movement_state,
        committed_custody_transitions=state.committed_custody_transitions,
    )


def _compose_open_close_state_unchecked(state):
    return PersistentWorldObjectOpenCloseRuntimeState(
        custody_state=_compose_custody_state_unchecked(state),
        object_open_states=state.object_open_states,
        committed_object_state_transitions=(
            state.committed_object_state_transitions
        ),
    )


def _compose_lit_state_unchecked(state):
    return PersistentWorldObjectLitRuntimeState(
        open_close_state=_compose_open_close_state_unchecked(state),
        object_lit_states=state.object_lit_states,
        committed_object_lit_transitions=(
            state.committed_object_lit_transitions
        ),
    )


def _compose_storage_state_unchecked(state):
    return PersistentWorldObjectStorageRuntimeState(
        lit_state=_compose_lit_state_unchecked(state),
        committed_storage_transitions=state.committed_storage_transitions,
    )


def _compose_displacement_state_unchecked(state):
    return PersistentWorldObjectDisplacementRuntimeState(
        storage_state=_compose_storage_state_unchecked(state),
        committed_object_displacement_transitions=(
            state.committed_object_displacement_transitions
        ),
    )


def _compose_handoff_state_unchecked(state):
    return PersistentWorldActorObjectHandoffRuntimeState(
        displacement_state=_compose_displacement_state_unchecked(state),
        committed_actor_object_handoff_transitions=(
            state.committed_actor_object_handoff_transitions
        ),
    )


def create_persistent_world_runtime_composition(
    *,
    movement_state: PersistentWorldMovementRuntimeState,
    object_open_states: Sequence[PersistentWorldObjectOpenState] = (),
    object_lit_states: Sequence[PersistentWorldObjectLitState] = (),
    logical_time_state: PersistentWorldLogicalTimeState | None = None,
) -> PersistentWorldRuntimeComposition:
    return PersistentWorldRuntimeComposition(
        movement_state=movement_state,
        object_open_states=tuple(object_open_states),
        object_lit_states=tuple(object_lit_states),
        logical_time_state=(
            logical_time_state or create_persistent_world_logical_time_state()
        ),
    )


def create_persistent_world_runtime_composition_from_storage_state(
    storage_state: PersistentWorldObjectStorageRuntimeState,
    *,
    logical_time_state: PersistentWorldLogicalTimeState | None = None,
    committed_object_displacement_transitions=(),
    committed_actor_object_handoff_transitions=(),
) -> PersistentWorldRuntimeComposition:
    if not isinstance(storage_state, PersistentWorldObjectStorageRuntimeState):
        raise TypeError(
            "storage_state must be PersistentWorldObjectStorageRuntimeState"
        )
    lit_state = storage_state.lit_state
    open_close_state = lit_state.open_close_state
    custody_state = open_close_state.custody_state
    return PersistentWorldRuntimeComposition(
        movement_state=custody_state.movement_state,
        committed_custody_transitions=(
            custody_state.committed_custody_transitions
        ),
        object_open_states=open_close_state.object_open_states,
        committed_object_state_transitions=(
            open_close_state.committed_object_state_transitions
        ),
        object_lit_states=lit_state.object_lit_states,
        committed_object_lit_transitions=(
            lit_state.committed_object_lit_transitions
        ),
        committed_storage_transitions=storage_state.committed_storage_transitions,
        committed_object_displacement_transitions=tuple(
            committed_object_displacement_transitions
        ),
        committed_actor_object_handoff_transitions=tuple(
            committed_actor_object_handoff_transitions
        ),
        logical_time_state=(
            logical_time_state or create_persistent_world_logical_time_state()
        ),
    )


def compose_persistent_world_custody_state(state):
    if not isinstance(state, PersistentWorldRuntimeComposition):
        raise TypeError("state must be PersistentWorldRuntimeComposition")
    return _compose_custody_state_unchecked(state)


def compose_persistent_world_open_close_state(state):
    if not isinstance(state, PersistentWorldRuntimeComposition):
        raise TypeError("state must be PersistentWorldRuntimeComposition")
    return _compose_open_close_state_unchecked(state)


def compose_persistent_world_lit_state(state):
    if not isinstance(state, PersistentWorldRuntimeComposition):
        raise TypeError("state must be PersistentWorldRuntimeComposition")
    return _compose_lit_state_unchecked(state)


def compose_persistent_world_storage_state(state):
    if not isinstance(state, PersistentWorldRuntimeComposition):
        raise TypeError("state must be PersistentWorldRuntimeComposition")
    return _compose_storage_state_unchecked(state)


def compose_persistent_world_object_displacement_state(state):
    if not isinstance(state, PersistentWorldRuntimeComposition):
        raise TypeError("state must be PersistentWorldRuntimeComposition")
    return _compose_displacement_state_unchecked(state)


def compose_persistent_world_actor_object_handoff_state(state):
    if not isinstance(state, PersistentWorldRuntimeComposition):
        raise TypeError("state must be PersistentWorldRuntimeComposition")
    return _compose_handoff_state_unchecked(state)


def digest_persistent_world_runtime_composition(state) -> str:
    if not isinstance(state, PersistentWorldRuntimeComposition):
        raise TypeError("state must be PersistentWorldRuntimeComposition")
    return _digest_world1_components(
        digest_persistent_world_object_storage_runtime_state(
            _compose_storage_state_unchecked(state)
        ),
        digest_persistent_world_logical_time_state(state.logical_time_state),
        state.native_conditioning, state.native_competencies,
    )


def _digest_world1_components(storage_digest, time_digest, native_conditioning=(), native_competencies=()):
    material = {
        "state_family": "persistent_world_runtime_composition_world1",
        "storage_world_state_digest": storage_digest,
        "logical_time_state_digest": time_digest,
    }
    if native_conditioning:
        material["native_conditioning"] = [g.digest() for g in native_conditioning]
    if native_competencies:
        material["native_competencies"] = [g.digest() for g in native_competencies]
    canonical = json.dumps(
        material,
        sort_keys=True,
        separators=(",", ":"),
        ensure_ascii=True,
        allow_nan=False,
    )
    return hashlib.sha256(canonical.encode("utf-8")).hexdigest()


def _copy(state, **changes):
    values = {
        "movement_state": state.movement_state,
        "committed_custody_transitions": state.committed_custody_transitions,
        "object_open_states": state.object_open_states,
        "committed_object_state_transitions": (
            state.committed_object_state_transitions
        ),
        "object_lit_states": state.object_lit_states,
        "committed_object_lit_transitions": (
            state.committed_object_lit_transitions
        ),
        "committed_storage_transitions": state.committed_storage_transitions,
        "committed_object_displacement_transitions": (
            state.committed_object_displacement_transitions
        ),
        "committed_actor_object_handoff_transitions": (
            state.committed_actor_object_handoff_transitions
        ),
        "logical_time_state": state.logical_time_state,
        "native_conditioning": state.native_conditioning,
        "native_competencies": state.native_competencies,
    }
    values.update(changes)
    return PersistentWorldRuntimeComposition(**values)


def replace_persistent_world_runtime_movement_state(*, state, movement_state):
    return _copy(state, movement_state=movement_state)


def replace_persistent_world_runtime_custody_state(*, state, custody_state):
    return _copy(
        state,
        movement_state=custody_state.movement_state,
        committed_custody_transitions=(
            custody_state.committed_custody_transitions
        ),
    )


def replace_persistent_world_runtime_open_close_state(
    *, state, open_close_state
):
    custody_state = open_close_state.custody_state
    return _copy(
        state,
        movement_state=custody_state.movement_state,
        committed_custody_transitions=(
            custody_state.committed_custody_transitions
        ),
        object_open_states=open_close_state.object_open_states,
        committed_object_state_transitions=(
            open_close_state.committed_object_state_transitions
        ),
    )


def replace_persistent_world_runtime_lit_state(*, state, lit_state):
    open_close_state = lit_state.open_close_state
    custody_state = open_close_state.custody_state
    return _copy(
        state,
        movement_state=custody_state.movement_state,
        committed_custody_transitions=(
            custody_state.committed_custody_transitions
        ),
        object_open_states=open_close_state.object_open_states,
        committed_object_state_transitions=(
            open_close_state.committed_object_state_transitions
        ),
        object_lit_states=lit_state.object_lit_states,
        committed_object_lit_transitions=(
            lit_state.committed_object_lit_transitions
        ),
    )


def replace_persistent_world_runtime_storage_state(*, state, storage_state):
    lit_state = storage_state.lit_state
    open_close_state = lit_state.open_close_state
    custody_state = open_close_state.custody_state
    return _copy(
        state,
        movement_state=custody_state.movement_state,
        committed_custody_transitions=(
            custody_state.committed_custody_transitions
        ),
        object_open_states=open_close_state.object_open_states,
        committed_object_state_transitions=(
            open_close_state.committed_object_state_transitions
        ),
        object_lit_states=lit_state.object_lit_states,
        committed_object_lit_transitions=(
            lit_state.committed_object_lit_transitions
        ),
        committed_storage_transitions=(
            storage_state.committed_storage_transitions
        ),
    )


def replace_persistent_world_runtime_displacement_state(
    *, state, displacement_state
):
    if not isinstance(
        displacement_state,
        PersistentWorldObjectDisplacementRuntimeState,
    ):
        raise TypeError(
            "displacement_state must be PersistentWorldObjectDisplacementRuntimeState"
        )
    storage_state = displacement_state.storage_state
    lit_state = storage_state.lit_state
    open_close_state = lit_state.open_close_state
    custody_state = open_close_state.custody_state
    return _copy(
        state,
        movement_state=custody_state.movement_state,
        committed_custody_transitions=(
            custody_state.committed_custody_transitions
        ),
        object_open_states=open_close_state.object_open_states,
        committed_object_state_transitions=(
            open_close_state.committed_object_state_transitions
        ),
        object_lit_states=lit_state.object_lit_states,
        committed_object_lit_transitions=(
            lit_state.committed_object_lit_transitions
        ),
        committed_storage_transitions=(
            storage_state.committed_storage_transitions
        ),
        committed_object_displacement_transitions=(
            displacement_state.committed_object_displacement_transitions
        ),
    )


def replace_persistent_world_runtime_actor_object_handoff_state(
    *, state, handoff_state
):
    if not isinstance(
        handoff_state,
        PersistentWorldActorObjectHandoffRuntimeState,
    ):
        raise TypeError(
            "handoff_state must be PersistentWorldActorObjectHandoffRuntimeState"
        )
    displacement_state = handoff_state.displacement_state
    storage_state = displacement_state.storage_state
    lit_state = storage_state.lit_state
    open_close_state = lit_state.open_close_state
    custody_state = open_close_state.custody_state
    return _copy(
        state,
        movement_state=custody_state.movement_state,
        committed_custody_transitions=(
            custody_state.committed_custody_transitions
        ),
        object_open_states=open_close_state.object_open_states,
        committed_object_state_transitions=(
            open_close_state.committed_object_state_transitions
        ),
        object_lit_states=lit_state.object_lit_states,
        committed_object_lit_transitions=(
            lit_state.committed_object_lit_transitions
        ),
        committed_storage_transitions=(
            storage_state.committed_storage_transitions
        ),
        committed_object_displacement_transitions=(
            displacement_state.committed_object_displacement_transitions
        ),
        committed_actor_object_handoff_transitions=(
            handoff_state.committed_actor_object_handoff_transitions
        ),
    )


def replace_persistent_world_runtime_logical_time_state(
    *, state, logical_time_state
):
    return _copy(state, logical_time_state=logical_time_state)


def replace_persistent_world_runtime_native_conditioning(*, state, groups):
    return _copy(state, native_conditioning=tuple(groups))


def replace_persistent_world_runtime_native_competencies(*, state, competencies):
    return _copy(state, native_competencies=tuple(competencies))
