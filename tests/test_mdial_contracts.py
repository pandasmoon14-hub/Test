"""Cross-owner retrieval and authority checks, including real historical changes."""
import ast
from dataclasses import replace
from pathlib import Path
import sqlite3
import sys

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
import myravant_contracts as c
import myravant_index as idx
import myravant_patterns as patterns


def test_changed_bodies_not_comments_or_textual_copies():
    def features(text):
        return patterns.features(ast.parse(text).body[0])
    assert not features('def water():\n    """apply time transition"""\n    return 3')
    assert features('def f(x):\n    if x: return commit(water(x))')['roles'] == ['resource', 'transition']
    assert patterns.describe(b'def f(): return 2 # water') == patterns.describe(b'def f(): return 2')
    assert not patterns.describe(b'def f(): return 1\ndef f(): return 2')
    with pytest.raises(ValueError):
        patterns.history('HEAD')
    full = 'e5b1d23feb1b47cf7d8a1b7d426ededc8f639852'  # #562 after #560
    evidence = patterns.history(full, count=2)
    assert len(evidence['assignments']) == 2
    assert all(min(g['distinct'].values()) >= 2 for g in evidence['recurring'])
    assert c.select('structures', history=evidence)['selected']
    assert not c.select('structures', history=dict(evidence, revision='-n1'))['selected']
    evidence['observations'][0]['body'] = '0'*64
    bad = c.select('structures', history=evidence)
    assert not bad['selected'] and 'differs from Git' in bad['gaps'][0]
    assert not c.select('structures', history={'recurring': []})['selected']


def test_decision_scope():
    d = c.decisions()
    assert not d['permission_to_modify']
    rows = d['dispositions']
    assert rows['NCD-DEC-635 ACQ-01B conditional']['superseded_by'] == 'NCD-DEC-636'
    assert rows['NCD-DEC-635 INT-01A']['superseded_by'] is None
    assert rows['NCD-DEC-636 ACQ-01A']['contract_sha256'] == rows['NCD-DEC-635 INT-01A']['contract_sha256']


def test_live_contract_set_and_reuse_dimensions():
    assert c.lock_inputs() == c.a.read_json(c.a.ROOT/c.LOCK)['files']
    for key, profile in c.BY_KEY.items():
        match = c.select(key)
        assert match['selected'] and not match['permission_to_modify'], match
        fields = match['interface']['semantics']
        assert match['reuse']['outcome'] == 'reuse'
        def compare(**changes):
            return c.assess(fields, dict(fields, **changes), profile=profile)
        assert compare(inputs=['command', profile.command])['outcome'] == 'adapt'
        assert compare(outputs=[fields['outputs'], 'restore comparison'])['outcome'] == 'extend'
        for name in fields:
            assert compare(**{name: None})['outcome'] == 'escalate'
            result = compare(**{name: 'mismatch'})
            assert result['outcome'] == ('escalate' if name in ('owner', 'authority', 'history') else 'reject')
            assert list(result['differences']) == [name]
    surface = c.select('surface-water')['interface']
    water = c.select('water')['interface']
    assert surface['signature'] == water['signature']
    result = c.assess(water['semantics'], surface['semantics'], profile=c.BY_KEY['water'])
    assert not result['permission_to_modify'] and result['outcome'] == 'escalate'
    assert {'state', 'time', 'persistence'} <= result['differences'].keys()


def test_selection_refuses_drift(monkeypatch):
    p = c.BY_KEY['material']
    def change(**kw):
        return (replace(p, **kw), *c.PROFILES[1:])
    for overrides in [dict(version=True), dict(version=2), dict(decision='#544'),
                      dict(profiles=change(deprecated=True)), dict(profiles=change(requires=('#548',))),
                      dict(profiles=change(method='unbound')), dict(profiles=change(owner='RT-009')),
                      dict(profiles=(*c.PROFILES, p)), dict(profiles=change(signature='()')),
                      dict(profiles=change(requires=('#999',))),
                      dict(profiles=(p, replace(c.PROFILES[1], supersedes=(p.decision,)), *c.PROFILES[2:]))]:
        d = c.select('material', **overrides)
        assert not d['selected'] and d['gaps'], overrides
    with monkeypatch.context() as patch:
        patch.delitem(c.BINDING_CLASSES, p.locality)
        assert not c.select('structures')['selected']
    old = c.a.read_json(c.a.ROOT/c.LOCK)
    old['files'][p.contract] = '0'*64
    monkeypatch.setattr(c.a, 'read_json', lambda _: old)
    assert c.select('structures')['gaps'] == ['Stale contract or provider: ' + p.contract]


def test_imports_and_index_use_one_parse_and_upgrade_prior_schema(tmp_path, monkeypatch):
    from tests.test_mdial_selection import fixture
    repo = fixture(tmp_path)
    with sqlite3.connect(tmp_path/'syntax.sqlite') as db:
        db.execute('CREATE TABLE facts(key TEXT PRIMARY KEY, payload BLOB, checksum TEXT)')
    db.close()
    calls = []
    parse = ast.parse
    def count(source, *args, **kwargs):
        calls.append(len(source))
        return parse(source, *args, **kwargs)
    with monkeypatch.context() as patch:
        patch.setattr(ast, 'parse', count)
        first = idx.inventory(tmp_path, repo)
        second = idx.inventory(tmp_path, repo)
    assert len(calls) == 1 and not second['parsed']
    assert first['edges'] == c.a.import_graph(repo, c.a.tracked(repo))[0]
    assert second['indexed'] == first['indexed']
    with sqlite3.connect(tmp_path/'syntax.sqlite') as db:
        db.execute("UPDATE facts SET imports = x'02'")
    db.close()
    assert idx.inventory(tmp_path, repo)['parsed'] == ['tests/test_cases.py']
