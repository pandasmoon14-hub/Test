"""Cross-check application routes, actual owner calls, replay and installed feedback."""
import argparse
from collections import Counter
from contextlib import contextmanager
import inspect
import json
import math
import os
from pathlib import Path
import subprocess
import sys
import time

import myravant_assist as a
import myravant_contracts as c
import myravant_expect as oracle
import myravant_fixtures as fixtures
import myravant_journal as journal
from myravant_expect import require
from myravant_handoff import state_digest


@contextmanager
def observe(functions):
    """Count actual calls during a single-threaded probe, without replacing the owner."""
    require(sys.getprofile() is None, 'Existing profiler in use')
    codes = {inspect.unwrap(func).__code__: name for name, func in functions.items()}
    counts = Counter()
    def track(frame, event, arg):
        if event == 'call' and frame.f_code in codes:
            counts[codes[frame.f_code]] += 1
    try:
        sys.setprofile(track)
        yield counts
    finally:
        sys.setprofile(None)


def validate_calls(counts, required):
    require(all(counts.get(name, 0) > 0 for name in required), 'Missing execution edge')


def parity(key, root, raw, manifest):
    """Exercise a production parser and a generated call on separate campaign instances."""
    module = fixtures.load(raw, manifest)
    p = c.BY_KEY[key]
    cls = c.resolve(c.BINDING_CLASSES[p.locality], a.ROOT)
    dispatch = c.resolve('astra_runtime.' + p.router, a.ROOT)
    hooks = dict(application=getattr(cls, p.method), owner=c.resolve('astra_runtime.' + p.settlement, a.ROOT),
                 parser=dispatch, adapter=module.apply, writer=cls.save, restore=cls.restore)
    world = module.prepare(root/'generated')
    module.validate(world)
    if not world.checkpoint_path.exists():
        world.save()
    require(world.checkpoint_path.is_file(), 'Missing preparation')
    other = module.reload(world)
    other.checkpoint_path = root/'parsed.json'
    pre = world.authoritative_digest()
    before = oracle.read(world, key)
    require(other is not world and pre == other.authoritative_digest(), 'Different starting states')
    with observe(hooks) as generated:
        res = module.apply(world)
        results = list(res) if key == 'time' else [res]
    validate_calls(generated, ('application', 'adapter', 'owner', 'writer'))
    with observe(hooks) as parsed:
        dispatched = dispatch(other, p.command)
        require(dispatched and len(dispatched) == 2, 'Unreachable command')
        route, public = dispatched
    validate_calls(parsed, ('application', 'parser', 'owner', 'writer'))
    require(results and results[-1].message == public.message and public.message.strip(),
            'No equivalent player feedback')
    post = state_digest(world.authoritative_digest())
    require(world.journal == other.journal and other.authoritative_digest() == post != pre,
            'Different parser and adapter histories')
    with observe(hooks) as replay:
        restored = module.reload(world)
    validate_calls(replay, ('restore', 'owner'))
    require(restored is not world and restored.authoritative_digest() == post and
            restored.journal == world.journal, 'Missing restore or replay')
    after = oracle.read(restored, key)
    check = oracle.expected(key, before, after)
    require(len(results) == check['commits'], 'Missing interval observation')
    receipts = []
    prior = pre
    for result, entry in zip(results, world.journal[before['history']:], strict=True):
        require(result.authoritative_changed and result.receipt_id and not result.failure_class
                and entry['method'] == p.journal_method and result.checkpoint_digest
                and result.receipt_id == entry['result']['receipt_id']
                and result.pre_state_digest == prior and result.post_state_digest != prior,
                'Unlinked or unpersisted transition')
        prior = result.post_state_digest
        receipts.append(result.receipt_id)
    require(prior == post and len(set(receipts)) == len(receipts), 'Duplicate or incomplete receipt')
    return dict(before=before, after=after, expected=check, pre=pre, post=post, route=route,
                observed_calls=dict(adapter=generated, parsed=parsed, replay=replay), receipts=receipts,
                message=public.message, checkpoint=a.digest(world.checkpoint_path.read_bytes()),
                same_journal=True, independent_review=None, installed=None)


def check_feedback(messages, output):
    """Match the complete unprompted transcript used by offline controls."""
    require(all(isinstance(m, str) and m.strip() for m in messages)
            and output.removesuffix('\n') == '\n'.join(m.removesuffix('\n') for m in messages),
            'Contradictory player feedback')


def check_terminal(groups, output):
    # run_terminal writes arrival and route signs before the first prompt.
    # Input is piped (no echo). The final prompt consumes exit without output.
    arrival, *frames = output.split('\n> ')
    require(arrival.startswith('Myravant\n\n') and len(frames) == len(groups) + 1
            and frames[-1] == '', 'Missing or extra feedback prompt')
    for messages, frame in zip(groups, frames[:-1], strict=True):
        require(all(isinstance(m, str) and m.strip() and m.endswith('\n') for m in messages)
                and frame == ''.join(messages), 'Contradictory command feedback')


def validate_session(records, commands, *, head, previous, restored, output, installed_client=False):
    require(len(records) >= 3, 'Empty terminal trace')
    header, *rows, end = records
    require(header['record_type'] == 'session_start' and header['repository_sha'] == head
            and header['restore_performed'] is (previous is not None)
            and end['record_type'] == 'session_end' and end['evidence_complete'] is True
            and end['trace_write_failures'] == 0 and header['session_id']
            and all(r['session_id'] == header['session_id'] for r in records), 'Session binding')
    initial = state_digest(header['initial_state_digest'])
    require(previous is None or initial == previous, 'Lost acknowledged prefix')
    spans = [(cmd, 3 if cmd == 'wait 3 steps' else 1) for cmd in commands] + [('save', 1)]
    expected = [cmd for cmd, count in spans for _ in range(count)]
    require([r['raw_player_input'].strip() for r in rows] == expected, 'Missing or extra command')
    # The v1 writer's transition count includes only these result types.
    # Material and actor receipts must still be reconciled against the journal.
    counted = {'movement_committed', 'custody_committed', 'object_state_committed',
               'object_lit_state_committed', 'storage_committed', 'world_advanced'}
    rejected = {'movement_rejected', 'custody_rejected', 'object_state_rejected',
                'object_lit_state_rejected', 'storage_rejected', 'world_advancement_rejected',
                'unsupported_input', 'checkpoint_unavailable'}
    totals = dict(meaningful_interactions=len(rows), checkpoints_written=1,
                  committed_transitions=sum(r['result_type'] in counted for r in rows),
                  unsupported_or_rejected=sum(r['failure_class'] is not None
                                              or r['result_type'] in rejected for r in rows),
                  human_interventions=0, trace_write_failures=0)
    require(all(type(end[k]) is int and end[k] == v for k, v in totals.items())
            and all(r['authority_effect'] == 'none' and r['evidence_only'] is True
                    for r in records), 'Contradictory session evidence')
    # A terminal may issue an automatic arrival observation after its header.
    last = state_digest(rows[0]['pre_state_digest'])
    receipt_ids = set()
    messages = [row['player_visible_output'] for row in rows]
    if installed_client:
        groups = []
        offset = 0
        for _, count in spans:
            groups.append(messages[offset:offset + count])
            offset += count
        check_terminal(groups, output)
    else:
        check_feedback(messages, output)
    for seq, row in enumerate(rows, 1):
        require(row['record_type'] == 'interaction' and type(row['sequence']) is int and row['sequence'] == seq
                and row['pre_state_digest'] == last, 'Broken execution chain')
        after = state_digest(row['post_state_digest'])
        require(row['authoritative_changed'] is (after != last), 'Contradictory change indicator')
        last = after
        if row['authoritative_changed']:
            require(row['receipt_id'] and row['receipt_id'] not in receipt_ids, 'Missing or reused receipt')
            receipt_ids.add(row['receipt_id'])
    require(last == end['final_state_digest'] == restored and rows[-1]['result_type'] == 'checkpoint_written'
            and not rows[-1]['authoritative_changed'] and rows[-1]['failure_class'] is None,
            'Incomplete terminal restoration')
    return rows[:-1]


def link_history(header, first, rows, new_entries):
    """Require an exact journal explanation for a post-header arrival observation."""
    initial = header['initial_state_digest']
    current = first['pre_state_digest']
    arrival = initial != current
    commands = [row for row in rows if row['authoritative_changed']]
    require(len(new_entries) == len(commands) + int(arrival), 'Unexplained history')
    if arrival:
        entry = new_entries[0]
        result = entry['result']
        require(entry.get('method') == 'look' and entry['args'] == [] and entry['kwargs'] == {}
                and result['result_type'] == 'look' and result['receipt_id']
                and result['pre_state_digest'] == initial and result['post_state_digest'] == current,
                'Inconsistent arrival')
    for entry, row in zip(new_entries[int(arrival):], commands, strict=True):
        result = entry['result']
        require({'pre_state_digest', 'post_state_digest', 'result_type', 'receipt_id'} <= result.keys()
                and all(row[field] == value for field, value in result.items()),
                'Unbound execution receipt')
    return new_entries[0]['result']['receipt_id'] if arrival else None


def installed(key, root, head, runtime, *, retained=None):
    p = c.BY_KEY[key]
    cls = c.resolve(c.BINDING_CLASSES[p.locality], a.ROOT)
    checkpoint = root / 'client.json'
    previous, old_history = None, ()
    sessions = []
    ids = set()
    setup = [command for command, _ in fixtures.SETUP[key]]
    require(retained is None or type(retained) is list and len(retained) == 3, 'Missing session')
    for number, commands in enumerate((setup, [p.command], [p.command])):
        trace = root / f'{number}.jsonl'
        argv = [runtime['launcher'], '--locality', p.locality, '--repository-sha', head,
                '--checkpoint', str(checkpoint), '--trace', str(trace)]
        if number:
            argv.extend(['--load', str(checkpoint)])
        start = time.monotonic()
        copy = root / f'{number}.checkpoint.json'
        if retained is None:
            process = subprocess.run(argv, input='\n'.join([*commands, 'save', 'exit', '']),
                                     text=True, capture_output=True, timeout=120)
            for label, text in [('stdout', process.stdout), ('stderr', process.stderr)]:
                (root/f'{number}.{label}').write_bytes(text.encode())
            require(process.returncode == 0, 'Installed client failure')
            copy.write_bytes(journal.regular(checkpoint).read_bytes())
        output = journal.regular(root/f'{number}.stdout').read_bytes()
        errors = journal.regular(root/f'{number}.stderr').read_bytes()
        restored = cls.restore(checkpoint_path=journal.regular(copy), fixture=cls.default_fixture())
        final = restored.authoritative_digest()
        records = [a.dev.strict_json(s) for s in journal.regular(trace).read_bytes().splitlines()]
        rows = validate_session(records, commands, head=head, previous=previous,
                                restored=final, output=output.decode(), installed_client=True)
        require(restored.journal[:len(old_history)] == old_history, 'History rewritten')
        receipts = [e['result']['receipt_id'] for e in restored.journal]
        require(len(receipts) == len(set(receipts)) and all(receipts), 'Receipt reused across sessions')
        require(records[0]['session_id'] not in ids and records[0]['campaign_id'] ==
                a.read_json(copy)['payload']['campaign'], 'Mixed campaigns or reused session')
        ids.add(records[0]['session_id'])
        arrival = link_history(records[0], records[1], rows, restored.journal[len(old_history):])
        current = oracle.read(restored, key)
        case = None
        if number:
            prior = sessions[-1]['state'].copy()
            prior['history'] += int(arrival is not None)
            case = oracle.expected(key, prior, current, repeat=number == 2)
            require(all(bool(r['failure_class']) == case['refusal'] for r in rows), 'Contradictory refusal')
            changed = [r for r in rows if r['authoritative_changed']]
            require(len(changed) == case['commits'], 'Transition mismatch')
            if changed:
                last = restored.journal[-len(changed):]
                require(all(e['method'] == p.journal_method and row['receipt_id'] == e['result']['receipt_id']
                            for row, e in zip(changed, last, strict=True)), 'Missing replay receipt')
        else:
            require(all(not r['failure_class'] for r in rows), 'Unqualified prelude')
        seconds = time.monotonic()-start if retained is None else retained[number]['seconds']
        require(type(seconds) in (int,float) and math.isfinite(seconds) and seconds > 0, 'Invalid observation')
        sessions.append(dict(argv=argv, commands=commands, state=current, expected=case, final=final,
                             arrival_receipt=arrival,
                             seconds=seconds, trace=a.digest(trace.read_bytes()), errors=a.digest(errors),
                             checkpoint=a.digest(copy.read_bytes()), output=a.digest(output),
                             visible=[r['player_visible_output'] for r in rows]))
        previous, old_history = final, restored.journal
    require(copy.read_bytes() == journal.regular(checkpoint).read_bytes(), 'Changed final save')
    require(retained is None or a.encoded(sessions) == a.encoded(retained), 'Changed installed evidence')
    return sessions


def tool_sources():
    """Do not stamp a checkout SHA onto a helper imported from a staging directory."""
    files = {}
    for module in (sys.modules[__name__], a, a.dev, c, oracle, fixtures, fixtures.bindings,
                   fixtures.probes, journal, sys.modules[state_digest.__module__]):
        path = Path(module.__file__).resolve()
        require(path.parent == (a.ROOT/'scripts').resolve(), 'Tool loaded outside this checkout')
        files[path.name] = a.digest(path.read_bytes())
    return files


def client_runtime():
    return dict(journal.runtime(a.ROOT, os.environ), environment=journal.environment(os.environ))


def exercise(key, root, *, client=False):
    a.dev.require_assertions()
    sources = tool_sources()
    before = a.dev.context()
    require(not before['dirty'], 'Use a clean checkout')
    runtime = client_runtime()
    root = a.outside(root, a.ROOT)
    root.mkdir(mode=0o700, parents=True)
    raw, manifest = fixtures.build(key)
    (root/'fixture.py').write_bytes(raw)
    result = parity(key, root, raw, manifest)
    if client:
        result['installed'] = installed(key, root, before['head'], runtime)
    require(before == a.dev.context() and sources == tool_sources() and runtime == client_runtime()
            and raw == (root/'fixture.py').read_bytes(), 'Drift during observation')
    report = dict(head=before['head'], source=before, runtime=runtime, manifest=manifest, tools=sources,
                  parsed_checkpoint=a.digest((root/'parsed.json').read_bytes()),
                  profile=key, result=result, human=None, independent=None, certified=False,
                  limits='Authored fixture, exact owner callbacks and recorded sessions only.')
    journal.publish(root/'trace.json', report)
    return a.digest((root/'trace.json').read_bytes())


def reopen(key, root, pin):
    """Verify retained bytes and restore owner journals. Do not rerun the original actions."""
    a.dev.require_assertions()
    require(not Path(root).is_symlink(), 'Aliased observation')
    root = a.outside(root, a.ROOT)
    source = a.dev.context()
    path = journal.regular(root/'trace.json')
    raw = path.read_bytes()
    require(a.digest(raw) == pin and not source['dirty'], 'Check external trace pin or source')
    claim = a.dev.strict_json(raw)
    generated, manifest = fixtures.build(key)
    runtime = client_runtime()
    require(claim['profile'] == key and claim['head'] == source['head'] and claim['source'] == source
            and claim['tools'] == tool_sources()
            and runtime == claim['runtime'] and a.encoded(claim['manifest']) == a.encoded(manifest)
            and claim['certified'] is False and claim['human'] is None and claim['independent'] is None,
            'Foreign source or acceptance claim')
    require(journal.regular(root/'fixture.py').read_bytes() == generated, 'Changed generated file')
    p = c.BY_KEY[key]
    cls = c.resolve(c.BINDING_CLASSES[p.locality], a.ROOT)
    result = claim['result']
    require(result['independent_review'] is None and result['same_journal'] is True,
            'Unobserved review or divergent journal')
    calls = result['observed_calls']
    validate_calls(calls['adapter'], ('application', 'adapter', 'owner', 'writer'))
    validate_calls(calls['parsed'], ('application', 'parser', 'owner', 'writer'))
    validate_calls(calls['replay'], ('restore', 'owner'))
    files = [root/'generated'/'state.json', root/'parsed.json']
    require(not files[0].parent.is_symlink(), 'Aliased checkpoint directory')
    worlds = []
    for file, checksum in zip(files, (result['checkpoint'], claim['parsed_checkpoint']), strict=True):
        require(a.digest(journal.regular(file).read_bytes()) == checksum, 'Changed replay input')
        world = cls.restore(checkpoint_path=file, fixture=cls.default_fixture())
        require(world.authoritative_digest() == result['post'] and oracle.read(world, key) == result['after'],
                'Restored effect mismatch')
        worlds.append(world)
    check = oracle.expected(key, result['before'], result['after'])
    entries = worlds[0].journal[result['before']['history']:]
    require(check == result['expected'] and len(entries) == check['commits']
            and worlds[0].journal == worlds[1].journal
            and [e['result']['receipt_id'] for e in entries] == result['receipts']
            and entries[0]['result']['pre_state_digest'] == result['pre']
            and all(e['method'] == p.journal_method for e in entries), 'Application replay mismatch')
    require(result['installed'] is not None, 'No installed evidence')
    installed(key, root, source['head'], runtime, retained=result['installed'])
    require(path.read_bytes() == raw and source == a.dev.context()
            and runtime == client_runtime(), 'Drift during review')
    return claim


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('folder', type=Path)
    parser.add_argument('profiles', nargs='+', choices=sorted(fixtures.SETUP))
    parser.add_argument('--installed', action='store_true')
    opt = parser.parse_args()
    for profile in opt.profiles:
        print(profile, exercise(profile, opt.folder/profile, client=opt.installed), flush=True)
