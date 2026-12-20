"""Read-only, source-pinned requirement projections for generated actors.

No stock, physiology, time, knowledge, or undertaking is committed here. A
trusted backend must resolve all evidence from the corresponding owners. The
legacy worksite alone cannot supply it. Projections are not action permissions.
"""
from dataclasses import dataclass
from fractions import Fraction
from typing import Protocol

from astra_runtime.kernel.record_identity import is_valid_record_id
from astra_runtime.domain.persistent_world_logical_time import (
    QUALIFIED_WORLD1_PROFILE_ID, PersistentWorldLogicalTimeState,
)
from astra_runtime.myravant_native_selection import AQ, SUPPLY
from astra_runtime.myravant_native import _version


class RequirementEvidenceError(ValueError):
    pass


# Proposed read-only assessment route. No temporal provider is registered for
# this route by the worksite. Other qualified spans (including DEC599 rounds)
# do not establish physiological duration.
PHYSIOLOGY_ASSESSMENT_PROCEDURE = "native-physiology-assessment-v1"


def _q(value):
    if type(value) not in (int, Fraction) or value < 0:
        raise RequirementEvidenceError("nonnegative exact quantity required")
    return Fraction(value)


def _id(value):
    if not is_valid_record_id(value):
        raise RequirementEvidenceError("owner record identity required")
    return value


@dataclass(frozen=True)
class Habitat:
    dissolved_oxygen: Fraction | None
    turbidity: Fraction | None
    compression: Fraction | None
    temperature: Fraction | None
    salinity: Fraction | None
    depth: Fraction | None
    clean: bool | None
    breathable: bool | None = None
    dry: bool = False
    humid_rest: bool = False

    def __post_init__(self):
        if (self.clean is not None and type(self.clean) is not bool
                or self.breathable is not None and type(self.breathable) is not bool
                or type(self.dry) is not bool or type(self.humid_rest) is not bool):
            raise RequirementEvidenceError("explicit habitat qualifications required")


@dataclass(frozen=True)
class AquaticState:
    oxygen_equivalent: Fraction
    dry_seconds: Fraction
    humid_seconds: Fraction
    exchange_impaired: bool = False

    def __post_init__(self):
        if type(self.exchange_impaired) is not bool:
            raise RequirementEvidenceError("explicit exchange condition required")


@dataclass(frozen=True)
class AquaticMethod:
    medium: str
    effort: str
    route: bool = False
    fit: bool = False
    trained: bool = False
    escape: bool = False

    def __post_init__(self):
        if any(type(x) is not bool for x in (self.route, self.fit, self.trained, self.escape)):
            raise RequirementEvidenceError("explicit method qualifications required")


@dataclass(frozen=True)
class AquaticProjection:
    state: AquaticState
    elapsed: Fraction
    status: str
    habitat_class: str
    supply_per_second: Fraction | None = None
    demand_per_second: Fraction | None = None


def aquatic_class(habitat, state):
    """AQ-A classification, using the pinned SK-01 A envelope."""
    h = habitat
    values = (h.dissolved_oxygen, h.turbidity, h.compression, h.temperature,
              h.salinity, h.depth)
    if any(type(v) not in (int, Fraction) for v in values) or type(h.clean) is not bool:
        return "conditional"
    if h.dissolved_oxygen < 0 or h.turbidity < 0 or not 0 <= h.compression <= 1:
        return "conditional"
    if (not h.clean or not AQ["temp_C"][0] <= h.temperature <= AQ["temp_C"][1]
            or not AQ["salinity_ppt"][0] <= h.salinity <= AQ["salinity_ppt"][1]
            or not 0 <= h.depth <= AQ["depth_m_max"]):
        return "out_of_envelope"
    if (h.dissolved_oxygen < AQ["oxygen_impaired_min"]
            or h.turbidity > AQ["impaired_turbidity_max"]
            or h.compression > Fraction(str(AQ["compression_impair_max"]))):
        return "blocked"
    if (h.dissolved_oxygen < AQ["oxygen_clear_min"]
            or h.turbidity > AQ["clear_turbidity_max"]
            or h.compression > Fraction(str(AQ["compression_clear_max"]))
            or _q(state.dry_seconds) >= AQ["dry_limit_s"] or state.exchange_impaired):
        return "impaired"
    return "clear"


def project_aquatic(state, habitat, method, seconds):
    """Forecast the bounded AQ-A reference; never commits the returned state."""
    t = _q(seconds)
    oxygen = _q(state.oxygen_equivalent)
    dry, humid = _q(state.dry_seconds), _q(state.humid_seconds)
    if oxygen > AQ["capacity"] or method.effort not in ("rest", "moderate", "heavy"):
        raise RequirementEvidenceError("invalid AQ-A state or effort")
    def stop(status, cls):
        return AquaticProjection(state, Fraction(), status, cls)
    if method.medium not in ("water", "air"):
        return stop("unresolved_medium", "conditional")
    water = method.medium == "water"
    cls = aquatic_class(habitat, state) if water else (
        "clear" if habitat.breathable is True else "conditional")
    if water and method.route and not (method.fit and method.trained) and not method.escape:
        return stop("route_unqualified", cls)
    if (cls in ("conditional", "out_of_envelope")
            or (water and not method.escape and cls != "clear")
            or (not water and cls != "clear") or (method.escape and not method.route)):
        return stop("return_route_unavailable" if cls == "clear" else cls, cls)
    supply = (Fraction(AQ["water_rate"]) * (
        1 if cls == "clear" else Fraction(1, 2) if cls == "impaired" else 0)
        if water else Fraction(AQ["air_rate"]))
    demand = Fraction(AQ[method.effort])
    floor = (0 if method.escape else AQ["warning"] if method.effort == "heavy"
             else AQ["protected"]) if water else 0
    # The approved protected/warning boundaries also apply to zero-net work.
    if water and not method.escape and oxygen <= floor:
        return AquaticProjection(state, Fraction(), "protected_stop", cls, supply, demand)
    net = supply - demand
    elapsed = min(t, max(Fraction(), (oxygen - floor) / -net)) if net < 0 else t
    new_oxygen = max(Fraction(), min(Fraction(AQ["capacity"]), oxygen + net * elapsed))
    if not water and habitat.dry is True:
        dry += elapsed
        humid = Fraction()
    elif not water and habitat.humid_rest is True and method.effort == "rest":
        humid += elapsed
        if humid >= AQ["rehydrate_s"]:
            dry = Fraction()
    else:
        humid = Fraction()
    status = ("unresolved_harm_boundary" if new_oxygen == 0 else
              "protected_stop" if elapsed < t else "complete")
    return AquaticProjection(AquaticState(new_oxygen, dry, humid, state.exchange_impaired),
                             elapsed, status, cls, supply, demand)


@dataclass(frozen=True)
class PowerState:
    joules: Fraction
    dormant: bool

    def __post_init__(self):
        if type(self.dormant) is not bool:
            raise RequirementEvidenceError("explicit power state required")


@dataclass(frozen=True)
class PowerConditions:
    voltage: Fraction | None
    thermal: bool
    dry: bool
    locked: bool = False
    coupled: bool = False

    def __post_init__(self):
        if any(type(x) is not bool for x in (self.thermal, self.dry, self.locked, self.coupled)):
            raise RequirementEvidenceError("explicit power qualifications required")


@dataclass(frozen=True)
class PowerProjection:
    state: PowerState
    elapsed: Fraction
    status: str
    watts: Fraction | None


def project_power(state, conditions, method, seconds):
    """Selected N1 idle/sensing/tap demand only, without motion or charging."""
    t, joules = _q(seconds), _q(state.joules)
    if joules > SUPPLY["capacity_J"]:
        raise RequirementEvidenceError("invalid N1 charge")
    watts = {"idle": Fraction(str(SUPPLY["controller_W"])),
             "sense": sum(Fraction(str(SUPPLY[k])) for k in
                          ("controller_W", "pickup_W", "conditioner_W")),
             "tap": sum(Fraction(str(SUPPLY[k])) for k in
                        ("controller_W", "pickup_W", "conditioner_W", "tap_W"))}.get(method)
    voltage = conditions.voltage
    lo, hi = (Fraction(str(x)) for x in SUPPLY["voltage_V"])
    if (watts is None or watts > SUPPLY["delivery_W"] or type(voltage) not in (int, Fraction)
            or not lo <= voltage <= hi or not conditions.thermal or not conditions.dry
            or state.dormant or joules == 0
            or (method in ("sense", "tap") and not (conditions.locked and conditions.coupled))):
        return PowerProjection(state, Fraction(), "unavailable", watts)
    if method in ("sense", "tap") and t != 1:
        return PowerProjection(state, Fraction(), "unresolved_duration", watts)
    elapsed = min(t, joules / watts)
    remaining = joules - watts * elapsed
    return PowerProjection(PowerState(remaining, remaining == 0), elapsed,
                           "interrupted" if elapsed < t else "complete", watts)


@dataclass(frozen=True)
class RequirementEvidence:
    campaign: str
    actor: str
    root_digest: str
    constitution: str
    body_receipt: str
    resource_receipt: str
    environment_receipt: str
    duration_receipt: str
    seconds: Fraction
    profile: str
    body: AquaticState | PowerState
    environment: Habitat | PowerConditions
    local_receipt: str | None = None
    local_signal: str | None = None


class RequirementEvidenceReader(Protocol):
    """Backend resolves actual owner evidence at the given common root."""
    def read(self, *, campaign: str, actor: str, root_digest: str) -> RequirementEvidence: ...


@dataclass(frozen=True)
class RequirementAssessment:
    evidence: RequirementEvidence
    projection: AquaticProjection | PowerProjection
    objective_candidate: str | None


def _qualified_duration(app, evidence):
    """Read the committed AFQR-04 span, never a legacy exposure interval."""
    time = app.runtime_state.logical_time_state
    if (not isinstance(time, PersistentWorldLogicalTimeState)
            or time.scheduler_profile_id != QUALIFIED_WORLD1_PROFILE_ID
            or time.campaign_id != evidence.campaign or not time.committed_transitions):
        raise RequirementEvidenceError("qualified WORLD-1 duration is unavailable")
    latest = time.committed_transitions[-1]
    payload = latest.state_delta.payload
    qualification = payload.get("provider_evidence", {})
    if (latest.receipt.status != "committed" or latest.receipt.receipt_id != evidence.duration_receipt
            or qualification.get("campaign_id") != evidence.campaign
            or qualification.get("actor_id") != evidence.actor
            or qualification.get("procedure_id") != PHYSIOLOGY_ASSESSMENT_PROCEDURE):
        raise RequirementEvidenceError("duration does not bind this actor and campaign")
    span = payload.get("span_si")
    if (not isinstance(span, (list, tuple)) or len(span) != 2
            or any(type(n) is not int for n in span) or span[0] < 0 or span[1] <= 0
            or Fraction(*span) != _q(evidence.seconds)):
        raise RequirementEvidenceError("duration differs from committed qualified span")
    return Fraction(*span)


def assess_generated_requirement(app, actor, method, *, reader: RequirementEvidenceReader):
    """Read-only worksite join. No local evidence means no objective candidate."""
    _version((), 0)  # Verify the pinned selected profile data before interpreting it.
    if actor not in app.fixture.actor_order:
        raise RequirementEvidenceError("actor is not admitted to this worksite")
    campaign, root = app.fixture.campaign_id, app.authoritative_digest()
    e = reader.read(campaign=campaign, actor=actor, root_digest=root)
    if (not isinstance(e, RequirementEvidence)
            or (e.campaign, e.actor, e.root_digest) != (campaign, actor, root)
            or not e.constitution):
        raise RequirementEvidenceError("foreign or stale requirement evidence")
    for receipt in (e.body_receipt, e.resource_receipt, e.environment_receipt, e.duration_receipt):
        _id(receipt)
    seconds = _qualified_duration(app, e)
    if e.profile == "AQ-A" and isinstance(e.body, AquaticState) and isinstance(e.environment, Habitat) and isinstance(method, AquaticMethod):
        projection = project_aquatic(e.body, e.environment, method, seconds)
        signals = {"low_margin": "restore_exchange_margin", "dry_readiness": "restore_readiness"}
    elif e.profile == "N1" and isinstance(e.body, PowerState) and isinstance(e.environment, PowerConditions) and type(method) is str:
        projection = project_power(e.body, e.environment, method, seconds)
        signals = {"low_charge": "restore_charge", "service_required": "seek_service"}
    else:
        raise RequirementEvidenceError("unsupported or mismatched constitution")
    if e.local_receipt is not None:
        _id(e.local_receipt)
    elif e.local_signal is not None:
        raise RequirementEvidenceError("local signal lacks actor evidence")
    objective = signals.get(e.local_signal) if e.local_receipt is not None else None
    return RequirementAssessment(e, projection, objective)
