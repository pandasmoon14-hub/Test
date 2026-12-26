"""Compare pinned local profiles and bind the four actor reports for relocation."""
import argparse
import json
from pathlib import Path

import myravant_archive as archive
import myravant_assist as assist
import myravant_dev as dev
from myravant_witness import checked

CAMPAIGNS = ('absent-cleanup', 'cooperative-assembly', 'stale-evidence')
VARIANTS = ([{'goal': 'AA01', 'actors': n} for n in (0, 1, 2)]
            + [{'goal': 'AA03', 'K': n} for n in (2, 3)]
            + [{'goal': 'AA04'}, {'goal': 'AA01/AA04', 'surface': 'installed launcher'}])


def require(ok, label):
    if not ok:
        raise ValueError('Invalid handoff evidence: ' + label)


def repeats(report, field, expected):
    runs = report['repeats']
    require(isinstance(runs, list) and len(runs) == 2, 'repeat count')
    for run in runs:
        values = run[field]
        require(isinstance(values, dict) and values and all(v is True for v in values.values()),
                field)
        require(isinstance(run['final_digest'], str) and run['final_digest'], 'digest')
        if field == 'objectives':
            require(run['kind'] == expected and isinstance(run['stages'], list)
                    and len(run['stages']) > 1, 'campaign')
        else:
            require(assist.encoded(run['variant']) == assist.encoded(expected)
                    and isinstance(run['commands'], list) and run['commands'], 'variant')
    require(runs[0]['final_digest'] == runs[1]['final_digest']
            and runs[0][field] == runs[1][field], 'repeat drift')


def actors(root, head):
    folder = root / 'actor-campaigns'
    require(not folder.is_symlink() and folder.is_dir(), 'campaign directory')
    hashes = {}
    for kind in CAMPAIGNS:
        name = kind + '.json'
        local = {}
        doc = json.loads(checked(folder, name, local))
        hashes['actor-campaigns/' + name] = local[name]
        require(doc['repository_sha'] == head and doc['profile'] == kind
                and doc['implementation_authored'] is True
                and doc['not_blind_or_human_acceptance'] is True
                and doc['repeat_count'] == 2, name)
        repeats(doc, 'objectives', kind)
    doc = json.loads(checked(root, 'actor-assessor.json', hashes))
    require(doc['repository_sha'] == head and doc['schema'] == 'myravant.actor-separate-assessment.v1'
            and doc['all_executed_predicates_passed'] is True
            and isinstance(doc['limits'], list) and doc['limits']
            and len(doc['execution']) == len(VARIANTS), 'assessor')
    for case, variant in zip(doc['execution'], VARIANTS, strict=True):
        repeats(case, 'predicates', variant)
    return hashes, doc['limits']


def compare(full, retained, full_pin, retained_pin, checkout, expected=None):
    before = dev.context(checkout)
    first = archive.verify_full(full, full_pin, checkout)
    second = archive.verify_retained(retained, retained_pin, checkout)
    head = before['head']
    require(first['head'] == second['head'] == head and not before['dirty'], 'source')
    hashes, limits = actors(assist.outside(full, checkout), head)
    require(before == dev.context(checkout), 'source drift')
    manifest = dict(version=1, head=head, full=full_pin, retained=retained_pin, actors=hashes)
    digest = assist.digest(assist.encoded(manifest))
    if expected is not None:
        require(digest == expected, 'handoff digest drift')
    return dict(manifest=manifest, digest=digest, pin_compared=expected is not None,
                summary=first['summary'], retained_commands=second['commands'],
                runner_bound_only=second['bound_by_runner_only'], limits=limits,
                same_environment=first['original_environment'] == second['original_environment'],
                certified=False, accepted=False, rerun=False)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    for flag in ('full', 'retained', 'checkout'):
        parser.add_argument('--' + flag, type=Path, required=True)
    parser.add_argument('--full-pin', required=True)
    parser.add_argument('--retained-pin', required=True)
    parser.add_argument('--expected')
    print(json.dumps(compare(**vars(parser.parse_args())), indent=2))
