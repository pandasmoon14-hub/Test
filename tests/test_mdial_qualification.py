"""Negative controls for the #633 review, using real jobs and fresh local Git fixtures."""
from dataclasses import replace
import json
from pathlib import Path
import shutil
import subprocess
import sys

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
import myravant_assist as a
import myravant_archive as archive
import myravant_queue as q
import myravant_measure as measure
import myravant_task as compiler
import myravant_flow as flow
import myravant_impact as impact
from tests.test_mdial_measure import example
from tests.test_mdial_journal import case, j, w


@pytest.fixture
def workspace(tmp_path):
    repo = tmp_path / 'repo'
    (repo/'tests').mkdir(parents=True)
    (repo/'.gitignore').write_text('__pycache__/\n.pytest_cache/\n')
    (repo/'tests/test_check.py').write_text("""
import pytest

def test_skip(): pytest.skip("no result")
@pytest.mark.xfail
def test_expected(): assert False
@pytest.mark.parametrize('n',[1,2])
def test_pair(n): assert n
""")
    for args in (['init','-q'], ['add','.'], ['-c','user.name=Fixture',
                 '-c','user.email=fixture@example.invalid','commit','-qm','fixture']):
        subprocess.run(['git', *args], cwd=repo, check=True)
    return repo


def job(repo, name='test_pair'):
    test = 'tests/test_check.py::' + name
    spec = dict(version=1, task='review', criteria=[dict(id='node', description='exercise',
                kind='test', target=test)])
    if name == 'test_pair':
        spec['criteria'][0]['expected_nodes'] = [test + '[1]', test + '[2]']
    task = q.Task('child', a.dev.context(repo)['head'], 'review', 'verification',
                  (test,), (), a.digest(a.encoded(spec)))
    return task, spec


def facts(tasks, records=()):
    return dict(current=tasks[0].revision, definitions=tasks, approved={t.scope() for t in tasks},
                resources=True, accepted=records, verified={r.fingerprint() for r in records})


def execute(task, spec, out, repo, snapshot):
    # Exercise the old entry point when running these controls on #633.
    if not hasattr(q, 'execution_binding'):
        return a.acceptance(spec, out, repo)
    return a.acceptance(spec, out, repo, binding=q.execution_binding(task, spec, repo=repo, **snapshot))


def test_binding_rechecks_source_and_runtime_before_any_launch(workspace, tmp_path):
    task, spec = job(workspace)
    binding = q.execution_binding(task, spec, repo=workspace, **facts((task,)))
    for modified in (dict(binding, root='different'), dict(binding, environment={}),
                     dict(binding, source=dict(binding['source'], head='e'*40)),
                     dict(binding, runtime={'code': 'different'})):
        with pytest.raises(ValueError, match='context changed'):
            a.acceptance(spec, tmp_path/'unused', workspace, binding=modified)
    (workspace/'untracked').write_bytes(b'')
    with pytest.raises(ValueError, match='context changed'):
        a.acceptance(spec, tmp_path/'unused', workspace, binding=binding)
    assert not (tmp_path/'unused').exists()


@pytest.mark.parametrize('name', ['test_skip', 'test_expected'])
def test_no_pass_without_executed_node(workspace, tmp_path, name):
    task, spec = job(workspace, name)
    folder = tmp_path/'proof'
    snap = facts((task,))
    report = execute(task, spec, folder, workspace, snap)
    assert not report['all_criteria_passed']
    assert a.resume(spec, folder/'acceptance.json', workspace)['criteria'][0]['status'] != 'passed'
    with pytest.raises(ValueError):
        q.from_report(task, spec, folder/'acceptance.json', repo=workspace, **snap)


@pytest.mark.parametrize('fault', ['duplicate', 'summary', 'bool_exit', 'error', 'log_alias', 'outcome'])
def test_ambiguous_evidence(workspace, tmp_path, fault):
    task, spec = job(workspace)
    snap = facts((task,))
    out = tmp_path/'proof'
    doc = execute(task, spec, out, workspace, snap)
    path = out/'acceptance.json'
    assert q.from_report(task, spec, path, repo=workspace, **snap).passed
    row = doc['criteria'][0]
    if fault == 'summary':
        doc['all_commands_passed'] = False
    if fault == 'bool_exit':
        row['exit_code'] = False
    if fault == 'error':
        row['error'] = 'failed'
    if fault == 'log_alias':
        (out/row['log']).rename(out/'wrong.log')
        row['log'] = 'wrong.log'
    if fault == 'outcome':
        (out/'node.xml').write_text('<testsuites/>')
    raw = json.dumps(doc)
    path.write_text('{"all_criteria_passed":false,'+raw[1:] if fault == 'duplicate' else raw)
    with pytest.raises(ValueError):
        q.from_report(task, spec, path, repo=workspace, **snap)


def test_scope_and_prerequisite_frozen_before_launch(workspace, tmp_path):
    task, spec = job(workspace)
    parent = replace(task, key='parent')
    child = replace(task, needs=('parent',))
    tasks = (parent, child)
    p = q.Acceptance(parent.key, parent.revision, parent.scope(), parent.criteria, 'a'*64, (), True)
    older = facts(tasks, (p,))
    newer = facts(tasks, (replace(p, evidence='b'*64),))
    out = tmp_path/'evidence'
    execute(child, spec, out, workspace, older)
    path = out/'acceptance.json'
    assert q.from_report(child, spec, path, repo=workspace, **older).passed
    with pytest.raises(ValueError):
        q.from_report(child, spec, path, repo=workspace, **newer)
    other = replace(child, authority='changed', writes=('another',))
    with pytest.raises(ValueError):
        q.from_report(other, spec, path, repo=workspace, **facts((parent,other),(p,)))
    a.acceptance(spec, tmp_path/'unbound', workspace)
    with pytest.raises(ValueError):
        q.from_report(child, spec, tmp_path/'unbound/acceptance.json', repo=workspace, **older)


def test_retry_keeps_failures_distinct(case):
    repo, out = case
    marker = repo.parent/'fail'
    marker.touch()
    assert j.run(repo, out) == 1
    assert j.run(repo, out, True) == 1
    marker.unlink()
    assert j.run(repo, out, True) == 0
    state = json.loads((out/'journal.json').read_bytes())['state']
    paths = [Path(x['log']) for x in state['failures']]
    assert len(set(paths)) == 2 and all(p.is_file() and p.parent != out for p in paths)
    pin = a.digest(a.encoded(w.witness(out, repo)))
    moved = shutil.copytree(out, out.with_name('relocated'))
    assert archive.verify_retained(moved, pin, repo)['commands'] == 2
    (moved/paths[0].relative_to(out)).write_text('replacement')
    with pytest.raises(ValueError):
        archive.verify_retained(moved, pin, repo)
    paths[0].unlink()
    with pytest.raises(ValueError):
        j.run(repo, out, True)
    with pytest.raises(ValueError):
        w.witness(out,repo)


def test_duplicate_state_fails_on_resume(case):
    repo, out = case
    assert j.run(repo, out) == 0
    journal = out/'journal.json'
    journal.write_bytes(b'{"state":null,'+journal.read_bytes()[1:])
    with pytest.raises(ValueError):
        j.run(repo, out, True)


def test_assertion_policy_before_launch(case, monkeypatch):
    repo, out = case
    policy = 'import myravant_dev as dev; dev.require_assertions()'
    result = subprocess.run([sys.executable, '-O', '-c', policy], cwd=Path(a.__file__).parent,
                            capture_output=True)
    assert result.returncode and b'Verification requires Python assertions' in result.stderr
    monkeypatch.setenv('PYTHONOPTIMIZE', '1')
    with pytest.raises(ValueError):
        j.run(repo, out)
    with pytest.raises(ValueError):
        a.dev.verify('retained',repo.parent/'plain',repo=repo)
    with pytest.raises(ValueError):
        a.acceptance(dict(version=1,task='check',criteria=[dict(kind='retained',id='one',
                     description='execute',target='scripts/report_myravant_first.py')]),repo.parent/'check',repo)
    assert not (out/'calls').exists()


def test_unequal_deliverables_only_show_arm_costs():
    plan, rows = example()
    rows[1]['accepted'] = rows[2]['accepted'] = False
    result = measure.summarize(plan,rows)
    assert result['matched_pairs'] == 0
    assert result['baseline']['gross'] == 20 and result['candidate']['gross'] == 4
    assert result['gross_reduction'] is result['net_reduction'] is None


@pytest.mark.parametrize('name', ['material','time'])
def test_reviewed_target_has_controlling_sources(name, tmp_path):
    key = name+'-example'
    view, _, _, _, nav = compiler.compile_task(flow.SPEC, *flow.SUBJECTS[key], 'HEAD',
                                               criterion=key, cache=tmp_path/'facts')
    target = view['condition']['target']
    assert name in view['routes']
    assert target == view['required_test'] == nav['required_test']
    assert target in view['tests'] or any('unconfirmed' in gap for gap in view['unresolved'])
    assert nav['sha256_bytes_lines'][target.split('::')[0]]
    assert nav['sha256_bytes_lines']['docs/decisions/tarrow_'+name+'_1_contract.md']
    if name == 'material':
        assert view['symbol'] == 'MaterialApplication'


def test_impact_includes_executable_sibling_import(tmp_path):
    path = 'scripts/myravant_assist.py'
    answer = impact.inspect_change(path,'acceptance',cache=tmp_path)
    assert 'scripts/myravant_flow.py' in answer['callers']
    import myravant_symbols as symbols
    data = symbols.resolve(path, 'acceptance', cache=tmp_path)
    assert any(p=='scripts/myravant_flow.py' and kind=='call' and s=='a.acceptance'
               for p,_,kind,s,_ in data['references'])


def test_binding_rechecks_runtime_after_last_child_and_on_resume(workspace, tmp_path, monkeypatch):
    from types import SimpleNamespace
    runtime = workspace/'src/astra_runtime/__init__.py'
    runtime.parent.mkdir(parents=True)
    runtime.write_bytes(b'# tiny runtime\n')
    a.dev.git(workspace, 'add', 'src')
    a.dev.git(workspace, '-c', 'user.name=Fixture', '-c', 'user.email=test@example.invalid',
              'commit', '-qm', 'runtime')
    launcher = tmp_path/'launcher'
    launcher.write_bytes(b'original')
    find, which = j.importlib.util.find_spec, shutil.which
    monkeypatch.setattr(j.importlib.util, 'find_spec', lambda name, *args, **kw:
                        SimpleNamespace(origin=str(runtime)) if name == 'astra_runtime'
                        else find(name, *args, **kw))
    monkeypatch.setattr(shutil, 'which', lambda name, *args, **kw:
                        str(launcher) if name == 'myravant-play' else which(name, *args, **kw))
    task, spec = job(workspace)
    snapshot = facts((task,))
    proof = tmp_path/'proof'/'acceptance.json'
    assert execute(task, spec, proof.parent, workspace, snapshot)['all_criteria_passed']
    assert not a.resume(spec, proof, workspace)['evidence_stale']
    launcher.write_bytes(b'modified')
    assert a.resume(spec, proof, workspace)['evidence_stale']
    with pytest.raises(ValueError):
        q.from_report(task, spec, proof, repo=workspace, **snapshot)
    launcher.write_bytes(b'original')
    with monkeypatch.context() as patch:
        patch.setenv('LC_TEST_DRIFT', 'after')
        assert a.resume(spec, proof, workspace)['evidence_stale']
    assert q.from_report(task, spec, proof, repo=workspace, **snapshot).passed

    real_run = subprocess.run
    def drift(argv, *args, **kwargs):
        child = real_run(argv, *args, **kwargs)
        if str(a.OBSERVER) in argv:
            assert child.returncode == 0
            launcher.write_bytes(b'modified')
        return child
    monkeypatch.setattr(subprocess, 'run', drift)
    out = tmp_path/'interrupted'
    with pytest.raises(ValueError, match='context changed'):
        execute(task, spec, out, workspace, snapshot)
    assert (out/'node.log').is_file() and not (out/'acceptance.json').exists()
