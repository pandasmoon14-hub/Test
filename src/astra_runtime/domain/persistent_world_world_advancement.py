"""WORLD-1/WORLD-2 bounded atomic world-advancement composition.

This module does not own temporal, spatial, or object-state semantics. It
composes immutable prepared/committed values so the application replaces its
authoritative flat root only after AFQR-04 time and the selected already-owned
WORLD-1/WORLD-2 consequence succeed together.
"""

from __future__ import annotations

from dataclasses import dataclass

from astra_runtime.domain.persistent_world_logical_time import (
    PersistentWorldLogicalTimeCommitReceipt,
    PersistentWorldLogicalTimePreparedTransition,
    commit_prepared_persistent_world_logical_time,
)
from astra_runtime.domain.persistent_world_movement_integration import (
    PersistentWorldMovementCommitReceipt,
    PersistentWorldMovementPreparedTransition,
    commit_prepared_persistent_world_movement,
)
from astra_runtime.domain.persistent_world_object_open_close import (
    PersistentWorldObjectOpenCloseCommitReceipt,
    PersistentWorldObjectOpenClosePreparedTransition,
    commit_prepared_persistent_world_object_open_close,
)
from astra_runtime.domain.persistent_world_object_storage_transfer import (
    digest_persistent_world_object_storage_runtime_state,
)
from astra_runtime.domain.persistent_world_runtime_composition import (
    PersistentWorldRuntimeComposition,
    _digest_world1_components,
    compose_persistent_world_open_close_state,
    compose_persistent_world_storage_state,
    digest_persistent_world_runtime_composition,
    replace_persistent_world_runtime_logical_time_state,
    replace_persistent_world_runtime_movement_state,
    replace_persistent_world_runtime_open_close_state,
)
from astra_runtime.kernel.record_identity import is_valid_record_id
from astra_runtime.kernel.state_delta import StateDeltaEnvelope
from astra_runtime.kernel.transaction_preview import TransactionPreview


class PersistentWorldWorldAdvancementError(ValueError):
    """Raised when bounded WORLD-1/WORLD-2 composition is inconsistent."""


@dataclass(frozen=True, kw_only=True)
class PersistentWorldWorldAdvancementResult:
    state: PersistentWorldRuntimeComposition
    time_receipt: PersistentWorldLogicalTimeCommitReceipt
    time_preview: TransactionPreview
    time_state_delta: StateDeltaEnvelope
    movement_receipt: PersistentWorldMovementCommitReceipt
    movement_preview: TransactionPreview
    movement_state_delta: StateDeltaEnvelope
    due_process_ref: str
    technical_retry: bool


@dataclass(frozen=True, kw_only=True)
class PersistentWorldWorldInteractionAdvancementResult:
    state: PersistentWorldRuntimeComposition
    time_receipt: PersistentWorldLogicalTimeCommitReceipt
    time_preview: TransactionPreview
    time_state_delta: StateDeltaEnvelope
    interaction_receipt: PersistentWorldObjectOpenCloseCommitReceipt
    interaction_preview: TransactionPreview
    interaction_state_delta: StateDeltaEnvelope
    due_process_ref: str
    technical_retry: bool


def _validate_world_advancement_inputs(
    *,
    state: PersistentWorldRuntimeComposition,
    due_process_ref: str,
) -> None:
    if not isinstance(state, PersistentWorldRuntimeComposition):
        raise PersistentWorldWorldAdvancementError(
            "state must be PersistentWorldRuntimeComposition"
        )
    if not is_valid_record_id(due_process_ref):
        raise PersistentWorldWorldAdvancementError(
            "due_process_ref must be a valid record ID"
        )


def commit_prepared_persistent_world_world_advancement(
    *,
    state: PersistentWorldRuntimeComposition,
    time_prepared: PersistentWorldLogicalTimePreparedTransition,
    movement_prepared: PersistentWorldMovementPreparedTransition,
    due_process_ref: str,
) -> PersistentWorldWorldAdvancementResult:
    _validate_world_advancement_inputs(
        state=state,
        due_process_ref=due_process_ref,
    )

    time_result = commit_prepared_persistent_world_logical_time(
        state=state.logical_time_state,
        prepared=time_prepared,
    )
    movement_result = commit_prepared_persistent_world_movement(
        state=state.movement_state,
        prepared=movement_prepared,
    )

    if time_result.technical_retry != movement_result.technical_retry:
        raise PersistentWorldWorldAdvancementError(
            "WORLD movement time and consequence retry state disagree"
        )

    candidate = replace_persistent_world_runtime_movement_state(
        state=state,
        movement_state=movement_result.state,
    )
    candidate = replace_persistent_world_runtime_logical_time_state(
        state=candidate,
        logical_time_state=time_result.state,
    )

    return PersistentWorldWorldAdvancementResult(
        state=candidate,
        time_receipt=time_result.receipt,
        time_preview=time_result.preview,
        time_state_delta=time_result.state_delta,
        movement_receipt=movement_result.receipt,
        movement_preview=movement_result.preview,
        movement_state_delta=movement_result.state_delta,
        due_process_ref=due_process_ref,
        technical_retry=time_result.technical_retry,
    )


def commit_prepared_persistent_world_world_interaction_advancement(
    *,
    state: PersistentWorldRuntimeComposition,
    time_prepared: PersistentWorldLogicalTimePreparedTransition,
    interaction_prepared: PersistentWorldObjectOpenClosePreparedTransition,
    due_process_ref: str,
) -> PersistentWorldWorldInteractionAdvancementResult:
    """Atomically compose one time step with one existing open/close owner step."""

    _validate_world_advancement_inputs(
        state=state,
        due_process_ref=due_process_ref,
    )

    time_result = commit_prepared_persistent_world_logical_time(
        state=state.logical_time_state,
        prepared=time_prepared,
    )
    interaction_result = commit_prepared_persistent_world_object_open_close(
        state=compose_persistent_world_open_close_state(state),
        prepared=interaction_prepared,
    )

    if time_result.technical_retry != interaction_result.technical_retry:
        raise PersistentWorldWorldAdvancementError(
            "WORLD interaction time and consequence retry state disagree"
        )

    candidate = replace_persistent_world_runtime_open_close_state(
        state=state,
        open_close_state=interaction_result.state,
    )
    candidate = replace_persistent_world_runtime_logical_time_state(
        state=candidate,
        logical_time_state=time_result.state,
    )

    return PersistentWorldWorldInteractionAdvancementResult(
        state=candidate,
        time_receipt=time_result.receipt,
        time_preview=time_result.preview,
        time_state_delta=time_result.state_delta,
        interaction_receipt=interaction_result.receipt,
        interaction_preview=interaction_result.preview,
        interaction_state_delta=interaction_result.state_delta,
        due_process_ref=due_process_ref,
        technical_retry=time_result.technical_retry,
    )


class QualifiedWorld1TemporalProvider:
    """Backend adapter for a complete common-prior WORLD-1 process inventory.

    Implementations must inspect actual semantic owners, including processes
    outside the flat composition, and reject unbound legacy time-dependent
    work. No provider is installed by default.
    """

    def qualify_world(self, *, state, command):
        raise NotImplementedError("a bound world inventory is required")


@dataclass(frozen=True, kw_only=True)
class QualifiedWorld1AdvancementResult:
    state: PersistentWorldRuntimeComposition
    time_receipt: PersistentWorldLogicalTimeCommitReceipt
    technical_retry: bool


def advance_qualified_world1_time(*, state, command, expected_time_digest, provider):
    """Install an inert qualified span in a new root.

    Consequential boundaries require a composed owner transaction. Until
    those bindings exist, refuse their installation before any mutation.
    The lower-level time preparation exposes the qualified prefix and limits
    to the owning coordinator.
    """
    from astra_runtime.domain.persistent_world_logical_time import (
        prepare_qualified_world1_time, commit_qualified_world1_time,
    )

    if not isinstance(state, PersistentWorldRuntimeComposition):
        raise PersistentWorldWorldAdvancementError("WORLD-1 root required")

    class BoundProvider:
        def qualify(self, *, state: object, command):
            evidence = provider.qualify_world(state=root, command=command)
            if evidence.owner_state_digest != digest_persistent_world_runtime_composition(root):
                raise PersistentWorldWorldAdvancementError("provider world root binding mismatch")
            return evidence

    from astra_runtime.domain._deterministic_transition_support import (
        find_committed_transition, command_fingerprint_matches,
    )
    from astra_runtime.domain.persistent_world_logical_time import (
        QUALIFIED_WORLD1_PROFILE_ID, fingerprint_persistent_world_logical_time_command,
        PersistentWorldLogicalTimeRetryConflictError,
    )

    root = state
    if root.logical_time_state.scheduler_profile_id != QUALIFIED_WORLD1_PROFILE_ID:
        raise PersistentWorldWorldAdvancementError("qualified WORLD-1 profile required")
    fingerprint = fingerprint_persistent_world_logical_time_command(command)
    existing = find_committed_transition(root.logical_time_state.committed_transitions, command.command_id)
    if existing is not None:
        if not command_fingerprint_matches(existing, fingerprint):
            raise PersistentWorldLogicalTimeRetryConflictError("qualified command identity conflict")
        # A lower-level committed prefix is staging evidence, not proof of a
        # WORLD-1 installation. The retry must preserve the same inert-only
        # and root-binding requirements as the original world advancement.
        payload = existing.state_delta.payload
        if payload.get("reached_boundaries") != []:
            raise PersistentWorldWorldAdvancementError(
                "consequential boundary requires a grouped semantic-owner transaction")
        prior_root_digest = _digest_world1_components(
            digest_persistent_world_object_storage_runtime_state(compose_persistent_world_storage_state(root)),
            existing.receipt.pre_state_digest,
        )
        if payload.get("provider_evidence", {}).get("owner_state_digest") != prior_root_digest:
            raise PersistentWorldWorldAdvancementError("provider world root binding mismatch")
        return QualifiedWorld1AdvancementResult(
            state=root, time_receipt=existing.receipt, technical_retry=True)
    bound = BoundProvider()
    prepared = prepare_qualified_world1_time(
        state=root.logical_time_state, command=command,
        expected_pre_state_digest=expected_time_digest, provider=bound)
    if prepared.state_delta.payload["reached_boundaries"]:
        raise PersistentWorldWorldAdvancementError(
            "consequential boundary requires a grouped semantic-owner transaction")
    result = commit_qualified_world1_time(
        state=root.logical_time_state, prepared=prepared, command=command, provider=bound)
    return QualifiedWorld1AdvancementResult(
        state=replace_persistent_world_runtime_logical_time_state(
            state=root, logical_time_state=result.state),
        time_receipt=result.receipt, technical_retry=result.technical_retry)
