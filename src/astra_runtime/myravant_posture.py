"""Approved #534: profile-scoped AFQR-16 configuration, not universal anatomy.

Profiles and opportunities are explicit noncanonical fixture inputs. Changing a
configuration neither moves an entity nor advances WORLD-2. AFQR-19 consumers
must separately qualify any consequence of the recorded configuration.
"""
from __future__ import annotations

import hashlib
import json
from dataclasses import asdict, dataclass

from astra_runtime.kernel.command_envelope import create_command_envelope
from astra_runtime.kernel.record_identity import build_record_id
from astra_runtime.kernel.state_delta import create_state_delta_envelope
from astra_runtime.kernel.transaction_preview import create_transaction_preview


class PostureError(ValueError):
    """Unsupported profile, opportunity, stale state, or replay evidence."""


def _digest(value):
    return hashlib.sha256(json.dumps(
        value, sort_keys=True, separators=(",", ":"), ensure_ascii=True,
        allow_nan=False,
    ).encode()).hexdigest()


def _text(value):
    return type(value) is str and bool(value.strip())


def _sha(value):
    return type(value) is str and len(value) == 64 and all(
        c in "0123456789abcdef" for c in value
    )


@dataclass(frozen=True, kw_only=True)
class PostureProfile:
    actor_id: str
    profile_id: str
    version: int
    configurations: tuple[str, ...]
    # AFQR-19 opportunity declarations, not inferred floor/support geometry.
    places: tuple[str, ...]

    def __post_init__(self):
        if (
            not _text(self.actor_id) or not _text(self.profile_id)
            or type(self.version) is not int or self.version < 1
            or type(self.configurations) is not tuple
            or not self.configurations
            or not all(_text(x) for x in self.configurations)
            or len(set(self.configurations)) != len(self.configurations)
            or type(self.places) is not tuple or not self.places
            or not all(_text(x) for x in self.places)
            or len(set(self.places)) != len(self.places)
        ):
            raise PostureError("invalid explicit posture profile")


@dataclass(frozen=True, kw_only=True)
class PostureMovementLicense:
    source_place_id: str
    direction: str
    method: str
    profile_id: str
    version: int
    configurations: tuple[str, ...]


@dataclass(frozen=True)
class PostureEvent:
    command_id: str
    actor_id: str
    profile_id: str
    profile_version: int
    profile_digest: str
    before: str | None
    after: str
    place_id: str
    representation_digest: str
    movement_count: int
    logical_step: int
    pre_digest: str
    post_digest: str
    fingerprint: str
    preview_id: str
    receipt_id: str
    state_delta_id: str


@dataclass(frozen=True)
class PostureState:
    events: tuple[PostureEvent, ...] = ()

    def __post_init__(self):
        if type(self.events) is not tuple or any(
            type(e) is not PostureEvent for e in self.events
        ) or len({e.command_id for e in self.events}) != len(self.events):
            raise PostureError("invalid posture history")

    @property
    def configuration(self):
        return self.events[-1].after if self.events else None


def digest_posture(state):
    event = state.events[-1] if state.events else None
    return _digest({
        "owner": "AFQR-16", "revision": len(state.events),
        "actor_id": event.actor_id if event else None,
        "profile_id": event.profile_id if event else None,
        "profile_version": event.profile_version if event else None,
        "configuration": state.configuration,
    })


def digest_posture_profile(profile):
    return _digest(asdict(profile))


def execute_posture(
    *, state, profile, command_id, actor_id, configuration, place_id,
    representation_digest, movement_count, logical_step, expected_pre_digest,
):
    if type(state) is not PostureState or type(profile) is not PostureProfile:
        raise PostureError("missing posture state or profile")
    if (
        actor_id != profile.actor_id or configuration not in profile.configurations
        or place_id not in profile.places or not _sha(representation_digest)
        or type(movement_count) is not int or movement_count < 0
        or type(logical_step) is not int or logical_step < 0
        or not _text(command_id)
    ):
        raise PostureError("configuration or current opportunity is not qualified")
    for event in state.events:
        if event.command_id == command_id:
            if (
                event.actor_id, event.profile_id, event.profile_version,
                event.profile_digest, event.after, event.place_id, event.representation_digest,
                event.movement_count, event.logical_step, event.pre_digest,
            ) != (
                actor_id, profile.profile_id, profile.version, digest_posture_profile(profile), configuration,
                place_id, representation_digest, movement_count, logical_step,
                expected_pre_digest,
            ):
                raise PostureError("posture command identity reused for different intent")
            return state, event
    if command_id != f"terminal-posture-{len(state.events) + 1:06d}":
        raise PostureError("invalid posture command sequence")
    if digest_posture(state) != expected_pre_digest:
        raise PostureError("stale posture state")
    if state.events:
        previous = state.events[-1]
        if (
            previous.actor_id != actor_id
            or previous.profile_id != profile.profile_id
            or previous.profile_version != profile.version
            or previous.profile_digest != digest_posture_profile(profile)
            or previous.movement_count > movement_count
            or previous.logical_step > logical_step
        ):
            raise PostureError("posture profile or chronology changed")
    if state.configuration == configuration:
        return state, None  # truthful observation, no manufactured transition
    post_digest = _digest({
        "owner": "AFQR-16", "revision": len(state.events) + 1,
        "actor_id": actor_id, "profile_id": profile.profile_id,
        "profile_version": profile.version, "configuration": configuration,
    })
    material = dict(
        command_id=command_id, actor_id=actor_id, profile_id=profile.profile_id,
        profile_version=profile.version, profile_digest=digest_posture_profile(profile), before=state.configuration,
        after=configuration, place_id=place_id,
        representation_digest=representation_digest,
        movement_count=movement_count, logical_step=logical_step,
        pre_digest=expected_pre_digest, post_digest=post_digest,
    )
    fingerprint = _digest(material)
    token = fingerprint[:28]
    command = create_command_envelope(
        command_id=command_id, command_type="interact", source_actor_id=actor_id,
        payload={"configuration": configuration},
        metadata={"package": "PLAY-POSTURE-MOVEMENT-1", "profile": profile.profile_id,
                  "profile_version": profile.version},
    )
    preview = create_transaction_preview(
        preview_id=build_record_id("posture_preview", token), command=command,
        metadata={"semantic_owner": "AFQR-16", "mutation_performed": False},
    )
    delta = create_state_delta_envelope(
        delta_id=build_record_id("posture_delta", token),
        source_command_id=command_id, source_preview_id=preview.preview_id,
        affected_record_ids=(actor_id,), change_type="record_update",
        payload=material,
        metadata={"semantic_owner": "AFQR-16", "opportunity_owner": "AFQR-19",
                  "transition_owner": "AFQR-01"},
    )
    event = PostureEvent(
        **material, fingerprint=fingerprint, preview_id=preview.preview_id,
        receipt_id=build_record_id("posture_receipt", token), state_delta_id=delta.delta_id,
    )
    return PostureState((*state.events, event)), event


def serialize_posture(state):
    return {"owner": "AFQR-16", "version": 1,
            "events": [asdict(e) for e in state.events]}


def restore_posture(material, *, profile):
    if (
        type(material) is not dict or set(material) != {"owner", "version", "events"}
        or material["owner"] != "AFQR-16" or type(material["version"]) is not int
        or material["version"] != 1 or type(material["events"]) is not list
        or not material["events"]
    ):
        raise PostureError("invalid activated posture component")
    state = PostureState()
    for raw in material["events"]:
        if type(raw) is not dict or set(raw) != set(PostureEvent.__dataclass_fields__):
            raise PostureError("invalid posture event")
        try:
            event = PostureEvent(**raw)
            state, replayed = execute_posture(
                state=state, profile=profile, command_id=event.command_id,
                actor_id=event.actor_id, configuration=event.after, place_id=event.place_id,
                representation_digest=event.representation_digest,
                movement_count=event.movement_count, logical_step=event.logical_step,
                expected_pre_digest=digest_posture(state),
            )
        except (TypeError, ValueError) as exc:
            raise PostureError("posture history cannot replay") from exc
        if replayed is None or _digest(asdict(event)) != _digest(asdict(replayed)):
            raise PostureError("posture replay evidence differs")
    return state


# Surface words are proposals to a profile. This is not a universal body enum.
POSTURE_PHRASES = {
    "stand": "standing", "stand up": "standing", "crouch": "crouching",
    "crouch down": "crouching", "kneel": "kneeling", "kneel down": "kneeling",
    "sit": "sitting", "sit down": "sitting", "lie down": "lying",
}


def parse_posture(raw_text):
    return POSTURE_PHRASES.get(" ".join(raw_text.strip().casefold().split()))


# Bounded KOE-FIT-01 visual attachment. AFQR-16 retains the configuration and
# attachment history. Geometry, material, time and assay are independently
# qualified by their owners; no numerical body or source is supplied here.
@dataclass(frozen=True)
class VisualFitDefinition:
    identity: str
    version: str
    actor: str
    port: str
    component: str
    component_port: str
    configuration: str
    work_procedure: str
    minimum_work_si: tuple[int, int]
    response_unit: str
    response_low: tuple[int, int]
    response_high: tuple[int, int]
    mating_rule: str


@dataclass(frozen=True)
class VisualFitGeometry:
    receipt: str
    actor: str
    port: str
    component: str
    component_port: str
    configuration_receipt: str
    condition: str
    frame: str
    body_point: tuple
    component_point: tuple
    body_normal: tuple
    component_normal: tuple


@dataclass(frozen=True)
class VisualFitAssay:
    receipt: str
    attachment: str
    actor: str
    port: str
    component: str
    condition: str
    unit: str
    response: tuple[int, int]
    boundary: str


@dataclass(frozen=True)
class VisualFitAllocation:
    receipt: str
    attachment: str
    actor: str
    port: str
    component: str
    custody_receipt: str


@dataclass(frozen=True)
class VisualFitAction:
    kind: str
    command: str
    arguments: tuple[str, ...]
    world_digest: str
    receipt: str


@dataclass(frozen=True)
class VisualAttachment:
    command: str
    receipt: str
    campaign: str
    definition: str
    version: str
    definition_digest: str
    actor: str
    port: str
    component: str
    configuration_receipt: str
    geometry_receipt: str
    condition: str
    custody_receipt: str
    work_event: str
    work_time: str
    work_qualification: str
    boundary: str
    assay: str | None = None


@dataclass(frozen=True)
class VisualFitHistory:
    attachments: tuple[VisualAttachment, ...] = ()
    commands: tuple[tuple[str, str], ...] = ()
    events: tuple[VisualFitAction, ...] = ()


class VisualFitAuthority:
    """Backend bridge to verified source, AFQR16/18/19 and assay owners.

    Each method must resolve actual current or historical owner records at the
    supplied application root. Missing source, metric, condition or assay
    evidence is a refusal. No default constitution or geometry exists.
    """
    def definition(self, app, identity): raise NotImplementedError
    def posture(self, app, actor): raise NotImplementedError
    def geometry(self, app, definition, configuration_receipt): raise NotImplementedError
    def assay(self, app, receipt): raise NotImplementedError
    def allocation(self, app, attachment): raise NotImplementedError
    def qualify_work(self, app, definition, event, time_receipt): raise NotImplementedError


def _fit_fraction(pair):
    from fractions import Fraction
    if (type(pair) is not tuple or len(pair) != 2 or any(type(v) is not int for v in pair)
            or pair[1] <= 0):
        raise PostureError("exact rational fit quantity required")
    value = Fraction(*pair)
    if (value.numerator, value.denominator) != pair:
        raise PostureError("reduced fit quantity required")
    return value


def _fit_vector(vector):
    if type(vector) is not tuple or len(vector) != 3:
        raise PostureError("three-dimensional measured vector required")
    return tuple(_fit_fraction(x) for x in vector)


def _fit_id(value):
    from astra_runtime.kernel.record_identity import is_valid_record_id
    if not is_valid_record_id(value):
        raise PostureError("valid owner identity required")
    return value


def _fit_configuration(app, definition, authority):
    state = authority.posture(app, definition.actor)
    if type(state) is not PostureState or not state.events:
        raise PostureError("current actor configuration unavailable")
    event = state.events[-1]
    if (event.actor_id, event.after) != (definition.actor, definition.configuration):
        raise PostureError("actor configuration does not fit")
    return event


def _fit_geometry(app, definition, config, authority):
    g = authority.geometry(app, definition, config.receipt_id)
    if (not isinstance(g, VisualFitGeometry) or
            (g.actor, g.port, g.component, g.component_port, g.configuration_receipt) !=
            (definition.actor, definition.port, definition.component, definition.component_port,
             config.receipt_id)):
        raise PostureError("foreign or stale fit geometry")
    for identity in (g.receipt, g.condition, g.frame):
        _fit_id(identity)
    a, b = _fit_vector(g.body_normal), _fit_vector(g.component_normal)
    if (definition.mating_rule != "coincident-opposed-v1"
            or _fit_vector(g.body_point) != _fit_vector(g.component_point)
            or not any(a) or any(x + y for x, y in zip(a, b))):
        raise PostureError("measured mating geometry does not match")
    return g


def _fit_definition_digest(definition):
    from astra_runtime.domain.persistent_world_native_b0 import _hash
    return _hash(asdict(definition))


def _fit_custody(app, actor, component):
    from astra_runtime.domain.persistent_world_material import placement
    relation = placement(app.state.representation, component)
    if (relation.relation_type, relation.object_entity_id) != ("carried_by", actor):
        raise PostureError("component is not in the fitting actor's custody")
    pickups = [t.receipt for t in app.runtime_state.committed_custody_transitions
               if t.receipt.object_entity_id == component]
    if not pickups or (pickups[-1].operation, pickups[-1].actor_entity_id,
                       pickups[-1].destination_relation_id) != ("pickup", actor, relation.relation_id):
        raise PostureError("actual component custody receipt required")
    return pickups[-1].receipt_id


def stage_visual_attachment(*, app, history, command, definition_id, work_event_id,
                            work_time_id, boundary, expected_digest, expected_world_digest, authority):
    """Prepare an AFQR16 attachment and an RT010 allocation claim for grouping.

    The caller must atomically install the material allocation and attachment.
    Existing carried custody alone never establishes a fitting or assay.
    """
    from astra_runtime.domain.persistent_world_native_b0 import _hash
    from astra_runtime.domain.persistent_world_native_conditioning import _time_boundary
    from astra_runtime.domain.persistent_world_material import placement
    from astra_runtime.kernel.record_identity import build_record_id
    from astra_runtime.myravant_play_application import MyravantPlayApplication

    if not isinstance(app, MyravantPlayApplication) or type(history) is not VisualFitHistory:
        raise PostureError("actual application and fit history required")
    if app.authoritative_digest() != expected_world_digest:
        raise PostureError("stale fitting world")
    for v in (command, definition_id, work_event_id, work_time_id, boundary):
        _fit_id(v)
    if _hash({"attachments": [asdict(x) for x in history.attachments],
              "commands": history.commands, "events": [asdict(x) for x in history.events]}) != expected_digest:
        raise PostureError("stale fit history")
    request = _hash([command, definition_id, work_event_id, work_time_id, boundary])
    for cid, fingerprint in history.commands:
        if cid == command:
            if fingerprint != request:
                raise PostureError("conflicting fit command")
            return history, next(a for a in history.attachments if a.command == command), True
    d = authority.definition(app, definition_id)
    if not isinstance(d, VisualFitDefinition) or d.identity != definition_id or not d.version:
        raise PostureError("verified visual fit definition unavailable")
    for v in (d.actor, d.port, d.component, d.component_port):
        _fit_id(v)
    if d.port == d.component_port or d.actor == d.component:
        raise PostureError("distinct actor, component and ports required")
    if any(a.actor == d.actor and a.port == d.port or a.component == d.component
           for a in history.attachments):
        raise PostureError("port or component already allocated")
    clock = app.runtime_state.logical_time_state
    end = _time_boundary(clock, boundary, app.fixture.campaign_id)
    if end.receipt.post_position != clock.logical_position:
        raise PostureError("fit requires current qualified boundary")
    config = _fit_configuration(app, d, authority)
    g = _fit_geometry(app, d, config, authority)
    rep = app.state.representation
    entities = {e.entity_id: e.classification for e in rep.entities}
    if entities.get(d.actor) != "character_or_creature" or entities.get(d.component) != "object":
        raise PostureError("actual actor and material component required")
    custody = _fit_custody(app, d.actor, d.component)
    evidence = getattr(app, "evidence_state", None)
    work = next((e for e in evidence.events if e.event_id == work_event_id), None) if evidence else None
    timed = _time_boundary(clock, work_time_id, app.fixture.campaign_id)
    span = _fit_fraction(tuple(timed.state_delta.payload["span_si"]))
    procedure = timed.state_delta.payload["provider_evidence"]["procedure_id"]
    minimum = _fit_fraction(d.minimum_work_si)
    if (minimum <= 0 or span < minimum or procedure != d.work_procedure
            or work is None or (work.actor_id, work.kind, work.facet, work.receipt_id, work.tick)
            != (d.actor, "performed", "activity", work_time_id, timed.receipt.post_position)
            or work.value != ("visual-fit", d.component, d.port)
            or config.logical_step > timed.receipt.post_position
            or timed.receipt.post_position > end.receipt.post_position):
        raise PostureError("actual supported fitting work required")
    work_qualification = _fit_id(authority.qualify_work(app, d, work, timed))
    if any(a.work_event == work_event_id for a in history.attachments):
        raise PostureError("fitting work already allocated")
    receipt = build_record_id("visual_attachment", _hash(
        [app.fixture.campaign_id, command, request, d.identity, d.version, config.receipt_id,
         g.receipt, g.condition, custody, work_qualification, _fit_definition_digest(d)])[:28])
    attachment = VisualAttachment(command, receipt, app.fixture.campaign_id, d.identity, d.version,
        _fit_definition_digest(d), d.actor, d.port, d.component, config.receipt_id, g.receipt, g.condition,
        custody, work_event_id, work_time_id, work_qualification, boundary)
    action = VisualFitAction("attach", command,
        (definition_id, work_event_id, work_time_id, boundary), expected_world_digest, receipt)
    return VisualFitHistory((*history.attachments, attachment), (*history.commands, (command, request)),
                            (*history.events, action)), attachment, False


def stage_visual_fit_assay(*, app, history, attachment, assay_id, command, expected_digest,
                           expected_world_digest, authority):
    """Qualify a distinct actual assay. A failed assay leaves the attachment unqualified."""
    from astra_runtime.domain.persistent_world_native_b0 import _hash
    from astra_runtime.kernel.record_identity import build_record_id
    for v in (attachment, assay_id, command):
        _fit_id(v)
    if app.authoritative_digest() != expected_world_digest:
        raise PostureError("stale fitting world")
    if visual_fit_digest(history) != expected_digest:
        raise PostureError("stale fit history")
    fingerprint = _hash(["assay", attachment, assay_id])
    for cid, prior in history.commands:
        if cid == command:
            if prior != fingerprint:
                raise PostureError("conflicting fit command")
            return history, next(a for a in history.attachments if a.receipt == attachment), True
    a = next((x for x in history.attachments if x.receipt == attachment), None)
    if a is None or a.assay is not None or a.geometry_receipt == assay_id:
        raise PostureError("distinct unassayed attachment required")
    d = authority.definition(app, a.definition)
    if not isinstance(d, VisualFitDefinition) or (d.actor, d.port, d.component, d.version) != (
            a.actor, a.port, a.component, a.version):
        raise PostureError("fit definition changed")
    if _fit_definition_digest(d) != a.definition_digest:
        raise PostureError("fit definition changed")
    if _fit_custody(app, a.actor, a.component) != a.custody_receipt:
        raise PostureError("fit custody changed")
    config = _fit_configuration(app, d, authority)
    g = _fit_geometry(app, d, config, authority)
    assay = authority.assay(app, assay_id)
    if (not isinstance(assay, VisualFitAssay) or assay.receipt != assay_id
            or assay.receipt in (a.receipt, a.geometry_receipt, a.work_event, a.work_time)
            or any(x.assay == assay.receipt for x in history.attachments)
            or (assay.attachment, assay.actor, assay.port, assay.component, assay.condition, assay.unit)
            != (a.receipt, a.actor, a.port, a.component, a.condition, d.response_unit)
            or config.receipt_id != a.configuration_receipt or g.condition != a.condition):
        raise PostureError("foreign, stale or non-distinct fit assay")
    from astra_runtime.domain.persistent_world_native_conditioning import _time_boundary
    assay_time = _time_boundary(app.runtime_state.logical_time_state, assay.boundary, a.campaign)
    attach_time = _time_boundary(app.runtime_state.logical_time_state, a.boundary, a.campaign)
    if not attach_time.receipt.post_position < assay_time.receipt.post_position == app.runtime_state.logical_time_state.logical_position:
        raise PostureError("fit assay requires a distinct current boundary")
    allocation = authority.allocation(app, a.receipt)
    if (not isinstance(allocation, VisualFitAllocation) or
            (allocation.attachment, allocation.actor, allocation.port, allocation.component,
             allocation.custody_receipt) !=
            (a.receipt, a.actor, a.port, a.component, a.custody_receipt)):
        raise PostureError("actual material allocation required")
    _fit_id(allocation.receipt)
    response = _fit_fraction(assay.response)
    if not _fit_fraction(d.response_low) <= response <= _fit_fraction(d.response_high):
        raise PostureError("measured visual response outside qualified range")
    from dataclasses import replace
    updated = replace(a, assay=assay.receipt)
    action = VisualFitAction("assay", command, (attachment, assay_id), expected_world_digest, assay_id)
    return VisualFitHistory(tuple(updated if x == a else x for x in history.attachments),
                            (*history.commands, (command, fingerprint)), (*history.events, action)), updated, False


def visual_fit_digest(history):
    from astra_runtime.domain.persistent_world_native_b0 import _hash
    return _hash({"attachments": [asdict(x) for x in history.attachments], "commands": history.commands,
                  "events": [asdict(x) for x in history.events]})


def qualified_visual_endpoint(*, app, history, attachment, authority):
    """Requalify the fitted endpoint against current body, material and assay."""
    from astra_runtime.domain.native_shared_sense import Endpoint
    from astra_runtime.domain.persistent_world_material import placement
    a = next((x for x in history.attachments if x.receipt == attachment), None)
    if a is None or not a.assay or a.campaign != app.fixture.campaign_id:
        return None
    try:
        d = authority.definition(app, a.definition)
        if not isinstance(d, VisualFitDefinition) or (d.actor, d.port, d.component, d.version) != (
                a.actor, a.port, a.component, a.version):
            return None
        if _fit_definition_digest(d) != a.definition_digest or _fit_custody(app, a.actor, a.component) != a.custody_receipt:
            return None
        config = _fit_configuration(app, d, authority)
        g = _fit_geometry(app, d, config, authority)
        r = placement(app.state.representation, a.component)
        assay = authority.assay(app, a.assay)
        allocation = authority.allocation(app, a.receipt)
        if (not isinstance(allocation, VisualFitAllocation) or
                (allocation.attachment, allocation.actor, allocation.port, allocation.component,
                 allocation.custody_receipt) !=
                (a.receipt, a.actor, a.port, a.component, a.custody_receipt)):
            return None
        if (config.receipt_id != a.configuration_receipt or g.condition != a.condition
                or (r.relation_type, r.object_entity_id) != ("carried_by", a.actor)
                or not isinstance(assay, VisualFitAssay)
                or (assay.receipt, assay.attachment, assay.actor, assay.port, assay.component,
                    assay.condition, assay.unit) !=
                   (a.assay, a.receipt, a.actor, a.port, a.component, a.condition, d.response_unit)
                or not _fit_fraction(d.response_low) <= _fit_fraction(assay.response) <= _fit_fraction(d.response_high)):
            return None
        return Endpoint(a.receipt, a.actor, a.port, a.assay, "visual")
    except (ValueError, AttributeError):
        return None


def serialize_visual_fit(history):
    return {"profile": "koe-fit-01-visual-v1", "attachments": [asdict(a) for a in history.attachments],
            "commands": history.commands, "events": [asdict(e) for e in history.events],
            "digest": visual_fit_digest(history)}


def restore_visual_fit(material, *, app_at, authority_at):
    """Replay each bounded attachment and assay at its authenticated prior root."""
    try:
        if material["profile"] != "koe-fit-01-visual-v1":
            raise PostureError("incompatible visual fit profile")
        history = VisualFitHistory()
        for event in material["events"]:
            app, authority = app_at(event["command"]), authority_at(event["command"])
            kwargs = dict(app=app, history=history, command=event["command"],
                          expected_digest=visual_fit_digest(history),
                          expected_world_digest=event["world_digest"], authority=authority)
            if event["kind"] == "attach":
                definition, work, time, boundary = event["arguments"]
                history, _, retry = stage_visual_attachment(**kwargs, definition_id=definition,
                    work_event_id=work, work_time_id=time, boundary=boundary)
            elif event["kind"] == "assay":
                attachment, assay = event["arguments"]
                history, _, retry = stage_visual_fit_assay(**kwargs, attachment=attachment, assay_id=assay)
            else:
                raise PostureError("unknown visual fit event")
            if retry:
                raise PostureError("duplicate visual fit event")
        if json.dumps(serialize_visual_fit(history), sort_keys=True) != json.dumps(material, sort_keys=True):
            raise PostureError("visual fit history does not reproduce")
        return history
    except (KeyError, TypeError, AttributeError) as exc:
        raise PostureError("invalid visual fit checkpoint") from exc
