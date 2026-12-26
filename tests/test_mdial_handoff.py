import json
from pathlib import Path
import shutil
import sys

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
import myravant_handoff as handoff


@pytest.fixture
def evidence(tmp_path, monkeypatch):
    root = tmp_path / 'full'
    folder = root / 'actor-campaigns'
    folder.mkdir(parents=True)
    head = 'a' * 40
    for kind in handoff.CAMPAIGNS:
        run = dict(kind=kind, stages=[1, 2], final_digest='same', objectives=dict.fromkeys(handoff.REQUIRED[kind], True))
        doc = dict(repository_sha=head, implementation_authored=True,
                   not_blind_or_human_acceptance=True, profile=kind, repeats=[run, run],
                   repeat_count=2)
        (folder / (kind + '.json')).write_text(json.dumps(doc))
    cases = []
    for variant in handoff.VARIANTS:
        run = dict(variant=variant, commands=['check'], final_digest='ok', predicates=dict.fromkeys(handoff.REQUIRED[variant['goal']], True))
        cases.append(dict(repeats=[run, run]))
    doc = dict(repository_sha=head, schema='myravant.actor-separate-assessment.v1',
               limits=['partial'], execution=cases, all_executed_predicates_passed=True)
    (root / 'actor-assessor.json').write_text(json.dumps(doc))
    monkeypatch.setattr(handoff.dev, 'context', lambda repo: dict(head=head, dirty=False))
    report = dict(head=head, original_environment={}, summary='pass', commands=35,
                  bound_by_runner_only=['one'])
    monkeypatch.setattr(handoff.archive, 'verify_full', lambda *args: report)
    monkeypatch.setattr(handoff.archive, 'verify_retained', lambda *args: report.copy())
    return root, tmp_path / 'retained', 'b'*64, 'c'*64, tmp_path / 'repo'


def test_handoff_relocated_and_changed(evidence):
    result = handoff.compare(*evidence)
    assert not any(result[k] for k in ('certified', 'accepted', 'rerun', 'pin_compared'))
    assert len(result['manifest']['actors']) == 4 and result['limits'] == ['partial']
    moved = shutil.copytree(evidence[0], evidence[0].with_name('copy'))
    args = (moved, *evidence[1:], result['digest'])
    assert handoff.compare(*args)['pin_compared']
    file = moved / 'actor-assessor.json'
    file.write_bytes(file.read_bytes() + b' ')
    with pytest.raises(ValueError, match='digest drift'):
        handoff.compare(*args)


@pytest.mark.parametrize('change', ['missing', 'wrong_head', 'empty', 'false', 'different',
                                    'variant', 'limits', 'campaign', 'count', 'mixed'])
def test_handoff_rejects_invalid(evidence, change, monkeypatch):
    path = evidence[0] / 'actor-assessor.json'
    if change in ('campaign', 'count'):
        path = evidence[0] / 'actor-campaigns' / 'stale-evidence.json'
    doc = json.loads(path.read_text())
    if change == 'missing':
        path.unlink()
    else:
        if change == 'wrong_head':
            doc['repository_sha'] = 'b'*40
        elif change == 'limits':
            doc['limits'] = []
        elif change == 'campaign':
            doc['repeats'][0]['objectives'] = {'ok': 1}
        elif change == 'count':
            doc['repeats'].pop()
        elif change == 'mixed':
            monkeypatch.setattr(handoff.archive, 'verify_retained', lambda *a: dict(head='c'*40))
        else:
            run = doc['execution'][0]['repeats'][0]
            if change == 'different':
                run['final_digest'] = 'other'
            elif change == 'variant':
                run['variant']['actors'] = False
            else:
                run['predicates'] = {} if change == 'empty' else {'p': False}
        path.write_text(json.dumps(doc))
    with pytest.raises(ValueError):
        handoff.compare(*evidence)


@pytest.mark.parametrize('group,removed', [('absent-cleanup', 'real_board_clear'),
                                           ('cooperative-assembly', 'actual_join'),
                                           ('stale-evidence', 'historical_report_not_refreshed'),
                                           ('AA01', 'one_clock_per_interval')])
def test_first_capture_rejects_symmetric_omissions(evidence, group, removed):
    root = evidence[0]
    path = (root/'actor-assessor.json' if group == 'AA01'
            else root/'actor-campaigns'/(group+'.json'))
    doc = json.loads(path.read_bytes())
    record = doc['execution'][0] if group == 'AA01' else doc
    for run in record['repeats']:
        del run['predicates' if group == 'AA01' else 'objectives'][removed]
    path.write_text(json.dumps(doc))
    with pytest.raises(ValueError):
        handoff.compare(*evidence)


def test_duplicate_fields_rejected_before_capture(evidence):
    path = evidence[0]/'actor-assessor.json'
    path.write_text('{"schema":"stale",' + path.read_text()[1:])
    with pytest.raises(ValueError, match='duplicate'):
        handoff.compare(*evidence)
