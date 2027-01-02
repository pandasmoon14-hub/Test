"""Synthetic arithmetic and custody controls only. These are never production observations."""
from pathlib import Path
import sys

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
import myravant_study as study
from tests.test_mdial_measure import example

encode = study.a.encoded
digest = study.a.digest


def make(folder, phase='pilot'):
    def add(data):
        raw = encode(data)
        key = digest(raw)
        if not (folder/key).exists():
            (folder/key).write_bytes(raw)
        return key
    plan = study.template(phase)
    plan.update(model=add('fake model'), policy=add('unit test'), work_unit='measured_model_tokens')
    for case in plan['cases']:
        case.update(source=add('source'), assignment=add(['case',case['id']]), difficulty='matched',
                    cluster='cluster-'+str(case['id']), criteria=add('rule'))
    for arm in 'AB':
        plan['allocation'][arm] = dict(implementation=[1,2],maintenance=[1,1])
    pin = digest(encode(plan))
    exposure = add(dict(protocol=pin, reviewer='dummy', raw=add('control'), ids=[], clusters=[]))
    ledger = dict(protocol=pin, exposure=exposure, costs={}, runs=[])
    for arm in 'AB':
        ledger['costs'][arm] = {}
        for charge in study.COSTS:
            ledger['costs'][arm][charge] = add(dict(protocol=pin, arm=arm, raw=add([arm,charge]),
                receipt=arm+charge, work=0 if arm=='A' else 2, seconds=0 if arm=='A' else 4,
                outside_windows=True, unit=plan['work_unit'], **{'class':charge}))
    stamp = 10
    for case in plan['cases']:
        i = case['id']
        for arm in case['order']:
            receipt = arm+str(i)
            duration = 10 if arm=='A' else 2
            event = dict.fromkeys(study.OTHER)
            usage = dict(direct_work=duration, receipt=receipt, unit=plan['work_unit'])
            meter = add(dict(usage, model=plan['model'], raw=add(['meter',receipt])))
            event.update(**usage, protocol=pin, raw=add(['step',receipt]), arm=arm, id=i, attempt=1,
                         start=(i-1)*duration, end=i*duration, phase='implementation', outcome='success',
                         meter=meter, context_bytes=1)
            review = dict(protocol=pin, id=i, arm=arm, evidence=add(['result',receipt]), quality=True,
                          accepted=True, criteria=case['criteria'])
            proof = add(dict(review, reviewer='dummy', raw=add(['proof',receipt])))
            ledger['runs'].append(add(dict(review, model=plan['model'], source=case['source'], review=proof,
                                          assignment=case['assignment'], events=[add(event)], started_at=stamp)))
            stamp += duration
    return plan, ledger, add


def test_custody_and_aggregation(tmp_path):
    plan, ledger, add = make(tmp_path)
    def data():
        p = encode(plan)
        l = encode(ledger)
        return p, digest(p), l, digest(l), tmp_path
    result = study.analyze(*data())
    assert not result['authenticated'] and not result['certified']
    assert result['analysis']['gross_reduction'] == .8
    assert result['analysis']['net_reduction'] == 1-19/80
    assert result['analysis']['net_throughput_multiplier'] == pytest.approx(80/22)
    assert result['totals']['B']['totals']['context_bytes'] == 8
    assert result['totals']['B']['totals']['subscription_units'] is None
    assert result == study.reopen(encode(result), *data())
    result['analysis']['baseline']['gross'] = 9999
    with pytest.raises(ValueError, match='aggregates'):
        study.reopen(encode(result), *data())
    def read(key):
        return study.a.read_json(tmp_path/key)
    key = ledger['runs'][0]
    baseline = read(key)
    event = read(baseline['events'][0])
    for modified in [dict(baseline, model=add('other')), dict(baseline, quality=False),
                     dict(baseline, events=[]), dict(baseline, source=add('new source')),
                     dict(baseline, started_at=1000), dict(baseline, accepted=1)]:
        ledger['runs'][0] = add(modified)
        with pytest.raises(ValueError):
            study.analyze(*data())
    for changed in [dict(direct_work=1), dict(attempt=2), dict(end=9), dict(unit='bytes'),
                    dict(receipt='Amaintenance'), dict(direct_work=True), dict(estimated_work=0),
                    dict(subscription_units=0), dict(outcome='rejected'), dict(phase='wait')]:
        ledger['runs'][0] = add(dict(baseline, events=[add(dict(event, **changed))]))
        with pytest.raises(ValueError):
            study.analyze(*data())
    ledger['runs'][0] = key
    second = read(ledger['runs'][1])
    event2 = read(second['events'][0])
    meter2 = read(event2['meter'])
    saved = ledger['runs'][1]
    ledger['runs'][1] = add(dict(second, events=[add(dict(event2,
        meter=add(dict(meter2, raw=read(event['meter'])['raw']))))]))
    with pytest.raises(ValueError, match='Duplicate raw meter'):
        study.analyze(*data())
    ledger['runs'][1] = saved
    ledger['runs'].reverse()
    with pytest.raises(ValueError):
        study.analyze(*data())
    ledger['runs'].reverse()
    assert study.analyze(*data())['receipts'] == 20
    (tmp_path/event['raw']).write_bytes(b'altered')
    with pytest.raises(ValueError, match='Changed external bytes'):
        study.analyze(*data())


def test_existing_arithmetic_legacy_ids_and_missing_receipts():
    plan, rows = example()
    rows[0]['id'] = False
    with pytest.raises(ValueError):
        study.measure.summarize(plan, rows)
    rows[0]['id'] = 0
    rows[0]['attempts'][0]['receipt'] = 'same'
    with pytest.raises(ValueError, match='receipt'):
        study.measure.summarize(plan, rows)
    for r in rows:
        r['attempts'][0]['receipt'] = 'same'
    with pytest.raises(ValueError, match='receipt'):
        study.measure.summarize(plan, rows)
    for token in ('NaN','Infinity','-Infinity'):
        with pytest.raises(ValueError):
            study.measure.strict_json(token)
    plan, rows = example()
    rows[0]['accepted'] = False
    result = study.measure.summarize(plan, rows, wall_overhead={'A':0,'B':1})
    assert result['throughput_multiplier'] is result['active_multiplier'] is None
    assert result['net_throughput_multiplier'] is None


def test_keep_failed_charges_and_missing_direct_work(tmp_path):
    plan, ledger, add = make(tmp_path)
    def read(key):
        return study.a.read_json(tmp_path/key)
    def observe():
        p, l = encode(plan), encode(ledger)
        return study.analyze(p, digest(p), l, digest(l), tmp_path)
    original = read(ledger['runs'][0])
    step = read(original['events'][0])
    retry = dict(step, attempt=2, phase='rework', start=3)
    prior = dict(step, raw=add('failed log'), receipt='prior', outcome='failed', end=3,
                 meter=None, direct_work=None)
    ledger['runs'][0] = add(dict(original, events=[add(dict(step, end=3)),
        add(dict(prior, attempt=2, start=3, end=10))]))
    with pytest.raises(ValueError, match='final work'):
        observe()
    ledger['runs'][0] = add(dict(original, events=[add(prior),add(retry)]))
    result = observe()
    assert result['totals']['A']['outcomes']['failed'] == 1
    assert result['totals']['A']['rework_seconds'] == 7
    assert result['analysis']['gross_reduction'] is result['analysis']['net_reduction'] is None
    item = read(ledger['costs']['A']['maintenance'])
    ledger['costs']['A']['maintenance'] = add(dict(item, seconds=None))
    assert observe()['analysis']['net_throughput_multiplier'] is None
    ledger['costs']['A']['maintenance'] = add(dict(item, outside_windows=False))
    with pytest.raises(ValueError):
        observe()


def test_frozen_slots_exposure_and_uncertainty(tmp_path):
    plan, ledger, add = make(tmp_path, 'confirmatory')
    assert len(plan['cases']) == 40
    def run():
        p, l = encode(plan), encode(ledger)
        return study.analyze(p, digest(p), l, digest(l), tmp_path)
    result = run()['analysis']
    assert result['bounds']['throughput'] == 5
    assert result['threshold_screen'] == {'3':True,'4':True,'5':True}
    assert result['net_threshold_screen'] == {'3':True,'4':True,'5':False}
    exposure = study.a.read_json(tmp_path/ledger['exposure'])
    ledger['exposure'] = add(dict(exposure, clusters=['cluster-2']))
    with pytest.raises(ValueError, match='leakage'):
        run()
    plan['cases'][0]['order']='BA'
    with pytest.raises(ValueError):
        study.verify_design(plan, study.Objects(tmp_path))
