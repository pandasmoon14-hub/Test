"""Grouped DEC599 effects over native B0 and qualified time.

External source, fitting, control and observation authorities are isolated test
adapters. They do not constitute production admission.
"""
from copy import deepcopy
from dataclasses import replace
from fractions import Fraction as F

import pytest

from astra_runtime.domain.native_shared_sense import (
    Capture, Contact, Consent, Control, Endpoint, LinkInputs, Metric,
)
from astra_runtime.domain.native_shared_sense import (
    CloseLink, OpenLink, ReceiveLink, SenseHistory, restore_links, serialize_links,
    stage_close, stage_open, stage_receive,
)
from astra_runtime.domain.persistent_world_native_b0 import B0Admission, B0SourceBinding
from astra_runtime.domain.persistent_world_logical_time import (
    QualifiedTemporalEvidence, create_qualified_world1_time,
    digest_persistent_world_logical_time_state,
)
from astra_runtime.domain.persistent_world_runtime_composition import (
    digest_persistent_world_runtime_composition as world_digest,
    replace_persistent_world_runtime_logical_time_state,
)
from astra_runtime.domain.persistent_world_world_advancement import (
    admit_world1_conditioning_source, advance_qualified_world1_time,
)
from astra_runtime.kernel.command_envelope import create_command_envelope
from astra_runtime.myravant_play_application import MyravantPlayApplication

ACTOR = "astra:entity:terminal-traveler"


class StockAuthority:
    def __init__(self, binding):
        self.binding = binding

    def verify_admission(self, binding, receipt_id):
        if binding != self.binding or receipt_id != "astra:receipt:source-admitted":
            raise ValueError("unverified source")
        return B0Admission(binding, receipt_id, (100, 1), (10, 1))

    def authorize(self, state, request):
        if request.operation != "settle" or request.amount != (2, 1):
            raise ValueError("unqualified payment")
        return "astra:receipt:stock-" + request.command_id.split(":")[-1]


class TimeAuthority:
    def qualify_world(self, *, state, command):
        return QualifiedTemporalEvidence(campaign_id=state.logical_time_state.campaign_id,
            actor_id=command.source_actor_id, procedure_id=command.payload["procedure_id"],
            provider_version="test-v1",
            pre_time_digest=digest_persistent_world_logical_time_state(state.logical_time_state),
            owner_state_digest=world_digest(state), source_receipt_id="astra:receipt:time-source",
            maximum_si=(20000, 1), zero_duration_allowed=True)


def setup():
    app = MyravantPlayApplication.new()
    root = replace_persistent_world_runtime_logical_time_state(state=app.runtime_state,
        logical_time_state=create_qualified_world1_time(campaign_id=app.fixture.campaign_id))
    binding = B0SourceBinding(app.fixture.campaign_id, ACTOR, "astra:component:well",
                             "astra:constitution:test", "test-v1")
    stock = StockAuthority(binding)
    root = admit_world1_conditioning_source(state=root, binding=binding,
        receipt_id="astra:receipt:source-admitted", stock_authority=stock)
    return app, root, binding, stock, None, TimeAuthority()


def tick(root, temporal, name, seconds):
    command = create_command_envelope("astra:command:time-" + name, "qualified_elapsed", ACTOR,
        {"procedure_id": "dec599-conditioning-v1", "requested_si": [seconds, 1]})
    return advance_qualified_world1_time(state=root, command=command,
        expected_time_digest=digest_persistent_world_logical_time_state(root.logical_time_state),
        provider=temporal)



class Owners:
    def __init__(self, campaign):
        self.endpoints = {
            "a": Endpoint("a", "source", "port-a", "fit-a", "visual"),
            "b": Endpoint("b", ACTOR, "port-b", "fit-b", "visual"),
        }
        self.consents = {
            "ca": Consent("ca", "source", ACTOR, "visual", F(0), None),
            "cb": Consent("cb", ACTOR, "source", "visual", F(0), None),
        }
        self.contacts = {"contact": Contact("contact", "port-a", "port-b", F(0), F(20))}
        self.metrics = {"metric": Metric("metric", "source", ACTOR, F(4), F(30))}
        self.controls = {"control": Control("control", ACTOR, "shared-sense", 1, ())}
        self.captures = {"capture": Capture("capture", campaign, "source", "a", "visual", F(8))}

    def endpoint(self, identity):
        return self.endpoints.get(identity)

    def consent(self, identity):
        return self.consents.get(identity)

    def contact(self, identity):
        return self.contacts.get(identity)

    def metric(self, identity):
        return self.metrics.get(identity)

    def control(self, identity):
        return self.controls.get(identity)

    def capture(self, identity):
        return self.captures.get(identity)


def scenario():
    _, root, binding, stock_authority, _, temporal = setup()
    initial = root.native_conditioning[0].stock
    owners = Owners(binding.campaign_id)
    inputs = LinkInputs(binding.campaign_id, "link", "source", ACTOR,
        "a", "b", "ca", "cb", "contact", "metric", "control")
    first = tick(root, temporal, "pair", 4)
    opening = OpenLink("astra:command:open", "astra:coverage:first", "astra:attempt:open",
                       first.time_receipt.receipt_id, inputs, F(0))
    return root, binding, stock_authority, temporal, initial, owners, inputs, first, opening


def test_paid_open_reception_renewal_and_replay():
    root, binding, authority, temporal, initial, owners, inputs, first, opening = scenario()
    history, stock, record, retry = stage_open(history=SenseHistory(), stock=initial,
        event=opening, clock=first.state.logical_time_state, owners=owners, stock_authority=authority)
    assert not retry and stock.reserve == (8, 1)
    assert record.coverage.payment == stock.transitions[-1].receipt.receipt_id
    assert record.claim.actor == ACTOR and not record.claim.renewal
    same, same_stock, _, retry = stage_open(history=history, stock=stock, event=opening,
        clock=first.state.logical_time_state, owners=owners, stock_authority=authority)
    assert retry and same is history and same_stock is stock

    later = tick(first.state, temporal, "receive", 4)
    active = deepcopy(owners)
    active.metrics["metric"] = replace(active.metrics["metric"], at=F(8))
    active.controls["control"] = replace(active.controls["control"], occupied=("link",))
    reception = ReceiveLink("astra:command:receive", later.time_receipt.receipt_id,
                            opening.coverage, "capture", inputs)
    history, received, retry = stage_receive(history=history, stock=stock, event=reception,
        clock=later.state.logical_time_state, owners=active)
    assert not retry and received.reception == "capture"
    renewal = OpenLink("astra:command:renew", "astra:coverage:second", "astra:attempt:renew",
                       later.time_receipt.receipt_id, inputs, F(0), opening.coverage)
    history, stock, renewed, retry = stage_open(history=history, stock=stock, event=renewal,
        clock=later.state.logical_time_state, owners=active, stock_authority=authority)
    assert not retry and stock.reserve == (6, 1) and len(stock.transitions) == 2
    assert renewed.claim.renewal and renewed.coverage.start == F(8)
    roots = {opening.boundary: owners, reception.boundary: active}
    restored, restored_stock = restore_links(serialize_links(history), initial_stock=initial,
        clock=later.state.logical_time_state, owners_at=roots.__getitem__, stock_authority=authority)
    assert restored == history and restored_stock == stock
    material = serialize_links(history)
    material["records"][0]["coverage"]["end"] = [400, 1]
    with pytest.raises(ValueError, match="does not reproduce"):
        restore_links(material, initial_stock=initial, clock=later.state.logical_time_state,
            owners_at=roots.__getitem__, stock_authority=authority)


def test_refusal_does_not_debit_and_boundary_is_current():
    _, _, authority, _, initial, owners, inputs, first, opening = scenario()
    class Refused(type(authority)):
        def authorize(self, state, request):
            raise ValueError("source unavailable")

    with pytest.raises(ValueError, match="source unavailable"):
        stage_open(history=SenseHistory(), stock=initial, event=opening,
            clock=first.state.logical_time_state, owners=owners, stock_authority=Refused(initial.admission.binding))
    assert initial.reserve == (10, 1) and not initial.transitions
    owners.consents["cb"] = replace(owners.consents["cb"], withdrawn=F(4))
    with pytest.raises(ValueError, match="withdrawn"):
        stage_open(history=SenseHistory(), stock=initial, event=opening,
            clock=first.state.logical_time_state, owners=owners, stock_authority=authority)


def test_withdrawal_and_changed_endpoint_cannot_deliver():
    _, _, authority, temporal, initial, owners, inputs, first, opening = scenario()
    history, stock, _, _ = stage_open(history=SenseHistory(), stock=initial, event=opening,
        clock=first.state.logical_time_state, owners=owners, stock_authority=authority)
    later = tick(first.state, temporal, "receive", 4)
    owners.metrics["metric"] = replace(owners.metrics["metric"], at=F(8))
    owners.controls["control"] = replace(owners.controls["control"], occupied=("link",))
    owners.consents["ca"] = replace(owners.consents["ca"], withdrawn=F(8))
    reception = ReceiveLink("astra:command:receive", later.time_receipt.receipt_id,
                            opening.coverage, "capture", inputs)
    with pytest.raises(ValueError, match="withdrawn"):
        stage_receive(history=history, stock=stock, event=reception,
            clock=later.state.logical_time_state, owners=owners)
    with pytest.raises(ValueError, match="changed the paired"):
        stage_receive(history=history, stock=stock, event=replace(reception,
            inputs=replace(inputs, receiver_endpoint="other")),
            clock=later.state.logical_time_state, owners=owners)


def test_conflicting_command_and_duplicate_reception_refused():
    _, _, authority, temporal, initial, owners, inputs, first, opening = scenario()
    history, stock, _, _ = stage_open(history=SenseHistory(), stock=initial, event=opening,
        clock=first.state.logical_time_state, owners=owners, stock_authority=authority)
    with pytest.raises(ValueError, match="conflicting"):
        stage_open(history=history, stock=stock, event=replace(opening, attempt="astra:attempt:other"),
            clock=first.state.logical_time_state, owners=owners, stock_authority=authority)
    later = tick(first.state, temporal, "receive", 4)
    owners.metrics["metric"] = replace(owners.metrics["metric"], at=F(8))
    owners.controls["control"] = replace(owners.controls["control"], occupied=("link",))
    event = ReceiveLink("astra:command:receive", later.time_receipt.receipt_id,
                        opening.coverage, "capture", inputs)
    history, _, _ = stage_receive(history=history, stock=stock, event=event,
        clock=later.state.logical_time_state, owners=owners)
    with pytest.raises(ValueError, match="already delivered"):
        stage_receive(history=history, stock=stock, event=replace(event, command="astra:command:again"),
            clock=later.state.logical_time_state, owners=owners)



def test_withdrawal_releases_control_without_refund_or_delivery():
    _, binding, authority, temporal, initial, owners, inputs, first, opening = scenario()
    history, stock, _, _ = stage_open(history=SenseHistory(), stock=initial, event=opening,
        clock=first.state.logical_time_state, owners=owners, stock_authority=authority)
    cutoff = tick(first.state, temporal, "cutoff", 2)
    owners.consents["cb"] = replace(owners.consents["cb"], withdrawn=F(6))
    close = CloseLink("astra:command:close", cutoff.time_receipt.receipt_id, opening.coverage, "withdrawal")
    history, record, retry = stage_close(history=history, stock=stock, event=close,
        clock=cutoff.state.logical_time_state, owners=owners)
    assert not retry and record.claim.release and stock.reserve == (8, 1)
    same, _, retry = stage_close(history=history, stock=stock, event=close,
        clock=cutoff.state.logical_time_state, owners=owners)
    assert retry and same is history
    with pytest.raises(ValueError, match="closed"):
        stage_receive(history=history, stock=stock,
            event=ReceiveLink("astra:command:late", close.boundary, opening.coverage, "capture", inputs),
            clock=cutoff.state.logical_time_state, owners=owners)
    roots = {opening.boundary: Owners(binding.campaign_id), close.boundary: owners}
    restored, restored_stock = restore_links(serialize_links(history), initial_stock=initial,
        clock=cutoff.state.logical_time_state, owners_at=roots.__getitem__, stock_authority=authority)
    assert restored == history and restored_stock == stock


def test_expiry_requires_exact_boundary_and_blocks_renewal_after_close():
    _, _, authority, temporal, initial, owners, inputs, first, opening = scenario()
    history, stock, _, _ = stage_open(history=SenseHistory(), stock=initial, event=opening,
        clock=first.state.logical_time_state, owners=owners, stock_authority=authority)
    early = CloseLink("astra:command:close", opening.boundary, opening.coverage, "expiry")
    with pytest.raises(ValueError, match="not expired"):
        stage_close(history=history, stock=stock, event=early,
            clock=first.state.logical_time_state, owners=owners)
    end = tick(first.state, temporal, "expiry", 4)
    owners.metrics["metric"] = replace(owners.metrics["metric"], at=F(8))
    owners.controls["control"] = replace(owners.controls["control"], occupied=("link",))
    history, record, _ = stage_close(history=history, stock=stock,
        event=replace(early, boundary=end.time_receipt.receipt_id),
        clock=end.state.logical_time_state, owners=owners)
    assert record.claim.release
    renewal = OpenLink("astra:command:renew", "astra:coverage:second", "astra:attempt:renew",
                       end.time_receipt.receipt_id, inputs, F(0), opening.coverage)
    with pytest.raises(ValueError, match="closed"):
        stage_open(history=history, stock=stock, event=renewal,
            clock=end.state.logical_time_state, owners=owners, stock_authority=authority)


@pytest.mark.parametrize("failed", [False, True])
def test_native_paid_instruction_trials_and_evidence_join(failed):
    from astra_runtime.domain.native_shared_sense_acquisition import (
        AssessTrial, AssessmentView, FeedbackView, PerformanceView, StartTrial,
        TrialHistory, TrialReader, WorkView, acquisition_evidence,
        replay_trials, restore_trials, serialize_trials, stage_trial_assessment, stage_trial_start,
    )
    from astra_runtime.domain.persistent_world_native_conditioning import (
        ConditioningEvent, conditioning_reader,
    )
    from astra_runtime.domain.persistent_world_world_advancement import (
        advance_world1_conditioning, commit_world1_conditioning,
    )
    from astra_runtime.domain.persistent_world_logical_time import (
        fingerprint_persistent_world_logical_time_command,
    )
    from astra_runtime.kernel.record_identity import build_record_id

    class Activity:
        def __init__(self):
            self.works, self.feedbacks, self.performances, self.assessments = {}, {}, {}, {}

        def authorize_event(self, state, event, clock):
            return "astra:receipt:eligibility-" + event.command_id.split(":")[-1]

        def reader(self, clock):
            return self

        def work(self, identity):
            return self.works.get(identity)

        def feedback(self, identity):
            return self.feedbacks.get(identity)

        def performance(self, identity):
            return self.performances.get(identity)

        def assessment(self, identity):
            return self.assessments.get(identity)

        def payment(self, identity):
            return None

    class TrialAuthority:
        def authorize_start(self, event, stock, clock):
            return "astra:receipt:trial-start-" + event.trial.split(":")[-1]

        def authorize_assessment(self, event, start, clock):
            return "astra:receipt:trial-assess-" + event.trial.split(":")[-1]

    _, root, binding, stock_authority, _, temporal = setup()
    activity = Activity()
    initial = root.native_conditioning[0].stock
    current = tick(root, temporal, "begin", 0)
    root, boundary = current.state, current.time_receipt
    for i in range(2):
        sid, attempt = f"astra:session:s{i}", f"astra:attempt:s{i}"
        event = ConditioningEvent(f"astra:command:start-s{i}", "start", sid, attempt, boundary.receipt_id)
        root, _, _ = commit_world1_conditioning(state=root, binding=binding, event=event,
            expected_digest=root.native_conditioning[0].digest(), stock_authority=stock_authority,
            authority=activity)
        wid, fid = f"astra:work:w{i}", f"astra:feedback:f{i}"
        activity.works[wid] = WorkView(wid, binding.campaign_id, ACTOR, sid,
                                      F(i * 14400), F((i + 1) * 14400), fid)
        activity.feedbacks[fid] = FeedbackView(fid, binding.campaign_id, ACTOR, sid, wid,
                                              "astra:target:visual", f"astra:reference:r{i}")
        command = create_command_envelope(f"astra:command:time-work{i}", "qualified_elapsed", ACTOR,
            {"procedure_id": "dec599-conditioning-v1", "requested_si": [14400, 1]})
        rid = build_record_id("time_receipt", fingerprint_persistent_world_logical_time_command(command)[:24])
        work = ConditioningEvent(f"astra:command:work{i}", "work", sid, attempt, rid, wid)
        root, boundary, _ = advance_world1_conditioning(state=root, binding=binding, event=work,
            time_command=command,
            expected_time_digest=digest_persistent_world_logical_time_state(root.logical_time_state),
            expected_conditioning_digest=root.native_conditioning[0].digest(),
            temporal_provider=temporal, stock_authority=stock_authority, authority=activity)
    group = root.native_conditioning[0]
    assert group.stock.reserve == (6, 1)
    instruction_stock = group.stock
    external = conditioning_reader(group, root.logical_time_state, activity)
    history, stock = TrialHistory(), instruction_stock
    trial_authority = TrialAuthority()
    events, roots = [], {}
    for i, criterion in enumerate(("familiar-reception", "deliberate-cutoff", "changed-view-or-range")):
        point = tick(root, temporal, f"trial{i}", 0)
        root = point.state
        tid = f"astra:trial:t{i}"
        start = StartTrial(f"astra:command:trial{i}", tid, "astra:session:s0",
            f"astra:attempt:t{i}", point.time_receipt.receipt_id, criterion)
        history, stock, paid, retry = stage_trial_start(history=history, stock=stock, event=start,
            clock=root.logical_time_state, reader=external, authority=trial_authority,
            stock_authority=stock_authority)
        assert not retry and paid.payment == stock.transitions[-1].receipt.receipt_id
        pid, aid = f"astra:performance:p{i}", f"astra:assessment:a{i}"
        activity.performances[pid] = PerformanceView(pid, binding.campaign_id, ACTOR,
            "DEC599.shared-sense.visual", tid, paid.payment, f"astra:origin:o{i}",
            f"astra:received:r{i}" if i != 1 else None,
            f"astra:cutoff:c{i}" if i == 1 else None,
            f"astra:view:v{i}" if i == 2 else None)
        activity.assessments[aid] = AssessmentView(aid, binding.campaign_id, ACTOR, tid, pid,
            criterion, "failed" if failed and i == 0 else "demonstrated")
        assess = AssessTrial(f"astra:command:assess{i}", tid, point.time_receipt.receipt_id, pid, aid)
        if i == 0:
            # Equal SI coordinates can still have different causal positions.
            with pytest.raises(ValueError, match="chronology reversed"):
                replay_trials((start, replace(assess, boundary=boundary.receipt_id)),
                    initial_stock=instruction_stock, clock=root.logical_time_state,
                    reader_at=lambda _: external, authority=trial_authority,
                    stock_authority=stock_authority)
        history, _, retry = stage_trial_assessment(history=history, stock=stock, event=assess,
            clock=root.logical_time_state, reader=external, authority=trial_authority)
        assert not retry
        events.extend((start, assess))
        roots[point.time_receipt.receipt_id] = external
    assert stock.reserve == (0, 1)
    reader = TrialReader(history, stock, external)
    evidence = acquisition_evidence(reader, binding.campaign_id, ACTOR,
        ("astra:session:s0", "astra:session:s1"), tuple(f"astra:trial:t{i}" for i in range(3)))
    assert len(evidence) == (0 if failed else 3)
    assert len(set(evidence)) == len(evidence)
    from importlib.util import find_spec
    # #601 is a separate candidate. Exercise its grant when composed.
    if find_spec("astra_runtime.domain.persistent_world_native_competency") is not None:
        from astra_runtime.domain.persistent_world_native_competency import (
            CompetencyRequest, create_native_competency, commit_native_competency,
            serialize_native_competency, restore_native_competency,
        )
        class GrantAuthority:
            def resolve(self, request):
                return reader, "astra:receipt:verified-trial-root"
        competency = create_native_competency(campaign_id=binding.campaign_id, actor_id=ACTOR)
        request = CompetencyRequest("astra:command:grant", binding.campaign_id, ACTOR,
            world_digest(root), ("astra:session:s0", "astra:session:s1"),
            tuple(f"astra:trial:t{i}" for i in range(3)))
        if failed:
            with pytest.raises(ValueError, match="three demonstrated"):
                commit_native_competency(state=competency, request=request,
                    expected_digest=competency.digest(), authority=GrantAuthority())
        else:
            competency, receipt, retry = commit_native_competency(state=competency, request=request,
                expected_digest=competency.digest(), authority=GrantAuthority())
            assert not retry and receipt.evidence_ids == evidence
            assert restore_native_competency(serialize_native_competency(competency),
                campaign_id=binding.campaign_id, actor_id=ACTOR, authority=GrantAuthority()) == competency
    extra = StartTrial("astra:command:extra", "astra:trial:extra", "astra:session:s0",
        "astra:attempt:extra", point.time_receipt.receipt_id, "familiar-reception")
    with pytest.raises(ValueError, match="insufficient"):
        stage_trial_start(history=history, stock=stock, event=extra, clock=root.logical_time_state,
            reader=external, authority=trial_authority, stock_authority=stock_authority)
    restored, restored_stock = restore_trials(serialize_trials(history), initial_stock=instruction_stock,
        clock=root.logical_time_state, reader_at=roots.__getitem__, authority=trial_authority,
        stock_authority=stock_authority)
    assert restored == history and restored_stock == stock
    corrupted = serialize_trials(history)
    corrupted["records"][1]["view"]["criterion"] = "deliberate-cutoff"
    with pytest.raises(ValueError, match="does not reproduce"):
        restore_trials(corrupted, initial_stock=instruction_stock, clock=root.logical_time_state,
            reader_at=roots.__getitem__, authority=trial_authority, stock_authority=stock_authority)
