"""Isolated owner adapters exercise grouped DEC636 commitment and replay."""
from dataclasses import replace
from fractions import Fraction
import json

import pytest

from astra_runtime.domain.native_shared_sense_acquisition import FeedbackView, WorkView
from astra_runtime.domain.persistent_world_logical_time import (
    QualifiedTemporalEvidence, create_qualified_world1_time,
    digest_persistent_world_logical_time_state,
)
from astra_runtime.domain.persistent_world_native_b0 import B0Admission, B0SourceBinding
from astra_runtime.domain.persistent_world_native_conditioning import (
    ConditioningEvent, NativeConditioningError, conditioning_reader,
)
from astra_runtime.domain.persistent_world_runtime_composition import (
    digest_persistent_world_runtime_composition as world_digest,
    replace_persistent_world_runtime_logical_time_state,
)
from astra_runtime.domain.persistent_world_world_advancement import (
    admit_world1_conditioning_source, advance_qualified_world1_time, commit_world1_conditioning,
    advance_world1_conditioning,
)
from astra_runtime.domain.persistent_world_component_checkpoint import (
    write_persistent_world_world1_checkpoint, restore_persistent_world_world1_checkpoint,
)
from astra_runtime.domain.persistent_world_local_checkpoint_restore import PersistentWorldCheckpointEvidenceError
from astra_runtime.kernel.command_envelope import create_command_envelope
from astra_runtime.myravant_play_application import MyravantPlayApplication

ACTOR = "astra:entity:terminal-traveler"
SOURCE = "astra:component:well"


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


class ConditioningAuthority:
    def __init__(self):
        self.works, self.feedbacks = {}, {}

    def authorize_event(self, state, event, clock):
        if event.kind == "work" and event.work_id not in self.works:
            raise ValueError("unverified work")
        return "astra:receipt:eligibility-" + event.command_id.split(":")[-1]

    def reader(self, clock):
        return self

    def work(self, identity):
        return self.works.get(identity)

    def feedback(self, identity):
        return self.feedbacks.get(identity)


class TimeAuthority:
    """Historical root map stands in for the backend inventory in this test."""
    def __init__(self):
        self.evidence = {}

    def qualify_world(self, *, state, command):
        evidence = QualifiedTemporalEvidence(campaign_id=state.logical_time_state.campaign_id,
            actor_id=command.source_actor_id, procedure_id=command.payload["procedure_id"],
            provider_version="test-v1", pre_time_digest=digest_persistent_world_logical_time_state(state.logical_time_state),
            owner_state_digest=world_digest(state), source_receipt_id="astra:receipt:time-source",
            maximum_si=(20000, 1), zero_duration_allowed=True)
        self.evidence[evidence.pre_time_digest] = evidence.owner_state_digest
        return evidence

    def qualify(self, *, state, command):
        digest = digest_persistent_world_logical_time_state(state)
        return QualifiedTemporalEvidence(campaign_id=state.campaign_id, actor_id=command.source_actor_id,
            procedure_id=command.payload["procedure_id"], provider_version="test-v1",
            pre_time_digest=digest, owner_state_digest=self.evidence[digest],
            source_receipt_id="astra:receipt:time-source", maximum_si=(20000, 1),
            zero_duration_allowed=True)


def setup():
    app = MyravantPlayApplication.new()
    root = replace_persistent_world_runtime_logical_time_state(state=app.runtime_state,
        logical_time_state=create_qualified_world1_time(campaign_id=app.fixture.campaign_id))
    binding = B0SourceBinding(app.fixture.campaign_id, ACTOR, SOURCE, "astra:constitution:test", "test-v1")
    stock, authority, temporal = StockAuthority(binding), ConditioningAuthority(), TimeAuthority()
    root = admit_world1_conditioning_source(state=root, binding=binding,
        receipt_id="astra:receipt:source-admitted", stock_authority=stock)
    return app, root, binding, stock, authority, temporal


def tick(root, temporal, name, seconds):
    command = create_command_envelope("astra:command:time-" + name, "qualified_elapsed", ACTOR,
        {"procedure_id": "dec599-conditioning-v1", "requested_si": [seconds, 1]})
    return advance_qualified_world1_time(state=root, command=command,
        expected_time_digest=digest_persistent_world_logical_time_state(root.logical_time_state),
        provider=temporal)


def work_tick(root, binding, stock, authority, temporal, name, seconds, work_id, *, actor=ACTOR):
    from astra_runtime.domain.persistent_world_logical_time import fingerprint_persistent_world_logical_time_command
    from astra_runtime.kernel.record_identity import build_record_id
    command = create_command_envelope("astra:command:time-" + name, "qualified_elapsed", actor,
        {"procedure_id": "dec599-conditioning-v1", "requested_si": [seconds, 1]})
    receipt_id = build_record_id("time_receipt", fingerprint_persistent_world_logical_time_command(command)[:24])
    ev = ConditioningEvent("astra:command:" + name, "work", "astra:session:one",
        "astra:attempt:one", receipt_id, work_id)
    return advance_world1_conditioning(state=root, binding=binding, event=ev, time_command=command,
        expected_time_digest=digest_persistent_world_logical_time_state(root.logical_time_state),
        expected_conditioning_digest=root.native_conditioning[0].digest(),
        temporal_provider=temporal, stock_authority=stock, authority=authority)


def event(kind, name, time, work=None):
    return ConditioningEvent("astra:command:" + name, kind, "astra:session:one",
        "astra:attempt:one", time.receipt_id, work)


def commit(root, binding, stock, authority, ev):
    return commit_world1_conditioning(state=root, binding=binding, event=ev,
        expected_digest=root.native_conditioning[0].digest(), stock_authority=stock, authority=authority)


def test_start_pause_resume_complete_and_restore(tmp_path):
    app, root, binding, stock, authority, temporal = setup()
    start = tick(root, temporal, "start", 0)
    root, receipt, retry = commit(start.state, binding, stock, authority, event("start", "start", start.time_receipt))
    assert not retry and root.native_conditioning[0].stock.reserve == (8, 1)
    assert receipt.payment_id and receipt.post_digest == root.native_conditioning[0].digest()
    same, _, retry = commit(root, binding, stock, authority, event("start", "start", start.time_receipt))
    assert retry and same is root
    authority.works["astra:work:first"] = WorkView("astra:work:first", binding.campaign_id, ACTOR,
        "astra:session:one", Fraction(0), Fraction(7200), "astra:feedback:first")
    authority.feedbacks["astra:feedback:first"] = FeedbackView("astra:feedback:first", binding.campaign_id,
        ACTOR, "astra:session:one", "astra:work:first", "astra:target:visual", "astra:reference:one")
    root, first_time, _ = work_tick(root, binding, stock, authority, temporal, "first", 7200, "astra:work:first")
    root, _, _ = commit(root, binding, stock, authority, event("pause", "pause", first_time))
    from astra_runtime.domain.persistent_world_world_advancement import PersistentWorldWorldAdvancementError
    with pytest.raises(PersistentWorldWorldAdvancementError, match="qualified time"):
        commit(root, binding, stock, authority, event("work", "bad", first_time, "astra:work:first"))
    root, _, _ = commit(root, binding, stock, authority, event("resume", "resume", first_time))
    authority.works["astra:work:second"] = WorkView("astra:work:second", binding.campaign_id, ACTOR,
        "astra:session:one", Fraction(7200), Fraction(14400), "astra:feedback:second")
    authority.feedbacks["astra:feedback:second"] = FeedbackView("astra:feedback:second", binding.campaign_id,
        ACTOR, "astra:session:one", "astra:work:second", "astra:target:visual", "astra:reference:two")
    root, _, _ = work_tick(root, binding, stock, authority, temporal, "second", 7200, "astra:work:second")
    group = root.native_conditioning[0]
    assert group.stock.reserve == (8, 1) and len(group.stock.transitions) == 1
    assert group.sessions[0].status == "complete"
    reader = conditioning_reader(group, root.logical_time_state, authority)
    from astra_runtime.domain.native_shared_sense_acquisition import conditioning_progress
    assert conditioning_progress(reader, "astra:session:one") == 14400
    path = tmp_path / "native.json"
    write_persistent_world_world1_checkpoint(state=root, checkpoint_path=path,
        qualification_evidence=app.fixture.checkpoint_qualification)
    assert json.loads(path.read_text())["format_version"] == 6
    args = dict(checkpoint_path=path, expected_campaign_id=binding.campaign_id,
        expected_initial_open_states=app.fixture.initial_object_open_states,
        expected_initial_lit_states=app.fixture.initial_object_lit_states,
        expected_initial_representation_digest=app.fixture.provenance.initial_state_digest,
        expected_initial_representation=app.fixture.initial_state.representation,
        qualified_provider=temporal, stock_authority=stock, conditioning_authority=authority)
    restored = restore_persistent_world_world1_checkpoint(**args)
    assert world_digest(restored) == world_digest(root)
    assert restored.native_conditioning == root.native_conditioning
    material = json.loads(path.read_text())
    material["authoritative_payload"]["components"]["native_conditioning"][0]["sessions"][0]["status"] = "active"
    import hashlib
    material["integrity_digest"] = hashlib.sha256(json.dumps(material["authoritative_payload"],
        sort_keys=True, separators=(",", ":"), ensure_ascii=True, allow_nan=False).encode()).hexdigest()
    path.write_text(json.dumps(material, sort_keys=True, separators=(",", ":"), ensure_ascii=True))
    with pytest.raises(PersistentWorldCheckpointEvidenceError):
        restore_persistent_world_world1_checkpoint(**args)


def test_failed_start_cannot_debit_or_create_session():
    _, root, binding, stock, authority, temporal = setup()
    start = tick(root, temporal, "start", 0)

    class Refuse(StockAuthority):
        def authorize(self, state, request):
            raise ValueError("source unavailable")

    with pytest.raises(ValueError, match="source unavailable"):
        commit(start.state, binding, Refuse(binding), authority, event("start", "start", start.time_receipt))
    assert start.state.native_conditioning[0].stock.reserve == (10, 1)
    assert not start.state.native_conditioning[0].sessions


def test_group_retry_and_unsafe_time_refusal():
    from astra_runtime.domain.persistent_world_world_advancement import PersistentWorldWorldAdvancementError
    _, root, binding, stock, authority, temporal = setup()
    start = tick(root, temporal, "start", 0)
    root, _, _ = commit(start.state, binding, stock, authority, event("start", "start", start.time_receipt))
    with pytest.raises(PersistentWorldWorldAdvancementError, match="grouped"):
        tick(root, temporal, "unbound", 1)
    authority.works["astra:work:part"] = WorkView("astra:work:part", binding.campaign_id, ACTOR,
        "astra:session:one", Fraction(0), Fraction(10), "astra:feedback:part")
    authority.feedbacks["astra:feedback:part"] = FeedbackView("astra:feedback:part", binding.campaign_id,
        ACTOR, "astra:session:one", "astra:work:part", "astra:target:visual", "astra:reference:one")
    first, time, receipt = work_tick(root, binding, stock, authority, temporal, "part", 10, "astra:work:part")
    again, same_time, same_receipt = work_tick(first, binding, stock, authority, temporal, "part", 10, "astra:work:part")
    assert again is first and same_time == time and same_receipt == receipt
    with pytest.raises(PersistentWorldWorldAdvancementError, match="conflicting"):
        work_tick(first, binding, stock, authority, temporal, "part", 11, "astra:work:part")
    with pytest.raises(PersistentWorldWorldAdvancementError, match="unsupported"):
        work_tick(first, binding, stock, authority, temporal, "too-long", 14400, "astra:work:part")


def test_missing_feedback_cannot_commit_time_or_credit():
    _, root, binding, stock, authority, temporal = setup()
    start = tick(root, temporal, "start", 0)
    root, _, _ = commit(start.state, binding, stock, authority, event("start", "start", start.time_receipt))
    authority.works["astra:work:part"] = WorkView("astra:work:part", binding.campaign_id, ACTOR,
        "astra:session:one", Fraction(0), Fraction(10), "astra:feedback:missing")
    digest = world_digest(root)
    with pytest.raises(ValueError, match="feedback"):
        work_tick(root, binding, stock, authority, temporal, "part", 10, "astra:work:part")
    assert world_digest(root) == digest and root.logical_time_state.elapsed_si == (0, 1)


def short_session():
    app, root, binding, stock, authority, temporal = setup()
    start = tick(root, temporal, "start", 0)
    root, _, _ = commit(start.state, binding, stock, authority, event("start", "start", start.time_receipt))
    authority.works["astra:work:part"] = WorkView("astra:work:part", binding.campaign_id, ACTOR,
        "astra:session:one", Fraction(0), Fraction(10), "astra:feedback:part")
    authority.feedbacks["astra:feedback:part"] = FeedbackView("astra:feedback:part", binding.campaign_id,
        ACTOR, "astra:session:one", "astra:work:part", "astra:target:visual", "astra:reference:one")
    return app, root, binding, stock, authority, temporal


def test_single_learner_cannot_borrow_another_actors_work_span():
    _, root, binding, stock, authority, temporal = short_session()
    prior = world_digest(root)
    with pytest.raises(ValueError, match="learner"):
        work_tick(root, binding, stock, authority, temporal, "part", 10, "astra:work:part",
                  actor="astra:entity:other-actor")
    assert world_digest(root) == prior
    assert root.native_conditioning[0].stock.reserve == (8, 1)
    assert root.logical_time_state.elapsed_si == (0, 1)
    valid, _, _ = work_tick(root, binding, stock, authority, temporal, "part", 10, "astra:work:part")
    assert valid.native_conditioning[0].sessions[0].work == ("astra:work:part",)
    assert valid.native_conditioning[0].stock.reserve == (8, 1)


def test_source_admission_receipt_cannot_be_consumed_by_a_second_well():
    _, root, binding, _, _, _ = setup()
    second = replace(binding, source_id="astra:component:second-well")
    with pytest.raises(ValueError, match="admission"):
        admit_world1_conditioning_source(state=root, binding=second,
            receipt_id="astra:receipt:source-admitted", stock_authority=StockAuthority(second))
    assert len(root.native_conditioning) == 1

    class OtherSource(StockAuthority):
        def verify_admission(self, binding, receipt_id):
            assert binding == self.binding and receipt_id == "astra:receipt:other-source"
            return B0Admission(binding, receipt_id, (100, 1), (0, 1))

    distinct = admit_world1_conditioning_source(state=root, binding=second,
        receipt_id="astra:receipt:other-source", stock_authority=OtherSource(second))
    assert [g.stock.reserve for g in distinct.native_conditioning] == [(10, 1), (0, 1)]


def checkpoint_handles(app, binding, stock, authority, temporal, tmp_path):
    path = tmp_path / "training.json"

    def save(root):
        write_persistent_world_world1_checkpoint(state=root, checkpoint_path=path,
            qualification_evidence=app.fixture.checkpoint_qualification)

    def load():
        return restore_persistent_world_world1_checkpoint(
            checkpoint_path=path, expected_campaign_id=binding.campaign_id,
            expected_initial_open_states=app.fixture.initial_object_open_states,
            expected_initial_lit_states=app.fixture.initial_object_lit_states,
            expected_initial_representation_digest=app.fixture.provenance.initial_state_digest,
            expected_initial_representation=app.fixture.initial_state.representation,
            qualified_provider=temporal, stock_authority=stock, conditioning_authority=authority)

    return path, save, load


@pytest.mark.parametrize("change", ["missing-work", "partial-feedback-span"])
def test_replay_requires_the_same_complete_paid_work_interval(tmp_path, change):
    import hashlib
    app, start, binding, stock, authority, temporal = short_session()
    path, save, load = checkpoint_handles(app, binding, stock, authority, temporal, tmp_path)
    save(start)
    prefix = json.loads(path.read_text())
    assert world_digest(load()) == world_digest(start)
    final, _, _ = work_tick(start, binding, stock, authority, temporal, "part", 10, "astra:work:part")
    save(final)
    assert world_digest(load()) == world_digest(final)
    if change == "missing-work":
        data = json.loads(path.read_text())
        payload = data["authoritative_payload"]
        payload["components"]["native_conditioning"] = (
            prefix["authoritative_payload"]["components"]["native_conditioning"])
        data["integrity_digest"] = hashlib.sha256(json.dumps(
            payload, sort_keys=True, separators=(",", ":"), ensure_ascii=True, allow_nan=False,
        ).encode()).hexdigest()
        path.write_text(json.dumps(data, sort_keys=True, separators=(",", ":"), ensure_ascii=True))
    else:
        # Same work ID, same end, fewer seconds. Replaying a shorter work
        # interval previously produced the same session and payment receipts.
        authority.works["astra:work:part"] = replace(authority.works["astra:work:part"], start=Fraction(2))
    before = path.read_bytes()
    with pytest.raises(PersistentWorldCheckpointEvidenceError, match="conditioning"):
        load()
    assert path.read_bytes() == before


def test_paused_time_is_not_a_missing_work_interval(tmp_path):
    app, root, binding, stock, authority, temporal = short_session()
    _, save, load = checkpoint_handles(app, binding, stock, authority, temporal, tmp_path)
    first, boundary, _ = work_tick(root, binding, stock, authority, temporal, "part", 10, "astra:work:part")
    paused, _, _ = commit(first, binding, stock, authority, event("pause", "rest", boundary))
    rest = tick(paused, temporal, "rest", 20)
    resumed, _, _ = commit(rest.state, binding, stock, authority, event("resume", "back", rest.time_receipt))
    for candidate in (first, paused, rest.state, resumed):
        save(candidate)
        restored = load()
        assert world_digest(restored) == world_digest(candidate)
        assert restored.native_conditioning[0].stock.reserve == (8, 1)
        assert len(restored.native_conditioning[0].stock.transitions) == 1


def test_unjoined_time_cannot_be_written_over_a_valid_paid_prefix(tmp_path):
    app, root, binding, stock, authority, temporal = short_session()
    path, save, load = checkpoint_handles(app, binding, stock, authority, temporal, tmp_path)
    save(root)
    prefix = path.read_bytes()
    final, _, _ = work_tick(root, binding, stock, authority, temporal, "part", 10, "astra:work:part")
    unfinished = replace_persistent_world_runtime_logical_time_state(
        state=root, logical_time_state=final.logical_time_state)
    with pytest.raises(PersistentWorldCheckpointEvidenceError, match="conditioning"):
        save(unfinished)
    assert path.read_bytes() == prefix and world_digest(load()) == world_digest(root)


def test_idle_conditioning_cannot_hide_an_unjoined_consequential_prefix(tmp_path):
    from tests.test_qualified_world1_time import TestProvider, advance, command
    from astra_runtime.domain.persistent_world_logical_time import QualifiedTemporalBoundary, serialize_persistent_world_logical_time_state
    from astra_runtime.domain.persistent_world_component_checkpoint import (
        build_persistent_world_world1_checkpoint_envelope, _canonical_bytes, _sha256_bytes,
    )
    app, root, binding, stock, authority, _ = setup()
    fixture = app.fixture
    boundary = QualifiedTemporalBoundary(kind="consent_expiry", remaining_si=(1, 1),
        owner_receipt_id="astra:receipt:unjoined")
    provider = TestProvider((boundary,))
    _, staged = advance(root.logical_time_state, command(), provider)
    malformed = replace_persistent_world_runtime_logical_time_state(state=root, logical_time_state=staged.state)
    path = tmp_path / "native.json"
    path.write_bytes(b"surviving checkpoint")
    with pytest.raises(PersistentWorldCheckpointEvidenceError):
        write_persistent_world_world1_checkpoint(state=malformed, checkpoint_path=path,
            qualification_evidence=fixture.checkpoint_qualification)
    assert path.read_bytes() == b"surviving checkpoint"
    envelope = build_persistent_world_world1_checkpoint_envelope(state=root,
        qualification_evidence=fixture.checkpoint_qualification)
    envelope["authoritative_payload"]["components"]["logical_time"] = serialize_persistent_world_logical_time_state(staged.state)
    envelope["integrity_digest"] = _sha256_bytes(_canonical_bytes(envelope["authoritative_payload"]))
    path.write_bytes(_canonical_bytes(envelope))
    with pytest.raises(PersistentWorldCheckpointEvidenceError):
        restore_persistent_world_world1_checkpoint(
            checkpoint_path=path, expected_campaign_id=fixture.campaign_id,
            expected_initial_open_states=fixture.initial_object_open_states,
            expected_initial_lit_states=fixture.initial_object_lit_states,
            expected_initial_representation_digest=fixture.provenance.initial_state_digest,
            expected_initial_representation=fixture.initial_state.representation,
            qualified_provider=provider, stock_authority=stock, conditioning_authority=authority)
