"""Independent drift, mutation and installed-client controls for #546."""
from dataclasses import replace
import json
from pathlib import Path
import shutil
import subprocess
import sys

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]/'scripts'))
import myravant_intervals as gen
from tests.mdial_interval_oracle import TimedApplication, exercise, quantity, tick
from astra_runtime.myravant_tarrow_time import create_timed_fixture


def test_reproducible_plan_and_checked_in_bytes():
    specs = [gen.specification(key) for key in gen.ROUTES]
    assert len(gen.plan(specs)) == 11
    expected = Path(__file__).with_name('test_generated_intervals.py').read_bytes()
    assert gen.render(specs) == gen.render(specs[::-1]) == expected.replace(b'\r\n', b'\n')
    with pytest.raises(ValueError, match='Duplicate'):
        gen.plan(specs * 2)
    for field in specs[0]:
        with pytest.raises(ValueError):
            gen.render([dict(specs[0], **{field: '../other'})])


@pytest.mark.parametrize('path,change', [(gen.CONTRACT, lambda x: x+b' changed'),
                                        (gen.OWNER, lambda x: x.replace(b'duration_results(self,kind,steps)',
                                                                       b'duration_results(self,kind,count)'))])
def test_source_binding(monkeypatch, tmp_path, path, change):
    original = gen.a.source
    modified = tmp_path/'changed'
    modified.write_bytes(change(original(gen.a.ROOT, path).read_bytes()))
    monkeypatch.setattr(gen.a, 'source',
                        lambda repo, name, names=None: modified if name == path else original(repo, name, names))
    with pytest.raises(ValueError, match='contract|signature'):
        gen.specification('dry')


def test_lost_interruption_detected(tmp_path, monkeypatch):
    original = TimedApplication.duration_results

    def broken(world, *args, **kwargs):
        for result in original(world, *args, **kwargs):
            yield replace(result, failure_class=None)

    monkeypatch.setattr(TimedApplication, 'duration_results', broken)
    with pytest.raises(AssertionError, match='timed_action_interrupted'):
        exercise(tmp_path, 'interrupt', 0)


def test_installed_blocked_work_recovery(tmp_path):
    launcher = shutil.which('myravant-play')
    assert launcher
    checkpoint = tmp_path/'work.json'
    head = gen.a.dev.git(gen.a.ROOT, 'rev-parse', 'HEAD').decode().strip()
    last = None

    def stage(name, commands):
        nonlocal last
        trace = tmp_path/(name+'.jsonl')
        argv = [launcher, '--locality', 'tarrow-time', '--checkpoint', str(checkpoint),
                '--trace', str(trace), '--repository-sha', head]
        if last:
            argv += ['--load', str(checkpoint)]
        out = subprocess.run(argv, cwd=tmp_path, text=True, capture_output=True,
                             input=commands+'\nexit\n', timeout=90, check=True).stdout
        rows = [json.loads(line) for line in trace.read_text(encoding='utf-8').splitlines()]
        assert rows[-1]['evidence_complete']
        actions = [r for r in rows if r['record_type'] == 'interaction']
        if last:
            assert actions[0]['pre_state_digest'] == last
        for left, right in zip(actions, actions[1:]):
            assert left['post_state_digest'] == right['pre_state_digest']
        world = TimedApplication.restore(fixture=create_timed_fixture(), checkpoint_path=checkpoint)
        last = world.authoritative_digest()
        assert actions[-1]['post_state_digest'] == last
        assert last not in out and 'receipt_id' not in out
        return world, out

    start, first = stage('prepare', 'go south\ngo west\ngo west\ngo west\ntake cleaning cloth\n'
                        'soak cleaning cloth from wash bucket\nwait 3 steps\n'
                        'start cleaning practice panel using cleaning cloth')
    assert 'Cleaning work started' in first
    blocked, message = stage('blocked', 'work 2 steps\ninspect work\ninspect cleaning cloth')
    assert tick(blocked) == tick(start)+1
    assert 'interrupted' in message and 'requires retained water' in message
    assert 'blocked' in message and '0 contributed step' in message and 'Condition: dry' in message
    assert quantity(start, 'adhered', 'practice-panel') == quantity(blocked, 'adhered', 'practice-panel')
    recovered, feedback = stage('retry', 'inspect work\nsoak cleaning cloth from wash bucket\n'
                                'resume work\nwork\ninspect work\ninspect practice panel')
    assert 'blocked' in feedback and '1 contributed step' in feedback and 'wiped patch' in feedback
    assert len(recovered.work_state.tasks[-1].contributions) == 1
    assert tick(recovered) == tick(blocked)+2
    assert quantity(recovered, 'adhered', 'practice-panel') == quantity(start, 'adhered', 'practice-panel')-1
