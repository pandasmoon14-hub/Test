"""Isolated journal contracts, not proof of installed production providers."""
from dataclasses import replace
import json

import pytest

from tests.test_native_shared_sense_acquisition import Journal
from astra_runtime.domain.persistent_world_native_competency import (
    CompetencyRequest, NativeCompetencyError, commit_native_competency,
    create_native_competency, restore_native_competency, serialize_native_competency,
)


def ident(value):
    return "astra:test:" + value


class Authority:
    def __init__(self):
        source = Journal()
        semantic = {"method", "unit", "purpose", "criterion", "result"}
        self.tables = {}
        for table, entries in source.tables.items():
            self.tables[table] = {}
            for key, entry in entries.items():
                values = {}
                for name, value in vars(entry).items():
                    if name in semantic:
                        continue
                    if type(value) is str:
                        values[name] = ident(value)
                    elif type(value) is tuple:
                        values[name] = tuple(ident(x) for x in value)
                self.tables[table][ident(key)] = replace(entry, **values)

    def __getattr__(self, name):
        if name in self.tables:
            return self.tables[name].get
        raise AttributeError(name)

    def resolve(self, request):
        if request.owner_root_digest != "a" * 64:
            raise ValueError("historical world root unavailable")
        return self, ident("authority")


def request():
    return CompetencyRequest(ident("command"), ident("world"), ident("learner"),
        "a" * 64, tuple(map(ident, ("s0", "s1"))), tuple(map(ident, ("t0", "t1", "t2"))))


def origin():
    return create_native_competency(campaign_id=ident("world"), actor_id=ident("learner"))


def apply(state, req, authority):
    return commit_native_competency(state=state, request=req, expected_digest=state.digest(), authority=authority)


def test_grant_exact_retry_and_restore():
    authority, initial, req = Authority(), origin(), request()
    granted, receipt, retry = apply(initial, req, authority)
    assert not retry and receipt.post_digest == granted.digest()
    assert receipt.evidence_ids == tuple(map(ident, ("assess2", "assess1", "assess0")))
    assert apply(granted, req, authority) == (granted, receipt, True)
    material = json.loads(json.dumps(serialize_native_competency(granted)))
    assert restore_native_competency(material, campaign_id=ident("world"),
        actor_id=ident("learner"), authority=authority) == granted
    material["receipt"]["evidence_ids"][0] = ident("forged")
    with pytest.raises(NativeCompetencyError):
        restore_native_competency(material, campaign_id=ident("world"),
            actor_id=ident("learner"), authority=authority)


def test_failed_trial_missing_session_and_foreign_evidence_refuse():
    authority = Authority()
    authority.tables["assessment"][ident("assess2")] = replace(authority.assessment(ident("assess2")), result="failed")
    with pytest.raises(NativeCompetencyError, match="three demonstrated"):
        apply(origin(), request(), authority)
    with pytest.raises(NativeCompetencyError, match="two completed"):
        apply(origin(), replace(request(), sessions=(ident("s0"),)), authority)
    authority = Authority()
    authority.tables["assessment"][ident("assess0")] = replace(authority.assessment(ident("assess0")), actor=ident("foreign"))
    with pytest.raises(ValueError, match="foreign assessment"):
        apply(origin(), request(), authority)


def test_stale_root_foreign_actor_and_double_grant_refuse():
    authority, initial, req = Authority(), origin(), request()
    with pytest.raises(NativeCompetencyError, match="foreign"):
        apply(initial, replace(req, actor_id=ident("other")), authority)
    with pytest.raises(ValueError, match="historical world root"):
        apply(initial, replace(req, owner_root_digest="b" * 64), authority)
    with pytest.raises(NativeCompetencyError, match="stale"):
        commit_native_competency(state=initial, request=req, expected_digest="stale", authority=authority)
    granted, _, _ = apply(initial, req, authority)
    with pytest.raises(NativeCompetencyError, match="already acquired"):
        apply(granted, replace(req, command_id=ident("other-command")), authority)


def test_restore_requalifies_historical_owner_evidence():
    authority, initial, req = Authority(), origin(), request()
    granted, _, _ = apply(initial, req, authority)
    material = json.loads(json.dumps(serialize_native_competency(granted)))
    authority.tables["payment"][ident("tp1")] = replace(
        authority.payment(ident("tp1")), payer=ident("foreign"))
    with pytest.raises(NativeCompetencyError, match="invalid competency checkpoint"):
        restore_native_competency(material, campaign_id=ident("world"),
            actor_id=ident("learner"), authority=authority)


def test_duplicate_evidence_and_mutated_receipt_cannot_grant():
    authority, initial, req = Authority(), origin(), request()
    with pytest.raises(NativeCompetencyError, match="distinct tuples"):
        apply(initial, replace(req, trials=(ident("t0"), ident("t0"), ident("t2"))), authority)
    granted, _, _ = apply(initial, req, authority)
    material = json.loads(json.dumps(serialize_native_competency(granted)))
    material["receipt"]["authority_receipt_id"] = ident("forged")
    with pytest.raises(NativeCompetencyError, match="invalid competency checkpoint"):
        restore_native_competency(material, campaign_id=ident("world"),
            actor_id=ident("learner"), authority=authority)
