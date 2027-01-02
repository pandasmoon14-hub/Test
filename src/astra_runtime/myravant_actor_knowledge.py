"""Shared player/NPC lawful evidence admission and local communication routes.

This adapter consumes existing spatial and sensing qualifications. Its private
history records what was admitted then; reports never refresh from world truth.
"""
from hashlib import sha256
import json
from astra_runtime.domain import persistent_world_actor_evidence as evidence
from astra_runtime.domain.persistent_world_material import placement

FACETS = frozenset(('residue', 'moisture', 'placement', 'assembly', 'trace', 'activity'))


def _identity(parts):
    return 'actor-evidence-' + sha256(json.dumps(parts, sort_keys=True, default=str).encode()).hexdigest()[:32]


def _lit(app, actor_id):
    place = app._actor_place_id(actor_id)
    return (app.fixture.ambient_visual_condition_for(place) == 'sufficient'
            or app._actor_local_light_available(actor_id))


def _visible_assembly(app, actor, assembly):
    members = (assembly.left, assembly.right, assembly.fastener)
    if not all(app._visible_for_actor(actor, member) for member in members):
        return None
    joined = any((c.left, c.right, c.fastener, c.method) == (*members, assembly.method)
                 for c in getattr(app, 'connections', ()))
    supports = ((assembly.left, assembly.support_left),)
    if assembly.support_right:
        supports += ((assembly.right, assembly.support_right),)
    supported = all(placement(app.state.representation, child).relation_type == 'supported_by'
                    and placement(app.state.representation, child).object_entity_id == support
                    for child, support in supports)
    return assembly.name, 'joined' if joined and supported else 'separate'


def observed_assembly(app, actor, assembly, anchor):
    """Project a currently visible assembly from its admitted work position."""
    if (app._actor_place_id(actor) != assembly.place or not _lit(app, actor)
            or not app._visible_for_actor(actor, anchor)):
        return None
    return _visible_assembly(app, actor, assembly)


def report_source(state, actor, target, facet, *, kind=None, scope=None):
    if scope is None:
        return evidence.latest(state, actor, target, facet, kind=kind)
    name, anchor, place = scope
    anchor_receipts = {e.receipt_id for e in state.events
                       if (e.actor_id, e.kind, e.target_id, e.facet, e.value)
                       == (actor, 'witnessed', anchor, 'placement', ('located_at', place))}
    return next((e for e in reversed(state.events)
                 if (e.actor_id, e.kind, e.target_id, e.facet)
                 == (actor, 'witnessed', target, 'assembly')
                 and e.receipt_id in anchor_receipts
                 and e.value in ((name, 'joined'), (name, 'separate'))), None)


def observe(app, state, actor_id, receipt_id, tick):
    """Admit only declared facets of objects visible to this actor now."""
    app._actor_place_id(actor_id)
    # Carried-object reach alone does not prove visual access in darkness.
    if not _lit(app, actor_id):
        return state
    water = dict(app.water_state.water)
    adhered = dict(app.water_state.adhered)
    suspended = dict(app.water_state.suspended)
    deposits = dict(app.environment_state.deposits)
    admitted = []
    for presentation in app.fixture.object_presentations:
        obj = presentation.entity_id
        if not app._visible_for_actor(actor_id, obj):
            continue
        facets = []
        if obj in water:
            facets.append(('moisture', 'wet' if water[obj] else 'dry'))
        if obj in adhered or obj in deposits or obj in suspended:
            facets.append(('residue', 'present' if adhered.get(obj, 0) + deposits.get(obj, 0) + suspended.get(obj, 0) else 'clear'))
        relation = placement(app.state.representation, obj)
        # Do not expose a hidden carrier, container or support identity.
        if relation.relation_type == 'located_at' or relation.object_entity_id == actor_id or app._visible_for_actor(actor_id, relation.object_entity_id):
            facets.append(('placement', (relation.relation_type, relation.object_entity_id)))
        for assembly in app.fixture.assemblies:
            if obj == assembly.left:
                value = _visible_assembly(app, actor_id, assembly)
                if value is not None:
                    facets.append(('assembly', value))
        traces = tuple(sorted({trace.kind for trace in app.environment_state.traces if trace.subject == obj}))
        if traces:
            facets.append(('trace', traces))
        for facet, value in facets:
            event = evidence.EvidenceEvent(_identity((actor_id, obj, facet, value, receipt_id, tick)),
                actor_id, 'witnessed', actor_id, obj, facet, value, tick, receipt_id,
                'local-visible-object-and-declared-facet')
            admitted.append(event)
    return evidence.record_many(state, tuple(admitted), qualified=True)


def performed(state, actor_id, target_id, facet, value, receipt_id, tick):
    """Admit caller-owned committed performance, never another actor's action."""
    if facet not in FACETS:
        raise ValueError('facet is outside the admitted actor-evidence profile')
    event = evidence.EvidenceEvent(_identity((actor_id, 'performed', target_id, facet, value, receipt_id, tick)),
        actor_id, 'performed', actor_id, target_id, facet, value, tick, receipt_id,
        'actor-owned-committed-contribution')
    return evidence.record(state, event, qualified=True)


def communication_route(app, speaker, listener, communication_class):
    """Qualify this package's declared local visual communication route only."""
    try:
        return (speaker != listener
            and communication_class in app.actor_profile(speaker).communication_classes
            and communication_class in app.actor_profile(listener).communication_classes
            and app._actor_place_id(speaker) == app._actor_place_id(listener)
            and _lit(app, speaker) and _lit(app, listener)
            and placement(app.state.representation, speaker).relation_type == 'located_at'
            and placement(app.state.representation, listener).relation_type == 'located_at')
    except (ValueError, AttributeError):
        return False


def report(state, speaker, listener, target_id, facet, receipt_id, tick, *, qualified, kind=None, scope=None):
    """Transfer historical evidence with explicit attribution, never live refresh.

    The reported value includes its original observation tick and evidence kind;
    the event tick records delivery. The retained source remains the speaker.
    """
    if type(qualified) is not bool or not qualified:
        raise ValueError('local communication must be explicitly qualified')
    if facet not in FACETS:
        raise ValueError('facet is outside the admitted actor-evidence profile')
    original = report_source(state, speaker, target_id, facet, kind=kind, scope=scope)
    if original is None:
        return state
    qualification = 'qualified-local-delivery' if scope is None else f'qualified-local-delivery-at:{scope[2]}|{original.receipt_id}'
    event = evidence.EvidenceEvent(_identity((speaker, listener, target_id, facet, receipt_id, tick)),
        listener, 'reported', speaker, target_id, facet, original.value, tick, receipt_id,
        qualification, origin_tick=original.origin_tick if original.origin_tick is not None else original.tick,
        source_event_id=original.event_id)
    return evidence.record(state, event, qualified=True)


def produce_shared_visual_delivery(*, app, expected_digest, history, stock, owners,
                                   grant_authority, command, boundary, coverage,
                                   inputs, target, facet):
    """Prepare actual AFQR20 observation and AFQR10 interpretation for WORLD-1.

    The application must be an actor-evidence owner at the current qualified
    boundary. The caller installs the returned evidence and link history together.
    The grant authority resolves the actual #601 owner at this world root.
    """
    from astra_runtime.domain.native_shared_sense import Capture, ReceiveLink, stage_receive
    from astra_runtime.domain.persistent_world_native_b0 import _hash, _id
    from astra_runtime.domain.persistent_world_native_conditioning import _time_boundary
    from astra_runtime.kernel.record_identity import build_record_id
    from astra_runtime.domain.persistent_world_runtime_composition import (
        digest_persistent_world_runtime_composition,
    )

    _id(command)
    _id(boundary)
    _id(coverage)
    _id(target)
    if facet not in FACETS or not hasattr(app, "evidence_state"):
        raise ValueError("actor evidence owner or supported visual facet unavailable")
    if app.authoritative_digest() != expected_digest:
        raise ValueError("stale visual world")
    root = app.runtime_state
    clock = root.logical_time_state
    if not any(g.stock == stock for g in root.native_conditioning):
        raise ValueError("shared stock is not installed at this root")
    t = _time_boundary(clock, boundary, inputs.campaign)
    from fractions import Fraction
    at = Fraction(*t.state_delta.payload["to_si"])
    capture_id = build_record_id("visual_capture", _hash(
        [command, inputs.campaign, inputs.source, inputs.source_endpoint, target, facet])[:28])
    delivery_id = build_record_id("visual_delivery", _hash(
        [command, coverage, capture_id, inputs.receiver])[:28])
    event = ReceiveLink(command, boundary, coverage, capture_id, inputs)
    for record in history.records:
        if record.event.command == command:
            if record.event != event:
                raise ValueError("conflicting visual delivery command")
            source_events = [e for e in app.evidence_state.events
                             if (e.receipt_id, e.actor_id, e.target_id, e.facet, e.kind)
                             == (capture_id, inputs.source, target, facet, "witnessed")]
            delivered = [e for e in app.evidence_state.events
                         if (e.receipt_id, e.actor_id, e.target_id, e.facet, e.kind)
                         == (delivery_id, inputs.receiver, target, facet, "witnessed")]
            if (len(source_events) != 1 or len(delivered) != 1
                    or delivered[0].source_event_id != source_events[0].event_id):
                raise ValueError("partial visual delivery group")
            return app.evidence_state, history, record, True
    if t.receipt.post_position != clock.logical_position:
        raise ValueError("visual delivery requires current boundary")

    # Only a current, actor-local AFQR20 observation can produce the capture.
    endpoint = owners.endpoint(inputs.source_endpoint)
    if endpoint is None or (endpoint.receipt, endpoint.actor, endpoint.stream) != (
            inputs.source_endpoint, inputs.source, "visual") or not endpoint.fitting:
        raise ValueError("source visual fitting unavailable")
    observed = observe(app, app.evidence_state, inputs.source, capture_id, clock.logical_position)
    matches = [e for e in observed.events if (e.actor_id, e.kind, e.target_id, e.facet, e.receipt_id)
               == (inputs.source, "witnessed", target, facet, capture_id)]
    if len(matches) != 1:
        raise ValueError("source has no current qualified observation")
    source_event = matches[0]
    # The existing AFQR10 owner retains only the selected source observation.
    from astra_runtime.domain import persistent_world_actor_evidence as evidence_module
    candidate = evidence_module.record(app.evidence_state, source_event, qualified=True)

    class ObservedOwners:
        def __getattr__(self, name):
            return getattr(owners, name)

        def capture(self, identity):
            if identity != capture_id:
                return None
            return Capture(capture_id, inputs.campaign, inputs.source,
                           inputs.source_endpoint, "visual", at)

    bound = ObservedOwners()
    # The resolver must authenticate the committed competency against this root.
    # Its result is checked as the actual bounded competency owner type.
    from astra_runtime.domain.persistent_world_native_competency import NativeCompetencyState
    grant = grant_authority.resolve_visual_grant(
        root=root, root_digest=digest_persistent_world_runtime_composition(root),
        campaign=inputs.campaign, actor=inputs.receiver)
    if (not isinstance(grant, NativeCompetencyState) or grant.receipt is None
            or (grant.campaign_id, grant.actor_id) != (inputs.campaign, inputs.receiver)
            or (grant.receipt.request.campaign_id, grant.receipt.request.actor_id)
               != (inputs.campaign, inputs.receiver)):
        raise ValueError("receiver lacks committed visual competency")

    links, record, retry = stage_receive(history=history, stock=stock, event=event,
        clock=clock, owners=bound)
    if retry:
        raise ValueError("partial visual delivery")
    interpreted = evidence_module.EvidenceEvent(
        event_id=build_record_id("visual_interpretation", _hash([delivery_id, source_event.event_id])[:28]),
        actor_id=inputs.receiver, kind="witnessed", source_actor_id=inputs.receiver,
        target_id=target, facet=facet, value=source_event.value,
        tick=clock.logical_position, receipt_id=delivery_id,
        qualification="qualified-shared-sense-visual-interpretation|" + capture_id,
        origin_tick=source_event.tick, source_event_id=source_event.event_id)
    candidate = evidence_module.record(candidate, interpreted, qualified=True)
    return candidate, links, record, False


def shared_visual_delivery_evidence(*, pre_digest, evidence, record, target, facet):
    """Export a replay component for the grouped owner checkpoint."""
    from dataclasses import asdict
    from astra_runtime.domain.native_shared_sense import ReceiveLink
    event = record.event
    if not isinstance(event, ReceiveLink):
        raise ValueError("visual reception record required")
    source = [e for e in evidence.events if e.receipt_id == event.capture
              and (e.actor_id, e.target_id, e.facet) == (event.inputs.source, target, facet)]
    receiver = [e for e in evidence.events if source and e.source_event_id == source[0].event_id
                and (e.actor_id, e.target_id, e.facet) == (event.inputs.receiver, target, facet)]
    if len(source) != 1 or len(receiver) != 1:
        raise ValueError("visual evidence is incomplete or ambiguous")
    return {"profile": "dec599-visual-evidence-v1", "pre_digest": pre_digest,
            "request": asdict(event), "target": target, "facet": facet,
            "source": asdict(source[0]), "receiver": asdict(receiver[0])}


def replay_shared_visual_delivery(material, *, app, history, stock, owners, grant_authority):
    """Reexecute against the original qualified world and evidence owners.

    WORLD-1 must provide the durable historical prior root and install the
    resulting evidence and link state together. A final snapshot is insufficient.
    """
    from astra_runtime.domain.native_shared_sense import LinkInputs
    try:
        if material["profile"] != "dec599-visual-evidence-v1":
            raise ValueError("incompatible visual evidence profile")
        request = material["request"]
        inputs = LinkInputs(**request["inputs"])
        evidence, links, record, retry = produce_shared_visual_delivery(
            app=app, expected_digest=material["pre_digest"], history=history, stock=stock,
            owners=owners, grant_authority=grant_authority, command=request["command"],
            boundary=request["boundary"], coverage=request["coverage"], inputs=inputs,
            target=material["target"], facet=material["facet"])
        if retry:
            raise ValueError("visual replay requires the prior owner root")
        rebuilt = shared_visual_delivery_evidence(pre_digest=material["pre_digest"],
            evidence=evidence, record=record, target=material["target"], facet=material["facet"])
        if json.dumps(rebuilt, sort_keys=True) != json.dumps(material, sort_keys=True):
            raise ValueError("visual evidence does not reproduce")
        return evidence, links
    except (KeyError, TypeError, AttributeError) as exc:
        raise ValueError("invalid visual evidence checkpoint") from exc


class EmbodiedVisualOwners:
    """Resolve fitted endpoints and explicit consent for one Shared Sense link.

    Spatial and control evidence remains with its existing owner adapter.
    The histories must be installed by the enclosing WORLD-1 transaction.
    """
    def __init__(self, *, app, fits, consent, fit_authority, spatial_control, link):
        self.app = app
        self.fits = fits
        self.decisions = consent
        self.fit_authority = fit_authority
        self.spatial_control = spatial_control
        self.link = link

    def endpoint(self, receipt):
        from astra_runtime.myravant_posture import qualified_visual_endpoint
        return qualified_visual_endpoint(app=self.app, history=self.fits,
            attachment=receipt, authority=self.fit_authority)

    def consent(self, receipt):
        return self.decisions.consent(receipt, campaign=self.app.fixture.campaign_id, link=self.link)

    def contact(self, receipt):
        return self.spatial_control.contact(receipt)

    def metric(self, receipt):
        return self.spatial_control.metric(receipt)

    def control(self, receipt):
        return self.spatial_control.control(receipt)
