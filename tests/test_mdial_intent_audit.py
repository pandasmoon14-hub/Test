from pathlib import Path
import sys
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]/'scripts'))
import myravant_intent_audit as audit

HEAD = 'c'*40


def sample():
    case = audit.assessment.CASES[0]
    action = dict(record_type='interaction', raw_player_input=case.input[0],
                  failure_class='intent_unknown_question', result_type='player_intention',
                  pre_state_digest='a', post_state_digest='a', player_visible_output='Unknown',
                  authoritative_changed=False)
    run = dict(inputs=[*case.input, 'exit'], attempts=[action], final_world='a',
               trace=[dict(record_type='session_start', repository_sha=HEAD), action,
                      dict(record_type='session_end', evidence_complete=True, final_state_digest='a')])
    score = dict(correct=False, false_unsupported=True, unnecessary_clarifications=0,
                 wrong_action=False, dropped_constraint=False, hidden_disclosure=False,
                 fabricated_or_unreceipted_effect=False)
    record = dict(id='A01', cohort='A', expected='inquiry', required_clarification=False,
                  control=None, candidate=dict(run=run, score=score))
    return record, case


def test_reproduce_and_resolve_inquiry():
    record, case = sample()
    result = audit.diagnose(record, case, HEAD)
    assert not result['changed'] and result['candidate_failures'] == ['intent_unknown_question']
    record['candidate']['run']['attempts'][0].update(failure_class=None, player_visible_output='Known way')
    record['candidate']['score'].update(correct=True, false_unsupported=False)
    assert audit.diagnose(record, case, HEAD) is None


@pytest.mark.parametrize('error', ['score', 'source', 'control', 'final', 'selected', 'inputs', 'chain'])
def test_inconsistent_observations(error):
    record, case = sample()
    run = record['candidate']['run']
    if error == 'score':
        record['candidate']['score']['correct'] = True
    if error == 'source':
        run['trace'][0]['repository_sha'] = 'd'*40
    if error == 'control':
        record['control'] = {}
    if error == 'final':
        run['final_world'] = 'forged'
    if error == 'selected':
        run['attempts'] = []
    if error == 'inputs':
        run['inputs'] = ['exit']
    if error == 'chain':
        second = dict(run['attempts'][0], pre_state_digest='b')
        run['trace'].insert(-1, second)
        run['attempts'].append(second)
    with pytest.raises(ValueError):
        audit.diagnose(record, case, HEAD)
