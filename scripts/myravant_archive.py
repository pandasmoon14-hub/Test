"""Read a relocated full-suite witness. Never execute paths from the archive."""
import argparse
import json
from pathlib import Path, PurePosixPath, PureWindowsPath
import re

import myravant_assist as assist
import myravant_dev as dev
from myravant_witness import checked


def verify_full(folder, expected, repo=dev.ROOT):
    """Compare to a previously trusted full witness, not today's interpreter."""
    if not isinstance(expected, str) or not re.fullmatch('[0-9a-f]{64}', expected):
        raise ValueError('Supply an independently retained witness digest')
    root = assist.outside(folder, repo)
    current = dev.context(repo)
    hashes = {}
    data = json.loads(checked(root, 'verification.json', hashes))
    source = data['source']
    if (data['kind'] != 'local_verification' or data['report_version'] != 1
            or data['profile'] != 'full' or data['planned_steps'] != 1
            or len(data['steps']) != 1 or data['source_unchanged'] is not True
            or source != data['source_after'] or source['dirty'] is not False
            or current['dirty'] is not False or data['all_commands_passed'] is not True
            or any(source[k] != current[k] for k in
                   ('head', 'tracked_diff_sha256', 'guidance_sha256'))):
        raise ValueError('Wrong checkout, incomplete or failed verification')
    step = data['steps'][0]
    name = '00-pytest.log'
    recorded = step['log']
    argv = [source['environment']['executable'], *dev.pytest_command()[1:]]
    if (step['argv'] != argv or step['launch_error'] is not None
            or type(step['exit_code']) is not int or step['exit_code'] != 0
            or not any(p.is_absolute() and p.name == name
                       for p in (PurePosixPath(recorded), PureWindowsPath(recorded)))):
        raise ValueError('Unexpected original command')
    log = checked(root, name, hashes)
    witness = dict(version=1, head=source['head'], profile='full', commands=1,
                   hashes=hashes, bound_by_runner_only=[], certified=False)
    if assist.digest(assist.encoded(witness)) != expected:
        raise ValueError('Witness drift')
    if current != dev.context(repo):
        raise ValueError('Checkout changed')
    return dict(kind='archived_full_comparison', head=source['head'],
                expected=expected, original_environment=source['environment'],
                summary=log.decode('utf-8', errors='replace').strip().splitlines()[-1],
                verified_files=sorted(hashes), rerun=False, certified=False)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('directory', type=Path)
    parser.add_argument('--checkout', type=Path, required=True)
    parser.add_argument('--expected', required=True)
    args = parser.parse_args()
    print(json.dumps(verify_full(args.directory, args.expected, args.checkout), indent=2))
