"""Join local progress and reviewed task facts without granting approvals."""
import argparse
import json
from pathlib import Path

import myravant_assist as a
import myravant_batch as batch
import myravant_index as index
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


def report(base, *, folder=None, tip=None, repo=a.ROOT):
    before = a.dev.context(repo)
    if before['dirty']:
        raise ValueError('Report from a clean revision')
    status = index.register(repo)
    register = a.read_json(repo/index.REGISTER)
    paths = {p for row in register['obligations'] for p in row['implementation'] + row['tests']}
    baseline, changes = a.changed_paths(repo,base)
    # Delta against the integrated qualification, even when a narrower PR base is used.
    _, delta = a.changed_paths(repo,register['integration'])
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
    result = dict(head=before['head'],base=baseline,changes=changes,register=status,
                  unmapped=sorted(set(changes)-paths), accepted=False,
                  counts={label:sum(label in r['scope'] for r in status['obligations'].values())
                          for label in ('IMPLEMENTED','BOUNDED PILOT','EXTERNALLY BLOCKED')})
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
    args=parser.parse_args()
    print(json.dumps(report(args.base,folder=args.folder,tip=args.tip),sort_keys=True))
