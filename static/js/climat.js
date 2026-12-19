(function(){
  'use strict';
  const root=document.getElementById('clim'); if(!root)return;
  const D=window.ClimatData, $=id=>document.getElementById('clim-'+id);
  const fmt=(n,d=1)=>Number.isFinite(n)?n.toLocaleString('fr-FR',{minimumFractionDigits:d,maximumFractionDigits:d}):'—';
  const sign=n=>Number.isFinite(n)?(n>0?'+':'')+fmt(n):'—';
  const period=h=>h===D.REF?'Réf. 2011–20':h===D.PROJ?'Proj. 2041–50':'Écart';
  const short=m=>m.startsWith('MRI')?'MRI':'CMCC';
  const label={temperature_2m_min:'Min.',temperature_2m_mean:'Moy.',temperature_2m_max:'Max.',precipitation_sum:'Pluie'};
  const colors=['#d4e95e','#78cbd0'];
  let payload=null, charts=[], currentTables=[], busy=false;
  const node=(tag,text,cls)=>{const n=document.createElement(tag);if(text!==undefined)n.textContent=text;if(cls)n.className=cls;return n;};
  function showError(text){$('error').textContent=text;$('error').hidden=!text;}
  function table(container,headers,rows){
    const t=node('table'),thead=node('thead'),tr=node('tr');
    headers.forEach(h=>{const th=node('th',h);th.scope='col';tr.append(th);});thead.append(tr);t.append(thead);
    const body=node('tbody');
    rows.forEach(row=>{const r=node('tr');row.forEach((v,i)=>{const cell=node(i?'td':'th',String(v));if(!i)cell.scope='row';r.append(cell);});body.append(r);});t.append(body);container.append(t);
  }
  function range(v,unit,signed=false){if(!v)return 'Non calculable';const f=signed?sign:fmt;return (v[0]===v[1]?f(v[0]):f(v[0])+' à '+f(v[1]))+' '+unit;}
  function renderKPIs(){
    $('kpi-models').replaceChildren();
    const rows=[];
    const items=[['Température moyenne',D.TEMP[1],'°C'],['Pluie annuelle',D.RAIN,'mm/an'],['Jours de gel (< 0 °C)','freeze','j/an'],['Jours chauds (≥ 30 °C)','heat','j/an']];
    $('kpis').replaceChildren();
    for(const [name,key,unit] of items){
      const metric=D.kpi(payload,key),card=node('article',undefined,'clim-kpi');
      card.append(node('h3',name),node('strong',range(metric.delta,unit,true)));
      metric.modeles.forEach(m=>rows.push([name+' · '+m.modele,fmt(m.ref)+' '+unit,fmt(m.proj)+' '+unit,sign(m.delta)+' '+unit]));
      const dl=node('dl');
      [['Référence',range(metric.ref,unit)],['Projection',range(metric.proj,unit)]].forEach(([a,b])=>dl.append(node('dt',a),node('dd',b)));
      card.append(node('small','Écart futur − référence'),dl);
      card.title=metric.modeles.map(m=>m.modele+': réf. '+fmt(m.ref)+' / proj. '+fmt(m.proj)+' / écart '+sign(m.delta)+' '+unit).join('\n');
      $('kpis').append(card);
    }
    table($('kpi-models'),['Indicateur / modèle','Référence','Projection','Écart'],rows);
  }
  function coverage(){
    const records=payload.series;
    const missing=records.reduce((n,s)=>n+Object.values(s.valeurs).reduce((a,v)=>a+v.filter(x=>x===null).length,0),0);
    $('coverage').textContent=records.length+' / 4 séries disponibles';
    $('quality-text').textContent=missing.toLocaleString('fr-FR')+' valeurs manquantes dans les séries reçues';
    const warnings=payload.erreurs.map(e=>period(e.horizon)+' · '+short(e.modele)+' : '+e.message);
    if(missing) warnings.push('Les agrégats contenant des données requises manquantes sont laissés vides.');
    $('warnings').textContent=warnings.join('\n');$('warnings').hidden=!warnings.length;
    $('series-quality').replaceChildren();
    table($('series-quality'),['Horizon / modèle','Jours','T. min abs.','T. moy. abs.','T. max abs.','Pluie abs.','Inversions neutralisées'],
      records.map(s=>[period(s.horizon)+' · '+s.modele,s.dates.length,...[...D.TEMP,D.RAIN].map(k=>s.valeurs[k].filter(x=>x===null).length),s.anomalies]));
  }
  function updateYears(){
    const first=$('mode').value==='ref'?2011:2041,old=Number($('year').value);
    $('year').replaceChildren(...Array.from({length:10},(_,i)=>node('option',String(first+i))));
    $('year').value=String(old>=first&&old<first+10?old:first);
  }
  function renderTable(){
    const el=$('table');el.replaceChildren();
    for(const [title,unit,b] of currentTables){
      el.append(node('h3',title+' ('+unit+')'));
      table(el,['Période',...b.lines.map(l=>seriesName(l))],b.labels.map((d,i)=>[d,...b.lines.map(l=>fmt(l.values[i],2))]));
    }
  }
  function seriesName(l){return short(l.m)+' · '+period(l.h)+' · '+label[l.key];}
  function chart(id,b,unit,bar){
    if(!window.echarts){$(id).textContent='Moteur graphique indisponible : consultez le tableau des valeurs.';return;}
    const element=$(id), instance=echarts.getInstanceByDom(element)||echarts.init(element,null,{renderer:'canvas',devicePixelRatio:Math.min(devicePixelRatio||1,2)});
    if(!charts.includes(instance)){charts.push(instance);instance.group='climat-temps';if(charts.length===2)echarts.connect('climat-temps');}
    const mode=$('mode').value, many=b.lines.length>4, zoom=b.labels.length>26;
    const series=b.lines.map(l=>{
      const color=colors[payload.modeles.indexOf(l.m)]||colors[0], ref=l.h===D.REF;
      const tempType=l.key===D.TEMP[0]?'dotted':l.key===D.TEMP[2]?'dashed':'solid';
      return {name:seriesName(l),type:bar?'bar':'line',data:l.values,connectNulls:false,
        showSymbol:b.labels.length<=12,symbol:l.m===payload.modeles[0]?'circle':'diamond',symbolSize:6,
        lineStyle:{width:ref&&mode==='season'?1.5:2,type:ref&&mode==='season'?'dashed':tempType,color,opacity:ref&&mode==='season'?.68:1},
        itemStyle:{color,opacity:ref&&mode==='season'?.42:.93},barMaxWidth:22,
        emphasis:{focus:'series'},sampling:undefined};
    });
    const textColor='#bdcbbf', hasData=b.lines.some(l=>l.values.some(Number.isFinite));
    instance.setOption({animation:false,backgroundColor:'transparent',textStyle:{fontFamily:'system-ui,sans-serif',color:textColor},
      aria:{enabled:true,description:'Graphique '+unit+'. Les valeurs manquantes ne sont pas reliées.'},
      legend:{type:'scroll',top:0,left:0,right:0,textStyle:{color:textColor,fontSize:10},itemWidth:14,itemHeight:8,pageTextStyle:{color:textColor}},
      grid:{left:10,right:12,top:many?48:42,bottom:zoom?65:24,containLabel:true},
      tooltip:{trigger:'axis',confine:true,backgroundColor:'#182920',borderColor:'#647968',textStyle:{color:'#edf3e9',fontSize:12},renderMode:'richText',valueFormatter:v=>fmt(v,2)+' '+unit},
      xAxis:{type:'category',data:b.labels,axisLabel:{color:textColor,fontSize:10,hideOverlap:true,formatter:v=>/^[0-9]{4}-[0-9]{2}-[0-9]{2}$/.test(v)?v.slice(8)+'/'+v.slice(5,7):v},axisLine:{lineStyle:{color:'#526458'}},boundaryGap:bar},
      yAxis:{type:'value',scale:!bar,axisLabel:{color:textColor,fontSize:11,formatter:v=>v.toLocaleString('fr-FR',{maximumFractionDigits:2})},splitLine:{lineStyle:{color:'#3c5044',type:'dashed'}}},
      dataZoom:zoom?[{type:'inside',filterMode:'none',zoomOnMouseWheel:false,moveOnMouseWheel:false},{type:'slider',bottom:7,height:22,borderColor:'#45584b',backgroundColor:'#26372e',fillerColor:'rgba(212,233,94,.12)',textStyle:{color:textColor},handleStyle:{color:'#d4e95e'}}]:[],
      graphic:hasData?[]:[{type:'text',left:'center',top:'middle',style:{text:'Aucune valeur calculable',fill:textColor,font:'14px system-ui'}}],
      series},true);
  }
  function render(){
    if(!payload)return;
    const mode=$('mode').value,grain=$('grain').value,year=$('year').value,model=$('model').value;
    $('grain-field').hidden=mode==='season'||mode==='delta';$('year-field').hidden=$('grain-field').hidden||grain!=='day';
    const tempKeys=$('temp').value==='all'?D.TEMP:[$('temp').value];
    const t=D.build(payload,mode,grain,year,model,tempKeys),p=D.build(payload,mode,grain,year,model,[D.RAIN]);
    const note=mode==='delta'?'Projection moins référence, même mois et même modèle':mode==='season'?'Mois homologues · moyenne sur dix ans':grain==='day'?'Valeurs journalières · '+year:grain==='year'?'Agrégation par année simulée':'Agrégation mensuelle';
    $('temp-note').textContent=note;$('rain-note').textContent=note+(mode==='delta'||grain==='day'?'':' · cumuls');
    currentTables=[['Températures','°C',t],['Précipitations','mm',p]];
    chart('temp-chart',t,'°C',false);chart('rain-chart',p,'mm',true);
    if($('table').parentElement.open)renderTable();
  }
  $('table').parentElement.addEventListener('toggle',()=>{if($('table').parentElement.open&&payload)renderTable();});
  ['mode','grain','year','model','temp'].forEach(id=>$(id).addEventListener('change',()=>{if(id==='mode')updateYears();render();}));
  $('form').addEventListener('submit',async e=>{
    e.preventDefault();if(busy)return;
    busy=true;const button=$('form').querySelector('button');button.disabled=true;$('commune').disabled=true;
    $('loading').hidden=false;$('empty').hidden=true;$('results').hidden=true;showError('');
    root.setAttribute('aria-busy','true');
    try{
      const url=new URL(root.dataset.api,location.href);url.searchParams.set('commune',$('commune').value);
      const res=await fetch(url,{headers:{Accept:'application/json'},cache:'no-store'});
      const data=await res.json();if(!res.ok)throw new Error(data.erreur||'Lecture impossible.');
      if(!data.series?.length)throw new Error('Aucune série disponible.');
      payload=data;$('place').textContent=data.commune.nom+' · '+data.commune.id_commune;$('region').textContent=data.commune.nom_region;
      $('model').replaceChildren(node('option','Les deux modèles'));$('model').firstChild.value='all';
      data.modeles.forEach(m=>{const opt=node('option',m);opt.value=m;$('model').append(opt);});
      $('mode').value='proj';if(!data.series.some(s=>s.horizon===D.PROJ))$('mode').value='ref';
      updateYears();coverage();renderKPIs();$('results').hidden=false;render();
      charts.forEach(c=>c.resize());
    }catch(err){payload=null;$('results').hidden=true;$('empty').hidden=false;showError(err instanceof SyntaxError?'Réponse du serveur invalide. Réessayez.':err.message||'Connexion impossible. Réessayez.');}
    finally{busy=false;button.disabled=false;$('commune').disabled=false;$('loading').hidden=true;root.removeAttribute('aria-busy');}
  });
  if(window.ResizeObserver){const ro=new ResizeObserver(()=>charts.forEach(c=>c.resize()));['temp-chart','rain-chart'].forEach(id=>ro.observe($(id)));}
  else window.addEventListener('resize',()=>charts.forEach(c=>c.resize()));
})();
