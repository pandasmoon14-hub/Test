"""DEC599/636 conditioning and trial evidence joins.

Domain rules and staged paid trials. Adapters resolve projections from committed
owner journals at a common root. Views never own stock, time, or competency.
No caller-supplied view is sufficient to install a transition.
"""
from __future__ import annotations

from dataclasses import dataclass
from fractions import Fraction
from typing import Protocol


SESSION_SECONDS = Fraction(14400)
SESSION_B0 = 2
METHOD = "DEC599.shared-sense.visual"
TRIALS = frozenset({"familiar-reception", "deliberate-cutoff", "changed-view-or-range"})


@dataclass(frozen=True)
class SessionRequest:
    campaign: str
    actor: str
    method: str
    session: str
    source: str
    attempt: str
    amount_b0: int = SESSION_B0


@dataclass(frozen=True)
class SessionView:
    campaign: str
    actor: str
    method: str
    session: str
    source: str
    attempt: str
    group: str
    payment: str
    work: tuple[str, ...]


@dataclass(frozen=True)
class PaymentView:
    receipt: str
    campaign: str
    payer: str
    source: str
    unit: str
    amount: int
    purpose: str
    obligation: str
    attempt: str
    group: str


@dataclass(frozen=True)
class WorkView:
    receipt: str
    campaign: str
    actor: str
    session: str
    start: Fraction
    end: Fraction
    feedback: str


@dataclass(frozen=True)
class FeedbackView:
    receipt: str
    campaign: str
    learner: str
    session: str
    work: str
    target: str
    reference: str


@dataclass(frozen=True)
class TrialView:
    receipt: str
    campaign: str
    actor: str
    method: str
    session: str
    source: str
    attempt: str
    group: str
    performance: str
    payment: str
    criterion: str
    assessment: str


@dataclass(frozen=True)
class PerformanceView:
    receipt: str
    campaign: str
    receiver: str
    method: str
    trial: str
    payment: str
    origin: str
    received: str | None
    cutoff: str | None
    changed_view: str | None


@dataclass(frozen=True)
class AssessmentView:
    receipt: str
    campaign: str
    actor: str
    trial: str
    performance: str
    criterion: str
    result: str


class OwnerReader(Protocol):
    """Adapter over the current committed root. Missing/invalid receipts return None.

    Implementations verify producer, versions, causal order and actual outcome
    against owner journals. Feedback resolves only actual known references;
    performance resolves actual source, receipt, cutoff and viewpoint events.
    """

    def session(self, identity: str) -> SessionView | None: ...
    def payment(self, identity: str) -> PaymentView | None: ...
    def work(self, identity: str) -> WorkView | None: ...
    def feedback(self, identity: str) -> FeedbackView | None: ...
    def trial(self, identity: str) -> TrialView | None: ...
    def performance(self, identity: str) -> PerformanceView | None: ...
    def assessment(self, identity: str) -> AssessmentView | None: ...


def _require(condition: bool, reason: str) -> None:
    if not condition:
        raise ValueError(reason)


def _id(value: object) -> bool:
    return type(value) is str and bool(value.strip())


def request_session(campaign: str, actor: str, session: str, source: str,
                    attempt: str) -> SessionRequest:
    """Propose a grouped start. Source qualification and debit remain owner work."""
    _require(all(map(_id, (campaign, actor, session, source, attempt))), "missing identity")
    return SessionRequest(campaign, actor, METHOD, session, source, attempt)


def _payment(reader: OwnerReader, receipt: str, *, campaign: str, actor: str,
             source: str, session: str, attempt: str, group: str, purpose: str) -> None:
    p = reader.payment(receipt)
    _require(p is not None, "missing committed payment")
    _require(type(p.amount) is int, "invalid payment quantity")
    _require((p.receipt, p.campaign, p.payer, p.source, p.unit, p.amount,
              p.purpose, p.obligation, p.attempt, p.group) ==
             (receipt, campaign, actor, source, "B0", 2, purpose, session, attempt, group),
             "payment does not bind this actor, source and obligation")


def conditioning_progress(reader: OwnerReader, identity: str) -> Fraction:
    """Return actual viable, feedback-backed work. Resumption reuses the start."""
    s = reader.session(identity)
    _require(s is not None and s.session == identity, "missing committed session")
    _require(s.method == METHOD and all(map(_id, (s.campaign, s.actor, s.source,
             s.attempt, s.group, s.payment))), "invalid session binding")
    _payment(reader, s.payment, campaign=s.campaign, actor=s.actor, source=s.source,
             session=s.session, attempt=s.attempt, group=s.group, purpose="conditioning")
    _require(type(s.work) is tuple and len(set(s.work)) == len(s.work), "duplicate work")
    total, last, feedback_ids = Fraction(0), None, set()
    for wid in s.work:
        w = reader.work(wid)
        _require(w is not None and (w.receipt, w.campaign, w.actor, w.session) ==
                 (wid, s.campaign, s.actor, s.session), "foreign work")
        _require(type(w.start) is Fraction and type(w.end) is Fraction and
                 0 <= w.start < w.end and (last is None or last <= w.start),
                 "invalid or overlapping qualified duration")
        f = reader.feedback(w.feedback)
        _require(f is not None and (f.receipt, f.campaign, f.learner, f.session, f.work) ==
                 (w.feedback, s.campaign, s.actor, s.session, wid) and
                 _id(f.target) and _id(f.reference) and f.receipt not in feedback_ids,
                 "missing or foreign actual feedback")
        feedback_ids.add(f.receipt)
        total += w.end - w.start
        last = w.end
    _require(total <= SESSION_SECONDS, "session exceeds qualified duration")
    return total


def acquisition_evidence(reader: OwnerReader, campaign: str, actor: str,
                         sessions: tuple[str, ...], trials: tuple[str, ...]) -> tuple[str, ...]:
    """Return distinct demonstrated assessment IDs for competency submission.

    The competency owner decides and commits acquisition. Paid failed trials
    remain in its history and contribute no criterion here.
    """
    _require(all(map(_id, (campaign, actor))), "missing identity")
    _require(type(sessions) is tuple and len(set(sessions)) == len(sessions), "duplicate session")
    _require(type(trials) is tuple and len(set(trials)) == len(trials), "duplicate trial")
    completed, payments, groups = [], set(), set()
    work_ids, intervals = set(), []
    for sid in sessions:
        s = reader.session(sid)
        _require(s is not None and (s.campaign, s.actor) == (campaign, actor), "foreign session")
        _require(s.payment not in payments and s.group not in groups, "reused initiation")
        payments.add(s.payment)
        groups.add(s.group)
        progress = conditioning_progress(reader, sid)
        for wid in s.work:
            _require(wid not in work_ids, "reused work")
            work_ids.add(wid)
            w = reader.work(wid)
            intervals.append((w.start, w.end))
        if progress == SESSION_SECONDS:
            completed.append(sid)
    intervals.sort()
    _require(all(a[1] <= b[0] for a, b in zip(intervals, intervals[1:])),
             "learner work overlaps across sessions")
    if len(completed) < 2:
        return ()
    criteria, assessments, performances = {}, set(), set()
    for tid in trials:
        t = reader.trial(tid)
        _require(t is not None and (t.receipt, t.campaign, t.actor, t.method) ==
                 (tid, campaign, actor, METHOD), "foreign trial")
        _require(t.session in completed and t.criterion in TRIALS, "invalid trial binding")
        _require(t.payment not in payments and t.group not in groups and
                 t.performance not in performances and t.assessment not in assessments,
                 "reused trial evidence")
        _payment(reader, t.payment, campaign=campaign, actor=actor, source=t.source,
                 session=tid, attempt=t.attempt, group=t.group, purpose="shared-sense-trial")
        p = reader.performance(t.performance)
        _require(p is not None and (p.receipt, p.campaign, p.receiver, p.method, p.trial, p.payment) ==
                 (t.performance, campaign, actor, METHOD, tid, t.payment) and _id(p.origin),
                 "missing actual paid performance")
        a = reader.assessment(t.assessment)
        _require(a is not None and (a.receipt, a.campaign, a.actor, a.trial, a.performance, a.criterion) ==
                 (t.assessment, campaign, actor, tid, t.performance, t.criterion), "foreign assessment")
        demonstrated = (t.criterion == "familiar-reception" and _id(p.received) or
                        t.criterion == "deliberate-cutoff" and _id(p.cutoff) or
                        t.criterion == "changed-view-or-range" and _id(p.changed_view) and _id(p.received))
        if a.result == "demonstrated":
            _require(bool(demonstrated), "assessment lacks demonstrated performance")
            criteria.setdefault(t.criterion, a.receipt)
        else:
            _require(a.result in ("failed", "interrupted"), "unknown assessment result")
        payments.add(t.payment)
        groups.add(t.group)
        performances.add(t.performance)
        assessments.add(t.assessment)
    return tuple(criteria[k] for k in sorted(TRIALS)) if criteria.keys() == TRIALS else ()


# Trial effects are candidates for the same WORLD-1 group as the B0 owner.
# Performance and assessment remain separate actual owner records.
@dataclass(frozen=True)
class StartTrial:
    command: str
    trial: str
    session: str
    attempt: str
    boundary: str
    criterion: str


@dataclass(frozen=True)
class AssessTrial:
    command: str
    trial: str
    boundary: str
    performance: str
    assessment: str


@dataclass(frozen=True)
class TrialRecord:
    event: StartTrial | AssessTrial
    authority_receipt: str
    payment: str | None
    view: TrialView | None


@dataclass(frozen=True)
class TrialHistory:
    records: tuple[TrialRecord, ...] = ()


class TrialAuthority(Protocol):
    """Verify actual controlled opportunity and performance/assessment provenance.

    Both methods resolve historical owner records at the bound world root.
    The assessment check includes causal ordering and actual paid performance.
    """
    def authorize_start(self, event: StartTrial, stock, clock) -> str: ...
    def authorize_assessment(self, event: AssessTrial, start: TrialRecord, clock) -> str: ...


class TrialReader:
    """Expose committed domain trials and native B0 receipts to competency."""
    def __init__(self, history, stock, external):
        self.history, self.stock, self.external = history, stock, external

    def __getattr__(self, name):
        return getattr(self.external, name)

    def trial(self, identity):
        return next((r.view for r in self.history.records
                     if r.view is not None and r.view.receipt == identity), None)

    def payment(self, identity):
        for t in self.stock.transitions:
            q, receipt = t.request, t.receipt
            if (receipt.receipt_id == identity and q.operation == "settle"
                    and q.stage_id == "astra:stage:shared-sense-trial"):
                amount = Fraction(*q.amount)
                if amount.denominator == 1:
                    return PaymentView(identity, q.binding.campaign_id, q.binding.actor_id,
                        q.binding.source_id, "B0", amount.numerator, "shared-sense-trial",
                        q.obligation_id, q.attempt_id, q.command_id)
        return self.external.payment(identity)


def _trial_boundary(clock, identity, campaign, historical):
    from .persistent_world_native_conditioning import _time_boundary
    t = _time_boundary(clock, identity, campaign)
    if not historical and t.receipt.post_position != clock.logical_position:
        raise ValueError("trial requires current qualified boundary")
    return Fraction(*t.state_delta.payload["to_si"])


def _trial_position(clock, identity, campaign):
    from .persistent_world_native_conditioning import _time_boundary
    return _time_boundary(clock, identity, campaign).receipt.post_position


def _trial_retry(history, event):
    from .persistent_world_native_b0 import _id
    _id(event.command)
    for r in history.records:
        if r.event.command == event.command:
            if r.event != event:
                raise ValueError("conflicting trial command")
            return r
    return None


def stage_trial_start(*, history, stock, event, clock, reader, authority, stock_authority):
    """Stage a unique paid controlled trial after actual completed instruction."""
    return _stage_trial_start(history=history, stock=stock, event=event, clock=clock,
        reader=reader, authority=authority, stock_authority=stock_authority, historical=False)


def _stage_trial_start(*, history, stock, event, clock, reader, authority, stock_authority, historical):
    from .persistent_world_native_b0 import B0Request, _id, commit_native_b0
    if not isinstance(event, StartTrial):
        raise ValueError("trial start required")
    retry = _trial_retry(history, event)
    if retry:
        return history, stock, retry, True
    for identity in (event.trial, event.session, event.attempt, event.boundary):
        _id(identity)
    _require(event.criterion in TRIALS, "unknown trial criterion")
    binding = stock.admission.binding
    at = _trial_boundary(clock, event.boundary, binding.campaign_id, historical)
    _require(not any(isinstance(r.event, StartTrial) and
                     (r.event.trial == event.trial or r.event.attempt == event.attempt)
                     for r in history.records), "trial or attempt already used")
    pending = {r.event.trial for r in history.records if isinstance(r.event, StartTrial)}
    pending -= {r.event.trial for r in history.records if isinstance(r.event, AssessTrial)}
    _require(not pending, "learner already has an unassessed trial")
    if history.records:
        _require(_trial_position(clock, history.records[-1].event.boundary, binding.campaign_id)
                 <= _trial_position(clock, event.boundary, binding.campaign_id), "trial chronology reversed")
    session = reader.session(event.session)
    _require(session is not None and (session.campaign, session.actor, session.method) ==
             (binding.campaign_id, binding.actor_id, METHOD), "foreign conditioning session")
    _require(conditioning_progress(reader, event.session) == SESSION_SECONDS,
             "completed instruction required")
    _require(all(reader.work(w).end <= at for w in session.work), "instruction follows trial")
    evidence = _id(authority.authorize_start(event, stock, clock))
    _require(all(r.authority_receipt != evidence for r in history.records), "reused trial authority")
    request = B0Request(event.command, binding, event.attempt, event.trial,
        "astra:stage:shared-sense-trial", event.boundary, "settle", (2, 1))
    paid, receipt, repeated = commit_native_b0(state=stock, request=request,
        expected_digest=stock.digest(), authority=stock_authority)
    _require(not repeated, "trial payment committed outside group")
    record = TrialRecord(event, evidence, receipt.receipt_id, None)
    return TrialHistory((*history.records, record)), paid, record, False


def stage_trial_assessment(*, history, stock, event, clock, reader, authority):
    """Bind actual paid performance and assessment without granting competency."""
    return _stage_trial_assessment(history=history, stock=stock, event=event, clock=clock,
                                   reader=reader, authority=authority, historical=False)


def _stage_trial_assessment(*, history, stock, event, clock, reader, authority, historical):
    from .persistent_world_native_b0 import _id
    if not isinstance(event, AssessTrial):
        raise ValueError("trial assessment required")
    retry = _trial_retry(history, event)
    if retry:
        return history, retry, True
    for identity in (event.trial, event.boundary, event.performance, event.assessment):
        _id(identity)
    binding = stock.admission.binding
    at = _trial_boundary(clock, event.boundary, binding.campaign_id, historical)
    _require(all(not isinstance(r.event, AssessTrial) or r.event.trial != event.trial
                 for r in history.records), "trial already assessed")
    start = next((r for r in history.records if isinstance(r.event, StartTrial)
                  and r.event.trial == event.trial), None)
    _require(start is not None, "unknown paid trial")
    if history.records:
        _require(_trial_position(clock, history.records[-1].event.boundary, binding.campaign_id)
                 <= _trial_position(clock, event.boundary, binding.campaign_id), "trial chronology reversed")
    evidence = _id(authority.authorize_assessment(event, start, clock))
    _require(all(r.authority_receipt != evidence for r in history.records), "reused trial authority")
    p, a = reader.performance(event.performance), reader.assessment(event.assessment)
    _require(p is not None and (p.receipt, p.campaign, p.receiver, p.method, p.trial, p.payment) ==
             (event.performance, binding.campaign_id, binding.actor_id, METHOD, event.trial, start.payment)
             and _id(p.origin), "foreign or missing paid performance")
    s = start.event
    _payment(TrialReader(history, stock, reader), start.payment, campaign=binding.campaign_id,
             actor=binding.actor_id, source=binding.source_id, session=s.trial,
             attempt=s.attempt, group=s.command, purpose="shared-sense-trial")
    _require(a is not None and (a.receipt, a.campaign, a.actor, a.trial, a.performance, a.criterion) ==
             (event.assessment, binding.campaign_id, binding.actor_id, event.trial,
              event.performance, s.criterion), "foreign or missing assessment")
    _require(a.result in ("demonstrated", "failed", "interrupted"), "unknown assessment result")
    if a.result == "demonstrated":
        _require((s.criterion == "familiar-reception" and _id(p.received) or
                  s.criterion == "deliberate-cutoff" and _id(p.cutoff) or
                  s.criterion == "changed-view-or-range" and _id(p.changed_view) and _id(p.received)),
                 "assessment lacks actual demonstrated performance")
    _require(not any(r.view and r.view.performance == event.performance
                     or isinstance(r.event, AssessTrial) and r.event.assessment == event.assessment
                     for r in history.records), "reused trial evidence")
    view = TrialView(event.trial, binding.campaign_id, binding.actor_id, METHOD, s.session,
        binding.source_id, s.attempt, s.command, event.performance, start.payment, s.criterion,
        event.assessment)
    record = TrialRecord(event, evidence, None, view)
    return TrialHistory((*history.records, record)), record, False


def replay_trials(events, *, initial_stock, clock, reader_at, authority, stock_authority):
    """Replay against historically qualified owners; caller verifies the checkpoint."""
    history, stock = TrialHistory(), initial_stock
    for event in events:
        reader = reader_at(event.boundary)
        if isinstance(event, StartTrial):
            history, stock, _, retry = _stage_trial_start(history=history, stock=stock,
                event=event, clock=clock, reader=reader, authority=authority,
                stock_authority=stock_authority, historical=True)
        elif isinstance(event, AssessTrial):
            history, _, retry = _stage_trial_assessment(history=history, stock=stock,
                event=event, clock=clock, reader=reader, authority=authority, historical=True)
        else:
            raise ValueError("unknown trial event")
        _require(not retry, "duplicate trial event")
    return history, stock


def serialize_trials(history):
    from dataclasses import asdict
    from .persistent_world_native_b0 import _hash
    records = [{"kind": "start" if isinstance(r.event, StartTrial) else "assess",
                **asdict(r)} for r in history.records]
    payload = {"profile": "dec599-paid-trials-v1", "records": records}
    return {**payload, "digest": _hash(payload)}


def restore_trials(material, *, initial_stock, clock, reader_at, authority, stock_authority):
    import json
    try:
        if material["profile"] != "dec599-paid-trials-v1":
            raise ValueError("incompatible trial profile")
        events = []
        for record in material["records"]:
            if record["kind"] == "start":
                events.append(StartTrial(**record["event"]))
            elif record["kind"] == "assess":
                events.append(AssessTrial(**record["event"]))
            else:
                raise ValueError("unknown trial record")
        history, stock = replay_trials(events, initial_stock=initial_stock, clock=clock,
            reader_at=reader_at, authority=authority, stock_authority=stock_authority)
        if json.dumps(serialize_trials(history), sort_keys=True) != json.dumps(material, sort_keys=True):
            raise ValueError("trial checkpoint does not reproduce")
        return history, stock
    except (KeyError, TypeError, AttributeError) as exc:
        raise ValueError("invalid trial checkpoint") from exc
