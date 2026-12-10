"""Cycle 03 detached acceptance oracle, NOT Myravant runtime or new law.

Inputs called 'qualified' are fixture stipulations representing receipts that
real semantic owners must produce. No general clock, physics, sensing, RNG,
consent, resource owner or production schema is implemented here. Decimal-like
quantities are exact fractions; JSON stores them as strings. The fixture's
round length is not a native law. Rejected inputs have no state mutation.
Sources: DEC511/530/593, CONT822, DEC599, DEC306 CONT809-811, DEC590/592,
DEC447/601/631. Native integration remains separately authorized.
"""
import copy
import json
import unittest
from fractions import Fraction as Q
from pathlib import Path

PROFILE = 'cycle03-detached-v1'
CRITERIA = {'familiar', 'cutoff', 'changed_view'}
BANDS = {'low', 'high'}

class Refusal(ValueError):
    pass

def need(cond, reason):
    if not cond:
        raise Refusal(reason)

def canon(x):
    return json.dumps(x, sort_keys=True, separators=(',', ':'))

def resolve(attribute, skill, resistance, roll=None, *, known=None, eligible=True, root=False):
    if not eligible:
        return {'outcome':'unqualified', 'draw':None}
    if known is not None:
        return {'outcome':'success' if known else 'failure', 'draw':None}
    need(type(roll) is int and 1 <= roll <= 100, 'missing authoritative draw')
    c = Q(attribute)/2 if root else Q(attribute)/4+Q(skill)/2
    margin = 50+c-Q(resistance)-roll
    return {'outcome':'success' if margin >= 0 else 'failure', 'draw':roll,
            'target':str(50+c-Q(resistance)), 'margin':str(margin)}

class Journal:
    def __init__(self, actors, *, round_seconds=4):
        self.genesis = {'profile':PROFILE, 'round_seconds':round_seconds, 'actors':copy.deepcopy(actors)}
        self.s = {'actors':copy.deepcopy(actors), 'pools':{}, 'links':{}, 'panels':{}, 'root':{}, 'checks':{}, 'last_at':0}
        self.events = []
        self.ids = {}
    def dump(self):
        return canon({'genesis':self.genesis,'events':self.events,'state':self.s})
    @classmethod
    def restore(cls, data, expected_profile=PROFILE):
        x=json.loads(data); g=x['genesis']; need(g['profile']==expected_profile==PROFILE,'incompatible profile')
        j=cls(g['actors'],round_seconds=g['round_seconds'])
        for e in x['events']: j.apply(**e)
        need(canon(j.s)==canon(x['state']),'state does not match journal')
        return j
    def apply(self, eid, at, op, **d):
        e={'eid':eid,'at':at,'op':op,**d}
        if eid in self.ids:
            need(canon(self.ids[eid])==canon(e),'conflicting retry')
            return False
        need(type(at) is int and at>=self.s['last_at'],'nonmonotonic boundary')
        old=self.s; self.s=copy.deepcopy(old)
        try:
            self._reduce(eid,at,op,d)
            self.s['last_at']=at
        except Exception:
            self.s=old; raise
        self.events.append(e); self.ids[eid]=e
        return True
    def pool(self,pid):
        p=self.s['pools'][pid]; need(p['type']=='B0','not compatible B0'); return p
    def available(self,pid):
        p=self.pool(pid); return Q(p['reserve'])-sum(map(Q,p['held'].values()),Q(0))
    def pay(self,pid,actor,amount,hold=None,*,release_test=False):
        p=self.pool(pid); n=Q(amount)
        need(p['owner']==actor and p['active'] and (p['release_qualified'] or release_test) and n>=0,'payer/source incompatible')
        if hold is None: need(self.available(pid)>=n,'insufficient unreserved B0')
        else:
            need(hold in p['held'] and Q(p['held'][hold])==n,'reservation mismatch')
            del p['held'][hold]
        p['reserve']=str(Q(p['reserve'])-n)
    def _reduce(self,eid,at,op,d):
        a=self.s['actors']; pools=self.s['pools']; links=self.s['links']; panels=self.s['panels']; roots=self.s['root']
        actor=d.get('actor'); p=d.get('pool'); r=self.genesis['round_seconds']
        if op=='form':
            need(p not in pools and d['qualified'],'formation not admitted')
            need(sum(x['owner']==actor for x in pools.values())+a[actor].get('other_wells',0)<3,'fourth retained well')
            pools[p]={'owner':actor,'type':'B0','formed_seconds':0,'material':'0','active':False,'release_qualified':False,'G':100,'K':100,'reserve':'0','held':{},'supply_end':at,'work_end':at}
        elif op=='growth':
            x=self.pool(p); dt=d['seconds']; need(not x['active'] and d['qualified'] and dt>0 and at-dt>=x['work_end'],'invalid growth receipt')
            total=x['formed_seconds']+dt; need(total<=48*3600,'formation exceeds profile')
            material=Q(dt,14400) # 3g/12h, 6g/24h, 3g/12h
            need(Q(a[actor]['growth_g'])>=material and x['owner']==actor,'insufficient actual material')
            a[actor]['growth_g']=str(Q(a[actor]['growth_g'])-material); x['material']=str(Q(x['material'])+material); x['formed_seconds']=total; x['work_end']=at
            if total==48*3600: x['active']=True; x['supply_end']=at
        elif op=='supply':
            x=self.pool(p); start=d['start']; need(x['active'] and x['owner']==actor and start>=x['supply_end'] and at>=start,'duplicate/invalid supply interval')
            mode=d['mode']; need(mode in ('ordinary','quiet','blocked'),'unknown supply mode')
            # Actual qualified support is a fixture input, not inferred from elapsed time.
            need(mode=='blocked' or d['qualified'],'no supported recovery')
            rate={'ordinary':2,'quiet':25,'blocked':0}[mode]
            x['reserve']=str(min(Q(min(x['G'],x['K'])),Q(x['reserve'])+Q(rate*(at-start),3600))); x['supply_end']=at
        elif op=='reserve':
            x=self.pool(p); n=Q(d['amount']); need(x['owner']==actor and x['active'] and x['release_qualified'] and n>0 and d['hold'] not in x['held'] and self.available(p)>=n,'reservation refused')
            x['held'][d['hold']]=str(n)
        elif op=='cancel_hold':
            x=self.pool(p); need(x['owner']==actor and d['hold'] in x['held'],'no reservation'); del x['held'][d['hold']]
        elif op=='settle': self.pay(p,actor,d['amount'],d.get('hold'))
        elif op=='release_test':
            self.pay(p,actor,1,release_test=True); self.pool(p)['release_qualified']=self.pool(p)['release_qualified'] or bool(d['demonstrated'])
        elif op=='attribute':
            x=self.pool(p); need(x['owner']==actor and d['earned_receipt'] and 100<=d['G']<=160 and d['G']>=x['G'],'no applicable attained attribute')
            x['G']=d['G']
        elif op=='wall_growth':
            x=self.pool(p); need(x['owner']==actor and d['qualified'] and d['seconds']==21600 and at-21600>=x['work_end'] and x['K']+20<=160 and Q(a[actor]['growth_g'])>=1,'wall work unavailable')
            a[actor]['growth_g']=str(Q(a[actor]['growth_g'])-1); x['K']+=20; x['work_end']=at
        elif op=='transfer':
            dst=self.pool(d['to']); src=self.pool(p); need(p!=d['to'] and src['owner']==actor and src['active'] and dst['active'] and d['qualified'],'transfer path not qualified')
            n=min(Q(10),Q(d['requested']),self.available(p),Q(min(dst['G'],dst['K']))-Q(dst['reserve'])); need(n>=0,'negative transfer')
            self.pay(p,actor,n); dst['reserve']=str(Q(dst['reserve'])+n)
        elif op=='fit':
            # Stipulated receipt from actual asset/embodiment owner; no invented fitting mechanics.
            need(d['qualified'] and d['seconds']==28800 and d['blank_g']==4 and d['kit'] and d['endpoint'] not in a[actor]['ports'] and a[actor]['blank_g']>=4,'fit not qualified')
            a[actor]['blank_g']-=4
            a[actor]['ports'][d['endpoint']]={'direction':d['direction'],'stream':d['stream'],'open':True,'receipt':eid}
        elif op=='lose_endpoint':
            need(d['endpoint'] in a[actor]['ports'] and d['qualified'],'endpoint not lost'); del a[actor]['ports'][d['endpoint']]
            for l in links.values():
                if l['active'] and ((l['actor']==actor and l['import']==d['endpoint']) or (l['source']==actor and l['export']==d['endpoint'])): l['active']=False; l['end_reason']='interface lost'; l['closed_at']=at
        elif op=='condition':
            # Source prices the session; partial-session debit boundary not supplied by this oracle.
            need(d['qualified'] and d['feedback'] and d['seconds']==14400 and len(a[actor]['sessions'])<2 and any(p['direction']=='import' for p in a[actor]['ports'].values()),'conditioning not demonstrated')
            self.pay(p,actor,2); a[actor]['sessions'].append(eid)
        elif op=='trial':
            need(a[actor]['sessions'] and d['criterion'] in CRITERIA and d['qualified_attempt'] and any(p['direction']=='import' for p in a[actor]['ports'].values()),'trial not admitted')
            self.pay(p,actor,2)
            a[actor]['trials'].append({'receipt':eid,'criterion':d['criterion'],'demonstrated':d['demonstrated'],'feedback':d['feedback']})
        elif op=='thermal_fit':
            need(qualified(a[actor]) and d['qualified'] and d['seconds']==14400 and d['kit'] and d['blank'] and a[actor]['mapping_blanks']>0,'thermal adapter not qualified')
            a[actor]['mapping_blanks']-=1; a[actor]['thermal_fit']=eid
        elif op=='thermal_condition':
            need(a[actor].get('thermal_fit') and d['qualified'] and d['feedback'] and d['seconds']==14400 and len(a[actor]['thermal_sessions'])<2,'thermal practice not qualified')
            self.pay(p,actor,2); a[actor]['thermal_sessions'].append(eid)
        elif op=='thermal_trial':
            need(len(a[actor]['thermal_sessions'])==2 and d['band'] in BANDS and d['qualified_attempt'],'thermal trial not admitted')
            self.pay(p,actor,2); a[actor]['thermal_trials'].append({'receipt':eid,'stimulus':d['stimulus'],'band':d['band'],'correct':d['correct'],'feedback':d['feedback']})
        elif op=='pair':
            source=d['source']; ep=a[actor]['ports'].get(d['import']); exp=a[source]['ports'].get(d['export']);
            need(qualified(a[actor]) and self.pool(p)['release_qualified'] and d['consent'] and d['contact_seconds']==r and d['same_metric'] and 0<=Q(d['distance_m'])<=30,'pairing prerequisite missing')
            need(ep and exp and ep['open'] and exp['open'] and ep['direction']=='import' and exp['direction']=='export' and ep['stream']==exp['stream'],'incompatible or closed endpoint')
            need(d['controller'] in a[actor]['controllers'] and not any(l['active'] and l['controller']==d['controller'] for l in links.values()),'no actual controller')
            need(not any(l['active'] and l['actor']==actor for l in links.values()),'base fixture has one attended view')
            need(d['link'] not in links and d['control_ok'],'failed control or reused link')
            self.pay(p,actor,2); links[d['link']]={'actor':actor,'source':source,'pool':p,'controller':d['controller'],'import':d['import'],'export':d['export'],'active':True,'start':at,'end':at+r,'sample':None,'history':[]}
        elif op=='renew':
            l=links[d['link']]; need(l['active'] and at==l['end'],'not active renewal boundary')
            if self.available(l['pool'])<2 or not d['qualified']:
                l['active']=False; l['end_reason']='not renewed'; return
            self.pay(l['pool'],l['actor'],2); l['start']=at; l['end']=at+r; l['sample']=None
        elif op=='withdraw':
            l=links[d['link']]; need(actor in (l['source'],l['actor']) and l['active'],'withdrawal not applicable'); l['active']=False; l['end_reason']='withdrawal'; l['closed_at']=at
        elif op=='sample':
            l=links[d['link']]; need(l['active'] and l['start']<=at<=l['end'] and l['sample'] is None and d['qualified'] and d['fresh'] and d['source']==l['source'] and not any(x['origin']==d['origin'] for x in l['history']),'no qualified fresh sample')
            # Fixture passes the actual source observation, not world truth or a search request.
            sample={'receipt':eid,'origin':d['origin'],'source':l['source'],'capture_at':at,'view':d['view']}; l['sample']=sample; l['history'].append(sample)
        elif op=='veil':
            participants=d['participants']; need(2<=len(participants)<=3 and len({x['actor'] for x in participants})==len(participants) and d['qualified'],'veil group not admitted')
            # common-prior validation for all actual payers; clone rollback on failure
            for x in participants:
                need(self.pool(x['pool'])['owner']==x['actor'] and self.available(x['pool'])>=3 and Q(a[x['actor']]['water_ml'])>=10,'veil payer/material unavailable')
            for x in participants:
                self.pay(x['pool'],x['actor'],3); a[x['actor']]['water_ml']=str(Q(a[x['actor']]['water_ml'])-10); panels[x['panel']]={'actor':x['actor'],'start':at,'end':at+r,'water_released_ml':10,'optical_only':True,'receipt':eid}
        elif op=='check':
            self.s['checks'][eid]=resolve(d['attribute'],d['skill'],d['resistance'],d.get('roll'),known=d.get('known'),eligible=d['eligible'],root=d.get('root',False))
        elif op=='root_reserve':
            need(d['qualified'] and (d['dose'] not in roots or roots[d['dose']]['stage']=='available'),'dose unavailable'); roots[d['dose']]={'actor':actor,'stage':'reserved','S':str(d['prior_strain']),'disrupted':False,'source':False}
        elif op=='root_engage':
            z=roots[d['dose']]; need(z['actor']==actor and z['stage']=='reserved' and d['qualified'],'dose not reserved'); z['stage']='engaged'; z['engaged_at']=at; z['engagement']=eid
        elif op=='root_interrupt':
            z=roots[d['dose']]; need(z['stage'] in ('reserved','engaged'),'no pending establishment'); z['stage']='available' if z['stage']=='reserved' else 'exhausted'; z['source']=False
        elif op=='root_finish':
            z=roots[d['dose']]; need(z['actor']==actor and z['stage']=='engaged' and at-z['engaged_at']==1800 and d['qualified'],'no completed qualified session'); z['stage']='exhausted'; margin=Q(d['margin'])
            if margin>=0: z['source']=True
            elif margin<=-26: z['disrupted']=True # CONT809 "instead" branch; preserve prior S
            else: z['S']=str(Q(z['S'])+20)
        else: raise Refusal('unknown reference operation')

def qualified(a):
    return len(a['sessions'])==2 and {t['criterion'] for t in a['trials'] if t['demonstrated'] and t['feedback']}>=CRITERIA

def thermal_qualified(a):
    return len(a['thermal_sessions'])==2 and all(len({t['stimulus'] for t in a['thermal_trials'] if t['band']==b and t['correct'] and t['feedback']})>=2 for b in BANDS)

def person(prefix):
    return {'growth_g':'20','water_ml':'20','blank_g':16,'mapping_blanks':1,'controllers':[prefix+'-ctrl'],'ports':{},'sessions':[],'trials':[],'thermal_sessions':[],'thermal_trials':[],'other_wells':0}

class Acceptance(unittest.TestCase):
    def setUp(self):
        self.j=Journal({n:person(n) for n in ('A','B','C','D')}); self.seq=0
    def go(self,op,at=None,**d):
        self.seq+=1; return self.j.apply(str(self.seq),self.j.s['last_at'] if at is None else at,op,**d)
    def fail(self,op,**d):
        before=self.j.dump()
        with self.assertRaises(Refusal): self.go(op,**d)
        self.assertEqual(self.j.dump(),before)
    def funded(self,a='A',hours=4):
        p=a+'-well'; self.go('form',actor=a,pool=p,qualified=True); t=self.j.s['last_at']; self.go('growth',t+172800,actor=a,pool=p,seconds=172800,qualified=True); t+=172800
        self.go('supply',t+hours*3600,actor=a,pool=p,start=t,mode='quiet',qualified=True); self.go('release_test',actor=a,pool=p,demonstrated=True); return p
    def train(self,a='A'):
        p=self.funded(a); self.fit(a,a.lower()+'i','import'); partner='B' if a!='B' else 'A'
        ep=partner.lower()+'e'
        if ep not in self.j.s['actors'][partner]['ports']: self.fit(partner,ep,'export')
        t=self.j.s['last_at']
        for i in range(2):
            t+=14400; self.go('condition',t,actor=a,pool=p,qualified=True,feedback=True,seconds=14400)
        for criterion in ('familiar','cutoff','changed_view'):
            t+=4; self.go('trial',t,actor=a,pool=p,criterion=criterion,qualified_attempt=True,demonstrated=True,feedback=True)
        return p
    def fit(self,a,ep,direction,stream='visual'):
        self.go('fit',self.j.s['last_at']+28800,actor=a,endpoint=ep,direction=direction,stream=stream,seconds=28800,blank_g=4,kit=True,qualified=True)
    def paired(self):
        p=self.train(); self.pair(p); return p
    def pair(self,p,link='L',**kw):
        d=dict(actor='A',pool=p,link=link,source='B',controller='A-ctrl',contact_seconds=4,same_metric=True,distance_m='30',consent=True,control_ok=True,**{'import':'ai','export':'be'});d.update(kw); self.go('pair',self.j.s['last_at']+4,**d)
    def test_01_partial_formation(self):
        self.go('form',actor='A',pool='p',qualified=True); self.go('growth',64800,actor='A',pool='p',seconds=64800,qualified=True)
        p=self.j.pool('p'); self.assertEqual((p['material'],p['reserve'],p['active']),('9/2','0',False)); self.assertEqual(self.j.dump(),Journal.restore(self.j.dump()).dump())
        self.go('growth',172800,actor='A',pool='p',seconds=108000,qualified=True); self.assertTrue(self.j.pool('p')['active']); self.assertEqual(self.j.pool('p')['reserve'],'0')
    def test_02_fourth_well(self):
        for i in range(3): self.go('form',actor='A',pool=str(i),qualified=True)
        self.fail('form',actor='A',pool='4',qualified=True)
    def test_03_first_release(self):
        self.go('form',actor='A',pool='p',qualified=True); self.go('growth',172800,actor='A',pool='p',seconds=172800,qualified=True); self.fail('release_test',actor='A',pool='p',demonstrated=True)
        self.go('supply',174600,actor='A',pool='p',start=172800,mode='ordinary',qualified=True); self.go('release_test',actor='A',pool='p',demonstrated=True); self.assertEqual(self.j.pool('p')['reserve'],'0')
    def test_04_reservation_atomicity(self):
        p=self.funded(hours=1); self.go('reserve',actor='A',pool=p,amount='20',hold='h'); self.fail('reserve',actor='A',pool=p,amount='5',hold='x'); self.fail('settle',actor='A',pool=p,amount='5'); self.go('settle',actor='A',pool=p,amount='20',hold='h'); self.assertEqual(self.j.pool(p)['reserve'],'4')
    def test_05_cancel_not_spend(self):
        p=self.funded(hours=1); self.go('reserve',actor='A',pool=p,amount='20',hold='h'); self.go('cancel_hold',actor='A',pool=p,hold='h'); self.assertEqual(self.j.available(p),24)
    def test_06_recovery_overlap(self):
        p=self.funded(hours=1); t=self.j.s['last_at']; self.fail('supply',actor='A',pool=p,start=t-3600,mode='ordinary',qualified=True); self.go('supply',t+3600,actor='A',pool=p,start=t,mode='blocked',qualified=False); self.assertEqual(self.j.pool(p)['reserve'],'24')
    def test_07_capacity_does_not_fill(self):
        p=self.funded(); self.go('settle',actor='A',pool=p,amount='29'); t=self.j.s['last_at']; self.go('attribute',actor='A',pool=p,G=120,earned_receipt='earned'); self.go('wall_growth',t+21600,actor='A',pool=p,qualified=True,seconds=21600); self.assertEqual(self.j.pool(p)['reserve'],'70'); self.assertEqual(min(self.j.pool(p)['G'],self.j.pool(p)['K']),120); self.go('supply',t+21600,actor='A',pool=p,start=t,mode='ordinary',qualified=True); self.assertEqual(self.j.pool(p)['reserve'],'82')
    def test_08_transfer_conservation(self):
        p=self.funded('A'); q=self.funded('B'); self.go('settle',actor='B',pool=q,amount='8'); before=Q(self.j.pool(p)['reserve'])+Q(self.j.pool(q)['reserve']); self.go('transfer',actor='A',pool=p,to=q,requested='10',qualified=True); self.assertEqual(Q(self.j.pool(p)['reserve'])+Q(self.j.pool(q)['reserve']),before); self.assertEqual(self.j.pool(q)['reserve'],'100')
    def test_09_state_first(self):
        self.assertEqual(resolve(80,40,50,25,eligible=False)['draw'],None); self.assertEqual(resolve(80,40,50,25)['margin'],'15'); self.assertEqual(resolve(80,40,50,55)['margin'],'-15'); self.assertEqual(resolve(80,0,50,66,root=True)['margin'],'-26')
    def test_10_failed_trial_no_credit(self):
        p=self.funded(); self.fit('A','ai','import'); self.fit('B','be','export'); t=self.j.s['last_at']; self.go('condition',t+14400,actor='A',pool=p,qualified=True,feedback=True,seconds=14400); self.go('trial',t+14404,actor='A',pool=p,criterion='familiar',qualified_attempt=True,demonstrated=False,feedback=True); self.assertFalse(qualified(self.j.s['actors']['A'])); self.assertEqual(self.j.pool(p)['reserve'],'95')
    def test_11_replay_no_duplicate(self):
        p=self.train(); e=self.j.events[-1]; before=self.j.dump(); self.assertFalse(self.j.apply(**e)); self.assertEqual(before,self.j.dump()); self.assertEqual(before,Journal.restore(before).dump()); self.assertTrue(qualified(self.j.s['actors']['A']))
    def test_12_refusal_before_payment(self):
        p=self.train(); before=self.j.dump(); self.assertRaises(Refusal,self.pair,p,consent=False); self.assertEqual(before,self.j.dump())
    def test_13_controller_not_display(self):
        p=self.train(); before=self.j.dump(); self.assertRaises(Refusal,self.pair,p,controller='display'); self.assertEqual(before,self.j.dump())
    def test_14_cutoff_and_reconnect(self):
        p=self.paired(); t=self.j.s['last_at']; self.go('sample',t+4,link='L',source='B',origin='obs1',view='darkness',qualified=True,fresh=True); self.go('renew',t+4,link='L',qualified=True); bal=self.j.pool(p)['reserve']; self.go('withdraw',t+8,link='L',actor='B'); self.fail('sample',link='L',source='B',origin='obs2',view='hidden',qualified=True,fresh=True); self.assertEqual(self.j.pool(p)['reserve'],bal); self.assertEqual(len(self.j.s['links']['L']['history']),1); self.pair(p,link='L2'); self.assertEqual(Q(self.j.pool(p)['reserve']),Q(bal)-2)
    def test_15_one_sample(self):
        self.paired(); self.go('sample',link='L',source='B',origin='obs1',view='darkness',qualified=True,fresh=True); self.fail('sample',link='L',source='B',origin='obs2',view='other',qualified=True,fresh=True)
    def test_16_unaffordable_renewal(self):
        p=self.paired(); self.go('settle',actor='A',pool=p,amount=self.j.pool(p)['reserve']); self.go('renew',self.j.s['links']['L']['end'],link='L',qualified=True); self.assertFalse(self.j.s['links']['L']['active']); self.assertEqual(self.j.pool(p)['reserve'],'0')
    def test_17_thermal_unique_trials(self):
        p=self.train(); self.go('thermal_fit',self.j.s['last_at']+14400,actor='A',qualified=True,seconds=14400,kit=True,blank=True)
        for _ in range(2): self.go('thermal_condition',self.j.s['last_at']+14400,actor='A',pool=p,qualified=True,feedback=True,seconds=14400)
        for band,stimulus in [('low','1'),('low','1'),('high','2'),('high','3')]: self.go('thermal_trial',self.j.s['last_at']+4,actor='A',pool=p,band=band,stimulus=stimulus,qualified_attempt=True,correct=True,feedback=True)
        self.assertFalse(thermal_qualified(self.j.s['actors']['A'])); self.go('thermal_trial',self.j.s['last_at']+4,actor='A',pool=p,band='low',stimulus='4',qualified_attempt=True,correct=True,feedback=True); self.assertTrue(thermal_qualified(self.j.s['actors']['A']))
    def test_18_npc_generated_transfer(self):
        for a in ('A','B','C'): self.train(a)
        for a in ('A','B','C'): self.assertTrue(qualified(self.j.s['actors'][a])); self.assertEqual(self.j.pool(a+'-well')['reserve'],'89')
        self.assertNotEqual(self.j.s['actors']['A']['sessions'],self.j.s['actors']['B']['sessions']); self.assertEqual(self.j.dump(),Journal.restore(self.j.dump()).dump())
    def test_19_veil_atomic_material(self):
        c=self.funded('C'); d=self.funded('D'); participants=[{'actor':'C','pool':c,'panel':'PC'},{'actor':'D','pool':d,'panel':'PD'}]; self.go('veil',participants=participants,qualified=True); self.assertEqual(self.j.s['actors']['C']['water_ml'],'10'); self.assertEqual(self.j.pool(c)['reserve'],'96'); self.go('veil',self.j.s['last_at']+4,participants=participants,qualified=True); self.fail('veil',participants=participants,qualified=True); self.assertEqual(self.j.s['actors']['D']['water_ml'],'0')
    def test_20_root_dose_and_failure(self):
        for dose,margin in [('ordinary',-25),('severe',-26),('success',0)]:
            self.go('root_reserve',actor='A',dose=dose,qualified=True,prior_strain=5); self.go('root_engage',actor='A',dose=dose,qualified=True); self.go('root_finish',self.j.s['last_at']+1800,actor='A',dose=dose,qualified=True,margin=margin)
        r=self.j.s['root']; self.assertEqual(r['ordinary']['S'],'25'); self.assertEqual(r['severe']['S'],'5'); self.assertTrue(r['severe']['disrupted']); self.assertTrue(r['success']['source']); self.assertTrue(all(x['stage']=='exhausted' for x in r.values())); self.assertEqual(self.j.dump(),Journal.restore(self.j.dump()).dump())
    def test_21_root_interruption(self):
        for dose,engaged in [('before',False),('after',True)]:
            self.go('root_reserve',actor='A',dose=dose,qualified=True,prior_strain=0)
            if engaged:self.go('root_engage',actor='A',dose=dose,qualified=True)
            self.go('root_interrupt',dose=dose)
        self.assertEqual(self.j.s['root']['before']['stage'],'available'); self.assertEqual(self.j.s['root']['after']['stage'],'exhausted'); self.assertFalse(self.j.s['root']['after']['source'])
    def test_22_checkpoint_tamper(self):
        p=self.train(); x=json.loads(self.j.dump()); x['state']['pools'][p]['reserve']='100'; self.assertRaises(Refusal,Journal.restore,canon(x)); self.assertRaises(Refusal,Journal.restore,self.j.dump(),'other-version')
    def test_23_retry_conflict(self):
        self.train(); e=copy.deepcopy(self.j.events[-1]); e['demonstrated']=False; before=self.j.dump(); self.assertRaises(Refusal,self.j.apply,**e); self.assertEqual(self.j.dump(),before)

    def test_24_restore_endpoint_without_relearning(self):
        p=self.paired(); before=self.j.pool(p)['reserve']; self.go('lose_endpoint',actor='A',endpoint='ai',qualified=True); self.assertFalse(self.j.s['links']['L']['active']); self.assertTrue(qualified(self.j.s['actors']['A'])); self.assertRaises(Refusal,self.pair,p,link='L2'); self.fit('A','ai2','import'); self.pair(p,link='L3',**{'import':'ai2'}); self.assertEqual(Q(self.j.pool(p)['reserve']),Q(before)-2); self.assertEqual(len(self.j.s['actors']['A']['sessions']),2)
    def test_25_failed_release_and_paid_retry(self):
        self.go('form',actor='A',pool='p',qualified=True); self.go('growth',172800,actor='A',pool='p',seconds=172800,qualified=True); self.go('supply',176400,actor='A',pool='p',start=172800,mode='ordinary',qualified=True); self.go('release_test',actor='A',pool='p',demonstrated=False); self.assertEqual(self.j.pool('p')['reserve'],'1'); self.fail('settle',actor='A',pool='p',amount='1'); self.go('release_test',176404,actor='A',pool='p',demonstrated=True); self.assertTrue(self.j.pool('p')['release_qualified']); self.assertEqual(self.j.pool('p')['reserve'],'0')
    def test_26_preengagement_reservation_reusable(self):
        self.go('root_reserve',actor='A',dose='dose',qualified=True,prior_strain=0); self.go('root_interrupt',dose='dose'); self.go('root_reserve',actor='B',dose='dose',qualified=True,prior_strain=0); self.go('root_engage',actor='B',dose='dose',qualified=True); self.go('root_interrupt',dose='dose'); self.fail('root_reserve',actor='A',dose='dose',qualified=True,prior_strain=0)
    def test_27_source_observation_composition(self):
        p=self.train(); c=self.funded('C'); d=self.funded('D'); self.pair(p); t=self.j.s['last_at']; self.go('veil',participants=[{'actor':'C','pool':c,'panel':'PC'},{'actor':'D','pool':d,'panel':'PD'}],qualified=True); self.go('sample',t+4,link='L',source='B',origin='actual-occluded-observation',view='opaque panel',qualified=True,fresh=True); self.assertEqual(self.j.s['links']['L']['history'][0]['view'],'opaque panel'); self.assertEqual(self.j.s['actors']['C']['water_ml'],'10'); self.fail('remote_force',actor='A',link='L'); self.assertEqual(self.j.dump(),Journal.restore(self.j.dump()).dump())

if __name__=='__main__': unittest.main(verbosity=2)
