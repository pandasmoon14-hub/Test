"""DEC636 scoped conditioning commitment over the B0 and AFQR04 owners.

The bridge resolves actual eligibility, activity and feedback. It has no
default implementation. A start returns payment and viable session together.
"""
from dataclasses import dataclass, replace
from fractions import Fraction
import json
from typing import Protocol

from astra_runtime.domain.native_shared_sense_acquisition import (
    METHOD, SESSION_SECONDS, OwnerReader, PaymentView, SessionView,
    conditioning_progress,
)
from astra_runtime.domain.persistent_world_logical_time import QUALIFIED_WORLD1_PROFILE_ID
from astra_runtime.domain.persistent_world_native_b0 import (
    B0Request, NativeB0State, _hash, _id, commit_native_b0,
    restore_native_b0, serialize_native_b0,
)


class NativeConditioningError(ValueError):
    pass


@dataclass(frozen=True)
class ConditioningEvent:
    command_id: str
    kind: str
    session_id: str
    attempt_id: str
    boundary_receipt_id: str
    work_id: str | None = None

    def material(self):
        for value in (self.command_id, self.session_id, self.attempt_id, self.boundary_receipt_id):
            _id(value)
        if self.work_id is not None:
            _id(self.work_id)
        if self.kind not in ("start", "work", "pause", "resume"):
            raise NativeConditioningError("unknown conditioning event")
        if (self.kind == "work") != (self.work_id is not None):
            raise NativeConditioningError("work evidence belongs only to work events")
        return dict(vars(self))


@dataclass(frozen=True)
class ConditioningSession:
    session_id: str
    attempt_id: str
    group_id: str
    payment_id: str
    status: str
    work_floor_si: tuple[int, int]
    work: tuple[str, ...] = ()

    def material(self):
        return dict(vars(self))


@dataclass(frozen=True)
class ConditioningReceipt:
    command_id: str
    authority_receipt_id: str
    payment_id: str | None
    pre_digest: str
    post_digest: str

    def material(self):
        return dict(vars(self))


@dataclass(frozen=True)
class ConditioningTransition:
    event: ConditioningEvent
    receipt: ConditioningReceipt

    def material(self):
        return {"event": self.event.material(), "receipt": self.receipt.material()}


@dataclass(frozen=True)
class NativeConditioningState:
    stock: NativeB0State
    sessions: tuple[ConditioningSession, ...] = ()
    transitions: tuple[ConditioningTransition, ...] = ()

    def digest(self, next_evidence=None):
        history = [{"event": t.event.material(), "authority": t.receipt.authority_receipt_id}
                   for t in self.transitions]
        if next_evidence:
            history.append(next_evidence)
        return _hash({"stock": self.stock.digest(), "sessions": [s.material() for s in self.sessions],
                      "history": history})


class ConditioningAuthority(Protocol):
    """Resolve actual actor eligibility, work and feedback from the common root.

    Historical calls must resolve the original owner records during replay.
    The reader provides AFQR19/20/10 projections, never caller assertions.
    """
    def authorize_event(self, state: NativeConditioningState, event: ConditioningEvent, clock) -> str: ...

    def reader(self, clock) -> OwnerReader: ...


class _SessionReader:
    def __init__(self, state, external):
        self.state, self.external = state, external

    def session(self, identity):
        binding = self.state.stock.admission.binding
        for s in self.state.sessions:
            if s.session_id == identity:
                return SessionView(binding.campaign_id, binding.actor_id, METHOD, s.session_id,
                    binding.source_id, s.attempt_id, s.group_id, s.payment_id, s.work)
        return None

    def payment(self, identity):
        binding = self.state.stock.admission.binding
        for s in self.state.sessions:
            if s.payment_id == identity:
                return PaymentView(identity, binding.campaign_id, binding.actor_id, binding.source_id,
                                   "B0", 2, "conditioning", s.session_id, s.attempt_id, s.group_id)
        return None

    def __getattr__(self, name):
        return getattr(self.external, name)


def _time_boundary(clock, receipt_id, campaign):
    if clock.scheduler_profile_id != QUALIFIED_WORLD1_PROFILE_ID or clock.campaign_id != campaign:
        raise NativeConditioningError("qualified campaign clock required")
    matches = [t for t in clock.committed_transitions if t.receipt.receipt_id == receipt_id]
    if len(matches) != 1:
        raise NativeConditioningError("missing committed time boundary")
    return matches[0]


def commit_conditioning(*, state, event, expected_digest, clock, stock_authority, authority):
    return _commit_conditioning(state=state, event=event, expected_digest=expected_digest,
        clock=clock, stock_authority=stock_authority, authority=authority, replaying=False)


def _commit_conditioning(*, state, event, expected_digest, clock, stock_authority, authority, replaying):
    """Stage B0 and session changes together. The caller installs the whole root."""
    if not isinstance(state, NativeConditioningState) or not isinstance(event, ConditioningEvent):
        raise NativeConditioningError("invalid conditioning state or event")
    material = event.material()
    for t in state.transitions:
        if t.event.command_id == event.command_id:
            if t.event != event:
                raise NativeConditioningError("conflicting conditioning retry")
            return state, t.receipt, True
    if state.digest() != expected_digest:
        raise NativeConditioningError("stale conditioning state")
    binding = state.stock.admission.binding
    boundary = _time_boundary(clock, event.boundary_receipt_id, binding.campaign_id)
    if not replaying and boundary.receipt.post_position != clock.logical_position:
        raise NativeConditioningError("conditioning event requires the current boundary")
    if state.transitions:
        prior = _time_boundary(clock, state.transitions[-1].event.boundary_receipt_id, binding.campaign_id)
        if boundary.receipt.post_position < prior.receipt.post_position:
            raise NativeConditioningError("conditioning chronology reversed")
    sessions = {s.session_id: s for s in state.sessions}
    session = sessions.get(event.session_id)
    evidence = _id(authority.authorize_event(state, event, clock))
    if any(t.receipt.authority_receipt_id == evidence for t in state.transitions):
        raise NativeConditioningError("duplicate conditioning evidence")
    stock = state.stock
    payment = None
    if event.kind == "start":
        if session or any(s.attempt_id == event.attempt_id for s in sessions.values()):
            raise NativeConditioningError("session or attempt already used")
        if any(s.status in ("active", "paused") for s in sessions.values()):
            raise NativeConditioningError("learner already has a viable session")
        req = B0Request(event.command_id, binding, event.attempt_id, event.session_id,
                        "astra:stage:conditioning-initiation", event.boundary_receipt_id,
                        "settle", (2, 1))
        stock, paid, retry = commit_native_b0(state=stock, request=req,
            expected_digest=stock.digest(), authority=stock_authority)
        if retry:
            raise NativeConditioningError("payment already committed outside this group")
        payment = paid.receipt_id
        sessions[event.session_id] = ConditioningSession(event.session_id, event.attempt_id,
            event.command_id, payment, "active", tuple(boundary.state_delta.payload["to_si"]))
    else:
        if session is None or session.attempt_id != event.attempt_id:
            raise NativeConditioningError("unknown or foreign viable session")
        if event.kind == "pause":
            if session.status != "active":
                raise NativeConditioningError("session cannot pause")
            session = replace(session, status="paused")
        elif event.kind == "resume":
            if session.status != "paused":
                raise NativeConditioningError("session cannot resume")
            session = replace(session, status="active",
                              work_floor_si=tuple(boundary.state_delta.payload["to_si"]))
        elif event.kind == "work":
            if session.status != "active" or any(event.work_id in s.work for s in sessions.values()):
                raise NativeConditioningError("work unavailable or already credited")
            reader = authority.reader(clock)
            work = reader.work(event.work_id)
            if work is None or work.receipt != event.work_id:
                raise NativeConditioningError("missing actual work")
            # The owner proves work/feedback; the clock supplies the actual interval.
            payload = boundary.state_delta.payload
            if payload["provider_evidence"]["procedure_id"] != "dec599-conditioning-v1":
                raise NativeConditioningError("time procedure does not qualify conditioning")
            if payload["provider_evidence"]["actor_id"] != binding.actor_id:
                raise NativeConditioningError("work requires the learner's qualified interval")
            if any(b["kind"] != "due_activity" or b["owner_receipt_id"] != session.session_id
                   for b in payload["reached_boundaries"]):
                raise NativeConditioningError("unbound consequential conditioning boundary")
            start, end = Fraction(*payload["from_si"]), Fraction(*payload["to_si"])
            if not (Fraction(*session.work_floor_si) <= start == work.start < work.end == end):
                raise NativeConditioningError("work must cover the full qualified time span")
            for other in sessions.values():
                for wid in other.work:
                    prior_work = reader.work(wid)
                    if prior_work is None or not (work.end <= prior_work.start or prior_work.end <= work.start):
                        raise NativeConditioningError("learner work overlaps or prior evidence is missing")
            session = replace(session, work=(*session.work, event.work_id),
                              work_floor_si=(work.end.numerator, work.end.denominator))
        sessions[event.session_id] = session
    candidate = replace(state, stock=stock, sessions=tuple(sessions[k] for k in sorted(sessions)))
    if event.kind == "work":
        reader = _SessionReader(candidate, authority.reader(clock))
        progress = conditioning_progress(reader, event.session_id)
        if progress == SESSION_SECONDS:
            sessions[event.session_id] = replace(session, status="complete")
            candidate = replace(candidate, sessions=tuple(sessions[k] for k in sorted(sessions)))
    post = candidate.digest({"event": material, "authority": evidence})
    receipt = ConditioningReceipt(event.command_id, evidence, payment, state.digest(), post)
    return replace(candidate, transitions=(*state.transitions, ConditioningTransition(event, receipt))), receipt, False


def conditioning_reader(state, clock, authority):
    return _SessionReader(state, authority.reader(clock))


def validate_conditioning_timeline(groups, clock):
    """Check the join at a durable boundary, never on the time-only staging root.

    Replaying just the submitted events cannot detect a missing final work
    event. During an active session every positive WORLD-1 span must have
    exactly the work required by the single-learner advancement procedure.
    Pauses and zero-duration decisions do not consume a work interval.
    """
    by_boundary = {}
    completions = set()
    for group in groups:
        for session in group.sessions:
            if session.status == "complete":
                if not session.work:
                    raise NativeConditioningError("completion requires work")
                completions.add((session.session_id, session.work[-1]))
        for transition in group.transitions:
            event = transition.event
            by_boundary.setdefault(event.boundary_receipt_id, []).append(event)

    active = set()
    # The clock indexes by identity. Causal order is the logical ordinal,
    # including when several ordered decisions share the same elapsed time.
    for step in sorted(clock.committed_transitions, key=lambda t: t.receipt.post_position):
        events = by_boundary.pop(step.receipt.receipt_id, ())
        work = [e.session_id for e in events if e.kind == "work"]
        # The same boundary envelope admitted by advance_world1_conditioning
        # must survive save/replay. Inert spans cannot carry an unrelated
        # owner consequence merely because a native source has been admitted.
        if any(b["kind"] != "due_activity" or b["owner_receipt_id"] not in work
               for b in step.state_delta.payload["reached_boundaries"]):
            raise NativeConditioningError("unsupported unjoined conditioning boundary")
        if step.state_delta.payload["span_si"][0] and active:
            if len(work) != 1 or active != set(work):
                raise NativeConditioningError("missing or conflicting grouped conditioning work")
        elif work:
            raise NativeConditioningError("conditioning work without an active interval")
        for event in events:
            if event.kind in ("start", "resume"):
                active.add(event.session_id)
            elif event.kind == "pause" or (event.session_id, event.work_id) in completions:
                active.discard(event.session_id)
    if by_boundary:
        raise NativeConditioningError("conditioning events without a clock boundary")


def serialize_native_conditioning(state):
    return {"profile": "dec636-conditioning-v1", "stock": serialize_native_b0(state.stock),
            "sessions": [s.material() for s in state.sessions],
            "transitions": [t.material() for t in state.transitions], "digest": state.digest()}


def restore_native_conditioning(material, *, binding, clock, stock_authority, authority):
    try:
        if material["profile"] != "dec636-conditioning-v1":
            raise NativeConditioningError("incompatible conditioning profile")
        stock_material = material["stock"]
        # Admit the actual source again. The full stock is reproduced by group starts.
        from astra_runtime.domain.persistent_world_native_b0 import admit_native_b0
        stock = admit_native_b0(binding=binding, receipt_id=stock_material["admission"]["receipt_id"],
                                authority=stock_authority)
        state = NativeConditioningState(stock)
        for item in material["transitions"]:
            event = ConditioningEvent(**item["event"])
            state, receipt, retry = _commit_conditioning(state=state, event=event,
                expected_digest=state.digest(), clock=clock, stock_authority=stock_authority,
                authority=authority, replaying=True)
            if retry or json.dumps(receipt.material(), sort_keys=True) != json.dumps(item["receipt"], sort_keys=True):
                raise NativeConditioningError("conditioning receipt does not reproduce")
        if json.dumps(serialize_native_conditioning(state), sort_keys=True) != json.dumps(material, sort_keys=True):
            raise NativeConditioningError("conditioning checkpoint does not reproduce")
        return state
    except (KeyError, TypeError, ValueError, AttributeError) as exc:
        raise NativeConditioningError("invalid conditioning checkpoint") from exc
