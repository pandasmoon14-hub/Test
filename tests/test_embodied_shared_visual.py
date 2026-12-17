"""Actual local AFQR20 observations with isolated fitting/source/grant authorities.

The positive composition also requires the separate #601 competency owner.
These tests do not admit a B0 source to a canonical organism.
"""
from dataclasses import replace
from fractions import Fraction as F

import pytest

from astra_runtime.domain.native_shared_sense import (
    Consent, Contact, Control, Endpoint, LinkInputs, Metric, OpenLink, SenseHistory, stage_open,
)
from astra_runtime.domain.persistent_world_logical_time import (
    create_qualified_world1_time, digest_persistent_world_logical_time_state,
)
from astra_runtime.domain.persistent_world_native_b0 import B0Admission, B0SourceBinding
from astra_runtime.domain.persistent_world_runtime_composition import (
    digest_persistent_world_runtime_composition as root_digest,
    replace_persistent_world_runtime_logical_time_state,
    replace_persistent_world_runtime_native_conditioning,
)
from astra_runtime.domain.persistent_world_world_advancement import (
    admit_world1_conditioning_source, advance_qualified_world1_time,
)
from astra_runtime.kernel.command_envelope import create_command_envelope
from astra_runtime.myravant_actor_application import ActorApplication
from astra_runtime.myravant_actor_knowledge import (
    produce_shared_visual_delivery, shared_visual_delivery_evidence, replay_shared_visual_delivery,
)
from astra_runtime.myravant_tarrow import identity


class StockAuthority:
    def __init__(self, binding):
        self.binding = binding

    def verify_admission(self, binding, receipt_id):
        if binding != self.binding or receipt_id != "astra:receipt:test-source":
            raise ValueError("unverified test source")
        return B0Admission(binding, receipt_id, (10, 1), (10, 1))

    def authorize(self, state, request):
        if request.operation != "settle" or request.amount != (2, 1):
            raise ValueError("invalid test payment")
        return "astra:receipt:paid-" + request.command_id.split(":")[-1]


class TimeAuthority:
    def qualify_world(self, *, state, command):
        from astra_runtime.domain.persistent_world_logical_time import QualifiedTemporalEvidence
        return QualifiedTemporalEvidence(campaign_id=state.logical_time_state.campaign_id,
            actor_id=command.source_actor_id, procedure_id=command.payload["procedure_id"],
            provider_version="test-v1",
            pre_time_digest=digest_persistent_world_logical_time_state(state.logical_time_state),
            owner_state_digest=root_digest(state), source_receipt_id="astra:receipt:time-source",
            maximum_si=(20, 1), zero_duration_allowed=True)


class FittingOwners:
    """Isolated stand-ins for the still-unbound fitting and spatial producers."""
    def __init__(self, source, receiver):
        self.ends = {"a": Endpoint("a", source, "port-a", "fit-a", "visual"),
                     "b": Endpoint("b", receiver, "port-b", "fit-b", "visual")}
        self.grants = {"ca": Consent("ca", source, receiver, "visual", F(0), None),
                       "cb": Consent("cb", receiver, source, "visual", F(0), None)}
        self.c = Contact("contact", "port-a", "port-b", F(0), F(8))
        self.m = Metric("metric", source, receiver, F(4), F(30))
        self.k = Control("control", receiver, "shared-sense", 1, ())

    def endpoint(self, identity): return self.ends.get(identity)
    def consent(self, identity): return self.grants.get(identity)
    def contact(self, identity): return self.c if identity == self.c.receipt else None
    def metric(self, identity): return self.m if identity == self.m.receipt else None
    def control(self, identity): return self.k if identity == self.k.receipt else None
    def capture(self, identity): return None


def tick(app, actor, name, seconds):
    root = app.runtime_state
    command = create_command_envelope("astra:command:" + name, "qualified_elapsed", actor,
        {"procedure_id": "dec599-conditioning-v1", "requested_si": [seconds, 1]})
    result = advance_qualified_world1_time(state=root, command=command,
        expected_time_digest=digest_persistent_world_logical_time_state(root.logical_time_state),
        provider=TimeAuthority())
    app._runtime_state = result.state
    return result.time_receipt.receipt_id


def setup():
    app = ActorApplication.new()
    receiver, source = app.fixture.player_entity_id, identity("oren")
    root = replace_persistent_world_runtime_logical_time_state(state=app.runtime_state,
        logical_time_state=create_qualified_world1_time(campaign_id=app.fixture.campaign_id))
    binding = B0SourceBinding(app.fixture.campaign_id, receiver, "astra:component:test-well",
                              "astra:constitution:test", "test-v1")
    authority = StockAuthority(binding)
    app._runtime_state = admit_world1_conditioning_source(state=root, binding=binding,
        receipt_id="astra:receipt:test-source", stock_authority=authority)
    owners = FittingOwners(source, receiver)
    inputs = LinkInputs(binding.campaign_id, "link", source, receiver, "a", "b",
                        "ca", "cb", "contact", "metric", "control")
    boundary = tick(app, receiver, "pair", 4)
    opening = OpenLink("astra:command:open", "astra:coverage:first", "astra:attempt:open",
                       boundary, inputs, F(0))
    group = app.runtime_state.native_conditioning[0]
    history, stock, _, _ = stage_open(history=SenseHistory(), stock=group.stock, event=opening,
        clock=app.runtime_state.logical_time_state, owners=owners, stock_authority=authority)
    app._runtime_state = replace_persistent_world_runtime_native_conditioning(
        state=app.runtime_state, groups=(replace(group, stock=stock),))
    boundary = tick(app, receiver, "receive", 4)
    owners.m = replace(owners.m, at=F(8))
    owners.k = replace(owners.k, occupied=("link",))
    return app, history, stock, owners, inputs, boundary, opening


def test_hidden_source_target_refuses_before_grant_and_preserves_state():
    app, history, stock, owners, inputs, boundary, opening = setup()
    before = app.authoritative_digest()
    with pytest.raises(ValueError, match="no current qualified observation"):
        produce_shared_visual_delivery(app=app, expected_digest=before, history=history,
            stock=stock, owners=owners, grant_authority=None, command="astra:command:hidden",
            boundary=boundary, coverage=opening.coverage, inputs=inputs,
            target=identity("barrier-cord"), facet="placement")
    assert app.authoritative_digest() == before


def test_actual_observation_and_interpretation_with_scoped_grant():
    from astra_runtime.domain import persistent_world_native_competency as competency
    from tests.test_native_shared_sense_acquisition import Journal
    app, history, stock, owners, inputs, boundary, opening = setup()
    journal = Journal(inputs.receiver)
    semantic = {"method", "unit", "purpose", "criterion", "result"}
    tables = {}
    for name, entries in journal.tables.items():
        tables[name] = {}
        for key, row in entries.items():
            values = {}
            for field, value in vars(row).items():
                if field in semantic:
                    continue
                if type(value) is str:
                    values[field] = inputs.campaign if value == "world" else (
                        inputs.receiver if value == inputs.receiver else "astra:test:" + value)
                elif type(value) is tuple:
                    values[field] = tuple("astra:test:" + x for x in value)
            tables[name]["astra:test:" + key] = replace(row, **values)

    class GrantEvidence:
        def __getattr__(self, name):
            if name in tables:
                return tables[name].get
            raise AttributeError(name)

        def resolve(self, request):
            return self, "astra:receipt:grant-authority"

    initial = competency.create_native_competency(campaign_id=inputs.campaign, actor_id=inputs.receiver)
    request = competency.CompetencyRequest("astra:command:grant", inputs.campaign, inputs.receiver,
        root_digest(app.runtime_state), ("astra:test:s0", "astra:test:s1"),
        ("astra:test:t0", "astra:test:t1", "astra:test:t2"))
    grant, _, _ = competency.commit_native_competency(state=initial, request=request,
        expected_digest=initial.digest(), authority=GrantEvidence())

    class GrantResolver:
        def resolve_visual_grant(self, *, root, root_digest: str, campaign, actor):
            from astra_runtime.domain.persistent_world_runtime_composition import (
                digest_persistent_world_runtime_composition,
            )
            if root_digest != digest_persistent_world_runtime_composition(root):
                raise ValueError("foreign root")
            if (campaign, actor) != (grant.campaign_id, grant.actor_id):
                raise ValueError("foreign grant")
            return grant

    args = dict(app=app, expected_digest=app.authoritative_digest(), history=history, stock=stock,
        owners=owners, grant_authority=GrantResolver(), command="astra:command:receive",
        boundary=boundary, coverage=opening.coverage, inputs=inputs,
        target=identity("repair-board"), facet="placement")
    evidence, links, record, retry = produce_shared_visual_delivery(**args)
    assert not retry and record.reception
    source = next(e for e in evidence.events if e.actor_id == inputs.source and e.facet == "placement")
    receiver = next(e for e in evidence.events if e.actor_id == inputs.receiver and e.facet == "placement")
    assert source.value == receiver.value and receiver.source_event_id == source.event_id
    assert source.target_id == receiver.target_id == identity("repair-board")
    assert not app.evidence_state.events  # staged until the grouped owner installs
    proof = shared_visual_delivery_evidence(pre_digest=args["expected_digest"],
        evidence=evidence, record=record, target=args["target"], facet=args["facet"])
    restored, restored_links = replay_shared_visual_delivery(proof, app=app, history=history,
        stock=stock, owners=owners, grant_authority=args["grant_authority"])
    assert (restored, restored_links) == (evidence, links)
    import copy
    damaged = copy.deepcopy(proof)
    damaged["receiver"]["value"] = "fabricated"
    with pytest.raises(ValueError, match="does not reproduce"):
        replay_shared_visual_delivery(damaged, app=app, history=history, stock=stock,
            owners=owners, grant_authority=args["grant_authority"])
    app.evidence_state = evidence
    args.update(history=links, expected_digest=app.authoritative_digest())
    same, _, _, retry = produce_shared_visual_delivery(**args)
    assert retry and same == evidence
    with pytest.raises(ValueError, match="conflicting"):
        produce_shared_visual_delivery(**{**args, "facet": "moisture"})
