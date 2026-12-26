"""Inspect installed intent evidence without replaying commands from reports."""
import argparse
from itertools import groupby
import json
import os
from pathlib import Path

import myravant_assist as a
import myravant_journal as journal
import report_myravant_player_intentions as assessment


def require(ok, reason):
    if not ok:
        raise ValueError(reason)


def verify_trace(run, case, commands, head):
    rows = run['trace']
    require(rows and rows[0]['record_type'] == 'session_start'
            and rows[0]['repository_sha'] == head and rows[-1]['record_type'] == 'session_end'
            and rows[-1]['evidence_complete'] is True, 'Wrong revision or incomplete trace')
    actions = [r for r in rows if r['record_type'] == 'interaction']
    require(actions and run['inputs'] == [*case.setup, *commands, 'exit'], 'Wrong input plan')
    selected = actions[len(case.setup):]
    require(selected and selected == run['attempts'], 'Wrong selected interactions')
    setup = tuple(r['raw_player_input'].strip() for r in actions[:len(case.setup)])
    # One public request can produce several receipts, e.g. returning via two places.
    actual = tuple(k for k, _ in groupby(r['raw_player_input'].strip() for r in selected))
    require(setup == case.setup and actual == commands, 'Input or setup drift')
    for left, right in zip(actions, actions[1:]):
        require(left['post_state_digest'] == right['pre_state_digest'], 'Broken state chain')
    require(actions[-1]['post_state_digest'] == rows[-1]['final_state_digest'] == run['final_world'],
            'Wrong final state')
    return selected


def diagnose(record, case, head):
    require(record['id'] == case.id and record['cohort'] == case.cohort
            and record['expected'] == case.expected
            and record['required_clarification'] is case.cue.startswith('Which'),
            'Changed case contract')
    candidate, control = record['candidate'], record['control']
    actions = verify_trace(candidate['run'], case, case.input, head)
    require((control is not None) == bool(case.control), 'Missing or unexpected control')
    reference = []
    if control is not None:
        reference = verify_trace(control, case, case.control, head)
        require(actions[0]['pre_state_digest'] == reference[0]['pre_state_digest'],
                'Unmatched control start')
    score = assessment.score(case, candidate['run'], control)
    require(a.encoded(score) == a.encoded(candidate['score']), 'Score drift')
    if score['correct'] and not any(value for k, value in score.items() if k != 'correct'):
        return None
    return dict(id=case.id, expected=case.expected, commands=list(case.input), score=score,
                candidate_failures=[r['failure_class'] for r in actions],
                changed=any(r['authoritative_changed'] for r in actions),
                control=list(case.control), control_commits=sum(r['authoritative_changed'] for r in reference),
                trace_sha256=a.digest(a.encoded(candidate['run']['trace'])))


def audit(report, pin, checkout, repo=a.ROOT):
    checkout = Path(checkout).resolve()
    source = a.dev.context(checkout)
    current = a.dev.context(repo)
    require(not source['dirty'] and not current['dirty'], 'Clean checkouts required')
    # Always execute the local reviewed scorer, never code or argv from the report.
    name = 'scripts/report_myravant_player_intentions.py'
    require(a.source(checkout, name).read_bytes() == a.source(repo, name).read_bytes(),
            'Reconcile scorer versions first')
    journal.runtime(Path(repo), os.environ)
    require(a.dev.git(checkout, 'rev-parse', 'HEAD:src') == a.dev.git(repo, 'rev-parse', 'HEAD:src'),
            'Reconcile runtime versions first')
    raw = a.outside(report, checkout).read_bytes()
    require(a.digest(raw) == pin, 'Evidence digest mismatch')
    data = json.loads(raw)
    require(data['repository_sha'] == source['head'] and data['engineering_authored'] is True
            and data['independent_or_human_acceptance'] is False
            and data['provider_calls'] == 0, 'Unexpected assessment provenance')
    cases = list(assessment.control_cases(assessment.CASES))
    records = data['cases']
    require([r['id'] for r in records] == [c.id for c in cases], 'Changed case inventory')
    findings = []
    for record, case in zip(records, cases, strict=True):
        result = diagnose(record, case, source['head'])
        if result:
            findings.append(result)
    summary = assessment.summarize(records, 'candidate')
    require(a.encoded(summary) == a.encoded(data['summary']['candidate']), 'Summary drift')
    require(source == a.dev.context(checkout) and current == a.dev.context(repo), 'Source drift')
    return dict(head=source['head'], reviewer=current['head'], report_sha256=pin,
                summary=summary, findings=findings, certified=False,
                limits=['Same engineering rubric. No independent correctness or human assessment.',
                        'No attribution of root cause. Control commands are evidence only.'])


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('report')
    parser.add_argument('--expected', required=True)
    parser.add_argument('--checkout', required=True)
    parser.add_argument('--output', required=True)
    args = parser.parse_args()
    result = audit(args.report, args.expected, args.checkout)
    a.write_report(a.outside(args.output, args.checkout), result, a.ROOT)
    raise SystemExit(1 if result['findings'] else 0)
