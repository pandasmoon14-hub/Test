"""Bounded physiological exchange preparation for the shared owner.

This module calculates a candidate, never installs it. The shared coordinator
must settle the returned exchange, body change and time at one common boundary.
No default authority can supply a body, stock or permission.
"""
from dataclasses import dataclass
from fractions import Fraction
from typing import Protocol

from astra_runtime.kernel.record_identity import is_valid_record_id
from astra_runtime.myravant_generated_requirements import (
    AquaticState, PowerState, RequirementEvidenceError, assess_generated_requirement,
)


class PhysiologyHandoffError(RequirementEvidenceError):
    pass


class EarlierPhysiologyBoundary(PhysiologyHandoffError):
    def __init__(self, elapsed):
        self.elapsed = elapsed
        super().__init__("shared time must be requalified at the earlier boundary")


@dataclass(frozen=True)
class ExchangeRequest:
    campaign: str
    actor: str
    root: str
    constitution: str
    body_receipt: str
    resource_receipt: str
    environment_receipt: str
    duration_receipt: str
    profile: str
    seconds: Fraction
    body_before: AquaticState | PowerState
    body_after: AquaticState | PowerState
    resource_unit: str
    body_expenditure: Fraction
    external_uptake: Fraction
    unaccepted_supply: Fraction
    status: str


@dataclass(frozen=True)
class ExchangeQualification:
    """Owner-issued preparation evidence, still uncommitted."""
    request: ExchangeRequest
    receipt_id: str
    source_id: str


class ExchangeOwner(Protocol):
    def qualify_exchange(self, request: ExchangeRequest) -> ExchangeQualification:
        """Resolve finite stock, body, habitat and common prior root.

        The shared coordinator must revalidate the result before committing
        any time, resource or body write. This is not a settlement receipt.
        """
        ...


@dataclass(frozen=True)
class PhysiologicalHandoff:
    request: ExchangeRequest
    qualification: ExchangeQualification
    objective_candidate: str | None


def prepare_physiological_handoff(app, actor, method, *, reader, exchange_owner):
    """Prepare one complete span, or require the coordinator to split it."""
    assessment = assess_generated_requirement(app, actor, method, reader=reader)
    evidence, result = assessment.evidence, assessment.projection
    if result.elapsed < evidence.seconds:
        if result.elapsed > 0:
            raise EarlierPhysiologyBoundary(result.elapsed)
        raise PhysiologyHandoffError("physiological operation is unavailable")
    if result.status != "complete" or result.elapsed <= 0:
        raise PhysiologyHandoffError("physiological operation did not complete")

    uptake = rejected = Fraction()
    if evidence.profile == "AQ-A":
        before, after = evidence.body, result.state
        demand = result.demand_per_second * result.elapsed
        supply = result.supply_per_second * result.elapsed
        uptake = after.oxygen_equivalent - before.oxygen_equivalent + demand
        rejected = supply - uptake
        unit = "mg-O2-equivalent"
    else:
        before, after = evidence.body, result.state
        demand = result.watts * result.elapsed
        if before.joules - after.joules != demand:
            raise PhysiologyHandoffError("power accounting differs")
        unit = "J"
    if min(demand, uptake, rejected) < 0:
        raise PhysiologyHandoffError("exchange accounting differs")
    request = ExchangeRequest(
        evidence.campaign, actor, evidence.root_digest, evidence.constitution,
        evidence.body_receipt, evidence.resource_receipt, evidence.environment_receipt,
        evidence.duration_receipt, evidence.profile, result.elapsed, before, after,
        unit, demand, uptake, rejected, result.status,
    )
    qualification = exchange_owner.qualify_exchange(request)
    if (type(qualification) is not ExchangeQualification
            or qualification.request != request
            or not is_valid_record_id(qualification.receipt_id)
            or not is_valid_record_id(qualification.source_id)):
        raise PhysiologyHandoffError("exchange owner did not qualify this exact request")
    if app.authoritative_digest() != request.root:
        raise PhysiologyHandoffError("world changed during exchange preparation")
    return PhysiologicalHandoff(request, qualification, assessment.objective_candidate)


def replay_physiological_handoff(recorded, app, actor, method, *, reader, exchange_owner):
    """Reconstruct against the original prior root and historical owner evidence."""
    replayed = prepare_physiological_handoff(
        app, actor, method, reader=reader, exchange_owner=exchange_owner)
    if type(recorded) is not PhysiologicalHandoff or replayed != recorded:
        raise PhysiologyHandoffError("historical physiological handoff differs")
    return replayed
