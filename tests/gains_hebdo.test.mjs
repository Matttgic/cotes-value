// Bilan : gain de chaque semaine en barres (total, moyenne des semaines terminées) et tableau par semaine.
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

test('Barres : montant de chaque semaine, total et moyenne des semaines terminées', () => {
  const h = bourse().gainsHebdo(points, 0, maintenant);
  const montants = [...h.matchAll(/<text class="cv-montant"[^>]*>([^<]+)<\/text>/g)].map(m => m[1]);
  assert.deepEqual(montants, ['+30', '-10', '+5']);
  // Semaine gagnée vers le haut (verte), perdue vers le bas (rouge), semaine en cours en clair.
  assert.match(h, /<g class="cv-barre pos"><title>Semaine du 16 nov\. : \+30 €<\/title>/);
  assert.match(h, /<g class="cv-barre neg"><title>Semaine du 23 nov\. : -10 €<\/title>/);
  assert.match(h, /<g class="cv-barre pos en-cours"><title>Semaine du 30 nov\. \(en cours\) : \+5 €<\/title>/);
  assert.match(h, /Total <b class="pos">\+25 €<\/b> <small>sur 3 semaines<\/small>/);
  assert.match(h, /Moyenne <b class="pos">\+10 €<\/b> <small>par semaine terminée<\/small>/);   // (30 − 10) / 2
  assert.match(h, /Meilleure <b class="pos">\+30 €<\/b>/);
  assert.match(h, /Pire <b class="neg">-10 €<\/b>/);
  assert.match(h, /<b class="pos">2<\/b> gagnantes · <b class="neg">1<\/b> perdante/);
});

test('Barres : une perte va sous le zéro, un gain au-dessus', () => {
  const h = bourse().gainsHebdo(points, 0, maintenant);
  const zero = Number(h.match(/<line x1="\d+" x2="\d+" y1="([\d.]+)"/)[1]);
  const haut = re => Number(h.match(re)[1]);
  assert.equal(haut(/Semaine du 16 nov\. : \+30 €<\/title><rect x="[\d.]+" y="([\d.]+)" width="[\d.]+" height="([\d.]+)"/) < zero, true);
  assert.equal(haut(/Semaine du 23 nov\. : -10 €<\/title><rect x="[\d.]+" y="([\d.]+)"/), zero);
});

test('Barres : sur téléphone, les 8 dernières semaines, montants toujours écrits', () => {
  const beaucoup = Array.from({length: 16}, (_, i) => [t('2026-08-10T12:00:00Z') + i * 7 * 86400, (i % 2 ? -1 : 1) * 10 * i]);
  const h = bourse(300).gainsHebdo(beaucoup, 0, maintenant);
  assert.equal([...h.matchAll(/class="cv-montant"/g)].length, 8);
  assert.equal([...bourse(900).gainsHebdo(beaucoup, 0, maintenant).matchAll(/class="cv-montant"/g)].length, 16);
  // Total et décompte sur toutes les semaines de la période, pas seulement les 8 dessinées.
  const total = beaucoup.at(-1)[1];
  assert.match(h, new RegExp(`Total <b class="(pos|neg)">${total > 0 ? '\\+' : ''}${total} €</b> <small>sur 16 semaines</small>`));
  assert.match(h, /Graphique : les 8 dernières/);
});

test('Tableau par semaine : semaine de règlement à Paris, la plus récente en premier, semaine courante signalée', () => {
  const p = (regle_le, gain) => ({regle_le, gain});
  // Dimanche 29/11 23 h 30 à Paris (22 h 30 UTC) : encore la semaine du 23/11.
  const s = bourse().semainesParis([p('2026-11-24T10:00:00Z', 5), p('2026-11-29T22:30:00Z', -3),
    p('2026-11-30T08:00:00Z', 2), p('2026-11-30T09:00:00Z', null)], maintenant);
  assert.deepEqual(JSON.parse(JSON.stringify(s.map(x => [x.nom, x.liste.length, x.enCours]))),
    [['Sem. du 30 nov. (en cours)', 1, true], ['Sem. du 23 nov.', 2, false]]);
});

test('Bilan : barres puis tableau par semaine, sans étiquette « Meilleur ROI »', () => {
  const src = lire('modele.html');
  assert.match(src, /<div class="bu-courbe" id="bu-semaines-barres"><\/div>\n\s*<h3 class="bu-titre">Par semaine/);
  assert.match(src, /zoneBarres\.innerHTML = gainsHebdo\(pointsDepuisParis\(L\)\)/);
  assert.match(src, /tableBU\(semainesParis\(L\)\.slice\(0, 16\)\.map\(s => \[s\.nom, s\.liste\]\), false\)/);
  assert.doesNotMatch(src + lire('bourse.js'), /bougie/i);
});
