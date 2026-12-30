from pathlib import Path
import json
import shutil
import subprocess
import sys

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]/'scripts'))
import myravant_flow as flow


@pytest.fixture
def checkout(tmp_path):
    repo = tmp_path/'repo'
    spec = repo/flow.SPEC
    spec.parent.mkdir(parents=True)
    shutil.copyfile(flow.a.ROOT/flow.SPEC, spec)
    (repo/'scripts').mkdir()
    (repo/'scripts/myravant_assist.py').write_text('def acceptance(): pass\n')
    (repo/'scripts/myravant_dev.py').write_text('def verify(): pass\n')
    (repo/flow.a.CATALOG).write_text('{"version":1,"routes":[]}')
    (repo/'tests').mkdir()
    for row in flow.a.read_json(spec)['criteria'][:-1]:
        (repo/row['target'].partition('::')[0]).write_text('def test_example(): assert True\n')
    (repo/'.gitignore').write_text('__pycache__/\n.pytest_cache/\n')
    for args in (['init','-q'], ['add','.'], ['-c','user.name=Fixture',
                 '-c','user.email=fixture@example.invalid','commit','-qm','fixture']):
        subprocess.run(['git', *args], cwd=repo, check=True)
    return repo, tmp_path/'state', flow.a.dev.context(repo)['head']


def test_live_restart_receipts(checkout):
    repo, folder, head = checkout
    def run(**kwargs):
        return flow.run(folder, 'HEAD', repo=repo, **kwargs)
    assert run()['executed'] == 0
    assert run(head=head, reserve=2**62)['status'] == 'insufficient-space'
    one = run(head=head)
    assert one['completed'] == ['tooling']
    with pytest.raises(ValueError, match='tip'):
        run(head=head)
    two = run(head=head, expected_tip=one['tip'])
    assert two['completed'] == ['tooling','existing-portability']
    assert run()['executed'] == 0 and not two['accepted']
    with pytest.raises(ValueError, match='tip'):
        run(expected_tip=one['tip'])
    entry = json.loads((folder/'00.json').read_text())
    (folder/entry['attempt']/'context/task.json').write_text('{}')
    with pytest.raises(ValueError, match='changed'):
        run()


def test_batched_context_keeps_separate_locks_and_receipts(checkout):
    repo, folder, head = checkout
    result = flow.run(folder, 'HEAD', head, limit=2, repo=repo)
    assert result['completed'] == ['tooling','existing-portability']
    assert flow.run(folder, 'HEAD', expected_tip=result['tip'], repo=repo)['executed'] == 0
    for i, key in enumerate(result['completed']):
        entry = flow.read_record(folder/f'{i:02d}.json')
        view = flow.read_record(folder/entry['attempt']/'context'/'task.json')
        assert view['condition']['id'] == key and view['head'] == head


def test_stale_scope_and_environment(checkout, monkeypatch):
    repo, folder, head = checkout
    with pytest.raises(ValueError, match='revision'):
        flow.run(folder, 'HEAD', '0'*40, repo=repo)
    flow.run(folder, 'HEAD', head, reserve=2**62, repo=repo)
    with monkeypatch.context() as patch:
        patch.setenv('MYRAVANT_FIXTURE', 'changed')
        with pytest.raises(ValueError, match='Stale'):
            flow.run(folder, 'HEAD', repo=repo)
    (repo/flow.SPEC).write_text('{}')
    with pytest.raises(ValueError, match='Clean'):
        flow.run(folder, 'HEAD', repo=repo)


def test_missing_predecessor(checkout):
    repo, folder, head = checkout
    flow.run(folder, 'HEAD', head, reserve=2**62, repo=repo)
    (folder/'01.json').write_text('{}')
    with pytest.raises(ValueError, match='Missing receipt'):
        flow.run(folder, 'HEAD', repo=repo)


def test_recovery_requires_complete_unambiguous_receipts(checkout):
    repo, folder, head = checkout
    flow.run(folder, 'HEAD', head, repo=repo)
    receipt = folder/'00.json'
    raw = receipt.read_text()
    entry = json.loads(raw)
    task = folder/entry['attempt']/'context/task.json'
    original = task.read_bytes()
    task.unlink()
    receipt.write_text(json.dumps(dict(entry, result=None)))
    with pytest.raises(ValueError, match='receipt'):
        flow.run(folder, 'HEAD', repo=repo)
    missing = json.loads(raw)
    del missing['result']['files']['context/task.json']
    receipt.write_text(json.dumps(missing))
    with pytest.raises(ValueError, match='Incomplete context'):
        flow.run(folder, 'HEAD', repo=repo)
    task.write_bytes(original)
    receipt.write_text('{"result":null,' + raw[1:])
    with pytest.raises(ValueError, match='duplicate'):
        flow.run(folder, 'HEAD', repo=repo)
    receipt.write_text(raw)
    (folder/'identity.json').unlink()
    with pytest.raises(ValueError, match='identity'):
        flow.run(folder, 'HEAD', head, repo=repo)
    assert not (folder/'identity.json').exists()


@pytest.mark.parametrize('flavour', ['windows', 'posix'])
def test_context_manifest_keys_are_portable(flavour):
    from pathlib import PurePosixPath, PureWindowsPath

    folder = PureWindowsPath('C:/evidence/job') if flavour == 'windows' else PurePosixPath('/tmp/job')
    assert flow.artifact_key(folder, folder/'context'/'task.json') == 'context/task.json'
    with pytest.raises(ValueError):
        flow.artifact_key(folder, folder.parent/'other'/'task.json')


def test_checked_imports_are_private_and_never_mask_same_size_edits(tmp_path):
    import os
    original = tmp_path/'local_module.py'
    original.write_bytes(b'VALUE = 1\n')
    cache = flow.CheckedImports({original})
    assert cache.summary['files'] == 1
    stamp = original.stat().st_mtime_ns
    prefix = tmp_path/'new'
    def read():
        with cache.stage(prefix):
            return subprocess.check_output([sys.executable, '-B', '--check-hash-based-pycs', 'always',
                '-X', 'pycache_prefix='+str(prefix), '-c', 'import local_module;print(local_module.VALUE)'],
                cwd=tmp_path).strip()
    assert read() == b'1' and not prefix.exists()
    original.write_bytes(b'VALUE = 2\n')
    os.utime(original, ns=(stamp,stamp))
    assert read() == b'2' and not prefix.exists()
    prefix.mkdir()
    with pytest.raises(FileExistsError):
        read()
    assert prefix.is_dir()


def test_one_serial_group_checks_every_selector_and_reopens(checkout, monkeypatch):
    import myravant_position as checks
    repo, folder, _ = checkout
    monkeypatch.setattr(flow, 'SUBJECTS', {
        key: ('scripts/'+Path(filename).name, symbol)
        for key, (filename,symbol) in flow.SUBJECTS.items()})
    nodes = []
    for item in flow.a.read_json(repo/flow.SPEC)['criteria'][:-1]:
        source, _, symbol = item['target'].partition('::')
        test = symbol or 'test_example'
        (repo/source).write_text(f'def {test}(): assert True\n')
        nodes.append(source+'::'+test)
        filename, name = flow.SUBJECTS[item['id']]
        file = repo/filename
        if not file.exists():
            file.parent.mkdir(parents=True, exist_ok=True)
            file.write_text(f'def {name}(): pass\n')
    subprocess.run(['git','add','.'], cwd=repo, check=True)
    subprocess.run(['git','-c','user.name=Fixture','-c','user.email=test@example.invalid',
                    'commit','-qm','new targets'], cwd=repo, check=True)
    head = flow.a.dev.context(repo)['head']
    monkeypatch.setattr(flow, 'GROUP_INVENTORY', flow.fingerprint(sorted(nodes)))
    def run(**kw):
        return flow.together(folder, 'HEAD', repo=repo, **kw)
    assert run()['executed'] == 0
    assert run(head=head, reserve=2**62)['status'] == 'insufficient-space'
    result = run(head=head)
    assert result['completed'] == list(flow.SUBJECTS) and result['executed'] == 6
    assert result['next']['kind'] == 'manual' and not result['accepted']
    monkeypatch.setattr(checks,'invoke',lambda *a, **kw: pytest.fail('duplicated work'))
    with pytest.raises(ValueError, match='tip'):
        run(head=head)
    with pytest.raises(ValueError, match='tip'):
        run(expected_tip='0'*64)
    with pytest.raises(ValueError, match='group'):
        flow.run(folder, 'HEAD', head, repo=repo)
    assert run(expected_tip=result['tip']) == dict(result, executed=0)
    for path in [folder/'intent.json', folder/'ctx-2'/'definition.py.txt', folder/'run.log',
                 folder/'run.xml', folder/'run.selection.json', folder/'group.json']:
        original = path.read_bytes()
        path.write_bytes(original+b' ')
        with pytest.raises(ValueError):
            run(expected_tip=result['tip'])
        path.write_bytes(original)
    monkeypatch.setattr(flow,'GROUP_INVENTORY',flow.fingerprint(sorted(nodes[:-1])))
    with pytest.raises(ValueError, match='inventory'):
        run(expected_tip=result['tip'])
