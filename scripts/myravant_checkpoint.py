"""Local, manually invoked review evidence. No dispatch or automatic attestation."""
from dataclasses import asdict
from pathlib import Path
import json

import myravant_assist as assist
import myravant_queue as queue


def checkpoint(task, spec, report, output, *, repo=assist.ROOT, **facts):
    """Write a new proposal beside its evidence. Return fingerprint for external review."""
    report = Path(report)
    target = Path(output)
    if target.parent.resolve() != report.parent.resolve() or report.name != 'acceptance.json':
        raise ValueError('Keep proposal beside the original acceptance report')
    candidate = queue.from_report(task, spec, report, repo=repo, **facts)
    assist.write_report(target, dict(version=1, record=asdict(candidate)), repo)
    return candidate.fingerprint()


def recover(definitions, approved, reviewed, entries, *, repo=assist.ROOT, resources=True):
    """Revalidate from original bytes and independently retained attestations in DAG order."""
    reviewed = frozenset(reviewed)
    if any(not isinstance(x, str) or len(x) != 64 for x in reviewed):
        raise ValueError("Malformed attestation")
    initial = assist.dev.context(repo)
    if initial['dirty']:
        raise ValueError('A clean pinned checkout is required')
    facts = dict(current=initial['head'], definitions=tuple(definitions),
                 approved=frozenset(approved), verified=frozenset(),
                 accepted=(), resources=True)
    items = {}
    for key, spec, pointer in entries:
        if key in items:
            raise ValueError('Conflicting proposals')
        items[key] = (spec, Path(pointer))
    contexts = queue.resolve(**facts)
    if items.keys() - contexts.keys():
        raise ValueError('Missing task definition')
    rejected = {}
    for key, (task, _, _) in contexts.items():
        if key not in items:
            continue
        spec, path = items[key]
        try:
            if path.is_symlink() or not path.is_file():
                raise ValueError('Missing or aliased proposal')
            assist.outside(path, repo)
            record = queue.from_report(task, spec, path.parent / 'acceptance.json',
                                       repo=repo, **facts)
            if assist.encoded(json.loads(path.read_bytes())) != assist.encoded(
                    dict(version=1, record=asdict(record))):
                raise ValueError('Proposal changed')
            fingerprint = record.fingerprint()
            if fingerprint not in reviewed:
                raise ValueError('No current independent attestation')
        except (OSError, KeyError, TypeError, ValueError, RuntimeError) as error:
            rejected[key] = type(error).__name__ + ': ' + str(error)[:160]
            continue
        facts['accepted'] += (record,)
        facts['verified'] = facts['verified'] | {fingerprint}
    if initial != assist.dev.context(repo):
        raise ValueError('Source drift during recovery')
    facts['resources'] = resources
    return facts, rejected
