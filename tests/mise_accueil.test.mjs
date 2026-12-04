import test from 'node:test';
import assert from 'node:assert/strict';
import vm from 'node:vm';
import {readFileSync} from 'node:fs';
// Accueil › À jouer : mise arrondie à l'euro supérieur, comme l'alerte Pushover (cotes/recap_jouables.py › mise_arrondie).
const js=readFileSync(new URL('../web/accueil.js',import.meta.url),'utf8');
const bout=(debut)=>{const i=js.indexOf(debut);assert.ok(i>=0,debut);return js.slice(i,js.indexOf('\n}\n',i)+2);};
const contexte=(bankroll, mode='kelly')=>{
  const c=vm.createContext({miseMode:mode, enBankroll:x=>x==null?x:Number(x)*bankroll/1000,
    facteurSources:p=>Math.max(1,Math.min(3,Number(p.sources)||1))});
  vm.runInContext(`${bout('function miseArrondieAccueil')}\n${bout('function sourcesAccueil')}`,c);
  return c;
};

test('mise Kelly arrondie au supérieur, ramenée à la bankroll', ()=>{
  const c=contexte(1000);
  assert.equal(c.sourcesAccueil({mise_kelly:8.74, mise_fixe:10}), '<i class="acc-mise">Mise 9 €</i>');
  assert.equal(c.sourcesAccueil({mise_kelly:9.01}), '<i class="acc-mise">Mise 10 €</i>');
  assert.equal(contexte(1200).sourcesAccueil({mise_kelly:7.28}), '<i class="acc-mise">Mise 9 €</i>');
  assert.equal(c.sourcesAccueil({mise_kelly:0.2}), '<i class="acc-mise">Mise 1 €</i>');
});

test('plusieurs sources : mise unitaire arrondie puis multipliée', ()=>{
  assert.equal(contexte(1000).sourcesAccueil({mise_kelly:7.5, sources:2}),
    '<i class="acc-mise">Mise 16 € (2 × 8 €)</i><small class="acc-ref">2 sources</small>');
});

test('mode fixe et pari sans mise', ()=>{
  assert.equal(contexte(1000,'fixe').sourcesAccueil({mise_kelly:7.5, mise_fixe:10}), '<i class="acc-mise">Mise 10 €</i>');
  assert.equal(contexte(1000).sourcesAccueil({}), '');
  assert.equal(contexte(1000).sourcesAccueil({sources:2}), '<i class="acc-mise">2 sources · mise ×2</i>');
});

test('plafond par ticket : mise × sources, 5 % de la bankroll au plus (04/12/2026)', ()=>{
  const c=contexte(1000); c.D={plafond_ticket:50};
  assert.equal(c.sourcesAccueil({mise_kelly:34, sources:3}),
    '<i class="acc-mise">Mise 48 € (3 × 16 €)</i><small class="acc-ref">3 sources</small>');
  assert.equal(c.sourcesAccueil({mise_kelly:20, sources:2}),
    '<i class="acc-mise">Mise 40 € (2 × 20 €)</i><small class="acc-ref">2 sources</small>');
  const g=contexte(2000); g.D={plafond_ticket:50};
  assert.equal(g.sourcesAccueil({mise_kelly:34, sources:3}),
    '<i class="acc-mise">Mise 99 € (3 × 33 €)</i><small class="acc-ref">3 sources</small>');
  // une source : l'arrondi au supérieur ne dépasse pas non plus le plafond (1 050 € : 5 % = 52,50 €)
  const h=contexte(1050); h.D={plafond_ticket:50};
  assert.equal(h.sourcesAccueil({mise_kelly:50}), '<i class="acc-mise">Mise 52 €</i>');
});
