"""Isolated source-authority adapter. No runtime stock is granted by these tests."""
from dataclasses import replace
import hashlib
import json

import pytest

from astra_runtime.domain.persistent_world_native_b0 import (
    B0Admission, B0Request, B0SourceBinding, NativeB0Conflict, NativeB0Error,
    admit_native_b0, commit_native_b0, restore_native_b0, serialize_native_b0,
)

BINDING = B0SourceBinding("astra:campaign:test", "astra:entity:learner",
    "astra:component:well", "astra:constitution:reference", "test-v1")
ADMISSION = "astra:receipt:admission"


class TestAuthority:
    __test__ = False

    def verify_admission(self, binding, receipt_id):
        if binding != BINDING or receipt_id != ADMISSION:
            raise NativeB0Error("unrecognized test source")
        return B0Admission(binding, receipt_id, (100, 1), (24, 1))

    def authorize(self, state, request):
        if state.admission.binding != BINDING or request.binding != BINDING:
            raise NativeB0Error("foreign source")
        # Test-only fixed procedure. Production must resolve actual owner evidence.
        token = hashlib.sha256((state.digest() + json.dumps(request.material(),
                                  sort_keys=True)).encode()).hexdigest()[:24]
        return "astra:receipt:authorization-" + token


def origin():
    return admit_native_b0(binding=BINDING, receipt_id=ADMISSION, authority=TestAuthority())


def request(op, amount, name, hold=None, **kw):
    return B0Request(command_id="astra:command:" + name, binding=BINDING,
        attempt_id="astra:attempt:one", obligation_id="astra:obligation:one",
        stage_id="astra:stage:one", boundary_receipt_id="astra:receipt:time",
        operation=op, amount=amount, hold_id="astra:hold:" + hold if hold else None, **kw)


def apply(state, req):
    return commit_native_b0(state=state, request=req, expected_digest=state.digest(),
                            authority=TestAuthority())


def test_reservation_contention_cancellation_and_settlement():
    start = origin()
    held, receipt, retry = apply(start, request("reserve", (20, 1), "reserve", "one"))
    assert not retry and held.reserve == (24, 1) and held.available == (4, 1)
    assert receipt.post_digest == held.digest()
    with pytest.raises(NativeB0Error):
        apply(held, request("reserve", (5, 1), "other", "two"))
    cancelled, _, _ = apply(held, request("cancel", (0, 1), "cancel", "one"))
    assert cancelled.reserve == cancelled.available == (24, 1)
    with pytest.raises(NativeB0Error):
        apply(cancelled, request("reserve", (1, 1), "reuse", "one"))
    settled, receipt, _ = apply(held, request("settle", (20, 1), "settle", "one"))
    assert settled.reserve == settled.available == (4, 1)
    assert receipt.post_digest == settled.digest()
    same, again, retry = apply(settled, request("settle", (20, 1), "settle", "one"))
    assert retry and same == settled and again == receipt
    assert start.reserve == (24, 1)


def test_wrong_payer_stale_and_conflicting_attempts():
    state = origin()
    req = request("settle", (2, 1), "spend")
    other = replace(BINDING, actor_id="astra:entity:other")
    with pytest.raises(NativeB0Error):
        apply(state, replace(req, binding=other))
    with pytest.raises(NativeB0Conflict):
        commit_native_b0(state=state, request=req, expected_digest="stale", authority=TestAuthority())
    paid, _, _ = apply(state, req)
    with pytest.raises(NativeB0Conflict):
        apply(paid, replace(req, amount=(3, 1)))
    held, _, _ = apply(state, request("reserve", (5, 1), "hold", "one"))
    with pytest.raises(NativeB0Error):
        apply(held, replace(request("settle", (5, 1), "bad", "one"),
                            attempt_id="astra:attempt:foreign"))
    with pytest.raises(NativeB0Error):
        apply(held, request("settle", (4, 1), "partial", "one"))


@pytest.mark.parametrize("quantity", [(2, 4), (1, 0), (-1, 1), (True, 1), (1.0, 1)])
def test_invalid_quantity(quantity):
    with pytest.raises(NativeB0Error):
        apply(origin(), request("settle", quantity, "bad"))


def test_prefix_restore_reexecutes_and_rejects_forgery():
    state = origin()
    for req in (request("reserve", (3, 2), "reserve", "one"),
                request("settle", (3, 2), "settle", "one"),
                request("settle", (1, 2), "direct")):
        state, _, _ = apply(state, req)
        material = json.loads(json.dumps(serialize_native_b0(state)))
        assert restore_native_b0(material, expected_binding=BINDING, authority=TestAuthority()) == state
    assert state.reserve == (22, 1)
    for mutate in (
        lambda m: m["transitions"][0]["receipt"].update(authority_receipt_id="astra:receipt:forged"),
        lambda m: m["transitions"].pop(),
        lambda m: m.update(reserve=[100, 1]),
        lambda m: m["admission"].update(reserve=[100, 1]),
    ):
        altered = json.loads(json.dumps(material))
        mutate(altered)
        with pytest.raises(NativeB0Error):
            restore_native_b0(altered, expected_binding=BINDING, authority=TestAuthority())
    with pytest.raises(NativeB0Error):
        restore_native_b0(material, expected_binding=replace(BINDING, actor_id="astra:entity:other"),
                          authority=TestAuthority())


def test_no_stock_without_verified_admission_or_operation_authority():
    with pytest.raises(NativeB0Error):
        admit_native_b0(binding=BINDING, receipt_id="astra:receipt:unknown", authority=TestAuthority())

    class Refused(TestAuthority):
        def authorize(self, state, request):
            raise NativeB0Error("actual source unavailable")

    state = origin()
    with pytest.raises(NativeB0Error):
        commit_native_b0(state=state, request=request("settle", (2, 1), "spend"),
                         expected_digest=state.digest(), authority=Refused())
    assert state == origin()
