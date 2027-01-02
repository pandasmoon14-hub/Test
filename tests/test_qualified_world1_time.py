"""Contract tests. The provider below is isolated test evidence, never a runtime owner."""
from dataclasses import replace
from fractions import Fraction
import json

import pytest

from astra_runtime.domain.persistent_world_logical_time import (
    InvalidPersistentWorldLogicalTimeRequestError as Invalid,
    PersistentWorldLogicalTimeReplayError as ReplayError,
    PersistentWorldLogicalTimeRetryConflictError as Conflict,
    PersistentWorldLogicalTimeStaleStateError as Stale,
    QualifiedTemporalBoundary, QualifiedTemporalEvidence,
    commit_qualified_world1_time, commit_prepared_persistent_world_logical_time,
    create_qualified_world1_time, create_persistent_world_logical_time_state,
    digest_persistent_world_logical_time_state as digest,
    prepare_qualified_world1_time, replay_persistent_world_logical_time,
    restore_persistent_world_logical_time_state as restore,
    serialize_persistent_world_logical_time_state as serialize,
)
from astra_runtime.kernel.command_envelope import create_command_envelope

CAMPAIGN = "astra:campaign:qualified-test"
ACTOR = "astra:entity:qualified-test"


class TestProvider:
    __test__ = False

    def __init__(self, boundaries=(), maximum=(100, 1), zero=False, resolved=()):
        self.boundaries = boundaries
        self.maximum = maximum
        self.zero = zero
        self.resolved = resolved

    def qualify(self, *, state, command):
        # This isolated adapter stands in for a complete owner-root inventory.
        return QualifiedTemporalEvidence(
            campaign_id=state.campaign_id, actor_id=command.source_actor_id,
            procedure_id=command.payload["procedure_id"], provider_version="test-provider-v1",
            pre_time_digest=digest(state), owner_state_digest=digest(state),
            source_receipt_id="astra:receipt:qualified-source",
            maximum_si=self.maximum, boundaries=self.boundaries,
            zero_duration_allowed=self.zero, resolved_boundaries=self.resolved,
        )


def command(name="attempt-1", duration=(8, 1), actor=ACTOR):
    return create_command_envelope(name, "qualified_elapsed", actor, {
        "procedure_id": "test-procedure-v1", "requested_si": list(duration)})


def advance(state, cmd, provider):
    p = prepare_qualified_world1_time(state=state, command=cmd,
        expected_pre_state_digest=digest(state), provider=provider)
    return p, commit_qualified_world1_time(state=state, prepared=p, command=cmd, provider=provider)


def test_shared_span_clips_to_all_equal_earliest_boundaries():
    bounds = tuple(QualifiedTemporalBoundary(kind=k, remaining_si=t, owner_receipt_id="astra:receipt:" + r)
        for k, t, r in (("due_activity", (7, 2), "due"),
                        ("consent_expiry", (5, 2), "consent"),
                        ("source_exhaustion", (5, 2), "stock")))
    state = create_qualified_world1_time(campaign_id=CAMPAIGN)
    p, result = advance(state, command(), TestProvider(bounds))
    assert state.elapsed_si == (0, 1)
    assert result.state.elapsed_si == (5, 2)
    assert result.state.logical_position == 1
    assert {b["owner_receipt_id"] for b in p.state_delta.payload["reached_boundaries"]} == {"astra:receipt:consent", "astra:receipt:stock"}
    assert p.state_delta.payload["span_si"] == [5, 2]


def test_split_exact_totals_and_distinct_causal_history():
    origin = create_qualified_world1_time(campaign_id=CAMPAIGN)
    _, whole = advance(origin, command("whole", (10, 3)), TestProvider())
    _, first = advance(origin, command("first", (4, 3)), TestProvider())
    _, second = advance(first.state, command("second", (2, 1)), TestProvider())
    assert whole.state.elapsed_si == second.state.elapsed_si == (10, 3)
    assert digest(whole.state) != digest(second.state)
    assert Fraction(*second.state.elapsed_si) == Fraction(10, 3)


@pytest.mark.parametrize("duration", [(1, 0), (-1, 2), (2, 4), (True, 1), (1.0, 1)])
def test_reject_noncanonical_duration(duration):
    with pytest.raises(Invalid):
        advance(create_qualified_world1_time(campaign_id=CAMPAIGN), command(duration=duration), TestProvider())


def test_due_boundary_and_zero_control():
    origin = create_qualified_world1_time(campaign_id=CAMPAIGN)
    due = QualifiedTemporalBoundary(kind="interruption", remaining_si=(0, 1), owner_receipt_id="astra:receipt:due")
    with pytest.raises(Invalid):
        advance(origin, command(), TestProvider((due,)))
    with pytest.raises(Invalid):
        advance(origin, command(duration=(0, 1)), TestProvider())
    _, result = advance(origin, command(duration=(0, 1)), TestProvider(zero=True))
    assert result.state.elapsed_si == (0, 1)
    assert result.state.logical_position == 1


def test_requalification_retry_and_foreign_evidence():
    origin = create_qualified_world1_time(campaign_id=CAMPAIGN)
    cmd = command()
    p, result = advance(origin, cmd, TestProvider())
    retry = commit_qualified_world1_time(state=result.state, prepared=p, command=cmd, provider=TestProvider())
    assert retry.technical_retry and retry.state == result.state
    with pytest.raises(Conflict):
        commit_qualified_world1_time(state=result.state, prepared=p, command=command(duration=(9, 1)), provider=TestProvider())
    with pytest.raises(ReplayError):
        commit_qualified_world1_time(state=origin, prepared=p, command=cmd, provider=TestProvider(maximum=(3, 1)))
    with pytest.raises(Stale):
        prepare_qualified_world1_time(state=result.state, command=command("other"),
            expected_pre_state_digest=digest(origin), provider=TestProvider())

    class Foreign(TestProvider):
        def qualify(self, **kw):
            return replace(super().qualify(**kw), campaign_id="foreign")

    with pytest.raises(Invalid):
        advance(origin, cmd, Foreign())
    with pytest.raises(Invalid):
        commit_prepared_persistent_world_logical_time(state=origin, prepared=p)
    with pytest.raises(Invalid):
        advance(create_persistent_world_logical_time_state(), cmd, TestProvider())


def test_every_prefix_replays_and_restore_rejects_tampered_receipts():
    provider = TestProvider()
    origin = create_qualified_world1_time(campaign_id=CAMPAIGN)
    state = origin
    for i in range(4):
        _, result = advance(state, command(f"step-{i}", (1, 3)), provider)
        transition = next(t for t in result.state.committed_transitions if t.command_id == f"step-{i}")
        assert replay_persistent_world_logical_time(pre_state=state, committed=transition, provider=provider) == result.state
        state = result.state
        material = json.loads(json.dumps(serialize(state)))
        assert restore(material, qualified_provider=provider, expected_campaign_id=CAMPAIGN) == state
    with pytest.raises(Invalid):
        restore(material)
    with pytest.raises(Invalid):
        restore(material, qualified_provider=provider, expected_campaign_id="foreign")
    for mutate in (
        lambda m: m["committed_time_transitions"][0]["receipt"].update(status="forged"),
        lambda m: m["committed_time_transitions"][0]["state_delta"]["payload"].update(span_si=[9, 1]),
        lambda m: m["committed_time_transitions"].pop(),
        lambda m: m.update(elapsed_si=[99, 1]),
        lambda m: m.update(temporal_chain="f" * 64),
    ):
        altered = json.loads(json.dumps(material))
        mutate(altered)
        with pytest.raises(Invalid):
            restore(altered, qualified_provider=provider, expected_campaign_id=CAMPAIGN)


def test_legacy_serialization_remains_exact():
    state = create_persistent_world_logical_time_state()
    assert set(serialize(state)) == {"scheduler_profile_id", "logical_position",
        "logical_time_digest", "committed_time_transitions"}
    assert restore(serialize(state)) == state


def test_consequential_prefix_cannot_continue_without_owner_resolution():
    bound = QualifiedTemporalBoundary(kind="consent_expiry", remaining_si=(2, 1),
                                      owner_receipt_id="astra:receipt:consent-expiry")
    _, first = advance(create_qualified_world1_time(campaign_id=CAMPAIGN),
                       command(), TestProvider((bound,)))
    with pytest.raises(Invalid, match="owner resolution"):
        advance(first.state, command("next"), TestProvider())
    _, second = advance(first.state, command("next"),
        TestProvider(resolved=(("astra:receipt:consent-expiry", "astra:receipt:owner-resolution"),)))
    assert second.state.elapsed_si == (10, 1)


def test_world1_checkpoint_version_and_campaign_binding(tmp_path):
    from astra_runtime.myravant_play_application import MyravantPlayApplication
    from astra_runtime.domain.persistent_world_runtime_composition import (
        replace_persistent_world_runtime_logical_time_state,
    )
    from astra_runtime.domain.persistent_world_component_checkpoint import (
        write_persistent_world_world1_checkpoint, restore_persistent_world_world1_checkpoint,
    )
    from astra_runtime.domain.persistent_world_local_checkpoint_restore import PersistentWorldCheckpointEvidenceError

    app = MyravantPlayApplication.new()
    fixture = app.fixture
    origin = create_qualified_world1_time(campaign_id=fixture.campaign_id)
    from astra_runtime.domain.persistent_world_world_advancement import advance_qualified_world1_time
    from astra_runtime.domain.persistent_world_runtime_composition import digest_persistent_world_runtime_composition
    class WorldProvider(TestProvider):
        def qualify_world(self, *, state, command):
            return replace(self.qualify(state=state.logical_time_state, command=command),
                           owner_state_digest=digest_persistent_world_runtime_composition(state))
    root = replace_persistent_world_runtime_logical_time_state(
        state=app.runtime_state, logical_time_state=origin)
    provider = WorldProvider()
    result = advance_qualified_world1_time(state=root, command=command(),
        expected_time_digest=digest(origin), provider=provider)
    root = result.state
    # A second prefix ensures restore binds the actual prior time AND storage.
    root = advance_qualified_world1_time(state=root, command=command("second"),
        expected_time_digest=digest(root.logical_time_state), provider=provider).state
    path = tmp_path / "qualified.json"
    write_persistent_world_world1_checkpoint(state=root, checkpoint_path=path,
        qualification_evidence=fixture.checkpoint_qualification)
    assert json.loads(path.read_text())["format_version"] == 5
    args = dict(checkpoint_path=path, expected_campaign_id=fixture.campaign_id,
        expected_initial_open_states=fixture.initial_object_open_states,
        expected_initial_lit_states=fixture.initial_object_lit_states,
        expected_initial_representation_digest=fixture.provenance.initial_state_digest,
        expected_initial_representation=fixture.initial_state.representation)
    with pytest.raises(PersistentWorldCheckpointEvidenceError):
        restore_persistent_world_world1_checkpoint(**args)
    with pytest.raises(PersistentWorldCheckpointEvidenceError):
        restore_persistent_world_world1_checkpoint(**args, qualified_provider=TestProvider())
    restored = restore_persistent_world_world1_checkpoint(**args, qualified_provider=provider)
    from astra_runtime.domain.persistent_world_runtime_composition import digest_persistent_world_runtime_composition
    assert digest_persistent_world_runtime_composition(restored) == digest_persistent_world_runtime_composition(root)
    assert restored.logical_time_state == root.logical_time_state
    with pytest.raises(ValueError, match="another campaign"):
        replace_persistent_world_runtime_logical_time_state(
            state=app.runtime_state, logical_time_state=create_qualified_world1_time(campaign_id="foreign"))


def test_world_advancement_requires_bound_inventory_and_refuses_ungrouped_effects():
    from astra_runtime.myravant_play_application import MyravantPlayApplication
    from astra_runtime.domain.persistent_world_runtime_composition import (
        replace_persistent_world_runtime_logical_time_state,
    )
    from astra_runtime.domain.persistent_world_world_advancement import (
        advance_qualified_world1_time, PersistentWorldWorldAdvancementError,
    )
    app = MyravantPlayApplication.new()
    root = replace_persistent_world_runtime_logical_time_state(
        state=app.runtime_state,
        logical_time_state=create_qualified_world1_time(campaign_id=app.fixture.campaign_id))

    class WorldTestProvider:
        def __init__(self, temporal):
            self.temporal = temporal

        def qualify_world(self, *, state, command):
            assert state.movement_state.representation.campaign_id == app.fixture.campaign_id
            from astra_runtime.domain.persistent_world_runtime_composition import digest_persistent_world_runtime_composition
            return replace(self.temporal.qualify(state=state.logical_time_state, command=command),
                owner_state_digest=digest_persistent_world_runtime_composition(state))

    cmd = command(duration=(3, 2))
    result = advance_qualified_world1_time(state=root, command=cmd,
        expected_time_digest=digest(root.logical_time_state), provider=WorldTestProvider(TestProvider()))
    assert result.state.logical_time_state.elapsed_si == (3, 2)
    assert root.logical_time_state.elapsed_si == (0, 1)
    retry = advance_qualified_world1_time(state=result.state, command=cmd,
        expected_time_digest=digest(root.logical_time_state), provider=WorldTestProvider(TestProvider()))
    assert retry.technical_retry and retry.state is result.state
    bound = QualifiedTemporalBoundary(kind="due_activity", remaining_si=(1, 1), owner_receipt_id="astra:receipt:due")
    with pytest.raises(PersistentWorldWorldAdvancementError, match="grouped"):
        advance_qualified_world1_time(state=root, command=cmd,
            expected_time_digest=digest(root.logical_time_state),
            provider=WorldTestProvider(TestProvider((bound,))))


@pytest.mark.parametrize("reached", [False, True])
def test_unqualified_world_root_cannot_be_saved(tmp_path, reached):
    from astra_runtime.myravant_play_application import MyravantPlayApplication
    from astra_runtime.domain.persistent_world_runtime_composition import (
        replace_persistent_world_runtime_logical_time_state,
        digest_persistent_world_runtime_composition,
    )
    from astra_runtime.domain.persistent_world_component_checkpoint import write_persistent_world_world1_checkpoint
    from astra_runtime.domain.persistent_world_local_checkpoint_restore import PersistentWorldCheckpointEvidenceError
    app = MyravantPlayApplication.new()
    origin = create_qualified_world1_time(campaign_id=app.fixture.campaign_id)
    root = replace_persistent_world_runtime_logical_time_state(state=app.runtime_state, logical_time_state=origin)
    bounds = (QualifiedTemporalBoundary(kind="due_activity", remaining_si=(1, 1),
                                          owner_receipt_id="astra:receipt:due"),) if reached else ()
    class Provider(TestProvider):
        def qualify(self, **kw):
            evidence = super().qualify(**kw)
            # Reached case has a genuine root digest, so refusal cannot be
            # explained away by the separate time-only binding failure.
            return replace(evidence, owner_state_digest=digest_persistent_world_runtime_composition(root)) if reached else evidence
    _, result = advance(origin, command(), Provider(bounds))
    staged = replace_persistent_world_runtime_logical_time_state(state=root, logical_time_state=result.state)
    path = tmp_path / "world.json"
    path.write_bytes(b"surviving checkpoint")
    with pytest.raises(PersistentWorldCheckpointEvidenceError):
        write_persistent_world_world1_checkpoint(state=staged, checkpoint_path=path,
            qualification_evidence=app.fixture.checkpoint_qualification)
    assert path.read_bytes() == b"surviving checkpoint"


@pytest.mark.parametrize("reached", [False, True])
def test_checkpoint_rehash_cannot_install_unqualified_time(tmp_path, reached):
    from astra_runtime.myravant_play_application import MyravantPlayApplication
    from astra_runtime.domain.persistent_world_runtime_composition import (
        replace_persistent_world_runtime_logical_time_state,
        digest_persistent_world_runtime_composition,
    )
    from astra_runtime.domain.persistent_world_component_checkpoint import (
        build_persistent_world_world1_checkpoint_envelope, restore_persistent_world_world1_checkpoint,
        _sha256_bytes, _canonical_bytes,
    )
    from astra_runtime.domain.persistent_world_local_checkpoint_restore import PersistentWorldCheckpointEvidenceError
    app = MyravantPlayApplication.new()
    fixture = app.fixture
    origin = create_qualified_world1_time(campaign_id=fixture.campaign_id)
    root = replace_persistent_world_runtime_logical_time_state(state=app.runtime_state, logical_time_state=origin)
    bounds = (QualifiedTemporalBoundary(kind="due_activity", remaining_si=(1, 1),
                                          owner_receipt_id="astra:receipt:due"),) if reached else ()
    class Provider(TestProvider):
        def qualify(self, **kw):
            evidence = super().qualify(**kw)
            return replace(evidence, owner_state_digest=digest_persistent_world_runtime_composition(root)) if reached else evidence

        def qualify_world(self, *, state, command):
            return replace(super().qualify(state=state.logical_time_state, command=command),
                           owner_state_digest=digest_persistent_world_runtime_composition(state)) if reached else self.qualify(state=state.logical_time_state, command=command)

    provider = Provider(bounds)
    _, result = advance(origin, command(), provider)
    envelope = build_persistent_world_world1_checkpoint_envelope(state=root,
        qualification_evidence=fixture.checkpoint_qualification)
    envelope["authoritative_payload"]["components"]["logical_time"] = serialize(result.state)
    envelope["integrity_digest"] = _sha256_bytes(_canonical_bytes(envelope["authoritative_payload"]))
    path = tmp_path / "world.json"
    path.write_bytes(_canonical_bytes(envelope))
    with pytest.raises(PersistentWorldCheckpointEvidenceError):
        restore_persistent_world_world1_checkpoint(
            checkpoint_path=path, expected_campaign_id=fixture.campaign_id,
            expected_initial_open_states=fixture.initial_object_open_states,
            expected_initial_lit_states=fixture.initial_object_lit_states,
            expected_initial_representation_digest=fixture.provenance.initial_state_digest,
            expected_initial_representation=fixture.initial_state.representation,
            qualified_provider=provider,
        )


@pytest.mark.parametrize("serializer_name", [
    "serialize_persistent_world_comp3_checkpoint_payload",
    "serialize_persistent_world_vsm6_checkpoint_payload",
])
def test_legacy_checkpoint_serializer_rejects_invalid_state_with_evidence_error(serializer_name):
    from astra_runtime.domain import persistent_world_component_checkpoint as checkpoint
    from astra_runtime.domain.persistent_world_local_checkpoint_restore import PersistentWorldCheckpointEvidenceError

    serializer = getattr(checkpoint, serializer_name)
    with pytest.raises(PersistentWorldCheckpointEvidenceError, match="checkpoint state"):
        serializer(None)


@pytest.mark.parametrize("reached", [False, True])
def test_staged_unqualified_transition_cannot_succeed_as_world_retry(reached):
    from astra_runtime.myravant_play_application import MyravantPlayApplication
    from astra_runtime.domain.persistent_world_runtime_composition import (
        replace_persistent_world_runtime_logical_time_state,
        digest_persistent_world_runtime_composition,
    )
    from astra_runtime.domain.persistent_world_world_advancement import (
        advance_qualified_world1_time, PersistentWorldWorldAdvancementError,
    )
    app = MyravantPlayApplication.new()
    origin = create_qualified_world1_time(campaign_id=app.fixture.campaign_id)
    root = replace_persistent_world_runtime_logical_time_state(state=app.runtime_state, logical_time_state=origin)
    bounds = (QualifiedTemporalBoundary(kind="due_activity", remaining_si=(1, 1),
                                         owner_receipt_id="astra:receipt:due"),) if reached else ()

    class Provider(TestProvider):
        def qualify(self, **kw):
            evidence = super().qualify(**kw)
            # A reached boundary has a genuine WORLD-1 binding; the other
            # case is an inert lower-level prefix with only a time binding.
            return replace(evidence, owner_state_digest=digest_persistent_world_runtime_composition(root)) if reached else evidence

        def qualify_world(self, *, state, command):
            raise AssertionError("technical retry must not call the provider")

    provider = Provider(bounds)
    cmd = command()
    _, result = advance(origin, cmd, provider)
    staged = replace_persistent_world_runtime_logical_time_state(state=root, logical_time_state=result.state)
    with pytest.raises(PersistentWorldWorldAdvancementError, match="grouped" if reached else "root binding"):
        advance_qualified_world1_time(state=staged, command=cmd,
            expected_time_digest=digest(origin), provider=provider)


@pytest.mark.parametrize("invalidity", [
    "no_history", "fabricated_origin", "missing_prefix", "altered_terminal",
    "forged_receipt", "altered_payload",
])
def test_incomplete_qualified_history_does_not_replace_existing_checkpoint(tmp_path, invalidity):
    from astra_runtime.myravant_play_application import MyravantPlayApplication
    from astra_runtime.domain.persistent_world_runtime_composition import (
        replace_persistent_world_runtime_logical_time_state,
        digest_persistent_world_runtime_composition,
    )
    from astra_runtime.domain.persistent_world_world_advancement import advance_qualified_world1_time
    from astra_runtime.domain.persistent_world_component_checkpoint import write_persistent_world_world1_checkpoint
    from astra_runtime.domain.persistent_world_local_checkpoint_restore import PersistentWorldCheckpointEvidenceError
    app = MyravantPlayApplication.new()
    origin = create_qualified_world1_time(campaign_id=app.fixture.campaign_id)
    root = replace_persistent_world_runtime_logical_time_state(state=app.runtime_state, logical_time_state=origin)

    class Provider(TestProvider):
        def qualify_world(self, *, state, command):
            return replace(self.qualify(state=state.logical_time_state, command=command),
                           owner_state_digest=digest_persistent_world_runtime_composition(state))

    provider = Provider()
    first = advance_qualified_world1_time(state=root, command=command("z-first"),
        expected_time_digest=digest(origin), provider=provider).state
    valid = advance_qualified_world1_time(state=first, command=command("a-second"),
        expected_time_digest=digest(first.logical_time_state), provider=provider).state
    path = tmp_path / "world.json"
    args = dict(checkpoint_path=path, qualification_evidence=app.fixture.checkpoint_qualification)
    write_persistent_world_world1_checkpoint(state=valid, **args)
    surviving = path.read_bytes()
    if invalidity == "no_history":
        time = replace(origin, logical_position=1, elapsed_si=(1, 1))
    elif invalidity == "fabricated_origin":
        time = replace(origin, elapsed_si=(1, 1))
    elif invalidity == "missing_prefix":
        time = replace(valid.logical_time_state, committed_transitions=tuple(
            t for t in valid.logical_time_state.committed_transitions if t.receipt.pre_position == 1))
    elif invalidity == "altered_terminal":
        time = replace(valid.logical_time_state, elapsed_si=(99, 1))
    else:
        transitions = list(valid.logical_time_state.committed_transitions)
        original = transitions[0]
        if invalidity == "forged_receipt":
            transitions[0] = replace(original, receipt=replace(original.receipt, status="forged"))
        else:
            transitions[0] = replace(original, state_delta=replace(
                original.state_delta, payload={**original.state_delta.payload, "span_si": [99, 1]},
            ))
        time = replace(valid.logical_time_state, committed_transitions=tuple(transitions))
    invalid = replace_persistent_world_runtime_logical_time_state(state=valid, logical_time_state=time)
    with pytest.raises(PersistentWorldCheckpointEvidenceError, match="causal history"):
        write_persistent_world_world1_checkpoint(state=invalid, **args)
    assert path.read_bytes() == surviving


@pytest.mark.parametrize("invalidity", ["time_only_prefix", "missing_retry_prefix", "fabricated_origin"])
def test_world_advancement_refuses_invalid_prior_history_before_provider(invalidity):
    from astra_runtime.myravant_play_application import MyravantPlayApplication
    from astra_runtime.domain.persistent_world_runtime_composition import (
        replace_persistent_world_runtime_logical_time_state,
        digest_persistent_world_runtime_composition,
    )
    from astra_runtime.domain.persistent_world_world_advancement import (
        advance_qualified_world1_time, PersistentWorldWorldAdvancementError,
    )
    app = MyravantPlayApplication.new()
    origin = create_qualified_world1_time(campaign_id=app.fixture.campaign_id)
    root = replace_persistent_world_runtime_logical_time_state(state=app.runtime_state, logical_time_state=origin)

    class Provider(TestProvider):
        def qualify_world(self, *, state, command):
            return replace(self.qualify(state=state.logical_time_state, command=command),
                           owner_state_digest=digest_persistent_world_runtime_composition(state))

    class NoProviderCalls:
        def qualify_world(self, **kwargs):
            raise AssertionError("invalid history must fail before consulting provider")

    provider = Provider()
    first_command, second_command = command("z-first"), command("a-second")
    if invalidity == "time_only_prefix":
        _, staged = advance(origin, first_command, TestProvider())
        time, next_command = staged.state, second_command
    elif invalidity == "missing_retry_prefix":
        first = advance_qualified_world1_time(state=root, command=first_command,
            expected_time_digest=digest(origin), provider=provider).state
        second = advance_qualified_world1_time(state=first, command=second_command,
            expected_time_digest=digest(first.logical_time_state), provider=provider).state
        time = replace(second.logical_time_state, committed_transitions=tuple(
            t for t in second.logical_time_state.committed_transitions if t.receipt.pre_position == 1))
        next_command = second_command
    else:
        time, next_command = replace(origin, elapsed_si=(9, 1)), first_command
    invalid = replace_persistent_world_runtime_logical_time_state(state=root, logical_time_state=time)
    with pytest.raises(PersistentWorldWorldAdvancementError, match="root binding|causal history"):
        advance_qualified_world1_time(state=invalid, command=next_command,
            expected_time_digest=digest(time), provider=NoProviderCalls())


def test_valid_inert_history_retries_and_restores_in_causal_order(tmp_path):
    from astra_runtime.myravant_play_application import MyravantPlayApplication
    from astra_runtime.domain.persistent_world_runtime_composition import (
        replace_persistent_world_runtime_logical_time_state,
        digest_persistent_world_runtime_composition,
    )
    from astra_runtime.domain.persistent_world_world_advancement import advance_qualified_world1_time
    from astra_runtime.domain.persistent_world_component_checkpoint import (
        write_persistent_world_world1_checkpoint, restore_persistent_world_world1_checkpoint,
    )
    app = MyravantPlayApplication.new()
    fixture = app.fixture
    origin = create_qualified_world1_time(campaign_id=fixture.campaign_id)
    root = replace_persistent_world_runtime_logical_time_state(state=app.runtime_state, logical_time_state=origin)

    class Provider(TestProvider):
        def __init__(self):
            super().__init__()
            self.calls = []

        def qualify_world(self, *, state, command):
            self.calls.append(command.command_id)
            return replace(self.qualify(state=state.logical_time_state, command=command),
                           owner_state_digest=digest_persistent_world_runtime_composition(state))

    provider = Provider()
    first_command, second_command = command("z-first"), command("a-second")
    first = advance_qualified_world1_time(state=root, command=first_command,
        expected_time_digest=digest(origin), provider=provider)
    second = advance_qualified_world1_time(state=first.state, command=second_command,
        expected_time_digest=digest(first.state.logical_time_state), provider=provider)
    assert provider.calls == ["z-first", "z-first", "a-second", "a-second"]
    provider.calls.clear()
    for command_, original in ((first_command, first), (second_command, second)):
        retry = advance_qualified_world1_time(state=second.state, command=command_,
            expected_time_digest=digest(origin), provider=provider)
        assert retry.technical_retry and retry.state is second.state
        assert retry.time_receipt == original.time_receipt
    assert not provider.calls
    path = tmp_path / "world.json"
    write_persistent_world_world1_checkpoint(state=second.state, checkpoint_path=path,
        qualification_evidence=fixture.checkpoint_qualification)
    assert not provider.calls
    restored = restore_persistent_world_world1_checkpoint(
        checkpoint_path=path, qualified_provider=provider,
        expected_campaign_id=fixture.campaign_id,
        expected_initial_open_states=fixture.initial_object_open_states,
        expected_initial_lit_states=fixture.initial_object_lit_states,
        expected_initial_representation_digest=fixture.provenance.initial_state_digest,
        expected_initial_representation=fixture.initial_state.representation,
    )
    assert restored.logical_time_state == second.state.logical_time_state
    assert provider.calls == ["z-first", "z-first", "a-second", "a-second"]
