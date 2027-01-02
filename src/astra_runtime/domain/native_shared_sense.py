"""Read-only DEC599 visual-link qualification over owner projections.

The adapter must resolve each view from its actual owner at one committed root.
Returned proposals require grouped owner commitment. This module cannot debit,
advance time, sense, interpret, or change consent.
"""
from __future__ import annotations

from dataclasses import dataclass
from fractions import Fraction
from typing import Protocol

from .native_shared_sense_acquisition import PaymentView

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
          (inputs.receiver_endpoint, v.receiver, "visual") and endpoint.fitting and receiver.fitting,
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
