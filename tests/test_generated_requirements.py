"""Read-only projections and isolated evidence-reader contract checks."""
from dataclasses import replace
from fractions import Fraction as F
import json
from pathlib import Path

import pytest

from astra_runtime.myravant_generated_annex import GeneratedAnnexApplication, create_generated_annex
from astra_runtime.domain.persistent_world_logical_time import (
    QualifiedTemporalEvidence, commit_qualified_world1_time, create_qualified_world1_time,
    digest_persistent_world_logical_time_state, prepare_qualified_world1_time,
    serialize_persistent_world_logical_time_state, restore_persistent_world_logical_time_state,
)
from astra_runtime.domain.persistent_world_runtime_composition import (
    replace_persistent_world_runtime_logical_time_state,
)
from astra_runtime.kernel.command_envelope import create_command_envelope
from astra_runtime.myravant_generated_requirements import (
    AquaticMethod, AquaticState, Habitat, PowerConditions, PowerState, RequirementEvidence,
    RequirementEvidenceError, assess_generated_requirement, aquatic_class, project_aquatic,
    project_power, PHYSIOLOGY_ASSESSMENT_PROCEDURE,
)

VECTORS = json.loads((Path(__file__).resolve().parents[1] /
                      "docs/development/evidence/generated_requirements_oracle.json").read_text())


def q(x):
    return None if x is None else F(str(x))


@pytest.mark.parametrize("case", VECTORS["aquatic"])
def test_aquatic_projection_against_pinned_reference(case):
    s, h, m, expected = (case[k] for k in ("initial", "habitat", "method", "result"))
    state = AquaticState(q(s["O"]), q(s["dry"]), q(s["humid"]), s["exchangeImpaired"])
    habitat = Habitat(*(q(h.get(k)) for k in ("DO", "turbidity", "compression", "temp", "salinity", "depth")),
                      h.get("clean"), h.get("breathable"), h.get("dry", False), h.get("humidRest", False))
    method = AquaticMethod(m["medium"], m["effort"], m.get("route", False), m.get("fit", False),
                           m.get("trained", False), m.get("escape", False))
    result = project_aquatic(state, habitat, method, q(case["seconds"]))
    assert result.status == expected["status"]
    assert result.elapsed == q(expected["elapsed"])
    assert result.state.oxygen_equivalent == q(expected["state"]["O"])
    assert result.state.dry_seconds == q(expected["state"]["dry"])
    assert result.state.humid_seconds == q(expected["state"]["humid"])
    if "class" in expected:
        assert result.habitat_class == expected["class"]
        assert result.supply_per_second - result.demand_per_second == q(expected["net"])


@pytest.mark.parametrize("case", VECTORS["electric"])
def test_power_projection_against_pinned_reference(case):
    s, h, expected = (case[k] for k in ("initial", "conditions", "result"))
    result = project_power(PowerState(q(s["J"]), s["dormant"]),
                           PowerConditions(q(h.get("V")), h["thermal"], h["dry"],
                                           h["locked"], h["coupled"]),
                           case["method"], q(case["seconds"]))
    assert result.status == expected["status"]
    assert result.elapsed == q(expected["elapsed"])
    assert result.state.joules == q(expected["state"]["J"])
    assert result.state.dormant == expected["state"]["dormant"]


def test_protected_boundary_and_unknown_habitat():
    h = Habitat(F(7), F(5), F(1, 20), F(20), F(10), F(1), True)
    s = AquaticState(F(160), F(), F())
    method = AquaticMethod("water", "moderate", route=True, fit=True, trained=True)
    assert project_aquatic(s, h, method, F(10)).status == "protected_stop"
    assert project_aquatic(s, h, method, F(10)).elapsed == 0
    assert aquatic_class(replace(h, dissolved_oxygen=None), s) == "conditional"
    assert aquatic_class(replace(h, compression=F(2)), s) == "conditional"
    with pytest.raises(RequirementEvidenceError):
        project_aquatic(replace(s, oxygen_equivalent=F(1201)), h, method, F(1))
    with pytest.raises(RequirementEvidenceError):
        project_aquatic(s, h, method, 0.5)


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


def test_worksite_join_is_read_only_and_local_evidence_scoped():
    app, duration = qualified_worksite()
    actor = app.fixture.actor_order[0]
    before = app.authoritative_digest()
    h = Habitat(F(7), F(5), F(1, 20), F(20), F(10), F(1), True)
    aquatic = IsolatedReader("AQ-A", AquaticState(F(1200), F(), F()), h, duration=duration)
    result = assess_generated_requirement(app, actor, AquaticMethod("water", "heavy"), reader=aquatic)
    assert result.projection.state.oxygen_equivalent == 720
    assert result.objective_candidate is None
    electric = IsolatedReader("N1", PowerState(F(120), False),
                              PowerConditions(F(5), True, True), "low_charge", duration)
    other = assess_generated_requirement(app, actor, "idle", reader=electric)
    assert other.projection.state.joules == 90
    assert other.objective_candidate == "restore_charge"
    assert app.authoritative_digest() == before
    assert not app.activity_records
    with pytest.raises(RequirementEvidenceError):
        assess_generated_requirement(app, "astra:entity:foreign", "idle", reader=electric)
    with pytest.raises(RequirementEvidenceError):
        assess_generated_requirement(app, actor, "idle", reader=aquatic)


@pytest.mark.parametrize("change", [
    {"actor": "astra:entity:foreign"}, {"root_digest": "stale"},
    {"resource_receipt": "unverified"}, {"local_receipt": None, "local_signal": "low_charge"},
    {"profile": "AQ-B"}, {"constitution": ""}, {"seconds": F(59)},
    {"duration_receipt": "astra:receipt:foreign"},
])
def test_join_rejects_mismatched_or_unqualified_evidence(change):
    app, duration = qualified_worksite()
    reader = IsolatedReader("N1", PowerState(F(120), False), PowerConditions(F(5), True, True),
                            "low_charge", duration)
    class Bad:
        def read(self, **kw):
            return replace(reader.read(**kw), **change)
    with pytest.raises(RequirementEvidenceError):
        assess_generated_requirement(app, app.fixture.actor_order[0], "idle", reader=Bad())


def test_legacy_intervals_cannot_supply_physiological_seconds():
    app = GeneratedAnnexApplication.new(fixture=create_generated_annex(seed=8))
    reader = IsolatedReader("N1", PowerState(F(120), False), PowerConditions(F(5), True, True),
                            duration="astra:receipt:legacy")
    with pytest.raises(RequirementEvidenceError, match="qualified WORLD-1"):
        assess_generated_requirement(app, app.fixture.actor_order[0], "idle", reader=reader)


def test_unrelated_qualified_span_cannot_supply_physiological_seconds():
    app, duration = qualified_worksite("shared-sense-round")
    reader = IsolatedReader("N1", PowerState(F(120), False), PowerConditions(F(5), True, True),
                            duration=duration)
    with pytest.raises(RequirementEvidenceError, match="duration does not bind"):
        assess_generated_requirement(app, app.fixture.actor_order[0], "idle", reader=reader)
