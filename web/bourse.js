// Habillage « marché boursier » : tableau de cotation façon terminal, séance ouverte ou close, chiffres qui
// clignotent depuis la dernière visite, tendance 30 jours des stratégies, carte de chaleur sport × bookmaker et
// gain de chaque semaine en barres. Lecture seule des données déjà chargées : rien n'est calculé côté serveur.

// Symbole boursier d'un match : trois lettres par équipe, sans accents (« OLOMOUC – LIBEREC » → « OLO-LIB »).
function symboleMatch(p) {
  const trois=t=>String(t || '?').normalize('NFD').replace(/[̀-ͯ]/g,'').replace(/[^A-Za-z0-9]/g,'').slice(0,3).toUpperCase() || '?';
  return `${trois(p.domicile)}-${trois(p.exterieur)}`;
}

// Tableau de cotation : les paris en cours triés par écart de value, les paris « à jouer » marqués ●.
function tableauCotation(enCours, jouer) {
  const zone=document.getElementById('acc-cotation');if(!zone) return;
  const aJouer=new Set(jouer.map(x=>x.p.id));
  const lignes=[...enCours].filter(p=>Number.isFinite(p.ecart)).sort((a,b)=>b.ecart-a.ecart).slice(0,10);
  if(!lignes.length){zone.innerHTML='';zone.hidden=true;return;}
  zone.hidden=false;
  const heure=new Intl.DateTimeFormat('fr-FR',{timeZone:'Europe/Paris',hour:'2-digit',minute:'2-digit'}).format(new Date());
  zone.innerHTML=`<div class="cv-terminal-tete"><b>Cotes en cours</b><span>${enCours.length} en cours · ● à jouer · ${heure}</span></div>
<div class="cv-terminal-ligne cv-terminal-entete" aria-hidden="true"><span>Match</span><span>Pari</span><span>Book</span><span>Cote</span><span>Juste</span><span>Écart</span></div>
${lignes.map(p=>{const j=aJouer.has(p.id),c=p.ecart>0?'pos':p.ecart<0?'neg':'';
  return `<div class="cv-terminal-ligne${j?' cv-a-jouer':''}" title="${e(p.domicile)} – ${e(p.exterieur)} · ${e(p.pari)}"><span class="cv-symb">${j?'● ':''}${e(symboleMatch(p))}</span>`
  +`<span class="cv-pari">${e(p.pari)}</span><span class="cv-book">${e(String(p.bookmaker || '').slice(0,3).toUpperCase())}</span>`
  +`<b>${cote(p.cote)}</b><span>${cote(p.cote_juste)}</span><i class="${c}">${p.ecart>0?'▲':p.ecart<0?'▼':''} ${pct(p.ecart)}</i></div>`;}).join('')}`;
}

// Séance ouverte tant qu'un pari en cours n'a pas commencé ; clôture sinon.
function etatSeance(enCours, maintenant=Date.now()) {
  const avenir=enCours.filter(p=>Date.parse(p.debut)>maintenant).length;
  return avenir ? {ouverte:true,texte:`Séance ouverte · ${avenir} match${avenir>1?'s':''} à venir`} : {ouverte:false,texte:'Clôture · aucun match à venir'};
}
function afficherSeance(enCours) {
  const date=document.getElementById('une-date');if(!date) return;
  const s=etatSeance(enCours);
  let b=document.getElementById('une-seance');
  if(!b){b=document.createElement('span');b.id='une-seance';date.after(b);}
  b.className='cv-seance'+(s.ouverte?' ouverte':'');b.textContent=s.texte;
}

// Chiffres clés comparés à ceux de la visite précédente sur cet appareil (même mise, même bankroll) : flèche et
// clignotement vert ou rouge s'ils ont bougé. La mémoire est lue une seule fois, à l'ouverture de la page.
const CLE_VUS='cv-chiffres-vus-v1';
const chiffresVisitePrecedente=(()=>{try{return JSON.parse(localStorage.getItem(CLE_VUS) || '{}');}catch{return {};}})();
function comparerChiffres(cle, valeurs) {
  const avant=chiffresVisitePrecedente[cle] || {}, vus={...chiffresVisitePrecedente};
  vus[cle]=valeurs;
  try{localStorage.setItem(CLE_VUS,JSON.stringify(vus));}catch{}
  const out={};
  for(const [k,v] of Object.entries(valeurs)) if(Number.isFinite(v) && Number.isFinite(avant[k]) && Math.abs(v-avant[k])>1e-9) out[k]=v-avant[k];
  return out;
}

// Tendance des 30 derniers jours d'une stratégie : petite courbe verte si elle monte, rouge si elle baisse.
function tendance30(points, maintenant=Date.now()) {
  const pts=(points || []).filter(p=>Number.isFinite(p[0]) && Number.isFinite(p[1]));
  if(pts.length<2) return '';
  const debut=maintenant/1000-30*86400, avant=pts.filter(p=>p[0]<debut).at(-1), dans=pts.filter(p=>p[0]>=debut);
  if(!dans.length) return '';
  const serie=[[debut,avant?avant[1]:0],...dans.map(p=>[p[0],p[1]])];
  const W=56,H=16,lo=Math.min(...serie.map(p=>p[1])),hi=Math.max(...serie.map(p=>p[1]));
  const x=t=>1+(t-debut)/(maintenant/1000-debut || 1)*(W-2), y=v=>H-1-(v-lo)/(hi-lo || 1)*(H-2);
  const delta=serie.at(-1)[1]-serie[0][1], c=delta>0?'pos':delta<0?'neg':'';
  return `<svg class="cv-tendance ${c}" viewBox="0 0 ${W} ${H}" width="${W}" height="${H}" role="img" aria-label="30 jours : ${eur(delta)}"><polyline fill="none" stroke="currentColor" stroke-width="1.3" vector-effect="non-scaling-stroke" points="${serie.map(p=>`${x(p[0]).toFixed(1)},${y(p[1]).toFixed(1)}`).join(' ')}"/></svg>`;
}

// Carte de chaleur : ROI par sport (lignes) et bookmaker (colonnes). Moins de 20 paris : case grisée, sans couleur.
function carteChaleur(L) {
  const zone=document.getElementById('bu-chaleur');if(!zone) return;
  const compte=(cle)=>{const m=new Map();for(const p of L){const k=cle(p);m.set(k,(m.get(k) || 0)+1);}return [...m].sort((a,b)=>b[1]-a[1]).map(x=>x[0]);};
  const sports=compte(p=>p.sport).slice(0,6), books=compte(p=>p.bookmaker).slice(0,6);
  if(!sports.length || !books.length){zone.innerHTML='<p class="aide">Aucun pari réglé sur cette période.</p>';return;}
  const cases=sports.map(sp=>books.map(b=>statsBU(L.filter(p=>p.sport===sp && p.bookmaker===b))));
  const fond=s=>{
    if(s.n<20 || !Number.isFinite(s.roi)) return '';
    const force=Math.round(12+Math.min(1,Math.abs(s.roi)/0.2)*36);   // 48 % au plus : texte lisible (AA) dans les deux thèmes
    return ` style="background:color-mix(in srgb, var(${s.roi>=0?'--vert':'--rouge'}) ${force}%, transparent)"`;
  };
  zone.style.setProperty('--cv-colonnes',books.length);
  zone.innerHTML=`<div class="cv-chaleur" role="table" aria-label="ROI par sport et bookmaker"><div class="cv-rangee" role="row"><span class="cv-chaleur-coin" role="columnheader"><span class="sr-only">Sport</span></span>${
    books.map(b=>`<span class="cv-chaleur-tete" role="columnheader" title="${e(b)}">${e(String(b).slice(0,7))}</span>`).join('')}</div>${
    sports.map((sp,i)=>`<div class="cv-rangee" role="row"><span class="cv-chaleur-sport" role="rowheader">${e(nomSport(sp))}</span>${cases[i].map((s,j)=>
      `<span class="cv-case${s.n<20?' cv-peu':''}" role="cell"${fond(s)} title="${e(nomSport(sp))} · ${e(books[j])} : ${s.n} paris${s.n?', ROI '+pct(s.roi)+', '+eurC(s.net):''}">${
        s.n<20?'<small>'+(s.n || '·')+'</small>':`<b>${pct(s.roi)}</b><small>${s.n}</small>`}</span>`).join('')}</div>`).join('')}</div>
<p class="aide">Couleur : ROI, plus foncé jusqu'à ±20 %. Grisé : moins de 20 paris, trop peu pour juger. Chiffre du bas : nombre de paris.</p>`;
}

// Semaine du lundi au dimanche, heure de Paris : clé = lundi 0 h (ms), commune aux chandeliers et au tableau.
const lundiParis=ms=>{const d=new Date(new Date(ms).toLocaleString('en-US',{timeZone:'Europe/Paris'}));d.setHours(0,0,0,0);d.setDate(d.getDate()-((d.getDay()+6)%7));return d.getTime();};
const jourSemaine=k=>new Date(k).toLocaleDateString('fr-FR',{day:'numeric',month:'short'});
// Paris réglés rangés par semaine de règlement, la plus récente en premier : [{k, nom, enCours, liste}].
function semainesParis(liste, maintenant=Date.now()) {
  const m=new Map(),courante=lundiParis(maintenant);
  for(const p of liste || []){
    const t=Date.parse(p.regle_le);
    if(!Number.isFinite(p.gain) || !Number.isFinite(t)) continue;
    const k=lundiParis(t);m.set(k,[...(m.get(k) || []),p]);
  }
  return [...m].sort((a,b)=>b[0]-a[0]).map(([k,l])=>({k,enCours:k===courante,nom:`Sem. du ${jourSemaine(k)}${k===courante?' (en cours)':''}`,liste:l}));
}

// Gain de chaque semaine (lundi–dimanche, heure de Paris) : une barre par semaine, depuis zéro, verte vers le haut si
// la semaine gagne, rouge vers le bas si elle perd, montant écrit au bout. Semaine en cours : barre claire.
// Gain de la semaine = gain cumulé à sa fin − gain cumulé à la fin de la semaine précédente (points de
// pointsDepuisParis). 16 semaines dessinées au plus, 8 sur un écran étroit pour que chaque montant reste lisible.
// Dessous, sur toutes les semaines de la période : total, moyenne des semaines terminées, meilleure et pire semaine.
function gainsHebdo(points, largeur=0, maintenant=Date.now()) {
  const pts=(points || []).filter(p=>Number.isFinite(p[0]) && Number.isFinite(p[1]));
  if(!pts.length) return '<span class="courbe-absente">Aucun pari réglé sur cette période</span>';
  const semaines=[];let precedent=0;
  for(const [t,v] of pts){
    const k=lundiParis(t*1000);let s=semaines.at(-1);
    if(!s || s.k!==k){s={k,o:precedent,v:0};semaines.push(s);}
    s.v=v-s.o;precedent=v;
  }
  const {W,H}=dimensionsCourbe(largeur),courante=lundiParis(maintenant),S=semaines.slice(W<600?-8:-16);
  const lo=Math.min(0,...S.map(s=>s.v)),hi=Math.max(0,...S.map(s=>s.v));
  const euros=v=>{v=visuelBankroll(v);return (v>0?'+':'')+Math.round(v)+' €';},court=v=>{v=Math.round(visuelBankroll(v));return (v>0?'+':'')+v;};
  const g=Math.max(48,Math.ceil(8+6.6*Math.max(euros(hi).length,euros(lo).length))),d=8,h=20,b=34;
  const pas=(W-g-d)/S.length,larg=Math.max(4,Math.min(36,pas*.62));
  const y=v=>H-b-(v-lo)/(hi-lo || 1)*(H-b-h),zero=y(0);
  const barres=S.map((s,i)=>{
    const x=g+pas*(i+.5),c=s.v>=0?'pos':'neg',enCours=s.k===courante,haut=Math.max(1,Math.abs(y(s.v)-zero));
    return `<g class="cv-barre ${c}${enCours?' en-cours':''}"><title>Semaine du ${jourSemaine(s.k)}${enCours?' (en cours)':''} : ${euros(s.v)}</title>`
      +`<rect x="${(x-larg/2).toFixed(1)}" y="${Math.min(zero,y(s.v)).toFixed(1)}" width="${larg.toFixed(1)}" height="${haut.toFixed(1)}" rx="2"/>`
      +`<text class="cv-montant" x="${x.toFixed(1)}" y="${(c==='pos'?y(s.v)-5:y(s.v)+13).toFixed(1)}" text-anchor="middle">${court(s.v)}</text></g>`;
  }).join('');
  const T=semaines,total=T.reduce((a,s)=>a+s.v,0),gagnantes=T.filter(s=>s.v>=0).length,finies=T.filter(s=>s.k!==courante);
  const moyenne=finies.length?finies.reduce((a,s)=>a+s.v,0)/finies.length:null;
  const meilleure=Math.max(...T.map(s=>s.v)),pire=Math.min(...T.map(s=>s.v)),cl=v=>v>0?'pos':v<0?'neg':'';
  const enCours=S.some(s=>s.k===courante),gS=S.filter(s=>s.v>=0).length;
  return `<svg class="grande-courbe cv-barres" viewBox="0 0 ${W} ${H}" style="max-width:${W}px" role="img" aria-label="${S.length} semaines : ${gS} gagnantes, ${S.length-gS} perdantes, total ${euros(S.reduce((a,s)=>a+s.v,0))}">
    <line x1="${g}" x2="${W-d}" y1="${zero}" y2="${zero}" stroke="var(--ligne)"/><text x="${g-4}" y="${zero+3}" text-anchor="end">0 €</text>
    ${hi>0 && zero-y(hi)>=14?`<text x="${g-4}" y="${y(hi)+3}" text-anchor="end">${euros(hi)}</text>`:''}${lo<0 && y(lo)-zero>=14?`<text x="${g-4}" y="${y(lo)+3}" text-anchor="end">${euros(lo)}</text>`:''}
    ${barres}<text x="${g}" y="${H-6}">${jourSemaine(S[0].k)}</text><text x="${W-d}" y="${H-6}" text-anchor="end">${jourSemaine(S.at(-1).k)}</text></svg>
<p class="temoin"><span>Total <b class="${cl(total)}">${euros(total)}</b> <small>sur ${T.length} semaine${T.length>1?'s':''}</small></span>${
  moyenne==null?'':`<span>Moyenne <b class="${cl(moyenne)}">${euros(moyenne)}</b> <small>par semaine terminée</small></span>`}
<span>Meilleure <b class="${cl(meilleure)}">${euros(meilleure)}</b></span><span>Pire <b class="${cl(pire)}">${euros(pire)}</b></span>
<span><b class="pos">${gagnantes}</b> gagnante${gagnantes>1?'s':''} · <b class="neg">${T.length-gagnantes}</b> perdante${T.length-gagnantes>1?'s':''}</span>${
  S.length<T.length?`<span><small>Graphique : les ${S.length} dernières</small></span>`:''}${enCours?'<span><small>Barre claire : semaine en cours</small></span>':''}</p>`;
}
