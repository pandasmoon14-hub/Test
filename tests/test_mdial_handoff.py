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
    def stage(restore):
        return dict(commands=['wait'], restored_digest='d'*64, records=[
            dict(record_type='session_start', repository_sha=head, restore_performed=restore,
                 initial_state_digest='d'*64, session_id='fixture'),
            dict(record_type='interaction', raw_player_input='wait', pre_state_digest='b'*64,
                 post_state_digest='d'*64, session_id='fixture'),
            dict(record_type='interaction', raw_player_input='save', pre_state_digest='d'*64,
                 post_state_digest='d'*64, session_id='fixture'),
            dict(record_type='session_end', final_state_digest='d'*64, evidence_complete=True,
                 session_id='fixture')])
    for kind in handoff.CAMPAIGNS:
        run = dict(kind=kind, stages=[stage(False), stage(True)], final_digest='d'*64, objectives=dict.fromkeys(handoff.REQUIRED[kind], True))
        doc = dict(repository_sha=head, implementation_authored=True,
                   not_blind_or_human_acceptance=True, profile=kind, repeats=[run, run],
                   repeat_count=2)
        (folder / (kind + '.json')).write_text(json.dumps(doc))
    cases = []
    for variant in handoff.VARIANTS:
        run = dict(variant=variant, commands=([stage(False), stage(True)] if 'surface' in variant
                   else [dict(method='wait', tick_before=0, tick_after=1, digest='d'*64),
                         dict(restart_verified_digest='d'*64)]), final_digest='d'*64, predicates=dict.fromkeys(handoff.REQUIRED[variant['goal']], True))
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


@pytest.mark.parametrize('fault', ['nested_sha','completion','restored','final','restart','assessor','trace','missing_save'])
def test_first_capture_rejects_contradictory_trace(evidence, fault):
    path = evidence[0]/'actor-campaigns/absent-cleanup.json'
    if fault == 'assessor':
        path = evidence[0]/'actor-assessor.json'
    doc = json.loads(path.read_bytes())
    for run in (doc['execution'][0] if fault=='assessor' else doc)['repeats']:
        if fault in ('final','assessor'):
            run['final_digest'] = '0'*64
        else:
            stages = run['stages']
            if fault=='trace':
                doc['repeats'][0]['stages'][0]['records'][1]['pre_state_digest'] = '1'*64
            elif fault=='missing_save':
                stages[0]['records'].pop(-2)
            elif fault=='nested_sha':
                stages[0]['records'][0]['repository_sha'] = '0'*40
            elif fault=='completion':
                stages[0]['records'][-1]['evidence_complete'] = False
            elif fault=='restored':
                stages[0]['restored_digest'] = '0'*64
            elif fault=='restart':
                stages[1]['records'][0]['initial_state_digest'] = '0'*64
    path.write_text(json.dumps(doc))
    with pytest.raises(ValueError):
        handoff.compare(*evidence)
