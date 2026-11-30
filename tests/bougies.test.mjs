// Bilan : gain de chaque semaine sous les bougies (total, moyenne des semaines terminées) et tableau par semaine.
import {readFileSync} from 'node:fs';
import vm from 'node:vm';
import test from 'node:test';
import assert from 'node:assert/strict';

const lire = f => readFileSync(new URL('../web/' + f, import.meta.url), 'utf8');

function bourse(largeur = 900) {
  const c = vm.createContext({visuelBankroll: v => v, dimensionsCourbe: () => ({W: largeur, H: 240}), e: String});
  vm.runInContext(lire('bourse.js'), c);
  return c;
}
const t = iso => Math.floor(Date.parse(iso) / 1000);
// Gain cumulé : semaine du 16/11 +30 € (+50 puis −20), semaine du 23/11 −10 €, semaine du 30/11 (en cours) +5 €.
const points = [[t('2026-11-17T10:00:00Z'), 50], [t('2026-11-22T21:00:00Z'), 30], [t('2026-11-24T10:00:00Z'), 20],
  [t('2026-11-30T12:00:00Z'), 25]];
const maintenant = Date.parse('2026-11-30T18:00:00Z');

test('Bougies : montant de chaque semaine, total et moyenne des semaines terminées', () => {
  const h = bourse().bougiesHebdo(points, 0, maintenant);
  const montants = [...h.matchAll(/<text class="cv-montant"[^>]*>([^<]+)<\/text>/g)].map(m => m[1]);
  assert.deepEqual(montants, ['+30', '-10', '+5']);
  assert.match(h, /Total <b class="pos">\+25 €<\/b> <small>sur 3 semaines<\/small>/);
  assert.match(h, /Moyenne <b class="pos">\+10 €<\/b> <small>par semaine terminée<\/small>/);   // (30 − 10) / 2
  assert.match(h, /Meilleure <b class="pos">\+30 €<\/b>/);
  assert.match(h, /Pire <b class="neg">-10 €<\/b>/);
});

test('Bougies : sans place (téléphone, 16 semaines), pas de montant sur le dessin mais le total reste', () => {
  const beaucoup = Array.from({length: 16}, (_, i) => [t('2026-08-10T12:00:00Z') + i * 7 * 86400, (i % 2 ? -1 : 1) * 10 * i]);
  const h = bourse(300).bougiesHebdo(beaucoup, 0, maintenant);
  assert.doesNotMatch(h, /cv-montant/);
  assert.match(h, /Total <b/);
});

test('Tableau par semaine : semaine de règlement à Paris, la plus récente en premier, semaine courante signalée', () => {
  const p = (regle_le, gain) => ({regle_le, gain});
  // Dimanche 29/11 23 h 30 à Paris (22 h 30 UTC) : encore la semaine du 23/11.
  const s = bourse().semainesParis([p('2026-11-24T10:00:00Z', 5), p('2026-11-29T22:30:00Z', -3),
    p('2026-11-30T08:00:00Z', 2), p('2026-11-30T09:00:00Z', null)], maintenant);
  assert.deepEqual(JSON.parse(JSON.stringify(s.map(x => [x.nom, x.liste.length, x.enCours]))),
    [['Sem. du 30 nov. (en cours)', 1, true], ['Sem. du 23 nov.', 2, false]]);
});

test('Bilan : tableau par semaine branché sous les bougies, sans étiquette « Meilleur ROI »', () => {
  const src = lire('modele.html');
  assert.match(src, /<div class="bu-courbe" id="bu-bougies"><\/div>\n\s*<h3 class="bu-titre">Par semaine/);
  assert.match(src, /tableBU\(semainesParis\(L\)\.slice\(0, 16\)\.map\(s => \[s\.nom, s\.liste\]\), false\)/);
});
