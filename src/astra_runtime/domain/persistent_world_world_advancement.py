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
from astra_runtime.domain.persistent_world_runtime_composition import (
    PersistentWorldRuntimeComposition,
    compose_persistent_world_open_close_state,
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
    requested = command.payload.get("requested_si", ())
    active = any(s.status == "active" for g in root.native_conditioning for s in g.sessions)
    if active and requested not in ([0, 1], (0, 1)):
        raise PersistentWorldWorldAdvancementError(
            "active conditioning requires grouped qualified work and time")
    if root.logical_time_state.scheduler_profile_id != QUALIFIED_WORLD1_PROFILE_ID:
        raise PersistentWorldWorldAdvancementError("qualified WORLD-1 profile required")
    fingerprint = fingerprint_persistent_world_logical_time_command(command)
    existing = find_committed_transition(root.logical_time_state.committed_transitions, command.command_id)
    if existing is not None:
        if not command_fingerprint_matches(existing, fingerprint):
            raise PersistentWorldLogicalTimeRetryConflictError("qualified command identity conflict")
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


def admit_world1_conditioning_source(*, state, binding, receipt_id, stock_authority):
    """Admit a verified source into the qualified root without creating stock."""
    from astra_runtime.domain.persistent_world_native_b0 import admit_native_b0
    from astra_runtime.domain.persistent_world_native_conditioning import NativeConditioningState
    from astra_runtime.domain.persistent_world_runtime_composition import (
        replace_persistent_world_runtime_native_conditioning,
    )
    stock = admit_native_b0(binding=binding, receipt_id=receipt_id, authority=stock_authority)
    return replace_persistent_world_runtime_native_conditioning(
        state=state, groups=(*state.native_conditioning, NativeConditioningState(stock)))


def commit_world1_conditioning(*, state, binding, event, expected_digest, stock_authority, authority):
    """Install the complete immutable owner group or leave the root unchanged."""
    if event.kind == "work":
        raise PersistentWorldWorldAdvancementError("work must commit with qualified time")
    return _commit_world1_conditioning(state=state, binding=binding, event=event,
        expected_digest=expected_digest, stock_authority=stock_authority, authority=authority)


def _commit_world1_conditioning(*, state, binding, event, expected_digest, stock_authority, authority):
    from astra_runtime.domain.persistent_world_native_conditioning import commit_conditioning
    from astra_runtime.domain.persistent_world_runtime_composition import (
        replace_persistent_world_runtime_native_conditioning,
    )
    groups = list(state.native_conditioning)
    matches = [i for i, g in enumerate(groups) if g.stock.admission.binding == binding]
    if len(matches) != 1:
        raise PersistentWorldWorldAdvancementError("qualified source owner missing")
    i = matches[0]
    candidate, receipt, retry = commit_conditioning(state=groups[i], event=event,
        expected_digest=expected_digest, clock=state.logical_time_state,
        stock_authority=stock_authority, authority=authority)
    if retry:
        return state, receipt, True
    groups[i] = candidate
    return replace_persistent_world_runtime_native_conditioning(state=state, groups=groups), receipt, False



def advance_world1_conditioning(*, state, binding, event, time_command,
                                expected_time_digest, expected_conditioning_digest,
                                temporal_provider, stock_authority, authority):
    """Stage one learner's qualified time and actual work as one WORLD-1 root.

    Other active learners and unbound consequential effects fail closed until
    a multi-actor group provider is available.
    """
    from dataclasses import replace
    from fractions import Fraction
    from astra_runtime.domain.native_shared_sense_acquisition import conditioning_progress, SESSION_SECONDS
    from astra_runtime.domain.persistent_world_native_conditioning import conditioning_reader
    from astra_runtime.domain.persistent_world_logical_time import (
        prepare_qualified_world1_time, commit_qualified_world1_time,
    )
    from astra_runtime.domain.persistent_world_runtime_composition import (
        replace_persistent_world_runtime_logical_time_state,
    )
    if event.kind != "work":
        raise PersistentWorldWorldAdvancementError("qualified work event required")
    from astra_runtime.domain.persistent_world_logical_time import fingerprint_persistent_world_logical_time_command
    from astra_runtime.kernel.record_identity import build_record_id
    fingerprint = fingerprint_persistent_world_logical_time_command(time_command)
    expected_receipt = build_record_id("time_receipt", fingerprint[:24])
    if event.boundary_receipt_id != expected_receipt:
        raise PersistentWorldWorldAdvancementError("work must bind the proposed time receipt")
    prior_time = next((t for t in state.logical_time_state.committed_transitions
                       if t.command_id == time_command.command_id), None)
    prior_event = next((t for g in state.native_conditioning for t in g.transitions
                        if t.event.command_id == event.command_id), None)
    if prior_time or prior_event:
        if (prior_time is None or prior_event is None or prior_time.command_fingerprint != fingerprint
            or prior_event.event != event or prior_time.receipt.receipt_id != expected_receipt
            or not any(g.stock.admission.binding == binding and prior_event in g.transitions
                       for g in state.native_conditioning)):
            raise PersistentWorldWorldAdvancementError("partial or conflicting conditioning group")
        return state, prior_time.receipt, prior_event.receipt
    active = [(g, s) for g in state.native_conditioning for s in g.sessions if s.status == "active"]
    if len(active) != 1 or active[0][0].stock.admission.binding != binding or active[0][1].session_id != event.session_id:
        raise PersistentWorldWorldAdvancementError("all active conditioning owners must join the group")
    group, session = active[0]
    progress = conditioning_progress(conditioning_reader(group, state.logical_time_state, authority), session.session_id)

    class BoundProvider:
        def qualify(self, *, state: object, command):
            evidence = temporal_provider.qualify_world(state=root, command=command)
            if evidence.owner_state_digest != digest_persistent_world_runtime_composition(root):
                raise PersistentWorldWorldAdvancementError("provider world root binding mismatch")
            return evidence

    root = state
    provider = BoundProvider()
    prepared = prepare_qualified_world1_time(state=root.logical_time_state, command=time_command,
        expected_pre_state_digest=expected_time_digest, provider=provider)
    payload = prepared.state_delta.payload
    span = Fraction(*payload["span_si"])
    if (span <= 0 or span > SESSION_SECONDS - progress
        or payload["provider_evidence"]["procedure_id"] != "dec599-conditioning-v1"
        or any(b["kind"] != "due_activity" or b["owner_receipt_id"] != session.session_id
               for b in payload["reached_boundaries"])):
        raise PersistentWorldWorldAdvancementError("unsupported conditioning boundary")
    timed = commit_qualified_world1_time(state=root.logical_time_state, prepared=prepared,
                                         command=time_command, provider=provider)
    if timed.technical_retry:
        raise PersistentWorldWorldAdvancementError("retry the committed world group")
    work = authority.reader(timed.state).work(event.work_id)
    if (work is None or work.start != Fraction(*payload["from_si"])
        or work.end != Fraction(*payload["to_si"])):
        raise PersistentWorldWorldAdvancementError("work must cover the shared qualified span")
    candidate = replace_persistent_world_runtime_logical_time_state(state=root, logical_time_state=timed.state)
    candidate, receipt, retry = _commit_world1_conditioning(state=candidate, binding=binding, event=event,
        expected_digest=expected_conditioning_digest, stock_authority=stock_authority, authority=authority)
    if retry:
        raise PersistentWorldWorldAdvancementError("partial conditioning group")
    return candidate, timed.receipt, receipt


def commit_world1_native_competency(*, state, request, expected_digest, authority):
    """Install an acquired method against this common-prior root."""
    from astra_runtime.domain.persistent_world_native_competency import (
        create_native_competency, commit_native_competency,
    )
    from astra_runtime.domain.persistent_world_runtime_composition import (
        replace_persistent_world_runtime_native_competencies,
    )
    matches = [c for c in state.native_competencies if c.actor_id == request.actor_id]
    if len(matches) > 1:
        raise PersistentWorldWorldAdvancementError("duplicate competency owner")
    if matches and matches[0].receipt.request == request:
        return state, matches[0].receipt, True
    if request.owner_root_digest != digest_persistent_world_runtime_composition(state):
        raise PersistentWorldWorldAdvancementError("competency common-prior world root mismatch")
    prior = matches[0] if matches else create_native_competency(
        campaign_id=request.campaign_id, actor_id=request.actor_id)
    result, receipt, retry = commit_native_competency(
        state=prior, request=request, expected_digest=expected_digest, authority=authority)
    if retry:
        return state, receipt, True
    groups = tuple(c for c in state.native_competencies if c.actor_id != request.actor_id)
    return replace_persistent_world_runtime_native_competencies(
        state=state, competencies=(*groups, result)), receipt, False
