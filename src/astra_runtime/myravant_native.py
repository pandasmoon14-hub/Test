"""Noncanonical KOE development locality. Static inputs only, no live assay."""
from dataclasses import dataclass
from decimal import Decimal
from hashlib import sha256
import json

from astra_runtime.myravant_native_selection import AQ, GAIT, N1, SUPPLY, THERMAL, ORIGINALS, SHEET, VERSION
from astra_runtime.myravant_play_application import MyravantPlayApplication, PlayApplicationResult
from astra_runtime.myravant_tarrow import Place, TarrowFixture, TarrowLayout, create_tarrow_fixture, identity


# Digest of the selected fields at b1f55e2, before role assignment. A changed
# sheet or supply table cannot authorize itself by generating a new campaign ID.
_SELECTION_SHA256 = 'decb069cadf93e8bb6f4b9fe813bf86233272dc7d3e4e9c9f681f4373342c826'


def _version(slots, sample):
    selected = [VERSION, SHEET, ORIGINALS, AQ, N1, GAIT, SUPPLY, THERMAL]
    if sha256(json.dumps(selected, sort_keys=True).encode()).hexdigest() != _SELECTION_SHA256:
        raise ValueError("Native selection differs from the pinned DEC637 inputs.")
    inputs = json.dumps([*selected, slots, sample], sort_keys=True)
    return 'koe-1-' + sha256(inputs.encode()).hexdigest()[:24]


@dataclass(frozen=True, kw_only=True)
class NativeFixture(TarrowFixture):
    requested_player: str
    seed: int | None
    sample: int
    allocations: tuple[tuple[str, str], ...]

    def __post_init__(self):
        super().__post_init__()
        # Rebuild through the same placement owner. Matching just a supplied
        # version allows rebinding roles under another campaign's checkpoint.
        if type(self.sample) is not int or vars(self) != _native_binding(self.requested_player, self.seed):
            raise ValueError("Native allocation differs from the fixture binding.")

    @property
    def locality_help(self):
        return ("Noncanonical calibration only. Try profile self, profile partner, "
                "calibrate self, calibrate partner, check self, check partner, check shared sense, save or exit.")


def create_native_fixture(first, seed=None):
    return NativeFixture(**_native_binding(first, seed))


def _native_binding(first, seed):
    # Generate a new locality and partner identity, never new individual statistics.
    if (type(first) is not str or first not in ORIGINALS or len(ORIGINALS) != 2
            or (seed is not None and (type(seed) is not int or not 0 <= seed < 2**32))):
        raise ValueError("Unknown development allocation or invalid seed.")
    requested_player = first
    other = next(key for key in ORIGINALS if key != first)
    partner = 'partner' if seed is None else f'partner-{seed}'
    if seed is not None and seed % 2:
        first, other = other, first
    slots = ((identity('wayfarer'), first), (identity(partner), other))
    sample = (seed or 0) // 2 % 3
    layout = TarrowLayout(
        version=_version(slots, sample),
        places=(Place('common', 'Calibration room',
                      f'Noncanonical {first} allocation. Type help for development checks.',
                      'development', 'DEC637'),),
        people=((partner, other, 'Development partner. No source or consent inferred.', 'common'),),
        objects=(('lamp', 'Lamp', 'An unlit room fixture.', 'common'),),
        fixed=('lamp',), edges=(), carried=(), contained=(), storage=(), dark=(), open_states=(),
    )
    return dict(vars(create_tarrow_fixture(layout=layout)), requested_player=requested_player,
                seed=seed, allocations=slots, sample=sample)


def validate_native_calibration(app: MyravantPlayApplication) -> str:
    """This version admits only the original WORLD-1 placement, with no history."""
    fixture = app.fixture
    if (not isinstance(fixture, NativeFixture)
            or fixture.provenance.fixture_version != _version(fixture.allocations, fixture.sample)):
        raise ValueError("Native selection changed during play.")
    # Checkpoint restoration sorts placement relations. The canonical digest
    # accounts for that ordering but can repeat after reversible actions.
    state = app.runtime_state
    histories = (
        state.movement_state.committed_transitions,
        state.committed_custody_transitions,
        state.committed_object_state_transitions,
        state.committed_object_lit_transitions,
        state.committed_storage_transitions,
        state.committed_object_displacement_transitions,
        state.committed_actor_object_handoff_transitions,
        state.logical_time_state.committed_transitions,
    )
    digest = app.authoritative_digest()
    if any(histories) or digest != MyravantPlayApplication.new(fixture=fixture).authoritative_digest():
        raise ValueError("Native calibration requires the original campaign placement and no actions.")
    return digest


def calibration(sheet):
    case = sheet['local_case']
    if 'resistance' in case:
        rating = sheet['skills']['Examination']
        echo = sheet['attributes'][4]
        competency = (echo / 2 + rating) / 2
        target = 50 + competency + case['enhancement'] - case['resistance'] - case['constraint']
        outcomes = case['result'].split(' / ')
        rows = [f"{roll} ({target-roll:+g}) {result}" for roll, result in
                zip(case['rolls'], outcomes, strict=True)]
        return (f"Quiet water, tactile Examination {rating}, Echo {echo}, Resistance {case['resistance']}, "
                f"target {target:g}. " + ". ".join(rows) + ". Stage only.")
    raw = case['displacement_mm'] * N1['raw_V_per_mm']
    signal = raw * N1['gain']
    low, high = signal - N1['error_V'], signal + N1['error_V']
    threshold = case['threshold_V']
    result = 'above' if low > threshold else 'below' if high < threshold else 'uncertain'
    return (f"Supported contact pickup, {case['displacement_mm']} mm. Predicted "
            f"{low:.2f}–{high:.2f} V, {result} {threshold:.2f} V. No measured sample.")


def native_request(app: MyravantPlayApplication, raw: str) -> PlayApplicationResult:
    _, _, result = route_native_request(app, raw)
    return result


def route_native_request(
    app: MyravantPlayApplication, raw: str,
) -> tuple[str, str | None, PlayApplicationResult]:
    """Report the actual calibration route alongside its read-only result."""
    digest = validate_native_calibration(app)
    command = ' '.join(raw.casefold().split())
    action, _, subject = command.partition(' ')
    if command == 'check shared sense':
        message = ("Neither allocation has a compatible extraordinary source. No fitted pair, "
                   "assay or mutual consent established. Conditioning cannot start. No charge.")
    elif action in ('check', 'profile', 'calibrate') and subject in ('self', 'partner'):
        actor = (app.fixture.player_entity_id if subject == 'self'
                 else app.fixture.actor_presentations[0].entity_id)
        name = dict(app.fixture.allocations)[actor]
        sheet = ORIGINALS[name]
        if action == 'check':
            message = check_envelope(sheet, app.fixture.sample)
        elif action == 'calibrate':
            message = "Reference only, no draw or observation. " + calibration(sheet)
        else:
            skills = ', '.join(f'{key} {value}' for key, value in sheet['skills'].items())
            body = (f"N1, initial {sheet['charge_J']} J, {sheet['episodes']} episodes, "
                    f"{sheet['associations']} associations" if 'charge_J' in sheet else
                    f"SK-01, {sheet['condition']}, AQ-A capacity {AQ['capacity']} mg O2-equivalent")
            message = (f"Sheet values only. {name} ({VERSION}) — {body}. "
                       f"Attributes in sheet order {sheet['attributes']}. "
                       f"{skills}. {', '.join(sheet['specialties'])}. Level {sheet['level']}, "
                       f"XP {sheet['xp']}/{sheet['next_xp']}. No extraordinary source.")
    else:
        return 'unsupported', raw.strip() or None, PlayApplicationResult(
            result_type='unsupported_input',
            message="This calibration room supports profile and calibration checks only. Type help.",
            failure_class='unsupported_input_no_executable_route',
            pre_state_digest=digest, post_state_digest=digest,
        )
    return f'native_{action}', subject, PlayApplicationResult(
        result_type='locality_context', message=message, pre_state_digest=digest, post_state_digest=digest,
    )


def check_envelope(sheet, sample):
    """Generated boundary exercises. Eliminate incompatible methods, never certify fit."""
    prefix = "Hypothetical inputs only. "
    if 'charge_J' in sheet:
        voltage = (5, 5.3, 5)[sample]
        payload = (0.1, 0.1, 0.11)[sample]
        prefix += f"N1 gait at {voltage} V with {payload} kg payload. "
        low, high = SUPPLY['voltage_V']
        if not low <= voltage <= high:
            return prefix + "Supply outside the declared voltage range."
        if payload > GAIT['payload_kg']:
            return prefix + "Payload exceeds the supported gait limit."
        # DEC533 §30.4 L1 uses continuous contact sensing on the same supply.
        sensing = Decimal(str(SUPPLY['pickup_W'])) + Decimal(str(SUPPLY['conditioner_W']))
        power = sensing + sum(Decimal(str(SUPPLY[key])) for key in ('controller_W', 'stance_W', 'drive_W'))
        case = sheet['local_case']
        speed = Decimal(str(GAIT['speed_m_s']))
        seconds = Decimal(str(case['lane_m'])) / speed
        alternate = Decimal(str(case['alternate_start_J'])) / power
        return (prefix + f"Maximum gait needs {power:f} W against {SUPPLY['delivery_W']} W, "
                f"including {sensing:f} W for pickup and conditioning. No simultaneous tap. "
                f"At {speed:f} m/s the {case['lane_m']} m lane requires {seconds:f} s and {power * seconds:f} J. "
                f"The alternate {case['alternate_start_J']} J limits gait to {alternate:f} s "
                f"({alternate * speed:f} m) with no energy left to sense. "
                f"Still need a live core, delivery, dry firm level ground, {GAIT['contacts_min']} stable contacts, "
                f"initial temperature ≤ {THERMAL['gait_initial_C_max']} °C, "
                "thermal path and actor-specific traction, load, torque and capture evidence.")
    reserve = (AQ['capacity'], AQ['protected'], AQ['warning'])[sample]
    compression = (0.1, 0.1, 0.2)[sample]
    prefix += (f"AQ-A elective moderate work at {reserve} mg O2-equivalent, "
               f"worst compression {compression:g}, otherwise clear water. ")
    if reserve <= AQ['protected']:
        return prefix + "Protected reserve blocks elective work even at zero net demand."
    if reserve <= AQ['warning']:
        prefix += "Reserve at warning level. "
    rate = AQ['water_rate'] / (2 if compression > AQ['compression_clear_max'] else 1)
    return (prefix + f"Exchange {rate:g} mg/s, demand {AQ['moderate']} mg/s. "
            "Still need actual habitat, fit, training, support and route evidence.")
