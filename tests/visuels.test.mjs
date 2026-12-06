import test from 'node:test';
import assert from 'node:assert/strict';
import vm from 'node:vm';
import {readFileSync} from 'node:fs';

const contexte=vm.createContext({
  e:s=>String(s??'').replaceAll('&','&amp;').replaceAll('<','&lt;').replaceAll('"','&quot;'),
  pct:x=>x==null?'—':String(x*100)+' %',eur:x=>String(x)+' €',signe:x=>x>0?'pos':x<0?'neg':''
});
vm.runInContext(readFileSync(new URL('../web/visuels.js',import.meta.url),'utf8'),contexte);
const fn=nom=>(...args)=>contexte[nom](...args);
test('les icônes inutilisées par la direction artistique ont disparu',()=>{
  assert.equal(typeof contexte.iconeSport,'undefined'); assert.equal(typeof contexte.monogrammeBookmaker,'undefined');
});
test('le mode jour/nuit est mémorisé et les valeurs inconnues reviennent à « auto »',()=>{
  const code=readFileSync(new URL('../web/interface.js',import.meta.url),'utf8');
  const controle={value:''},root={dataset:{}},sauves=[];
  const ctx=vm.createContext({document:{getElementById:()=>controle,documentElement:root},lire:()=>'<inconnu>',ecrire:(k,v)=>sauves.push([k,v])});
  vm.runInContext(code.slice(code.indexOf('function initialiserTheme'),code.indexOf('function connexion')),ctx);
  ctx.initialiserTheme();assert.equal(controle.value,'auto');assert.equal(root.dataset.theme,undefined);
  controle.value='nuit';controle.onchange();assert.equal(root.dataset.theme,'dark');assert.deepEqual(sauves,[['cv-theme-v1','nuit']]);
});

test('ligne témoin : attendu en pointillés, marge du hasard et verdict lisible',()=>{
  const svg=fn('grandeCourbe')([[0,10,5,20],[86400,40,8,25]]);
  assert.ok(svg.includes('temoin-bande') && svg.includes('stroke-dasharray="5 4"'));
  assert.ok(svg.includes('Conforme à l’attendu') && svg.includes('± 32 € de hasard') && svg.includes('Attendu <b>+8 €</b>'));
  assert.ok(fn('grandeCourbe')([[0,10,5,2],[86400,60,8,4]]).includes('Au-dessus de l’attendu'));
  assert.ok(fn('grandeCourbe')([[0,-10,5,2],[86400,-60,8,4]]).includes('En dessous de l’attendu'));
  const ancien=fn('grandeCourbe')([[0,10],[86400,20]]);                 // points sans témoin : courbe seule
  assert.ok(!ancien.includes('temoin') && ancien.includes('<path'));
  assert.ok(!/NaN|Infinity/.test(svg));
});
test('points depuis les paris : même calcul que le serveur, poids et paris non réglés ignorés',()=>{
  const pts=fn('pointsDepuisParis')([
    {gain:-10,mise:10,cote:3,cote_juste:2.5,regle_le:'2026-10-15T15:10:00Z'},
    {gain:12,mise:10,cote:2.2,cote_juste:2,regle_le:'2026-10-15T15:00:00Z'},
    {gain:null,mise:10,cote:2,cote_juste:1.9,regle_le:null}]);
  assert.equal(JSON.stringify(pts.map(p=>p.slice(1))),JSON.stringify([[12,1,11],[2,3,Math.round(Math.sqrt(337)*100)/100]]));   // autre contexte vm : comparaison par valeur
  const doubles=fn('pointsDepuisParis')([{gain:12,mise:10,cote:2.2,cote_juste:2,regle_le:'2026-10-15T15:00:00Z'}],()=>2);
  assert.equal(JSON.stringify(doubles[0].slice(1)),'[24,2,22]');
});

