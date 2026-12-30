"""Independent, finite developer expectations. No runtime imports or authority.

The coordinates refer only to named development exercises in #542, #544,
#548 and #559. A rejected operation returns None. A qualified no-op retains
its predecessor. No reference model supplies runtime state.
"""
from dataclasses import dataclass, replace
from fractions import Fraction


# Panel, jug, cloth and felt. Residue starts mixed only in the panel.
@dataclass(frozen=True)
class Liquid:
    units: tuple = (3, 0, 0, 0)
    suspended: tuple = (Fraction(2), 0, 0, 0)
    adhered: tuple = (1, 0, 0, 0)


def contact(s, action):
    # Whole units. Partition the source into equal shares, then combine
    # the shares at the destination. Dirt on a surface never participates.
    source, target, rate = {
        'scoop': (0, 1, 2), 'blot': (0, 2, 1), 'felt': (0, 3, 2),
        'press': (3, 2, 1), 'wring': (2, 1, None), 'spill': (1, 0, None),
        'overflow': (1, 0, None),
    }[action]
    available = s.units[source]
    space = (3, 3, 2, 3)[target] - s.units[target]
    if rate is None:
        count = {'wring': available, 'spill': 1, 'overflow': 4}[action]
        if count > available or count > space:
            return None
    else:
        count = min(available, space, rate)
    if not count:
        return None
    share = Fraction(s.suspended[source], available)
    units = list(s.units)
    residues = list(s.suspended)
    for _ in range(count):
        units[source] -= 1
        units[target] += 1
        residues[source] -= share
        residues[target] += share
    return Liquid(tuple(units), tuple(residues), s.adhered)


@dataclass(frozen=True)
class Duty:
    phase: str = 'absent'
    blocks: int = 0
    receipts: tuple = ()
    intervals: tuple = ()
    reason: str | None = None


def participation(s, action, step, limit):
    """#548. One task identity, one caller-qualified interval at most per step."""
    if s.phase == 'absent':
        return Duty('active') if action == 'join' else None
    if action in ('decline', 'join', 'denied', 'predecessor'):
        return None
    if action == 'not-due':
        return s
    if s.phase in ('withdrawn', 'completed', 'externally_satisfied'):
        return None
    if action == 'cancel':
        return replace(s, phase='withdrawn', reason='consent')
    if action == 'pause':
        return None if s.phase == 'paused' else replace(s, phase='paused', reason=None)
    if action == 'resume':
        return None if s.phase == 'active' else replace(s, phase='active', reason=None)
    if s.phase == 'paused':
        return s
    if action == 'retry' and s.receipts:
        return None
    s = replace(s, intervals=s.intervals + (f'i{step}',))
    if action == 'satisfied':
        return replace(s, phase='externally_satisfied', reason='observed')
    if action == 'block':
        n = s.blocks + 1
        return replace(s, phase='withdrawn' if n == limit else 'blocked', blocks=n, reason='busy')
    if action in ('work', 'finish', 'retry'):
        receipt = 'shared' if action == 'retry' else f'work{step}'
        return Duty('completed' if action == 'finish' else 'active', 0,
                    s.receipts + (receipt,), s.intervals)
    raise ValueError('Unknown actor action')


@dataclass(frozen=True)
class Stock:
    placed: bool = True
    tied: bool = False


def inventory(s, action):
    """#542. Single named supported panel and single reusable cord."""
    return {
        (Stock(), 'tie'): Stock(tied=True),
        (Stock(tied=True), 'untie'): Stock(),
        (Stock(), 'lift'): Stock(placed=False),
        (Stock(placed=False), 'put'): Stock(),
    }.get((s, action))


def withdrawal_boundary(limit):
    return [('join', *('block',)*count) for count in (limit - 1, limit, limit + 1)]


def shared_stock(units, reverse, scoop):
    """#548 ordered resolution and #559 blot rates after a joint preparation step.

    Both tools are dry, held by their participants. The player has an empty
    jug. There is no evaporating stock at the start of this interval.
    """
    if (type(units) is not int or not 1 <= units <= 3
            or type(reverse) is not bool or type(scoop) is not bool):
        raise ValueError('Unreviewed shared workbench')
    jug = min(units, 2) if scoop else 0
    remaining = units - jug
    actors = ('tali', 'oren') if reverse else ('oren', 'tali')
    rates = {'oren': 1, 'tali': 2}
    awards = {}
    completion = None
    for actor in actors:
        awards[actor] = min(rates[actor], remaining)
        remaining -= awards[actor]
        if awards[actor] and remaining == 0:
            completion = actor
    return dict(panel=remaining, jug=jug, cloth=awards['oren'], felt=awards['tali'],
                increments={actor:int(bool(value)) for actor, value in awards.items()},
                completion=completion)
