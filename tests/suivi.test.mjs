import {readFileSync} from 'node:fs';
import vm from 'node:vm';
import test from 'node:test';
import assert from 'node:assert/strict';
const source=readFileSync(new URL('../web/suivi.js',import.meta.url),'utf8');
const mem={};
const c=vm.createContext({Intl,Date,JSON,Object,Number,Set,lire:k=>mem[k]??null,ecrire:(k,v)=>{mem[k]=v;},e:s=>String(s??''),D:{}});
vm.runInContext(source,c);
const at=s=>Date.parse(s);
const eq=(a,b)=>assert.equal(JSON.stringify(a),JSON.stringify(b));

test('Cocher ouvre une période, décocher la ferme, recocher en ouvre une autre',()=>{
  let etat=c.suiviSynchroniser({}, ['pin2','pol1'], at('2026-10-20T10:00:00Z'));
  eq(etat.pin2,[[at('2026-10-20T10:00:00Z'),null]]);
  etat=c.suiviSynchroniser(etat, ['pin2'], at('2026-10-20T12:00:00Z'));
  eq(etat.pol1,[[at('2026-10-20T10:00:00Z'),at('2026-10-20T12:00:00Z')]]);
  assert.equal(etat.pin2[0][1],null);
  etat=c.suiviSynchroniser(etat, ['pin2','pol1'], at('2026-10-20T14:00:00Z'));
  assert.equal(etat.pol1.length,2);
  assert.equal(vm.runInContext('suiviCompte',c)(etat.pol1,at('2026-10-20T11:00:00Z')),true);
  assert.equal(vm.runInContext('suiviCompte',c)(etat.pol1,at('2026-10-20T13:00:00Z')),false);   // décochée : plus de paris
  assert.equal(vm.runInContext('suiviCompte',c)(etat.pol1,at('2026-10-20T15:00:00Z')),true);
});

test('Début imposé à l’amorçage (abonnement existant)',()=>{
  const etat=c.suiviSynchroniser({}, ['pin2'], at('2026-10-20T14:00:00Z'), at('2026-10-20T10:00:00Z'));
  assert.equal(etat.pin2[0][0],at('2026-10-20T10:00:00Z'));
});

const prises=[
  {id:1,detecte:'2026-10-20T11:00:00Z',statut:'gagne',cote:2,strategies:['pin2'],unique_bilan:true},   // avant la coche
  {id:2,detecte:'2026-10-20T12:30:00Z',statut:'gagne',cote:2,gain:10,strategies:['pin2','pol1'],unique_bilan:true},
  {id:3,detecte:'2026-10-20T13:00:00Z',statut:'perdu',cote:1.8,strategies:['pol1']},                    // pol1 décochée
  {id:4,detecte:'2026-10-20T13:30:00Z',statut:'en_cours',cote:1.5,strategies:['pin2'],convergence:true},
];
const etat={pin2:[[at('2026-10-20T12:00:00Z'),null]],pol1:[[at('2026-10-20T12:00:00Z'),at('2026-10-20T12:45:00Z')]]};

test('Seules les prises détectées pendant la coche comptent, avec leurs puces',()=>{
  const l=c.suiviPrises(prises,{etat});
  eq(l.map(p=>p.id),[2,4]);
  eq([...l[0].suivies].sort(),['pin2','pol1']);
  eq(l[1].suivies,['pin2']);
});

test('Filtre de période et bilan',()=>{
  const b=c.suiviBornes('2026-10-20','2026-10-20');
  assert.equal(b.depuis,at('2026-10-19T22:00:00Z'));          // minuit à Paris (UTC+2)
  assert.equal(b.jusqua,at('2026-10-20T22:00:00Z'));
  assert.equal(c.suiviBornes('2026-10-25','2026-10-25').depuis,at('2026-10-24T22:00:00Z'));
  assert.equal(c.suiviBornes('2026-10-26','').depuis,at('2026-10-25T23:00:00Z'));   // heure d’hiver
  const l=c.suiviPrises(prises,{etat,depuis:at('2026-10-20T13:00:00Z')});
  eq(l.map(p=>p.id),[4]);
  const r=c.suiviBilan(c.suiviPrises(prises,{etat}));
  assert.equal(r.regles,1); assert.equal(r.gains,10); assert.equal(r.en_cours,1); assert.equal(r.roi,1);
  eq(c.suiviPrises(prises,{unique:true}).map(p=>p.id),[1,2]);
});

test('Un pari pris par trois stratégies compte trois mises dans « Toutes », une dans la vue d’une stratégie',()=>{
  const p={statut:'perdu',cote:2,suivies:['a','b','c']};
  const tout=c.suiviBilan([p],q=>q.suivies.length);
  assert.equal(tout.gains,-30); assert.equal(tout.mises,30); assert.equal(tout.regles,3); assert.equal(tout.roi,-1);
  assert.equal(c.suiviBilan([p]).gains,-10);
  const g=c.suiviBilan([{statut:'gagne',cote:1.5,suivies:['a','b']},{statut:'en_cours',suivies:['a','b','c']}],q=>q.suivies.length);
  assert.equal(g.gains,10); assert.equal(g.en_cours,3); assert.equal(g.regles,2);
});

// Mise Kelly : « Mes stratégies » recalcule ses gains avec la mise Kelly de chaque pari
test('prisesSuivi suit la mise des bilans (fixe ou Kelly)', async () => {
  const fs = await import('node:fs');
  const src = fs.readFileSync(new URL('../web/suivi.js', import.meta.url), 'utf8');
  const D = {catalogue: {champs: ['id', 'mise', 'mise_kelly', 'gain'], lignes: [['a', 10, 4, 12], ['b', 10, 6, -10], ['c', 10, 5, null]]}};
  const corps = src.slice(src.indexOf('function suiviObjets'), src.indexOf('// Prises détectées'))
    + src.slice(src.indexOf('let prisesCache'), src.indexOf('function datesHtml'));
  const fabrique = new Function('D', 'miseMode', corps + '; return prisesSuivi;');
  const fixe = fabrique(D, 'fixe')();
  assert.deepEqual(fixe.map(p => [p.mise, p.gain]), [[10, 12], [10, -10], [10, null]]);
  const kelly = fabrique(D, 'kelly')();
  assert.deepEqual(kelly.map(p => [p.mise, p.gain]), [[4, 4.8], [6, -6], [5, null]]);
});

test('les stratégies Pushover entrent dans « Mes stratégies » et le suivi Chrome se clôt sans perdre son historique', () => {
  for (const k of Object.keys(mem)) delete mem[k];
  const cle = 'cv-suivi-strategies-v1';
  c.suiviPushover(['qwen_persistence', 'coeur_value']);
  let etat = JSON.parse(mem[cle]);
  assert.deepEqual(Object.keys(etat).sort(), ['coeur_value', 'qwen_persistence']);
  assert.equal(etat.qwen_persistence[0][0], Date.parse('2026-10-25T12:44:00Z'));      // suivi depuis le choix sur le site
  mem['cv-notifications-v1'] = JSON.stringify({enabled: true, strategies: ['claude_prudent']});
  c.suiviEnregistrer(['claude_prudent']); // simule une période ouverte avec l’ancienne version
  etat = JSON.parse(mem[cle]);
  assert.deepEqual(Object.keys(etat).sort(), ['claude_prudent', 'coeur_value', 'qwen_persistence']);
  assert.ok(Object.values(etat).every(l => l[l.length - 1][1] == null));
  c.suiviPushover(['coeur_value']);                                                    // décoche Pushover de Qwen : arrêtée
  etat = JSON.parse(mem[cle]);
  assert.notEqual(etat.qwen_persistence[0][1], null);
  assert.notEqual(etat.claude_prudent[0][1], null);
  assert.equal(etat.coeur_value[0][1], null);
});
test('repartir de zéro et retirer une stratégie arrêtée',()=>{
  const etat={a:[[1,5],[8,null]],b:[[2,6]],c:[[3,null]]};
  eq(c.suiviRepartir(etat,100),{a:[[100,null]],c:[[100,null]]});
  eq(Object.keys(c.suiviRetirer(etat,'b')),['a','c']);
  eq(c.suiviRetirer(etat,'a'),etat);              // encore cochée : gardée
  eq(etat.b,[[2,6]]);                                 // l'original n'est pas modifié
});

test('les bases du Bilan suivies dans « Mes stratégies » : référence et paris uniques, sans colonne de plus', () => {
  const etat = {base_pinnacle: [[at('2026-11-01T00:00:00Z'), null]], base_uniques: [[at('2026-11-01T00:00:00Z'), null]]};
  const prises = [
    {id: 'a', detecte: '2026-11-02T10:00:00Z', reference: 'Pinnacle', unique_bilan: true, strategies: [], regles: []},
    {id: 'b', detecte: '2026-11-02T10:05:00Z', reference: 'Polymarket', unique_bilan: false, strategies: [], regles: []},
    {id: 'c', detecte: '2026-11-02T10:06:00Z', reference: 'Pinnacle', unique_bilan: false},
    {id: 'd', detecte: '2026-10-30T10:00:00Z', reference: 'Pinnacle', unique_bilan: true}];
  const out = c.suiviPrises(prises, {etat});
  eq(out.map(p => [p.id, p.suivies]), [['a', ['base_pinnacle', 'base_uniques']], ['c', ['base_pinnacle']]]);
});

test('bilan de chaque base depuis le 14/10, ramené à 10 € par pari', () => {
  const prises = [
    {detecte: '2026-11-02T10:00:00Z', reference: 'Pinnacle', unique_bilan: true, statut: 'gagne', mise: 20, gain: 20, cote: 2},
    {detecte: '2026-11-02T10:05:00Z', reference: 'Pinnacle', unique_bilan: false, statut: 'perdu', mise: 5, gain: -5},
    {detecte: '2026-11-02T10:06:00Z', reference: 'Polymarket', unique_bilan: true, statut: 'en_cours'},
    {detecte: '2026-10-13T10:00:00Z', reference: 'Pinnacle', unique_bilan: true, statut: 'gagne', gain: 10}];   // avant le suivi
  const b = c.bilansBases(prises, at('2026-10-24T12:00:00Z'));
  const pin = b.get('base_pinnacle'), uni = b.get('base_uniques');
  eq([pin.paris, pin.regles, pin.gagnes, pin.gain, pin.roi, pin.jours], [2, 2, 1, 0, 0, 10]);
  eq([uni.paris, uni.regles, uni.gagnes, uni.gain, uni.attente], [2, 1, 1, 10, 1]);
  assert.equal(b.get('base_polymarket').attente, 1);
});

test('repartir de zéro pour une seule stratégie laisse les autres intactes',()=>{
  const etat={a:[[100,null]],b:[[50,80],[90,null]],c:[[10,20]]};
  const un=c.suiviRepartir(etat,500,'a');
  eq(un.a,[[500,null]]);eq(un.b,etat.b);eq(un.c,etat.c);           // b et c gardent leur historique, c arrêtée aussi
  eq(c.suiviRepartir(etat,500,'c').c,etat.c);                      // une stratégie arrêtée ne redémarre pas
  const tout=c.suiviRepartir(etat,500);                            // sans clé : comportement d'avant
  eq(tout,{a:[[500,null]],b:[[500,null]]});
  assert.notEqual(un.b,etat.b);                                    // copie, pas la même liste
});

test('Plusieurs mises : la carte affiche la mise totale, le détail en petit',()=>{
  const f=vm.runInContext('texteMiseSuivi',c);
  assert.equal(f(10,1),' · mise 10,00 €');
  assert.equal(f(null,1),'');
  const deux=f(10,2);
  assert.match(deux,/mise totale 20,00 €/); assert.match(deux,/\(2 × 10,00 €\)/); assert.match(deux,/title="2 mises de 10,00 €"/);
  assert.match(f(null,3),/mise totale 30,00 €/);
  assert.match(f(12.5,2),/mise totale 25,00 €/);
});

test('Heures des notifications : un pari par sélection, heure de Paris, stratégies choisies seulement',()=>{
  const maintenant=at('2026-11-19T20:00:00Z');
  const p=(id,detecte,plus={})=>({id,detecte,match_id:'m'+id,marche:'VAINQUEUR',periode:'MATCH',ligne:null,issue:'DOM',reference:'Matchbook',...plus});
  const prises=[p('a','2026-11-19T17:30:00Z'),                                   // 18 h à Paris
    p('a2','2026-11-19T17:35:00Z',{match_id:'ma',reference:'Consensus'}),       // même sélection que « a » : comptée une fois
    p('b','2026-11-18T07:10:00Z'),                                             // 8 h
    p('c','2026-11-18T07:20:00Z',{reference:'Polymarket'}),                    // stratégie non choisie
    p('d','2026-09-01T07:20:00Z')];                                            // hors des 30 jours
  prises[1].match_id='ma'; prises[0].match_id='ma';
  const r=c.suiviHeures(prises,['base_matchbook','base_consensus'],maintenant);
  assert.equal(r.n,2);assert.equal(r.heures[18],1);assert.equal(r.heures[8],1);assert.equal(r.jours,2);
  assert.match(c.heuresHtml({...r,cles:2}),/Environ 1 par jour/);
  assert.match(c.heuresHtml({heures:Array(24).fill(0),n:0,jours:0,cles:1}),/Pas encore de paris/);
});
