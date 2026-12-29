"""Reviewed fixture bindings. No authority to modify a provider or a campaign."""
from dataclasses import dataclass
from functools import lru_cache
from graphlib import TopologicalSorter
import re
import subprocess
import importlib
import inspect
from pathlib import Path

import myravant_assist as a
from myravant_runtime_structure_audit import BINDING_CLASSES

# An interface version is local to this developer catalog. Neither a later
# decision number nor a derived fixture replaces the earlier campaign family.
@dataclass(frozen=True)
class Profile:
    key: str
    decision: str
    requires: tuple
    owner: str
    state: str
    method: str
    args: tuple
    signature: str
    pre: str
    post: str
    resource: str
    time: str
    failure: str
    actors: str
    visibility: str
    command: str
    router: str
    settlement: str
    test: str
    role: str
    version: int = 1
    deprecated: bool = False
    supersedes: tuple = ()

    @property
    def locality(self):
        return 'tarrow-' + self.key

    @property
    def contract(self):
        return ('docs/decisions/tarrow_' + self.key.replace('-', '_') +
                ('_2' if self.key == 'surface-water' else '_1') + '_contract.md')

    @property
    def journal_method(self):
        return 'wait' if self.key == 'time' else self.method


WATER = '(self, operation, *references, amount=None)'
MATERIAL = '(self, operation, *references)'
LIQUID = 'domain.persistent_world_water_cleaning.execute'
FASTEN = 'domain.persistent_world_material.execute_material'
PROFILES = (
    Profile('material', '#542', (), 'RT-010', 'connections and placement',
            'material', ('tie', 'screen cloth', 'notice board', 'screen cord'), MATERIAL,
            'cloth supported and cord carried', 'cord reserved once', 'whole recoverable cord',
            'no advance', 'refuse without committing', 'current performer', 'qualified endpoints only',
            'tie screen cloth to notice board using screen cord',
            'myravant_tarrow_material.execute_material_locality_request', FASTEN,
            'test_play_material.py::test_screen_connections_independent_and_sight_is_not_movement', 'inventory'),
    Profile('water', '#544', ('#542',), 'RT-010', 'water, suspended and adhered residue',
            'water', ('rinse', 'cleaning brush', 'pouring jug'), WATER,
            'dirty carried brush and visible bath', 'residue enters bath', 'exact residue, water unchanged',
            'no advance', 'refuse without committing', 'current performer', 'visible bath only',
            'rinse cleaning brush in pouring jug', 'myravant_tarrow_water.execute_water_locality_request',
            LIQUID, 'test_play_water_cleaning.py::test_complete_workshop_washing_and_recovery', 'resource'),
    Profile('time', '#546', ('#544',), 'WORLD-1 with AFQR-17', 'logical clock and exposure',
            'duration_results', ('wait', 3), '(self, kind, steps)',
            '1..32 whole steps', 'three ordered acknowledgments', 'passive exposure before action',
            'one interval per step', 'stop at acknowledged prefix', 'acting player', 'interval feedback',
            'wait 3 steps', 'myravant_tarrow_time.execute_timed_locality_request',
            'domain.persistent_world_timed_environment.advance_environment',
            'test_play_tarrow_time.py::test_bounded_wait_matches_repeated_single_intervals', 'time'),
    Profile('actors', '#548', ('#546',), 'AFQR-11/12', 'participation commitments',
            'request_cleaning', ('oren kesh', 'practice panel'),
            '(self, actor_reference, surface_reference, tool_reference=None, method=None)',
            'local willing idle participant', 'agreement with no contribution', 'no free tool or cleaning',
            'no advance', 'unwilling or busy refuses', 'separate requester and performer',
            'actor-local opportunity', 'ask oren kesh to clean practice panel',
            'myravant_tarrow_actors.execute_actor_locality_request',
            'domain.persistent_world_actor_participation.accept',
            'test_play_actor_scheduling.py::test_refused_consent_and_busy_request_leave_state_unchanged', 'actor'),
    Profile('surface-water', '#559', ('#548',), 'RT-010', 'finite surface and vessel compartments',
            'water', ('scoop', 'practice panel', 'pouring jug'), WATER,
            'wet panel and carried jug with capacity', 'move up to two units', 'preserve water and residue',
            'one qualified interval', 'dry source refuses', 'current performer, actor work requalifies',
            'accessible surface only', 'scoop from practice panel into pouring jug',
            'myravant_surface_water_application.execute_surface_water_request', LIQUID,
            'test_play_tarrow_surface_water.py::test_recovery_scoop_blot_wring_and_durable_restart', 'resource'),
    Profile('structures', '#561', ('#559',), 'RT-010 with AFQR-18', 'support and connections',
            'material', ('tie', 'work panel', 'barrier crossbar', 'work cord'), MATERIAL,
            'both supported and cord carried', 'directional obstruction', 'whole recoverable cord',
            'one qualified interval', 'no duplicate reservation', 'performer-specific opportunity',
            'movement and sight differ', 'tie work panel to barrier crossbar using work cord',
            'myravant_structures_application.execute_structures_request', FASTEN,
            'test_play_tarrow_structures.py::test_same_whole_stock_is_reconfigured_into_two_different_functions',
            'environment'),
    Profile('transformation', '#555', ('#548',), 'RT-010 with WORLD-1', 'component fit and lineage',
            'contribute_transformation', (), '(self)', 'selected refit with actual held tool',
            'one qualified stage', 'same whole component, reusable tool', 'one attempted interval',
            'blocked contribution may retain elapsed time', 'player or consenting actor, distinct custody',
            'visible fit only', 'work transformation', 'myravant_tarrow_transformation.execute_transformation_request',
            'domain.persistent_world_material.record_stage',
            'test_play_transformation_1.py::test_refit_requires_actual_custody_and_restores_function_with_replay',
            'transition'),
)
BY_KEY = {p.key: p for p in PROFILES}
# Frozen provider, owner, terminal, decision and prerequisite bytes reviewed at
# the #635 tree. The lock is deliberately separate from observed signatures.
LOCK = 'docs/development/mdial_interfaces.json'


def path(name):
    return 'src/' + name.rpartition('.')[0].replace('.', '/') + '.py'


def ancestry(profiles):
    by_decision = {}
    for p in profiles:
        if p.decision in by_decision or type(p.version) is not int or p.version < 1:
            raise ValueError('Ambiguous decision or invalid version')
        by_decision[p.decision] = p
    graph = {p.decision: p.requires + p.supersedes for p in profiles}
    ordered = list(TopologicalSorter(graph).static_order())
    if set(ordered) != set(graph):
        raise ValueError('Unresolved prerequisite or supersession')
    result = {}
    for key in ordered:
        parents = graph[key]
        result[key] = tuple(sorted(set(parents).union(*(result[k] for k in parents))))
    return result


def sources(p):
    qualified = BINDING_CLASSES[p.locality]
    return {p.contract, path(qualified), path('astra_runtime.' + p.router),
            path('astra_runtime.' + p.settlement), 'src/astra_runtime/myravant_terminal.py',
            'tests/' + p.test.partition('::')[0]}


def lock_inputs(repo=a.ROOT):
    """Inventory for manual review only. Recomputing a lock is not approval."""
    names = a.tracked(repo)
    files = sorted(set.union(*(sources(p) for p in PROFILES)))
    return {f: a.digest(a.source(repo, f, names).read_bytes().replace(b'\r\n', b'\n')) for f in files}


def semantics(p, lock):
    return dict(authority=p.decision, owner=p.owner, state=p.state, inputs=[p.method, list(p.args)],
                outputs='ordered results' if p.key == 'time' else 'one application result',
                preconditions=p.pre, postconditions=p.post, resource=p.resource,
                time=p.time, failure=p.failure, persistence=lock['format'], replay=p.journal_method,
                history=lock['contract'], actors=p.actors, visibility=p.visibility,
                compatibility=[p.version, 1, 'same fixture only'])


def assess(existing, requested, *, profile):
    """No similarity score. Require a disposition for every semantic dimension."""
    if type(existing) is not dict or type(requested) is not dict:
        raise ValueError('Expected semantic records')
    dimensions = set(semantics(profile, {'format': '', 'contract': ''}))
    missing = sorted(k for k in dimensions | set(existing) | set(requested)
                     if k not in dimensions or not existing.get(k) or not requested.get(k))
    differences = sorted(k for k in existing.keys() & requested.keys()
                         if a.encoded(requested[k]) != a.encoded(existing[k]))
    if missing or not existing or {'authority', 'owner', 'history'} & set(differences):
        outcome = 'escalate'
    elif not differences:
        outcome = 'reuse'
    elif differences == ['inputs'] and requested['inputs'] == ['command', profile.command]:
        outcome = 'adapt'     # this exact reviewed public request
    elif differences == ['outputs'] and requested['outputs'] == [existing['outputs'], 'restore comparison']:
        outcome = 'extend'    # external, read-only observation
    else:
        outcome = 'reject'
    return dict(outcome=outcome, missing=missing, differences={
        k: [existing[k], requested[k]] for k in differences}, permission_to_modify=False)


def resolve(qualified, repo):
    module, _, name = qualified.rpartition('.')
    loaded = importlib.import_module(module)
    if Path(loaded.__file__).read_bytes().replace(b'\r\n', b'\n') != (
            repo / path(qualified)).read_bytes().replace(b'\r\n', b'\n'):
        raise ValueError('Installed provider differs from checkout: ' + module)
    return getattr(loaded, name)


def signature(p, repo=a.ROOT):
    provider = BINDING_CLASSES[p.locality]
    cls = resolve(provider, repo)
    method = getattr(cls, p.method)
    inspect.signature(method).bind(None, *p.args)
    if p.journal_method not in cls.replay_methods:
        raise ValueError('Missing replay registration')
    observed = str(inspect.signature(method))
    if observed != p.signature:
        raise ValueError('Changed interface')
    router = resolve('astra_runtime.' + p.router, repo)
    settlement = resolve('astra_runtime.' + p.settlement, repo)
    return dict(provider=provider, method=inspect.unwrap(method).__qualname__, signature=observed,
                router=p.router, router_signature=str(inspect.signature(router)),
                settlement=p.settlement, owner_signature=str(inspect.signature(settlement)),
                restore=str(inspect.signature(cls.restore)), format=cls.checkpoint_format,
                contract=p.contract, command=p.command, decision=p.decision,
                semantics=semantics(p, {'format': cls.checkpoint_format, 'contract': p.contract}))


@lru_cache(maxsize=4)
def _history_digest(revision, count, repo):
    # The key is immutable and the value never exposes cached mutable data.
    from myravant_patterns import history
    return a.digest(a.encoded(history(revision, count=count, repo=repo)))


def verified_history(value, repo):
    """A supplied group must be reproducible from actual first-parent commits."""
    rev = value['revision']
    if not isinstance(rev, str) or not re.fullmatch('[a-f0-9]{40}', rev):
        raise ValueError('Missing historical commit')
    a.dev.git(repo, 'merge-base', '--is-ancestor', rev, 'HEAD')
    n = len(value['assignments'])
    if a.digest(a.encoded(value)) != _history_digest(rev, n, str(Path(repo).resolve())):
        raise ValueError('Historical recurrence evidence differs from Git')
    return rev


def select(key, *, version=1, decision=None, request=None, profiles=PROFILES, repo=a.ROOT,
           history=None):
    """Revalidate reviewed registrations, all ancestor inputs and actual provider bindings."""
    result = dict(key=key, selected=False, permission_to_modify=False, gaps=[],
                  limits='Local approved fixture bindings only. Verify later owner dispositions separately.')
    try:
        chain = ancestry(profiles)
        if type(version) is not int:
            raise ValueError('Invalid version')
        matches = [p for p in profiles if p.key == key and p.version == version]
        if len(matches) != 1:
            raise ValueError('Missing or conflicting version')
        p, = matches
        if p.deprecated or any(p.decision in r.supersedes for r in profiles):
            raise ValueError('Deprecated or superseded decision')
        if decision is not None and decision != p.decision:
            raise ValueError('Stale decision')
        names = a.tracked(repo)
        lock = a.read_json(a.source(repo, LOCK, names))
        if type(lock['version']) is not int or lock['version'] != 1:
            raise ValueError('Unsupported interface manifest')
        parents = chain[p.decision]
        files = {}
        for entry in profiles:
            if entry.decision not in (*parents, p.decision):
                continue
            if entry.deprecated or any(entry.decision in r.supersedes for r in profiles):
                raise ValueError('Changed prerequisite: ' + entry.decision)
            expected = lock['bindings'][entry.key]
            if (entry != BY_KEY[entry.key] or
                    BINDING_CLASSES.get(entry.locality) != expected['interface']['provider']):
                raise ValueError('Missing or changed runtime registration: ' + entry.key)
            for name in sorted(sources(entry) - files.keys()):
                data = a.source(repo, name, names).read_bytes().replace(b'\r\n', b'\n')
                files[name] = a.digest(data)
                if lock['files'].get(name) != files[name]:
                    raise ValueError('Stale contract or provider: ' + name)
            if (list(entry.requires) != expected['requires'] or list(entry.supersedes) != expected['supersedes']
                    or signature(entry, repo) != expected['interface']):
                raise ValueError('Unreviewed signature, owner or prerequisites: ' + entry.key)
        interface = lock['bindings'][key]['interface']
        result.update(interface=interface, ancestry=list(parents), sources=files,
                      authority_sha256=a.digest(a.encoded([interface, files, parents])))
        if history is not None:
            result["history_source"] = verified_history(history, repo)
            leads = sorted({i for group in history['recurring'] if group['role'] == p.role
                            for i in group['members'] if history['observations'][i]['path'] in sources(p)})
            result['historical_leads'] = leads
            if not leads:
                raise ValueError('No recurrence evidence for this contract')
        original = interface['semantics']
        reuse = assess(original, original if request is None else request, profile=p)
        result.update(reuse=reuse, selected=reuse['outcome'] in ('reuse', 'adapt', 'extend'))
    except (ValueError, KeyError, TypeError, ImportError, AttributeError, OSError, RuntimeError,
            subprocess.CalledProcessError) as exc:
        result['gaps'].append(str(exc))
    return result


MANIFEST = 'docs/doctrine/control/post_r2a_transition_manifest.yaml'


def decisions(repo=a.ROOT):
    """Extract only explicit, scoped dispositions from the tracked control manifest."""
    names = a.tracked(repo)
    data = a.source(repo, MANIFEST, names).read_bytes()
    manifest = a.dev.strict_json(data)
    rows, superseded, unrecognized = {}, {}, []
    for key, record in manifest.items():
        if not key.startswith('dec') or not isinstance(record, dict):
            continue
        owner = record.get('owner_authority')
        if not owner or not isinstance(record.get('dispositions'), dict):
            unrecognized.append(key)
            continue
        contract = record['scope_contract']
        digest = a.digest(a.source(repo, contract, names).read_bytes())
        for scope, state in record['dispositions'].items():
            ref = owner + ' ' + scope
            if ref in rows:
                raise ValueError('Conflicting disposition: ' + ref)
            rows[ref] = dict(record=key, decision=owner, scope=scope, status=state,
                             version=record['record_version'], contract=contract,
                             contract_sha256=digest, superseded_by=None)
        if 'supersedes_only' in record:
            prior = record['supersedes_only']
            if prior in superseded:
                raise ValueError('Ambiguous replacement')
            superseded[prior] = owner
    for ref, owner in superseded.items():
        if ref not in rows or rows[ref]['decision'] == owner:
            raise ValueError('Unresolved supersession')
        rows[ref]['superseded_by'] = owner
    replacements = TopologicalSorter()
    for prior, owner in superseded.items():
        replacements.add(owner, rows[prior]['decision'])
    list(replacements.static_order())
    return dict(source=MANIFEST, sha256=a.digest(data), dispositions=rows, unresolved=unrecognized,
                permission_to_modify=False, limits='No later external decisions inferred. Retain conditional gates.')


if __name__ == '__main__':
    import argparse
    import json
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('key', choices=[*BY_KEY, 'decisions'])
    parser.add_argument('--history', type=Path)
    parser.add_argument('--request', type=Path)
    parser.add_argument('--decision')
    parser.add_argument('--version', type=int, default=1)
    opt = parser.parse_args()
    result = decisions() if opt.key == 'decisions' else select(
        opt.key, decision=opt.decision, version=opt.version,
        history=a.read_json(opt.history) if opt.history else None,
        request=a.read_json(opt.request) if opt.request else None)
    print(json.dumps(result, sort_keys=True))
    if result.get('selected') is False:
        raise SystemExit(1)
