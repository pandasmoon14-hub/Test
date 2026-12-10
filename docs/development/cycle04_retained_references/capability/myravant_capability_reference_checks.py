"""Independent arithmetic/logic reference checks, NOT Myravant runtime tests.
Source: DEC599 Shared Sense §§1A–5A; DEC592 Veil; construction DEC600,
DEC628–631 fixture examples. Fixture inputs are noncanonical unless explicitly
adopted by the governing method. No generic resolver or new law is implemented.
Run: python myravant_capability_reference_checks.py
"""
from fractions import Fraction as F

checks = []
def eq(name, got, expected):
    assert got == expected, (name, got, expected)
    checks.append(name)
    print(f'PASS {name}: {got}')

def renew(balances, links, attention_payer, priority):
    # Ordered prefix only when authorized. Each link is (id,payer).
    for n in (range(len(links),0,-1) if priority else [len(links)]):
        due = {p: 0 for p in balances}
        for _, payer in links[:n]: due[payer] += 2
        due[attention_payer] += max(0,n-1)
        if all(balances[p] >= due[p] for p in due):
            return tuple(i for i,_ in links[:n]), {p:balances[p]-due[p] for p in due}
    return (), dict(balances)

eq('SS-01 two paid rounds', 10-2-2, 6)
eq('SS-02 inclusive range', [d<=30 for d in [29,30,31]], [True,True,False])
eq('SS-03 base training gross B0', 2*2+3*2, 10)
eq('SS-04 thermal training gross B0', 2*2+4*2, 12)
links=[('Mara','A'),('Ilen','A')]
first=renew({'A':8},links,'A',True)
eq('SS-05 first two-view renewal',first,(('Mara','Ilen'),{'A':3}))
eq('SS-06 priority fallback',renew(first[1],links,'A',True),(('Mara',),{'A':1}))
eq('SS-07 no priority atomic stop',renew({'A':3},links,'A',False),((),{'A':3}))
eq('SS-08 payer isolation',renew({'A':10,'B':1},[('Mara','A'),('Ilen','B')],'A',False),((),{'A':10,'B':1}))
eq('SS-09 three views cost',2*3+2,8)
# Relay fixture: source capture 20, earliest forwarding 21, physical endpoint IDs.
route=('export-M','import-A'); capture=20
eligible=lambda tick,endpoint,permission,gate: tick>=capture+1 and endpoint not in route and permission and gate
eq('SS-10 relay boundary', [eligible(t,'import-I',True,True) for t in [20,21]], [False,True])
eq('SS-11 relay revisited endpoint',eligible(21,'import-A',True,True),False)
eq('SS-12 relay consent and gate',[eligible(21,'import-I',False,True),eligible(21,'import-I',True,False)],[False,False])
eq('SS-13 duplicate origins',len({('export-M',20,1) for _ in range(2)}),1)
# DEC592 and construction worked example: stationary 1 m2 Veil panels.
eq('VE-01 three independent panels demand',(3*3,3*10),(9,30))
# Each willing qualified contributor pays their own compatible reserve and water.
stock={'A':(9,35),'B':(6,30),'C':(9,20)}
after={k:(b-6,w-20) for k,(b,w) in stock.items()}
eq('VE-02 two rounds per contributor',after,{'A':(3,15),'B':(0,10),'C':(3,0)})
qualifying=[k for k,(b,w) in after.items() if b>=3 and w>=10]
eq('VE-03 next interval needs at least two contributors',(qualifying,len(qualifying)>=2),(['A'],False))
eq('VE-04 two survivors retain only their panels',(2>=2,2*3,2*10),(True,6,20))
# DEC628 exact timing fixture (ticks): propagation delay and all-samples qualifying windows.
def amp(t,delay=8,gain=F(1)):
    x=t-delay
    return gain*(0 if x<0 or x>=80 else 2 if x<32 else 4)
def report(threshold,W,offset=0,period=None,delay=8,gain=F(1)):
    for start in range(offset,80-W+1,period or W):
        if all(amp(t,delay,gain)>=threshold for t in range(start,start+W)):
            return start+W
    return None
eq('CAL-01 ordinary/fine report',(report(4,8),report(2,16)),(48,32))
eq('CAL-02 fourth-address ordinary',report(4,8,24,32),64)
eq('CAL-03 delay uncertainty',[report(4,8,delay=d) for d in [8,16]],[48,56])
eq('CAL-04 attenuation no detection',report(4,8,gain=F(3,4)),None)
eq('CAL-05 chime warning lead',F(80-(48+4),8),F(7,2))
eq('CAL-06 cell capacity emissions',6//2,3)
eq('CAL-07 qualified focus costs',(2+2*1,2*1),(4,2))
# DEC629 fixed stock allocation, no new random draws in reference.
eq('GEN-01 one weighted stock draw', 'east' if 3<3 else 'west','west')
# DEC630 fixture examples only.
eq('COMP-01 restoration caps',(min(3,4),min(2,4-3)),(3,1))
eq('COMP-02 protected full minimum',3+2<=4,False)
eq('COMP-03 response before commit',[t+3<14 for t in [10,12]],[True,False])
eq('COMP-04 supported stress increments',[1+max(0,5-4),1+2*max(0,5-4),1+max(0,6-4)],[2,3,3])
eq('COMP-05 shared trunk cap',min(4+4,5),5)
# DEC631 distinct evidence: repeated receipts cannot become additional trials.
eq('LEARN-01 unique evidence',len({'loaded-1','loaded-1','loaded-1','loaded-2'}),2)
eq('LEARN-02 grid qualification',all(len(x)>=2 for x in [{'loaded-1','loaded-2'},{'wagon-1','wagon-2'}]),True)
print(f'{len(checks)} reference assertions passed; no installed runtime or independent acceptance performed.')
