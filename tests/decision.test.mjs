import test from 'node:test';
import assert from 'node:assert/strict';
import vm from 'node:vm';
import {readFileSync} from 'node:fs';
const source=readFileSync(new URL('../web/decision.js',import.meta.url),'utf8');
const e=s=>String(s??'').replaceAll('&','&amp;').replaceAll('<','&lt;').replaceAll('"','&quot;');
function contexte(extra={}) {
  const c=vm.createContext({Date,console,e,quand:s=>s || '—',signe:x=>x==null?'':x>0?'pos':x<0?'neg':'',...extra});
  vm.runInContext(source,c);return c;
}
const MAINTENANT=Date.parse('2026-11-20T10:00:00Z');
const ligne=(id,decision,plus={})=>({id,famille:id.split(':')[0],nom:id.split(':')[1] || 'Paris uniques',cle:id.split(':')[1],paris:210,regles:200,matchs:180,
  roi:2.1,roi_ic:[-2.5,6.7],clv:1.19,clv_ic:[0.55,1.82],clv_n:150,couverture:75,decision,raison:'raison de '+id,...plus});
const pari=(id,plus={})=>({id,unique_bilan:true,statut:'en_cours',debut:'2026-11-20T18:00:00Z',bookmaker:'PMU',reference:'Pinnacle',
  domicile:'A',exterieur:'B',pari:'Victoire A',strategies:[],regles:[],...plus});
const DEC={calcule_le:'2026-11-20T09:00:00+00:00',regles:{part_pinnacle_min:0.5,tests_roi:8,tests_clv:8},lignes:[
  ligne('ensemble','jouer'),ligne('bookmaker:PMU','jouer'),ligne('bookmaker:Betclic','attendre'),
  ligne('bookmaker:OlyBet','couper',{roi:-15.1,roi_ic:[-31.8,-1.7],clv:-3.02,clv_ic:[-6.75,-0.72]}),
  ligne('reference:Pinnacle','jouer'),ligne('reference:Kalshi','surveiller',{roi:-28.4,roi_ic:[-43.6,-11.9],clv:null,clv_ic:null,clv_n:0})]};

test('à jouer : pari ouvert dont le bookmaker et la référence sont jouables, jamais une ligne coupée',()=>{
  const c=contexte();
  const fiches=[pari('ok'),pari('betclic',{bookmaker:'Betclic'}),pari('olybet',{bookmaker:'OlyBet'}),pari('kalshi',{reference:'Kalshi'}),
    pari('commence',{debut:'2026-11-20T09:00:00Z'}),pari('regle',{statut:'gagne'}),pari('double',{unique_bilan:false}),pari('tot',{debut:'2026-11-20T12:00:00Z'})];
  const j=c.decisionParis(fiches,DEC,MAINTENANT);
  assert.equal(j.ouverts,5);
  assert.deepEqual(Array.from(j.jouer,x=>x.p.id),['tot','ok']);                       // par heure de match
  assert.deepEqual(Array.from(j.jouer[0].preuves,l=>l.id),['bookmaker:PMU','reference:Pinnacle']);
  assert.deepEqual(Array.from(j.coupes,x=>[x.p.id,x.ligne.id]),[['olybet','bookmaker:OlyBet']]);
  assert.deepEqual(Array.from(j.attente,x=>[x.p.id,x.ligne.id]),[['betclic','bookmaker:Betclic'],['kalshi','reference:Kalshi']]);
});
test('à couper : lignes perdantes et à surveiller ; sinon la ligne la plus proche',()=>{
  const c=contexte();
  const k=c.decisionCoupes({decision:DEC});
  assert.deepEqual(Array.from(k.couper,l=>l.id),['bookmaker:OlyBet']);
  assert.deepEqual(Array.from(k.surveiller,l=>l.id),['reference:Kalshi']);
  // Rien à couper : la ligne au ROI négatif dont l'intervalle monte le moins haut est citée, sans être coupée.
  const calme={decision:{lignes:[ligne('bookmaker:PMU','jouer'),ligne('bookmaker:NetBet','attendre',{roi:-6.9,roi_ic:[-35.7,21.9]}),
    ligne('bookmaker:OlyBet','attendre',{roi:-15.1,roi_ic:[-31.8,1.7]})]}};
  const r=c.decisionCoupes(calme);
  assert.equal(r.couper.length,0);assert.equal(r.plusProche.id,'bookmaker:OlyBet');
});
test('chaque réponse renvoie à un chiffre présent dans « Les chiffres »',()=>{
  const c=contexte();
  const principale={regle:{nom:'Règle principale',gel:'2026-11-14T00:00:00+00:00',texte:'Paris uniques'},alpha:0.05,
    prouve:true,clv:1.5,clv_ic:[0.4,2.6],clv_n:300,clv_p:0.001,roi:2,roi_ic:[-3,7],regles:310};
  const fiches=[pari('ok'),pari('ok2'),pari('betclic',{bookmaker:'Betclic'}),pari('olybet',{bookmaker:'OlyBet'})];
  const html=c.htmlDecision({decision:{...DEC,principale}},fiches,MAINTENANT);
  const preuves=[...html.matchAll(/data-chiffre="([^"]+)"/g)].map(m=>m[1]);
  assert.ok(preuves.length >= 6);
  for (const id of preuves) assert.ok(html.includes(`id="${c.decAncre(id)}"`),id);
  // Les trois réponses, avec leur chiffre écrit en toutes lettres.
  assert.match(html,/<strong class="pos">Oui\.<\/strong>/);
  assert.match(html,/Avantage mesuré/);
  assert.match(html,/<strong>2 paris\.<\/strong>/);
  assert.match(html,/CLV Pinnacle \+1,19 % \[\+0,55 ; \+1,82\] · 150 mesurés/);
  assert.match(html,/Ne plus prendre de paris chez <b>OlyBet<\/b>/);
  assert.match(html,/ROI -15,1 % \[-31,8 ; -1,7\] · 200 réglés/);
  assert.doesNotMatch(html,/protocole/i);
  // Règle principale non prouvée : « Non », et aucun pari présenté comme prouvé.
  const sans=c.htmlDecision({decision:{...DEC,principale:{...principale,prouve:false}}},fiches,MAINTENANT);
  assert.match(sans,/<strong class="">Non\.<\/strong>/);assert.doesNotMatch(sans,/Avantage prouvé<\/span>/);
  assert.match(c.htmlDecision({},[],MAINTENANT),/indisponibles/);
  assert.match(html,/A-t-elle marché \?<\/b> Jamais appliquée/);
});
test('quoi jouer : bilan de la règle rejouée, chiffres présents dans « Les chiffres »',()=>{
  const c=contexte();
  const b=(plus)=>({regles:1095,matchs:667,gain:145.4,roi:1.33,roi_ic:[-6.59,9.25],clv:1.35,clv_ic:[0.56,2.14],clv_n:931,couverture:85,...plus});
  const rejeu={debut:'2026-10-18',jours:27,retenus:b(),ecartes:b({regles:1851,roi:0.68,roi_ic:[-6.76,8.12],clv:-0.31,clv_ic:[-1.53,0.91],clv_n:879})};
  const html=c.htmlDecision({decision:{...DEC,rejeu}},[pari('ok')],MAINTENANT);
  assert.match(html,/A-t-elle marché \? Pas encore tranché\./);
  assert.match(html,/depuis le 18\/10\/2026.*1\s095 paris retenus, 27 jours/s);
  assert.match(html,/Ses paris battent bien la clôture Pinnacle/);
  assert.match(html,/ROI \+1,3 % \[-6,6 ; \+9,3\] · 1\s095 réglés/);
  assert.match(html,/les 1\s851 autres paris uniques des mêmes jours/);
  for (const id of ['rejeu:retenus','rejeu:ecartes']) assert.ok(html.includes(`id="${c.decAncre(id)}"`),id);
  assert.match(html,/dec-etat attendre">Non tranché/);
  const gagnante=c.htmlDecision({decision:{...DEC,rejeu:{...rejeu,retenus:b({roi_ic:[0.5,9]})}}},[],MAINTENANT);
  assert.match(gagnante,/Oui, elle a gagné\./);assert.match(gagnante,/dec-etat jouer">Gagnante/);
});

test('filtres observés : un seul filtre testé, badge et chiffres ; rien sans bloc',()=>{
  const c=contexte();
  assert.equal(c.decHtmlObserves(undefined),'');
  const O={gel:'2026-11-26T04:00:00+00:00',alpha:0.05,min_clv:30,revoir_le:'2026-12-05',filtres:[
    {nom:'2 sources ou plus · écart ≥ 5 %',principal:false,paris:4,regles:0,roi:null,clv:null},
    {nom:'2 sources ou plus · écart ≥ 8 %',principal:true,prouve:false,paris:2,regles:2,roi:12.5,roi_ic:[-5,30],clv:9.1,clv_ic:[1,17],clv_n:2,clv_p:null}]};
  const h=c.decHtmlObserves(O);
  assert.match(h,/26\/11\/2026/);assert.match(h,/05\/12\/2026/);
  assert.equal((h.match(/badge en_cours/g)||[]).length,1);
  assert.match(h,/CLV Pinnacle \+9,10 %/);assert.match(h,/aucun pari réglé/);
});
