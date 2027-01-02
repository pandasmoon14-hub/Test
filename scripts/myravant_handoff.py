"""Compare pinned local profiles and bind the four actor reports for relocation."""
import argparse
import json
import re
from pathlib import Path

import myravant_archive as archive
import myravant_assist as assist
import myravant_dev as dev
from myravant_witness import checked

CAMPAIGNS = ('absent-cleanup', 'cooperative-assembly', 'stale-evidence')
VARIANTS = ([{'goal': 'AA01', 'actors': n} for n in (0, 1, 2)]
            + [{'goal': 'AA03', 'K': n} for n in (2, 3)]
            + [{'goal': 'AA04'}, {'goal': 'AA01/AA04', 'surface': 'installed launcher'}])


# Explicit v1 coverage from report_myravant_actors and assess_myravant_actors.
# Changes require review, including symmetric omissions before first capture.
REQUIRED = {'AA01': ('declared_due_actor_count',
          'one_clock_per_interval',
          'one_step_per_actor_interval',
          'restarts_preserve_full_digest',
          'water_and_residue_conserved'),
 'AA01/AA04': ('absent_work_reaches_actual_clean_goal',
               'hidden_pin_not_leaked',
               'local_later_report_sourced',
               'refused_attempt_ticks_nothing',
               'remote_report_refused',
               'restart_trace_digest_validated_each_stage'),
 'AA03': ('K_minus_one_K_K_plus_one',
          'acceptance_zero_time_and_no_reservation',
          'busy_refusal_unchanged',
          'pause_excludes_due_interval',
          'restart_exact_boundaries',
          'withdrawal_no_fake_contribution_or_material_return',
          'zero_time_status_excluded'),
 'AA04': ('actual_dirty_surface_unchanged',
          'communication_zero_time',
          'false_claim_is_source_qualified_report',
          'report_provenance_survives_restart'),
 'absent-cleanup': ('agreed_material_return',
                    'lawful_later_report',
                    'not_a_live_remote_view',
                    'real_board_clear',
                    'return_is_one_physical_interval',
                    'return_performer_attributed',
                    'tali_contributions_attributed'),
 'cooperative-assembly': ('actor_completed_remaining_steps',
                          'actual_join',
                          'contention_did_not_duplicate_board',
                          'player_support_preserved'),
 'stale-evidence': ('actual_board_carried_by_player',
                    'historical_report_not_refreshed',
                    'remote_inquiry_refused',
                    'source_attributed',
                    'truthful_stale_presentation')}


def unique_fields(pairs):
    result = dict(pairs)
    require(len(result) == len(pairs), 'duplicate JSON field')
    return result


def require(ok, label):
    if not ok:
        raise ValueError('Invalid handoff evidence: ' + label)


def state_digest(value):
    require(isinstance(value, str) and re.fullmatch('[a-f0-9]{64}', value), 'state digest')
    return value


def installed(stages, head):
    previous = None
    for stage in stages:
        rows = stage['records']
        require(isinstance(rows, list) and len(rows) >= 3, 'empty session')
        header, end = rows[0], rows[-1]
        require(header['record_type']=='session_start' and header['repository_sha']==head
                and header['restore_performed'] is (previous is not None)
                and end['record_type']=='session_end' and end['evidence_complete'] is True
                and header['session_id'] and all(r['session_id']==header['session_id'] for r in rows),
                'incomplete or mixed session')
        initial = state_digest(header['initial_state_digest'])
        require(previous is None or initial == previous, 'restart changed state')
        # The terminal records an automatic arrival observation AFTER its header.
        # Compare the restored state to the header, then chain recorded interactions.
        last = state_digest(rows[1]['pre_state_digest'])
        commands = []
        for row in rows[1:-1]:
            require(row['record_type']=='interaction' and row['pre_state_digest']==last,
                    'interaction discontinuity')
            last = state_digest(row['post_state_digest'])
            commands.append(row['raw_player_input'].strip())
        declared = stage['commands']
        require(isinstance(declared, list) and declared, 'missing commands')
        expanded = []
        for command in declared:
            # The v1 campaigns issue two-step waits, each with two trace records.
            expanded.extend([command] * (2 if command == 'wait 2 steps' else 1))
        require(commands == expanded + ['save'], 'command mismatch')
        require(last == end['final_state_digest'] == stage['restored_digest'], 'restore digest')
        previous = last
    return previous


def assessed(commands):
    last, tick = None, 0
    for step in commands:
        if 'restart_verified_digest' in step:
            require(last is not None and step == {'restart_verified_digest':last}, 'assessor restart')
            continue
        require(isinstance(step.get('method'),str) and step['method']
                and type(step.get('tick_before')) is int and step['tick_before']==tick
                and type(step.get('tick_after')) is int and step['tick_after'] in (tick,tick+1),
                'assessor continuity')
        tick, last = step['tick_after'], state_digest(step['digest'])
    require(any('restart_verified_digest' in step for step in commands), 'missing assessor restart')
    return last


def trace(run):
    stages = run.get('stages', run.get('commands'))
    if 'records' not in stages[0]:
        return stages
    return [(s['commands'], s['restored_digest'],
             [(r['pre_state_digest'], r['post_state_digest']) for r in s['records'][1:-1]])
            for s in stages]


def repeats(report, field, expected, head):
    runs = report['repeats']
    require(isinstance(runs, list) and len(runs) == 2, 'repeat count')
    for run in runs:
        values = run[field]
        profile = expected if field == 'objectives' else expected['goal']
        require(isinstance(values, dict) and tuple(sorted(values)) == REQUIRED[profile]
                and all(v is True for v in values.values()),
                field)
        require(isinstance(run['final_digest'], str) and run['final_digest'], 'digest')
        if field == 'objectives':
            require(run['kind'] == expected and isinstance(run['stages'], list)
                    and len(run['stages']) > 1, 'campaign')
            last = installed(run['stages'],head)
        else:
            require(assist.encoded(run['variant']) == assist.encoded(expected)
                    and isinstance(run['commands'], list) and run['commands'], 'variant')
            last = (installed(run['commands'],head) if 'surface' in expected
                    else assessed(run['commands']))
        require(last == run['final_digest'], 'final digest')
    require(runs[0]['final_digest'] == runs[1]['final_digest']
            and runs[0][field] == runs[1][field]
            and assist.encoded(trace(runs[0])) == assist.encoded(trace(runs[1])), 'repeat drift')


def actors(root, head):
    folder = root / 'actor-campaigns'
    require(not folder.is_symlink() and folder.is_dir(), 'campaign directory')
    hashes = {}
    for kind in CAMPAIGNS:
        name = kind + '.json'
        local = {}
        doc = json.loads(checked(folder, name, local), object_pairs_hook=unique_fields)
        hashes['actor-campaigns/' + name] = local[name]
        require(doc['repository_sha'] == head and doc['profile'] == kind
                and doc['implementation_authored'] is True
                and doc['not_blind_or_human_acceptance'] is True
                and type(doc['repeat_count']) is int and doc['repeat_count'] == 2, name)
        repeats(doc, 'objectives', kind, head)
    doc = json.loads(checked(root, 'actor-assessor.json', hashes), object_pairs_hook=unique_fields)
    require(doc['repository_sha'] == head and doc['schema'] == 'myravant.actor-separate-assessment.v1'
            and doc['all_executed_predicates_passed'] is True
            and isinstance(doc['limits'], list) and doc['limits']
            and len(doc['execution']) == len(VARIANTS), 'assessor')
    for case, variant in zip(doc['execution'], VARIANTS, strict=True):
        repeats(case, 'predicates', variant, head)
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
