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
        apply(held, replace(request("reserve", (5, 1), "other", "two"),
                            obligation_id="astra:obligation:other"))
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
                replace(request("settle", (1, 2), "direct"),
                        obligation_id="astra:obligation:direct")):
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


@pytest.mark.parametrize("reserved", [False, True])
def test_one_settlement_per_obligation_stage(reserved):
    state = origin()
    if reserved:
        state, _, _ = apply(state, request("reserve", (2, 1), "hold", "one"))
    first = request("settle", (2, 1), "first", "one" if reserved else None)
    paid, receipt, _ = apply(state, first)
    assert paid.reserve == (22, 1)
    same, repeated, retry = commit_native_b0(state=paid, request=first,
        expected_digest=state.digest(), authority=TestAuthority())
    assert retry and same is paid and repeated == receipt
    duplicate = replace(first, command_id="astra:command:duplicate", hold_id=None)
    for boundary in (first.boundary_receipt_id, "astra:receipt:later"):
        with pytest.raises(NativeB0Conflict, match="already settled"):
            apply(paid, replace(duplicate, boundary_receipt_id=boundary,
                                attempt_id="astra:attempt:replacement"))
    assert paid.reserve == (22, 1)
    distinct = replace(duplicate, command_id="astra:command:distinct",
                       obligation_id="astra:obligation:distinct")
    next_state, _, _ = apply(paid, distinct)
    assert next_state.reserve == (20, 1)
    material = json.loads(json.dumps(serialize_native_b0(next_state)))
    restored = restore_native_b0(material, expected_binding=BINDING, authority=TestAuthority())
    assert restored == next_state
    with pytest.raises(NativeB0Conflict, match="already settled"):
        apply(restored, replace(duplicate, amount=(1, 1)))


def test_open_reservation_is_exclusive_for_obligation_stage():
    reserve = request("reserve", (2, 1), "hold", "one")
    held, receipt, _ = apply(origin(), reserve)
    with pytest.raises(NativeB0Error, match="reservation unavailable"):
        apply(held, replace(request("reserve", (2, 1), "other-hold", "two"),
                            attempt_id="astra:attempt:other"))
    with pytest.raises(NativeB0Error, match="existing reservation"):
        apply(held, request("settle", (2, 1), "bypass"))
    paid, _, _ = apply(held, request("settle", (2, 1), "pay", "one"))
    assert paid.reserve == paid.available == (22, 1)
    assert apply(paid, reserve) == (paid, receipt, True)
    with pytest.raises(NativeB0Error, match="already settled"):
        apply(paid, request("reserve", (2, 1), "late-hold", "three"))
    cancelled, _, _ = apply(held, request("cancel", (0, 1), "cancel", "one"))
    renewed, _, _ = apply(cancelled, request("reserve", (2, 1), "new-hold", "two"))
    assert renewed.reserve == (24, 1) and renewed.available == (22, 1)
    paid, _, _ = apply(renewed, request("settle", (2, 1), "pay", "two"))
    assert paid.reserve == paid.available == (22, 1)


def test_distinct_stages_can_hold_and_settle_independently():
    held, _, _ = apply(origin(), request("reserve", (2, 1), "hold", "one"))
    other = replace(request("reserve", (3, 2), "other-hold", "two"),
                    stage_id="astra:stage:two")
    both, _, _ = apply(held, other)
    assert both.reserve == (24, 1) and both.available == (41, 2)
    partial, _, _ = apply(both, request("settle", (2, 1), "pay", "one"))
    assert partial.reserve == (22, 1) and partial.available == (41, 2)
    paid, _, _ = apply(partial, replace(other, command_id="astra:command:other-pay",
                                        operation="settle"))
    assert paid.reserve == paid.available == (41, 2)
    material = json.loads(json.dumps(serialize_native_b0(paid)))
    assert restore_native_b0(material, expected_binding=BINDING, authority=TestAuthority()) == paid


def test_replay_refuses_duplicate_stage_before_requesting_another_authorization():
    class SinglePayment(TestAuthority):
        def authorize(self, state, request):
            assert not state.transitions, "duplicate stage reached the source authority"
            return super().authorize(state, request)

    first = request("settle", (2, 1), "first")
    paid, _, _ = apply(origin(), first)
    material = json.loads(json.dumps(serialize_native_b0(paid)))
    duplicate = replace(first, command_id="astra:command:other", attempt_id="astra:attempt:other")
    material["transitions"].append({"request": duplicate.material(), "receipt": {}})
    with pytest.raises(NativeB0Error):
        restore_native_b0(material, expected_binding=BINDING, authority=SinglePayment())
