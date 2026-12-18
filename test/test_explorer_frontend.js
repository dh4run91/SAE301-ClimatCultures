/* node test/test_explorer_frontend.js (Node facultatif, aucune dépendance). */
'use strict';
const assert=require('node:assert/strict');
const D=require('../static/js/explorer-data.js');
const p={horizons:[{id_horizon:'ref',type:'reference'},{id_horizon:'proj',type:'projection'}],modeles:[{id_modele:'A'},{id_modele:'B'}]};
const c={nom:'Briançon',id:'05023',region:'Provence-Alpes-Côte d’Azur',departement:'05',series:{gel:{ref:{A:{valeur:20},B:{valeur:40}},proj:{A:{valeur:40},B:{valeur:20}}}}};
let tests=0;function test(n,f){f();tests++;console.log('OK '+n);}
test('écarts appariés par modèle',()=>{const s=D.summary(c,'gel','proj','delta',p);assert.deepEqual(s.range,{min:-20,max:20,mean:0,spread:40});assert.equal(s.status,'complete');});
test('écart entre modèles',()=>{const s=D.summary(c,'gel','proj','spread',p);assert.equal(s.metric,20);assert.equal(s.range.min,20);});
test('zéro est une vraie valeur',()=>{const a=structuredClone(c);a.series.gel.proj.A.valeur=0;const s=D.summary(a,'gel','proj','value',p);assert.equal(s.range.min,0);assert.equal(s.status,'complete');});
test('un modèle absent ne forme pas une fourchette',()=>{const a=structuredClone(c);delete a.series.gel.proj.A;const s=D.summary(a,'gel','proj','value',p);assert.equal(s.status,'partial');assert.equal(s.range,null);assert.equal(s.metric,null);});
test('une référence absente invalide le delta correspondant',()=>{const a=structuredClone(c);a.series.gel.ref.B.valeur=null;const s=D.summary(a,'gel','proj','delta',p);assert.equal(s.status,'partial');assert.equal(s.models.find(x=>x.id==='B').value,null);});
test('pas de données : statut absent et couleur neutre',()=>{const s=D.summary({series:{}},'gel','proj','delta',p);assert.equal(s.status,'missing');assert.equal(D.color(s,{min:0,max:10},'value'),D.statusColor.missing);assert.equal(D.rangeText(s,'j','value'),'Non calculable');});
test('échelle partagée des horizons',()=>{const a=structuredClone(c);a.series.gel.proj.A.valeur=80;assert.deepEqual(D.bounds([a],'gel','ref','value',p),D.bounds([a],'gel','proj','value',p));});
test('échelle delta symétrique',()=>{const a=structuredClone(c);a.series.gel.proj.A.valeur=100;const b=D.bounds([a],'gel','proj','delta',p);assert.equal(b.min,-b.max);assert.ok(b.max>0);});
test('recherche accent et code INSEE',()=>{assert.equal(D.matches(c,'briancon'),true);assert.equal(D.matches(c,'05023'),true);assert.equal(D.matches(c,'5024'),false);});
test('signes et unité dans une évolution',()=>{const s=D.summary(c,'gel','proj','delta',p);assert.match(D.rangeText(s,'j','delta'),/-20 à \+20 j/);});
console.log(tests+' tests réussis');
