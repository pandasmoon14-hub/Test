"""Noncanonical KOE development locality. Static inputs only, no live assay."""
from dataclasses import dataclass
from hashlib import sha256
import json

from astra_runtime.myravant_native_selection import AQ, GAIT, N1, SUPPLY, THERMAL, ORIGINALS, SHEET, VERSION
from astra_runtime.myravant_play_application import PlayApplicationResult
from astra_runtime.myravant_tarrow import Place, TarrowFixture, TarrowLayout, create_tarrow_fixture, identity


def _version(slots, sample):
    inputs = json.dumps([VERSION, SHEET, ORIGINALS, AQ, N1, GAIT, SUPPLY, THERMAL, slots, sample],
                        sort_keys=True)
    return 'koe-1-' + sha256(inputs.encode()).hexdigest()[:24]


@dataclass(frozen=True, kw_only=True)
class NativeFixture(TarrowFixture):
    sample: int
    allocations: tuple[tuple[str, str], ...]

    def __post_init__(self):
        super().__post_init__()
        if (self.provenance.fixture_version != _version(self.allocations, self.sample)
                or tuple(actor for actor, _ in self.allocations) !=
                (self.player_entity_id, self.actor_presentations[0].entity_id)):
            raise ValueError("Native allocation differs from the fixture binding.")

    @property
    def locality_help(self):
        return ("Noncanonical calibration only. Try profile self, profile partner, "
                "calibrate self, calibrate partner, check self, check partner, check shared sense, save or exit.")


def create_native_fixture(first, seed=None):
    # Generate a new locality and partner identity, never new individual statistics.
    if first not in ORIGINALS or (seed is not None and (type(seed) is not int or not 0 <= seed < 2**32)):
        raise ValueError("Unknown development allocation or invalid seed.")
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
    return NativeFixture(**vars(create_tarrow_fixture(layout=layout)), allocations=slots, sample=sample)


def calibration(sheet):
    case = sheet['local_case']
    if 'resistance' in case:
        rating = sheet['skills']['Examination']
        target = 50 + (sheet['attributes'][4] / 2 + rating) / 2 - case['resistance']
        outcomes = case['result'].split(' / ')
        rows = [f"{roll} ({target-roll:+g}) {result}" for roll, result in
                zip(case['rolls'], outcomes, strict=True)]
        return (f"Quiet water, tactile Examination {rating}, Resistance {case['resistance']}, "
                f"target {target:g}. " + ". ".join(rows) + ". Stage only.")
    raw = case['displacement_mm'] * N1['raw_V_per_mm']
    signal = raw * N1['gain']
    low, high = signal - N1['error_V'], signal + N1['error_V']
    threshold = case['threshold_V']
    result = 'above' if low > threshold else 'below' if high < threshold else 'uncertain'
    return (f"Supported contact pickup, {case['displacement_mm']} mm. Predicted "
            f"{low:.2f}–{high:.2f} V, {result} {threshold:.2f} V. No measured sample.")


def native_request(app, raw):
    if app.fixture.provenance.fixture_version != _version(app.fixture.allocations, app.fixture.sample):
        raise ValueError("Native selection changed during play.")
    command = ' '.join(raw.casefold().split())
    if command == 'check shared sense':
        message = ("Neither allocation has a compatible extraordinary source. No fitted pair, "
                   "assay or mutual consent established. Conditioning cannot start. No charge.")
    elif command in ('check self', 'check partner', 'profile self', 'profile partner', 'calibrate self', 'calibrate partner'):
        action, role = command.split()
        actor = (app.fixture.player_entity_id if role == 'self'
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
            message = (f"{name} ({VERSION}) — {body}. Attributes in sheet order {sheet['attributes']}. "
                       f"{skills}. {', '.join(sheet['specialties'])}. Level {sheet['level']}, "
                       f"XP {sheet['xp']}/{sheet['next_xp']}. No extraordinary source.")
    else:
        message = "This calibration room supports profile and calibration checks only. Type help."
    digest = app.authoritative_digest()
    return PlayApplicationResult(result_type='locality_context', message=message,
                                 authoritative_changed=False, pre_state_digest=digest, post_state_digest=digest)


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
        power = sum(SUPPLY[key] for key in ('controller_W', 'stance_W', 'drive_W'))
        return (prefix + f"Listed loads total {power:g} W against {SUPPLY['delivery_W']} W. "
                f"Still need a live core, delivery, initial temperature ≤ {THERMAL['gait_initial_C_max']} °C, "
                "thermal path and actor-specific traction, load, torque and capture evidence.")
    reserve = (AQ['capacity'], AQ['protected'], AQ['warning'])[sample]
    compression = (0.1, 0.1, 0.2)[sample]
    prefix += (f"AQ-A elective moderate work at {reserve} mg O2-equivalent, "
               f"worst compression {compression:g}, otherwise clear water. ")
    if reserve <= AQ['protected']:
        return prefix + "Protected reserve blocks elective work even at zero net demand."
    rate = AQ['water_rate'] / (2 if compression > AQ['compression_clear_max'] else 1)
    return (prefix + f"Exchange {rate:g} mg/s, demand {AQ['moderate']} mg/s. "
            "Still need actual habitat, fit, training, support and route evidence.")
