"""Read relocated verification witnesses. Never execute paths from the archive."""
import argparse
import json
from pathlib import Path, PurePosixPath, PureWindowsPath
import re

import myravant_assist as assist
import myravant_dev as dev
from myravant_witness import checked, check_journal


def _compare(folder, expected, repo, profile):
    """Compare to a previously trusted witness, not today's interpreter."""
    if not isinstance(expected, str) or not re.fullmatch('[0-9a-f]{64}', expected):
        raise ValueError('Supply an independently retained witness digest')
    root = assist.outside(folder, repo)
    current = dev.context(repo)
    hashes = {}
    data = dev.strict_json(checked(root, 'verification.json', hashes))
    check_journal(root, data, hashes)
    source = data['source']
    jobs = dev.retained_commands(repo) if profile == 'retained' else [(None, None)]
    if (data['kind'] != 'local_verification' or data['report_version'] != 1
            or data['profile'] != profile or not jobs or data['planned_steps'] != len(jobs)
            or len(data['steps']) != len(jobs) or data['source_unchanged'] is not True
            or source != data['source_after'] or source['dirty'] is not False
            or current['dirty'] is not False or data['all_commands_passed'] is not True
            or any(source[k] != current[k] for k in
                   ('head', 'tracked_diff_sha256', 'guidance_sha256'))):
        raise ValueError('Wrong checkout, incomplete or failed verification')
    interpreter = source['environment']['executable']
    indirect = []
    original_dir = None
    for i, ((script, output), step) in enumerate(zip(jobs, data['steps'], strict=True)):
        label = Path(script).stem if script else 'pytest'
        name = f'{i:02d}-{label}.log'
        recorded = step['log']
        path = PurePosixPath(recorded)
        if not path.is_absolute():
            path = PureWindowsPath(recorded)
        if original_dir is None:
            original_dir = path.parent
        argv = ([interpreter, script, '--output', str(original_dir/output)]
                if script else [interpreter, *dev.pytest_command()[1:]])
        if (step['argv'] != argv or step['launch_error'] is not None
                or type(step['exit_code']) is not int or step['exit_code'] != 0
                or not path.is_absolute() or path.parent != original_dir or path.name != name):
            raise ValueError('Unexpected original command')
        log = checked(root, name, hashes)
        if output is not None:
            result = dev.strict_json(checked(root, output, hashes))
            if step['output_present'] is not True or not isinstance(result, dict) or not result:
                raise ValueError('Missing report')
            revisions = [result[k] for k in ('source_sha', 'repository_sha') if k in result]
            if re.fullmatch('[a-f0-9]{40}', str(result.get('source'))):
                revisions.append(result['source'])
            if any(rev != source['head'] for rev in revisions):
                raise ValueError('Report revision mismatch')
            if not revisions:
                indirect.append(output)
    witness = dict(version=1, head=source['head'], profile=profile, commands=len(jobs),
                   hashes=hashes, bound_by_runner_only=indirect, certified=False)
    if assist.digest(assist.encoded(witness)) != expected:
        raise ValueError('Witness drift')
    if current != dev.context(repo):
        raise ValueError('Checkout changed')
    return dict(kind=f'archived_{profile}_comparison', head=source['head'],
                expected=expected, original_environment=source['environment'],
                summary=(log.decode('utf-8', errors='replace').strip().splitlines()[-1]
                         if profile == 'full' else None),
                commands=len(jobs), bound_by_runner_only=indirect,
                verified_files=sorted(hashes), rerun=False, certified=False)


def verify_full(folder, expected, repo=dev.ROOT):
    return _compare(folder, expected, repo, 'full')


def verify_retained(folder, expected, repo=dev.ROOT):
    return _compare(folder, expected, repo, 'retained')


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('directory', type=Path)
    parser.add_argument('--checkout', type=Path, required=True)
    parser.add_argument('--expected', required=True)
    parser.add_argument('--profile', choices=('full', 'retained'), default='full')
    args = parser.parse_args()
    print(json.dumps(_compare(args.directory, args.expected, args.checkout, args.profile), indent=2))
