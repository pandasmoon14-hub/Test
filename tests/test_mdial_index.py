from pathlib import Path
import sqlite3
import subprocess
import sys
import pytest
sys.path.insert(0, str(Path(__file__).resolve().parents[1]/'scripts'))
import myravant_index as idx


def test_graph_and_register():
    r = idx.register()
    assert len(r['order']) == 28
    assert sum('IMPLEMENTED' in x['scope'] for x in r['obligations'].values()) == 4
    assert all(not x['missing'] for x in r['obligations'].values())


def test_delta(tmp_path):
    repo = tmp_path/'repo'
    repo.mkdir()
    def git(*args):
        subprocess.run(['git','-c','user.name=Fixture','-c','user.email=x@example.org',*args],
                       check=True, cwd=repo, capture_output=True)
    git('init')
    catalog = repo/idx.a.CATALOG
    catalog.parent.mkdir(parents=True)
    catalog.write_text('{"routes":[]}')
    f = repo/'scripts/a.py'
    f.parent.mkdir()
    f.write_text('class B(A):\n def run(self): self.x = restore()\n')
    t = repo/'tests/test_b.py'
    t.parent.mkdir()
    t.write_text('import scripts.a\n')
    git('add','.')
    git('commit','-m','start')
    cache = tmp_path/'index'
    def load():
        return idx.inventory(cache,repo)
    first = load()
    assert len(first['parsed']) == 2 and not load()['parsed']
    def query(op):
        return idx.query(first,op,'scripts/a.py',repo=repo)
    assert query('get_task_context')['tests'] == ['tests/test_b.py']
    assert query('get_state_writers')['matches'][0][-1]=='x'
    assert query('get_persistence_impact')['total']==1
    requests = [dict(operation='find_symbol'), dict(operation='find_references', symbol='restore'),
                dict(operation='get_persistence_impact', path='scripts/a.py'),
                dict(operation='get_state_writers', path='tests/test_b.py')]
    assert idx.query_many(first, requests, repo=repo, limit=1) == [
        idx.query(first, repo=repo, limit=1, **r) for r in requests]
    for group in ([], requests*17, [dict(operation='find_references', expand=True)]):
        with pytest.raises(ValueError):
            idx.query_many(first, group, repo=repo)
    # A valid tuple under the wrong source key must miss only that row.
    with sqlite3.connect(cache/'syntax.sqlite') as db:
        keys = [r[0] for r in db.execute('SELECT key FROM facts ORDER BY key')]
        db.execute('UPDATE facts SET (payload, imports, checksum) = '
                   '(SELECT payload, imports, checksum FROM facts WHERE key=?) WHERE key=?', keys)
    db.close()
    repaired = load()
    assert len(repaired['parsed']) == 1
    assert repaired['indexed'] == first['indexed'] and repaired['edges'] == first['edges']
    assert not load()['parsed']
    with sqlite3.connect(cache/'syntax.sqlite') as db:
        db.execute("UPDATE facts SET payload=x'01'")
    db.close()
    assert load()['indexed']==first['indexed']
    f.write_text('x = 4\n')
    with pytest.raises(ValueError):
        idx.query_many(first, requests, repo=repo)
    with pytest.raises(ValueError):
        query('find_symbol')
    git('commit','-am','edit')
    assert load()['parsed']==['scripts/a.py']
    git('mv','scripts/a.py','scripts/c.py')
    git('commit','-m','move')
    assert not load()['edges'] and not load()['parsed']
    git('rm','scripts/c.py')
    git('commit','-m','delete')
    assert load()['indexed']==idx.inventory(tmp_path/'fresh',repo)['indexed']


def test_retains_only_current_syntax(tmp_path):
    from tests.test_mdial_selection import fixture, FILE
    repo = fixture(tmp_path)
    cache = tmp_path/'index'
    idx.inventory(cache, repo)
    with (repo/FILE).open('a') as stream:
        stream.write('# changed source\n')
    idx.a.dev.git(repo, '-c', 'user.name=Fixture', '-c', 'user.email=test@example.invalid',
                  'commit', '-qam', 'edit')
    latest = idx.inventory(cache, repo)
    assert latest == idx.inventory(tmp_path/'fresh', repo)
    assert not idx.inventory(cache, repo)['parsed']
    with sqlite3.connect(cache/'syntax.sqlite') as db:
        rows = db.execute('SELECT key FROM facts').fetchall()
    db.close()
    assert len(rows) == 1 and rows[0][0].endswith(latest['hashes'][FILE])


def test_damaged_database_uses_fresh_syntax_without_overwriting(tmp_path):
    from tests.test_mdial_selection import fixture, FILE
    repo = fixture(tmp_path)
    cache = tmp_path/'index'
    cache.mkdir()
    damaged = cache/'syntax.sqlite'
    damaged.write_bytes(b'not a sqlite file')
    fresh = idx.inventory(tmp_path/'fresh', repo)
    with pytest.warns(RuntimeWarning, match='damaged'):
        observed = idx.inventory(cache, repo)
    assert observed == fresh and observed['parsed'] == [FILE]
    assert damaged.read_bytes() == b'not a sqlite file'
    (repo/FILE).write_bytes(b'')
    with pytest.raises(ValueError, match='Clean tracked snapshot'):
        idx.inventory(cache, repo)


def test_changed_source_rolls_back_index_publication(tmp_path, monkeypatch):
    from tests.test_mdial_selection import fixture, FILE
    repo = fixture(tmp_path)
    cache = tmp_path/'index'
    idx.inventory(cache, repo)
    def stored():
        with sqlite3.connect(cache/'syntax.sqlite') as db:
            rows = db.execute('SELECT * FROM facts ORDER BY key').fetchall()
        db.close()
        return rows
    initial = stored()
    with (repo/FILE).open('a') as stream:
        stream.write('# second version\n')
    idx.a.dev.git(repo, '-c', 'user.name=Fixture', '-c', 'user.email=test@example.invalid',
                  'commit', '-qam', 'edit')
    link = idx.a.link_imports
    def drift(*args):
        (repo/FILE).write_bytes(b'')
        return link(*args)
    monkeypatch.setattr(idx.a, 'link_imports', drift)
    with pytest.raises(ValueError, match='Source changed'):
        idx.inventory(cache, repo)
    assert stored() == initial
