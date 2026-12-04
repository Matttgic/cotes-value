// Accueil, façon Une de journal : la date, un titre (combien de paris à jouer), un exemple concret, les chiffres,
// les paris à jouer (règle de la page Décision), les recommandées, le gain cumulé et les derniers résultats.
// Lecture seule des données déjà chargées : aucune sélection, aucun règlement n'est modifié.
// À jouer en premier (audit du 30/11, cotes/simulation.py › raison_priorite) : écart de 10 % et plus ou 2 sources et plus.
function prioritaire(p) {return (Number(p.ecart)>=0.1-1e-9) || (Number(p.sources)>=2);}
function ligneAccueilPari(p) {
  const ref=(typeof REF_COURTE!=='undefined' && REF_COURTE[p.reference]!==undefined ? REF_COURTE[p.reference] : (p.reference || '')+' ');
  return `<article class="acc-pari${prioritaire(p) ? ' acc-prioritaire' : ''}"><div class="acc-pari-texte"><span class="acc-meta">${prioritaire(p) ? '<b class="acc-premier">⭐ À jouer en premier</b> · ' : ''}${e(nomSport(p.sport))}${p.ligue ? ' · '+e(p.ligue) : ''}</span>
<b>${e(p.domicile)} – ${e(p.exterieur)}</b><span>${e(p.pari)}</span><span class="pari-debut">Match ${horairePari(p)}</span></div>
<div class="acc-pari-prix"><span class="acc-book">${e(p.bookmaker)}${heureEnvoi(p) ? ' · '+heureEnvoi(p) : ''}</span>
<b class="acc-cote">${cote(p.cote)}</b><small class="acc-ref">${e(ref)}${cote(p.cote_juste)}</small><i class="acc-ecart">${pct(p.ecart)}</i>${sourcesAccueil(p)}${boutonBookmaker(p,true)}</div></article>`;
}
// Mise à jouer, arrondie à l'euro supérieur comme dans l'alerte Pushover (cotes/recap_jouables.py › mise_arrondie) :
// mise du mode affiché (Kelly ⅛ corrigé par défaut) ramenée à la bankroll de l'appareil. Plusieurs références sur la
// même cote : la mise est multipliée (3 fois au plus), comme dans l'alerte Pushover.
function miseArrondieAccueil(x) {return Number.isFinite(x) && x > 0 ? Math.max(1, Math.ceil(Math.round(x * 1e6) / 1e6)) : null;}
function sourcesAccueil(p) {
  const k=typeof facteurSources==='function' ? facteurSources(p) : 1;
  const kelly=typeof miseMode==='undefined' || miseMode!=='fixe';
  const brute=Number(kelly && p.mise_kelly ? p.mise_kelly : (p.mise_fixe ?? p.mise));
  const u0=miseArrondieAccueil(typeof enBankroll==='function' ? enBankroll(brute) : brute);
  if (u0==null) return k>1 ? `<i class="acc-mise">${p.sources} sources · mise ×${k}</i>` : '';
  // Plafond par ticket (cotes/simulation.py › PLAFOND_TICKET) : mise × sources, 5 % de la bankroll au plus.
  const pt=typeof D!=='undefined' && D.plafond_ticket ? D.plafond_ticket : Infinity;
  const plafond=typeof enBankroll==='function' ? enBankroll(pt) : pt;
  const u=k>1 && u0*k>plafond ? Math.max(1, Math.floor(plafond / k)) : u0;
  return `<i class="acc-mise">Mise ${u*k} €${k>1 ? ` (${k} × ${u} €)` : ''}</i>${k>1 ? `<small class="acc-ref">${p.sources} sources</small>` : ''}`;
}
function rangTexte(n) {return `${n}<sup>${n===1 ? 'er' : 'e'}</sup>`;}
// Bilan des paris uniques réglés dans une mise donnée, quel que soit le mode affiché : même règle qu'appliquerMise
// (mise Kelly ⅛ corrigé, celle des alertes, quand le pari en a une, sinon la mise fixe d'origine).
function bilanEnMise(ps, kelly) {
  let mises = 0, net = 0;
  for (const p of ps) {
    const k = typeof facteurSources === 'function' ? facteurSources(p) : 1;
    if (kelly && p.mise_kelly && p.mise_fixe) {
      const m = typeof miseSources === 'function' ? miseSources(p.mise_kelly, k) : k * p.mise_kelly;
      mises += m; net += p.gain_fixe * m / p.mise_fixe;
    }
    else { mises += k * (p.mise_fixe ?? p.mise ?? 0); net += k * (p.gain_fixe ?? p.gain ?? 0); }
  }
  return {net: Math.round(net * 100) / 100, roi: mises ? net / mises : null};
}
function nomMiseAccueil(mode) { return typeof nomMise === 'function' ? nomMise(mode) : mode === 'fixe' ? '10 € fixes' : 'Kelly ⅛ corrigé'; }
// Le chapô : un exemple chiffré plutôt qu'une explication.
function chapoAccueil(jouer, enCours) {
  const x=jouer[0] && jouer[0].p;
  if(!x) return `${enCours} paris en cours, aucun n'est assez sûr aujourd'hui.`;
  return `Exemple : ${e(x.bookmaker)} paie <b>${cote(x.cote)}</b> sur « ${e(x.pari)} » (${e(x.domicile)} – ${e(x.exterieur)}). `
    +`${e(x.reference)} estime le juste prix à <b>${cote(x.cote_juste)}</b> : on est payé ${pct(x.ecart)} de plus que ce que le pari vaut.`;
}
function carteRecommandee(x, i, noms) {
  const d=x.depuis_entree || {}, jour=`${x.depuis.slice(8,10)}/${x.depuis.slice(5,7)}`;
  const depuis=d.regles ? `<span class="${signe(d.gain)}">${eur(d.gain)}</span> depuis le ${jour} (${d.regles} paris terminés)`
    : `recommandée depuis le ${jour}, aucun pari terminé`;
  return `<div class="acc-rang"><span class="acc-num">${i+1}.</span><span class="acc-rang-nom"><b>${e(noms.get(x.id) || x.id)}</b>
<small class="acc-rang-detail">${depuis}</small></span></div>`;
}
// Boost « jouer » du dernier relevé : la mise max en premier, c'est elle qu'on joue.
function ligneAccueilBoost(b) {
  const match=[b.domicile, b.exterieur].filter(Boolean).join(' – ');
  return `<article class="acc-pari"><div class="acc-pari-texte"><span class="acc-meta">${b.sport ? e(nomSport(b.sport))+' · ' : ''}${e(match)}</span>
<b>${e(b.libelle)}</b><span class="pari-debut">Match ${horairePari(b)}</span></div>
<div class="acc-pari-prix"><span class="acc-book">${e(b.bookmaker)}</span><b class="acc-cote">${cote(b.cote)}</b>
<small class="acc-ref">au lieu de ${cote(b.cote_avant)}</small><i class="acc-mise">Mise max ${b.mise_max ? euros(b.mise_max) : 'inconnue : 10 €'}</i>
${boutonBookmaker({bookmaker: b.bookmaker, lien: b.lien, statut: 'en_cours'},true)}</div></article>`;
}
// CLV des values Winamax notées sans pari (cotes/winamax_suivi.py) : contre la clôture Pinnacle, une par cote.
function texteSuiviWinamax(w) {
  if(!w) return '';
  const depuis=`${w.depuis.slice(8,10)}/${w.depuis.slice(5,7)}`, revoir=`${w.revoir_le.slice(8,10)}/${w.revoir_le.slice(5,7)}`;
  if(!w.n) return `Mesure depuis le ${depuis} : ${w.notees} value${w.notees>1?'s':''} notée${w.notees>1?'s':''}, aucune clôture mesurée pour l'instant.`;
  const ic=w.ic95 ? ` [${pct(w.ic95[0])} ; ${pct(w.ic95[1])}]` : '';
  return `CLV Winamax depuis le ${depuis} : <b class="${signe(w.moyenne)}">${pct(w.moyenne)}</b>${ic} sur ${w.n} cote${w.n>1?'s':''} (${w.matchs} match${w.matchs>1?'s':''}). À revoir le ${revoir}.`;
}
// Noms des recommandées avant l'arrivée du laboratoire (bloc différé) : même numérotation que lignesStrategies
// (« Pinnacle 12 », règles dans l'ordre du laboratoire) ; les variantes gardent leur nom.
function nomsAvantLaboratoire() {
  const noms=new Map(), numeros={};
  for (const [id, ref] of D.regles_labo || []) noms.set(id, `${ref} ${numeros[ref]=(numeros[ref] || 0)+1}`);
  for (const [id, v] of Object.entries(D.variantes || {})) if (v && v.nom) noms.set(id, v.nom);
  return noms;
}
// Zones de l'accueil tirées du catalogue des prises : « en chargement » tant qu'il manque (aria-busy, comme les onglets
// qui attendent donnees.json), puis un message si la connexion l'a empêché. Vrai quand l'accueil doit s'arrêter là.
function accueilEnAttente(attente, echec) {
  const zones=['acc-values','acc-courbe','acc-derniers'];
  for (const id of ['acc-kpis', ...zones]) document.getElementById(id)?.setAttribute('aria-busy', String(attente && !echec));
  if (!attente) return false;
  document.getElementById('acc-kpis').innerHTML=['Gain net','ROI','Réussite','En cours'].map(t=>
    `<div class="acc-kpi"><p>${e(t)}</p><strong>${echec ? '—' : '…'}</strong><span>${echec ? 'indisponible' : 'chargement'}</span></div>`).join('');
  document.getElementById('acc-titre').textContent='Cotes Value';
  document.getElementById('une-chapo').textContent='';
  document.getElementById('acc-values-n').textContent='';
  const aide=`<p class="aide">${echec ? 'Paris indisponibles (connexion) : recharge la page.' : 'Chargement des paris…'}</p>`;
  for (const id of zones) document.getElementById(id).innerHTML=aide;
  return true;
}
function rendreAccueil() {
  const cible=document.getElementById('acc-kpis');if(!cible) return;
  const maintenant=new Date();
  const jour=new Intl.DateTimeFormat('fr-FR',{timeZone:'Europe/Paris',weekday:'long',day:'numeric',month:'long',year:'numeric'}).format(maintenant);
  const heure=new Intl.DateTimeFormat('fr-FR',{timeZone:'Europe/Paris',hour:'2-digit',minute:'2-digit'}).format(maintenant).replace(':',' h ');
  document.getElementById('une-date').textContent=`${jour} · relevé de ${heure}`;
  const mise=nomMiseAccueil(miseMode);
  const boosts=((D.boosts || {}).actuels || []).filter(b=>b.verdict==='jouer');
  document.getElementById('acc-boosts-n').textContent=boosts.length ? String(boosts.length) : '';
  document.getElementById('acc-boosts').innerHTML=boosts.length ? boosts.map(ligneAccueilBoost).join('')
    : '<p class="aide">Aucun boost à jouer pour l\'instant.</p>';
  // Winamax à part (cotes/site/construction.py, winamax_a_part) : values du dernier relevé, jamais des paris.
  const winamax=(D.winamax_a_part || []).map(o=>({...o, statut:'en_cours'}));
  document.getElementById('acc-winamax-n').textContent=winamax.length ? String(winamax.length) : '';
  document.getElementById('acc-winamax').innerHTML=winamax.length ? winamax.map(ligneAccueilPari).join('')
    : '<p class="aide">Aucune value Winamax au dernier relevé.</p>';
  document.getElementById('acc-winamax-clv').innerHTML=texteSuiviWinamax(D.winamax_suivi);
  // Recommandées (cotes/recommandations.py) : la liste de la semaine, avec leur preuve et leur résultat depuis l'entrée.
  const noms=D.laboratoire && D.laboratoire.resultats ? new Map(lignesStrategies('futur').map(r=>[r.id, r.nomCourt || r.nom]))
    : nomsAvantLaboratoire();
  const recos=(D.recommandees && D.recommandees.actuelles) || [];
  document.getElementById('acc-top5').innerHTML=recos.length ? recos.map((x,i)=>carteRecommandee(x,i,noms)).join('')
    : '<p class="aide">Aucune stratégie ne bat encore la clôture de façon prouvée.</p>';
  // Catalogue des prises encore en route (catalogue.json, web/modele.html › chargerCatalogue) : les chiffres tirés des
  // paris attendent (aria-busy), sans rien noter pour la visite suivante (comparerChiffres) ; le reste est déjà là.
  const attente=typeof catalogueEnAttente!=='undefined' && catalogueEnAttente;
  if (accueilEnAttente(attente, attente && typeof catalogueEchec!=='undefined' && catalogueEchec)) return;
  // Premier chiffre : les cotes de 10 au plus. Au-delà, c'est de la loterie (quelques gains sur des centaines de
  // paris) qui masquait tout le reste.
  const unes=fiches.filter(p=>p.unique_bilan && p.gain!=null && !(p.cote>10));
  const reglees=typeof enSources==='function' ? enSources(unes) : unes,s=statsBU(reglees);
  const enCours=fiches.filter(p=>p.statut==='en_cours' && !p.a_regler);
  const autreKelly=miseMode==='fixe', autre=bilanEnMise(unes,autreKelly), nomAutre=nomMiseAccueil(autreKelly ? 'kelly' : 'fixe');
  // Variation chiffrée depuis la visite précédente sur cet appareil (bourse.js) ; le clignotement est dans interface.js.
  const bouge=typeof comparerChiffres==='function' ? comparerChiffres(`${miseMode}|${typeof BANKROLL!=='undefined'?BANKROLL:''}`,
    {net:s.net, roi:s.roi, reussite:s.reussite, encours:enCours.length}) : {};
  const variation=(k,texte)=>bouge[k]==null ? '' : `<em class="cv-delta ${bouge[k]>0?'pos':'neg'}" title="Depuis ta dernière visite">${bouge[k]>0?'▲':'▼'} ${texte(bouge[k])}</em>`;
  cible.innerHTML=[
    ['Gain net',eurC(s.net),signe(s.net),`${s.n} paris réglés · ${mise}`,variation('net',v=>eurC(v))],
    ['ROI',pct(s.roi),signe(s.net),`en ${nomAutre} : ${pct(autre.roi)}`,variation('roi',v=>pct(v))],
    ['Réussite',pctEntier(s.reussite),'','paris gagnés',variation('reussite',v=>pct(v))],
    ['En cours',String(enCours.length),'','pas encore réglés',variation('encours',v=>(v>0?'+':'')+v)]
  ].map(([t,v,c,d,x])=>`<div class="acc-kpi"><p>${e(t)}</p><strong class="${c}">${e(v)}</strong><span>${e(d)}</span>${x}</div>`).join('');
  // À jouer : la règle de la page Décision (bookmaker ET référence qui battent la clôture Pinnacle).
  // Les paris à jouer en premier d'abord (tri stable : l'ordre de la page Décision est gardé à l'intérieur).
  const jouer=(typeof decisionParis==='function' ? decisionParis(fiches, D.decision, D.protocole).jouer : [])
    .map((x,i)=>[x,i]).sort((a,b)=>(prioritaire(b[0].p)-prioritaire(a[0].p)) || a[1]-b[1]).map(x=>x[0]);
  document.getElementById('acc-titre').textContent=jouer.length ? `${jouer.length} pari${jouer.length>1?'s':''} à jouer` : 'Rien à jouer pour l\'instant';
  document.getElementById('une-chapo').innerHTML=chapoAccueil(jouer, enCours.length);
  document.getElementById('acc-values-n').textContent=jouer.length ? `${jouer.length} sur ${enCours.length} en cours` : '';
  document.getElementById('acc-values').innerHTML=jouer.length ? jouer.map(x=>ligneAccueilPari(x.p)).join('')
    : '<p class="aide">Aucun pari ne passe la règle du jour.</p>';
  // Gain cumulé des paris uniques (même courbe que le Bilan, tracée en marches), avec la ligne témoin : gain attendu
  // cumulé et marge du hasard (variance cumulée de chaque pari, 5e colonne).
  const zoneCourbe=document.getElementById('acc-courbe');
  zoneCourbe.innerHTML=grandeCourbe(pointsDepuisParis(reglees),undefined,zoneCourbe.clientWidth);
  document.getElementById('acc-courbe-mise').textContent=`paris uniques · ${mise} × sources`;
  const zoneMises=document.getElementById('acc-courbe-mises');
  if (zoneMises) zoneMises.textContent=typeof texteMises==='function' ? texteMises(reglees) : '';
  // Derniers résultats : les cinq derniers paris uniques réglés.
  const derniers=fiches.filter(p=>p.unique_bilan && p.gain!=null && p.regle_le).sort((a,b)=>Date.parse(b.regle_le)-Date.parse(a.regle_le)).slice(0,5);
  document.getElementById('acc-derniers').innerHTML=derniers.length ? derniers.map(p=>`<div class="acc-resultat"><span><b>${e(p.domicile)} – ${e(p.exterieur)}</b>
<small>${e(p.pari)} · ${e(p.bookmaker)} ${cote(p.cote)}</small></span><b class="${signe(p.gain)}">${eur(p.gain)}</b></div>`).join('')
    : '<p class="aide">Aucun résultat récent.</p>';
  if (typeof tableauCotation === 'function') { tableauCotation(enCours, jouer); afficherSeance(enCours); }
  if (typeof bandeauBoursier === 'function') {
    const court=t=>String(t || '');
    bandeauBoursier([
      ['Gain net', eurC(s.net), '', signe(s.net)],
      ['ROI', pct(s.roi), '', signe(s.net)],
      ['Réussite', pctEntier(s.reussite), '', ''],
      ['En cours', String(enCours.length), '', ''],
      ...jouer.map(x=>[`${court(x.p.domicile)} – ${court(x.p.exterieur)}`, cote(x.p.cote), pct(x.p.ecart), 'pos']),
      ...derniers.map(p=>[`${court(p.domicile)} – ${court(p.exterieur)}`, cote(p.cote), eur(p.gain), signe(p.gain)])
    ]);
  }
}
