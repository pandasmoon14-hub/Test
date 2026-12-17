"""Domain-only owner projection contracts for the initial visual profile."""
from dataclasses import replace
from fractions import Fraction as F

import pytest

from astra_runtime.domain.native_shared_sense import (
    Capture, Contact, Consent, Control, Coverage, Endpoint, LinkInputs, Metric,
    propose_coverage, qualify_capture,
)
from astra_runtime.domain.native_shared_sense_acquisition import PaymentView


class Owners:
    def __init__(self):
        self.values = {
            "endpoint": {"a": Endpoint("a", "source", "pa", "fit-a", "visual"),
                         "b": Endpoint("b", "receiver", "pb", "fit-b", "visual")},
            "consent": {"ca": Consent("ca", "source", "receiver", "visual", F(0), None),
                        "cb": Consent("cb", "receiver", "source", "visual", F(0), None)},
            "contact": {"c": Contact("c", "pa", "pb", F(0), F(12))},
            "metric": {"m": Metric("m", "source", "receiver", F(4), F(30))},
            "control": {"k": Control("k", "receiver", "shared-sense", 1, ())},
            "coverage": {}, "capture": {}, "payment": {},
        }

    def __getattr__(self, name):
        if name == "coverage_starting":
            return lambda link, boundary: next((v.receipt for v in self.values["coverage"].values()
                if v.link == link and v.start == boundary), None)
        return self.values[name].get


def inputs():
    return LinkInputs("world", "link", "source", "receiver", "a", "b", "ca", "cb", "c", "m", "k")


def start(o):
    return propose_coverage(o, inputs(), contact_start=F(0), boundary=F(4), payer_source="pool")


def active():
    o = Owners()
    o.values["coverage"]["v"] = Coverage("v", "world", "link", "source", "receiver",
                                           F(4), F(8), "paid", "pool", "attempt", "group", ())
    o.values["payment"]["paid"] = PaymentView("paid", "world", "receiver", "pool", "B0", 2,
                                               "shared-sense-coverage", "v", "attempt", "group")
    o.values["capture"]["p"] = Capture("p", "world", "source", "a", "visual", F(8))
    o.values["metric"]["m"] = replace(o.metric("m"), at=F(8))
    o.values["control"]["k"] = replace(o.control("k"), occupied=("link",))
    return o


def test_pairing_requests_only_receiver_payment():
    o = Owners()
    p = start(o)
    assert (p.start, p.end, p.payer, p.source, p.amount_b0) == (4, 8, "receiver", "pool", 2)
    assert not o.values["coverage"]


@pytest.mark.parametrize("kind,key,change", [
    ("endpoint", "a", {"actor": "other"}),
    ("endpoint", "b", {"fitting": ""}),
    ("consent", "ca", {"withdrawn": F(4)}),
    ("consent", "cb", {"peer": "other"}),
    ("contact", "c", {"end": F(3)}),
    ("metric", "m", {"metres": F(30001, 1000)}),
    ("control", "k", {"occupied": ("other-link",)}),
])
def test_pairing_rechecks_actual_owners(kind, key, change):
    o = Owners()
    o.values[kind][key] = replace(o.values[kind][key], **change)
    with pytest.raises(ValueError):
        start(o)


def test_renewal_and_boundary_capture_do_not_duplicate():
    o = active()
    p = propose_coverage(o, inputs(), contact_start=F(0), boundary=F(8),
                         payer_source="pool", renewal=True, prior_coverage="v")
    assert (p.start, p.end, p.amount_b0) == (8, 12, 2)
    assert qualify_capture(o, "v", "p", inputs=inputs()) == "p"
    o.values["coverage"]["v2"] = Coverage("v2", "world", "link", "source", "receiver",
                                            F(8), F(12), "paid2", "pool", "attempt2", "group2", ())
    o.values["payment"]["paid2"] = PaymentView("paid2", "world", "receiver", "pool", "B0", 2,
        "shared-sense-coverage", "v2", "attempt2", "group2")
    with pytest.raises(ValueError, match="already opened"):
        propose_coverage(o, inputs(), contact_start=F(0), boundary=F(8),
                         payer_source="pool", renewal=True, prior_coverage="v")
    with pytest.raises(ValueError, match="outside paid"):
        qualify_capture(o, "v2", "p", inputs=inputs())


@pytest.mark.parametrize("actor", ["ca", "cb"])
def test_same_boundary_withdrawal_defeats_capture(actor):
    o = active()
    o.values["consent"][actor] = replace(o.consent(actor), withdrawn=F(8))
    with pytest.raises(ValueError, match="withdrawn"):
        qualify_capture(o, "v", "p", inputs=inputs())


@pytest.mark.parametrize("kind,key,change", [
    ("contact", "c", {"end": F(7)}),
    ("metric", "m", {"metres": F(31)}),
    ("control", "k", {"occupied": ()}),
    ("capture", "p", {"source": "other"}),
    ("coverage", "v", {"delivered_boundaries": (F(8),)}),
    ("coverage", "v", {"delivered_boundaries": (F(5),)}),
    ("payment", "paid", {"payer": "other"}),
    ("payment", "paid", {"amount": 1}),
])
def test_capture_requires_current_link_and_unique_boundary(kind, key, change):
    o = active()
    o.values[kind][key] = replace(o.values[kind][key], **change)
    with pytest.raises(ValueError):
        qualify_capture(o, "v", "p", inputs=inputs())


def test_capture_requires_distinct_ports_even_with_matching_contact():
    o = active()
    o.values["endpoint"]["b"] = replace(o.endpoint("b"), port="pa")
    o.values["contact"]["c"] = replace(o.contact("c"), receiver_port="pa")
    with pytest.raises(ValueError, match="fitted endpoint"):
        qualify_capture(o, "v", "p", inputs=inputs())


@pytest.mark.parametrize("start,end", [(F(4), F(400)), (F(4), 8.0), (4.0, F(8))])
def test_one_payment_covers_one_exact_round_for_capture_and_renewal(start, end):
    o = active()
    at = F(end)
    o.values["coverage"]["v"] = replace(o.coverage("v"), start=start, end=end)
    o.values["contact"]["c"] = replace(o.contact("c"), end=at)
    o.values["metric"]["m"] = replace(o.metric("m"), at=at)
    o.values["capture"]["p"] = replace(o.capture("p"), at=at)
    with pytest.raises(ValueError, match="paid round"):
        qualify_capture(o, "v", "p", inputs=inputs())
    with pytest.raises(ValueError, match="paid round"):
        propose_coverage(o, inputs(), contact_start=F(0), boundary=at,
                         payer_source="pool", renewal=True, prior_coverage="v")
