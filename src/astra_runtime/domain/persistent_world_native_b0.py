"""DEC638 bounded B0 stock settlement. Source constitution remains external.

The authority adapter must resolve real source/actor and attempt owner receipts.
No fixture, command, or numerical default can create stock without admission.
All transitions are immutable candidates for the WORLD-1 grouped owner.
"""
from __future__ import annotations

from dataclasses import dataclass, replace
from fractions import Fraction
import hashlib
import json
from typing import Protocol

from astra_runtime.kernel.record_identity import build_record_id, is_valid_record_id

B0_PROFILE = "native-b0-settlement-v1"


class NativeB0Error(ValueError):
    pass


class NativeB0Conflict(NativeB0Error):
    pass


def _id(value):
    if not is_valid_record_id(value):
        raise NativeB0Error("valid owner record identity required")
    return value


def _quantity(value):
    if (not isinstance(value, tuple) or len(value) != 2
        or any(type(x) is not int for x in value) or value[0] < 0 or value[1] <= 0):
        raise NativeB0Error("B0 quantity must be a nonnegative rational pair")
    q = Fraction(*value)
    if (q.numerator, q.denominator) != value:
        raise NativeB0Error("B0 quantity must be reduced")
    return q


def _pair(q):
    return q.numerator, q.denominator


def _hash(material):
    return hashlib.sha256(json.dumps(material, sort_keys=True, separators=(",", ":"),
                                     allow_nan=False).encode()).hexdigest()


@dataclass(frozen=True)
class B0SourceBinding:
    campaign_id: str
    actor_id: str
    source_id: str
    constitution_id: str
    constitution_version: str

    def material(self):
        for value in (self.campaign_id, self.actor_id, self.source_id, self.constitution_id):
            _id(value)
        if not isinstance(self.constitution_version, str) or not self.constitution_version.strip():
            raise NativeB0Error("constitution version required")
        return dict(vars(self))


@dataclass(frozen=True)
class B0Admission:
    binding: B0SourceBinding
    receipt_id: str
    capacity: tuple[int, int]
    reserve: tuple[int, int]

    def material(self):
        if _quantity(self.reserve) > _quantity(self.capacity):
            raise NativeB0Error("reserve exceeds source capacity")
        return {"binding": self.binding.material(), "receipt_id": _id(self.receipt_id),
                "capacity": self.capacity, "reserve": self.reserve}


@dataclass(frozen=True)
class B0Request:
    command_id: str
    binding: B0SourceBinding
    attempt_id: str
    obligation_id: str
    stage_id: str
    boundary_receipt_id: str
    operation: str
    amount: tuple[int, int]
    hold_id: str | None = None

    def material(self):
        for value in (self.command_id, self.attempt_id, self.obligation_id,
                      self.stage_id, self.boundary_receipt_id):
            _id(value)
        if self.hold_id is not None:
            _id(self.hold_id)
        _quantity(self.amount)
        return {"command_id": self.command_id, "binding": self.binding.material(),
                "attempt_id": self.attempt_id, "obligation_id": self.obligation_id,
                "stage_id": self.stage_id, "boundary_receipt_id": self.boundary_receipt_id,
                "operation": self.operation, "amount": self.amount, "hold_id": self.hold_id}


@dataclass(frozen=True)
class B0Hold:
    hold_id: str
    attempt_id: str
    obligation_id: str
    stage_id: str
    amount: tuple[int, int]

    def material(self):
        return dict(vars(self))


@dataclass(frozen=True)
class B0Receipt:
    receipt_id: str
    command_id: str
    request_digest: str
    authority_receipt_id: str
    pre_digest: str
    post_digest: str
    prior_reserve: tuple[int, int]
    new_reserve: tuple[int, int]
    prior_available: tuple[int, int]
    new_available: tuple[int, int]

    def material(self):
        return dict(vars(self))


@dataclass(frozen=True)
class B0Transition:
    request: B0Request
    receipt: B0Receipt

    def material(self):
        return {"request": self.request.material(), "receipt": self.receipt.material()}


@dataclass(frozen=True)
class NativeB0State:
    admission: B0Admission
    reserve: tuple[int, int]
    holds: tuple[B0Hold, ...] = ()
    transitions: tuple[B0Transition, ...] = ()

    @property
    def available(self):
        return _pair(_quantity(self.reserve) - sum((_quantity(h.amount) for h in self.holds), Fraction()))

    def digest(self, *, next_evidence=None):
        history = [{"request": t.request.material(),
                    "authority_receipt_id": t.receipt.authority_receipt_id}
                   for t in self.transitions]
        if next_evidence is not None:
            history.append(next_evidence)
        return _hash({"profile": B0_PROFILE, "admission": self.admission.material(),
                      "reserve": self.reserve, "holds": [h.material() for h in self.holds],
                      "history": history})


class B0SourceAuthority(Protocol):
    """Trusted backend bridge to actual source and attempt owners.

    Admission must prove compatible constitution, actual stock and source
    qualification. Authorization must requalify payer, amount, purpose,
    attempt/stage and boundary against the common prior owner root. Historical
    calls during replay must resolve the original committed evidence.
    """
    def verify_admission(self, binding: B0SourceBinding, receipt_id: str) -> B0Admission: ...

    def authorize(self, state: NativeB0State, request: B0Request) -> str: ...


def admit_native_b0(*, binding, receipt_id, authority):
    binding.material()
    _id(receipt_id)
    admission = authority.verify_admission(binding, receipt_id)
    if not isinstance(admission, B0Admission) or admission.binding != binding or admission.receipt_id != receipt_id:
        raise NativeB0Error("source admission binding mismatch")
    admission.material()
    return NativeB0State(admission=admission, reserve=admission.reserve)


def commit_native_b0(*, state, request, expected_digest, authority):
    """Return an immutable candidate and receipt. No writes occur on refusal."""
    if not isinstance(state, NativeB0State) or not isinstance(request, B0Request):
        raise NativeB0Error("invalid B0 state or request")
    material = request.material()
    fingerprint = _hash(material)
    if request.binding != state.admission.binding:
        raise NativeB0Error("payer or source constitution mismatch")
    for item in state.transitions:
        if item.request.command_id == request.command_id:
            if item.receipt.request_digest != fingerprint:
                raise NativeB0Conflict("command identity already has different meaning")
            return state, item.receipt, True
    pre = state.digest()
    if pre != expected_digest:
        raise NativeB0Conflict("stale B0 stock")
    # A new command, attempt or time boundary does not create a new debt.
    # The history is already scoped to this source. Exact retries returned above.
    stage = (request.obligation_id, request.stage_id)
    if request.operation in ("reserve", "settle") and any(
        t.request.operation == "settle"
        and (t.request.obligation_id, t.request.stage_id) == stage
        for t in state.transitions
    ):
        raise NativeB0Conflict("obligation stage already settled")
    amount = _quantity(request.amount)
    reserve = _quantity(state.reserve)
    available = _quantity(state.available)
    holds = {h.hold_id: h for h in state.holds}
    stage_held = any((h.obligation_id, h.stage_id) == stage for h in state.holds)
    if request.operation == "reserve":
        if (stage_held or not request.hold_id or amount <= 0 or amount > available
                or any(t.request.hold_id == request.hold_id for t in state.transitions)):
            raise NativeB0Error("reservation unavailable or identity reused")
        holds[request.hold_id] = B0Hold(request.hold_id, request.attempt_id,
                                        request.obligation_id, request.stage_id, request.amount)
    elif request.operation in ("settle", "cancel"):
        if request.hold_id:
            hold = holds.get(request.hold_id)
            if hold is None or (hold.attempt_id, hold.obligation_id, hold.stage_id) != (
                request.attempt_id, request.obligation_id, request.stage_id):
                raise NativeB0Error("reservation obligation mismatch")
            if request.operation == "cancel":
                if amount != 0:
                    raise NativeB0Error("cancellation cannot spend or refund")
            elif amount != _quantity(hold.amount):
                raise NativeB0Error("settlement must match the reserved amount")
            del holds[request.hold_id]
        elif request.operation == "cancel":
            raise NativeB0Error("cancellation requires a reservation")
        elif stage_held:
            raise NativeB0Error("settlement must use the existing reservation")
        elif amount > available:
            raise NativeB0Error("insufficient unreserved B0")
        if request.operation == "settle":
            if amount <= 0:
                raise NativeB0Error("settlement must be positive")
            reserve -= amount
    else:
        raise NativeB0Error("unsupported B0 operation")
    authority_receipt = _id(authority.authorize(state, request))
    if any(t.receipt.authority_receipt_id == authority_receipt for t in state.transitions):
        raise NativeB0Error("owner authorization receipt already used")
    candidate = replace(state, reserve=_pair(reserve), holds=tuple(holds[k] for k in sorted(holds)))
    # The chain binds request and owner evidence without a circular receipt hash.
    post = candidate.digest(next_evidence={"request": material,
                                            "authority_receipt_id": authority_receipt})
    receipt = B0Receipt(build_record_id("b0_receipt", fingerprint[:24]), request.command_id,
        fingerprint, authority_receipt, pre, post, state.reserve, candidate.reserve,
        state.available, candidate.available)
    return replace(candidate, transitions=(*state.transitions, B0Transition(request, receipt))), receipt, False


def serialize_native_b0(state):
    return {"profile": B0_PROFILE, "admission": state.admission.material(),
            "reserve": state.reserve, "holds": [h.material() for h in state.holds],
            "transitions": [t.material() for t in state.transitions], "digest": state.digest()}


def _json_equal(a, b):
    return json.dumps(a, sort_keys=True, allow_nan=False) == json.dumps(b, sort_keys=True, allow_nan=False)


def restore_native_b0(material, *, expected_binding, authority):
    """Reexecute every owner transition; a recomputed checksum is insufficient."""
    try:
        if material["profile"] != B0_PROFILE or not _json_equal(
            material["admission"]["binding"], expected_binding.material()):
            raise NativeB0Error("incompatible B0 checkpoint")
        state = admit_native_b0(binding=expected_binding,
            receipt_id=material["admission"]["receipt_id"], authority=authority)
        if not _json_equal(state.admission.material(), material["admission"]):
            raise NativeB0Error("admission evidence changed")
        if not isinstance(material["transitions"], list):
            raise NativeB0Error("invalid transition history")
        for item in material["transitions"]:
            raw = dict(item["request"])
            raw["binding"] = B0SourceBinding(**raw["binding"])
            raw["amount"] = tuple(raw["amount"])
            request = B0Request(**raw)
            state, receipt, retry = commit_native_b0(state=state, request=request,
                expected_digest=state.digest(), authority=authority)
            if retry or not _json_equal(receipt.material(), item["receipt"]):
                raise NativeB0Error("B0 receipt does not reproduce")
        if not _json_equal(serialize_native_b0(state), material):
            raise NativeB0Error("B0 checkpoint state does not reproduce")
        return state
    except (KeyError, TypeError, AttributeError, ValueError) as exc:
        raise NativeB0Error("invalid B0 checkpoint") from exc
