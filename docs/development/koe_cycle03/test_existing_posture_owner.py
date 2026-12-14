"""Execute existing AFQR-16 owner, not a replacement or installed journey.
Pinned source at PR589 a433a44ef71b72644f26d0fac28dff6042331420.
The two test profiles and placement digest are declared synthetic inputs.
"""
import copy
from dataclasses import replace
import pytest
from astra_runtime.myravant_posture import (
    PostureState, PostureProfile, PostureError, execute_posture,
    digest_posture, serialize_posture, restore_posture,
)
from astra_runtime.kernel.record_identity import build_record_id

A = build_record_id('entity', 'probe-a')
B = build_record_id('entity', 'probe-b')
PLACE = build_record_id('entity', 'probe-place')
P = PostureProfile(actor_id=A, profile_id='probe-a', version=1,
                   configurations=('standing', 'four-point'), places=(PLACE,))
Q = PostureProfile(actor_id=B, profile_id='probe-b', version=1,
                   configurations=('supported', 'folded'), places=(PLACE,))


def args(state, profile, configuration, **overrides):
    result = dict(state=state, profile=profile,
                  command_id=f'terminal-posture-{len(state.events)+1:06d}',
                  actor_id=profile.actor_id, configuration=configuration,
                  place_id=PLACE, representation_digest='a'*64,
                  movement_count=0, logical_step=0,
                  expected_pre_digest=digest_posture(state))
    result.update(overrides)
    return result


def apply(state, profile, configuration, **overrides):
    return execute_posture(**args(state, profile, configuration, **overrides))


def test_existing_configuration_positive_and_restore():
    s = PostureState()
    t, e = apply(s, P, 'standing')
    u, f = apply(t, P, 'four-point')
    assert t.configuration == 'standing' and u.configuration == 'four-point'
    assert f.actor_id == A and f.before == 'standing' and f.after == 'four-point'
    assert f.logical_step == e.logical_step == 0
    assert f.movement_count == e.movement_count == 0
    assert e.receipt_id != f.receipt_id
    assert digest_posture(u) == f.post_digest
    assert restore_posture(serialize_posture(u), profile=P) == u


def test_exact_retry_no_duplicate_and_unchanged_no_event():
    s = PostureState()
    first = args(s, P, 'standing')
    t, e = execute_posture(**first)
    assert execute_posture(**{**first, 'state': t}) == (t, e)
    assert apply(t, P, 'standing') == (t, None)
    with pytest.raises(PostureError, match='reused for different intent'):
        execute_posture(**{**first, 'state': t, 'configuration': 'four-point'})


@pytest.mark.parametrize('bad', [
    {'actor_id': B}, {'configuration': 'folded'}, {'place_id': 'elsewhere'},
    {'representation_digest': 'not-a-digest'}, {'logical_step': -1},
])
def test_unqualified_inputs_refused(bad):
    a = args(PostureState(), P, 'standing')
    with pytest.raises(PostureError, match='not qualified'):
        execute_posture(**{**a, **bad})


def test_stale_state_refuses():
    s = PostureState()
    t, _ = apply(s, P, 'standing')
    with pytest.raises(PostureError, match='stale posture state'):
        apply(t, P, 'four-point', expected_pre_digest=digest_posture(s))


def test_actual_singleton_limit_cross_actor_rejected():
    t, _ = apply(PostureState(), P, 'standing')
    with pytest.raises(PostureError, match='profile or chronology changed'):
        apply(t, Q, 'supported')
    assert t.configuration == 'standing' and len(t.events) == 1


def test_separate_histories_reuse_command_id_not_safe_global_composition():
    a, e = apply(PostureState(), P, 'standing')
    b, f = apply(PostureState(), Q, 'supported')
    assert e.command_id == f.command_id == 'terminal-posture-000001'
    assert e.receipt_id != f.receipt_id and a.configuration != b.configuration
    with pytest.raises(PostureError, match='invalid posture history'):
        PostureState(a.events + b.events)
    with pytest.raises(PostureError, match='cannot replay'):
        restore_posture(serialize_posture(a), profile=Q)


def test_changed_profile_same_id_version_rejected():
    a, _ = apply(PostureState(), P, 'standing')
    changed = replace(P, configurations=('standing','four-point','other'))
    with pytest.raises(PostureError, match='profile or chronology changed'):
        apply(a, changed, 'four-point')
    with pytest.raises(PostureError, match='replay evidence differs'):
        restore_posture(serialize_posture(a), profile=changed)


def test_mutated_receipt_refused():
    a, _ = apply(PostureState(), P, 'standing')
    material = copy.deepcopy(serialize_posture(a))
    material['events'][0]['receipt_id'] = 'astra:posture_receipt:fake'
    with pytest.raises(PostureError, match='replay evidence differs'):
        restore_posture(material, profile=P)


def test_configuration_receipt_not_physical_fit():
    # Two declared synthetic digests accepted by the scoped owner. The caller
    # and checkpoint join must supply actual representation and opportunity;
    # these receipts alone establish no real support/load/clearance.
    s = PostureState()
    _, a = apply(s, P, 'four-point', representation_digest='a'*64)
    _, b = apply(s, P, 'four-point', representation_digest='b'*64)
    assert a.representation_digest != b.representation_digest
    assert a.receipt_id != b.receipt_id
    assert a.post_digest == b.post_digest
