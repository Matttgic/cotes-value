// Journal réel (audit du 20/11/2026, enrichi le 04/12/2026) : ce qui a vraiment été joué, depuis l'alerte Pushover
// ou directement sur le site. Chaque alerte porte quatre liens « #notifications?journal=<pari>&r=…&cote=…&mise=… »
// (cotes/alertes/pushover.py › liens_journal). La réponse est gardée sur cet appareil (localStorage), exportable en
// JSON, puis comparée au résultat du pari simulé (fiches) : bilan réel vs théorique, slippage moyen, bilan et
// limitations par bookmaker.
// Fonctions/var seulement (pas de « const » au premier niveau) : le fichier est inséré au milieu du script de la page.
function journalLire() {
  try { const j = JSON.parse(localStorage.getItem('cv-journal-v1') || '{}'); return j && typeof j === 'object' && !Array.isArray(j) ? j : {}; }
  catch { return {}; }
}
function journalEcrire(j) { try { localStorage.setItem('cv-journal-v1', JSON.stringify(j)); } catch {} }
function journalReponses() { return {joue: 'Joué', refuse: 'Refusé', plafonne: 'Plafonné', disparu: 'Disparu'}; }
function journalNombrePositif(v, min) {
  if (v === '' || v == null) return null;
  const n = Number(String(v).replace(',', '.'));
  return Number.isFinite(n) && n > min ? Math.round(n * 100) / 100 : null;
}
function journalNoter(id, r, opts, maintenant = new Date()) {
  if (!/^[a-z0-9]{1,40}$/i.test(String(id || '')) || !(r in journalReponses())) return null;
  const j = journalLire(), prev = j[id] && typeof j[id] === 'object' ? j[id] : {};
  const cote = opts && 'cote' in opts ? journalNombrePositif(opts.cote, 1) : journalNombrePositif(prev.cote, 1);
  const entree = {r, cote, le: maintenant.toISOString()};
  const mise = opts && 'mise' in opts ? journalNombrePositif(opts.mise, 0) : journalNombrePositif(prev.mise, 0);
  if (mise != null) entree.mise = mise;
  j[id] = entree;
  journalEcrire(j);
  return entree;
}
function journalSupprimer(id) {
  const j = journalLire();
  if (!(id in j)) return false;
  delete j[id];
  journalEcrire(j);
  return true;
}
// Fusionne une sauvegarde JSON importée dans le journal courant : garde la date « le » la plus récente par pari.
function journalFusionner(local, importe) {
  const out = {};
  for (const [k, v] of Object.entries(local || {})) if (v && typeof v === 'object') out[k] = {...v};
  if (!importe || typeof importe !== 'object' || Array.isArray(importe)) return {journal: out, ajoutes: 0};
  const R = journalReponses();
  let ajoutes = 0;
  for (const [id, x] of Object.entries(importe)) {
    if (!/^[a-z0-9]{1,40}$/i.test(id) || !x || typeof x !== 'object' || !(x.r in R)) continue;
    const prev = out[id];
    const le = typeof x.le === 'string' ? x.le : '';
    if (prev && typeof prev.le === 'string' && prev.le > le) continue;
    const entree = {r: x.r, cote: journalNombrePositif(x.cote, 1), le: le || new Date().toISOString()};
    const mise = journalNombrePositif(x.mise, 0);
    if (mise != null) entree.mise = mise;
    out[id] = entree;
    ajoutes++;
  }
  return {journal: out, ajoutes};
}
// Lien d'une alerte : note la réponse, rend un message de confirmation (ou '' si l'ancre n'est pas une réponse).
function journalNoterDepuisAncre(hash = location.hash, maintenant = new Date()) {
  const brut = String(hash || '').replace(/^#/, ''), i = brut.indexOf('?');
  if (i < 0) return '';
  const q = new URLSearchParams(brut.slice(i + 1)), id = q.get('journal') || '', r = q.get('r') || '';
  if (!/^[a-z0-9]{1,40}$/i.test(id) || !(r in journalReponses())) return '';
  const opts = {cote: q.get('cote')};
  if (q.has('mise')) opts.mise = q.get('mise');
  if (!journalNoter(id, r, opts, maintenant)) return '';
  return `Noté : ${journalReponses()[r]}.`;
}
// Bilan : réponses par type, gain réel vs théorique (mise réelle ou 10 € par défaut), slippage et détail par bookmaker.
function journalBilan(j, fiches) {
  const parId = new Map((fiches || []).map(f => [f.id, f]));
  const comptes = {joue: 0, refuse: 0, plafonne: 0, disparu: 0};
  let mises = 0, gain = 0, gainSimule = 0, regles = 0, enCours = 0, slipSomme = 0, slipN = 0;
  const parBook = {};
  for (const [id, x] of Object.entries(j || {})) {
    if (!x || !(x.r in comptes)) continue;
    comptes[x.r]++;
    const f = parId.get(id);
    const book = f && f.bookmaker || '—';
    const b = parBook[book] = parBook[book] || {
      reponses: 0, joue: 0, refuse: 0, plafonne: 0, disparu: 0,
      regles: 0, mises: 0, gain: 0, gainSimule: 0, slipSomme: 0, slipN: 0,
    };
    b.reponses++;
    b[x.r]++;
    if (x.r !== 'joue' || !f) continue;
    const coteReelle = journalNombrePositif(x.cote, 1) || f.cote;
    if (journalNombrePositif(x.cote, 1) && f.cote > 1) {
      const slip = coteReelle / f.cote - 1;
      slipSomme += slip; slipN++;
      b.slipSomme += slip; b.slipN++;
    }
    if (f.gain == null) { enCours++; continue; }
    const mise = journalNombrePositif(x.mise, 0) || 10;
    const partR = {gagne: coteReelle - 1, demi_gagne: (coteReelle - 1) / 2, rembourse: 0, demi_perdu: -0.5, perdu: -1}[f.statut];
    const partS = {gagne: f.cote - 1, demi_gagne: (f.cote - 1) / 2, rembourse: 0, demi_perdu: -0.5, perdu: -1}[f.statut];
    if (partR == null || partS == null) continue;
    regles++; mises += mise; gain += mise * partR; gainSimule += mise * partS;
    b.regles++; b.mises += mise; b.gain += mise * partR; b.gainSimule += mise * partS;
  }
  for (const b of Object.values(parBook)) {
    b.mises = Math.round(b.mises * 100) / 100;
    b.gain = Math.round(b.gain * 100) / 100;
    b.gainSimule = Math.round(b.gainSimule * 100) / 100;
    b.roi = b.mises ? b.gain / b.mises : null;
    b.slippage = b.slipN ? b.slipSomme / b.slipN : null;
  }
  const limites = Object.entries(parBook).filter(([, b]) => b.plafonne >= 3 && b.plafonne / b.reponses >= 0.3).map(([k]) => k);
  return {
    comptes, regles, enCours,
    mises: Math.round(mises * 100) / 100,
    gain: Math.round(gain * 100) / 100,
    roi: mises ? gain / mises : null,
    gainSimule: Math.round(gainSimule * 100) / 100,
    roiSimule: mises ? gainSimule / mises : null,
    slippage: slipN ? slipSomme / slipN : null,
    limites, parBook,
  };
}
function rendreJournal(message = '') {
  const zone = document.getElementById('journal-reel'); if (!zone) return;
  const listeFiches = typeof fiches !== 'undefined' ? fiches : [];
  const parId = new Map(listeFiches.map(f => [f.id, f]));
  const j = journalLire(), B = journalBilan(j, listeFiches), R = journalReponses();
  const total = Object.values(B.comptes).reduce((a, b) => a + b, 0);
  const pct = x => x == null ? '—' : (x > 0 ? '+' : '') + (100 * x).toFixed(1).replace('.', ',') + ' %';
  const eur = x => (x >= 0 ? '+' : '−') + Math.abs(x).toFixed(2).replace('.', ',') + ' €';
  const livres = Object.entries(B.parBook).filter(([k]) => k !== '—' || Object.keys(B.parBook).length === 1)
    .sort((a, b) => b[1].reponses - a[1].reponses);
  const recents = listeFiches.slice(0, 60);
  const entrees = Object.entries(j).sort((a, b) => String((b[1] || {}).le || '').localeCompare(String((a[1] || {}).le || ''))).slice(0, 30);
  const tabBooks = livres.length ? `<div class="bu-table"><table><thead><tr><th>Bookmaker</th><th>Joués</th><th>Plaf.</th><th>Réglés</th><th>Misé</th><th>Gain réel</th><th>ROI</th><th>Slippage</th></tr></thead><tbody>${
    livres.map(([bk, b]) => `<tr><td>${e(bk)}</td><td>${b.joue}</td><td>${b.plafonne}</td><td>${b.regles}</td><td>${b.mises.toFixed(0)} €</td><td class="${b.gain >= 0 ? 'pos' : 'neg'}">${b.regles ? eur(b.gain) : '—'}</td><td>${pct(b.roi)}</td><td>${pct(b.slippage)}</td></tr>`).join('')
  }</tbody></table></div>` : '';
  const formAjout = recents.length ? `<details class="mode-emploi jr-bloc"><summary>Noter un pari depuis le site</summary><div class="jr-form">
    <select id="jr-pari" class="champ" aria-label="Pari">${recents.map(f => `<option value="${e(f.id)}" data-cote="${f.cote || ''}">${e((f.bookmaker || '') + ' · ' + (f.match || f.domicile || f.id) + ' · ' + (f.pari || f.issue || '') + ' @ ' + (f.cote ? Number(f.cote).toFixed(2) : '?'))}</option>`).join('')}</select>
    <select id="jr-statut" class="champ" aria-label="Réponse">${Object.entries(R).map(([k, nom]) => `<option value="${k}">${e(nom)}</option>`).join('')}</select>
    <input id="jr-cote" class="champ jr-num" type="number" step="0.01" min="1.01" placeholder="Cote réelle" aria-label="Cote réelle">
    <input id="jr-mise" class="champ jr-num" type="number" step="0.5" min="0.5" placeholder="Mise (€)" aria-label="Mise réelle">
    <button type="button" class="btn" id="jr-ajouter">Noter</button>
  </div></details>` : '';
  const listeHtml = entrees.length ? `<details class="mode-emploi jr-bloc"><summary>Modifier mes derniers paris notés (${entrees.length}${total > 30 ? ' / ' + total : ''})</summary><div class="bu-table"><table><thead><tr><th>Pari</th><th>Statut</th><th>Cote</th><th>Mise €</th><th></th></tr></thead><tbody>${
    entrees.map(([id, x]) => {
      const f = parId.get(id);
      const lib = f ? `${f.bookmaker || ''} · ${f.match || f.domicile || id}` : id;
      return `<tr data-jid="${e(id)}"><td>${e(lib)}${f && f.statut ? ` <small>(${e(f.statut)})</small>` : ''}</td>`
        + `<td><select class="champ jr-edit-r" aria-label="Statut">${Object.entries(R).map(([k, nom]) => `<option value="${k}"${x.r === k ? ' selected' : ''}>${e(nom)}</option>`).join('')}</select></td>`
        + `<td><input class="champ jr-num jr-edit-c" type="number" step="0.01" min="1.01" value="${x.cote != null ? x.cote : ''}" placeholder="${f && f.cote ? f.cote : ''}" aria-label="Cote"></td>`
        + `<td><input class="champ jr-num jr-edit-m" type="number" step="0.5" min="0.5" value="${x.mise != null ? x.mise : ''}" placeholder="10" aria-label="Mise"></td>`
        + `<td><button type="button" class="btn secondaire jr-del" aria-label="Supprimer">✕</button></td></tr>`;
    }).join('')
  }</tbody></table></div></details>` : '';
  zone.innerHTML = `${message ? `<p class="aide" role="status">${e(message)}</p>` : ''}
<p class="aide">Touche « Joué », « Refusé », « Plafonné » ou « Disparu » sous chaque alerte Pushover, ou saisis un pari ici : tout reste sur cet appareil (exportable en JSON).</p>
<div class="bu-kpis">${Object.entries(R).map(([k, nom]) => `<div><p>${e(nom)}</p><strong>${B.comptes[k]}</strong></div>`).join('')}</div>
<p>${total ? `Gain réel (${B.regles} réglé${B.regles > 1 ? 's' : ''}${B.enCours ? `, ${B.enCours} en cours` : ''}, ${B.mises.toFixed(0)} € misés) : <b class="${B.gain >= 0 ? 'pos' : 'neg'}">${eur(B.gain)}</b> · ROI ${pct(B.roi)}`
    + (B.regles ? ` <small class="aide">(théorique aux cotes alertées : ${eur(B.gainSimule)}, ROI ${pct(B.roiSimule)}${B.slippage != null ? ` · slippage moyen ${pct(B.slippage)}` : ''})</small>` : '')
    : 'Aucune réponse notée sur cet appareil.'}</p>
${B.limites.length ? `<p class="aide"><b>Limitation probable</b> : ${B.limites.map(e).join(', ')} (au moins 3 mises plafonnées, 30 % des réponses ou plus).</p>` : ''}
${tabBooks}${formAjout}${listeHtml}
<p class="jr-actions">${journalApi() ? '<button type="button" class="btn secondaire" id="journal-sync">Synchroniser (cloud)</button> ' : ''}${total ? '<button type="button" class="btn secondaire" id="journal-exporter">Exporter JSON</button> ' : ''}<button type="button" class="btn secondaire" id="journal-importer">Importer JSON</button><input type="file" id="journal-fichier" accept="application/json,.json" hidden>${total ? ' <button type="button" class="btn secondaire" id="journal-effacer">Effacer le journal de cet appareil</button>' : ''}</p>`;
  const selPari = document.getElementById('jr-pari'), inCote = document.getElementById('jr-cote'), inMise = document.getElementById('jr-mise');
  if (selPari && inCote) {
    const prefill = () => { const o = selPari.selectedOptions[0]; if (o && o.dataset.cote) inCote.placeholder = o.dataset.cote; };
    prefill(); selPari.onchange = prefill;
  }
  const btnAjout = document.getElementById('jr-ajouter');
  if (btnAjout && selPari) btnAjout.onclick = () => {
    const st = document.getElementById('jr-statut')?.value || 'joue';
    const c = inCote && inCote.value ? inCote.value : (selPari.selectedOptions[0]?.dataset.cote || '');
    const m = inMise ? inMise.value : '';
    const opts = {cote: c}; if (m) opts.mise = m;
    if (journalNoter(selPari.value, st, opts)) { rendreJournal(`Noté : ${R[st]}.`); journalPousserCloud(); }
  };
  zone.querySelectorAll('tr[data-jid]').forEach(tr => {
    const id = tr.dataset.jid;
    const sauverLigne = () => {
      const r = tr.querySelector('.jr-edit-r')?.value || 'joue';
      const c = tr.querySelector('.jr-edit-c')?.value;
      const m = tr.querySelector('.jr-edit-m')?.value;
      journalNoter(id, r, {cote: c, mise: m});
      rendreJournal('Modifié.');
      journalPousserCloud();
    };
    tr.querySelector('.jr-edit-r')?.addEventListener('change', sauverLigne);
    tr.querySelector('.jr-edit-c')?.addEventListener('change', sauverLigne);
    tr.querySelector('.jr-edit-m')?.addEventListener('change', sauverLigne);
    tr.querySelector('.jr-del')?.addEventListener('click', () => {
      journalSupprimer(id); rendreJournal('Supprimé.'); journalPousserCloud();
    });
  });
  const btnSync = document.getElementById('journal-sync');
  if (btnSync) btnSync.onclick = () => {
    btnSync.disabled = true;
    journalSyncCloud({explicite: true}).then(msg => rendreJournal(msg)).finally(() => { btnSync.disabled = false; });
  };
  const btnExp = document.getElementById('journal-exporter');
  if (btnExp) btnExp.onclick = () => {
    const blob = new Blob([JSON.stringify(journalLire(), null, 2)], {type: 'application/json'});
    const a = document.createElement('a');
    a.href = URL.createObjectURL(blob);
    a.download = `journal-reel-${new Date().toISOString().slice(0, 10)}.json`;
    a.click();
    setTimeout(() => URL.revokeObjectURL(a.href), 1000);
  };
  const btnImp = document.getElementById('journal-importer'), inpF = document.getElementById('journal-fichier');
  if (btnImp && inpF) {
    btnImp.onclick = () => inpF.click();
    inpF.onchange = () => {
      const f = inpF.files && inpF.files[0]; if (!f) return;
      f.text().then(txt => {
        try {
          const res = journalFusionner(journalLire(), JSON.parse(txt));
          journalEcrire(res.journal);
          rendreJournal(`Importé : ${res.ajoutes} entrée${res.ajoutes > 1 ? 's' : ''}.`);
          journalPousserCloud();
        } catch { rendreJournal('Fichier JSON illisible.'); }
      });
    };
  }
  const effacer = document.getElementById('journal-effacer');
  if (effacer) effacer.onclick = () => { journalEcrire({}); rendreJournal('Journal effacé.'); };
}
// Sauvegarde cloud Supabase (cv-notifications › journal-lire / journal-ecrire), protégée par le code personnel
// Pushover déjà mémorisé sur l'appareil (cv-pushover-v1). Silencieux hors ligne ou sans code.
function journalApi() {
  return (typeof D !== 'undefined' && D && D.notifications && typeof D.notifications.api === 'string') ? D.notifications.api : '';
}
function journalToken() {
  try {
    const brut = typeof lire === 'function' ? lire('cv-pushover-v1') : localStorage.getItem('cv-pushover-v1');
    const t = typeof brut === 'string' ? brut.replace(/^"|"$/g, '').trim() : '';
    return /^[0-9a-f]{64}$/.test(t) ? t : '';
  } catch { return ''; }
}
function journalPousserCloud() {
  const api = journalApi(), token = journalToken();
  if (!api || !token || typeof fetch !== 'function') return Promise.resolve(false);
  return fetch(api + '/journal-ecrire', {
    method: 'POST', cache: 'no-store', credentials: 'omit', referrerPolicy: 'no-referrer',
    headers: {'Content-Type': 'application/json'},
    body: JSON.stringify({token, entries: journalLire()}),
  }).then(r => r.ok).catch(() => false);
}
function journalSyncCloud(opts) {
  const explicite = !!(opts && opts.explicite);
  const api = journalApi(), token = journalToken();
  if (!api || typeof fetch !== 'function') return Promise.resolve(explicite ? 'Service cloud indisponible.' : '');
  if (!token) return Promise.resolve(explicite ? 'Enregistre d’abord ton code personnel dans le bloc Pushover ci-dessus pour activer la sauvegarde cloud.' : '');
  return fetch(api + '/journal-lire', {
    method: 'POST', cache: 'no-store', credentials: 'omit', referrerPolicy: 'no-referrer',
    headers: {'Content-Type': 'application/json'},
    body: JSON.stringify({token}),
  }).then(r => r.json().catch(() => ({})).then(d => ({ok: r.ok, status: r.status, d}))).then(rep => {
    if (!rep.ok) return explicite ? (rep.status === 403 ? 'Code personnel refusé pour le cloud.' : 'Sauvegarde cloud indisponible.') : '';
    const distant = (rep.d && rep.d.entries && typeof rep.d.entries === 'object') ? rep.d.entries : {};
    const local = journalLire();
    const fusion = journalFusionner(local, distant);
    journalEcrire(fusion.journal);
    const localPlusRecent = Object.keys(fusion.journal).length !== Object.keys(distant).length
      || Object.entries(fusion.journal).some(([k, v]) => !distant[k] || String(v.le || '') > String(distant[k].le || ''));
    const fin = () => `Synchronisé (${Object.keys(fusion.journal).length} entrée${Object.keys(fusion.journal).length > 1 ? 's' : ''}).`;
    if (localPlusRecent) return journalPousserCloud().then(ok => ok ? fin() : (explicite ? 'Lecture ok, envoi cloud en échec.' : ''));
    return explicite || fusion.ajoutes ? fin() : '';
  }).catch(() => explicite ? 'Sauvegarde cloud indisponible.' : '');
}
// L'ouverture d'un onglet réécrit l'ancre (history.replaceState) : on lit celle d'arrivée (ANCRE_DEPART, notée au
// début du script de la page) puis l'URL donnée par chaque hashchange. Le dernier message est gardé : la page refait
// le journal quand le catalogue des prises arrive (web/modele.html › chargerCatalogue).
var journalMessageDepart = '';
function initialiserJournal() {
  const depart = typeof ANCRE_DEPART === 'string' ? ANCRE_DEPART : location.hash;
  const note = journalNoterDepuisAncre(depart);
  rendreJournal(journalMessageDepart = note);
  if (note) journalPousserCloud();
  journalSyncCloud().then(msg => { if (msg) rendreJournal(journalMessageDepart = note ? `${note} ${msg}` : msg); });
  window.addEventListener('hashchange', ev => {
    const url = String(ev.newURL || ''), i = url.indexOf('#');
    const m = journalNoterDepuisAncre(i < 0 ? '' : url.slice(i));
    if (m) { rendreJournal(journalMessageDepart = m); journalPousserCloud(); }
  });
}
