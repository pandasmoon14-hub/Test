"""DEC599 visual-link qualification and grouped domain candidates over owner projections.

The adapter must resolve each view from its actual owner at one committed root.
Returned candidates require grouped owner commitment. This module cannot install
a world root, advance time, sense, interpret, or change consent.
"""
from __future__ import annotations

from dataclasses import dataclass, replace
from fractions import Fraction
from typing import Callable, Protocol

from .native_shared_sense_acquisition import PaymentView
from .persistent_world_native_b0 import (
    B0Request, NativeB0State, _id, commit_native_b0,
)
from .persistent_world_native_conditioning import _time_boundary

ROUND = Fraction(4)  # Initial noncanonical DEC599 profile only.
PRICE = 2


@dataclass(frozen=True)
class Endpoint:
    receipt: str
    actor: str
    port: str
    fitting: str
    stream: str


@dataclass(frozen=True)
class Consent:
    receipt: str
    actor: str
    peer: str
    stream: str
    start: Fraction
    withdrawn: Fraction | None


@dataclass(frozen=True)
class Contact:
    receipt: str
    source_port: str
    receiver_port: str
    start: Fraction
    end: Fraction


@dataclass(frozen=True)
class Metric:
    receipt: str
    source: str
    receiver: str
    at: Fraction
    metres: Fraction


@dataclass(frozen=True)
class Control:
    receipt: str
    actor: str
    method: str
    capacity: int
    occupied: tuple[str, ...]


@dataclass(frozen=True)
class LinkInputs:
    campaign: str
    link: str
    source: str
    receiver: str
    source_endpoint: str
    receiver_endpoint: str
    source_consent: str
    receiver_consent: str
    contact: str
    metric: str
    control: str


@dataclass(frozen=True)
class LinkProposal:
    inputs: LinkInputs
    start: Fraction
    end: Fraction
    payer: str
    source: str
    amount_b0: int


@dataclass(frozen=True)
class Coverage:
    receipt: str
    campaign: str
    link: str
    source: str
    receiver: str
    start: Fraction
    end: Fraction
    payment: str
    stock: str
    attempt: str
    group: str
    delivered_boundaries: tuple[Fraction, ...]


@dataclass(frozen=True)
class Capture:
    receipt: str
    campaign: str
    source: str
    endpoint: str
    stream: str
    at: Fraction


class LinkOwners(Protocol):
    """Owner journal adapter, pinned to one root and actual qualification.

    Endpoint resolves current fitted/assayed visual functions. Control resolves
    actual method qualification and occupied slots. Contact and metric resolve
    spatial owner records. Coverage and capture resolve committed events only.
    """
    def endpoint(self, receipt: str) -> Endpoint | None: ...
    def consent(self, receipt: str) -> Consent | None: ...
    def contact(self, receipt: str) -> Contact | None: ...
    def metric(self, receipt: str) -> Metric | None: ...
    def control(self, receipt: str) -> Control | None: ...
    def coverage(self, receipt: str) -> Coverage | None: ...
    def payment(self, receipt: str) -> PaymentView | None: ...
    def capture(self, receipt: str) -> Capture | None: ...
    def coverage_starting(self, link: str, boundary: Fraction) -> str | None: ...


def _need(condition: bool, reason: str) -> None:
    if not condition:
        raise ValueError(reason)


def _time(value: object) -> bool:
    return type(value) is Fraction and value >= 0


def _permission(c: Consent | None, identity: str, actor: str, peer: str,
                start: Fraction, end: Fraction) -> None:
    _need(c is not None and (c.receipt, c.actor, c.peer, c.stream) ==
          (identity, actor, peer, "visual") and _time(c.start) and c.start <= start
          and (c.withdrawn is None or (_time(c.withdrawn) and c.withdrawn > end)),
          "consent absent or withdrawn")


def _paid(owners: LinkOwners, v: Coverage) -> None:
    _need(_time(v.start) and _time(v.end) and v.end - v.start == ROUND,
          "coverage must span one exact paid round")
    payment = owners.payment(v.payment)
    _need(payment is not None and type(payment.amount) is int and
          (payment.receipt, payment.campaign, payment.payer, payment.source, payment.unit,
           payment.amount, payment.purpose, payment.obligation, payment.attempt, payment.group) ==
          (v.payment, v.campaign, v.receiver, v.stock, "B0", PRICE, "shared-sense-coverage",
           v.receipt, v.attempt, v.group), "coverage lacks its actual receiver payment")


def propose_coverage(owners: LinkOwners, i: LinkInputs, *, contact_start: Fraction,
                     boundary: Fraction, payer_source: str, renewal: bool = False,
                     prior_coverage: str | None = None) -> LinkProposal:
    """Qualify establishment or renewal; settlement must be grouped by the caller."""
    _need(_time(contact_start) and _time(boundary) and contact_start <= boundary, "invalid time")
    _need(i.source != i.receiver and bool(i.campaign and i.link and payer_source), "invalid participants")
    _need(owners.coverage_starting(i.link, boundary) is None, "coverage already opened")
    a, b = owners.endpoint(i.source_endpoint), owners.endpoint(i.receiver_endpoint)
    _need(a is not None and b is not None and
          (a.receipt, a.actor, a.stream) == (i.source_endpoint, i.source, "visual") and
          (b.receipt, b.actor, b.stream) == (i.receiver_endpoint, i.receiver, "visual") and
          a.port != b.port and bool(a.fitting and b.fitting), "incompatible fitted endpoints")
    _permission(owners.consent(i.source_consent), i.source_consent, i.source, i.receiver,
                contact_start, boundary)
    _permission(owners.consent(i.receiver_consent), i.receiver_consent, i.receiver, i.source,
                contact_start, boundary)
    c, m, control = owners.contact(i.contact), owners.metric(i.metric), owners.control(i.control)
    _need(c is not None and (c.receipt, c.source_port, c.receiver_port) ==
          (i.contact, a.port, b.port) and _time(c.start) and _time(c.end)
          and c.start <= contact_start and c.end >= boundary, "continuous contact missing")
    _need(m is not None and (m.receipt, m.source, m.receiver, m.at) ==
          (i.metric, i.source, i.receiver, boundary) and _time(m.metres) and m.metres <= 30,
          "metric unavailable or outside range")
    _need(control is not None and (control.receipt, control.actor, control.method) ==
          (i.control, i.receiver, "shared-sense") and type(control.capacity) is int
          and control.capacity >= 0 and len(set(control.occupied)) == len(control.occupied),
          "controller unqualified")
    if renewal:
        old = owners.coverage(prior_coverage) if prior_coverage else None
        _need(old is not None and (old.receipt, old.campaign, old.link, old.source, old.receiver, old.end)
              == (prior_coverage, i.campaign, i.link, i.source, i.receiver, boundary),
              "renewal lacks expiring coverage")
        _paid(owners, old)
        _need(contact_start <= old.start, "renewal contact was interrupted")
        _need(i.link in control.occupied and len(control.occupied) <= control.capacity,
              "controller not held by link")
    else:
        _need(prior_coverage is None and boundary - contact_start == ROUND, "full pairing round required")
        _need(i.link not in control.occupied and len(control.occupied) < control.capacity,
              "no free controller")
    return LinkProposal(i, boundary, boundary + ROUND, i.receiver, payer_source, PRICE)


def qualify_capture(owners: LinkOwners, coverage_id: str, capture_id: str, *,
                    inputs: LinkInputs) -> str:
    """Return the actual source capture reference for interpretation, when eligible.

    Expiring coverage owns its end boundary. Revocation at that boundary wins.
    The observation and interpretation owners retain their separate authority.
    """
    v, p = owners.coverage(coverage_id), owners.capture(capture_id)
    _need(v is not None and v.receipt == coverage_id and p is not None and p.receipt == capture_id,
          "missing committed coverage or capture")
    _paid(owners, v)
    _need((p.campaign, p.source, p.endpoint, p.stream) ==
          (v.campaign, v.source, inputs.source_endpoint, "visual") and _time(p.at)
          and v.start < p.at <= v.end, "capture outside paid coverage")
    _need((inputs.campaign, inputs.link, inputs.source, inputs.receiver) ==
          (v.campaign, v.link, v.source, v.receiver), "foreign link inputs")
    endpoint = owners.endpoint(inputs.source_endpoint)
    receiver = owners.endpoint(inputs.receiver_endpoint)
    _need(endpoint is not None and (endpoint.receipt, endpoint.actor, endpoint.stream) ==
          (inputs.source_endpoint, v.source, "visual") and p.endpoint == inputs.source_endpoint and
          receiver is not None and (receiver.receipt, receiver.actor, receiver.stream) ==
          (inputs.receiver_endpoint, v.receiver, "visual") and
          endpoint.port != receiver.port and endpoint.fitting and receiver.fitting,
          "fitted endpoint unavailable")
    contact, metric, control = (owners.contact(inputs.contact), owners.metric(inputs.metric),
                               owners.control(inputs.control))
    _need(contact is not None and (contact.receipt, contact.source_port, contact.receiver_port) ==
          (inputs.contact, endpoint.port, receiver.port) and _time(contact.start) and _time(contact.end)
          and contact.start <= v.start and contact.end >= p.at, "contact lost")
    _need(metric is not None and (metric.receipt, metric.source, metric.receiver, metric.at) ==
          (inputs.metric, v.source, v.receiver, p.at) and _time(metric.metres) and metric.metres <= 30,
          "metric unavailable or outside range")
    _need(control is not None and (control.receipt, control.actor, control.method) ==
          (inputs.control, v.receiver, "shared-sense") and v.link in control.occupied
          and type(control.capacity) is int and len(set(control.occupied)) == len(control.occupied)
          and len(control.occupied) <= control.capacity, "controller lost")
    _permission(owners.consent(inputs.source_consent), inputs.source_consent, v.source, v.receiver, v.start, p.at)
    _permission(owners.consent(inputs.receiver_consent), inputs.receiver_consent, v.receiver, v.source, v.start, p.at)
    _need(not v.delivered_boundaries, "coverage already delivered its observation")
    return p.receipt


# Grouped domain candidates. WORLD-1 installs the returned owner states together.


@dataclass(frozen=True)
class OpenLink:
    command: str
    coverage: str
    attempt: str
    boundary: str
    inputs: LinkInputs
    contact_start: Fraction
    renewal_of: str | None = None


@dataclass(frozen=True)
class ReceiveLink:
    command: str
    boundary: str
    coverage: str
    capture: str
    inputs: LinkInputs


@dataclass(frozen=True)
class CloseLink:
    command: str
    boundary: str
    coverage: str
    reason: str


@dataclass(frozen=True)
class ControlClaim:
    actor: str
    link: str
    control_receipt: str
    boundary: str
    renewal: bool
    release: bool = False


@dataclass(frozen=True)
class LinkRecord:
    event: OpenLink | ReceiveLink | CloseLink
    coverage: Coverage | None
    claim: ControlClaim | None
    reception: str | None


@dataclass(frozen=True)
class SenseHistory:
    records: tuple[LinkRecord, ...] = ()


class _Owners:
    """Resolve domain coverage and actual B0 receipts over the external owners."""
    def __init__(self, external: LinkOwners, stock: NativeB0State, history: SenseHistory):
        self.external, self.stock, self.history = external, stock, history

    def __getattr__(self, name):
        return getattr(self.external, name)

    def coverage(self, identity):
        for record in reversed(self.history.records):
            if record.coverage and record.coverage.receipt == identity:
                delivered = tuple(
                    self.external.capture(r.event.capture).at
                    for r in self.history.records
                    if isinstance(r.event, ReceiveLink) and r.event.coverage == identity
                )
                return replace(record.coverage, delivered_boundaries=delivered)
        return None

    def coverage_starting(self, link, boundary):
        return next((r.coverage.receipt for r in self.history.records if r.coverage
                     and (r.coverage.link, r.coverage.start) == (link, boundary)), None)

    def payment(self, identity):
        for transition in self.stock.transitions:
            r, q = transition.receipt, transition.request
            if r.receipt_id == identity and q.operation == "settle" and q.stage_id == "astra:stage:shared-sense-coverage":
                amount = Fraction(*q.amount)
                if amount.denominator != 1:
                    return None
                return PaymentView(identity, q.binding.campaign_id, q.binding.actor_id,
                    q.binding.source_id, "B0", amount.numerator, "shared-sense-coverage",
                    q.obligation_id, q.attempt_id, q.command_id)
        return None


def _boundary(clock, receipt, campaign, historical):
    t = _time_boundary(clock, receipt, campaign)
    if not historical and t.receipt.post_position != clock.logical_position:
        raise ValueError("link requires the current qualified boundary")
    return Fraction(*t.state_delta.payload["to_si"])


def _position(clock, receipt, campaign):
    return _time_boundary(clock, receipt, campaign).receipt.post_position


def _retry(history, event):
    _id(event.command)
    for record in history.records:
        if record.event.command == event.command:
            if record.event != event:
                raise ValueError("conflicting link command")
            return record
    return None


def stage_open(*, history, stock, event, clock, owners, stock_authority):
    return _stage_open(history=history, stock=stock, event=event, clock=clock, owners=owners,
                       stock_authority=stock_authority, historical=False)


def _stage_open(*, history, stock, event, clock, owners, stock_authority, historical):
    """Return a grouped candidate and control claim. Caller commits them together."""
    if not isinstance(event, OpenLink):
        raise ValueError("opening event required")
    retry = _retry(history, event)
    if retry:
        return history, stock, retry, True
    for value in (event.coverage, event.attempt, event.boundary):
        _id(value)
    binding = stock.admission.binding
    if (binding.campaign_id, binding.actor_id) != (event.inputs.campaign, event.inputs.receiver):
        raise ValueError("receiver does not own this stock")
    view = _Owners(owners, stock, history)
    if view.coverage(event.coverage):
        raise ValueError("coverage identity already used")
    if any(isinstance(r.event, OpenLink) and r.event.attempt == event.attempt
           for r in history.records):
        raise ValueError("link attempt already used")
    boundary = _boundary(clock, event.boundary, binding.campaign_id, historical)
    if history.records:
        prior = history.records[-1].event.boundary
        if _position(clock, prior, binding.campaign_id) > _position(clock, event.boundary, binding.campaign_id):
            raise ValueError("link chronology reversed")
    if event.renewal_of is not None:
        prior = next((r.event for r in history.records if r.coverage
                      and r.coverage.receipt == event.renewal_of), None)
        stable = ("campaign", "link", "source", "receiver", "source_endpoint",
                  "receiver_endpoint", "source_consent", "receiver_consent")
        if any(isinstance(r.event, CloseLink) and r.event.coverage == event.renewal_of
               for r in history.records):
            raise ValueError("closed coverage cannot renew")
        if prior is None or any(getattr(prior.inputs, k) != getattr(event.inputs, k) for k in stable):
            raise ValueError("renewal changed the paired endpoints or consent")
    closed = {r.event.coverage for r in history.records if isinstance(r.event, CloseLink)}
    if any(r.coverage and r.coverage.receipt not in closed and r.coverage.link == event.inputs.link
           and r.coverage.start <= boundary < r.coverage.end for r in history.records):
        raise ValueError("link already has paid coverage")
    if event.renewal_of is None:
        for r in history.records:
            if r.coverage and r.coverage.link == event.inputs.link:
                closures = [c for c in history.records if isinstance(c.event, CloseLink)
                            and c.event.coverage == r.coverage.receipt]
                end = (_boundary(clock, closures[0].event.boundary, binding.campaign_id, True)
                       if closures else r.coverage.end)
                if event.contact_start < end:
                    raise ValueError("fresh pairing requires new continuous contact")
    proposal = propose_coverage(view, event.inputs, contact_start=event.contact_start,
        boundary=boundary, payer_source=binding.source_id, renewal=event.renewal_of is not None,
        prior_coverage=event.renewal_of)
    request = B0Request(event.command, binding, event.attempt, event.coverage,
        "astra:stage:shared-sense-coverage", event.boundary, "settle", (proposal.amount_b0, 1))
    paid_stock, payment, repeated = commit_native_b0(state=stock, request=request,
        expected_digest=stock.digest(), authority=stock_authority)
    if repeated:
        raise ValueError("payment committed outside link group")
    coverage = Coverage(event.coverage, binding.campaign_id, event.inputs.link,
        event.inputs.source, binding.actor_id, proposal.start, proposal.end, payment.receipt_id,
        binding.source_id, event.attempt, event.command, ())
    claim = ControlClaim(binding.actor_id, event.inputs.link, event.inputs.control,
                         event.boundary, event.renewal_of is not None)
    record = LinkRecord(event, coverage, claim, None)
    return SenseHistory((*history.records, record)), paid_stock, record, False


def stage_receive(*, history, stock, event, clock, owners):
    return _stage_receive(history=history, stock=stock, event=event, clock=clock,
                          owners=owners, historical=False)


def _stage_receive(*, history, stock, event, clock, owners, historical):
    """Stage one actual source observation for the separate interpretation owner."""
    if not isinstance(event, ReceiveLink):
        raise ValueError("reception event required")
    retry = _retry(history, event)
    if retry:
        return history, retry, True
    view = _Owners(owners, stock, history)
    coverage = view.coverage(event.coverage)
    opening = next((r.event for r in history.records if r.coverage
                    and r.coverage.receipt == event.coverage), None)
    if coverage is None or opening is None:
        raise ValueError("unknown coverage")
    if any(isinstance(r.event, CloseLink) and r.event.coverage == event.coverage
           for r in history.records):
        raise ValueError("coverage closed")
    # Current metric and control receipts can change. The paired endpoints and
    # consent grants remain bound to the opening.
    stable = ("campaign", "link", "source", "receiver", "source_endpoint",
              "receiver_endpoint", "source_consent", "receiver_consent")
    if any(getattr(event.inputs, k) != getattr(opening.inputs, k) for k in stable):
        raise ValueError("reception changed the paired endpoints or consent")
    boundary = _boundary(clock, event.boundary, coverage.campaign, historical)
    if history.records and _position(clock, history.records[-1].event.boundary, coverage.campaign) > _position(clock, event.boundary, coverage.campaign):
        raise ValueError("link chronology reversed")
    capture = owners.capture(event.capture)
    if capture is None or capture.at != boundary:
        raise ValueError("capture does not belong to the qualified boundary")
    reception = qualify_capture(view, event.coverage, event.capture, inputs=event.inputs)
    record = LinkRecord(event, None, None, reception)
    return SenseHistory((*history.records, record)), record, False



def stage_close(*, history, stock, event, clock, owners):
    """Release control at expiry or an actual bilateral consent withdrawal."""
    return _stage_close(history=history, stock=stock, event=event, clock=clock,
                        owners=owners, historical=False)


def _stage_close(*, history, stock, event, clock, owners, historical):
    if not isinstance(event, CloseLink):
        raise ValueError("closing event required")
    retry = _retry(history, event)
    if retry:
        return history, retry, True
    view = _Owners(owners, stock, history)
    coverage = view.coverage(event.coverage)
    opening = next((r.event for r in history.records if r.coverage
                    and r.coverage.receipt == event.coverage), None)
    if coverage is None or opening is None:
        raise ValueError("unknown coverage")
    if any(isinstance(r.event, CloseLink) and r.event.coverage == event.coverage
           or isinstance(r.event, OpenLink) and r.event.renewal_of == event.coverage
           for r in history.records):
        raise ValueError("coverage already closed or renewed")
    boundary = _boundary(clock, event.boundary, coverage.campaign, historical)
    if history.records and _position(clock, history.records[-1].event.boundary,
                                     coverage.campaign) > _position(clock, event.boundary, coverage.campaign):
        raise ValueError("link chronology reversed")
    if not coverage.start <= boundary <= coverage.end:
        raise ValueError("closure outside coverage")
    if event.reason == "expiry":
        if boundary != coverage.end:
            raise ValueError("coverage has not expired")
    elif event.reason == "withdrawal":
        grants = (owners.consent(opening.inputs.source_consent),
                  owners.consent(opening.inputs.receiver_consent))
        expected = ((opening.inputs.source_consent, coverage.source, coverage.receiver),
                    (opening.inputs.receiver_consent, coverage.receiver, coverage.source))
        if not any(g is not None and (g.receipt, g.actor, g.peer) == identity
                   and g.stream == "visual" and _time(g.withdrawn)
                   and g.withdrawn == boundary for g, identity in zip(grants, expected)):
            raise ValueError("actual consent withdrawal required")
    else:
        raise ValueError("unsupported closure reason")
    claim = ControlClaim(coverage.receiver, coverage.link, opening.inputs.control,
                         event.boundary, False, True)
    record = LinkRecord(event, None, claim, None)
    return SenseHistory((*history.records, record)), record, False

def replay_links(events, *, initial_stock, clock, owners_at: Callable, stock_authority):
    """Reexecute against historical owner roots supplied by WORLD-1 restoration.

    The caller compares the returned records and B0 state with its checkpoint.
    Historical owner snapshots must be independently requalified by that owner.
    """
    history, stock = SenseHistory(), initial_stock
    for event in events:
        owners = owners_at(event.boundary)
        if isinstance(event, OpenLink):
            history, stock, _, retry = _stage_open(history=history, stock=stock, event=event,
                clock=clock, owners=owners, stock_authority=stock_authority, historical=True)
        elif isinstance(event, ReceiveLink):
            history, _, retry = _stage_receive(history=history, stock=stock, event=event,
                clock=clock, owners=owners, historical=True)
        elif isinstance(event, CloseLink):
            history, _, retry = _stage_close(history=history, stock=stock, event=event,
                clock=clock, owners=owners, historical=True)
        else:
            raise ValueError("unknown link event")
        if retry:
            raise ValueError("duplicate link event in history")
    return history, stock


def _material(value):
    from dataclasses import fields, is_dataclass
    if isinstance(value, Fraction):
        return [value.numerator, value.denominator]
    if is_dataclass(value):
        return {f.name: _material(getattr(value, f.name)) for f in fields(value)}
    if isinstance(value, tuple):
        return [_material(item) for item in value]
    return value


def serialize_links(history):
    """Domain checkpoint component. WORLD-1 must persist the shared stock separately."""
    from .persistent_world_native_b0 import _hash
    records = []
    for record in history.records:
        kind = ("open" if isinstance(record.event, OpenLink) else
                "receive" if isinstance(record.event, ReceiveLink) else "close")
        records.append({"kind": kind, **_material(record)})
    payload = {"profile": "dec599-visual-links-v1", "records": records}
    return {**payload, "digest": _hash(payload)}


def restore_links(material, *, initial_stock, clock, owners_at, stock_authority):
    """Reexecute domain effects and compare all derived receipts and claims."""
    import json
    try:
        if material["profile"] != "dec599-visual-links-v1":
            raise ValueError("incompatible link profile")
        events = []
        for record in material["records"]:
            data = dict(record["event"])
            if record["kind"] != "close":
                data["inputs"] = LinkInputs(**data["inputs"])
            if record["kind"] == "open":
                data["contact_start"] = Fraction(*data["contact_start"])
                events.append(OpenLink(**data))
            elif record["kind"] == "receive":
                events.append(ReceiveLink(**data))
            elif record["kind"] == "close":
                events.append(CloseLink(**data))
            else:
                raise ValueError("unknown link record")
        history, stock = replay_links(events, initial_stock=initial_stock, clock=clock,
            owners_at=owners_at, stock_authority=stock_authority)
        if json.dumps(serialize_links(history), sort_keys=True, allow_nan=False) != json.dumps(
                material, sort_keys=True, allow_nan=False):
            raise ValueError("link checkpoint does not reproduce")
        return history, stock
    except (KeyError, TypeError, AttributeError, ZeroDivisionError) as exc:
        raise ValueError("invalid link checkpoint") from exc
