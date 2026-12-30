"""Arithmetic controls only. These are never production measurements."""
from pathlib import Path
import sys
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]/'scripts'))
import myravant_measure as m


def example(categories=('test','test')):
    cases=[]; records=[]
    for i,cat in enumerate(categories):
        c=dict(id=i, category=cat, cluster=i, source='fixture', criteria='same', cache='cold', difficulty=1)
        cases.append(c)
        for arm,n in [('A',10),('B',2)]:
            records.append(dict(c, arm=arm, accepted=True, quality=True, evidence='fixture',
                                review='unit', window=[i*n,(i+1)*n], active=[[i*n,i*n+1]],
                                unit='measured_model_tokens', attempts=[dict(direct_work=n,meter='fixture')]))
    return dict(cases=cases,phase='pilot',work_unit='measured_model_tokens',
                amortized_overhead={'A':0,'B':1}),records


def test_amortization_wait_and_missing_data():
    plan,rows=example()
    x=m.summarize(plan,rows)
    assert x['active_multiplier']==1 and x['throughput_multiplier']==5
    assert x['net_reduction']==.75 and x['gross_reduction']==.8 and not x['certified']
    rows[1]['attempts'].append(dict(direct_work=None))
    assert m.summarize(plan,rows)['net_reduction'] is None
    rows[1]['attempts'][-1]=dict(direct_work=1,meter='fixture')
    rows[3]['accepted']=False
    result=m.summarize(plan,rows)
    assert result['candidate']['gross']==5 and not result['quality_gate']
    assert result['matched_pairs']==1 and result['bounds'] is None


def test_overlap_and_rejected_proxies():
    plan,rows=example()
    rows[2].update(window=[5,15],active=[[5,7]])
    assert m.summarize(plan,rows)['baseline']['elapsed']==15
    for altered in (rows[:-1],rows+rows[:1],[dict(rows[0],criteria='drift'),*rows[1:]]):
        with pytest.raises(ValueError):
            m.summarize(plan,altered)
    with pytest.raises(ValueError):
        m.summarize(dict(plan,work_unit='bytes'),rows)


def test_boundaries_and_clusters():
    plan,rows=example([k for k,n in m.MIX.items() for _ in range(n)])
    plan.update(phase='confirmatory',sampling='independent-serial-pairs')
    result=m.summarize(plan,rows)
    assert result['bounds']['throughput']==5 and result['workload_screen']
    assert not result['certified']
    plan['cases'][1]['cluster']=0
    for row in rows[2:4]:
        row['cluster']=0
    assert m.summarize(plan,rows)['bounds'] is None


def test_cli_protocol_and_output(tmp_path):
    import json
    import subprocess

    plan, rows = example()
    frozen, data, report = [tmp_path / name for name in ('plan', 'data', 'report')]
    frozen.write_bytes(json.dumps(plan).encode())
    data.write_bytes(json.dumps(rows).encode())
    command = [sys.executable, m.__file__, frozen, data, '--plan-sha256',
               m.a.digest(frozen.read_bytes()), '--output', report]
    subprocess.run(command, check=True)
    result = json.loads(report.read_bytes())
    assert result['observations_sha256'] == m.a.digest(data.read_bytes())
    assert not result['certified']
    report.unlink()
    frozen.write_bytes(frozen.read_bytes() + b' ')
    assert subprocess.run(command, capture_output=True).returncode != 0
    assert not report.exists()


def test_bad_input_and_unknowns():
    with pytest.raises(ValueError, match='duplicate JSON'):
        m.strict_json('{"accepted":false,"accepted":true}')
    plan, rows = example()
    plan['amortized_overhead']['B'] = None
    result = m.summarize(plan, rows)
    assert result['net_reduction'] is None and result['gross_reduction'] == .8
    for bad in (dict(quality=False), dict(accepted=False)):
        assert not m.summarize(plan, [dict(rows[0], **bad), *rows[1:]])['quality_gate']
    for bad in (dict(review=' '), dict(category='other'), dict(active=[[-1,1]]),
                dict(attempts=[dict(meter='', direct_work=0)])):
        with pytest.raises(ValueError):
            m.summarize(plan, [dict(rows[0], **bad), *rows[1:]])
