/* Calculs descriptifs indépendants du DOM. Aucune interpolation. */
(function(root, factory) {
  const api = factory();
  if (typeof module === 'object' && module.exports) module.exports = api;
  else root.ClimatData = api;
})(typeof globalThis !== 'undefined' ? globalThis : this, function() {
  'use strict';
  const TEMP = ['temperature_2m_min','temperature_2m_mean','temperature_2m_max'];
  const RAIN = 'precipitation_sum';
  const REF = 'REF_2011_2020', PROJ = 'PROJ_2041_2050';
  const MONTHS = ['Jan','Fév','Mar','Avr','Mai','Juin','Juil','Août','Sep','Oct','Nov','Déc'];
  const valid = Number.isFinite;
  function reduce(values, sum = false) {
    if (!values.length || !values.every(valid)) return null;
    const total = values.reduce((a,b) => a+b,0);
    return sum ? total : total/values.length;
  }
  function aggregate(s, key, grain, year) {
    const groups = new Map(), values = s.valeurs[key] || [];
    s.dates.forEach((date,i) => {
      if (grain === 'day' && date.slice(0,4) !== String(year)) return;
      const label = date.slice(0, grain === 'year' ? 4 : grain === 'month' ? 7 : 10);
      if (!groups.has(label)) groups.set(label,[]);
      groups.get(label).push(values[i]);
    });
    return new Map([...groups].map(([label,vs]) => [label,reduce(vs,key === RAIN)]));
  }
  function seasonal(s,key) {
    const monthly = aggregate(s,key,'month');
    const groups = MONTHS.map((_,i) => [...monthly].filter(([d]) => Number(d.slice(5,7))===i+1).map(([,v])=>v));
    return new Map(MONTHS.map((m,i)=>[m,groups[i].length === 10 ? reduce(groups[i]) : null]));
  }
  function delta(a,b) { return valid(a)&&valid(b) ? b-a : null; }
  function annual(s,key) {
    if (!s) return null;
    if (key === 'freeze' || key === 'heat') {
      const field = key === 'freeze' ? TEMP[0] : TEMP[2];
      const groups = new Map();
      s.dates.forEach((d,i)=>{
        const year = d.slice(0,4), v = s.valeurs[field][i];
        if (!groups.has(year)) groups.set(year,[]);
        groups.get(year).push(valid(v) ? Number(key === 'freeze' ? v < 0 : v >= 30) : null);
      });
      return groups.size === 10 ? reduce([...groups.values()].map(v=>reduce(v,true))) : null;
    }
    const a=aggregate(s,key,'year');
    // Températures : chaque jour compte de façon identique ; pluie : moyenne
    // des dix cumuls annuels.
    return a.size===10 ? (key===RAIN ? reduce([...a.values()]) : reduce(s.valeurs[key])) : null;
  }
  function range(xs) { return xs.length === 2 && xs.every(valid) ? [Math.min(...xs),Math.max(...xs)] : null; }
  function kpi(payload,key) {
    const modeles=payload.modeles.map(m=>{
      const get=h=>payload.series.find(s=>s.modele===m&&s.horizon===h);
      const ref=annual(get(REF),key), proj=annual(get(PROJ),key);
      return {modele:m,ref,proj,delta:delta(ref,proj)};
    });
    return {modeles,ref:range(modeles.map(m=>m.ref)),proj:range(modeles.map(m=>m.proj)),delta:range(modeles.map(m=>m.delta))};
  }
  function build(payload,mode,grain,year,model,keys) {
    const models=payload.modeles.filter(m=>model==='all'||model===m);
    const get=(m,h)=>payload.series.find(s=>s.modele===m&&s.horizon===h);
    const lines=[];
    for(const m of models) for(const key of keys) {
      if(mode==='delta'){
        const r=get(m,REF),p=get(m,PROJ);
        if(!r||!p) continue;
        const a=seasonal(r,key),b=seasonal(p,key);
        lines.push({m,key,h:'delta',values:new Map(MONTHS.map(d=>[d,delta(a.get(d),b.get(d))]))});
      } else {
        for(const h of mode==='season'?[REF,PROJ]:[mode==='ref'?REF:PROJ]){
          const s=get(m,h);if(!s)continue;
          lines.push({m,key,h,values:mode==='season'?seasonal(s,key):aggregate(s,key,grain,year)});
        }
      }
    }
    const labels=mode==='season'||mode==='delta'?MONTHS:[...new Set(lines.flatMap(l=>[...l.values.keys()]))].sort();
    return {labels,lines:lines.map(l=>({...l,values:labels.map(d=>l.values.get(d)??null)}))};
  }
  return {TEMP,RAIN,REF,PROJ,MONTHS,aggregate,seasonal,annual,kpi,build,range,delta};
});
