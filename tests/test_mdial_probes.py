from pathlib import Path
import sys
import pytest

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'scripts'))
import myravant_probes as probes
from myravant_reduce import reduce_record


@pytest.mark.parametrize('key',['water','material','time'])
def test_generated_contract(tmp_path,key):
    code, manifest = probes.compile_probe(key)
    pin = probes.a.digest(probes.a.encoded(manifest))
    def repair(**kwargs):
        return probes.repair(key,tmp_path,pin,**kwargs)
    target = tmp_path/'probe.py'
    assert repair()['patch'] and not target.exists()
    assert repair(apply=True)['applied']
    assert not repair(apply=True)['patch']
    assert target.read_bytes() == code
    ns = {}
    exec(compile(target.read_bytes(),str(target),'exec'),ns)
    if key=='water':
        from tests.test_mdial_water import setup_yard
        app = setup_yard(tmp_path/'water.json')
        app.water('scrub','sorting board','cleaning brush')
    elif key=='material':
        from tests.test_play_material import app as start, go, put
        app = start(tmp_path)
        go(app,'east','east')
        put(app,'screen cloth','document box')
        assert not list(ns['observe'](app))[0]['changed']
        app.pickup('screen cord')
    else:
        from tests.test_play_tarrow_time import app as start
        app = start(tmp_path)
    rows = list(ns['observe'](app))
    assert len(rows)==(3 if key=='time' else 1)
    assert all(x['changed'] and x['after']==x['restored'] for x in rows)
    assert all(x['after']==y['before'] for x,y in zip(rows,rows[1:]))
    if key!='time':
        assert not list(ns['observe'](app))[0]['changed']
    assert repair(rollback=True,apply=True)['applied'] and not target.exists()
    target.write_text('manual')
    with pytest.raises(ValueError):
        repair(apply=True)


def test_reduction():
    sequence = iter(["a","b"])
    def classify(x):
        if not x.get('events'):
            return 'other property'
        if sum(x['events'])>=4:
            return 'tick:lost prefix'
    args = dict(revision='a'*40,command='pytest -k test_reduction')
    r = reduce_record(dict(events=[0,8,1],irrelevant=True),classify,**args)
    assert r['reduced']==dict(events=[4]) and r['rejected']==['other property']
    with pytest.raises(TimeoutError):
        reduce_record(r['original'],classify,limit=4,**args)
    with pytest.raises(ValueError):
        reduce_record([],lambda x:next(sequence),**args)


def test_repair_requires_explicit_booleans(tmp_path):
    raw, manifest = probes.compile_probe('water')
    pin = probes.a.digest(probes.a.encoded(manifest))
    path = tmp_path/'probe.py'
    for flags in (dict(apply='False'), dict(apply=1), dict(apply=True, rollback=0)):
        with pytest.raises(ValueError, match='boolean'):
            probes.repair('water', tmp_path, pin, **flags)
        assert not path.exists()
    path.write_bytes(raw)
    for flags in (dict(apply='False', rollback=True), dict(apply=True, rollback=1)):
        with pytest.raises(ValueError, match='boolean'):
            probes.repair('water', tmp_path, pin, **flags)
        assert path.read_bytes() == raw
