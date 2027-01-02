"""Isolated domain contracts; fake owner projections are not native execution."""
from dataclasses import replace
from fractions import Fraction as F

import pytest

from astra_runtime.domain.native_shared_sense_acquisition import (
    METHOD, AssessmentView, FeedbackView, PaymentView, PerformanceView,
    SessionView, TrialView, WorkView, acquisition_evidence, conditioning_progress,
    request_session,
)


class Journal:
    def __init__(self, actor="learner"):
        self.tables = {k: {} for k in ("session", "payment", "work", "feedback",
                                      "trial", "performance", "assessment")}
        self.actor = actor
        for n in range(2):
            sid, pid, wid, fid = (f"{k}{n}" for k in ("s", "p", "w", "f"))
            self.tables["session"][sid] = SessionView(
                "world", actor, METHOD, sid, "pool", f"a{n}", f"g{n}", pid, (wid,))
            self.tables["payment"][pid] = PaymentView(
                pid, "world", actor, "pool", "B0", 2, "conditioning", sid, f"a{n}", f"g{n}")
            self.tables["work"][wid] = WorkView(wid, "world", actor, sid, F(n*14400),
                                                F((n+1)*14400), fid)
            self.tables["feedback"][fid] = FeedbackView(fid, "world", actor, sid, wid, "target", "ref")
        for n, criterion in enumerate(("familiar-reception", "deliberate-cutoff", "changed-view-or-range")):
            tid, pid, perf, assess = (f"{k}{n}" for k in ("t", "tp", "perf", "assess"))
            self.tables["trial"][tid] = TrialView(tid, "world", actor, METHOD, "s0", "pool",
                f"ta{n}", f"tg{n}", perf, pid, criterion, assess)
            self.tables["payment"][pid] = PaymentView(pid, "world", actor, "pool", "B0", 2,
                "shared-sense-trial", tid, f"ta{n}", f"tg{n}")
            self.tables["performance"][perf] = PerformanceView(perf, "world", actor, METHOD,
                tid, pid, f"origin{n}", f"received{n}", f"cutoff{n}", f"view{n}")
            self.tables["assessment"][assess] = AssessmentView(assess, "world", actor,
                tid, perf, criterion, "demonstrated")

    def __getattr__(self, name):
        return self.tables[name].get


def test_start_proposes_one_grouped_payment_without_writing():
    req = request_session("world", "actor", "session", "pool", "attempt")
    assert (req.method, req.amount_b0) == (METHOD, 2)
    with pytest.raises(ValueError):
        request_session("world", "", "session", "pool", "attempt")


@pytest.mark.parametrize("actor", ["learner", "generated-87"])
def test_two_sessions_and_three_distinct_trials(actor):
    j = Journal(actor)
    assert acquisition_evidence(j, "world", actor, ("s0", "s1"), ("t0", "t1", "t2")) == (
        "assess2", "assess1", "assess0")
    assert acquisition_evidence(j, "world", actor, ("s0",), ("t0", "t1", "t2")) == ()
    assert acquisition_evidence(j, "world", actor, ("s0", "s1"), ("t0", "t1")) == ()


def test_interruption_resumes_without_new_payment():
    j = Journal()
    w = j.work("w0")
    j.tables["work"]["w0"] = replace(w, end=F(7200))
    assert conditioning_progress(j, "s0") == 7200
    j.tables["work"]["w0b"] = replace(w, receipt="w0b", start=F(7200), end=F(14400), feedback="f0b")
    j.tables["feedback"]["f0b"] = replace(j.feedback("f0"), receipt="f0b", work="w0b")
    j.tables["session"]["s0"] = replace(j.session("s0"), work=("w0", "w0b"))
    assert conditioning_progress(j, "s0") == 14400
    assert len(j.tables["payment"]) == 5


@pytest.mark.parametrize("change", [
    {"payer": "other"}, {"source": "other"}, {"unit": "J"}, {"amount": 1},
    {"amount": 2.0}, {"group": "other"}, {"obligation": "other"}, {"attempt": "other"},
])
def test_initiation_payment_must_match_group(change):
    j = Journal()
    j.tables["payment"]["p0"] = replace(j.payment("p0"), **change)
    with pytest.raises(ValueError):
        conditioning_progress(j, "s0")


@pytest.mark.parametrize("change", [
    {"learner": "other"}, {"session": "other"}, {"work": "other"}, {"reference": ""},
])
def test_feedback_must_join_actual_work(change):
    j = Journal()
    j.tables["feedback"]["f0"] = replace(j.feedback("f0"), **change)
    with pytest.raises(ValueError):
        conditioning_progress(j, "s0")


def test_overlapping_work_cannot_create_time():
    j = Journal()
    j.tables["work"]["extra"] = replace(j.work("w0"), receipt="extra", start=F(100), end=F(200))
    j.tables["session"]["s0"] = replace(j.session("s0"), work=("w0", "extra"))
    with pytest.raises(ValueError, match="overlapping"):
        conditioning_progress(j, "s0")


def test_overlapping_sessions_cannot_double_count_work():
    j = Journal()
    j.tables["work"]["w1"] = replace(j.work("w1"), start=F(0), end=F(14400))
    with pytest.raises(ValueError, match="overlaps across sessions"):
        acquisition_evidence(j, "world", "learner", ("s0", "s1"), ())


def test_paid_failure_and_duplicate_criterion_do_not_award():
    j = Journal()
    j.tables["assessment"]["assess2"] = replace(j.assessment("assess2"), result="failed")
    assert acquisition_evidence(j, "world", "learner", ("s0", "s1"), ("t0", "t1", "t2")) == ()
    assert j.payment("tp2").amount == 2
    with pytest.raises(ValueError, match="duplicate trial"):
        acquisition_evidence(j, "world", "learner", ("s0", "s1"), ("t0", "t1", "t1"))


def test_fabricated_demonstration_without_actual_receipt_fails():
    j = Journal()
    j.tables["performance"]["perf0"] = replace(j.performance("perf0"), received=None)
    with pytest.raises(ValueError, match="demonstrated performance"):
        acquisition_evidence(j, "world", "learner", ("s0", "s1"), ("t0", "t1", "t2"))


def test_foreign_assessment_and_reused_payment_fail():
    j = Journal()
    j.tables["assessment"]["assess0"] = replace(j.assessment("assess0"), actor="other")
    with pytest.raises(ValueError, match="foreign assessment"):
        acquisition_evidence(j, "world", "learner", ("s0", "s1"), ("t0", "t1", "t2"))
    j.tables["session"]["s1"] = replace(j.session("s1"), payment="p0")
    with pytest.raises(ValueError, match="reused initiation"):
        acquisition_evidence(j, "world", "learner", ("s0", "s1"), ())
