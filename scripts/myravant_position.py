"""Join local progress and reviewed task facts without granting approvals."""
import argparse
from collections import Counter
from graphlib import TopologicalSorter
import json
import os
from pathlib import Path
import subprocess
import sys

import myravant_assist as a
import myravant_batch as batch
import myravant_index as index
import myravant_journal as journal
import myravant_queue as queue


def coordination(tasks, **facts):
    decisions = queue.resolve(definitions=tasks, **facts)
    active = [task for task,status,_ in decisions.values() if status==task.kind]
    return dict(status={k:v[1] for k,v in decisions.items()},
                conflicts=sorted([x.key,y.key] for x in active for y in active
                                 if x.key<y.key and x.conflicts(y)),
                eligible=[t.key for t in queue.ready(active, definitions=tasks, **facts)],
                automatic_dispatch=False)


def scope(repo, base, allowed):
    revision, changed = a.changed_paths(repo,base)
    denied = sorted(set(changed)-set(allowed))
    return dict(base=revision, changed=changed, outside_scope=denied,
                scope_matches=not denied and not a.dev.context(repo)['dirty'],
                approval=False)


def progress(folder,tip,repo=a.ROOT):
    folder = a.outside(folder,repo)
    previous = a.read_json(folder/'state.json')
    if batch.fingerprint(previous)!=tip or previous['identity']!=batch.snapshot(repo):
        raise ValueError('Registration or snapshot changed')
    attempts = previous['attempts']
    done = batch.verify(folder,attempts,repo)
    mechanics = {}
    for key in ('water','material','time'):
        from myravant_probes import compile_probe
        _, manifest = compile_probe(key)
        mechanics[key] = dict(source=manifest['owner'], contract=manifest['spec']['contract'],
                              expected=manifest['spec']['transition'],
                              probe=manifest['output_sha256'], application_exercised=key in done,
                              restored_digest_checked=key in done,
                              installed_client=None, player_assessment=None, independent=None)
    return dict(mechanics=mechanics, executed=sorted(done), outstanding=sorted(set(batch.CHECKS)-done),
                next_checks=batch.eligible(done,2), attempts=len(attempts),
                failures=sum(not r['passed'] for r in attempts),
                retries=len(attempts)-len({r['key'] for r in attempts}),
                worker_seconds=sum(r['seconds'] for r in attempts),
                evidence=[(r['directory'],r['sha256']) for r in attempts],
                direct_work=None, accepted_units=None, certified=False)


def registered_checks(register, tracked):
    """Every mapped file is in scope. A row also needs an exact unparameterized anchor."""
    targets = set()
    anchors = {}
    for row in register['obligations']:
        key, tests = row['id'], row['tests']
        current = row['current']
        anchor = current['check']
        if (not tests or not isinstance(anchor, str) or anchor.count('::') != 1
                or anchor.split('::')[0] not in tests or not anchor.split('::')[1].isidentifier()
                or key in anchors or any(p not in tracked or not p.startswith('tests/test_')
                                         or not p.endswith('.py') for p in tests)):
            raise ValueError('Unmapped registration or check')
        targets.update(tests)
        anchors[key] = anchor
    if any(k.startswith('tests/test_mdial_') and k.endswith('.py') and k not in targets
           for k in tracked):
        raise ValueError('Unregistered MDIAL tests')
    return sorted(targets), anchors


def binding(repo, folder, register):
    a.dev.require_assertions()
    before = a.dev.context(repo)
    if before['dirty']:
        raise ValueError('Clean checkout required')
    targets, anchors = registered_checks(register, a.tracked(repo))
    spec = dict(criteria=[dict(kind='test', target=k) for k in targets])
    env = child_env()
    return dict(version=1, source=before, directory=str(folder),
                register=a.digest(a.artifact(repo/index.REGISTER)),
                targets=targets, anchors=anchors, selection=a.selection_inputs(spec, repo),
                environment=journal.environment(os.environ), child=journal.environment(env),
                runtime=journal.runtime(repo, env))


def prepare_tasks(register, requested, source, base, authority):
    """Derive only the named smoke tests and their prerequisites. Never authorize them."""
    if (not isinstance(authority, str) or not authority.strip() or not requested
            or len(set(requested)) != len(requested) or source['dirty']):
        raise ValueError('Identify distinct tasks, a clean revision and an authority reference')
    rows = {r['id']: r for r in register['obligations']}
    wanted, pending = set(), set(requested)
    while pending:
        key = min(pending)
        pending.remove(key)
        if key not in rows:
            raise ValueError('Unknown obligation')
        wanted.add(key)
        pending.update(set(rows[key]['depends']) - wanted)
    graph = {k: rows[k]['depends'] for k in sorted(wanted)}
    nodes, jobs = set(), []
    for key in TopologicalSorter(graph).static_order():
        target = rows[key]['current']['check']
        if target in nodes:
            raise ValueError('Ambiguous duplicate check')
        nodes.add(target)
        # This counts immediate consumers. Zero measured_ms means no timing
        # preference. A timing estimate cannot be used as an observed cost.
        impact = sum(key in needs for needs in graph.values())
        jobs.append(dict(key='row-'+key.lower(), target=target, nodes=[target],
                         needs=sorted('row-'+p.lower() for p in graph[key]), external_inputs={},
                         exclusive=[], impact=impact, measured_ms=0))
    return dict(version=1, head=source['head'], base=base, authority=authority, tasks=jobs)


def draft(base, destination, requested, authority, *, repo=a.ROOT):
    source = a.dev.context(repo)
    baseline, _ = a.changed_paths(repo, base)
    a.dev.git(repo, 'merge-base', '--is-ancestor', baseline, source['head'])
    index.register(repo)
    register = a.read_json(repo/index.REGISTER)
    registered_checks(register, a.tracked(repo))
    plan = prepare_tasks(register, requested, source, baseline, authority)
    if source != a.dev.context(repo):
        raise ValueError('Changed inputs')
    a.write_report(destination, plan, repo)
    return dict(source=source['head'], requested=sorted(requested), count=len(plan['tasks']),
                digest=a.digest(a.artifact(Path(destination))), executed=False, approved=False,
                scope='One anchor per row. Review exact nodes, shared resources and inputs before scheduling.')



def child_env():
    env = dict(os.environ, PYTHONUTF8='1', PYTEST_ADDOPTS='', PYTEST_DISABLE_PLUGIN_AUTOLOAD='1')
    env.pop('PYTEST_PLUGINS', None)
    return env


def collected(trace, identity):
    raw = trace['collected']
    config = trace['config']
    bound = identity['selection']
    if (not isinstance(raw, list) or not all(isinstance(k, str) and '::' in k for k in raw)
            or len(set(raw)) != len(raw)
            or set(k.split('::')[0] for k in raw) != set(identity['targets'])
            or set(identity['anchors'].values()) - set(raw)
            or (config is not None and config not in bound['sources'])):
        raise ValueError('Incomplete or duplicate registered inventory')
    expected = dict(collected=raw, selected=raw, final=raw, count=len(raw), reports=[],
                    deselected=[], collection_errors=[], started=[], finished=[], failures=0, exit=0,
                    targets=identity['targets'], root=bound['root'], version=1, pytest=bound['pytest'],
                    config=config)
    if a.encoded(trace) != a.encoded(expected):
        raise ValueError('Incomplete or filtered collection')
    return raw


def invoke(repo, folder, identity, stage, *, timeout=None, pass_fds=()):
    a.dev.require_assertions()
    collecting = stage == 'collect'
    flags = ['--collect-only'] if collecting else ['--junitxml=' + str(folder/'run.xml')]
    argv = [sys.executable, '-B', '--check-hash-based-pycs', 'always',
            '-X', 'pycache_prefix=' + str(folder/(stage+'.cache')),
            str(a.OBSERVER), str(folder/(stage+'.selection.json')), '-q', '-o', 'addopts=',
            '--rootdir=.', '--confcutdir=.', '-o', 'cache_dir=' + str(folder/(stage+'.pytest')),
            *flags, '--', *identity['targets']]
    with (folder/(stage+'.log')).open('xb') as stream:
        subprocess.run(argv, cwd=repo, env=child_env(), stdout=stream, stderr=subprocess.STDOUT,
                       pass_fds=pass_fds, check=True, timeout=timeout or (180 if collecting else 900))


def evidence(folder, register, *, collect_at=None, run_at=None, expected=None, repo=a.ROOT):
    """Two explicit phases. An independently retained pin is required at every return."""
    if (Path(folder).is_symlink() or (collect_at is not None and run_at is not None)
            or ((collect_at is not None) != (expected is None))):
        raise ValueError('Choose one phase and retain an independent pin')
    folder = a.outside(folder, repo)
    identity = binding(repo, folder, register)

    def stable():
        if a.encoded(identity) != a.encoded(binding(repo, folder, register)):
            raise ValueError('Source or environment changed during check')

    def artifact(name):
        return a.artifact(folder/name)

    def check(stage, result, publishing):
        path = folder/(stage+'.json')
        if publishing:
            stable()
            if journal.present(path):
                raise ValueError('Retain prior attempt')
            journal.publish(path, result)
        data = artifact(path.name)
        if data != journal.encode(result):
            raise ValueError('Changed inputs or evidence')
        return a.digest(data)

    if collect_at is not None:
        if collect_at != identity['source']['head']:
            raise ValueError('Changed collection revision')
        folder.mkdir(parents=True, mode=0o700)
        invoke(repo, folder, identity, 'collect')
    trace = artifact('collect.selection.json')
    nodes = collected(a.dev.strict_json(trace), identity)
    pin = check('collect', dict(identity=identity, trace=a.digest(trace),
                                log=a.digest(artifact('collect.log'))), collect_at is not None)
    if collect_at is not None:
        return dict(phase='collected', pin=pin, count=len(nodes), verified=False)
    if run_at is not None:
        if (run_at != identity['source']['head'] or pin != expected
                or any(p.name.startswith('run.') for p in folder.iterdir())):
            raise ValueError('Check the reviewed inventory, revision and prior attempts')
        stable()
        invoke(repo, folder, identity, 'run')
    item = dict(id='run', target=identity['targets'][0], expected_nodes=nodes)
    outcome = a.test_outcome(item, folder, identity['selection'], True, targets=identity['targets'])
    pin = check('run', dict(collection=pin, outcome=outcome, log=a.digest(artifact('run.log'))),
                run_at is not None)
    if run_at is None and expected != pin:
        raise ValueError('Changed check pin')
    stable()
    return dict(phase='verified', pin=pin, count=len(nodes), verified=True,
                by_file=dict(Counter(n.split('::')[0] for n in nodes)), independent=False,
                acceptance=False, scope='Registered pytest files only')



def report(base, *, folder=None, tip=None, proof=None, expected=None, collect_at=None,
           run_at=None, repo=a.ROOT):
    before = a.dev.context(repo)
    if before['dirty']:
        raise ValueError('Report from a clean revision')
    status = index.register(repo)
    register = a.read_json(repo/index.REGISTER)
    if proof is None and any(x is not None for x in (expected, collect_at, run_at)):
        raise ValueError('Specify a private proof directory')
    registered_checks(register, a.tracked(repo))
    paths = {p for row in register['obligations'] for p in row['implementation'] + row['tests']}
    baseline, changes = a.changed_paths(repo,base)
    # Delta against the integrated qualification, even when a narrower PR base is used.
    _, delta = a.changed_paths(repo,register['integration'])
    evidence_record = (evidence(proof, register, collect_at=collect_at, run_at=run_at,
                                expected=expected, repo=repo) if proof is not None else None)
    if evidence_record is not None and not evidence_record['verified']:
        return evidence_record
    verified = evidence_record is not None
    affected = set()
    lookup = {row['id']:row for row in register['obligations']}
    for k in status['order']:
        row = lookup[k]
        record = status['obligations'][k]
        direct = sorted(set(row['implementation']+row['tests']).intersection(delta))
        inherited = sorted(set(row['depends']) & affected)
        if direct or inherited or record['missing']:
            affected.add(k)
        record.update(changed=direct, stale_dependencies=inherited, revision=before['head'],
                      evidence='recheck' if k in affected else 'historical only',
                      contradiction=bool(record['missing'] and 'IMPLEMENTED' in record['scope']))
        current = row['current']
        if current['engineering'] not in ('IMPLEMENTED', 'BOUNDED PILOT', 'UNIMPLEMENTED'):
            raise ValueError('Engineering declarations cannot issue approvals')
        record.update(original=row['original'], requirement_lines=row['requirement_lines'],
                      implementation=row['implementation'], tests=row['tests'],
                      authority=row['acceptance_authority'], rollback=row['rollback'],
                      current=current, verification=None, integrated=None, operationally_adopted=None,
                      independently_validated=None, accepted=None, existing_equivalent=None,
                      rejected_alternative=None, externally_blocked=current['additional_external'],
                      contradiction=bool(record['missing']))
        if verified and not record['missing']:
            record.update(verification='VERIFIED', evidence='registered tests only',
                          checks=sum(evidence_record['by_file'][p] for p in row['tests']),
                          proof=evidence_record['pin'])
    result = dict(head=before['head'],base=baseline,changes=changes,register=status,
                  unmapped=sorted(set(changes)-paths), accepted=False,
                  counts={label:sum(label in r['scope'] for r in status['obligations'].values())
                          for label in ('IMPLEMENTED','BOUNDED PILOT','EXTERNALLY BLOCKED')})
    result.update(proof=evidence_record,
                  provenance={k:v for k,v in register.items() if k!='obligations'},
                  tree=a.dev.git(repo,'rev-parse','HEAD^{tree}').decode().strip(),
                  current_counts=dict(Counter(r['current']['engineering'] for r in
                                              status['obligations'].values())),
                  rows_with_executed_tests=sum(r['verification']=='VERIFIED' for r in
                                               status['obligations'].values()))
    if folder is not None:
        result['local_checks'] = progress(folder,tip,repo)
    if before != a.dev.context(repo):
        raise ValueError('Source changed during report')
    return result


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--base',required=True)
    parser.add_argument('--folder',type=Path)
    parser.add_argument('--tip')
    parser.add_argument('--proof',type=Path)
    parser.add_argument('--expected')
    action = parser.add_mutually_exclusive_group()
    action.add_argument('--collect-at')
    action.add_argument('--run-at')
    action.add_argument('--draft-plan', type=Path)
    parser.add_argument('--for-id', action='append')
    parser.add_argument('--authority')
    args = vars(parser.parse_args())
    destination = args.pop('draft_plan')
    requested = args.pop('for_id')
    authority = args.pop('authority')
    if destination is not None:
        if any(args[k] is not None for k in ('proof', 'expected', 'folder', 'tip')):
            parser.error('Draft a schedule separately from an evidence review')
        response = draft(args['base'], destination, requested, authority)
    else:
        if requested is not None or authority is not None:
            parser.error('Specify --draft-plan')
        response = report(**args)
    print(json.dumps(response, sort_keys=True))
