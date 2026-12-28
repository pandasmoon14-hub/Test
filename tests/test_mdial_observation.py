from pathlib import Path
import sys
import pytest
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'scripts'))
import myravant_measure as m


def test_measurement_boundary():
    plan = dict(cases=[dict(id='q',cluster='same')],phase='confirmatory',work_unit=None)
    pin = m.a.digest(m.a.encoded(plan))
    events = [dict(id='q',arm='A',receipt=str(i),phase=p,start=i,end=i+1,direct_work=None)
              for i,p in enumerate(('discovery','wait','rework','review'))]
    def run(**kwargs):
        kwargs.setdefault('exposed',set())
        return m.observation(m.a.encoded(plan),pin,'q','A',events,
                             dict(accepted=False,quality=False,evidence='failed',review='reviewed'),**kwargs)
    row = run()
    assert row['window']==[0,4] and len(row['active'])==3
    assert row['phase_seconds']['rework']==1 and not row['accepted']
    with pytest.raises(ValueError):
        run(exposed={'same'})
    for field,value in [('direct_work',2),('start',0),('receipt','0'),('arm','B')]:
        original = events[2][field]
        events[2][field] = value
        with pytest.raises(ValueError):
            run()
        events[2][field] = original
    plan['phase']='pilot'
    with pytest.raises(ValueError):
        run()
