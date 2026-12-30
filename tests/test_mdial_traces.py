"""Distinguish the client's automatic look from a second requested settlement."""
from copy import deepcopy
from pathlib import Path
import sys

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
import myravant_traces as t


def session():
    def record(tag, **kwargs):
        return dict(record_type=tag, session_id='session', authority_effect='none',
                    evidence_only=True, **kwargs)
    start = record('session_start', repository_sha='d'*40, restore_performed=True,
                   initial_state_digest='a'*64)
    result = dict(result_type='actor_participation', pre_state_digest='b'*64,
                  post_state_digest='c'*64, receipt_id='action')
    cmd = record('interaction', sequence=1, raw_player_input='ask', authoritative_changed=True,
                 player_visible_output='agreed', failure_class=None, **result)
    save = record('interaction', sequence=2, raw_player_input='save', authoritative_changed=False,
                  player_visible_output='saved', failure_class=None, result_type='checkpoint_written',
                  pre_state_digest='c'*64, post_state_digest='c'*64)
    end = record('session_end', evidence_complete=True, trace_write_failures=0,
                 meaningful_interactions=2, committed_transitions=0, unsupported_or_rejected=0,
                 human_interventions=0, checkpoints_written=1, final_state_digest='c'*64)
    look = dict(method='look', args=[], kwargs={}, result=dict(pre_state_digest='a'*64,
                post_state_digest='b'*64, result_type='look', receipt_id='arrival'))
    return [start, cmd, save, end], [look, dict(result=result)]


def test_link_history():
    records, entries = session()
    header, row = records[:2]
    assert t.link_history(header, row, [row], entries) == 'arrival'
    for items in (entries[1:], entries + entries, list(reversed(entries)),
                  [dict(entries[0], method='take'), entries[1]],
                  [dict(entries[0], args=['east']), entries[1]]):
        with pytest.raises(ValueError):
            t.link_history(header, row, [row], items)
    for key in entries[0]['result']:
        modified = deepcopy(entries)
        modified[0]['result'][key] = '' if key == 'receipt_id' else 'z'
        with pytest.raises(ValueError):
            t.link_history(header, row, [row], modified)
    for key in entries[1]['result']:
        with pytest.raises(ValueError):
            t.link_history(header, row, [{**row, key: None}], entries)


def test_trace_contradictions():
    records, _ = session()
    def check(rows):
        return t.validate_session(rows, ['ask'], head='d'*40, previous='a'*64,
                                  restored='c'*64, output='agreed\nsaved')
    assert check(records) == records[1:2]
    for index, changes in [(0, dict(restore_performed=False)), (0, dict(repository_sha='e'*40)),
                           (1, dict(authoritative_changed=False)), (1, dict(sequence=True)),
                           (1, dict(raw_player_input='go')), (1, dict(player_visible_output='unseen')),
                           (1, dict(evidence_only=False)), (1, dict(receipt_id=None)),
                           (2, dict(session_id='other')), (2, dict(result_type='refused')),
                           (-1, dict(human_interventions=1)), (-1, dict(committed_transitions=1)),
                           (-1, dict(trace_write_failures=1)), (-1, dict(checkpoints_written=True))]:
        rows = deepcopy(records)
        rows[index].update(changes)
        with pytest.raises(ValueError):
            check(rows)
    with pytest.raises(ValueError):
        t.validate_calls({'application': 1}, ['application', 'owner'])


def test_staged_helper_cannot_claim_checkout_identity(tmp_path, monkeypatch):
    assert 'myravant_traces.py' in t.tool_sources()
    path = tmp_path/'myravant_expect.py'
    path.write_bytes(Path(t.oracle.__file__).read_bytes())
    monkeypatch.setattr(t.oracle, '__file__', str(path))
    with pytest.raises(ValueError, match='outside'):
        t.tool_sources()


@pytest.mark.parametrize('output', [
    'disagreed\nnot saved', 'agreed\nnot saved', 'agreed\nsaved elsewhere',
    'saved', 'agreed', 'agreed\nsaved\nsaved', 'saved\nagreed',
    'agreed\nagreed\nsaved', 'agreed\nsaved\nnot saved',
])
def test_feedback_is_complete(output):
    records, _ = session()
    with pytest.raises(ValueError, match='feedback'):
        t.validate_session(records, ['ask'], head='d'*40, previous='a'*64,
                           restored='c'*64, output=output)


def test_installed_command_boundaries():
    records, _ = session()
    records[1]['player_visible_output'] = 'agreed\nsecond line\n'
    records[2]['player_visible_output'] = 'saved\n'
    def check(output):
        return t.validate_session(records, ['ask'], head='d'*40, previous='a'*64,
                                  restored='c'*64, output=output, installed_client=True)
    arrival = 'Myravant\n\nagreed\nsecond line\n'
    valid = arrival + '\n> agreed\nsecond line\n\n> saved\n\n> '
    assert check(valid) == records[1:2]
    for invalid in [valid.replace('> agreed', '> disagreed'), valid.replace('> saved', '> not saved'),
                    valid.replace('> agreed\nsecond line', '> '), valid.rstrip(),
                    valid.replace('second line\n\n> saved', '\n> second line\nsaved'),
                    valid + 'saved\n', valid.replace('> saved', '> saved\n\n> saved'),
                    'agreed\nsecond line\nsaved\n']:
        with pytest.raises(ValueError, match='feedback'):
            check(invalid)


def test_repeated_interval_feedback_belongs_to_one_prompt():
    tick = 'Time passes.\n'
    groups = [[tick] * 3, ['saved\n']]
    def check(body):
        t.check_terminal(groups, 'Myravant\n\nlook\n\n> ' + body + '\n> saved\n\n> ')
    check(tick * 3)
    for bad in (tick * 2, tick * 4, tick + '\n> ' + tick * 2, tick + 'Stopped.\n' + tick):
        with pytest.raises(ValueError, match='feedback'):
            check(bad)


def test_client_binding_detects_environment_change(tmp_path, monkeypatch):
    monkeypatch.setattr(t.journal, 'runtime', lambda repo, env: {'launcher': 'fixed'})
    first = t.client_runtime()
    monkeypatch.setenv('HOME', str(tmp_path))
    assert t.client_runtime() != first
