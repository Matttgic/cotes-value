// Journal réel (web/journal.js) : réponse notée depuis l'ancre, mise réelle, slippage, réel vs théorique, import/export, limitation.
import test from 'node:test';
import assert from 'node:assert/strict';
import {readFileSync} from 'node:fs';
import vm from 'node:vm';

function charger() {
  const stock = {};
  const ctx = {localStorage: {getItem: k => stock[k] ?? null, setItem: (k, v) => { stock[k] = String(v); }},
    URLSearchParams, location: {hash: ''}, console};
  vm.createContext(ctx);
  vm.runInContext(readFileSync(new URL('../web/journal.js', import.meta.url), 'utf8'), ctx);
  return ctx;
}

test('une réponse valide est notée (avec ou sans mise), une ancre quelconque ignorée', () => {
  const c = charger();
  assert.equal(c.journalNoterDepuisAncre('#notifications?journal=abc123&r=joue&cote=2.15'), 'Noté : Joué.');
  assert.deepEqual({...c.journalLire().abc123, le: 0}, {r: 'joue', cote: 2.15, le: 0});
  assert.equal(c.journalNoterDepuisAncre('#notifications?journal=def456&r=joue&cote=2.40&mise=18.50'), 'Noté : Joué.');
  assert.deepEqual({...c.journalLire().def456, le: 0}, {r: 'joue', cote: 2.4, mise: 18.5, le: 0});
  assert.equal(c.journalNoterDepuisAncre('#notifications?journal=abc123&r=pirate'), '');
  assert.equal(c.journalNoterDepuisAncre('#bilan'), '');
});

test('bilan réel à la cote obtenue, mise réelle, slippage, comparatif théorique et bookmaker qui limite', () => {
  const c = charger();
  const fiches = [{id: 'a', statut: 'gagne', gain: 12, cote: 2.2, bookmaker: 'PMU'},
    {id: 'b', statut: 'perdu', gain: -10, cote: 2.0, bookmaker: 'PMU'},
    {id: 'f', statut: 'en_cours', gain: null, cote: 2.5, bookmaker: 'Unibet'},
    ...['c', 'd', 'e'].map(id => ({id, statut: 'en_cours', gain: null, cote: 1.9, bookmaker: 'Betclic'}))];
  const j = {a: {r: 'joue', cote: 2.1}, b: {r: 'joue', cote: null}, f: {r: 'joue', cote: 2.5, mise: 20},
    c: {r: 'plafonne'}, d: {r: 'plafonne'}, e: {r: 'plafonne'}};
  const B = c.journalBilan(j, fiches);
  assert.equal(B.regles, 2);
  assert.equal(B.enCours, 1);
  assert.equal(B.mises, 20);
  assert.equal(B.gain, 1);                       // +11 (2,10) − 10
  assert.equal(B.gainSimule, 2);                 // +12 (2,20) − 10
  assert.ok(B.slippage < 0);                     // 2,10 < 2,20 -> slippage négatif
  assert.deepEqual([...B.limites], ['Betclic']);
  assert.equal(B.comptes.plafonne, 3);
  assert.equal(B.parBook.PMU.gain, 1);
  // Mise réelle personnalisée prise en compte sur un pari gagné
  const B2 = c.journalBilan({a: {r: 'joue', cote: 2.1, mise: 25}}, fiches);
  assert.equal(B2.mises, 25);
  assert.equal(B2.gain, 27.5);                   // 25 × 1,10
  assert.equal(B2.gainSimule, 30);               // 25 × 1,20
});

test('edition, suppression et fusion import JSON sans écraser une entrée plus récente', () => {
  const c = charger();
  c.journalNoter('p1', 'joue', {cote: 2.0, mise: 15}, new Date('2026-12-04T12:00:00Z'));
  const f = c.journalFusionner(c.journalLire(), {
    p1: {r: 'refuse', cote: 1.9, le: '2026-12-04T11:00:00Z'},    // plus ancien : ignoré
    p2: {r: 'joue', cote: 2.3, mise: 12, le: '2026-12-04T12:30:00Z'},
    '../bad': {r: 'joue', cote: 2.0},
  });
  assert.equal(f.ajoutes, 1);
  assert.equal(f.journal.p1.r, 'joue');
  assert.equal(f.journal.p2.mise, 12);
  assert.equal('../bad' in f.journal, false);
  assert.equal(c.journalSupprimer('p1'), true);
  assert.equal('p1' in c.journalLire(), false);
});

test('synchronisation cloud fusionne distant et local sans écraser les plus récents', async () => {
  const token = 'a'.repeat(64);
  const stock = {'cv-pushover-v1': JSON.stringify(token)};
  let cloud = {
    p1: {r: 'joue', cote: 2.2, mise: 10, le: '2026-12-04T10:00:00Z'},
    p2: {r: 'plafonne', cote: 1.9, le: '2026-12-04T11:00:00Z'},
  };
  const appels = [];
  const ctx = {
    localStorage: {getItem: k => stock[k] ?? null, setItem: (k, v) => { stock[k] = String(v); }},
    URLSearchParams, location: {hash: ''}, console,
    D: {notifications: {api: 'https://example.test/cv-notifications'}},
    fetch: async (url, init) => {
      const body = JSON.parse(init.body);
      appels.push([url, body]);
      if (url.endsWith('/journal-lire')) return {ok: true, status: 200, json: async () => ({ok: true, entries: cloud})};
      if (url.endsWith('/journal-ecrire')) { cloud = body.entries; return {ok: true, status: 200, json: async () => ({ok: true})}; }
      return {ok: false, status: 404, json: async () => ({})};
    },
  };
  vm.createContext(ctx);
  vm.runInContext(readFileSync(new URL('../web/journal.js', import.meta.url), 'utf8'), ctx);
  ctx.journalNoter('p1', 'joue', {cote: 2.25, mise: 12}, new Date('2026-12-04T12:00:00Z'));
  const msg = await ctx.journalSyncCloud({explicite: true});
  assert.match(msg, /Synchronisé \(2 entrées\)/);
  assert.equal(ctx.journalLire().p1.cote, 2.25);
  assert.equal(ctx.journalLire().p2.r, 'plafonne');
  assert.equal(cloud.p1.cote, 2.25);
  assert.equal(appels.length, 2);
});
