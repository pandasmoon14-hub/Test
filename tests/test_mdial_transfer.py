"""Private import controls. Constructed records cannot establish live inventory counts."""
from pathlib import Path
import sys

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
import myravant_transfer as transfer


def test_incomplete_or_reused_journey(tmp_path):
    with pytest.raises(ValueError):
        transfer.reconcile(tmp_path, {})
    with pytest.raises(ValueError):
        transfer.reconcile(tmp_path, dict.fromkeys(transfer.GOALS, 'a'*64))


def test_private_supplement_control(tmp_path):
    a = transfer.a
    # Other suite workers publish installed reports into the CI checkout.
    # Use the same commit in isolation, keeping inventory's clean-source gate.
    head = a.dev.context()['head']
    repo = tmp_path/'source'
    a.dev.git(a.ROOT, 'clone', '--quiet', '--no-hardlinks', '--no-checkout', '.', str(repo))
    a.dev.git(repo, 'checkout', '--quiet', '--detach', head)
    obj = tmp_path/'objects'
    obj.mkdir()
    data = b'synthetic evidence'
    other = a.digest(data)
    (obj/other).write_bytes(data)
    register = dict(version='38.1', scope='test', families=[
        dict(id=f'M{i:02}', title='family', source='test', decisions='', exit='unknown',
             transfer='', action='', readers=[], cases=[]) for i in range(1,73)],
        practices=[dict(id=f'P{i:03}', title='practice', source='test', family='M01',
                        decision='', probe='unknown', limit='') for i in range(1,121)],
        cases=[dict(id='case', mapped=['M01','M02'])])
    path = tmp_path/'snapshot'
    path.write_bytes(a.encoded(register))
    sha = a.digest(path.read_bytes())
    extra = {k:[dict(id=str(i), title=k, record=other) for i in range(n)]
             for k,n in [('journeys',7),('extraordinary',2),('experimental',1)]}
    lead = 'NCD-DEC-659'
    groups = {k:register[k] for k in ('families','practices','cases')}
    groups.update(extra, stages=[dict(id='S'+str(i)) for i in range(1,6)])
    mapping = {group+'/'+item['id']:dict(decisions=[lead], files={}, profiles=[], criteria=None,
                                        reviews={}) for group,items in groups.items() for item in items}
    for k,v in mapping.items():
        if k.startswith('families/'):
            v['requirements'] = dict.fromkeys(['E1','E2','E3','E4','E5'])
    supplement = dict(version=1, as_of='2026-12-20', reviewer='test', register=sha, ledger=other,
                      head=head, decisions=[dict(id=lead, record=other, superseded_by=None)], **extra,
                      stages=[k for k,_ in transfer.review.STAGES],
                      mapping=mapping, counts={k:len(v) for k,v in groups.items()})
    scope = tmp_path/'test'
    def run(pin=None):
        raw = a.encoded(supplement)
        scope.write_bytes(raw)
        return transfer.inventory(path, sha, scope, pin or a.digest(raw), obj, repo=repo)
    result = run()
    assert result['head'] == head
    assert len(result['rows']) == len(mapping)
    assert all(r['axes']['implemented'] is None for r in result['rows'].values())
    report = repo/'actor-assessor.json'
    report.write_bytes(b'{}')
    with pytest.raises(ValueError, match='Clean source required'):
        run()
    report.unlink()
    supplement['head'] = '0'*40
    with pytest.raises(ValueError, match='Unreviewed source or revision'):
        run()
    supplement['head'] = head
    with pytest.raises(ValueError):
        run('e'*64)
    row = mapping['families/M01']
    row['profiles'] = ['material']
    assert run()['rows']['families/M01']['axes']['player_visible'] is None
    row['reviews']['independent_review'] = other
    with pytest.raises(ValueError):
        run()
    row['reviews'].clear()
    for name, fault in [('decisions',['unknown']), ('profiles',['unknown']), ('requirements',{})]:
        previous = row[name]
        row[name] = fault
        with pytest.raises(ValueError):
            run()
        row[name] = previous
    supplement['decisions'][0]['superseded_by'] = lead
    with pytest.raises(ValueError):
        run()
    supplement['decisions'][0]['superseded_by'] = None
    del mapping['cases/case']
    with pytest.raises(ValueError):
        run()
