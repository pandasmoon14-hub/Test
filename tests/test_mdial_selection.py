"""Selection completeness controls against actual pytest hooks and queue recovery."""
import json
from pathlib import Path
import subprocess
import sys

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
import myravant_queue as q
import myravant_checkpoint as checkpoint

a = q.assist
FILE = 'tests/test_cases.py'
PAIR = FILE + '::test_pair'
NODES = [PAIR + '[left]', PAIR + '[right]']


def fixture(tmp_path, hook='', body='assert value', ids=('left', 'right')):
    repo = tmp_path / 'repo'
    (repo / 'tests').mkdir(parents=True)
    (repo / '.gitignore').write_text('__pycache__/\n.pytest_cache/\npytest.ini\n')
    (repo / 'conftest.py').write_text(hook)
    (repo / FILE).write_text(f"""import pytest
@pytest.mark.parametrize('value', [1, 2], ids={ids!r})
def test_pair(value):
    {body}
""")
    for args in (['init', '-q'], ['add', '.'], ['-c', 'user.name=Fixture',
                 '-c', 'user.email=fixture@example.invalid', 'commit', '-qm', 'test']):
        subprocess.run(['git', *args], cwd=repo, check=True)
    return repo


def launch(repo, out, target=PAIR, nodes=NODES):
    row = dict(id='case', description='required selection', kind='test', target=target)
    if nodes is not None:
        row['expected_nodes'] = nodes
    spec = dict(version=1, task='selection', criteria=[row])
    task = q.Task('job', a.dev.context(repo)['head'], 'test', 'verification', (target,), (),
                  a.digest(a.encoded(spec)))
    facts = dict(current=task.revision, definitions=(task,), approved={task.scope()},
                 resources=True, accepted=(), verified=set())
    binding = q.execution_binding(task, spec, repo=repo, **facts)
    report = a.acceptance(spec, out, repo, binding=binding)
    path = out/'acceptance.json'
    def proposal():
        return q.from_report(task, spec, path, repo=repo, **facts)
    return report, proposal, (task, spec, path, facts)


@pytest.mark.parametrize('mode', ['reported', 'silent', 'all', 'late', 'substitute', 'collection-error',
                                  'skip', 'xfail', 'xpass', 'skip-collection', 'normal'])
def test_no_partial_qualification(tmp_path, mode):
    hook = ''
    body = 'assert value == 1'
    if mode in ('reported', 'silent', 'all'):
        hook = """def pytest_collection_modifyitems(config, items):
    removed = items.pop()
"""
        if mode != 'silent':
            hook += '    config.hook.pytest_deselected(items=[removed])\n'
        if mode == 'all':
            hook += '    items.clear()\n'
    elif mode == 'late':
        hook = 'def pytest_collection_finish(session): session.items.pop()\n'
    elif mode == 'substitute':
        hook = 'def pytest_collection_modifyitems(items): items[1] = items[0]\n'
    elif mode == 'collection-error':
        body = 'invalid syntax'
    elif mode in ('skip','xfail'):
        body = f"if value == 2: pytest.{mode}('not executed')"
    elif mode == 'xpass':
        hook = """import pytest
def pytest_collection_modifyitems(items):
    items[1].add_marker(pytest.mark.xfail(reason="not qualified"))
"""
        body = 'assert value'
    elif mode == 'skip-collection':
        hook = 'def pytest_collectreport(report):\n    if report.nodeid.endswith("test_cases.py"): report.outcome="skipped"\n'
        body = 'assert value'
    repo = fixture(tmp_path, hook, body)
    # Pytest only emits the module collectreport for a file selection.
    target = FILE if mode == 'skip-collection' else PAIR
    report, proposal, _ = launch(repo, tmp_path/'bound', target=target)
    assert not report['all_criteria_passed']
    with pytest.raises(ValueError):
        proposal()
    if mode in ('silent','reported','late','substitute'):
        free = dict(version=1, task='free', criteria=[dict(id='case', description='test',
                    kind='test', target=PAIR)])
        assert not a.acceptance(free, tmp_path/'unbound', repo)['all_criteria_passed']


@pytest.mark.parametrize('mode', ['new-ids', 'missing-pin', 'incomplete-pin', 'same-count'])
def test_exact_parameter_inventory(tmp_path, mode):
    repo = fixture(tmp_path, ids=('left','changed') if mode=='new-ids' else ('left','right'))
    nodes = {'missing-pin': None, 'incomplete-pin': NODES[:1],
             'same-count': [NODES[0], PAIR+'[changed]']}.get(mode, NODES)
    report, proposal, _ = launch(repo, tmp_path/'out', nodes=nodes)
    assert not report['all_criteria_passed']
    with pytest.raises(ValueError):
        proposal()


@pytest.mark.parametrize('target,nodes', [(NODES[0], None), (NODES[0], NODES[:1]), (FILE, NODES), (PAIR, NODES)])
def test_reviewed_focus_and_recovery(tmp_path, target, nodes, monkeypatch):
    repo = fixture(tmp_path, body='assert value == 1' if target == NODES[0] else 'assert value')
    out = tmp_path/'out'
    report, proposal, (task, spec, path, facts) = launch(repo, out, target, nodes)
    assert report['all_criteria_passed'] and proposal().passed
    stamp = checkpoint.checkpoint(task, spec, path, out/'proposal.json', repo=repo, **facts)
    original = subprocess.run
    def no_worker(args, *rest, **kw):
        assert args[0] == 'git'
        return original(args, *rest, **kw)
    monkeypatch.setattr(subprocess, 'run', no_worker)
    def recover():
        return checkpoint.recover((task,), facts['approved'], (stamp,),
                                  [(task.key, spec, out/'proposal.json')], repo=repo)
    restored, errors = recover()
    assert not errors and restored['accepted'][0].fingerprint() == stamp
    (repo/'pytest.ini').write_text('[pytest]\npython_functions = test_*\n')
    assert a.resume(spec, path, repo)['evidence_stale']
    assert task.key in recover()[1]


@pytest.mark.parametrize('fault', ['missing', 'truncated', 'wrong-id', 'no-teardown', 'xml', 'xml-id', 'old'])
def test_execution_artifact_required_on_reopen(tmp_path, fault):
    repo = fixture(tmp_path)
    out = tmp_path/'out'
    report, proposal, (_, spec, path, _) = launch(repo, out)
    assert proposal().passed
    trace = out/'case.selection.json'
    row = report['criteria'][0]['pytest']
    if fault in ('xml', 'xml-id'):
        import xml.etree.ElementTree as ET
        xml = out/'case.xml'
        tree = ET.parse(xml)
        suite = tree.find('testsuite')
        if fault == 'xml':
            suite.remove(suite.findall('testcase')[-1])
            suite.set('tests','1')
            row['passed'] = 1
        else:
            suite.findall('testcase')[-1].set('name','test_pair[other]')
        tree.write(xml)
        row['sha256'] = a.digest(xml.read_bytes())
    elif fault == 'missing':
        trace.unlink(missing_ok=True)
    elif fault == 'old':
        row.pop('selection_sha256', None)
        trace.unlink(missing_ok=True)
    else:
        data = json.loads(trace.read_bytes())
        if fault == 'wrong-id':
            data['collected'][-1] = PAIR+'[other]'
        elif fault == 'no-teardown':
            data['reports'].pop()
        else:
            data['finished'].pop()
        trace.write_bytes(a.encoded(data))
        row['selection_sha256'] = a.digest(trace.read_bytes())
    path.write_bytes(a.encoded(report))
    with pytest.raises(ValueError):
        proposal()
    with pytest.raises(ValueError):
        a.resume(spec, path, repo)


def test_pin_predates_launch_and_controls_early_collection(tmp_path):
    # A collector can omit a parameter before itemcollected, without a deselection.
    hook = """def pytest_generate_tests(metafunc):
    metafunc.parametrize("dynamic", [1], ids=["first"])
"""
    repo = fixture(tmp_path, hook)
    (repo/FILE).write_text('def test_pair(dynamic): assert dynamic\n')
    subprocess.run(['git','-c','user.name=Fixture','-c','user.email=fixture@example.invalid',
                    'commit','-qam','dynamic'], cwd=repo, check=True)
    expected = [PAIR+'[first]', PAIR+'[second]']
    result, proposal, _ = launch(repo, tmp_path/'narrowed', nodes=expected)
    assert not result['all_criteria_passed']
    with pytest.raises(ValueError):
        proposal()


def test_config_change_since_binding_prevents_execution(tmp_path):
    repo = fixture(tmp_path)
    _, _, (task, spec, _, facts) = launch(repo, tmp_path/'first')
    binding = q.execution_binding(task, spec, repo=repo, **facts)
    (repo/'pytest.ini').write_text('[pytest]\npython_functions = test_*\n')
    with pytest.raises(ValueError):
        a.acceptance(spec, tmp_path/'second', repo, binding=binding)
    assert not (tmp_path/'second/case.log').exists()


@pytest.mark.parametrize('bad', [[], NODES*2, [FILE+'::test_unknown'], 'left'])
def test_bad_inventory_cannot_authorize_selection(tmp_path, bad):
    repo = fixture(tmp_path)
    with pytest.raises(ValueError):
        launch(repo, tmp_path/'bad', nodes=bad)
