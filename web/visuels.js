// Petits visuels locaux : uniquement les valeurs observées, jamais une projection.
const nomsSports={football:'Football',basket:'Basket',tennis:'Tennis',hockey:'Hockey',volley:'Volley',handball:'Handball',rugby:'Rugby',football_americain:'Foot US',baseball:'Baseball'};
// Ligne témoin des courbes : le gain attendu si les cotes justes sont exactes (mise × (cote / cote juste − 1), cumulé),
// et autour, la marge du hasard (80 % des cas : ± 1,28 écart type). Points : [instant (s), réel, attendu, écart type].
const Z_TEMOIN=1.2816;
const avecTemoin=pts=>pts.length>0 && pts.every(p=>Number.isFinite(p[2]));
const margeTemoin=p=>Number.isFinite(p[3])?Z_TEMOIN*p[3]:0;
// Points d'une liste de paris réglés (fiches du site) : gain cumulé par date de règlement.
// `poids(p)` : nombre de mises du pari (1 par défaut).
function pointsDepuisParis(liste, poids=()=>1) {
  const regles=(liste || []).filter(p=>Number.isFinite(p.gain) && p.regle_le && Number.isFinite(Date.parse(p.regle_le)))
    .sort((a,b)=>Date.parse(a.regle_le)-Date.parse(b.regle_le));
  let reel=0,attendu=0,variance=0;
  return regles.map(p=>{
    const w=poids(p),mise=Number.isFinite(p.mise)&&p.mise>0?p.mise:10,c=p.cote,j=p.cote_juste;
    reel+=w*p.gain;
    if(Number.isFinite(c) && c>1) {
      const ok=Number.isFinite(j) && j>1,q=ok?1/j:1/c;
      if(ok) attendu+=w*mise*(c/j-1);
      variance+=w*w*(mise*c)**2*q*(1-q);
    }
    return [Math.floor(Date.parse(p.regle_le)/1000),Math.round(reel*100)/100,Math.round(attendu*100)/100,Math.round(Math.sqrt(variance)*100)/100];
  });
}
// Verdict lisible sous un graphique : réel, attendu et sa marge, puis conforme / au-dessus / en dessous.
function verdictTemoin(points) {
  const pts=(points || []).filter(p=>Number.isFinite(p[1]));
  if(!avecTemoin(pts)) return '';
  const d=pts.at(-1),ecart=d[1]-d[2],marge=margeTemoin(d);
  const euros=v=>{v=visuelBankroll(v);return (v>0?'+':'')+Math.round(v)+' €';},classe=v=>v>0?'pos':v<0?'neg':'';
  const [mot,c]=Math.abs(ecart)<=marge?['Conforme à l’attendu','']:ecart>0?['Au-dessus de l’attendu','pos']:['En dessous de l’attendu','neg'];
  return `<p class="temoin"><span><i class="temoin-reel"></i>Réel <b class="${classe(d[1])}">${euros(d[1])}</b></span>`+
    `<span><i class="temoin-attendu"></i>Attendu <b>${euros(d[2])}</b> <small>± ${Math.round(visuelBankroll(marge))} € de hasard</small></span>`+
    `<b class="temoin-mot ${c}">${mot}</b></p>`;
}
function dimensionsCourbe(largeur) {
  const nav=typeof window!=='undefined' && typeof document!=='undefined';
  const vue=nav ? Math.min(window.innerWidth || 360, document.documentElement?.clientWidth || 360) : 360;
  const zone=((nav && document.querySelector?.('main')?.clientWidth) || vue)-(vue<761 ? 32 : 96);
  const W=Math.round(Math.min(960,Math.max(300,largeur || zone)));
  return {W,H:Math.round(Math.min(280,Math.max(160,W*.38)))};
}
function grandeCourbe(points, couleur='var(--accent)', largeur=0) {
  const pts=(points || []).filter(p=>Number.isFinite(p[0]) && Number.isFinite(p[1]));
  if (pts.length<2) return '<span class="courbe-absente">Courbe disponible après deux règlements</span>';
  const temoin=avecTemoin(pts);
  const vals=pts.flatMap(p=>temoin?[p[1],p[2]+margeTemoin(p),p[2]-margeTemoin(p)]:[p[1]]);
  const lo=Math.min(0,...vals),hi=Math.max(0,...vals);
  const euros=v=>{v=visuelBankroll(v);return (v>0?'+':'')+Math.round(v)+' €';};
  // Marge gauche à la taille des montants (« +4949 € » n'est plus coupé).
  const {W,H}=dimensionsCourbe(largeur),g=Math.max(48,Math.ceil(8+6.6*Math.max(...[hi,lo].map(v=>euros(v).length)))),d=8,h=12,b=24;
  const t0=pts[0][0],t1=pts.at(-1)[0],x=t=>g+(t-t0)/(t1-t0 || 1)*(W-g-d);
  const y=v=>H-b-(v-lo)/(hi-lo || 1)*(H-b-h);
  let path=`M ${g} ${y(0)}`;
  for(const [t,v] of pts) path+=` H ${x(t).toFixed(1)} V ${y(v).toFixed(1)}`;
  const jour=t=>new Date(t*1000).toLocaleDateString('fr-FR',{timeZone:'Europe/Paris',day:'numeric',month:'short'});
  // Montant d'une graduation seulement s'il ne chevauche pas un autre (« 0 € » et « -50 € » collés au bas du graphique).
  const etiquetees=[];
  const graduations=[...new Set([hi,0,lo])].map(v=>{
    const libre=etiquetees.every(w=>Math.abs(y(w)-y(v))>=12);if(libre) etiquetees.push(v);
    return `<line x1="${g}" x2="${W-d}" y1="${y(v)}" y2="${y(v)}" stroke="var(--ligne)"${v?'':' stroke-dasharray="3 3"'}/>${libre?`
    <text x="${g-4}" y="${y(v)+3}" text-anchor="end">${euros(v)}</text>`:''}`;}).join('');
  const ligne=f=>pts.map(p=>`L ${x(p[0]).toFixed(1)} ${y(f(p)).toFixed(1)}`).join(' ');
  const bande=temoin?`<path class="temoin-bande" d="M ${g} ${y(0)} ${ligne(p=>p[2]+margeTemoin(p))} ${[...pts].reverse().map(p=>`L ${x(p[0]).toFixed(1)} ${y(p[2]-margeTemoin(p)).toFixed(1)}`).join(' ')} Z" fill="var(--attendu)" fill-opacity=".16" stroke="none"/>`:'';
  const attendu=temoin?`<path d="M ${g} ${y(0)} ${ligne(p=>p[2])}" fill="none" stroke="var(--attendu)" stroke-width="1.6" stroke-dasharray="5 4"/>`:'';
  return `<svg class="grande-courbe" viewBox="0 0 ${W} ${H}" style="max-width:${W}px" role="img" aria-label="Gain cumulé : ${euros(pts.at(-1)[1])} après ${pts.length} règlements${temoin?`, attendu ${euros(pts.at(-1)[2])}`:''}">
    ${graduations}${bande}${attendu}<path d="${path}" fill="none" stroke="${e(couleur)}" stroke-width="2"/>
    <circle cx="${x(pts.at(-1)[0])}" cy="${y(pts.at(-1)[1])}" r="3.5" fill="${e(couleur)}"/>
    <text x="${g}" y="${H-6}">${jour(t0)}</text><text x="${W-d}" y="${H-6}" text-anchor="end">${jour(t1)}</text></svg>${verdictTemoin(pts)}`;
}
// Montants pour la bankroll choisie (modele.html) ; inchangés quand ce fichier est testé seul.
function visuelBankroll(v) {return typeof enBankroll==='function'?enBankroll(v):v;}
