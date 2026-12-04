export const ORIGIN = 'https://matttgic.github.io';
export const SITE = ORIGIN + '/cotes-value/';
// Toute stratégie du site, sans liste figée ici (Eden, ajoutée côté site, était refusée) :
// un comparateur (« strategie », « m3_structure »…) ou une règle du laboratoire (« labo:PIN-1.3-2-e2-h36 »).
export const CLE_STRATEGIE = /^(?:[a-z][a-z0-9_]{0,39}|labo:[A-Z]{3}-\d+(?:\.\d+)?-\d+(?:\.\d+)?-e\d{1,2}-h\d{1,3})$/;
export const MAX_STRATEGIES = 64;
const cleValide = s => typeof s==='string' && CLE_STRATEGIE.test(s);
export const hash = async s => [...new Uint8Array(await crypto.subtle.digest('SHA-256',new TextEncoder().encode(s)))].map(x=>x.toString(16).padStart(2,'0')).join('');
const date = x => typeof x==='string' ? Date.parse(x) : NaN;
export function validSubscription(s) {
  try {
    const u = new URL(s.endpoint);
    if (u.protocol!=='https:' || u.port || u.username || u.password ||
      !['fcm.googleapis.com','updates.push.services.mozilla.com','web.push.apple.com'].includes(u.hostname) || u.pathname.length<10) return false;
    return [['p256dh',65],['auth',16]].every(([k,n])=>{
      const v=s.keys[k];
      if (typeof v!=='string' || !/^[A-Za-z0-9_-]+={0,2}$/.test(v)) return false;
      const b=atob(v.replace(/-/g,'+').replace(/_/g,'/'));
      return b.length===n && (k!=='p256dh' || b.charCodeAt(0)===4);
    });
  } catch { return false; }
}
export function validAlert(a,now=Date.now()) {
  return a && /^[a-f0-9]{64}$/.test(a.id) && Array.isArray(a.strategies) &&
    a.strategies.length>0 && a.strategies.length<=MAX_STRATEGIES && a.strategies.every(cleValide) &&
    Array.isArray(a.labels) && a.labels.length<=MAX_STRATEGIES && a.labels.every(s=>typeof s==='string' && s.length<=80) &&
    a.validations && a.strategies.every(s=>Number.isFinite(date(a.validations[s]))) &&
    Number.isFinite(a.cote) && a.cote>1 && a.cote<=100 &&
    ['match','pari','bookmaker'].every(k=>typeof a[k]==='string' && a[k].length>0 && a[k].length<=250) &&
    date(a.debut)>now+60000 && date(a.detecte)<=now+60000 && date(a.detecte)>=now-15*60000;
}
// Page du match chez le bookmaker (champ « lien » de l'alerte, cotes/liens.py). Le téléphone l'ouvre tel quel au toucher :
// seulement https, sans identifiants ni port, et seulement les sites suivis (ou la recherche Google de secours).
const HOTES_BOOKMAKERS = /(^|\.)(winamax\.fr|betclic\.fr|pmu\.fr|unibet\.fr|olybet\.fr|vbet\.fr|netbet\.fr|genybet\.fr|google\.com)$/;
const JOURNAL_REPONSES = new Set(['joue', 'refuse', 'plafonne', 'disparu']);
const JOURNAL_MAX = 2000;
export function assainirJournal(brut) {
  if(!brut || typeof brut!=='object' || Array.isArray(brut)) return null;
  const out={};
  let n=0;
  for(const [id,x] of Object.entries(brut)) {
    if(n>=JOURNAL_MAX) break;
    if(!/^[a-z0-9]{1,40}$/i.test(id) || !x || typeof x!=='object' || !JOURNAL_REPONSES.has(x.r)) continue;
    const entree={r:x.r,cote:null,le:typeof x.le==='string' && x.le.length<=40 ? x.le : ''};
    if(typeof x.cote==='number' && Number.isFinite(x.cote) && x.cote>1 && x.cote<=1000) entree.cote=Math.round(x.cote*100)/100;
    if(typeof x.mise==='number' && Number.isFinite(x.mise) && x.mise>0 && x.mise<=1000000) entree.mise=Math.round(x.mise*100)/100;
    out[id]=entree;
    n++;
  }
  return out;
}
export function lienSur(lien) {
  if(typeof lien!=='string' || lien.length>600) return null;
  try {
    const u=new URL(lien);
    if(u.protocol!=='https:' || u.port || u.username || u.password || !HOTES_BOOKMAKERS.test(u.hostname)) return null;
    if(u.hostname.endsWith('google.com') && u.pathname!=='/search') return null;
    return u.href;
  } catch { return null; }
}
export function alertsFor(device,alerts,now=Date.now()) {
  return alerts.filter(a=>validAlert(a,now) && a.strategies.some(s=>device.strategies.includes(s) &&
    date(a.validations[s])>=date(device.since_at) && date(a.validations[s])>=now-15*60000 && date(a.validations[s])<=now+60000));
}
export function validClaims(p) {
  return p.repository_id==='1404917041' && p.repository_owner_id==='183744829' &&
    p.repository==='Matttgic/cotes-value' && p.ref==='refs/heads/ccr-148b8ccc-phitmr' &&
    p.workflow_ref==='Matttgic/cotes-value/.github/workflows/collecte.yml@refs/heads/ccr-148b8ccc-phitmr' &&
    ['push','schedule','workflow_dispatch'].includes(p.event_name);
}
// Borne le corps accumulé en mémoire, même sans Content-Length ou si celui-ci ment.
async function lireCorps(req, limite=200000) {
  if(!req.body) return '';
  const reader=req.body.getReader(), decoder=new TextDecoder();
  let total=0, texte='';
  try {
    while(true) {
      const {done,value}=await reader.read();
      if(done) return texte+decoder.decode();
      total+=value.byteLength;
      if(total>limite) {await reader.cancel();return null;}
      texte+=decoder.decode(value,{stream:true});
    }
  } finally {reader.releaseLock();}
}
export function createHandler({db,config,authorize,send,clock=Date.now}) {
  return async req => {
    const origin=req.headers.get('Origin');
    const headers={'Content-Type':'application/json','Cache-Control':'no-store','Vary':'Origin','X-Content-Type-Options':'nosniff'};
    if(origin===ORIGIN) Object.assign(headers,{'Access-Control-Allow-Origin':ORIGIN,
      'Access-Control-Allow-Headers':'content-type,authorization','Access-Control-Allow-Methods':'GET,POST,OPTIONS'});
    const reply=(obj,status=200)=>new Response(JSON.stringify(obj),{status,headers});
    if(origin && origin!==ORIGIN) return reply({error:'Origine refusée'},403);
    if(req.method==='OPTIONS') return new Response(null,{status:204,headers});
    const action=new URL(req.url).pathname.split('/').pop();
    try {
      if(req.method==='GET' && action==='config') {
        const c=await config(); return reply({publicKey:c.publicKey});
      }
      if(req.method!=='POST') return reply({error:'Méthode refusée'},405);
      if(action==='dispatch' || action==='strategies') {
        if(!await authorize(req.headers.get('Authorization')||'')) return reply({error:'Accès refusé'},401);
      } else if(origin!==ORIGIN) return reply({error:'Origine requise'},403);
      if(Number(req.headers.get('Content-Length')||0)>200000) return reply({error:'Requête trop grande'},413);
      const raw=await lireCorps(req);
      if(raw===null) return reply({error:'Requête trop grande'},413);
      let body; try {body=JSON.parse(raw);} catch {return reply({error:'JSON invalide'},400);}
      if(!body || typeof body!=='object' || Array.isArray(body)) return reply({error:'Requête invalide'},400);
      const now=clock();
      // Stratégies cochées sur les appareils actifs : lues par le job GitHub (Pushover), même identité que « dispatch ».
      // Seulement des clés de stratégie : ni abonnement, ni jeton, ni identifiant d'appareil.
      if(action==='strategies') {
        // Le choix enregistré pour Pushover (page Notifications, code personnel) prime, même vide ; tant qu'aucun choix
        // n'existe, repli sur les cases des appareils Chrome actifs.
        const choix=await db('cv_pushover_choix?id=eq.true&select=strategies');
        if(choix.length) return reply({strategies:[...new Set(choix[0].strategies.filter(cleValide))].sort(),source:'pushover'});
        const devices=await db('cv_push_devices?enabled=eq.true&select=strategies');
        const cles=[...new Set(devices.flatMap(d=>Array.isArray(d.strategies)?d.strategies:[]).filter(cleValide))].sort();
        return reply({strategies:cles,source:'chrome'});
      }
      // Choix Pushover, depuis la page du site, sans abonnement Chrome. Lecture libre (de simples clés de stratégie) ;
      // écriture seulement avec le code personnel (haché ici, comparé en base) : la première écriture le définit.
      if(action==='pushover-lire') {
        const choix=await db('cv_pushover_choix?id=eq.true&select=strategies,updated_at');
        return reply(choix.length?{defini:true,strategies:choix[0].strategies.filter(cleValide),maj:choix[0].updated_at}:{defini:false,strategies:[]});
      }
      if(action==='pushover-ecrire') {
        if(!/^[0-9a-f]{64}$/.test(body.token||'') || !Array.isArray(body.strategies) || body.strategies.length>MAX_STRATEGIES ||
          !body.strategies.every(cleValide)) return reply({error:'Code ou stratégies invalides'},400);
        const ok=await db('rpc/cv_pushover_choix_ecrire','POST',{p_token:await hash(body.token),p_strategies:[...new Set(body.strategies)]});
        return reply(ok?{ok:true}:{error:'Code personnel refusé'},ok?200:403);
      }
      // Journal réel (web/journal.js) : protégé par le même code personnel que Pushover (cv_pushover_choix.token_hash).
      if(action==='journal-lire') {
        if(!/^[0-9a-f]{64}$/.test(body.token||'')) return reply({error:'Code invalide'},400);
        const entries=await db('rpc/cv_journal_lire','POST',{p_token:await hash(body.token)});
        if(entries===null || typeof entries!=='object' || Array.isArray(entries)) return reply({error:'Code personnel refusé'},403);
        return reply({ok:true,entries});
      }
      if(action==='journal-ecrire') {
        if(!/^[0-9a-f]{64}$/.test(body.token||'')) return reply({error:'Code invalide'},400);
        const propres=assainirJournal(body.entries);
        if(!propres) return reply({error:'Journal invalide'},400);
        const ok=await db('rpc/cv_journal_ecrire','POST',{p_token:await hash(body.token),p_entries:propres});
        return reply(ok?{ok:true,count:Object.keys(propres).length}:{error:'Code personnel refusé'},ok?200:403);
      }
      if(action==='dispatch') {
        if(!Array.isArray(body.alertes) || body.alertes.length>100 ||
          !Number.isFinite(date(body.generated_at)) || Math.abs(now-date(body.generated_at))>10*60000)
          return reply({error:'Relevé périmé ou invalide'},400);
        let sent=0,expired=0,failed=0;
        const devices=await db('cv_push_devices?enabled=eq.true&select=*');
        for(const d of devices) {
          if(now-date(d.updated_at)>90*86400000) {await db(`cv_push_devices?id=eq.${d.id}`,'DELETE');continue;}
          for(const a of alertsFor(d,body.alertes,now)) {
            if(!await db('rpc/cv_push_claim','POST',{p_device:d.id,p_alert:a.id})) continue;
            const ttl=Math.max(1,Math.min(300,Math.floor((date(a.debut)-now)/1000)));
            const result=await send(d.subscription,{
              id:a.id,title:`${a.bookmaker} · ${a.cote.toFixed(2).replace('.',',')}`,
              body:`${a.match}\n${a.pari}\n${a.labels.join(' · ')}`.slice(0,500),
              debut:a.debut,expires_at:new Date(now+ttl*1000).toISOString(),
              ...(lienSur(a.lien)?{url:lienSur(a.lien)}:{})
            },ttl);
            if(result>=200 && result<300) {
              await db(`cv_push_deliveries?device_id=eq.${d.id}&alert_id=eq.${a.id}`,'PATCH',{sent_at:new Date(now).toISOString()});sent++;
            } else if(result===404 || result===410) {await db(`cv_push_devices?id=eq.${d.id}`,'DELETE');expired++;break;}
            else failed++;
          }
        }
        await db(`cv_push_deliveries?claimed_at=lt.${encodeURIComponent(new Date(now-8*86400000).toISOString())}`,'DELETE');
        return reply({ok:failed===0,sent,expired,failed,devices:devices.length});
      }
      if(!/^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$/.test(body.id||'') || !/^[0-9a-f]{64}$/.test(body.token||''))
        return reply({error:'Identité appareil invalide'},400);
      const token=await hash(body.token);
      if(action==='subscribe') {
        if(!validSubscription(body.subscription) || !Array.isArray(body.strategies) ||
          body.strategies.length<1 || body.strategies.length>MAX_STRATEGIES || !body.strategies.every(cleValide))
          return reply({error:'Abonnement ou stratégies invalides'},400);
        const ok=await db('rpc/cv_push_register','POST',{p_id:body.id,p_token:token,
          p_endpoint:await hash(body.subscription.endpoint),p_subscription:body.subscription,p_strategies:[...new Set(body.strategies)]});
        return reply(ok?{ok:true}:{error:'Appareil refusé ou limite atteinte'},ok?200:409);
      }
      const rows=await db(`cv_push_devices?id=eq.${body.id}&token_hash=eq.${token}&select=*`);
      const d=rows[0]; if(!d) return reply({error:'Abonnement introuvable'},404);
      if(action==='status') return reply({enabled:d.enabled,strategies:d.strategies,since:d.since_at});
      if(action==='unsubscribe') {await db(`cv_push_devices?id=eq.${d.id}`,'DELETE');return reply({ok:true});}
      if(action==='test') {
        if(d.test_at && now-date(d.test_at)<30000) return reply({error:'Attends 30 secondes entre deux tests'},429);
        const claimed=await db(`cv_push_devices?id=eq.${d.id}&or=(test_at.is.null,test_at.lt.${encodeURIComponent(new Date(now-30000).toISOString())})`,'PATCH',{test_at:new Date(now).toISOString()});
        if(!claimed.length) return reply({error:'Attends 30 secondes entre deux tests'},429);
        const result=await send(d.subscription,{id:await hash('test|'+d.id+'|'+now),
          title:'Test Cotes Value',body:'Notifications Chrome actives sur cet appareil.',
          debut:new Date(now+3600000).toISOString(),expires_at:new Date(now+300000).toISOString()},300);
        if(result===404 || result===410) await db(`cv_push_devices?id=eq.${d.id}`,'DELETE');
        return reply(result>=200&&result<300?{ok:true}:{error:'Envoi impossible : réactive les notifications'},result>=200&&result<300?200:502);
      }
      return reply({error:'Action inconnue'},404);
    } catch {return reply({error:'Service temporairement indisponible'},503);}
  };
}
