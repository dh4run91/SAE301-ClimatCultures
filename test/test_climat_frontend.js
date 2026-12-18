const test=require('node:test'), assert=require('node:assert/strict');
const D=require('../static/js/climat-data.js');
function serie(h,m,v=10){
  const first=h===D.REF?2011:2041,dates=[];
  for(let d=new Date(Date.UTC(first,0,1));d.getUTCFullYear()<first+10;d.setUTCDate(d.getUTCDate()+1))dates.push(d.toISOString().slice(0,10));
  return {horizon:h,modele:m,dates,valeurs:Object.fromEntries([...D.TEMP,D.RAIN].map(k=>[k,dates.map(()=>v)]))};
}
const payload=()=>({modeles:['MRI','CMCC'],series:[serie(D.REF,'MRI',10),serie(D.PROJ,'MRI',12),serie(D.REF,'CMCC',20),serie(D.PROJ,'CMCC',21)]});
test('jours bissextiles et précipitations nulles valides',()=>{
  const s=serie(D.REF,'MRI',0),a=D.aggregate(s,D.RAIN,'month');
  assert.equal(a.get('2012-02'),0);assert.equal(D.aggregate(s,D.RAIN,'day',2012).size,366);
});
test('pluie cumulée et température moyenne',()=>{
  const s=serie(D.REF,'MRI',2);
  assert.equal(D.aggregate(s,D.RAIN,'month').get('2012-02'),58);
  assert.equal(D.aggregate(s,D.TEMP[1],'month').get('2012-02'),2);
});
test('valeur manquante ne devient jamais zéro',()=>{
  const s=serie(D.REF,'MRI',0);s.valeurs[D.TEMP[0]][0]=null;
  assert.equal(D.aggregate(s,D.TEMP[0],'month').get('2011-01'),null);
  assert.equal(D.aggregate(s,D.RAIN,'month').get('2011-01'),0);
  assert.equal(D.annual(s,'freeze'),null);
  assert.equal(D.seasonal(s,D.TEMP[0]).get('Jan'),null);
});
test('écarts appariés par modèle',()=>{
  const p=payload(),k=D.kpi(p,D.TEMP[1]);
  assert.deepEqual(k.delta,[1,2]);assert.deepEqual(k.ref,[10,20]);assert.deepEqual(k.proj,[12,21]);
  const b=D.build(p,'delta','month',null,'all',[D.TEMP[1]]);
  assert.equal(b.labels.length,12);assert.equal(b.lines[0].values[0],2);assert.equal(b.lines[1].values[0],1);
});
test('modèle absent : pas de fausse fourchette',()=>{
  const p=payload();p.series.pop();assert.equal(D.kpi(p,D.RAIN).delta,null);
  assert.equal(D.build(p,'delta','month',null,'all',[D.RAIN]).lines.length,1);
});
test('seuils gel et jours chauds',()=>{
  const s=serie(D.REF,'MRI',0);s.valeurs[D.TEMP[0]][0]=-1;s.valeurs[D.TEMP[2]][0]=30;
  assert.equal(D.annual(s,'freeze'),.1);assert.equal(D.annual(s,'heat'),.1);
});
test('vue journalière limitée à une année',()=>{
  const b=D.build(payload(),'proj','day',2044,'MRI',[D.RAIN]);
  assert.equal(b.labels.length,366);assert.equal(b.lines.length,1);
});
