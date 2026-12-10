if (window.Chart) document.querySelectorAll('.indicator-chart').forEach(canvas => {
  const periods = Object.values(JSON.parse(canvas.dataset.periods));
  const models = [...new Set(periods.flatMap(p => p.modeles.map(m=>m.nom)))];
  new Chart(canvas, {type:'bar', data:{labels:periods.map(p=>p.libelle),datasets:models.map((m,i)=>({label:m,data:periods.map(p=>p.modeles.find(x=>x.nom===m)?.valeur??null),backgroundColor:['#cee85b','#6aa892'][i%2]}))},options:{responsive:true,maintainAspectRatio:false,plugins:{legend:{labels:{color:'#c7d2c8',boxWidth:12}}},scales:{x:{ticks:{color:'#c7d2c8'},grid:{display:false}},y:{ticks:{color:'#c7d2c8'},grid:{color:'#ffffff15'}}}}});
});
