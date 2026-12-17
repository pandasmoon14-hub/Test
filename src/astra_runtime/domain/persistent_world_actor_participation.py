"""Bounded AFQR-11/12 participation declarations, not consent or action authority.

The caller qualifies voluntary agreement, eligibility, opportunity and actual
contributions. This module records their immutable lifecycle without a clock,
world access, resource reservation, or autonomous execution.
"""
from __future__ import annotations
from dataclasses import dataclass, replace


class ParticipationRefusal(ValueError):
    """A refused declaration leaves the supplied state unchanged."""


def _text(value: object) -> bool:
    return type(value) is str and bool(value.strip()) and len(value) <= 512


def _bool(value: object) -> None:
    if type(value) is not bool:
        raise ValueError("qualification must be explicit boolean")


@dataclass(frozen=True)
class ParticipationProfile:
    actor_id: str
    blocked_limit: int = 3

    def __post_init__(self) -> None:
        if not _text(self.actor_id) or type(self.blocked_limit) is not int or not 1 <= self.blocked_limit <= 32:
            raise ValueError("actor and bounded positive blocked limit required")


_NONTERMINAL = frozenset(("active", "paused", "blocked"))
_STATUSES = _NONTERMINAL | {"completed", "externally_satisfied", "withdrawn"}


@dataclass(frozen=True)
class Participation:
    task_id: str
    actor_id: str
    source_actor_id: str
    kind: str
    method: str
    participants: tuple[str, ...]
    place_id: str
    accepted_receipt: str
    eligible_after: str
    tick: int
    status: str = "active"
    blocked_due: int = 0
    contributions: tuple[str, ...] = ()
    reason: str | None = None
    due_intervals: tuple[str, ...] = ()

    def __post_init__(self) -> None:
        for value in (self.task_id, self.actor_id, self.source_actor_id, self.kind, self.method,
                      self.place_id, self.accepted_receipt, self.eligible_after):
            if not _text(value):
                raise ValueError("participation identities must be bounded nonempty text")
        if self.kind not in ("cleaning", "assembly", "recovery") or self.status not in _STATUSES:
            raise ValueError("unknown participation kind or status")
        if type(self.tick) is not int or self.tick < 0 or type(self.blocked_due) is not int or not 0 <= self.blocked_due <= 32:
            raise ValueError("invalid participation counters")
        for values in (self.participants, self.contributions, self.due_intervals):
            if type(values) is not tuple or not all(_text(v) for v in values) or len(set(values)) != len(values):
                raise ValueError("references must be distinct immutable identities")
        if not self.participants or (self.reason is not None and not _text(self.reason)):
            raise ValueError("participants and any reason must be explicit")
        if self.status == "completed" and not self.contributions:
            raise ValueError("completion requires an actual contribution")


@dataclass(frozen=True)
class ParticipationState:
    records: tuple[Participation, ...] = ()
    commands: tuple[str, ...] = ()

    def __post_init__(self) -> None:
        if type(self.records) is not tuple or any(type(r) is not Participation for r in self.records):
            raise ValueError("immutable participation records required")
        ids = tuple(r.task_id for r in self.records)
        if len(set(ids)) != len(ids):
            raise ValueError("duplicate task identity")
        active = tuple(r.actor_id for r in self.records if r.status in _NONTERMINAL)
        if len(set(active)) != len(active):
            raise ValueError("only one nonterminal participation per actor")
        if type(self.commands) is not tuple or not all(_text(v) for v in self.commands) or len(set(self.commands)) != len(self.commands):
            raise ValueError("distinct immutable command identities required")
        receipts = tuple(v for r in self.records for v in r.contributions)
        if len(set(receipts)) != len(receipts):
            raise ValueError("one contribution cannot serve two tasks")


def selected(state: ParticipationState, actor_id: str) -> Participation:
    for record in reversed(state.records):
        if record.actor_id == actor_id:
            return record
    raise ParticipationRefusal("actor has no participation")


def _replace(state: ParticipationState, record: Participation) -> ParticipationState:
    return replace(state, records=tuple(record if r.task_id == record.task_id else r for r in state.records))


def accept(state: ParticipationState, record: Participation, command_id: str, *, qualified: bool) -> ParticipationState:
    _bool(qualified)
    if not _text(command_id):
        raise ValueError("command identity required")
    if command_id in state.commands:
        raise ParticipationRefusal("command already recorded")
    if not qualified:
        raise ParticipationRefusal("voluntary participation is not qualified")
    if record.status != "active" or record.contributions or record.due_intervals or record.blocked_due or record.reason:
        raise ParticipationRefusal("acceptance requires a fresh active declaration")
    return ParticipationState(state.records + (record,), state.commands + (command_id,))


def pause(state: ParticipationState, actor_id: str) -> ParticipationState:
    record = selected(state, actor_id)
    if record.status not in ("active", "blocked"):
        raise ParticipationRefusal("participation cannot pause")
    return _replace(state, replace(record, status="paused", reason=None))


def resume(state: ParticipationState, actor_id: str, *, qualified: bool) -> ParticipationState:
    _bool(qualified)
    record = selected(state, actor_id)
    if not qualified or record.status not in ("paused", "blocked"):
        raise ParticipationRefusal("participation cannot resume")
    return _replace(state, replace(record, status="active", reason=None))


def withdraw(state: ParticipationState, actor_id: str, *, reason: str) -> ParticipationState:
    record = selected(state, actor_id)
    if record.status not in _NONTERMINAL:
        raise ParticipationRefusal("participation is already terminal")
    return _replace(state, replace(record, status="withdrawn", reason=reason))


def resolve_due(state: ParticipationState, actor_id: str, interval_id: str, tick: int, *,
                outcome: str, qualified: bool, profile: ParticipationProfile,
                receipt_id: str | None = None, completed: bool = False,
                reason: str | None = None, externally_satisfied: bool = False) -> ParticipationState:
    """Record one caller-qualified due interval; no-due and paused state do not age.

    ``qualified`` confirms that this interval follows the acceptance predecessor
    and is due under the caller's schedule. It is not inferred from a tick.
    """
    _bool(qualified)
    _bool(completed)
    _bool(externally_satisfied)
    if externally_satisfied and (outcome != 'contributed' or completed):
        raise ValueError('external satisfaction after preparation cannot claim goal completion')
    record = selected(state, actor_id)
    if profile.actor_id != actor_id or not _text(interval_id) or type(tick) is not int or tick <= record.tick:
        raise ValueError("explicit actor profile and later interval required")
    if interval_id == record.eligible_after or interval_id in record.due_intervals:
        raise ParticipationRefusal("interval is predecessor or already recorded")
    if not qualified or record.status == "paused":
        return state
    if record.status not in ("active", "blocked"):
        raise ParticipationRefusal("terminal participation cannot contribute")
    update = {"due_intervals": record.due_intervals + (interval_id,)}
    if outcome == "contributed":
        if not _text(receipt_id) or any(receipt_id in r.contributions for r in state.records):
            raise ParticipationRefusal("fresh committed contribution required")
        update.update(contributions=record.contributions + (receipt_id,), blocked_due=0,
                      status="externally_satisfied" if externally_satisfied else "completed" if completed else "active",
                      reason=(reason or 'goal observed satisfied after preparation') if externally_satisfied else None)
    elif outcome == "blocked":
        if not _text(reason):
            raise ValueError("blocked due interval needs reason")
        count = record.blocked_due + 1
        update.update(blocked_due=count, status="withdrawn" if count >= profile.blocked_limit else "blocked", reason=reason)
    elif outcome in ("satisfied", "invalidated"):
        update.update(status="externally_satisfied" if outcome == "satisfied" else "withdrawn", reason=reason)
    else:
        raise ValueError("unknown due outcome")
    if outcome != "contributed" and (receipt_id is not None or completed):
        raise ValueError("noncontribution cannot claim a receipt or completion")
    return _replace(state, replace(record, **update))


def canonical_state(state: ParticipationState, *, actor_ids=None, participant_ids=None, receipt_ids=None) -> dict:
    checked = ParticipationState(tuple(replace(r) for r in state.records), state.commands)
    for r in checked.records:
        if actor_ids is not None and not {r.actor_id, r.source_actor_id} <= actor_ids:
            raise ValueError("unknown actor reference")
        if participant_ids is not None and not set(r.participants) <= participant_ids:
            raise ValueError("unknown participant reference")
        if receipt_ids is not None and not {r.accepted_receipt, *r.contributions} <= receipt_ids:
            raise ValueError("unknown receipt reference")
    return {"records": [{name: list(value) if type(value) is tuple else value
                         for name, value in vars(r).items()} for r in checked.records],
            "commands": list(checked.commands)}


# DEC599 visual consent is a scoped AFQR-11 declaration. It never establishes
# a fitted endpoint, control, action success, or permission for another actor.
@dataclass(frozen=True)
class VisualConsentDecision:
    command: str
    actor: str
    peer: str
    campaign: str
    link: str
    operation: str
    grant: str
    boundary: str
    at: tuple[int, int]
    world_digest: str
    fingerprint: str
    receipt: str


@dataclass(frozen=True)
class VisualConsentHistory:
    decisions: tuple[VisualConsentDecision, ...] = ()

    def consent(self, receipt, *, campaign, link):
        from astra_runtime.domain.native_shared_sense import Consent
        from fractions import Fraction
        grant = next((d for d in self.decisions if d.operation == "grant"
                      and d.receipt == receipt and (d.campaign, d.link) == (campaign, link)), None)
        if grant is None:
            return None
        withdrawal = next((d for d in self.decisions if d.operation == "withdraw"
                           and d.grant == receipt), None)
        return Consent(grant.receipt, grant.actor, grant.peer, "visual", Fraction(*grant.at),
                       Fraction(*withdrawal.at) if withdrawal else None)


def stage_player_visual_consent(*, app, history, command, expected_world_digest, expected_history_digest):
    """Record only an explicit decision by the currently controlled player.

    The application constructs the authenticated player command. NPC decisions
    require their own qualified agency route and cannot use this entry point.
    WORLD-1 installs the candidate with the owning command transaction.
    """
    from fractions import Fraction
    from astra_runtime.kernel.command_envelope import validate_command_envelope
    from astra_runtime.kernel.record_identity import build_record_id, is_valid_record_id
    from astra_runtime.domain.persistent_world_native_b0 import _hash
    from astra_runtime.domain.persistent_world_native_conditioning import _time_boundary
    from astra_runtime.myravant_play_application import MyravantPlayApplication

    if not isinstance(app, MyravantPlayApplication) or type(history) is not VisualConsentHistory:
        raise ValueError("actual application and consent history required")
    if (not validate_command_envelope(command) or command.command_type != "shared_visual_consent"
            or not is_valid_record_id(command.command_id) or command.metadata
            or set(command.payload) != {"operation", "peer", "link", "boundary", "grant"}):
        raise ValueError("explicit visual consent command required")
    p = command.payload
    actor = command.source_actor_id
    if actor != app.fixture.player_entity_id:
        raise ValueError("only the controlled actor can decide this consent")
    actors = {e.entity_id for e in app.state.representation.entities
              if e.classification == "character_or_creature"}
    if (p["operation"] not in ("grant", "withdraw") or p["peer"] not in actors
            or p["peer"] == actor or not all(is_valid_record_id(p[k]) for k in ("link", "boundary"))
            or (p["operation"] == "grant" and p["grant"] is not None)
            or (p["operation"] == "withdraw" and not is_valid_record_id(p["grant"]))):
        raise ValueError("invalid scoped consent decision")
    world = app.authoritative_digest()
    if world != expected_world_digest:
        raise ValueError("stale visual consent world")
    fingerprint = _hash(command.to_dict())
    for decision in history.decisions:
        if decision.command == command.command_id:
            if decision.fingerprint != fingerprint:
                raise ValueError("conflicting consent command")
            return history, decision, True
    if _hash([vars(d) for d in history.decisions]) != expected_history_digest:
        raise ValueError("stale consent history")
    clock = app.runtime_state.logical_time_state
    t = _time_boundary(clock, p["boundary"], app.fixture.campaign_id)
    if t.receipt.post_position != clock.logical_position:
        raise ValueError("consent requires current qualified boundary")
    at = Fraction(*t.state_delta.payload["to_si"])
    if any(d.campaign != app.fixture.campaign_id for d in history.decisions):
        raise ValueError("foreign consent history")
    if history.decisions:
        prior = _time_boundary(clock, history.decisions[-1].boundary, app.fixture.campaign_id)
        if prior.receipt.post_position > t.receipt.post_position:
            raise ValueError("consent chronology reversed")
    receipt = build_record_id("visual_consent", fingerprint[:28])
    if p["operation"] == "grant":
        for old in history.decisions:
            if old.operation == "grant" and (old.campaign, old.actor, old.peer, old.link) == (
                    app.fixture.campaign_id, actor, p["peer"], p["link"]):
                view = history.consent(old.receipt, campaign=old.campaign, link=old.link)
                if view.withdrawn is None:
                    raise ValueError("consent already active")
        grant = receipt
    else:
        grant = p["grant"]
        view = history.consent(grant, campaign=app.fixture.campaign_id, link=p["link"])
        if view is None or (view.actor, view.peer) != (actor, p["peer"]) or view.withdrawn is not None:
            raise ValueError("no matching active consent to withdraw")
    decision = VisualConsentDecision(command.command_id, actor, p["peer"], app.fixture.campaign_id,
        p["link"], p["operation"], grant, p["boundary"], (at.numerator, at.denominator),
        world, fingerprint, receipt)
    return VisualConsentHistory((*history.decisions, decision)), decision, False


def visual_consent_digest(history):
    from astra_runtime.domain.persistent_world_native_b0 import _hash
    return _hash([vars(d) for d in history.decisions])


def serialize_visual_consent(history):
    return {"profile": "dec599-player-visual-consent-v1",
            "decisions": [dict(vars(d)) for d in history.decisions],
            "digest": visual_consent_digest(history)}


def restore_visual_consent(material, *, app_at):
    """Reexecute against authenticated historical application roots."""
    import json
    from astra_runtime.kernel.command_envelope import create_command_envelope
    try:
        if material["profile"] != "dec599-player-visual-consent-v1":
            raise ValueError("incompatible consent profile")
        history = VisualConsentHistory()
        for raw in material["decisions"]:
            app = app_at(raw["command"])
            op = raw["operation"]
            command = create_command_envelope(raw["command"], "shared_visual_consent", raw["actor"],
                {"operation": op, "peer": raw["peer"], "link": raw["link"],
                 "boundary": raw["boundary"], "grant": None if op == "grant" else raw["grant"]})
            history, _, retry = stage_player_visual_consent(app=app, history=history, command=command,
                expected_world_digest=raw["world_digest"],
                expected_history_digest=visual_consent_digest(history))
            if retry:
                raise ValueError("duplicate consent decision")
        if json.dumps(serialize_visual_consent(history), sort_keys=True) != json.dumps(material, sort_keys=True):
            raise ValueError("consent history does not reproduce")
        return history
    except (KeyError, TypeError, AttributeError) as exc:
        raise ValueError("invalid consent checkpoint") from exc
