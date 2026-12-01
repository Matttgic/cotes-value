// Page Défis : défis et missions des bookmakers (Unibet lus à chaque relevé ; Winamax, Betclic, PMU et missions
// personnelles saisis ici, texte collé). Pour chaque défi, les paris de la réserve du relevé (defis.json,
// cotes/defis.py) qui remplissent ses conditions et rapportent le plus d'après la cote juste :
//   espérance = mise × (cote × p − 1) + récompense × taux × P(récompense)
// P(récompense) = p (défi gagnant), 1 (pari placé) ou 1 − p (remboursé si perdant) ; taux = conversion d'un freebet
// chez le bookmaker (médiane du relevé, page Euria), 1 pour une récompense en argent. Combiné : matchs différents,
// cote et chance multipliées.
const DF_CLE = 'cv-defis-perso';
const DF_BOOKS = ['Winamax', 'Betclic', 'Unibet', 'PMU'];
const DF_COMBOS_MAX = 60000;
// [sport nommé, compétition propre au sport, code de la réserve] ; un sport nommé l'emporte sur les compétitions
// (« Basketball Champions League » : basket, pas football).
const DF_SPORTS = [[/football am[ée]ricain/i, /\bnfl\b/i, 'football_americain'],
  [/basket/i, /\bw?nba\b|euroleague|euroligue|eurocup|eurocoupe|betclic [ée]lite/i, 'basket'],
  [/tennis/i, /\batp\b|\bwta\b|roland[- ]garros|wimbledon|\bus open\b|open d'australie/i, 'tennis'],
  [/hockey/i, /\bnhl\b|\bkhl\b|\bahl\b/i, 'hockey'], [/rugby/i, /top 14|pro d2|six nations/i, 'rugby'],
  [/handball/i, /starligue/i, 'handball'], [/volley/i, null, 'volley'], [/baseball/i, /\bmlb\b/i, 'baseball'],
  [/snooker/i, null, 'snooker'],
  [/football|\bfoot\b|soccer/i, /ligue 1|ligue 2|premier league|la ?liga|serie a\b|bundesliga|ligue des champions|champions league|ligue europa|europa league|conf[ée]rence league|ligue conf[ée]rence|coupe de france/i, 'football']];
const DF_TOUS_SPORTS = /tous (?:les )?sports|multi-?sports?|n['’]importe quel sport|tout sport/i;
// [motif dans le texte du défi, motif dans le nom de compétition du bookmaker (sans accents, minuscules)]
const DF_LIGUES = [[/ligue 1\b/i, /ligue 1(?!\d)/], [/ligue 2\b/i, /ligue 2(?!\d)/], [/premier league/i, /premier league/],
  [/la ?liga\b|liga espagnole/i, /la ?liga(?! ?2)|primera division/], [/serie a\b/i, /serie a\b/],
  [/bundesliga/i, /bundesliga(?! ?2)/], [/ligue des champions|champions league/i, /ligue des champions|champions league/],
  [/ligue europa|europa league/i, /ligue europa|europa league/], [/conf[ée]rence league|ligue conf[ée]rence/i, /conference/],
  [/\bnba\b/i, /\bnba\b/], [/euroleague|euroligue/i, /euroleague|euroligue/], [/\bnhl\b/i, /\bnhl\b/],
  [/top 14/i, /top 14/], [/\bnfl\b/i, /\bnfl\b/], [/coupe de france/i, /coupe de france/]];
// marché demandé -> codes de cotes/marches.py (match entier) ; null : n'importe quel marché
const DF_MARCHES = [[/buteur|passeur|joueur|marqueur|\btirs?\b|cartons?|corners?|score exact/i, 'non couvert'],
  [/les deux [ée]quipes marquent/i, ['BOTH_TEAMS_TO_SCORE']], [/double chance/i, ['DOUBLE_CHANCE']],
  [/handicap/i, ['HANDICAP', 'HANDICAP_3', 'JEUX_HANDICAP', 'SETS_HANDICAP']],
  [/plus\s*\/\s*moins|\btotal|nombre de (?:buts|points|jeux)|over|under/i, ['TOTAL', 'TOTAL_DOM', 'TOTAL_EXT', 'TOTAL_JEUX', 'TOTAL_SETS']],
  [/r[ée]sultat|1n2|vainqueur|victoire|gagnant du match|face [àa] face/i, ['RESULTAT_1N2', 'VAINQUEUR']]];

let DF = null, dfLuA = 0;
const dfNorm = s => String(s ?? '').normalize('NFD').replace(/[̀-ͯ]/g, '').toLowerCase();
const dfNombre = s => { const x = Number(String(s ?? '').replace(',', '.')); return Number.isFinite(x) && x > 0 ? x : null; };
const dfEur = x => (x > 0 ? '+' : x < 0 ? '−' : '') + Math.abs(x).toFixed(2).replace('.', ',') + ' €';
const dfMontant = x => Number(x).toLocaleString('fr-FR', {maximumFractionDigits: 2}) + ' €';
const dfCote = x => Number(x).toFixed(2).replace('.', ',');
const dfPct = x => (100 * x).toFixed(x < 0.1 ? 1 : 0).replace('.', ',') + ' %';
const dfQuand = s => { const t = new Date(s); return isNaN(t) ? '' : t.toLocaleString('fr-FR', {timeZone: 'Europe/Paris',
  weekday: 'short', day: '2-digit', month: '2-digit', hour: '2-digit', minute: '2-digit'}).replace(':', 'h'); };

// Conditions lues dans un texte de défi (collé, ou description d'un défi lu) ; seulement ce qui est trouvé.
function dfLireTexte(texte) {
  const s = ' ' + String(texte || '').replace(/\s+/g, ' ') + ' ', x = {};
  const NB = '(\\d+(?:[.,]\\d+)?)';
  const n = (...motifs) => { for (const re of motifs) { const m = s.match(re); if (m) return dfNombre(m[1]); } return null; };
  const combine = /combin[ée]/i.test(s), simple = /\bsimples?\b/i.test(s);
  x.type = combine && simple ? 'les_deux' : combine ? 'combine' : simple ? 'simple' : undefined;
  x.n_min = n(/nombre (?:minimum|min\.?) de s[ée]lections?\s*:?\s*(\d+)/i, /(?:au moins|minimum|min\.?)\s*(\d+)\s*s[ée]lections?/i,
    /(\d+)\s*s[ée]lections?\s*(?:minimum|min\b|ou plus|et plus|au moins)/i, /combin[ée]s? (?:de|à)\s*(\d+)\s*(?:s[ée]lections?|matchs?)/i);
  x.cote_min = n(new RegExp(`c[oô]te (?:minimum|min\\.?|minimale) par s[ée]lection\\s*:?\\s*${NB}`, 'i'),
    new RegExp(`c[oô]t[ée]e?s?\\s*(?:minimum|min\\.?|minimale|d'au moins|au moins)?\\s*(?:de|à|:|≥|>=)?\\s*${NB}\\s*(?:minimum|min\\.?)?\\s*(?:par|pour chaque|sur chaque|chaque) s[ée]lection`, 'i'),
    new RegExp(`(?:par|chaque) s[ée]lection\\s*(?:doit être|doit etre)?\\s*c[oô]t[ée]e?s?\\s*(?:minimum|min\\.?|d'au moins|au moins|à|de|:|≥|>=|\\s)*${NB}`, 'i'));
  x.cote_totale_min = n(new RegExp(`c[oô]tes?\\s*(?:totale|globale|combin[ée]e|du combin[ée]|finale)\\s*(?:minimum|min\\.?|minimale|d'au moins|au moins|de|à|:|≥|>=|\\s)*${NB}`, 'i'));
  if (x.cote_min == null && x.cote_totale_min == null) {          // « coté à 3 », « cote minimum de 1,80 »
    const g = n(new RegExp(`c[oô]t[ée]e?s?\\s*(?:minimum|min\\.?|minimale|d'au moins|au moins|à|de|:|≥|>=|\\s)+${NB}`, 'i'));
    // combiné ou « simple ou combiné » : la cote du pari entier ; simple : la même chose
    if (g != null) { if (x.type === 'combine' || x.type === 'les_deux') x.cote_totale_min = g; else x.cote_min = g; }
  }
  x.mise_min = n(new RegExp(`mise\\s*(?:minimum|min\\.?|minimale)?\\s*(?:de|:|≥|>=)?\\s*${NB}\\s*(?:€|euros?)`, 'i'),
    new RegExp(`(?:miser|parier|jouer)\\s*(?:au moins|minimum)\\s*${NB}\\s*(?:€|euros?)`, 'i'));
  const r1 = s.match(/(\d+(?:[.,]\d+)?)\s*(?:€|euros?)\s*(?:offerts?\s*)?(?:de |en |d'|sous forme de )?\s*(free ?bets?|paris? gratuits?|bonus ?bets?|bonus|cash|argent r[ée]el)/i);
  const r2 = s.match(/(free ?bets?|bonus ?bets?|paris? gratuits?)\s*(?:de|d'une valeur de|à hauteur de)\s*(\d+(?:[.,]\d+)?)\s*(?:€|euros?)/i);
  if (r1) { x.recompense = dfNombre(r1[1]); x.nature = /cash|argent/i.test(r1[2]) ? 'CASH' : 'FREEBET'; }
  else if (r2) { x.recompense = dfNombre(r2[2]); x.nature = 'FREEBET'; }
  if (/rembours/i.test(s) && /perdant|perdu|perds/i.test(s)) x.condition = 'perdant';
  else if (/gagnant|si (?:tu gagnes|ton pari (?:est )?gagn|le pari passe)|pari gagné/i.test(s)) x.condition = 'gagnant';
  else if (x.recompense && /\b(?:place|placer|joue|jouer|parie|parier)\b/i.test(s)) x.condition = 'place';
  if (/\blive\b|en direct/i.test(s) && !/pr[ée][- ]?match/i.test(s)) x.live = true;
  for (const k of Object.keys(x)) if (x[k] == null) delete x[k];
  return x;
}

// Sports cités dans un texte : ['*'] pour « tous sports », sinon les sports nommés, à défaut ceux de leurs compétitions.
function dfSports(texte) {
  const t = String(texte || ''), sans = t.replace(/football am[ée]ricain/gi, ' ');
  if (DF_TOUS_SPORTS.test(t)) return ['*'];
  const noms = DF_SPORTS.filter(([nom, , code]) => nom.test(code === 'football' ? sans : t)).map(x => x[2]);
  return noms.length ? noms : DF_SPORTS.filter(([, comp]) => comp && comp.test(t)).map(x => x[2]);
}

// Lignes « Sports éligibles : … », « Compétition : … » d'une description (l'ordre de lecture d'un défi lu).
const dfLignes = (texte, re) => String(texte || '').split(/\n|•|\s-\s/).map(l => (l.match(re) || [])[1]).filter(Boolean).join(' . ');
const DF_LIGNE_SPORT = /\bsports?\s*(?:[ée]ligibles?|concern[ée]s?|autoris[ée]s?|accept[ée]s?|retenus?)?\s*:\s*(.+)/i;
const DF_LIGNE_COMPET = /\b(?:comp[ée]titions?|championnats?|ligues?)\s*(?:[ée]ligibles?|concern[ée]e?s?|autoris[ée]e?s?|accept[ée]e?s?|retenu?e?s?)?\s*:\s*(.+)/i;

// Premier texte (dans l'ordre donné) qui cite un sport : [sports, n° du texte] ; [[], -1] si aucun.
function dfPremierSport(textes) {
  for (let i = 0; i < textes.length; i++) { const s = dfSports(textes[i]); if (s.length) return [s, i]; }
  return [[], -1];
}

// Compétitions et marché d'un texte (support, marché) : filtres de la réserve.
function dfPerimetre(support, marche) {
  const t = String(support || ''), out = {ligues: [], marches: null, non_couvert: null};
  for (const [re, re_book] of DF_LIGUES) if (re.test(t)) out.ligues.push(re_book);
  // « "Joueur buteur ou passeur décisif (…)" uniquement » -> Joueur buteur ou passeur décisif (…)
  const m = String(marche || '').replace(/\s*\buniquement\b\s*/i, ' ').replace(/["«»“”]/g, '').trim();
  if (m && !/^(toutes?|tous)\b/i.test(m)) {
    const trouve = DF_MARCHES.find(([re]) => re.test(m));
    if (!trouve) out.non_couvert = `marché « ${m.slice(0, 80)} » sans cote juste chez nos références`;
    else if (trouve[1] === 'non couvert') out.non_couvert = `marché « ${m.slice(0, 80)} » (paris joueurs, score exact…) sans cote juste chez nos références`;
    else out.marches = trouve[1];
  }
  return out;
}

// Sports d'un défi lu, du plus sûr au moins sûr : lignes « Sports éligibles : … », support, objectif, titre,
// conditions, description. Le titre a le dernier mot : un sport qu'il nomme et que la source retenue ne contient pas
// rend le défi ambigu (pas de conseil) ; « tous sports » face à un titre qui nomme un sport : le sport du titre.
const DF_ORIGINES = ['les conditions du défi', 'le support', 'l’objectif', 'le titre', 'les conditions', 'la description'];
function dfSportsLus(d) {
  const titre = [d.titre, d.sous_titre].filter(Boolean).join(' . '), texte = [d.texte, d.conditions].join('\n');
  const [sports, i] = dfPremierSport([dfLignes(texte, DF_LIGNE_SPORT), d.support, d.objectif, titre, d.conditions, d.texte]);
  const duTitre = dfSports(titre).filter(s => s !== '*');
  if (sports[0] === '*') return duTitre.length ? {sports: duTitre, origine: 'le titre'} : {sports: [], origine: DF_ORIGINES[i]};
  if (duTitre.length && sports.length && !sports.some(s => duTitre.includes(s)))
    return {sports, origine: DF_ORIGINES[i], conflit: `le titre parle de ${duTitre.map(nomSportDf).join(', ')}, ${DF_ORIGINES[i]} de ${sports.map(nomSportDf).join(', ')}`};
  return {sports, origine: i < 0 ? null : DF_ORIGINES[i]};
}

// Critères complets d'un défi : champs lus (ou saisis) d'abord, texte ensuite pour ce qui manque.
// Défi saisi ici (``manuel``) : seulement les champs du formulaire. Défi lu : champs du bookmaker, puis son texte pour
// ce qui manque (mise, sélections…) ; sport et compétitions lus du plus sûr au moins sûr (dfSportsLus).
function dfCriteres(d) {
  const lu = d.manuel ? {} : dfLireTexte([d.objectif, d.texte].filter(Boolean).join(' . '));
  const titre = [d.titre, d.sous_titre].filter(Boolean).join(' . ');
  // compétitions : la première source qui en nomme une (lignes « Compétitions : … », support, objectif, titre, conditions)
  const sources = d.manuel ? [''] : [dfLignes([d.texte, d.conditions].join('\n'), DF_LIGNE_COMPET), d.support, d.objectif, titre, d.conditions];
  const per = sources.map(t => dfPerimetre(t, d.marche)).find(x => x.ligues.length) || dfPerimetre('', d.marche);
  const sp = d.manuel ? {sports: d.sport ? [d.sport] : [], origine: d.sport ? 'le formulaire' : null} : dfSportsLus(d);
  if (d.competition) {
    const connue = DF_LIGUES.find(([r]) => r.test(d.competition));
    per.ligues = [connue ? connue[1] : new RegExp(dfNorm(d.competition).replace(/[.*+?^${}()|[\]\\]/g, '\\$&'))];
  }
  const type = d.type || lu.type || (d.n_min > 1 || lu.n_min > 1 ? 'combine' : 'simple');
  const rec = d.recompense && typeof d.recompense === 'object' ? d.recompense : null;
  const totale = d.cote_totale_min ?? lu.cote_totale_min ?? null;
  const mise = d.mise || d.mise_min || lu.mise_min;
  // défi lu sans aucune condition de pari (ni objectif du bookmaker, ni type, sélections, cote ou mise dans son texte) :
  // tirage au sort, cagnotte, inscription… rien à jouer
  const sans_pari = !d.manuel && !d.objectif && !d.type && d.cote_min == null && d.mise_min == null
    && !['type', 'n_min', 'cote_min', 'cote_totale_min', 'mise_min'].some(k => lu[k] != null);
  const brut = [titre, d.objectif, d.texte].join(' ');
  // n_min : sélections d'un combiné (« simple ou combiné » : le simple est essayé aussi)
  return {bookmaker: d.bookmaker, type, n_min: type === 'simple' ? 1 : Math.max(2, d.n_min || lu.n_min || 2),
    // cote minimale lue sans précision (Unibet « minimalOdd ») : exigée de chaque sélection, ce qui suffit toujours
    cote_min: d.cote_min ?? lu.cote_min ?? null, cote_totale_min: totale,
    mise: mise || 10, mise_connue: !!mise,
    // défi lu sans récompense chiffrée (cagnotte à partager) : 0
    recompense: rec ? rec.valeur : typeof d.recompense === 'number' ? d.recompense : 0,
    nature: rec ? rec.nature : (d.nature || 'FREEBET'),
    condition: d.condition || lu.condition || 'gagnant', fin: d.fin || null,
    live: d.manuel ? !!d.live : d.mode ? /live/i.test(d.mode) && !/pr[ée][- ]?match/i.test(d.mode) : !!lu.live,
    sport: sp.sports[0] || null, sports: sp.sports, origine_sport: sp.origine, conflit_sport: sp.conflit || null,
    sans_pari, concours: !d.manuel && /plus (?:grosses?|grandes?|hautes?|fortes?) cotes?|meilleures? cotes? gagnantes?|classement/i.test(brut),
    ...per};
}

function dfEsperance(C, P, cr, taux) {
  const v = cr.nature === 'CASH' ? 1 : taux;
  const pRec = cr.condition === 'place' ? 1 : cr.condition === 'perdant' ? 1 - P : P;
  const evPari = cr.mise * (C * P - 1), evRec = (cr.recompense || 0) * v * pRec;
  return {evPari, evRec, ev: evPari + evRec, pRec};
}

function dfCandidats(cr, reserve, maintenant) {
  const r = (reserve || {})[cr.bookmaker];
  if (!r) return [];
  const fin = cr.fin ? Date.parse(cr.fin) : Infinity, out = [];
  for (const [i, pari, marche, c, p] of r.paris || []) {
    const m = r.matchs[i]; if (!m) continue;
    const t = Date.parse(m[3]);
    if (!(t > maintenant) || t > fin) continue;
    if (cr.sports.length && !cr.sports.includes(m[1])) continue;   // sport inconnu du match : écarté aussi
    if (cr.ligues.length && !cr.ligues.some(re => re.test(dfNorm(m[2])))) continue;
    if (cr.marches && (marche.includes('@') || !cr.marches.includes(marche))) continue;
    if (cr.cote_min && c < cr.cote_min) continue;
    out.push({m: i, match: m[0], sport: m[1], ligue: m[2], debut: m[3], lien: m[4], pari, marche, cote: c, p});
  }
  return out;
}

function dfBinome(n, k) { let r = 1; for (let i = 0; i < k; i++) r = r * (n - i) / (i + 1); return r; }

// Les ``combien`` meilleurs paris (simples, ou combinés de n sélections sur des matchs différents) pour le défi ;
// « simple ou combiné » : les deux sont cherchés et classés ensemble.
function dfMeilleurs(cr, cands, taux, combien = 3, n = null) {
  if (n == null && cr.type === 'les_deux') {
    return [...dfMeilleurs(cr, cands, taux, combien, 1), ...dfMeilleurs(cr, cands, taux, combien, cr.n_min)]
      .sort((a, b) => b.ev - a.ev).slice(0, combien);
  }
  n = n ?? cr.n_min;
  const tot = cr.cote_totale_min || 0, garde = [];
  const noter = jambes => {
    const C = jambes.reduce((a, j) => a * j.cote, 1), P = jambes.reduce((a, j) => a * j.p, 1);
    if (C < tot - 1e-9) return;
    garde.push({jambes, cote: C, p: P, ...dfEsperance(C, P, cr, taux)});
  };
  if (n === 1) {
    for (const j of cands) noter([j]);
  } else {
    const v = cr.nature === 'CASH' ? 1 : taux;
    const score = j => cr.mise * j.cote * j.p + (cr.recompense || 0) * v * j.p;
    let K = Math.min(cands.length, 400);
    while (K > n && dfBinome(K, n) > DF_COMBOS_MAX) K--;
    // réserve réduite : meilleurs scores, meilleures values, et assez de cotes hautes pour la cote totale
    const vise = tot ? Math.pow(tot, 1 / n) : 0, choisis = new Set();
    const prendre = (liste, k) => { for (const j of liste) { if (choisis.size >= K || k <= 0) break; if (!choisis.has(j)) { choisis.add(j); k--; } } };
    prendre(vise ? [...cands].filter(j => j.cote >= vise).sort((a, b) => score(b) - score(a)) : [], Math.ceil(K * 0.3));
    prendre([...cands].sort((a, b) => b.cote * b.p - a.cote * a.p), Math.ceil(K * 0.2));
    prendre([...cands].sort((a, b) => score(b) - score(a)), K);
    const liste = [...choisis], pile = [];
    const parcourir = (debut, matchs) => {
      if (pile.length === n) { noter([...pile]); return; }
      for (let i = debut; i < liste.length; i++) {
        if (matchs.has(liste[i].m)) continue;
        pile.push(liste[i]); matchs.add(liste[i].m);
        parcourir(i + 1, matchs);
        pile.pop(); matchs.delete(liste[i].m);
      }
    };
    parcourir(0, new Set());
  }
  garde.sort((a, b) => b.ev - a.ev);
  const out = [], vus = new Set();
  for (const o of garde) {                    // simples : un choix par match
    const cle = o.jambes.map(j => j.m).sort().join('|');
    if (n === 1 && vus.has(cle)) continue;
    vus.add(cle); out.push(o);
    if (out.length >= combien) break;
  }
  return out;
}

// Conseil d'un défi : {criteres, options} ou {criteres, raison}.
function dfConseil(d, doc, maintenant = Date.now()) {
  const cr = dfCriteres(d);
  if (!DF_BOOKS.includes(cr.bookmaker)) return {criteres: cr, raison: `bookmaker non suivi (${cr.bookmaker || '?'})`};
  if (cr.sans_pari) return {criteres: cr, raison: 'aucune condition de pari lue (tirage au sort, cagnotte, inscription…) : rien à jouer'};
  if (cr.conflit_sport) return {criteres: cr, raison: `sport ambigu (${cr.conflit_sport}) : à vérifier sur le défi`};
  if (cr.live) return {criteres: cr, raison: 'défi en live seulement : nos cotes justes sont celles d’avant-match'};
  if (cr.non_couvert) return {criteres: cr, raison: cr.non_couvert};
  const taux = (doc?.taux || {})[cr.bookmaker] ?? doc?.taux_defaut ?? 0.5;
  const cands = dfCandidats(cr, doc?.reserve, maintenant);
  if (!cands.length) return {criteres: cr, taux, raison: `aucun pari ${cr.bookmaker} avec cote juste ne remplit les conditions dans le relevé (matchs des 36 prochaines heures)`};
  const matchs = new Set(cands.map(j => j.m)).size;
  if (matchs < (cr.type === 'les_deux' ? 1 : cr.n_min)) return {criteres: cr, taux, raison: `${matchs} match${matchs > 1 ? 's remplissent' : ' remplit'} les conditions, il en faut ${cr.n_min} différents`};
  const options = dfMeilleurs(cr, cands, taux);
  if (!options.length) return {criteres: cr, taux, raison: 'aucune combinaison n’atteint la cote totale demandée'};
  return {criteres: cr, taux, options, candidats: cands.length};
}

// --------------------------------------------------------------------------- affichage

function dfResume(cr) {
  const nat = cr.nature === 'CASH' ? 'en argent' : 'en freebet';
  return [cr.type === 'combine' ? `combiné de ${cr.n_min} sélections ou plus`
      : cr.type === 'les_deux' ? `simple ou combiné (${cr.n_min} sélections ou plus)` : 'pari simple',
    cr.cote_min > 1 ? `cote ≥ ${dfCote(cr.cote_min)}${cr.type === 'simple' ? '' : ' par sélection'}` : '',
    cr.cote_totale_min ? `cote ${cr.type === 'les_deux' ? 'du pari' : 'totale'} ≥ ${dfCote(cr.cote_totale_min)}` : '',
    `mise ${cr.mise_connue ? '≥ ' : ''}${dfMontant(cr.mise)}${cr.mise_connue ? '' : ' (mise minimale inconnue)'}`,
    cr.sports.length ? cr.sports.map(nomSportDf).join(' ou ') + (cr.origine_sport ? ` (lu dans ${cr.origine_sport})` : '') : 'tous sports',
    cr.concours ? 'concours : les plus grosses cotes gagnantes l’emportent' : '',
    cr.recompense ? `${dfMontant(cr.recompense)} ${nat} ${cr.condition === 'place' ? 'dès le pari placé' : cr.condition === 'perdant' ? 'si le pari perd' : 'si le pari gagne'}` : 'récompense non chiffrée',
  ].filter(Boolean).join(' · ');
}
const nomSportDf = s => (typeof nomSport === 'function' ? nomSport(s) : s);

function dfJambe(j, book) {
  const lien = typeof boutonBookmaker === 'function' ? boutonBookmaker({bookmaker: book, lien: j.lien, statut: 'en_cours'}, true) : '';
  return `<div class="sb-jambe"><span class="acc-book">${e(nomSportDf(j.sport))}${j.ligue ? ' · ' + e(j.ligue) : ''} · ${e(dfQuand(j.debut))}</span>`
    + `<b>${e(j.match)} : ${e(j.pari)}</b><span class="sb-cote">${dfCote(j.cote)}<small> juste ${dfCote(1 / j.p)}</small></span>${lien}</div>`;
}

function dfOption(o, cr, taux) {
  const v = cr.nature === 'CASH' ? 1 : taux;
  const detail = cr.recompense ? ` + récompense ${dfEur(o.evRec)} (${dfMontant(cr.recompense)}${cr.nature === 'CASH' ? '' : ` × ${dfPct(v)} converti`} × ${dfPct(o.pRec)})` : '';
  return `<div class="sb-jambes">${o.jambes.map(j => dfJambe(j, cr.bookmaker)).join('')}</div>`
    + `<p class="sb-retour">Mise ${dfMontant(cr.mise)} · cote${o.jambes.length > 1 ? ' totale' : ''} ${dfCote(o.cote)} · gagne ${dfPct(o.p)} du temps`
    + ` · espérance : pari ${dfEur(o.evPari)}${detail} = <b class="${o.ev >= 0 ? 'pos' : 'neg'}">${dfEur(o.ev)}</b></p>`;
}

function dfCarte(d, doc, perso, c = dfConseil(d, doc)) {
  const cr = c.criteres, o = c.options?.[0];
  const tete = `<div class="sb-tete"><span class="acc-meta">${e(d.bookmaker)}${d.fin ? ' · jusqu’au ' + e(dfQuand(d.fin)) : ''}${perso ? ' · saisi ici' : ''}</span>`
    + `<b>${e(d.titre || 'Défi')}</b>${d.objectif ? `<span>${e(d.objectif)}</span>` : ''}<span>${e(dfResume(cr))}</span></div>`;
  const insc = d.inscription ? '<span class="badge">inscription au défi d’abord</span>' : '';
  const gain = o ? `<div class="sb-gain"><strong class="${o.ev >= 0 ? 'pos' : 'neg'}">${dfEur(o.ev)}</strong>`
      + `<span class="badge">${o.ev >= 0 ? 'à faire' : 'coûte plus qu’il ne rapporte'}</span>${insc}</div>`
    : `<div class="sb-gain"><span class="badge sb-alerte">pas de conseil : ${e(c.raison)}</span>${insc}</div>`;
  const autres = (c.options || []).slice(1);
  const plus = autres.length ? `<details class="mode-emploi"><summary>${autres.length} autre${autres.length > 1 ? 's' : ''} choix</summary>${autres.map(x => dfOption(x, cr, c.taux)).join('<hr>')}</details>` : '';
  const texte = [d.texte, d.conditions].filter(Boolean).join('\n');
  const cond = texte ? `<details class="mode-emploi"><summary>Texte du défi</summary><p class="aide df-texte">${e(texte)}</p>${d.lien ? `<p><a href="${e(d.lien)}" target="_blank" rel="noopener noreferrer">Voir le défi chez ${e(d.bookmaker)} ›</a></p>` : ''}</details>` : '';
  const suppr = perso ? `<p><button type="button" class="btn" data-df-suppr="${e(d.id)}">Retirer ce défi</button></p>` : '';
  return `<article class="sb-carte df-carte">${tete}${gain}${o ? dfOption(o, cr, c.taux) : ''}${plus}${cond}${suppr}</article>`;
}

function dfPerso() { try { const v = JSON.parse(lire(DF_CLE) || '[]'); return Array.isArray(v) ? v : []; } catch { return []; } }
function dfGarderPerso(liste) { ecrire(DF_CLE, JSON.stringify(liste.slice(-30))); }

function rendreDefisListe() {
  const zl = document.getElementById('df-lus'), zp = document.getElementById('df-perso'), zm = document.getElementById('df-maj');
  if (!zl || !DF) return;
  const lus = DF.defis || [];
  if (zm) zm.textContent = DF.maj ? `relevé de ${hm(DF.maj)}` : '';
  const err = Object.entries(DF.erreurs || {}).map(([b, x]) => `${b} : ${x}`).join(' · ');
  // défis avec un conseil d'abord (meilleure espérance en tête) ; les autres repliés
  const conseils = lus.map(d => ({d, c: dfConseil(d, DF)}));
  const avec = conseils.filter(x => x.c.options).sort((a, b) => b.c.options[0].ev - a.c.options[0].ev);
  const sans = conseils.filter(x => !x.c.options);
  zl.innerHTML = (lus.length ? avec.map(x => dfCarte(x.d, DF, false, x.c)).join('')
      + (sans.length ? `<details class="mode-emploi"><summary>Sans conseil (${sans.length}) : marché, sport ou cote hors de nos cotes justes</summary>${sans.map(x => dfCarte(x.d, DF, false, x.c)).join('')}</details>` : '')
    : `<p class="vide">Aucun défi Unibet en cours${DF.defis_lus ? ` (lu à ${e(hm(DF.defis_lus))})` : ''}.</p>`)
    + (err ? `<p class="aide">Lecture en échec : ${e(err)}</p>` : '');
  const perso = dfPerso();
  zp.innerHTML = perso.length ? perso.map(d => dfCarte(d, DF, true)).join('') : '<p class="vide">Aucun défi saisi.</p>';
  zp.querySelectorAll('[data-df-suppr]').forEach(b => b.onclick = () => {
    dfGarderPerso(dfPerso().filter(x => x.id !== b.dataset.dfSuppr)); rendreDefisListe();
  });
  const tx = document.getElementById('df-taux');
  if (tx) tx.textContent = DF_BOOKS.map(b => `${b} ${dfPct((DF.taux || {})[b] ?? DF.taux_defaut ?? 0.5)}`).join(' · ');
}

// Formulaire : le texte collé remplit les champs, que l'on corrige avant d'ajouter.
function dfFormulaire() {
  const f = document.getElementById('df-form');
  if (!f || f.dataset.pret) return;
  f.dataset.pret = '1';
  const champ = id => document.getElementById(id);
  champ('df-lire').onclick = () => {
    const x = dfLireTexte(champ('df-texte').value);
    if (x.type) champ('df-type').value = x.type;
    if (x.n_min) champ('df-n').value = x.n_min;
    champ('df-cote').value = x.cote_min ?? ''; champ('df-totale').value = x.cote_totale_min ?? '';
    if (x.mise_min) champ('df-mise').value = x.mise_min;
    if (x.recompense) champ('df-rec').value = x.recompense;
    if (x.nature) champ('df-nature').value = x.nature;
    if (x.condition) champ('df-cond').value = x.condition;
    const texte = champ('df-texte').value;
    const [sports] = dfPremierSport([dfLignes(texte, DF_LIGNE_SPORT), texte]);
    champ('df-sport').value = sports.length === 1 && sports[0] !== '*' ? sports[0] : '';
    const ligue = DF_LIGUES.map(([re]) => (champ('df-texte').value.match(re) || [])[0]).find(Boolean);
    champ('df-ligue').value = ligue || '';
    champ('df-lu').textContent = Object.keys(x).length ? 'Champs remplis d’après le texte : vérifie-les.' : 'Rien reconnu : remplis les champs.';
  };
  f.onsubmit = ev => {
    ev.preventDefault();
    const num = id => dfNombre(champ(id).value);
    const fin = champ('df-fin').value ? new Date(champ('df-fin').value).toISOString() : null;
    const d = {id: 'perso|' + Date.now(), manuel: true, bookmaker: champ('df-book').value,
      titre: champ('df-titre').value.trim() || 'Défi ' + champ('df-book').value, texte: champ('df-texte').value.trim().slice(0, 1500),
      type: champ('df-type').value, n_min: num('df-n'), cote_min: num('df-cote'), cote_totale_min: num('df-totale'),
      mise: num('df-mise'), recompense: num('df-rec') || 0, nature: champ('df-nature').value, condition: champ('df-cond').value,
      sport: champ('df-sport').value || null, competition: champ('df-ligue').value.trim() || null, marche: champ('df-marche').value.trim(),
      fin, live: false};
    const liste = dfPerso(); liste.push(d); dfGarderPerso(liste);
    champ('df-lu').textContent = 'Défi ajouté.';
    rendreDefisListe();
    document.getElementById('df-perso')?.scrollIntoView?.({behavior: 'smooth', block: 'start'});
  };
}

async function chargerDefis() {
  dfLuA = Date.now();
  try {
    const r = await fetch('./defis.json', {cache: 'no-cache', signal: AbortSignal.timeout(30000)});
    if (!r.ok) throw new Error('HTTP ' + r.status);
    DF = await r.json();
  } catch (err) {
    DF = null;
    const z = document.getElementById('df-lus');
    if (z) z.innerHTML = `<p class="vide">Défis indisponibles (${e(err.message || err)}). Réessaie dans un instant.</p>`;
    return;
  }
  rendreDefisListe();
}

function rendreDefis() {
  dfFormulaire();
  if (DF) rendreDefisListe();
  if (Date.now() - dfLuA > 5 * 60000) {          // relu à l'ouverture, au plus toutes les 5 minutes (un relevé)
    const z = document.getElementById('df-lus');
    if (z && !DF) z.innerHTML = '<p class="vide">Chargement…</p>';
    chargerDefis();
  }
}
