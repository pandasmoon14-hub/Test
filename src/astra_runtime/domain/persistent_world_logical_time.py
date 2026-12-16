"""WORLD-1 bounded AFQR-04 logical-time runtime.

This module implements only the smallest executable logical-time capability
required by the Myravant WORLD-1 playable slice. It owns logical position and
immutable evidence of bounded `wait` transitions. It does not own spatial
movement, NPC agency, wall-clock progression, calendars, universal turns,
offline progression, generalized scheduling, or model decisions.
"""

from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass, replace
from fractions import Fraction
from typing import Mapping, Protocol

from astra_runtime.domain._deterministic_transition_support import (
    command_fingerprint_matches,
    find_committed_transition,
    fingerprint_command_envelope,
)
from astra_runtime.domain.command_kind_routing_skeleton import route_command_envelope
from astra_runtime.kernel.command_envelope import CommandEnvelope, create_command_envelope, validate_command_envelope
from astra_runtime.kernel.record_identity import build_record_id, is_valid_record_id
from astra_runtime.kernel.state_delta import (
    StateDeltaEnvelope,
    create_state_delta_envelope,
    validate_state_delta_envelope,
)
from astra_runtime.kernel.transaction_preview import (
    TransactionPreview,
    create_transaction_preview,
    validate_transaction_preview,
)

WORLD1_SCHEDULER_PROFILE_ID = "terminal-play-bounded-world-step-v1"
QUALIFIED_WORLD1_PROFILE_ID = "world1-qualified-si-v1"
# DEC638 reference profile only. No legacy step or universal round conversion.
DEC599_REFERENCE_ROUND_SI = (4, 1)
WORLD1_LOGICAL_TIME_RECORD_ID = build_record_id("state", "world1-logical-time")


class PersistentWorldLogicalTimeError(ValueError):
    """Base WORLD-1 logical-time error."""


class InvalidPersistentWorldLogicalTimeRequestError(PersistentWorldLogicalTimeError):
    pass


class PersistentWorldLogicalTimeStaleStateError(PersistentWorldLogicalTimeError):
    pass


class PersistentWorldLogicalTimeRetryConflictError(PersistentWorldLogicalTimeError):
    pass


class PersistentWorldLogicalTimeReplayError(PersistentWorldLogicalTimeError):
    pass


@dataclass(frozen=True, kw_only=True)
class PersistentWorldLogicalTimeCommitReceipt:
    receipt_id: str
    command_id: str
    command_fingerprint: str
    scheduler_profile_id: str
    pre_position: int
    post_position: int
    pre_state_digest: str
    post_state_digest: str
    preview_id: str
    state_delta_id: str
    status: str = "committed"

    def to_dict(self) -> dict[str, object]:
        return {
            "receipt_id": self.receipt_id,
            "command_id": self.command_id,
            "command_fingerprint": self.command_fingerprint,
            "scheduler_profile_id": self.scheduler_profile_id,
            "pre_position": self.pre_position,
            "post_position": self.post_position,
            "pre_state_digest": self.pre_state_digest,
            "post_state_digest": self.post_state_digest,
            "preview_id": self.preview_id,
            "state_delta_id": self.state_delta_id,
            "status": self.status,
        }


@dataclass(frozen=True, kw_only=True)
class PersistentWorldLogicalTimeCommittedTransition:
    command_id: str
    command_fingerprint: str
    preview: TransactionPreview
    state_delta: StateDeltaEnvelope
    receipt: PersistentWorldLogicalTimeCommitReceipt


@dataclass(frozen=True, kw_only=True)
class PersistentWorldLogicalTimeState:
    scheduler_profile_id: str = WORLD1_SCHEDULER_PROFILE_ID
    logical_position: int = 0
    campaign_id: str | None = None
    elapsed_si: tuple[int, int] = (0, 1)
    temporal_chain: str = "0" * 64
    committed_transitions: tuple[
        PersistentWorldLogicalTimeCommittedTransition, ...
    ] = ()

    def __post_init__(self) -> None:
        if self.scheduler_profile_id not in (WORLD1_SCHEDULER_PROFILE_ID, QUALIFIED_WORLD1_PROFILE_ID):
            raise InvalidPersistentWorldLogicalTimeRequestError(
                "WORLD-1 supports only its pinned scheduler profile"
            )
        if type(self.logical_position) is not int or self.logical_position < 0:
            raise InvalidPersistentWorldLogicalTimeRequestError(
                "logical_position must be a non-negative integer"
            )
        _si_fraction(self.elapsed_si)
        _require_digest(self.temporal_chain, "temporal_chain")
        if self.scheduler_profile_id == WORLD1_SCHEDULER_PROFILE_ID:
            if self.campaign_id is not None or self.elapsed_si != (0, 1) or self.temporal_chain != "0" * 64:
                raise InvalidPersistentWorldLogicalTimeRequestError("legacy time has no SI coordinate")
        elif not isinstance(self.campaign_id, str) or not self.campaign_id.strip():
            raise InvalidPersistentWorldLogicalTimeRequestError("qualified time requires campaign identity")
        transitions = tuple(self.committed_transitions)
        if any(
            not isinstance(item, PersistentWorldLogicalTimeCommittedTransition)
            for item in transitions
        ):
            raise InvalidPersistentWorldLogicalTimeRequestError(
                "committed_transitions must contain logical-time transitions"
            )
        ids = [item.command_id for item in transitions]
        if len(ids) != len(set(ids)):
            raise InvalidPersistentWorldLogicalTimeRequestError(
                "committed logical-time command IDs must be unique"
            )
        object.__setattr__(self, "committed_transitions", transitions)


@dataclass(frozen=True, kw_only=True)
class PersistentWorldLogicalTimePreparedTransition:
    command_id: str
    command_fingerprint: str
    scheduler_profile_id: str
    pre_position: int
    post_position: int
    pre_state_digest: str
    post_state_digest: str
    routing_family: str
    owner_route: str
    preview: TransactionPreview
    state_delta: StateDeltaEnvelope
    elapsed_after: tuple[int, int] | None = None
    chain_after: str | None = None


@dataclass(frozen=True, kw_only=True)
class PersistentWorldLogicalTimeExecutionResult:
    state: PersistentWorldLogicalTimeState
    receipt: PersistentWorldLogicalTimeCommitReceipt
    preview: TransactionPreview
    state_delta: StateDeltaEnvelope
    technical_retry: bool


def _si_fraction(value: object) -> Fraction:
    """Accept only canonical JSON-compatible rational SI seconds."""
    if (not isinstance(value, tuple) or len(value) != 2
        or any(type(n) is not int for n in value) or value[0] < 0
        or value[1] <= 0):
        raise InvalidPersistentWorldLogicalTimeRequestError("invalid rational SI seconds")
    result = Fraction(*value)
    if (result.numerator, result.denominator) != value:
        raise InvalidPersistentWorldLogicalTimeRequestError("SI seconds must be reduced")
    return result


def _si_pair(value: Fraction) -> tuple[int, int]:
    return value.numerator, value.denominator


def create_qualified_world1_time(*, campaign_id: str) -> PersistentWorldLogicalTimeState:
    """Create a new opt-in origin. Legacy campaigns cannot be converted."""
    return PersistentWorldLogicalTimeState(
        scheduler_profile_id=QUALIFIED_WORLD1_PROFILE_ID, campaign_id=campaign_id
    )


def create_persistent_world_logical_time_state(
    *,
    scheduler_profile_id: str = WORLD1_SCHEDULER_PROFILE_ID,
    logical_position: int = 0,
) -> PersistentWorldLogicalTimeState:
    return PersistentWorldLogicalTimeState(
        scheduler_profile_id=scheduler_profile_id,
        logical_position=logical_position,
    )


def digest_persistent_world_logical_time_state(
    state: PersistentWorldLogicalTimeState,
) -> str:
    if not isinstance(state, PersistentWorldLogicalTimeState):
        raise InvalidPersistentWorldLogicalTimeRequestError(
            "state must be PersistentWorldLogicalTimeState"
        )
    material = {
        "state_family": "world1_logical_time",
        "scheduler_profile_id": state.scheduler_profile_id,
        "logical_position": state.logical_position,
    }
    if state.scheduler_profile_id == QUALIFIED_WORLD1_PROFILE_ID:
        material.update(campaign_id=state.campaign_id, elapsed_si=state.elapsed_si, temporal_chain=state.temporal_chain)
    canonical = json.dumps(
        material,
        sort_keys=True,
        separators=(",", ":"),
        ensure_ascii=True,
        allow_nan=False,
    )
    return hashlib.sha256(canonical.encode("utf-8")).hexdigest()


def fingerprint_persistent_world_logical_time_command(command: CommandEnvelope) -> str:
    if not validate_command_envelope(command):
        raise InvalidPersistentWorldLogicalTimeRequestError(
            "command failed CommandEnvelope validation"
        )
    try:
        return fingerprint_command_envelope(command, allow_nan=False)
    except (TypeError, ValueError) as exc:
        raise InvalidPersistentWorldLogicalTimeRequestError(
            "logical-time command must be deterministically JSON-serializable"
        ) from exc


def _validate_wait_command(command: CommandEnvelope) -> None:
    normalized = command.command_type.strip().lower().replace("-", "_")
    if normalized != "wait":
        raise InvalidPersistentWorldLogicalTimeRequestError(
            "WORLD-1 logical time supports only wait"
        )
    if dict(command.payload) != {
        "advance_steps": 1,
        "scheduler_profile_id": WORLD1_SCHEDULER_PROFILE_ID,
    }:
        raise InvalidPersistentWorldLogicalTimeRequestError(
            "WORLD-1 wait must request exactly one step under the pinned profile"
        )


def prepare_persistent_world_logical_time(
    *,
    state: PersistentWorldLogicalTimeState,
    command: CommandEnvelope,
    expected_pre_state_digest: str,
) -> PersistentWorldLogicalTimePreparedTransition:
    if not isinstance(state, PersistentWorldLogicalTimeState):
        raise InvalidPersistentWorldLogicalTimeRequestError(
            "state must be PersistentWorldLogicalTimeState"
        )
    if not validate_command_envelope(command):
        raise InvalidPersistentWorldLogicalTimeRequestError(
            "invalid command envelope"
        )
    if state.scheduler_profile_id != WORLD1_SCHEDULER_PROFILE_ID:
        raise InvalidPersistentWorldLogicalTimeRequestError("legacy waits cannot advance qualified time")
    _validate_wait_command(command)

    fingerprint = fingerprint_persistent_world_logical_time_command(command)
    routing = route_command_envelope(
        request_ref=build_record_id("time_request", fingerprint[:24]),
        command_envelope=command,
    )
    if routing.classification.family != "time":
        raise InvalidPersistentWorldLogicalTimeRequestError(
            "wait command must route through time family"
        )

    actual_pre = digest_persistent_world_logical_time_state(state)
    if expected_pre_state_digest != actual_pre:
        raise PersistentWorldLogicalTimeStaleStateError(
            "expected logical-time pre-state digest is stale"
        )

    post_position = state.logical_position + 1
    post_state = PersistentWorldLogicalTimeState(
        scheduler_profile_id=state.scheduler_profile_id,
        logical_position=post_position,
        committed_transitions=state.committed_transitions,
    )
    post_digest = digest_persistent_world_logical_time_state(post_state)
    token = fingerprint[:24]

    preview = create_transaction_preview(
        preview_id=build_record_id("time_preview", token),
        command=command,
        status="preview_created",
        messages=("bounded WORLD-1 logical-time advancement prepared",),
        requires_confirmation=False,
        metadata={
            "package": "TERMINAL-PLAY-WORLD-1",
            "semantic_owner": "AFQR-04",
            "mutation_performed": False,
        },
    )
    state_delta = create_state_delta_envelope(
        delta_id=build_record_id("time_delta", token),
        source_command_id=command.command_id,
        source_preview_id=preview.preview_id,
        affected_record_ids=(WORLD1_LOGICAL_TIME_RECORD_ID,),
        change_type="record_update",
        payload={
            "scheduler_profile_id": state.scheduler_profile_id,
            "from_logical_position": state.logical_position,
            "to_logical_position": post_position,
        },
        metadata={
            "package": "TERMINAL-PLAY-WORLD-1",
            "semantic_owner": "AFQR-04",
            "qualified_transition_owner": "AFQR-01",
        },
    )

    return PersistentWorldLogicalTimePreparedTransition(
        command_id=command.command_id,
        command_fingerprint=fingerprint,
        scheduler_profile_id=state.scheduler_profile_id,
        pre_position=state.logical_position,
        post_position=post_position,
        pre_state_digest=actual_pre,
        post_state_digest=post_digest,
        routing_family=routing.classification.family,
        owner_route=routing.dispatch_shell.owner_route,
        preview=preview,
        state_delta=state_delta,
    )


def _commit_prepared_time(
    *,
    state: PersistentWorldLogicalTimeState,
    prepared: PersistentWorldLogicalTimePreparedTransition,
) -> PersistentWorldLogicalTimeExecutionResult:
    if not isinstance(state, PersistentWorldLogicalTimeState):
        raise InvalidPersistentWorldLogicalTimeRequestError(
            "state must be PersistentWorldLogicalTimeState"
        )
    if not isinstance(prepared, PersistentWorldLogicalTimePreparedTransition):
        raise InvalidPersistentWorldLogicalTimeRequestError(
            "prepared must be PersistentWorldLogicalTimePreparedTransition"
        )

    existing = find_committed_transition(
        state.committed_transitions, prepared.command_id
    )
    if existing is not None:
        if not command_fingerprint_matches(existing, prepared.command_fingerprint):
            raise PersistentWorldLogicalTimeRetryConflictError(
                "command ID already committed with different immutable meaning"
            )
        return PersistentWorldLogicalTimeExecutionResult(
            state=state,
            receipt=existing.receipt,
            preview=existing.preview,
            state_delta=existing.state_delta,
            technical_retry=True,
        )

    if digest_persistent_world_logical_time_state(state) != prepared.pre_state_digest:
        raise PersistentWorldLogicalTimeStaleStateError(
            "logical-time state changed after preparation"
        )
    if state.logical_position != prepared.pre_position:
        raise PersistentWorldLogicalTimeStaleStateError(
            "logical-time position changed after preparation"
        )

    receipt = PersistentWorldLogicalTimeCommitReceipt(
        receipt_id=build_record_id(
            "time_receipt", prepared.command_fingerprint[:24]
        ),
        command_id=prepared.command_id,
        command_fingerprint=prepared.command_fingerprint,
        scheduler_profile_id=prepared.scheduler_profile_id,
        pre_position=prepared.pre_position,
        post_position=prepared.post_position,
        pre_state_digest=prepared.pre_state_digest,
        post_state_digest=prepared.post_state_digest,
        preview_id=prepared.preview.preview_id,
        state_delta_id=prepared.state_delta.delta_id,
    )
    committed = PersistentWorldLogicalTimeCommittedTransition(
        command_id=prepared.command_id,
        command_fingerprint=prepared.command_fingerprint,
        preview=prepared.preview,
        state_delta=prepared.state_delta,
        receipt=receipt,
    )
    post_state = replace(state,
        logical_position=prepared.post_position,
        elapsed_si=prepared.elapsed_after if prepared.elapsed_after is not None else state.elapsed_si,
        temporal_chain=prepared.chain_after if prepared.chain_after is not None else state.temporal_chain,
        committed_transitions=tuple(
            sorted(
                (*state.committed_transitions, committed),
                key=lambda item: (item.command_id, item.command_fingerprint),
            )
        ),
    )
    if (
        digest_persistent_world_logical_time_state(post_state)
        != prepared.post_state_digest
    ):
        raise PersistentWorldLogicalTimeReplayError(
            "prepared logical-time post-state digest does not reproduce"
        )
    return PersistentWorldLogicalTimeExecutionResult(
        state=post_state,
        receipt=receipt,
        preview=prepared.preview,
        state_delta=prepared.state_delta,
        technical_retry=False,
    )


def commit_prepared_persistent_world_logical_time(
    *, state: PersistentWorldLogicalTimeState,
    prepared: PersistentWorldLogicalTimePreparedTransition,
) -> PersistentWorldLogicalTimeExecutionResult:
    if state.scheduler_profile_id != WORLD1_SCHEDULER_PROFILE_ID:
        raise InvalidPersistentWorldLogicalTimeRequestError("qualified time requires provider requalification")
    return _commit_prepared_time(state=state, prepared=prepared)


@dataclass(frozen=True, kw_only=True)
class QualifiedTemporalBoundary:
    """A consequential limit supplied by its semantic owner, in SI seconds."""
    kind: str
    remaining_si: tuple[int, int]
    owner_receipt_id: str


@dataclass(frozen=True, kw_only=True)
class QualifiedTemporalEvidence:
    """Backend provider output. The provider must inspect the current owner root.

    Providers must account for every concurrent process, reject unbound rates
    and due processes, and verify resolution of previous boundary obligations.
    This value is never accepted from a player command or checkpoint as proof.
    """
    campaign_id: str
    actor_id: str
    procedure_id: str
    provider_version: str
    pre_time_digest: str
    owner_state_digest: str
    source_receipt_id: str
    maximum_si: tuple[int, int]
    boundaries: tuple[QualifiedTemporalBoundary, ...] = ()
    zero_duration_allowed: bool = False
    resolved_boundaries: tuple[tuple[str, str], ...] = ()


class QualifiedTemporalProvider(Protocol):
    def qualify(self, *, state: PersistentWorldLogicalTimeState,
                command: CommandEnvelope) -> QualifiedTemporalEvidence:
        """Resolve actual owner evidence against the common prior world root."""
        ...


_BOUNDARY_KINDS = frozenset({
    "due_activity", "interruption", "consent_expiry", "source_exhaustion",
    "protected_threshold", "environment_change", "decision",
})


def _qualified_evidence_material(evidence: QualifiedTemporalEvidence) -> dict:
    if not isinstance(evidence, QualifiedTemporalEvidence):
        raise InvalidPersistentWorldLogicalTimeRequestError("invalid provider evidence")
    for value in (evidence.campaign_id, evidence.actor_id, evidence.procedure_id,
                  evidence.provider_version, evidence.pre_time_digest,
                  evidence.source_receipt_id):
        if not isinstance(value, str) or not value.strip():
            raise InvalidPersistentWorldLogicalTimeRequestError("incomplete provider evidence")
    if not all(is_valid_record_id(v) for v in
               (evidence.campaign_id, evidence.actor_id, evidence.source_receipt_id)):
        raise InvalidPersistentWorldLogicalTimeRequestError("invalid provider record identity")
    _require_digest(evidence.pre_time_digest, "provider pre-time digest")
    _require_digest(evidence.owner_state_digest, "provider owner-state digest")
    _si_fraction(evidence.maximum_si)
    if type(evidence.zero_duration_allowed) is not bool:
        raise InvalidPersistentWorldLogicalTimeRequestError("invalid zero-duration qualification")
    resolutions = []
    resolved_ids = set()
    if not isinstance(evidence.resolved_boundaries, tuple):
        raise InvalidPersistentWorldLogicalTimeRequestError("invalid boundary resolutions")
    for pair in evidence.resolved_boundaries:
        if (not isinstance(pair, tuple) or len(pair) != 2
            or any(not isinstance(v, str) or not v.strip() for v in pair)
            or not all(is_valid_record_id(v) for v in pair)
            or pair[0] in resolved_ids):
            raise InvalidPersistentWorldLogicalTimeRequestError("invalid boundary resolution")
        resolved_ids.add(pair[0])
        resolutions.append(list(pair))
    boundaries = []
    if not isinstance(evidence.boundaries, tuple):
        raise InvalidPersistentWorldLogicalTimeRequestError("boundaries must be a tuple")
    seen = set()
    for bound in evidence.boundaries:
        if (not isinstance(bound, QualifiedTemporalBoundary)
            or bound.kind not in _BOUNDARY_KINDS
            or not isinstance(bound.owner_receipt_id, str)
            or not bound.owner_receipt_id.strip()
            or not is_valid_record_id(bound.owner_receipt_id)
            or bound.owner_receipt_id in seen):
            raise InvalidPersistentWorldLogicalTimeRequestError("invalid or duplicate boundary")
        _si_fraction(bound.remaining_si)
        seen.add(bound.owner_receipt_id)
        boundaries.append({"kind": bound.kind, "remaining_si": list(bound.remaining_si),
                           "owner_receipt_id": bound.owner_receipt_id})
    return {"campaign_id": evidence.campaign_id, "actor_id": evidence.actor_id,
            "procedure_id": evidence.procedure_id, "provider_version": evidence.provider_version,
            "pre_time_digest": evidence.pre_time_digest, "owner_state_digest": evidence.owner_state_digest,
            "source_receipt_id": evidence.source_receipt_id,
            "maximum_si": list(evidence.maximum_si), "zero_duration_allowed": evidence.zero_duration_allowed,
            "resolved_boundaries": sorted(resolutions),
            "boundaries": sorted(boundaries, key=lambda b: (b["kind"], b["owner_receipt_id"]))}


def prepare_qualified_world1_time(
    *, state: PersistentWorldLogicalTimeState, command: CommandEnvelope,
    expected_pre_state_digest: str, provider: QualifiedTemporalProvider,
) -> PersistentWorldLogicalTimePreparedTransition:
    """Prepare one shared span ending at the earliest qualified boundary."""
    if (not isinstance(state, PersistentWorldLogicalTimeState)
        or state.scheduler_profile_id != QUALIFIED_WORLD1_PROFILE_ID
        or not validate_command_envelope(command)
        or command.command_type != "qualified_elapsed"
        or set(command.payload) != {"procedure_id", "requested_si"}):
        raise InvalidPersistentWorldLogicalTimeRequestError("invalid qualified time request")
    raw = command.payload["requested_si"]
    if not isinstance(raw, (tuple, list)):
        raise InvalidPersistentWorldLogicalTimeRequestError("invalid requested SI seconds")
    requested = _si_fraction(tuple(raw))
    if not isinstance(command.payload["procedure_id"], str) or not command.payload["procedure_id"].strip():
        raise InvalidPersistentWorldLogicalTimeRequestError("procedure identity required")
    digest = digest_persistent_world_logical_time_state(state)
    if digest != expected_pre_state_digest:
        raise PersistentWorldLogicalTimeStaleStateError("qualified pre-state is stale")
    evidence = provider.qualify(state=state, command=command)
    material = _qualified_evidence_material(evidence)
    if (evidence.campaign_id != state.campaign_id or evidence.actor_id != command.source_actor_id
        or evidence.procedure_id != command.payload["procedure_id"]
        or evidence.pre_time_digest != digest):
        raise InvalidPersistentWorldLogicalTimeRequestError("provider evidence binding mismatch")
    pending = set()
    if not state.committed_transitions and state.logical_position != 0:
        raise InvalidPersistentWorldLogicalTimeRequestError("qualified history has no origin")
    if state.committed_transitions:
        previous = max(state.committed_transitions, key=lambda t: t.receipt.post_position)
        if previous.receipt.post_position != state.logical_position:
            raise InvalidPersistentWorldLogicalTimeRequestError("qualified history has a causal gap")
        pending = {b["owner_receipt_id"] for b in previous.state_delta.payload["reached_boundaries"]}
    if {pair[0] for pair in evidence.resolved_boundaries} != pending:
        raise InvalidPersistentWorldLogicalTimeRequestError("previous boundary requires owner resolution")
    limits = [_si_fraction(evidence.maximum_si)]
    limits.extend(_si_fraction(b.remaining_si) for b in evidence.boundaries)
    elapsed = min(requested, *limits)
    # A zero limit means an unresolved consequence. It must be processed by
    # its owner before any further time advancement, including zero-time polls.
    if any(_si_fraction(b.remaining_si) == 0 for b in evidence.boundaries):
        raise InvalidPersistentWorldLogicalTimeRequestError("due boundary requires owner resolution")
    if elapsed == 0 and not (requested == 0 and evidence.zero_duration_allowed):
        raise InvalidPersistentWorldLogicalTimeRequestError("zero duration lacks control qualification")
    end = _si_pair(_si_fraction(state.elapsed_si) + elapsed)
    position = state.logical_position + 1
    fingerprint = fingerprint_persistent_world_logical_time_command(command)
    token = fingerprint[:24]
    reached = [b for b in material["boundaries"] if Fraction(*b["remaining_si"]) == elapsed]
    chain_material = {"previous": state.temporal_chain, "command_fingerprint": fingerprint,
                      "provider_evidence": material, "end_si": end, "reached": reached}
    chain = hashlib.sha256(json.dumps(chain_material, sort_keys=True, separators=(",", ":"),
                                     allow_nan=False).encode()).hexdigest()
    post = replace(state, logical_position=position, elapsed_si=end, temporal_chain=chain)
    preview = create_transaction_preview(
        preview_id=build_record_id("time_preview", token), command=command,
        messages=("qualified shared SI span prepared",),
        metadata={"package": "WORLD-1-qualified-si-v1", "semantic_owner": "AFQR-04",
                  "mutation_performed": False},
    )
    delta = create_state_delta_envelope(
        delta_id=build_record_id("time_delta", token), source_command_id=command.command_id,
        source_preview_id=preview.preview_id, affected_record_ids=(WORLD1_LOGICAL_TIME_RECORD_ID,),
        payload={"scheduler_profile_id": state.scheduler_profile_id,
                 "from_logical_position": state.logical_position, "to_logical_position": position,
                 "from_si": list(state.elapsed_si), "to_si": list(end),
                 "span_si": list(_si_pair(elapsed)), "reached_boundaries": reached,
                 "command": command.to_dict(), "provider_evidence": material},
        metadata={"package": "WORLD-1-qualified-si-v1", "semantic_owner": "AFQR-04",
                  "qualified_transition_owner": "AFQR-01"},
    )
    return PersistentWorldLogicalTimePreparedTransition(
        command_id=command.command_id, command_fingerprint=fingerprint,
        scheduler_profile_id=state.scheduler_profile_id,
        pre_position=state.logical_position, post_position=position,
        pre_state_digest=digest, post_state_digest=digest_persistent_world_logical_time_state(post),
        routing_family="time", owner_route="AFQR-04", preview=preview,
        state_delta=delta, elapsed_after=end, chain_after=chain,
    )


def commit_qualified_world1_time(
    *, state: PersistentWorldLogicalTimeState,
    prepared: PersistentWorldLogicalTimePreparedTransition,
    command: CommandEnvelope, provider: QualifiedTemporalProvider,
) -> PersistentWorldLogicalTimeExecutionResult:
    """Requalify before installing a temporal candidate in the composed root."""
    fingerprint = fingerprint_persistent_world_logical_time_command(command)
    existing = find_committed_transition(state.committed_transitions, command.command_id)
    if existing is not None:
        if not command_fingerprint_matches(existing, fingerprint):
            raise PersistentWorldLogicalTimeRetryConflictError("qualified command identity conflict")
        if state.scheduler_profile_id != QUALIFIED_WORLD1_PROFILE_ID:
            raise InvalidPersistentWorldLogicalTimeRequestError("wrong time profile")
        return PersistentWorldLogicalTimeExecutionResult(
            state=state, receipt=existing.receipt, preview=existing.preview,
            state_delta=existing.state_delta, technical_retry=True)
    rebuilt = prepare_qualified_world1_time(
        state=state, command=command, expected_pre_state_digest=prepared.pre_state_digest,
        provider=provider)
    if rebuilt != prepared:
        raise PersistentWorldLogicalTimeReplayError("qualified preparation changed")
    return _commit_prepared_time(state=state, prepared=rebuilt)


def execute_persistent_world_logical_time(
    *,
    state: PersistentWorldLogicalTimeState,
    command: CommandEnvelope,
    expected_pre_state_digest: str,
) -> PersistentWorldLogicalTimeExecutionResult:
    fingerprint = fingerprint_persistent_world_logical_time_command(command)
    existing = find_committed_transition(
        state.committed_transitions, command.command_id
    )
    if existing is not None:
        if not command_fingerprint_matches(existing, fingerprint):
            raise PersistentWorldLogicalTimeRetryConflictError(
                "command ID already committed with materially different content"
            )
        return PersistentWorldLogicalTimeExecutionResult(
            state=state,
            receipt=existing.receipt,
            preview=existing.preview,
            state_delta=existing.state_delta,
            technical_retry=True,
        )
    prepared = prepare_persistent_world_logical_time(
        state=state,
        command=command,
        expected_pre_state_digest=expected_pre_state_digest,
    )
    return commit_prepared_persistent_world_logical_time(
        state=state,
        prepared=prepared,
    )


def replay_persistent_world_logical_time(
    *,
    pre_state: PersistentWorldLogicalTimeState,
    committed: PersistentWorldLogicalTimeCommittedTransition,
    provider: QualifiedTemporalProvider | None = None,
) -> PersistentWorldLogicalTimeState:
    if pre_state.scheduler_profile_id == QUALIFIED_WORLD1_PROFILE_ID:
        if provider is None:
            raise PersistentWorldLogicalTimeReplayError("qualified replay requires owner provider")
        try:
            raw = committed.state_delta.payload["command"]
            command = create_command_envelope(**raw)
            prepared = prepare_qualified_world1_time(
                state=pre_state, command=command,
                expected_pre_state_digest=digest_persistent_world_logical_time_state(pre_state),
                provider=provider)
            result = commit_qualified_world1_time(
                state=pre_state, prepared=prepared, command=command, provider=provider)
            actual = next(t for t in result.state.committed_transitions
                          if t.command_id == command.command_id)
            if _canonical_transition(actual) != _canonical_transition(committed):
                raise PersistentWorldLogicalTimeReplayError("qualified transition does not reproduce")
            return result.state
        except (KeyError, TypeError, ValueError, StopIteration) as exc:
            raise PersistentWorldLogicalTimeReplayError("qualified replay failed") from exc
    if (
        digest_persistent_world_logical_time_state(pre_state)
        != committed.receipt.pre_state_digest
    ):
        raise PersistentWorldLogicalTimeReplayError(
            "replay pre-state digest mismatch"
        )
    if pre_state.logical_position != committed.receipt.pre_position:
        raise PersistentWorldLogicalTimeReplayError("replay pre-position mismatch")
    post = PersistentWorldLogicalTimeState(
        scheduler_profile_id=pre_state.scheduler_profile_id,
        logical_position=committed.receipt.post_position,
        committed_transitions=tuple(
            sorted(
                (*pre_state.committed_transitions, committed),
                key=lambda item: (item.command_id, item.command_fingerprint),
            )
        ),
    )
    if (
        digest_persistent_world_logical_time_state(post)
        != committed.receipt.post_state_digest
    ):
        raise PersistentWorldLogicalTimeReplayError(
            "replay post-state digest mismatch"
        )
    return post


def _canonical_transition(item: PersistentWorldLogicalTimeCommittedTransition) -> str:
    return json.dumps({
        "command_id": item.command_id, "command_fingerprint": item.command_fingerprint,
        "preview": item.preview.to_dict(), "state_delta": item.state_delta.to_dict(),
        "receipt": item.receipt.to_dict(),
    }, sort_keys=True, separators=(",", ":"), allow_nan=False)


def serialize_persistent_world_logical_time_state(
    state: PersistentWorldLogicalTimeState,
) -> dict[str, object]:
    if not isinstance(state, PersistentWorldLogicalTimeState):
        raise InvalidPersistentWorldLogicalTimeRequestError(
            "state must be PersistentWorldLogicalTimeState"
        )
    material = {
        "scheduler_profile_id": state.scheduler_profile_id,
        "logical_position": state.logical_position,
        "logical_time_digest": digest_persistent_world_logical_time_state(state),
        "committed_time_transitions": [
            {
                "command_id": item.command_id,
                "command_fingerprint": item.command_fingerprint,
                "preview": item.preview.to_dict(),
                "state_delta": item.state_delta.to_dict(),
                "receipt": item.receipt.to_dict(),
            }
            for item in state.committed_transitions
        ],
    }
    if state.scheduler_profile_id == QUALIFIED_WORLD1_PROFILE_ID:
        material.update(campaign_id=state.campaign_id, elapsed_si=list(state.elapsed_si), temporal_chain=state.temporal_chain)
    return material


def _require_digest(value: object, name: str) -> str:
    if (
        not isinstance(value, str)
        or len(value) != 64
        or any(char not in "0123456789abcdef" for char in value)
    ):
        raise InvalidPersistentWorldLogicalTimeRequestError(
            f"{name} must be a lowercase SHA-256 digest"
        )
    return value


def restore_persistent_world_logical_time_state(
    material: object, *, qualified_provider: QualifiedTemporalProvider | None = None,
    expected_campaign_id: str | None = None,
) -> PersistentWorldLogicalTimeState:
    if not isinstance(material, Mapping):
        raise InvalidPersistentWorldLogicalTimeRequestError(
            "logical-time checkpoint component must be a mapping"
        )
    if material.get("scheduler_profile_id") == QUALIFIED_WORLD1_PROFILE_ID:
        return _restore_qualified_time(material, qualified_provider, expected_campaign_id)
    if set(material) != {
        "scheduler_profile_id",
        "logical_position",
        "logical_time_digest",
        "committed_time_transitions",
    }:
        raise InvalidPersistentWorldLogicalTimeRequestError(
            "logical-time checkpoint component has unexpected field membership"
        )

    transitions_material = material["committed_time_transitions"]
    if not isinstance(transitions_material, list):
        raise InvalidPersistentWorldLogicalTimeRequestError(
            "committed_time_transitions must be a list"
        )

    transitions: list[PersistentWorldLogicalTimeCommittedTransition] = []
    for index, raw in enumerate(transitions_material):
        if not isinstance(raw, Mapping) or set(raw) != {
            "command_id",
            "command_fingerprint",
            "preview",
            "state_delta",
            "receipt",
        }:
            raise InvalidPersistentWorldLogicalTimeRequestError(
                f"committed_time_transitions[{index}] has invalid shape"
            )
        preview_raw = raw["preview"]
        delta_raw = raw["state_delta"]
        receipt_raw = raw["receipt"]
        if not all(
            isinstance(item, Mapping)
            for item in (preview_raw, delta_raw, receipt_raw)
        ):
            raise InvalidPersistentWorldLogicalTimeRequestError(
                "logical-time transition records must be mappings"
            )
        preview = TransactionPreview(
            preview_id=preview_raw["preview_id"],
            command_id=preview_raw["command_id"],
            status=preview_raw["status"],
            messages=tuple(preview_raw["messages"]),
            requires_confirmation=preview_raw["requires_confirmation"],
            metadata=dict(preview_raw["metadata"]),
        )
        delta = StateDeltaEnvelope(
            delta_id=delta_raw["delta_id"],
            source_command_id=delta_raw["source_command_id"],
            source_preview_id=delta_raw["source_preview_id"],
            affected_record_ids=tuple(delta_raw["affected_record_ids"]),
            change_type=delta_raw["change_type"],
            payload=dict(delta_raw["payload"]),
            metadata=dict(delta_raw["metadata"]),
        )
        receipt = PersistentWorldLogicalTimeCommitReceipt(
            receipt_id=receipt_raw["receipt_id"],
            command_id=receipt_raw["command_id"],
            command_fingerprint=_require_digest(
                receipt_raw["command_fingerprint"],
                "receipt.command_fingerprint",
            ),
            scheduler_profile_id=receipt_raw["scheduler_profile_id"],
            pre_position=receipt_raw["pre_position"],
            post_position=receipt_raw["post_position"],
            pre_state_digest=_require_digest(
                receipt_raw["pre_state_digest"], "receipt.pre_state_digest"
            ),
            post_state_digest=_require_digest(
                receipt_raw["post_state_digest"], "receipt.post_state_digest"
            ),
            preview_id=receipt_raw["preview_id"],
            state_delta_id=receipt_raw["state_delta_id"],
            status=receipt_raw["status"],
        )
        if (
            not validate_transaction_preview(preview)
            or not validate_state_delta_envelope(delta)
        ):
            raise InvalidPersistentWorldLogicalTimeRequestError(
                "logical-time preview/state-delta checkpoint material is invalid"
            )
        fingerprint = _require_digest(
            raw["command_fingerprint"], "command_fingerprint"
        )
        if (
            preview.command_id != raw["command_id"]
            or delta.source_command_id != raw["command_id"]
            or receipt.command_id != raw["command_id"]
            or receipt.command_fingerprint != fingerprint
        ):
            raise InvalidPersistentWorldLogicalTimeRequestError(
                "logical-time transition identity disagrees"
            )
        transitions.append(
            PersistentWorldLogicalTimeCommittedTransition(
                command_id=raw["command_id"],
                command_fingerprint=fingerprint,
                preview=preview,
                state_delta=delta,
                receipt=receipt,
            )
        )

    state = PersistentWorldLogicalTimeState(
        scheduler_profile_id=material["scheduler_profile_id"],
        logical_position=material["logical_position"],
        committed_transitions=tuple(transitions),
    )
    expected_digest = _require_digest(
        material["logical_time_digest"], "logical_time_digest"
    )
    if digest_persistent_world_logical_time_state(state) != expected_digest:
        raise InvalidPersistentWorldLogicalTimeRequestError(
            "logical-time checkpoint semantic digest mismatch"
        )
    return state


def _restore_qualified_time(material, provider, expected_campaign_id):
    if (set(material) != {"scheduler_profile_id", "logical_position", "logical_time_digest",
                           "committed_time_transitions", "campaign_id", "elapsed_si", "temporal_chain"}
        or provider is None or expected_campaign_id is None
        or material["campaign_id"] != expected_campaign_id):
        raise InvalidPersistentWorldLogicalTimeRequestError("qualified restore requires matching campaign and provider")
    raw = material["committed_time_transitions"]
    if not isinstance(raw, list):
        raise InvalidPersistentWorldLogicalTimeRequestError("invalid qualified transition list")
    state = create_qualified_world1_time(campaign_id=expected_campaign_id)
    # Each stored transition must be reproduced from the origin, in causal order.
    try:
        ordered = sorted(raw, key=lambda item: item["receipt"]["pre_position"])
        for item in ordered:
            command = create_command_envelope(**item["state_delta"]["payload"]["command"])
            prepared = prepare_qualified_world1_time(
                state=state, command=command,
                expected_pre_state_digest=digest_persistent_world_logical_time_state(state),
                provider=provider)
            result = commit_qualified_world1_time(
                state=state, prepared=prepared, command=command, provider=provider)
            if result.technical_retry:
                raise InvalidPersistentWorldLogicalTimeRequestError("duplicate qualified transition")
            state = result.state
        actual = serialize_persistent_world_logical_time_state(state)
        if json.dumps(actual, sort_keys=True, allow_nan=False) != json.dumps(material, sort_keys=True, allow_nan=False):
            raise InvalidPersistentWorldLogicalTimeRequestError("qualified history does not reproduce")
    except (KeyError, TypeError, ValueError, AttributeError) as exc:
        raise InvalidPersistentWorldLogicalTimeRequestError("invalid qualified history") from exc
    return state
