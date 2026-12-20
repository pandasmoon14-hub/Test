"""F1 transitions over qualified AFQR04 time and isolated owner bridges.

The bridges are test authorities, not organism admission or production stock.
"""
from copy import copy
from dataclasses import replace

import pytest

from astra_runtime.domain import persistent_world_native_source_development as sd
from astra_runtime.domain.persistent_world_native_b0 import B0Admission, B0Request, B0SourceBinding, NativeB0State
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


class TimeOwner:
    def qualify_world(self, *, state, command):
        from astra_runtime.domain.persistent_world_logical_time import QualifiedTemporalEvidence
        return QualifiedTemporalEvidence(campaign_id=state.logical_time_state.campaign_id,
            actor_id=command.source_actor_id, procedure_id="test-native-source-work",
            provider_version="test-v1",
            pre_time_digest=digest_persistent_world_logical_time_state(state.logical_time_state),
            owner_state_digest=root_digest(state), source_receipt_id="astra:receipt:test-time",
            maximum_si=(200000, 1), zero_duration_allowed=True)


class Harness:
    def __init__(self):
        app = ActorApplication.new()
        self.root = replace_persistent_world_runtime_logical_time_state(state=app.runtime_state,
            logical_time_state=create_qualified_world1_time(campaign_id=app.fixture.campaign_id))
        self.binding = B0SourceBinding(app.fixture.campaign_id, app.fixture.player_entity_id,
            "astra:source:test-well", "astra:constitution:intrinsic-b0", "F1-v1")
        self.state = sd.SourceDevelopment(self.binding, "astra:region:viable", "astra:path:responsive")
        self.authority = SourceOwner(self.binding)
        self.contexts = {}
        self.n = 0

    def tick(self, seconds, actor_id=None):
        self.n += 1
        root = self.root
        cmd = create_command_envelope("astra:command:time-" + str(self.n), "qualified_elapsed",
            actor_id or self.binding.actor_id, {"procedure_id": "test-native-source-work", "requested_si": [seconds, 1]})
        result = advance_qualified_world1_time(state=root, command=cmd,
            expected_time_digest=digest_persistent_world_logical_time_state(root.logical_time_state),
            provider=TimeOwner())
        self.root = result.state
        return result.time_receipt.receipt_id

    def apply(self, fn, command, **kwargs):
        self.contexts[command] = dict(clock=self.root.logical_time_state, authority=copy(self.authority))
        self.state, step, retry = fn(state=self.state, command=command,
            clock=self.root.logical_time_state, authority=self.authority, **kwargs)
        assert not retry
        return step


class SourceOwner:
    def __init__(self, binding):
        self.binding = binding
        self.pools = ()
        self.exam = None
        self.releases = {}
        self.rounds = {}
        self.damages = {}
        self.supported = True
        self.material = (12, 1)

    def site(self):
        return sd.SourceSite(self.binding, "astra:region:viable", "astra:path:responsive",
            "astra:receipt:body", True, True, True, self.supported, self.pools)

    def examination(self, receipt):
        return self.exam if self.exam and self.exam.receipt == receipt else None

    def prepare_work(self, state, work_id, boundary, grams, completes_precursor):
        if sd._q(grams) > sd._q(self.material):
            raise ValueError("actual material unavailable")
        return sd.DevelopmentWork(work_id, self.site(), state.examination, boundary,
            "astra:material:" + work_id.split(":")[-1], grams,
            "astra:slot:precursor" if completes_precursor else None,
            self.material, "astra:receipt:compatible-material-inventory")

    def damage(self, receipt):
        return self.damages.get(receipt)

    def prepare_repair(self, state, work_id, boundary, grams, complete):
        if sd._q(grams) > sd._q(self.material):
            raise ValueError("actual material unavailable")
        return sd.RepairWork(work_id, state.damage, boundary,
            "astra:material:" + work_id.split(":")[-1], grams,
            "astra:receipt:repair-complete" if complete else None)

    def prepare_activation(self, state):
        return B0Admission(self.binding, "astra:receipt:activation", (100, 1), (0, 1))

    def prepare_production(self, state, boundary, amount, mode):
        if not self.supported:
            raise ValueError("production unsupported")
        return sd.SourceProduction("astra:production:" + boundary.split(":")[-1], self.binding,
            boundary, amount, "astra:stock-credit:" + boundary.split(":")[-1], mode)

    def qualify_access(self, state, stock, boundary):
        receipt = next(s.evidence for s in reversed(state.steps) if s.kind == "test-finish")
        return sd.SourceAccess("astra:receipt:access", self.binding, boundary, receipt,
            state.path, self.supported)

    def qualify_release_start(self, state, request, correction, clock):
        if state.release_status == "failed" and correction != "astra:receipt:corrected":
            raise ValueError("correction unverified")
        return "astra:receipt:release-eligible"

    def release_evidence(self, receipt):
        return self.releases.get(receipt)

    def release_round(self, receipt):
        return self.rounds.get(receipt)


class StockOwner:
    def authorize(self, state, request):
        return "astra:authorization:" + request.command_id.split(":")[-1]


def begin(h, response=True):
    boundary = h.tick(3600)
    h.authority.exam = sd.ResponseExamination("astra:exam:actual", h.authority.site(), boundary, response)
    h.apply(sd.examine_source, "astra:command:exam", examination="astra:exam:actual")


def develop(h, hours, key):
    boundary = h.tick(hours * 3600)
    step = h.apply(sd.develop_source, "astra:command:" + key, work_id="astra:work:" + key, boundary=boundary)
    # Isolated material and slot owner projections are installed with the candidate.
    h.authority.material = sd._pair(sd._q(h.authority.material) - hours / sd.Fraction(4))
    if h.state.retained:
        h.authority.pools = (h.binding.source_id,)
    return step


def test_intrinsic_stages_partial_pause_and_actual_production():
    h = Harness()
    begin(h)
    assert sd.next_formation_span(h.state) == 12 * 3600
    develop(h, 12, "precursor")
    assert sd.next_formation_span(h.state) == 24 * 3600
    develop(h, 6, "first")
    assert h.state.retained and not h.state.integrated
    assert sd._q(h.state.seconds) == 18 * 3600
    assert sd._q(h.authority.material) == sd.Fraction(15, 2)
    h.tick(12 * 3600)  # no development command, no progress
    develop(h, 18, "path")
    assert sd.next_formation_span(h.state) == 12 * 3600
    develop(h, 12, "resume")
    assert sd.next_formation_span(h.state) == 0
    assert h.state.integrated and sd._q(h.authority.material) == 0
    boundary = max(h.root.logical_time_state.committed_transitions,
                   key=lambda t: t.receipt.post_position).receipt.receipt_id
    h.apply(sd.activate_source, "astra:command:activate", boundary=boundary)
    assert h.state.activation.reserve == (0, 1)
    boundary = h.tick(1800)
    h.apply(sd.produce_source, "astra:command:produce", boundary=boundary)
    assert sd._q(h.state.production_seconds) == 1800
    with pytest.raises(sd.SourceDevelopmentError, match="already used"):
        sd.produce_source(state=h.state, command="astra:command:duplicate",
            boundary=boundary, clock=h.root.logical_time_state, authority=h.authority, mode="quiet")
    material = sd.serialize_source_development(h.state)
    restored = sd.restore_source_development(material, binding=h.binding, region=h.state.region,
        path=h.state.path, context_at=h.contexts.__getitem__)
    assert restored == h.state
    material["state"]["seconds"] = (1, 1)
    with pytest.raises(sd.SourceDevelopmentError, match="does not reproduce"):
        sd.restore_source_development(material, binding=h.binding, region=h.state.region,
            path=h.state.path, context_at=h.contexts.__getitem__)


def test_incompatible_full_pool_and_missing_material_do_not_form():
    h = Harness()
    begin(h, response=False)
    boundary = h.tick(3600)
    with pytest.raises(sd.SourceDevelopmentError, match="positive"):
        sd.develop_source(state=h.state, command="astra:command:work", work_id="astra:work:one",
            boundary=boundary, clock=h.root.logical_time_state, authority=h.authority)
    h = Harness()
    begin(h)
    h.authority.pools = ("astra:pool:a", "astra:pool:b", "astra:pool:c")
    boundary = h.tick(12 * 3600)
    args = dict(state=h.state, command="astra:command:work", work_id="astra:work:one",
        boundary=boundary, clock=h.root.logical_time_state, authority=h.authority)
    with pytest.raises(sd.SourceDevelopmentError, match="pool place"):
        sd.develop_source(**args)
    h.authority.pools = ()
    h.authority.material = (2, 1)
    with pytest.raises(ValueError, match="material unavailable"):
        sd.develop_source(**args)
    assert h.state.seconds == (0, 1)


def test_funded_release_failure_retains_formation_and_requires_correction():
    h = Harness()
    begin(h)
    develop(h, 12, "precursor")
    develop(h, 24, "path")
    develop(h, 12, "integrate")
    boundary = max(h.root.logical_time_state.committed_transitions,
                   key=lambda t: t.receipt.post_position).receipt.receipt_id
    h.apply(sd.activate_source, "astra:command:activate", boundary=boundary)
    produced = h.tick(1800)
    h.apply(sd.produce_source, "astra:command:produce", boundary=produced)
    # Test-only projection of the separately committed stock owner's earned credit.
    stock = NativeB0State(h.state.activation, (1, 1))
    request = B0Request("astra:command:pay", h.binding, "astra:attempt:test",
        "astra:obligation:test", "astra:stage:source-release-test", produced, "settle", (1, 1))
    h.contexts["astra:command:start"] = dict(clock=h.root.logical_time_state,
        authority=copy(h.authority), stock=stock, request=request, stock_authority=StockOwner())
    h.state, stock, _, retry = sd.start_release_test(state=h.state, command="astra:command:start",
        request=request, stock=stock, stock_authority=StockOwner(),
        clock=h.root.logical_time_state, authority=h.authority)
    assert not retry and stock.reserve == (0, 1)
    same, paid, _, retry = sd.start_release_test(state=h.state, command="astra:command:start",
        request=request, stock=stock, stock_authority=StockOwner(),
        clock=h.root.logical_time_state, authority=h.authority)
    assert retry and same == h.state and paid == stock
    with pytest.raises(sd.SourceDevelopmentError, match="partial source test"):
        sd.start_release_test(state=h.state, command="astra:command:start", request=request,
            stock=NativeB0State(h.state.activation, (1, 1)), stock_authority=StockOwner(),
            clock=h.root.logical_time_state, authority=h.authority)
    end = h.tick(1)  # round qualification is supplied by the release owner, not inferred from seconds
    h.authority.releases["astra:assay:failed"] = sd.ReleaseEvidence("astra:assay:failed", h.binding,
        h.state.release_payment, end, "astra:receiver:safe", True, False, True, produced,
        "astra:receipt:qualified-round")
    valid = h.authority.releases["astra:assay:failed"]
    h.authority.rounds[valid.round_receipt] = sd.ReleaseRound(valid.round_receipt, h.binding,
        h.state.release_payment, produced, end, 1)
    h.authority.releases["astra:assay:failed"] = replace(valid, start_boundary="astra:time:foreign")
    with pytest.raises(sd.SourceDevelopmentError, match="release interval"):
        sd.finish_release_test(state=h.state, command="astra:command:bad-finish",
            evidence="astra:assay:failed", clock=h.root.logical_time_state, authority=h.authority)
    h.authority.releases["astra:assay:failed"] = valid
    actual_round = h.authority.rounds[valid.round_receipt]
    h.authority.rounds[valid.round_receipt] = replace(actual_round, rounds=2)
    with pytest.raises(sd.SourceDevelopmentError, match="one-round"):
        sd.finish_release_test(state=h.state, command="astra:command:bad-round",
            evidence="astra:assay:failed", clock=h.root.logical_time_state, authority=h.authority)
    h.authority.rounds[valid.round_receipt] = actual_round
    h.apply(sd.finish_release_test, "astra:command:finish", evidence="astra:assay:failed")
    assert h.state.integrated and h.state.release_status == "failed" and stock.reserve == (0, 1)
    with pytest.raises(sd.SourceDevelopmentError, match="correction"):
        sd.start_release_test(state=h.state, command="astra:command:retry", request=replace(request,
            command_id="astra:command:pay-again", attempt_id="astra:attempt:retest",
            obligation_id="astra:obligation:retest", boundary_receipt_id=end), stock=stock,
            stock_authority=StockOwner(), clock=h.root.logical_time_state, authority=h.authority)
    produced = h.tick(1800)
    h.apply(sd.produce_source, "astra:command:produce-retest", boundary=produced)
    stock = replace(stock, reserve=(1, 1))  # isolated stock-owner credit
    # A new command cannot disguise reuse of the failed attempt/obligation.
    with pytest.raises(sd.SourceDevelopmentError, match="distinct"):
        sd.start_release_test(state=h.state, command="astra:command:retry", request=replace(request,
            command_id="astra:command:pay-again", boundary_receipt_id=produced), stock=stock,
            stock_authority=StockOwner(), clock=h.root.logical_time_state, authority=h.authority,
            correction="astra:receipt:corrected")
    corrected = replace(request, command_id="astra:command:pay-corrected",
        attempt_id="astra:attempt:corrected", obligation_id="astra:obligation:corrected",
        boundary_receipt_id=produced)
    h.contexts["astra:command:corrected"] = dict(clock=h.root.logical_time_state,
        authority=copy(h.authority), stock=stock, request=corrected, stock_authority=StockOwner())
    h.state, stock, _, _ = sd.start_release_test(state=h.state, command="astra:command:corrected",
        request=corrected, stock=stock, stock_authority=StockOwner(),
        clock=h.root.logical_time_state, authority=h.authority, correction="astra:receipt:corrected")
    final = h.tick(1)
    h.authority.releases["astra:assay:corrected"] = sd.ReleaseEvidence(
        "astra:assay:corrected", h.binding, h.state.release_payment, final,
        "astra:receiver:safe", True, True, True, produced, "astra:receipt:round-corrected")
    h.authority.rounds["astra:receipt:round-corrected"] = sd.ReleaseRound(
        "astra:receipt:round-corrected", h.binding, h.state.release_payment, produced, final, 1)
    h.apply(sd.finish_release_test, "astra:command:finish-corrected", evidence="astra:assay:corrected")
    assert h.state.release_status == "qualified" and stock.reserve == (0, 1)
    material = sd.serialize_source_development(h.state)
    restored = sd.restore_source_development(material, binding=h.binding, region=h.state.region,
        path=h.state.path, context_at=h.contexts.__getitem__)
    assert restored == h.state
    ctx = h.contexts["astra:command:finish-corrected"]
    forged = copy(ctx["authority"])
    forged.rounds = dict(forged.rounds)
    rid = "astra:receipt:round-corrected"
    forged.rounds[rid] = replace(forged.rounds[rid], rounds=2)
    def historical(command):
        return {**ctx, "authority": forged} if command == "astra:command:finish-corrected" else h.contexts[command]
    with pytest.raises(sd.SourceDevelopmentError, match="one-round"):
        sd.restore_source_development(material, binding=h.binding, region=h.state.region,
            path=h.state.path, context_at=historical)
    access = sd.qualify_source_access(state=h.state, stock=stock, boundary=final,
        clock=h.root.logical_time_state, authority=h.authority)
    assert access.release_receipt == "astra:assay:corrected"
    h.authority.supported = False
    with pytest.raises(sd.SourceDevelopmentError, match="supported source path"):
        sd.qualify_source_access(state=h.state, stock=stock, boundary=final,
            clock=h.root.logical_time_state, authority=h.authority)


def test_surviving_wall_repair_has_no_refund_and_requires_funded_retest():
    h = Harness()
    begin(h)
    develop(h, 12, "precursor")
    develop(h, 24, "path")
    develop(h, 12, "integrate")
    boundary = max(h.root.logical_time_state.committed_transitions,
                   key=lambda t: t.receipt.post_position).receipt.receipt_id
    h.apply(sd.activate_source, "astra:command:activate", boundary=boundary)
    produced = h.tick(1800)
    h.apply(sd.produce_source, "astra:command:produce", boundary=produced)
    stock = NativeB0State(h.state.activation, (1, 1))  # isolated stock-owner credit
    request = B0Request("astra:command:pay", h.binding, "astra:attempt:test",
        "astra:obligation:test", "astra:stage:source-release-test", produced, "settle", (1, 1))
    h.state, stock, _, _ = sd.start_release_test(state=h.state, command="astra:command:start",
        request=request, stock=stock, stock_authority=StockOwner(),
        clock=h.root.logical_time_state, authority=h.authority)
    end = h.tick(1)
    h.authority.releases["astra:assay:pass"] = sd.ReleaseEvidence("astra:assay:pass", h.binding,
        h.state.release_payment, end, "astra:receiver:safe", True, True, True, produced,
        "astra:receipt:qualified-round")
    h.authority.rounds["astra:receipt:qualified-round"] = sd.ReleaseRound(
        "astra:receipt:qualified-round", h.binding, h.state.release_payment, produced, end, 1)
    h.apply(sd.finish_release_test, "astra:command:finish", evidence="astra:assay:pass")
    assert h.state.release_status == "qualified" and stock.reserve == (0, 1)
    access = sd.qualify_source_access(state=h.state, stock=stock, boundary=end,
        clock=h.root.logical_time_state, authority=h.authority)
    assert access.binding == h.binding
    damage_at = h.tick(1)
    h.authority.damages["astra:damage:wall"] = sd.RetentionDamage("astra:damage:wall", h.binding,
        damage_at, True, True, "retaining-wall")
    h.apply(sd.note_retention_damage, "astra:command:damage", damage="astra:damage:wall")
    assert h.state.release_status == "unqualified"
    with pytest.raises(sd.SourceDevelopmentError, match="qualified released"):
        sd.qualify_source_access(state=h.state, stock=stock, boundary=damage_at,
            clock=h.root.logical_time_state, authority=h.authority)
    h.authority.material = (2, 1)
    for hours, name in [(3, "repair-part"), (5, "repair-finish")]:
        boundary = h.tick(hours * 3600)
        h.apply(sd.repair_source, "astra:command:" + name, work_id="astra:work:" + name,
                boundary=boundary)
        h.authority.material = sd._pair(sd._q(h.authority.material) - sd.Fraction(hours, 4))
    assert h.state.repair_seconds == (28800, 1) and stock.reserve == (0, 1)
    with pytest.raises(ValueError, match="insufficient"):
        sd.start_release_test(state=h.state, command="astra:command:retest",
            request=replace(request, command_id="astra:command:pay-again",
                attempt_id="astra:attempt:retest", obligation_id="astra:obligation:retest",
                boundary_receipt_id=boundary),
            stock=stock, stock_authority=StockOwner(), clock=h.root.logical_time_state,
            authority=h.authority)
    # Only a new actual production credit can fund the retest.
    produced = h.tick(1800)
    h.apply(sd.produce_source, "astra:command:produce-again", boundary=produced)
    stock = replace(stock, reserve=(1, 1))  # isolated stock-owner credit
    h.state, stock, _, _ = sd.start_release_test(state=h.state, command="astra:command:retest",
        request=replace(request, command_id="astra:command:pay-again", attempt_id="astra:attempt:retest",
            obligation_id="astra:obligation:retest", boundary_receipt_id=produced),
        stock=stock, stock_authority=StockOwner(), clock=h.root.logical_time_state, authority=h.authority)
    assert stock.reserve == (0, 1) and h.state.release_status == "testing"


def test_world1_zero_source_cannot_pay_conditioning_and_retry_is_grouped():
    from astra_runtime.domain.persistent_world_world_advancement import (
        admit_world1_conditioning_source, commit_world1_conditioning,
    )
    from astra_runtime.domain.persistent_world_native_conditioning import ConditioningEvent
    from tests.test_native_conditioning_commitment import ConditioningAuthority

    h = Harness()
    begin(h)
    for hours, name in [(12, "precursor"), (24, "path"), (12, "integrate")]:
        develop(h, hours, name)
    boundary = max(h.root.logical_time_state.committed_transitions,
                   key=lambda t: t.receipt.post_position).receipt.receipt_id
    h.apply(sd.activate_source, "astra:command:activate", boundary=boundary)

    class AdmissionOwner(StockOwner):
        def verify_admission(self, binding, receipt_id):
            assert (binding, receipt_id) == (h.binding, h.state.activation.receipt_id)
            return h.state.activation

    stock_owner = AdmissionOwner()
    root = admit_world1_conditioning_source(state=h.root, binding=h.binding,
        receipt_id=h.state.activation.receipt_id, stock_authority=stock_owner)
    group = root.native_conditioning[0]
    assert group.stock.reserve == (0, 1)
    ev = ConditioningEvent("astra:command:condition", "start", "astra:session:learn",
                           "astra:attempt:learn", boundary)
    prior = root_digest(root)
    with pytest.raises(ValueError, match="unreserved"):
        commit_world1_conditioning(state=root, binding=h.binding, event=ev,
            expected_digest=group.digest(), stock_authority=stock_owner,
            authority=ConditioningAuthority())
    assert root_digest(root) == prior and not group.sessions and not group.stock.transitions
    produced = h.tick(3600)
    h.apply(sd.produce_source, "astra:command:produce", boundary=produced)
    # A prepared production claim is not an installed WORLD-1 stock credit.
    assert root.native_conditioning[0].stock.reserve == (0, 1)


def test_production_receipt_cannot_credit_two_intervals():
    h = Harness()
    begin(h)
    for hours, name in [(12, "precursor"), (24, "path"), (12, "integrate")]:
        develop(h, hours, name)
    boundary = max(h.root.logical_time_state.committed_transitions,
                   key=lambda t: t.receipt.post_position).receipt.receipt_id
    h.apply(sd.activate_source, "astra:command:activate", boundary=boundary)
    original = h.authority.prepare_production

    def duplicate_credit(state, boundary, amount, mode):
        return replace(original(state, boundary, amount, mode),
                       stock_owner_receipt="astra:receipt:one-credit")

    h.authority.prepare_production = duplicate_credit
    first = h.tick(1800)
    h.apply(sd.produce_source, "astra:command:first", boundary=first)
    second = h.tick(1800)
    with pytest.raises(sd.SourceDevelopmentError, match="receipt already used"):
        sd.produce_source(state=h.state, command="astra:command:second", boundary=second,
            clock=h.root.logical_time_state, authority=h.authority)


@pytest.mark.parametrize("missing", ["viable", "formative", "connected", "supported"])
def test_actual_site_refusal_preserves_prior_progress(missing):
    h = Harness()
    begin(h)
    develop(h, 6, "partial")
    original = h.authority.site
    h.authority.site = lambda: replace(original(), **{missing: False})
    boundary = h.tick(3600)
    prior = h.state
    with pytest.raises(sd.SourceDevelopmentError, match="unavailable"):
        sd.develop_source(state=prior, command="astra:command:blocked", work_id="astra:work:blocked",
            boundary=boundary, clock=h.root.logical_time_state, authority=h.authority)
    assert h.state == prior and sd._q(prior.seconds) == 21600 and not prior.retained


def test_material_claim_cannot_fund_two_development_intervals():
    h = Harness()
    begin(h)
    original = h.authority.prepare_work

    def reused_material(*args):
        return replace(original(*args), material_receipt="astra:material:reused")

    h.authority.prepare_work = reused_material
    first = h.tick(3600)
    h.apply(sd.develop_source, "astra:command:first", work_id="astra:work:first", boundary=first)
    second = h.tick(3600)
    with pytest.raises(sd.SourceDevelopmentError, match="claim already used"):
        sd.develop_source(state=h.state, command="astra:command:second",
            work_id="astra:work:second", boundary=second,
            clock=h.root.logical_time_state, authority=h.authority)
    assert h.state.seconds == (3600, 1)
    material = sd.serialize_source_development(h.state)
    restored = sd.restore_source_development(material, binding=h.binding, region=h.state.region,
        path=h.state.path, context_at=h.contexts.__getitem__)
    assert restored == h.state
    material["state"]["steps"][-1]["claims"] = ("astra:material:forged",)
    with pytest.raises(sd.SourceDevelopmentError, match="does not reproduce"):
        sd.restore_source_development(material, binding=h.binding, region=h.state.region,
            path=h.state.path, context_at=h.contexts.__getitem__)


def test_foreign_qualified_time_cannot_fund_formation_or_production():
    h = Harness()
    foreign = "astra:entity:other"
    boundary = h.tick(3600, actor_id=foreign)
    h.authority.exam = sd.ResponseExamination("astra:exam:foreign", h.authority.site(), boundary, True)
    with pytest.raises(sd.SourceDevelopmentError, match="actor"):
        sd.examine_source(state=h.state, command="astra:command:foreign-exam",
            examination=h.authority.exam.receipt, clock=h.root.logical_time_state, authority=h.authority)
    begin(h)
    boundary = h.tick(12 * 3600, actor_id=foreign)
    with pytest.raises(sd.SourceDevelopmentError, match="actor"):
        sd.develop_source(state=h.state, command="astra:command:foreign-work",
            work_id="astra:work:foreign", boundary=boundary,
            clock=h.root.logical_time_state, authority=h.authority)
    for hours, key in [(12, "precursor"), (24, "path"), (12, "integration")]:
        develop(h, hours, key)
    boundary = h.root.logical_time_state.committed_transitions[-1].receipt.receipt_id
    h.apply(sd.activate_source, "astra:command:activate", boundary=boundary)
    boundary = h.tick(3600, actor_id=foreign)
    with pytest.raises(sd.SourceDevelopmentError, match="actor"):
        sd.produce_source(state=h.state, command="astra:command:foreign-production",
            boundary=boundary, clock=h.root.logical_time_state, authority=h.authority)


@pytest.mark.parametrize("completed,overshoot", [([], 13), ([12], 25), ([12, 24], 13)])
def test_formation_cannot_skip_a_stage_boundary(completed, overshoot):
    h = Harness()
    begin(h)
    for i, hours in enumerate(completed):
        develop(h, hours, f"stage-{i}")
    prior = h.state
    boundary = h.tick(overshoot * 3600)
    with pytest.raises(sd.SourceDevelopmentError, match="stage boundary"):
        sd.develop_source(state=prior, command="astra:command:overshoot",
            work_id="astra:work:overshoot", boundary=boundary,
            clock=h.root.logical_time_state, authority=h.authority)
    assert h.state == prior


def test_formation_entry_requires_full_compatible_material_availability():
    h = Harness()
    begin(h)
    h.authority.material = (3, 1)  # enough for the precursor alone
    boundary = h.tick(12 * 3600)
    with pytest.raises(sd.SourceDevelopmentError, match="entry material"):
        sd.develop_source(state=h.state, command="astra:command:insufficient-entry",
            work_id="astra:work:precursor", boundary=boundary,
            clock=h.root.logical_time_state, authority=h.authority)
    assert h.state.seconds == (0, 1)


def test_material_loss_after_entry_pauses_without_erasing_paid_work():
    h = Harness()
    begin(h)
    develop(h, 6, "partial")
    prior = h.state
    h.authority.material = (0, 1)
    boundary = h.tick(6 * 3600)
    with pytest.raises(ValueError, match="material unavailable"):
        sd.develop_source(state=prior, command="astra:command:blocked",
            work_id="astra:work:blocked", boundary=boundary,
            clock=h.root.logical_time_state, authority=h.authority)
    assert h.state == prior and sd._q(prior.seconds) == 6 * 3600
    h.authority.material = (3, 2)
    develop(h, 6, "resume")
    assert h.state.retained and h.authority.material == (0, 1)
