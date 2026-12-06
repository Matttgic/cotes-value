import {test} from 'node:test';
import assert from 'node:assert/strict';
import {readFileSync} from 'node:fs';
import vm from 'node:vm';
import {webcrypto} from 'node:crypto';

const SOURCE=readFileSync(new URL('../web/pushover.js',import.meta.url),'utf8');
const NOMS={eden:'Eden','labo:PIN-1.3-2-e2-h12':'Pinnacle 1','labo:PIN-1.3-2-e2-h36':'Pinnacle 2','labo:POL-1.3-2-e2-h12':'Polymarket 1'};

// Page minimale : les éléments dont le script a besoin, et quelques cases cochables.
function page({serveur,stockage={}}) {
  const el=id=>({id,value:'',textContent:'',disabled:false,innerHTML:'',classList:{toggle(){}}});
  const elements=Object.fromEntries(['pushover-strategies','pushover-message','pushover-sauver','pushover-code','pushover-etat'].map(id=>[id,el(id)]));
  let cochees=new Set();
  elements['pushover-strategies'].querySelectorAll=()=>[...cochees].map(value=>({value}));
  const appels=[];
  const ctx={
    document:{getElementById:id=>elements[id]||null},
    D:{notifications:{api:'https://f.test/cv',strategies:NOMS,details:{}}},
    e:s=>String(s).replace(/[&<>"]/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;'}[c])),
    lire:k=>stockage[k]??null,ecrire:(k,v)=>{stockage[k]=v;},
    crypto:webcrypto,TextEncoder,AbortSignal,Set,JSON,Error,Promise,
    fetch:async(url,opts)=>{
      const action=url.split('/').pop(), corps=JSON.parse(opts.body);
      appels.push([action,corps]);
      const [status,json]=serveur(action,corps);
      return {ok:status<400,status,json:async()=>json};
    }};
  vm.createContext(ctx);
  const demarrer=async()=>{vm.runInContext(SOURCE,ctx);await new Promise(r=>setTimeout(r,20));};
  return {ctx,elements,appels,stockage,demarrer,cocher:(...cles)=>{cochees=new Set(cles);}};
}

test('premier enregistrement : le code est exigé, haché, mémorisé, et jamais envoyé en clair',async()=>{
  const p=page({serveur:(action)=>action==='pushover-lire'?[200,{defini:false,strategies:[]}]:[200,{ok:true}]});
  await p.demarrer();
  assert.match(p.elements['pushover-etat'].textContent,/Aucun choix enregistré/);
  assert.ok(p.elements['pushover-strategies'].innerHTML.includes('Pinnacle 1'));
  p.cocher('eden','labo:PIN-1.3-2-e2-h12');
  await p.elements['pushover-sauver'].onclick();
  assert.equal(p.appels.filter(a=>a[0]==='pushover-ecrire').length,0);                  // pas de code : rien d'envoyé
  assert.match(p.elements['pushover-message'].textContent,/au moins 8 caractères/);
  p.elements['pushover-code'].value='  mon-code-secret ';
  await p.elements['pushover-sauver'].onclick();
  const envoi=p.appels.find(a=>a[0]==='pushover-ecrire')[1];
  assert.deepEqual(envoi.strategies,['eden','labo:PIN-1.3-2-e2-h12']);
  assert.match(envoi.token,/^[0-9a-f]{64}$/);assert.ok(!JSON.stringify(envoi).includes('mon-code-secret'));
  assert.equal(p.stockage['cv-pushover-v1'],envoi.token);                                // mémorisé : pas à retaper
  assert.equal(p.elements['pushover-code'].value,'');
  assert.match(p.elements['pushover-message'].textContent,/Enregistré/);
  assert.match(p.elements['pushover-etat'].textContent,/2 stratégies/);
});

test('code mémorisé : on enregistre sans le retaper ; code refusé : il est oublié et signalé',async()=>{
  const jeton='a'.repeat(64);
  let accepte=true;
  const p=page({stockage:{'cv-pushover-v1':jeton},serveur:(action)=>action==='pushover-lire'?
    [200,{defini:true,strategies:['eden']}]:(accepte?[200,{ok:true}]:[403,{error:'Code personnel refusé'}])});
  await p.demarrer();
  assert.match(p.elements['pushover-etat'].textContent,/1 stratégie\./);
  assert.ok(p.elements['pushover-strategies'].innerHTML.includes('checked'));          // la case enregistrée est cochée
  p.cocher('eden','labo:PIN-1.3-2-e2-h36');
  await p.elements['pushover-sauver'].onclick();
  assert.equal(p.appels.find(a=>a[0]==='pushover-ecrire')[1].token,jeton);
  accepte=false;
  await p.elements['pushover-sauver'].onclick();
  assert.match(p.elements['pushover-message'].textContent,/Code personnel refusé/);
  assert.equal(p.stockage['cv-pushover-v1'],'');                                       // le mauvais code mémorisé est effacé
  assert.equal(p.elements['pushover-sauver'].disabled,false);
});

test('tout décocher est un choix valide, et un serveur muet laisse la page utilisable',async()=>{
  const p=page({stockage:{'cv-pushover-v1':'b'.repeat(64)},serveur:(action)=>action==='pushover-lire'?[200,{defini:true,strategies:['eden']}]:[200,{ok:true}]});
  await p.demarrer();
  p.cocher();
  await p.elements['pushover-sauver'].onclick();
  assert.deepEqual(p.appels.find(a=>a[0]==='pushover-ecrire')[1].strategies,[]);
  assert.match(p.elements['pushover-message'].textContent,/aucune alerte Pushover/);
  const panne=page({serveur:()=>[503,{error:'Service temporairement indisponible'}]});
  await panne.demarrer();
  assert.match(panne.elements['pushover-etat'].textContent,/indisponible/);
  assert.equal(panne.elements['pushover-sauver'].disabled,true);
});

test('chaque base affiche son bilan (web/suivi.js, bilansBases) ; une base sans pari n\'est pas proposée',async()=>{
  const p=page({serveur:(action)=>action==='pushover-lire'?[200,{defini:true,strategies:['base_kalshi']}]:[200,{ok:true}]});
  p.ctx.fiches=[];
  p.ctx.bilansBases=()=>new Map([['base_pinnacle',{paris:700,regles:600,gagnes:300,gain:-12,roi:-0.2,attente:100,jours:7}],
    ['base_uniques',{paris:10,regles:0,gagnes:0,gain:0,roi:0,attente:4,jours:7}]]);
  p.ctx.D.notifications.strategies={base_uniques:'Paris uniques',base_pinnacle:'Pinnacle',base_betfair:'Betfair',base_kalshi:'Kalshi'};
  p.ctx.D.notifications.details={base_pinnacle:'Tous les paris repérés par Pinnacle · toutes tranches'};
  await p.demarrer();
  const html=p.elements['pushover-strategies'].innerHTML;
  assert.ok(html.includes('Réussite <b>50 %</b> (300/600)') && html.includes('<b class="neg">-12,00 €</b>') && html.includes('<b>100,0</b> paris/jour'));
  assert.ok(html.includes('Aucun pari réglé depuis le 14/10 · 4 en attente'));
  assert.ok(!html.includes('base_betfair'));                          // aucune donnée : pas proposée
  assert.ok(html.includes('value="base_kalshi" checked'));             // déjà cochée : reste visible pour la décocher
  assert.ok(!html.includes('NaN') && !html.includes('undefined'));
  p.cocher('base_pinnacle');
  p.elements['pushover-code'].value='code-personnel';
  await p.elements['pushover-sauver'].onclick();
  assert.deepEqual(p.appels.at(-1)[1].strategies,['base_pinnacle']);
});
