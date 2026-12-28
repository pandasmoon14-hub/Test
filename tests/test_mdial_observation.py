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


def phase_pair():
    from tests.test_mdial_measure import example
    plan, original = example(('test',))
    raw = m.a.encoded(plan)
    rows = []
    for source in original:
        arm = source['arm']
        events = [dict(id=0, arm=arm, receipt=arm+'-active', phase='implementation',
                       start=0, end=2, direct_work=source['attempts'][0]['direct_work'],
                       unit=source['unit'], meter='test'),
                  dict(id=0, arm=arm, receipt=arm+'-wait', phase='wait',
                       start=2, end=3, direct_work=None)]
        disposition = {k:source[k] for k in ('accepted','quality','review','evidence')}
        rows.append(m.observation(raw, m.a.digest(raw), 0, arm, events, disposition))
    return plan, rows


@pytest.mark.parametrize('fault', ['duplicate', 'cost', 'clock', 'wait_total', 'meter'])
def test_reject_inconsistent_phase_evidence(fault):
    plan, rows = phase_pair()
    assert m.summarize(plan, rows)['gross_reduction'] == .8
    if fault == 'duplicate':
        rows[1]['attempts'][0]['receipt'] = 'A-active'
    elif fault == 'cost':
        plan['amortized_overhead']['B'] = 0
    elif fault == 'clock':
        rows[1]['window'][1] = 5
    elif fault == 'wait_total':
        rows[1]['phase_seconds']['wait'] = 8
    else:
        rows[1]['attempts'][0]['direct_work'] = 0
    with pytest.raises(ValueError):
        m.summarize(plan, rows)


def test_phase_wait_receipts_unique_across_arms():
    plan, rows = phase_pair()
    rows[1]['events'][1]['receipt'] = 'A-wait'
    with pytest.raises(ValueError, match='reused'):
        m.summarize(plan, rows)


def test_phase_roundtrip_and_missing_events():
    plan, rows = phase_pair()
    copy = m.strict_json(m.a.encoded(rows))
    assert m.summarize(plan, copy)['baseline']['external_or_idle'] == 1
    del copy[1]['events']
    with pytest.raises(ValueError, match='incomplete'):
        m.summarize(plan, copy)
