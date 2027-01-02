"""Contract tests only. No test provider is installed as a world owner."""
from dataclasses import replace
from fractions import Fraction as F

import pytest

from astra_runtime.myravant_generated_annex import GeneratedAnnexApplication, create_generated_annex
from astra_runtime.myravant_generated_requirements import (
    RequirementEvidence, PHYSIOLOGY_ASSESSMENT_PROCEDURE,
)
from astra_runtime.domain.persistent_world_logical_time import (
    QualifiedTemporalEvidence, commit_qualified_world1_time, create_qualified_world1_time,
    digest_persistent_world_logical_time_state, prepare_qualified_world1_time,
    serialize_persistent_world_logical_time_state, restore_persistent_world_logical_time_state,
)
from astra_runtime.domain.persistent_world_runtime_composition import (
    replace_persistent_world_runtime_logical_time_state,
)
from astra_runtime.kernel.command_envelope import create_command_envelope
import json
from astra_runtime.myravant_generated_requirements import (
    AquaticMethod, AquaticState, Habitat, PowerConditions, PowerState,
)
from astra_runtime.myravant_generated_physiology import (
    EarlierPhysiologyBoundary, ExchangeQualification, PhysiologyHandoffError,
    prepare_physiological_handoff, replay_physiological_handoff,
)


class IsolatedReader:
    """Test-only evidence, never a production source or stock grant."""
    def __init__(self, profile, body, environment, signal=None, duration=None):
        self.profile, self.body, self.environment, self.signal = profile, body, environment, signal
        self.duration = duration

    def read(self, *, campaign, actor, root_digest):
        return RequirementEvidence(campaign, actor, root_digest, "test-constitution",
            "astra:receipt:body", "astra:receipt:resource", "astra:receipt:environment",
            self.duration, F(60), self.profile, self.body, self.environment,
            "astra:receipt:local" if self.signal else None, self.signal)


def qualified_worksite(procedure=PHYSIOLOGY_ASSESSMENT_PROCEDURE):
    # Only the test supplies an isolated temporal provider. The actual time
    # receipt and span are committed by AFQR-04, not fabricated by the reader.
    app = GeneratedAnnexApplication.new(fixture=create_generated_annex(seed=19, scale=2))
    actor, campaign = app.fixture.actor_order[0], app.fixture.campaign_id
    origin = create_qualified_world1_time(campaign_id=campaign)
    class TestTime:
        def qualify(self, *, state, command):
            return QualifiedTemporalEvidence(campaign_id=campaign, actor_id=actor,
                procedure_id=command.payload["procedure_id"], provider_version="isolated-test",
                pre_time_digest=digest_persistent_world_logical_time_state(state),
                owner_state_digest=digest_persistent_world_logical_time_state(state),
                source_receipt_id="astra:receipt:test-source", maximum_si=(60, 1))
    cmd = create_command_envelope("span", "qualified_elapsed", actor,
                                 {"procedure_id": procedure, "requested_si": [60, 1]})
    provider = TestTime()
    prepared = prepare_qualified_world1_time(state=origin, command=cmd,
        expected_pre_state_digest=digest_persistent_world_logical_time_state(origin), provider=provider)
    result = commit_qualified_world1_time(state=origin, prepared=prepared, command=cmd, provider=provider)
    restored = restore_persistent_world_logical_time_state(
        json.loads(json.dumps(serialize_persistent_world_logical_time_state(result.state))),
        qualified_provider=provider, expected_campaign_id=campaign)
    assert restored == result.state
    app._runtime_state = replace_persistent_world_runtime_logical_time_state(
        state=app.runtime_state, logical_time_state=restored)
    return app, result.receipt.receipt_id


class IsolatedExchangeOwner:
    def qualify_exchange(self, request):
        return ExchangeQualification(request, "astra:receipt:test-exchange",
                                     "astra:source:test-support")


def aquatic_reader(duration, oxygen=1200):
    habitat = Habitat(F(7), F(5), F(1, 20), F(20), F(10), F(1), True)
    return IsolatedReader("AQ-A", AquaticState(F(oxygen), F(), F()), habitat,
                          duration=duration)


def test_saturation_accounts_only_accepted_supply_and_replays():
    app, duration = qualified_worksite()
    actor, before = app.fixture.actor_order[0], app.authoritative_digest()
    args = dict(reader=aquatic_reader(duration), exchange_owner=IsolatedExchangeOwner())
    method = AquaticMethod("water", "rest")
    handoff = prepare_physiological_handoff(app, actor, method, **args)
    r = handoff.request
    assert (r.body_expenditure, r.external_uptake, r.unaccepted_supply) == (240, 240, 240)
    assert r.body_after.oxygen_equivalent == 1200
    assert replay_physiological_handoff(handoff, app, actor, method, **args) == handoff
    with pytest.raises(PhysiologyHandoffError, match="historical"):
        replay_physiological_handoff(replace(handoff, objective_candidate="invented"),
                                     app, actor, method, **args)
    assert app.authoritative_digest() == before


def test_depletion_requires_shared_earlier_boundary():
    app, duration = qualified_worksite()
    with pytest.raises(EarlierPhysiologyBoundary) as error:
        prepare_physiological_handoff(app, app.fixture.actor_order[0],
            AquaticMethod("water", "heavy"), reader=aquatic_reader(duration, 640),
            exchange_owner=IsolatedExchangeOwner())
    assert error.value.elapsed == 30


def test_power_is_body_stock_and_not_external_oxygen():
    app, duration = qualified_worksite()
    reader = IsolatedReader("N1", PowerState(F(120), False),
                            PowerConditions(F(5), True, True), "low_charge", duration)
    handoff = prepare_physiological_handoff(app, app.fixture.actor_order[0], "idle",
        reader=reader, exchange_owner=IsolatedExchangeOwner())
    assert handoff.request.body_after.joules == 90
    assert handoff.request.body_expenditure == 30
    assert handoff.request.external_uptake == 0
    assert handoff.objective_candidate == "restore_charge"


def test_foreign_exchange_qualification_is_refused():
    app, duration = qualified_worksite()
    class Foreign:
        def qualify_exchange(self, request):
            return ExchangeQualification(replace(request, actor="astra:entity:foreign"),
                                         "astra:receipt:test", "astra:source:test")
    with pytest.raises(PhysiologyHandoffError, match="exact request"):
        prepare_physiological_handoff(app, app.fixture.actor_order[0],
            AquaticMethod("water", "rest"), reader=aquatic_reader(duration),
            exchange_owner=Foreign())


def test_no_default_writer_or_unqualified_time():
    app, duration = qualified_worksite("shared-sense-round")
    with pytest.raises(ValueError, match="duration does not bind"):
        prepare_physiological_handoff(app, app.fixture.actor_order[0],
            AquaticMethod("water", "rest"), reader=aquatic_reader(duration),
            exchange_owner=IsolatedExchangeOwner())


@pytest.mark.parametrize("oxygen,effort,expected_uptake,expected_demand", [
    (1200, "rest", 240, 240),
    (800, "rest", 480, 240),
    (800, "moderate", 480, 480),
    (1000, "heavy", 480, 960),
])
def test_exchange_conservation_at_distinct_reserves(oxygen, effort, expected_uptake, expected_demand):
    app, duration = qualified_worksite()
    handoff = prepare_physiological_handoff(app, app.fixture.actor_order[0],
        AquaticMethod("water", effort), reader=aquatic_reader(duration, oxygen),
        exchange_owner=IsolatedExchangeOwner())
    r = handoff.request
    assert (r.external_uptake, r.body_expenditure) == (expected_uptake, expected_demand)
    assert r.body_after.oxygen_equivalent == oxygen + r.external_uptake - r.body_expenditure


def test_unavailable_support_cannot_become_a_body_credit():
    app, duration = qualified_worksite()
    before = app.authoritative_digest()
    class ScarceSupport:
        def qualify_exchange(self, request):
            if request.external_uptake > 100:
                raise PhysiologyHandoffError("finite support unavailable")
            return IsolatedExchangeOwner().qualify_exchange(request)
    with pytest.raises(PhysiologyHandoffError, match="finite support"):
        prepare_physiological_handoff(app, app.fixture.actor_order[0],
            AquaticMethod("water", "rest"), reader=aquatic_reader(duration),
            exchange_owner=ScarceSupport())
    assert app.authoritative_digest() == before
