"""KOE-FIT owner transitions over real custody, time and posture reducers.

The geometry, assay and allocation authorities are isolated test profiles.
They supply no production constitution or biological allocation.
"""
from copy import copy
from dataclasses import replace

import pytest

from astra_runtime import myravant_posture as fit
from astra_runtime.domain import persistent_world_actor_evidence as evidence
from astra_runtime.domain.persistent_world_logical_time import (
    create_qualified_world1_time, digest_persistent_world_logical_time_state,
)
from astra_runtime.domain.persistent_world_runtime_composition import (
    digest_persistent_world_runtime_composition as root_digest,
    replace_persistent_world_runtime_logical_time_state,
)
from astra_runtime.domain.persistent_world_world_advancement import advance_qualified_world1_time
from astra_runtime.kernel.command_envelope import create_command_envelope
from astra_runtime.myravant_actor_application import ActorApplication
from astra_runtime.myravant_tarrow import identity


class TimeAuthority:
    def qualify_world(self, *, state, command):
        from astra_runtime.domain.persistent_world_logical_time import QualifiedTemporalEvidence
        return QualifiedTemporalEvidence(campaign_id=state.logical_time_state.campaign_id,
            actor_id=command.source_actor_id, procedure_id=command.payload["procedure_id"],
            provider_version="test-fit-v1",
            pre_time_digest=digest_persistent_world_logical_time_state(state.logical_time_state),
            owner_state_digest=root_digest(state), source_receipt_id="astra:receipt:test-time",
            maximum_si=(20, 1), zero_duration_allowed=True)


def tick(app, actor, name, duration):
    root = app.runtime_state
    command = create_command_envelope("astra:command:" + name, "qualified_elapsed", actor,
        {"procedure_id": "test-visual-fitting-v1", "requested_si": [duration, 1]})
    result = advance_qualified_world1_time(state=root, command=command,
        expected_time_digest=digest_persistent_world_logical_time_state(root.logical_time_state),
        provider=TimeAuthority())
    app._runtime_state = result.state
    return result.time_receipt.receipt_id


def vector(x, y, z):
    return ((x, 1), (y, 1), (z, 1))


class FitAuthority:
    def __init__(self, definition, posture):
        self.d, self.p = definition, posture
        self.condition = "astra:condition:good"
        self.aligned = True
        self.allocations, self.assays = {}, {}

    def definition(self, app, identity):
        return self.d if identity == self.d.identity else None

    def posture(self, app, actor):
        return self.p if actor == self.d.actor else None

    def geometry(self, app, definition, configuration_receipt):
        return fit.VisualFitGeometry("astra:geometry:measured", definition.actor, definition.port,
            definition.component, definition.component_port, configuration_receipt, self.condition,
            "astra:frame:local", vector(1, 0, 0), vector(1 if self.aligned else 2, 0, 0),
            vector(1, 0, 0), vector(-1, 0, 0))

    def qualify_work(self, app, definition, event, time_receipt):
        if event.receipt_id != time_receipt.receipt.receipt_id:
            raise ValueError("foreign work")
        return "astra:receipt:qualified-work"

    def allocation(self, app, attachment):
        return self.allocations.get(attachment)

    def assay(self, app, receipt):
        return self.assays.get(receipt)


def setup():
    app = ActorApplication.new()
    actor, component = app.fixture.player_entity_id, identity("lamp")
    result = app.pickup("Shuttered Service Lamp")
    assert result.authoritative_changed
    app._runtime_state = replace_persistent_world_runtime_logical_time_state(state=app.runtime_state,
        logical_time_state=create_qualified_world1_time(campaign_id=app.fixture.campaign_id))
    profile = fit.PostureProfile(actor_id=actor, profile_id="astra:profile:test-body",
        version=1, configurations=("supported",), places=(app._actor_place_id(actor),))
    posture, event = fit.execute_posture(state=fit.PostureState(), profile=profile,
        command_id="terminal-posture-000001", actor_id=actor, configuration="supported",
        place_id=app._actor_place_id(actor), representation_digest=app.representation_digest(),
        movement_count=len(app.state.committed_transitions), logical_step=0,
        expected_pre_digest=fit.digest_posture(fit.PostureState()))
    d = fit.VisualFitDefinition("astra:definition:visual", "test-v1", actor, "astra:port:body",
        component, "astra:port:component", "supported", "test-visual-fitting-v1",
        (5, 1), "test-response", (9, 10), (11, 10), "coincident-opposed-v1")
    authority = FitAuthority(d, posture)
    work_time = tick(app, actor, "work", 5)
    tick(app, actor, "attach-boundary", 0)
    work = evidence.EvidenceEvent("astra:work:fit", actor, "performed", actor, component,
        "activity", ("visual-fit", component, d.port), 1, work_time, "test-supported-work")
    app.evidence_state = evidence.record(app.evidence_state, work, qualified=True)
    boundary = max(app.runtime_state.logical_time_state.committed_transitions, key=lambda t: t.receipt.post_position).receipt.receipt_id
    args = dict(app=app, history=fit.VisualFitHistory(), command="astra:command:attach",
        definition_id=d.identity, work_event_id=work.event_id, work_time_id=work_time,
        boundary=boundary, expected_digest=fit.visual_fit_digest(fit.VisualFitHistory()),
        expected_world_digest=app.authoritative_digest(), authority=authority)
    return app, authority, args


def test_fitting_requires_actual_work_geometry_custody_and_separate_assay():
    app, authority, args = setup()
    authority.aligned = False
    with pytest.raises(fit.PostureError, match="geometry"):
        fit.stage_visual_attachment(**args)
    authority.aligned = True
    with pytest.raises(fit.PostureError, match="supported fitting work"):
        fit.stage_visual_attachment(**{**args, "work_event_id": "astra:work:missing"})
    history, attachment, retry = fit.stage_visual_attachment(**args)
    assert not retry and fit.qualified_visual_endpoint(app=app, history=history,
        attachment=attachment.receipt, authority=authority) is None
    assert fit.stage_visual_attachment(**args)[2] is False
    with pytest.raises(fit.PostureError, match="already allocated"):
        fit.stage_visual_attachment(**{**args, "history": history,
            "expected_digest": fit.visual_fit_digest(history), "command": "astra:command:duplicate"})

    before_assay = copy(app)
    before_attach = copy(app)
    # Preserve the actual prior time root for attachment replay.
    before_attach._runtime_state = app.runtime_state
    boundary = tick(app, authority.d.actor, "assay", 1)
    assay = fit.VisualFitAssay("astra:assay:measured", attachment.receipt, authority.d.actor,
        authority.d.port, authority.d.component, authority.condition, "test-response", (1, 1), boundary)
    authority.assays[assay.receipt] = assay
    assay_args = dict(app=app, history=history, attachment=attachment.receipt, assay_id=assay.receipt,
        command="astra:command:assay", expected_digest=fit.visual_fit_digest(history),
        expected_world_digest=app.authoritative_digest(), authority=authority)
    with pytest.raises(fit.PostureError, match="allocation"):
        fit.stage_visual_fit_assay(**assay_args)
    authority.allocations[attachment.receipt] = fit.VisualFitAllocation("astra:allocation:actual",
        attachment.receipt, attachment.actor, attachment.port, attachment.component, attachment.custody_receipt)
    authority.assays[assay.receipt] = replace(assay, response=(2, 1))
    with pytest.raises(fit.PostureError, match="outside"):
        fit.stage_visual_fit_assay(**assay_args)
    authority.assays[assay.receipt] = assay
    history, _, _ = fit.stage_visual_fit_assay(**assay_args)
    endpoint = fit.qualified_visual_endpoint(app=app, history=history, attachment=attachment.receipt,
                                            authority=authority)
    assert endpoint.actor == authority.d.actor and endpoint.fitting == assay.receipt
    from astra_runtime.myravant_actor_knowledge import EmbodiedVisualOwners
    from astra_runtime.domain.persistent_world_actor_participation import VisualConsentHistory
    owners = EmbodiedVisualOwners(app=app, fits=history, consent=VisualConsentHistory(),
        fit_authority=authority, spatial_control=None, link="astra:link:test")
    assert owners.endpoint(attachment.receipt) == endpoint
    assert owners.consent("astra:consent:missing") is None
    original_definition = authority.d
    authority.d = replace(authority.d, minimum_work_si=(1, 1))
    assert owners.endpoint(attachment.receipt) is None
    authority.d = original_definition
    authority.condition = "astra:condition:damaged"
    assert fit.qualified_visual_endpoint(app=app, history=history, attachment=attachment.receipt,
                                         authority=authority) is None
    assert history.attachments[0].assay == assay.receipt  # historical evidence retained
    authority.condition = "astra:condition:good"
    restored = fit.restore_visual_fit(fit.serialize_visual_fit(history),
        app_at={"astra:command:attach": before_attach, "astra:command:assay": app}.__getitem__,
        authority_at=lambda _: authority)
    assert restored == history
    material = fit.serialize_visual_fit(history)
    material["attachments"][0]["condition"] = "astra:condition:forged"
    with pytest.raises(fit.PostureError, match="does not reproduce"):
        fit.restore_visual_fit(material, app_at={"astra:command:attach": before_attach,
            "astra:command:assay": app}.__getitem__, authority_at=lambda _: authority)
