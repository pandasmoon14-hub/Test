"""DEC599/636 conditioning and trial evidence joins.

Read-only domain rules. The integration adapter must resolve these projections
from committed owner journals at a common root. These types are transient views,
never a stock, clock, competency ledger, or checkpoint format. No caller-supplied
view is sufficient to commit a transition.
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
