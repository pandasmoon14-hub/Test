import sys
from pathlib import Path

import pytest

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'scripts'))
import myravant_batch as b


def test_route():
    assert b.route(['lookup'])['workflow']=='FAST'
    assert b.route(['generation'])['workflow']=='STANDARD'
    for value in (b.route(['unknown']), b.route(['lookup'],minimum='COMPREHENSIVE'),
                  b.route(['status'],uncertain=True),b.route(['lookup','persistence'])):
        assert value['workflow']=='COMPREHENSIVE'


def test_order():
    assert b.eligible(set(),2)==['index','inputs']
    assert b.eligible({'index'},2)==['inputs','register']
    assert not b.eligible(set(b.CHECKS),2)
    with pytest.raises(ValueError):
        b.eligible({'other'},2)


def test_resume(tmp_path,monkeypatch):
    monkeypatch.setattr(b,'snapshot',lambda repo:dict(source=dict(head='test')))
    monkeypatch.setattr(b,'CHECKS',{'one':('index','test_delta',())})
    monkeypatch.setattr(b.a,'resume',lambda *args:dict(evidence_stale=False))
    outcomes = iter((False,True))
    def execute(spec,path,*args,**kwargs):
        report = dict(all_criteria_passed=next(outcomes))
        b.publish(path/'acceptance.json',report)
        return report
    monkeypatch.setattr(b.a,'acceptance',execute)
    def run(tip=None):
        return b.run(tmp_path,'test',tip=tip)
    first = run()
    assert first['failed_attempts']==1 and not first['passed']
    (tmp_path/'one-orphan').mkdir()
    second = run(first['tip'])
    assert second['passed']==['one'] and second['orphans']==['one-orphan']
    assert run(second['tip'])['executed']==[]
    with pytest.raises(ValueError):
        run(first['tip'])
    next(tmp_path.glob('one-*/acceptance.json')).write_text('{}')
    with pytest.raises(ValueError):
        run(second['tip'])


def test_live_conflicts():
    import myravant_position as pos
    q = pos.queue
    rev = 'a'*40
    def task(key,needs=()):
        return q.Task(key,rev,'reviewed','verification',(),('shared',),'0'*64,needs)
    jobs = [task('a'),task('b'),task('c',('a',))]
    r = pos.coordination(jobs,current=rev,approved=[t.scope() for t in jobs],
                         accepted=[],verified=[],resources=True)
    assert r['conflicts']==[['a','b']] and r['eligible']==['a']
    assert r['status']['c']=='blocked-dependency'


def test_snapshot_binds_execution_environment(tmp_path, monkeypatch):
    monkeypatch.setattr(b.a.dev, 'context', lambda repo: {'dirty': False})
    monkeypatch.setattr(b.a, 'selection_inputs', lambda spec, repo: {})
    first = b.snapshot(tmp_path)
    monkeypatch.setenv('HOME', str(tmp_path))
    assert first != b.snapshot(tmp_path)
