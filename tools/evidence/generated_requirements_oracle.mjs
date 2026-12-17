// Reproduce selected reference projections against the pinned KOE source.
// Usage: node tools/evidence/generated_requirements_oracle.mjs KOE_DIRECTORY
import {readFileSync} from 'node:fs';
import {join} from 'node:path';
import {createHash} from 'node:crypto';
const dir = process.argv[2];
const read = name => readFileSync(join(dir, name));
const hash = b => createHash('sha256').update(b).digest('hex');
const source = read('reference.mjs'), profiles = read('profiles.json');
if (hash(source) !== '6559dd586101896cd3e7d3021bf0f95222c59804ab05d4b8f32173bda1d5f7da' ||
    hash(profiles) !== '35f5f8cf2b53e2639b25efd1e8358a8e52b25acb08025cb3724ed8c314d5f3e4')
  throw Error('Pinned KOE source required');
const p = JSON.parse(profiles);
const s = source.toString();
const section = (a,b) => {
  const i=s.indexOf(a), j=s.indexOf(b,i);
  if(i<0 || j<=i) throw Error('Reference section unavailable');
  return s.slice(i,j);
};
const make = new Function('p', `
 const clone=x=>JSON.parse(JSON.stringify(x)), round=n=>Math.round(n*1e9)/1e9;
 const n=p.N1;
 const valid=n=>Number.isFinite(n)&&n>=0, within=(n,r)=>Number.isFinite(n)&&n>=r[0]&&n<=r[1];
 ${section('function power(', 'function gaitFit(')}
 ${section('function aqClass(', 'function wetFit(')}
 return {aq,aqClass,power};
`);
const {aq,power} = make(p);
const clear={DO:7,turbidity:5,compression:0.05,temp:20,salinity:10,depth:1,clean:true};
const air={breathable:true,humidRest:true};
const aqCases = [
 [{}, {medium:'water',effort:'heavy',route:true,fit:true,trained:true},60,clear],
 [{}, {medium:'water',effort:'moderate',route:true,escape:true},30,{...clear,turbidity:15}],
 [{O:600}, {medium:'air',effort:'rest'},60,air],
 [{O:500}, {medium:'water',effort:'heavy',route:true,fit:true,trained:true},60,clear],
 [{O:8}, {medium:'water',effort:'heavy',route:true,escape:true},10,{...clear,DO:0}],
 [{}, {medium:'water',effort:'moderate',route:true},10,clear],
 [{}, {medium:'water',effort:'rest'},10,{...clear,DO:null}],
 [{}, {medium:'water',effort:'rest'},10,{...clear,temp:27}],
 [{}, {medium:'water',effort:'rest'},10,{...clear,turbidity:21}],
 [{}, {medium:'air',effort:'rest'},600,{...air,dry:true}],
 [{dry:600}, {medium:'air',effort:'rest'},180,air],
 [{dry:600}, {medium:'water',effort:'moderate',escape:true,route:true},10,clear],
];
const aquatic=aqCases.map(([state,method,seconds,habitat])=>{
 const initial={O:1200,dry:0,humid:0,t:0,m:0,exchangeImpaired:false,...state};
 return {initial,method,seconds,habitat,result:aq(initial,p.SK01.parameters.A,method,seconds,habitat)};
});
const powerCases = [
 ['idle',10,120,{}],['sense',1,120,{}],['tap',1,120,{}],['idle',100,1,{}],
 ['sense',2,120,{}],['tap',1,120,{coupled:false}],['idle',1,0,{}],
 ['idle',1,120,{V:4}],['sense',1,120,{locked:false}],
];
const electric=powerCases.map(([method,seconds,J,env])=>{
 const initial={J,t:0,m:0,dormant:false};
 const conditions={V:5,thermal:true,dry:true,locked:true,coupled:true,...env};
 return {initial,method,seconds,conditions,result:power(initial,method,seconds,conditions)};
});
process.stdout.write(JSON.stringify({source_sha256:hash(source),profiles_sha256:hash(profiles),aquatic,electric},null,2)+'\n');
