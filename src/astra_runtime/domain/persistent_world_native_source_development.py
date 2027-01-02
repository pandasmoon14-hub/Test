"""DEC593 F1 intrinsic B0 development over AFQR16 and existing owner bridges.

This procedure stages organization, never writes a resource balance or advances
time. WORLD-1 must install its material/slot/stock claims in the same transaction.
Only the selected intrinsic reference is supported here.
"""
from dataclasses import dataclass, replace
from fractions import Fraction
from typing import Protocol

from astra_runtime.domain.persistent_world_native_b0 import (
    B0Admission, B0Request, B0SourceBinding, NativeB0State, _hash, _id,
    commit_native_b0,
)
from astra_runtime.domain.persistent_world_native_conditioning import _time_boundary
from astra_runtime.kernel.record_identity import build_record_id

PROFILE = "DEC593-F1-intrinsic-B0-v1"
STAGES = (12 * 3600, 24 * 3600, 12 * 3600)


class SourceDevelopmentError(ValueError):
    pass


def _q(pair):
    if (type(pair) is not tuple or len(pair) != 2 or
            any(type(x) is not int for x in pair) or pair[0] < 0 or pair[1] <= 0):
        raise SourceDevelopmentError("nonnegative exact quantity required")
    q = Fraction(*pair)
    if (q.numerator, q.denominator) != pair:
        raise SourceDevelopmentError("reduced quantity required")
    return q


def _pair(q):
    return q.numerator, q.denominator


@dataclass(frozen=True)
class SourceSite:
    binding: B0SourceBinding
    region: str
    path: str
    constitution_receipt: str
    viable: bool
    formative: bool
    connected: bool
    supported: bool
    retained_pools: tuple[str, ...]


@dataclass(frozen=True)
class ResponseExamination:
    receipt: str
    site: SourceSite
    boundary: str
    response_present: bool


@dataclass(frozen=True)
class DevelopmentWork:
    receipt: str
    site: SourceSite
    examination: str
    boundary: str
    material_receipt: str
    material_g: tuple[int, int]
    slot_receipt: str | None
    available_material_g: tuple[int, int]
    material_availability_receipt: str


@dataclass(frozen=True)
class RetentionDamage:
    receipt: str
    binding: B0SourceBinding
    boundary: str
    organizer_survives: bool
    region_survives: bool
    repairable_structure: str


@dataclass(frozen=True)
class RepairWork:
    receipt: str
    damage: str
    boundary: str
    material_receipt: str
    material_g: tuple[int, int]
    completion_receipt: str | None


@dataclass(frozen=True)
class SourceAccess:
    receipt: str
    binding: B0SourceBinding
    boundary: str
    release_receipt: str
    path: str
    output_supported: bool


@dataclass(frozen=True)
class SourceProduction:
    receipt: str
    binding: B0SourceBinding
    boundary: str
    amount: tuple[int, int]
    stock_owner_receipt: str
    mode: str


@dataclass(frozen=True)
class ReleaseRound:
    """Actual method-qualified duration from the shared time owner."""
    receipt: str
    binding: B0SourceBinding
    payment: str
    start_boundary: str
    end_boundary: str
    rounds: int


@dataclass(frozen=True)
class ReleaseEvidence:
    receipt: str
    binding: B0SourceBinding
    payment: str
    boundary: str
    matched_receiver: str
    start_observed: bool
    stop_observed: bool
    result_supported: bool
    start_boundary: str
    round_receipt: str


class SourceDevelopmentAuthority(Protocol):
    """Resolve AFQR16/19/20, AFQR04 and actual material/stock owners.

    Preparation must bind each claim to the prior root and exact request.
    Historical resolution must reproduce the original evidence, not today's body.
    No implementation may infer anatomy or material from an actor's name.
    """
    def examination(self, receipt: str) -> ResponseExamination: ...
    def prepare_work(self, state, work_id, boundary, grams, completes_precursor) -> DevelopmentWork: ...
    def damage(self, receipt: str) -> RetentionDamage: ...
    def prepare_repair(self, state, work_id, boundary, grams, complete) -> RepairWork: ...
    def prepare_activation(self, state) -> B0Admission: ...
    def prepare_production(self, state, boundary, amount, mode) -> SourceProduction: ...
    def qualify_access(self, state, stock, boundary) -> SourceAccess: ...
    def qualify_release_start(self, state, request, correction, clock) -> str: ...
    def release_evidence(self, receipt: str) -> ReleaseEvidence: ...
    def release_round(self, receipt: str) -> ReleaseRound: ...


@dataclass(frozen=True)
class SourceStep:
    command: str
    kind: str
    args: tuple[str, ...]
    receipt: str
    evidence: str
    boundary: str
    proof_digest: str
    claims: tuple[str, ...] = ()


@dataclass(frozen=True)
class SourceDevelopment:
    binding: B0SourceBinding
    region: str
    path: str
    seconds: tuple[int, int] = (0, 1)
    examination: str | None = None
    activation: B0Admission | None = None
    production_seconds: tuple[int, int] = (0, 1)
    production_receipts: tuple[str, ...] = ()
    damage: str | None = None
    repair_seconds: tuple[int, int] = (0, 1)
    release_payment: str | None = None
    release_status: str = "unqualified"
    steps: tuple[SourceStep, ...] = ()

    @property
    def retained(self):
        return _q(self.seconds) >= STAGES[0]

    @property
    def integrated(self):
        return _q(self.seconds) == sum(STAGES)

    def digest(self):
        from dataclasses import asdict
        return _hash({"profile": PROFILE, **asdict(self)})


def _site(state, site):
    if (not isinstance(site, SourceSite) or site.binding != state.binding or
            (site.region, site.path) != (state.region, state.path)):
        raise SourceDevelopmentError("foreign formative site")
    _id(site.constitution_receipt)
    if any(type(x) is not bool for x in (site.viable, site.formative, site.connected, site.supported)):
        raise SourceDevelopmentError("invalid body qualification")
    if not all((site.viable, site.formative, site.connected, site.supported)):
        raise SourceDevelopmentError("formative region, path or support unavailable")
    pools = site.retained_pools
    if type(pools) is not tuple or len(set(pools)) != len(pools) or len(pools) > 3:
        raise SourceDevelopmentError("invalid retained pool inventory")
    for p in pools:
        _id(p)
    if (state.binding.source_id in pools) != state.retained:
        raise SourceDevelopmentError("retained source inventory disagrees")


def _boundary(state, clock, boundary, *, current=True):
    t = _time_boundary(clock, boundary, state.binding.campaign_id)
    if current and t.receipt.post_position != clock.logical_position:
        raise SourceDevelopmentError("current qualified boundary required")
    return t


def _ordered(state, clock, boundary, *, interval=False):
    t = _boundary(state, clock, boundary)
    if interval and t.state_delta.payload["provider_evidence"]["actor_id"] != state.binding.actor_id:
        raise SourceDevelopmentError("source work requires the bound actor's qualified time")
    if state.steps:
        prior = _boundary(state, clock, state.steps[-1].boundary, current=False)
        earliest = t.receipt.pre_position if interval else t.receipt.post_position
        if earliest < prior.receipt.post_position:
            raise SourceDevelopmentError("source chronology or overlapping interval")
    return t


def _step(state, command, kind, args, evidence, boundary, proof, claims=()):
    from dataclasses import asdict, is_dataclass
    _id(command)
    _id(evidence)
    if any(s.command == command or s.evidence == evidence for s in state.steps):
        raise SourceDevelopmentError("command or evidence already used")
    identities = (evidence, *claims)
    for identity in identities:
        _id(identity)
    used = {identity for s in state.steps for identity in (s.evidence, *s.claims)}
    if len(set(identities)) != len(identities) or used.intersection(identities):
        raise SourceDevelopmentError("source claim already used")
    proof_digest = _hash(asdict(proof) if is_dataclass(proof) else proof)
    receipt = build_record_id("source_development", _hash(
        [state.digest(), command, kind, args, evidence, boundary, proof_digest])[:28])
    return SourceStep(command, kind, args, receipt, evidence, boundary, proof_digest, claims)


def _retry(state, command, kind, args):
    for s in state.steps:
        if s.command == command:
            if (s.kind, s.args) != (kind, args):
                raise SourceDevelopmentError("conflicting source command")
            return s
    return None


def next_formation_span(state):
    """Maximum qualified seconds before the next consequential stage boundary."""
    elapsed = _q(state.seconds)
    boundary = 0
    for stage in STAGES:
        boundary += stage
        if elapsed < boundary:
            return boundary - elapsed
    return Fraction(0)


def examine_source(*, state, command, examination, clock, authority):
    args = (examination,)
    prior = _retry(state, command, "examine", args)
    if prior:
        return state, prior, True
    e = authority.examination(examination)
    if not isinstance(e, ResponseExamination) or e.receipt != examination:
        raise SourceDevelopmentError("actual reversible examination required")
    t = _ordered(state, clock, e.boundary, interval=True)
    if _q(tuple(t.state_delta.payload["span_si"])) != 3600:
        raise SourceDevelopmentError("one qualified examination hour required")
    if e.site.binding != state.binding or (e.site.region, e.site.path) != (state.region, state.path):
        raise SourceDevelopmentError("foreign examination")
    if type(e.response_present) is not bool:
        raise SourceDevelopmentError("unknown response is not a positive examination")
    step = _step(state, command, "examine", args, e.receipt, e.boundary, e)
    # A negative actual examination remains history and never authorizes work.
    return replace(state, examination=e.receipt, steps=(*state.steps, step)), step, False


def develop_source(*, state, command, work_id, boundary, clock, authority):
    args = (work_id, boundary)
    prior = _retry(state, command, "develop", args)
    if prior:
        return state, prior, True
    if not state.examination or state.integrated:
        raise SourceDevelopmentError("positive examination and unfinished formation required")
    exam = authority.examination(state.examination)
    if not isinstance(exam, ResponseExamination) or not exam.response_present:
        raise SourceDevelopmentError("positive formative response required")
    t = _ordered(state, clock, boundary, interval=True)
    et = _boundary(state, clock, exam.boundary, current=False)
    if et.receipt.post_position > t.receipt.pre_position:
        raise SourceDevelopmentError("work precedes examination")
    if any(s.kind == "develop" and s.args[1] == boundary for s in state.steps):
        raise SourceDevelopmentError("development interval already used")
    seconds = _q(tuple(t.state_delta.payload["span_si"]))
    before = _q(state.seconds)
    after = before + seconds
    if seconds <= 0:
        raise SourceDevelopmentError("positive bounded development interval required")
    if seconds > next_formation_span(state):
        raise SourceDevelopmentError("development must stop at the next stage boundary")
    grams = seconds / 14400  # 0.25 g per qualified hour
    crossing = before < STAGES[0] <= after
    work = authority.prepare_work(state, work_id, boundary, _pair(grams), crossing)
    if (not isinstance(work, DevelopmentWork) or work.receipt != work_id or
            work.examination != state.examination or work.boundary != boundary or
            _q(work.material_g) != grams):
        raise SourceDevelopmentError("actual bound material and work claim required")
    _site(state, work.site)
    _id(work.material_availability_receipt)
    available = _q(work.available_material_g)
    if available < (12 if before == 0 else grams):
        raise SourceDevelopmentError("compatible entry material or current work material unavailable")
    if not state.retained and len(work.site.retained_pools) >= 3:
        raise SourceDevelopmentError("no personal pool place for formation")
    _id(work.material_receipt)
    if crossing:
        _id(work.slot_receipt)
    elif work.slot_receipt is not None:
        raise SourceDevelopmentError("unexpected pool place claim")
    claims = (work.material_receipt,) + ((work.slot_receipt,) if crossing else ())
    step = _step(state, command, "develop", args, work.receipt, boundary, work, claims)
    return replace(state, seconds=_pair(after), steps=(*state.steps, step)), step, False


def activate_source(*, state, command, boundary, clock, authority):
    args = (boundary,)
    prior = _retry(state, command, "activate", args)
    if prior:
        return state, prior, True
    if not state.integrated or state.activation:
        raise SourceDevelopmentError("completed unactivated organization required")
    _ordered(state, clock, boundary)
    if state.steps[-1].boundary != boundary:
        raise SourceDevelopmentError("activation requires completed integration boundary")
    a = authority.prepare_activation(state)
    if (not isinstance(a, B0Admission) or a.binding != state.binding or _q(a.reserve) != 0
            or _q(a.capacity) != 100):
        raise SourceDevelopmentError("actual zero-reserve source admission required")
    a.material()
    step = _step(state, command, "activate", args, a.receipt_id, boundary, a)
    return replace(state, activation=a, steps=(*state.steps, step)), step, False


def produce_source(*, state, command, boundary, clock, authority, mode="ordinary"):
    args = (boundary, mode)
    prior = _retry(state, command, "produce", args)
    if prior:
        return state, prior, True
    if not state.activation:
        raise SourceDevelopmentError("active source required")
    if mode not in ("ordinary", "quiet"):
        raise SourceDevelopmentError("unsupported recovery mode")
    if any(s.kind == "produce" and s.args[0] == boundary for s in state.steps):
        raise SourceDevelopmentError("production interval already used")
    t = _ordered(state, clock, boundary, interval=True)
    seconds = _q(tuple(t.state_delta.payload["span_si"]))
    if seconds <= 0:
        raise SourceDevelopmentError("positive supported production interval required")
    amount = seconds * (Fraction(2, 3600) if mode == "ordinary" else Fraction(25, 3600))
    proof = authority.prepare_production(state, boundary, _pair(amount), mode)
    if (not isinstance(proof, SourceProduction) or proof.binding != state.binding or
            proof.boundary != boundary or proof.mode != mode or _q(proof.amount) > amount):
        raise SourceDevelopmentError("actual supported production claim required")
    _id(proof.stock_owner_receipt)
    if proof.stock_owner_receipt in state.production_receipts:
        raise SourceDevelopmentError("stock production receipt already used")
    step = _step(state, command, "produce", args, proof.receipt, boundary, proof)
    return replace(state, production_seconds=_pair(_q(state.production_seconds) + seconds),
                   production_receipts=(*state.production_receipts, proof.stock_owner_receipt),
                   steps=(*state.steps, step)), step, False



def note_retention_damage(*, state, command, damage, clock, authority):
    args = (damage,)
    prior = _retry(state, command, "damage", args)
    if prior:
        return state, prior, True
    if not state.activation or (state.damage and _q(state.repair_seconds) < 8 * 3600):
        raise SourceDevelopmentError("active source or completed prior repair required")
    d = authority.damage(damage)
    if (not isinstance(d, RetentionDamage) or d.receipt != damage or d.binding != state.binding
            or d.organizer_survives is not True or d.region_survives is not True
            or d.repairable_structure not in ("retaining-wall", "connected-outlet")):
        raise SourceDevelopmentError("surviving repairable organization required")
    _ordered(state, clock, d.boundary)
    step = _step(state, command, "damage", args, d.receipt, d.boundary, d)
    return replace(state, damage=damage, repair_seconds=(0, 1), release_payment=None,
                   release_status="unqualified", steps=(*state.steps, step)), step, False


def repair_source(*, state, command, work_id, boundary, clock, authority):
    args = (work_id, boundary)
    prior = _retry(state, command, "repair", args)
    if prior:
        return state, prior, True
    if not state.damage:
        raise SourceDevelopmentError("actual retained damage required")
    before = _q(state.repair_seconds)
    t = _ordered(state, clock, boundary, interval=True)
    seconds = _q(tuple(t.state_delta.payload["span_si"]))
    after = before + seconds
    if seconds <= 0 or after > 8 * 3600:
        raise SourceDevelopmentError("bounded repair interval required")
    grams = seconds / 14400
    complete = after == 8 * 3600
    work = authority.prepare_repair(state, work_id, boundary, _pair(grams), complete)
    if (not isinstance(work, RepairWork) or work.receipt != work_id or work.damage != state.damage
            or work.boundary != boundary or _q(work.material_g) != grams):
        raise SourceDevelopmentError("actual bound repair material and work required")
    _id(work.material_receipt)
    if complete:
        _id(work.completion_receipt)
    elif work.completion_receipt is not None:
        raise SourceDevelopmentError("premature repair completion")
    claims = (work.material_receipt,) + ((work.completion_receipt,) if complete else ())
    step = _step(state, command, "repair", args, work.receipt, boundary, work, claims)
    # Restored structure has no refund or new stock. Release still needs a test.
    return replace(state, repair_seconds=_pair(after), steps=(*state.steps, step)), step, False

def start_release_test(*, state, command, request, stock, stock_authority, clock, authority, correction=None):
    args = (request.command_id, _hash(request.material()), correction or "",
            request.attempt_id, request.obligation_id)
    prior = _retry(state, command, "test-start", args)
    if prior:
        if (not isinstance(stock, NativeB0State) or stock.admission != state.activation or
                not any(t.receipt.receipt_id == prior.evidence and t.request == request
                        for t in stock.transitions)):
            raise SourceDevelopmentError("partial source test payment group")
        return state, stock, prior, True
    if (state.damage and _q(state.repair_seconds) < 8 * 3600):
        raise SourceDevelopmentError("repair incomplete")
    if (not state.activation or not isinstance(stock, NativeB0State) or
            stock.admission != state.activation or request.binding != state.binding or
            request.operation != "settle" or request.amount != (1, 1) or request.hold_id is not None or
            request.stage_id != "astra:stage:source-release-test" or
            state.release_status == "testing" or state.release_status == "qualified"):
        raise SourceDevelopmentError("funded release test required")
    _ordered(state, clock, request.boundary_receipt_id)
    if any(s.kind == "test-start" and (s.args[3] == request.attempt_id or
           s.args[4] == request.obligation_id) for s in state.steps):
        raise SourceDevelopmentError("distinct release attempt and obligation required")
    if any(t.request.attempt_id == request.attempt_id or
           t.request.obligation_id == request.obligation_id for t in stock.transitions):
        raise SourceDevelopmentError("distinct release attempt and obligation required")
    if state.release_status == "failed" and not correction:
        raise SourceDevelopmentError("actual correction required before retesting")
    _id(authority.qualify_release_start(state, request, correction, clock))
    candidate, payment, retry = commit_native_b0(state=stock, request=request,
        expected_digest=stock.digest(), authority=stock_authority)
    if retry:
        raise SourceDevelopmentError("payment already used outside this test")
    step = _step(state, command, "test-start", args, payment.receipt_id, request.boundary_receipt_id, payment)
    return replace(state, release_payment=payment.receipt_id, release_status="testing",
                   steps=(*state.steps, step)), candidate, step, False


def finish_release_test(*, state, command, evidence, clock, authority):
    args = (evidence,)
    prior = _retry(state, command, "test-finish", args)
    if prior:
        return state, prior, True
    if state.release_status != "testing":
        raise SourceDevelopmentError("no paid release test")
    e = authority.release_evidence(evidence)
    if (not isinstance(e, ReleaseEvidence) or e.receipt != evidence or e.binding != state.binding or
            e.payment != state.release_payment):
        raise SourceDevelopmentError("actual bound release evidence required")
    _id(e.matched_receiver)
    t = _ordered(state, clock, e.boundary, interval=True)
    start = next(s for s in reversed(state.steps) if s.kind == "test-start")
    round_proof = authority.release_round(e.round_receipt)
    if (e.start_boundary != start.boundary or not isinstance(round_proof, ReleaseRound)
            or (round_proof.receipt, round_proof.binding, round_proof.payment,
                round_proof.start_boundary, round_proof.end_boundary) !=
               (e.round_receipt, state.binding, state.release_payment, start.boundary, e.boundary)
            or type(round_proof.rounds) is not int or round_proof.rounds != 1):
        raise SourceDevelopmentError("actual bound one-round release interval required")
    start_time = _boundary(state, clock, start.boundary, current=False)
    if _q(tuple(t.state_delta.payload["to_si"])) <= _q(tuple(start_time.state_delta.payload["to_si"])):
        raise SourceDevelopmentError("release interval must advance qualified time")
    _id(round_proof.receipt)
    if any(type(v) is not bool for v in (e.start_observed, e.stop_observed, e.result_supported)):
        raise SourceDevelopmentError("invalid release observation")
    status = "qualified" if all((e.start_observed, e.stop_observed, e.result_supported)) else "failed"
    from dataclasses import asdict
    proof = {"feedback": asdict(e), "round": asdict(round_proof)}
    # Bind both actual feedback and qualified duration evidence.
    step = _step(state, command, "test-finish", args, e.receipt, e.boundary, proof)
    return replace(state, release_status=status, steps=(*state.steps, step)), step, False



def qualify_source_access(*, state, stock, boundary, clock, authority):
    """Read current functional access for a downstream payer qualification.

    The stock owner still authorizes and settles each actual expenditure.
    """
    if (state.release_status != "qualified" or not state.activation or
            not isinstance(stock, NativeB0State) or stock.admission != state.activation):
        raise SourceDevelopmentError("qualified released source and actual stock required")
    _ordered(state, clock, boundary)
    last = next(s for s in reversed(state.steps) if s.kind == "test-finish")
    access = authority.qualify_access(state, stock, boundary)
    if (not isinstance(access, SourceAccess) or access.binding != state.binding or
            access.boundary != boundary or access.release_receipt != last.evidence or
            access.path != state.path or access.output_supported is not True):
        raise SourceDevelopmentError("current supported source path required")
    _id(access.receipt)
    return access

def serialize_source_development(state):
    from dataclasses import asdict
    return {"profile": PROFILE, "state": asdict(state), "digest": state.digest()}


def restore_source_development(material, *, binding, region, path, context_at):
    """Reexecute at authenticated historical roots supplied by WORLD-1.

    context_at(command) resolves the historical clock, source authority and,
    for a funded test, the actual prior stock, request and stock authority.
    The enclosing checkpoint must compare the resulting stock transitions too.
    """
    import json
    try:
        if material["profile"] != PROFILE:
            raise SourceDevelopmentError("incompatible source profile")
        state = SourceDevelopment(binding, _id(region), _id(path))
        binding.material()
        for step in material["state"]["steps"]:
            ctx = context_at(step["command"])
            common = dict(state=state, command=step["command"])
            args, kind = step["args"], step["kind"]
            if kind == "examine":
                state, actual, retry = examine_source(**common, examination=args[0],
                    clock=ctx["clock"], authority=ctx["authority"])
            elif kind == "develop":
                state, actual, retry = develop_source(**common, work_id=args[0], boundary=args[1],
                    clock=ctx["clock"], authority=ctx["authority"])
            elif kind == "activate":
                state, actual, retry = activate_source(**common, boundary=args[0],
                    clock=ctx["clock"], authority=ctx["authority"])
            elif kind == "produce":
                state, actual, retry = produce_source(**common, boundary=args[0], mode=args[1],
                    clock=ctx["clock"], authority=ctx["authority"])
            elif kind == "damage":
                state, actual, retry = note_retention_damage(**common, damage=args[0],
                    clock=ctx["clock"], authority=ctx["authority"])
            elif kind == "repair":
                state, actual, retry = repair_source(**common, work_id=args[0], boundary=args[1],
                    clock=ctx["clock"], authority=ctx["authority"])
            elif kind == "test-start":
                request = ctx["request"]
                state, _, actual, retry = start_release_test(**common, request=request,
                    stock=ctx["stock"], stock_authority=ctx["stock_authority"],
                    correction=args[2] or None, clock=ctx["clock"], authority=ctx["authority"])
            elif kind == "test-finish":
                state, actual, retry = finish_release_test(**common, evidence=args[0],
                    clock=ctx["clock"], authority=ctx["authority"])
            else:
                raise SourceDevelopmentError("unknown source history transition")
            if retry or actual.command != step["command"]:
                raise SourceDevelopmentError("duplicate source history")
        if json.dumps(serialize_source_development(state), sort_keys=True) != json.dumps(material, sort_keys=True):
            raise SourceDevelopmentError("source history does not reproduce")
        return state
    except (KeyError, TypeError, AttributeError) as exc:
        raise SourceDevelopmentError("invalid source checkpoint") from exc
