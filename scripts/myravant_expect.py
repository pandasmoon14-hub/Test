"""Handwritten contract expectations. No imports from runtime or generated probes."""
from fractions import Fraction


def require(ok, reason):
    if not ok:
        raise ValueError(reason)


def tick(world):
    return world.runtime_state.logical_time_state.logical_position


def amounts(world):
    """Count from the actual separate compartments, not reducer totals."""
    if not hasattr(world, 'water_state'):
        return {}
    liquid = world.water_state
    env = getattr(world, 'environment_state', None)
    water = sum(q for _, q in liquid.water)
    dirt = sum((q for _, q in liquid.adhered + liquid.suspended), Fraction())
    if env:
        water += sum(q for _, q in env.evaporated)
        dirt += sum(q for _, q in env.deposits)
    return dict(water=water, residue=str(dirt))


def read(world, key):
    def resolve(name):
        return world.fixture.resolve_object_reference(name)
    info = dict(clock=tick(world), history=len(world.journal), total=amounts(world))
    if key in ('material', 'structures'):
        cord = resolve('screen cord' if key == 'material' else 'work cord')
        info['reservations'] = sum(c.fastener == cord for c in world.connections)
        info['custody'], = [r.relation_type for r in world.state.representation.relations
                            if r.subject_entity_id == cord]
    elif key in ('water', 'surface-water'):
        q = world.water_state
        jug = resolve('pouring jug')
        info.update(jug=dict(q.water)[jug], suspended=str(dict(q.suspended)[jug]))
        if key == 'surface-water':
            panel = resolve('practice panel')
            info.update(panel=dict(q.water)[panel], adhered=str(dict(q.adhered)[panel]))
    elif key == 'actors':
        tasks = world.participation_state.records
        task = tasks[-1] if tasks else None
        info.update(tasks=len(tasks), active=bool(task and task.status == 'active'),
                    contributions=len(task.contributions) if task else 0,
                    distinct_actors=bool(task and task.actor_id != task.source_actor_id))
    elif key == 'transformation':
        state = world.transform_state
        info.update(roles=dict(state.roles), part=resolve('barrier crossbar'),
                    stage=state.work.stage if state.work else None, lineage=len(state.lineage))
    elif key != 'time':
        raise ValueError('Missing oracle')
    return info


def expected(key, before, after, *, repeat=False):
    """Only the seven fixed profiles, including one exact repeat after restart."""
    advances = {'material': 0, 'water': 0, 'time': 3, 'actors': 0,
                'surface-water': 1, 'structures': 1, 'transformation': 1}
    refused = repeat and key in ('water', 'material', 'actors', 'structures')
    commits = 0 if refused else 3 if key == 'time' else 1
    require(after['history'] - before['history'] == commits, 'duplicate or missing settlement')
    require(after['clock'] - before['clock'] == (0 if refused else advances[key]), 'temporal advance')
    require(after['total'] == before['total'], 'conservation')
    if refused:
        require(before == after, 'refusal changed state')
    elif key in ('structures', 'material'):
        require((before['reservations'], after['reservations']) == (0, 1)
                and before['custody'] == 'carried_by' and after['custody'] == 'reserved_by',
                'exclusive allocation')
    elif key == 'water':
        require(before['jug'] == after['jug'] == 3 and after['suspended'] == '2'
                and before['suspended'] == '0', 'rinse recipient')
    elif key == 'surface-water':
        moved = min(2, before['panel'], 3 - before['jug'])
        require(moved > 0 and after['panel'] == before['panel'] - moved
                and after['jug'] == before['jug'] + moved and before['adhered'] == after['adhered'],
                'surface recovery or wrong dirt compartment')
    elif key == 'actors':
        require(after['tasks'] == before['tasks'] + 1 and after['active'] and
                after['distinct_actors'] and not after['contributions'], 'consent or free work')
    elif key == 'transformation':
        role = 'fit' if repeat else 'prepared'
        require(before['stage'] == int(repeat) and after['stage'] == before['stage'] + 1
                and after['lineage'] == before['lineage'] + 1 and before['part'] == after['part']
                and after['roles'] == {**before['roles'], before['part']: role}, 'whole-component lineage')
    return dict(commits=commits, refusal=refused, elapsed=after['clock']-before['clock'])
