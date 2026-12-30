"""Review independently collected node identities and re-open without any execution."""
from copy import deepcopy
import json
from pathlib import Path
import subprocess
import sys

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]/'scripts'))
import myravant_position as pos


def test_registered_inventory_and_scope():
    register = pos.a.read_json(pos.a.ROOT / pos.index.REGISTER)
    tracked = pos.a.tracked(pos.a.ROOT)
    targets, anchors = pos.registered_checks(register, tracked)
    assert len(anchors) == 28 and all(i in tracked for i in targets)
    assert all(row['current']['check'] == anchors[row['id']] for row in register['obligations'])
    assert len(register['qualification']['classification']) == 11
    with pytest.raises(ValueError):
        pos.registered_checks(register, set(tracked)|{'tests/test_mdial_orphan.py'})
    bad = deepcopy(register)
    bad['obligations'][0]['current']['check'] = 'tests/test_foreign.py::test_unrelated'
    with pytest.raises(ValueError):
        pos.registered_checks(bad, tracked)


def test_reopen_group_and_reject_symmetric_omissions(tmp_path, monkeypatch):
    repo, folder = tmp_path/'repo', tmp_path/'proof'
    (repo/'tests').mkdir(parents=True)
    register = dict(obligations=[])
    for key in ('alpha','beta'):
        file = 'tests/test_'+key+'.py'
        node = file+'::test_true'
        (repo/file).write_text('def test_true(): assert True\ndef test_more(): assert 3\n')
        register['obligations'].append(dict(id=key, tests=[file], current=dict(check=node)))
    (repo/pos.index.REGISTER).parent.mkdir(parents=True)
    (repo/pos.index.REGISTER).write_text(json.dumps(register))
    for args in (['init','-q'],['add','.'],['-c','user.name=Fixture','-c','user.email=test@example.invalid',
                                          'commit','-qm','group']):
        subprocess.run(['git',*args], cwd=repo, check=True)
    head = pos.a.dev.context(repo)['head']

    def check(**kwargs):
        return pos.evidence(folder, register, repo=repo, **kwargs)

    collection = check(collect_at=head)
    assert collection['count'] == 4 and not collection['verified']
    with pytest.raises(ValueError):
        check(run_at=head, expected='0'*64)
    assert not (folder/'run.log').exists()
    result = check(run_at=head, expected=collection['pin'])
    assert result['verified'] and not result['acceptance'] and not result['independent']
    assert set(result['by_file'].values()) == {2}
    monkeypatch.setattr(pos,'invoke',lambda *a: pytest.fail('repeated execution'))
    assert check(expected=result['pin']) == result
    with pytest.raises(ValueError):
        check(expected=collection['pin'])
    with pytest.raises(ValueError):
        check(run_at=head, expected=collection['pin'])
    for name in ('collect.log','collect.selection.json','collect.json','run.log',
                 'run.selection.json','run.xml','run.json'):
        path = folder/name
        original = path.read_bytes()
        path.write_bytes(original+b' ')
        with pytest.raises(ValueError):
            check(expected=result['pin'])
        path.write_bytes(original)
    trace = pos.a.read_json(folder/'run.selection.json')
    for field in ('selected','collected','started','finished','final'):
        trace[field].pop()
    del trace['reports'][-3:]
    trace['count'] -= 1
    pos.journal.publish(folder/'run.selection.json',trace)
    with pytest.raises(ValueError, match='collected'):
        check(expected=result['pin'])


def test_no_silent_collection_or_manual_promotion():
    good = dict(collected=['tests/test_a.py::test_one'], targets=['tests/test_a.py'],
                config=None, root='root', version=1, pytest='p', count=1, deselected=[],
                failures=0, exit=0, started=[], finished=[], reports=[], collection_errors=[])
    good['selected'] = good['final'] = good['collected']
    identity = dict(selection=dict(root='root', pytest='p'), targets=good['targets'],
                    anchors={'00':good['collected'][0]})
    assert pos.collected(good, identity) == good['collected']
    for change in (dict(deselected=['other']), dict(count=True), dict(final=[]), dict(exit=1),
                   dict(collection_errors=[['x','skipped']]), dict(collected=[])):
        with pytest.raises(ValueError):
            pos.collected(dict(good, **change), identity)


def test_draft_includes_prerequisites_without_double_counting():
    data = pos.a.read_json(pos.a.ROOT/pos.index.REGISTER)
    source = dict(head='a'*40, dirty=False)
    def make(*requested):
        return pos.prepare_tasks(data, requested, source, 'b'*40, 'local verification')
    tasks = make('X03','X04')['tasks']
    assert tasks == make('X04','X03')['tasks']
    assert {job['key'] for job in tasks} == {'row-00','row-x01','row-x02','row-x03','row-x04'}
    assert [j for j in tasks if j['key']=='row-x01'][0]['impact'] == 2
    full = make(*(item['id'] for item in data['obligations']))['tasks']
    assert len({j['target'] for j in full}) == len(full) == 28
    done = set()
    for job in full:
        assert job['nodes'] == [job['target']] and set(job['needs']) <= done
        done.add(job['key'])
    for bad in ((), ('X15',), ('06','06')):
        with pytest.raises(ValueError):
            make(*bad)
    data['obligations'][1]['current']['check'] = data['obligations'][0]['current']['check']
    with pytest.raises(ValueError):
        make('01')


def test_scope_includes_deleted_rename_source(tmp_path):
    import myravant_plan as plan
    from tests.test_mdial_selection import fixture, FILE
    repo = fixture(tmp_path)
    def git(*args):
        return pos.a.dev.git(repo, *args)
    git('config', 'diff.renames', 'true')
    (repo/pos.a.CATALOG).parent.mkdir(parents=True)
    (repo/pos.a.CATALOG).write_text('{"version":1,"routes":[]}')
    (repo/pos.index.REGISTER).write_text('{"obligations":[]}')
    old, new = 'src/protected.py', 'src/allowed.py'
    (repo/'src').mkdir()
    (repo/old).write_text('value = 1\n')

    def commit():
        git('add', '.')
        git('-c', 'user.name=Fixture', '-c', 'user.email=test@example.invalid',
            'commit', '-qm', 'path inventory')
        return pos.a.dev.context(repo)['head']

    base = commit()
    git('mv', old, new)
    with (repo/FILE).open('a') as stream:
        stream.write('# verify the moved module\n')
    head = commit()
    assert b'R100' in git('diff', '--name-status', '-M', base, head)
    for include, deny in ((new, old), (old, new)):
        check = pos.scope(repo, base, [include, FILE])
        assert check['outside_scope'] == [deny] and not check['scope_matches']
    paths = sorted([old, new, FILE])
    for mode in ('true', 'false'):
        git('config', 'diff.renames', mode)
        check = pos.scope(repo, base, paths)
        assert check['changed'] == paths and check['scope_matches'] and not check['approval']
    git('config', 'diff.renames', 'true')
    planner = plan.Planner(tmp_path/'cache', repo=repo)
    prediction = planner.transfer([dict(base=base, head=head)])['results'][0]['prediction']
    assert prediction['changes'] == sorted([old, new]) and prediction['full_fallback']
