"""Verify a full or retained run against the current clean checkout and pinned witness."""
import argparse
import hashlib
from pathlib import Path
import re
import sys

import myravant_assist as assist
import myravant_dev as dev


def checked(folder, name, hashes):
    path = folder / name
    if path.is_symlink() or not path.is_file() or path.parent != folder:
        raise ValueError('Invalid or missing artifact ' + name)
    raw = path.read_bytes()
    hashes[name] = hashlib.sha256(raw).hexdigest()
    return raw


def check_journal(folder, report, hashes):
    if 'journal_tip' in report or 'journal_sha256' in report:
        from myravant_journal import failed_files
        raw = checked(folder, 'journal.json', hashes)
        if report.get('journal_sha256') != hashes['journal.json']:
            raise ValueError('Changed execution journal')
        hashes.update(failed_files(folder, dev.strict_json(raw)['state']))


def witness(directory, repo=dev.ROOT):
    dev.require_assertions()
    folder = assist.outside(directory, repo)
    hashes = {}
    source = dev.context(repo)
    report = dev.strict_json(checked(folder, 'verification.json', hashes))
    if (source['dirty'] or report['source'] != source or report['source_after'] != source
            or report['source_unchanged'] is not True or report['all_commands_passed'] is not True
            or report['kind'] != 'local_verification' or report['report_version'] != 1):
        raise ValueError('Stale or failed verification')
    check_journal(folder, report, hashes)
    mode = report['profile']
    if mode == 'retained':
        jobs = [(Path(script).stem, [sys.executable, script, '--output', str(folder/name)], name)
                for script, name in dev.retained_commands(repo)]
    elif mode == 'full':
        jobs = [('pytest', dev.pytest_command(), None)]
    else:
        raise ValueError('Unsupported verification profile')
    if len(jobs) != report['planned_steps'] or len(report['steps']) != len(jobs):
        raise ValueError('Incomplete run')
    indirect = []
    for i, (step, (label, argv, name)) in enumerate(zip(report['steps'], jobs, strict=True)):
        log = f'{i:02d}-{label}.log'
        if (step['argv'] != argv or step['log'] != str(folder/log) or step['launch_error'] is not None
                or type(step['exit_code']) is not int or step['exit_code'] != 0):
            raise ValueError('Unexpected command or result')
        raw = checked(folder, log, hashes)
        if name is None:
            if not re.search(rb'\b[1-9][0-9]* passed\b', raw):
                raise ValueError('Missing pytest summary')
            continue
        result = dev.strict_json(checked(folder, name, hashes))
        if step['output_present'] is not True or not isinstance(result, dict) or not result:
            raise ValueError('Missing report')
        revisions = [result[key] for key in ('source_sha', 'repository_sha') if key in result]
        if re.fullmatch('[a-f0-9]{40}', str(result.get('source'))):
            revisions.append(result['source'])
        if any(r != source['head'] for r in revisions):
            raise ValueError('Report revision mismatch')
        if not revisions:
            indirect.append(name)
    if source != dev.context(repo):
        raise ValueError('Source changed')
    return dict(version=1, head=source['head'], profile=mode, commands=len(jobs),
                hashes=hashes, bound_by_runner_only=indirect, certified=False)


def compare(directory, trusted_digest, repo=dev.ROOT):
    current = witness(directory, repo)
    if assist.digest(assist.encoded(current)) != trusted_digest:
        raise ValueError('Evidence drift')
    return current


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('directory')
    parser.add_argument('--expected')
    parser.add_argument('--output', required=True)
    args = parser.parse_args()
    result = compare(args.directory, args.expected) if args.expected else witness(args.directory)
    assist.write_report(args.output, result, dev.ROOT)
    print(assist.digest(assist.encoded(result)))
