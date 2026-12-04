// Relais Unibet (Paris, eu-west-3) : depuis le serveur américain (Contabo, US Central), DataDome bloque
// régulièrement les pages HTML d'Unibet (HTTP 403) nécessaires pour récupérer le jeton X-LVS-HSToken et les nœuds
// de sports. Le serveur appelle cette fonction avec x-region: eu-west-3 (un appel toutes les ~12 h grâce à la
// persistance du jeton) ; elle lit la page depuis Paris et renvoie uniquement { status, jeton, noeuds, page }.
// Un mode optionnel ("action": "api") relaie aussi un appel /lvs-api si Unibet géobloque l'API aux États-Unis.
//
// Sécurité : verify_jwt est désactivé (supabase/config.toml), seul l'en-tête x-secret (UNIBET_RELAIS_SECRET)
// autorise l'appel ; seul l'hôte www.unibet.fr est joignable (aucun relais ouvert).
// Fichier autonome, sans import : il se colle tel quel dans l'éditeur de fonctions du tableau de bord Supabase.
export const PAGES_JETON = [
  "https://www.unibet.fr/sport/football",
  "https://www.unibet.fr/",
] as const;

export const SPORTS_CODES = new Set([
  "FOOT", "TENN", "BASK", "ICEH", "HAND", "VOLL", "RUGU", "AMFB",
  "BASE", "RUGL", "GOLF", "CYCL", "BOXI", "SNOO", "BADM", "MMA",
]);

const BASE_API = "https://www.unibet.fr/lvs-api/";
const CHEMIN_OK = /^[a-zA-Z0-9/_-]{1,200}$/;
const SCRIPT_ETAT = /<script[^>]*id="serverApp-state"[^>]*>([\s\S]*?)<\/script>/;

const ENTETES_HTML = {
  "User-Agent":
    "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/605.1.15 (KHTML, like Gecko) Version/17.6 Safari/605.1.15",
  Accept: "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
  "Accept-Language": "fr-FR,fr;q=0.9",
  Referer: "https://www.unibet.fr/",
};

const ENTETES_API = {
  "User-Agent":
    "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/605.1.15 (KHTML, like Gecko) Version/17.6 Safari/605.1.15",
  Accept: "application/json",
  "Accept-Language": "fr-FR,fr;q=0.9",
  Referer: "https://www.unibet.fr/",
};

export function secretIdentique(fourni: string, attendu: string): boolean {
  const a = new TextEncoder().encode(fourni);
  const b = new TextEncoder().encode(attendu);
  let diff = a.length ^ b.length;
  for (let i = 0; i < Math.max(a.length, b.length); i++) diff |= (a[i] ?? 0) ^ (b[i] ?? 0);
  return diff === 0 && attendu.length > 0;
}

export type EtatUnibet = { jeton: string | null; noeuds: Record<string, number> };

// Extrait X-LVS-HSToken et les nœuds de sports de <script id="serverApp-state"> (identique à unibet._etat).
export function extraireEtat(html: string): EtatUnibet {
  const m = SCRIPT_ETAT.exec(html || "");
  if (!m) return { jeton: null, noeuds: {} };
  let doc: unknown;
  try {
    doc = JSON.parse(m[1]);
  } catch {
    return { jeton: null, noeuds: {} };
  }
  if (!doc || typeof doc !== "object") return { jeton: null, noeuds: {} };
  const racine = doc as Record<string, unknown>;
  const hs = racine.HsToken && typeof racine.HsToken === "object"
    ? (racine.HsToken as Record<string, unknown>)
    : null;
  const brut = hs?.hsToken;
  const jeton = typeof brut === "string" && brut.length > 0 ? brut : null;
  const noeuds: Record<string, number> = {};
  const ept = racine.Ept && typeof racine.Ept === "object"
    ? (racine.Ept as Record<string, unknown>)
    : null;
  const items = Array.isArray(ept?.ept) ? ept.ept : [];
  for (const item of items) {
    if (!item || typeof item !== "object") continue;
    const obj = item as Record<string, unknown>;
    const code = obj.code;
    const id = obj.id;
    if (typeof code === "string" && SPORTS_CODES.has(code) && typeof id === "number" && Number.isInteger(id)) {
      noeuds[code] = id;
    }
  }
  return { jeton, noeuds };
}

export type DemandeApi = { url: URL; jeton: string };

// Valide un appel /lvs-api : chemin relatif alphanumérique uniquement, hôte www.unibet.fr garanti.
export function demandeApiDepuis(brut: Record<string, unknown>): DemandeApi | null {
  const chemin = typeof brut.chemin === "string" ? brut.chemin.replace(/^\/+/, "") : "";
  const jeton = typeof brut.jeton === "string" ? brut.jeton.trim() : "";
  if (!chemin || !CHEMIN_OK.test(chemin) || chemin.includes("..") || !jeton || jeton.length > 2048) {
    return null;
  }
  let url: URL;
  try {
    url = new URL(chemin, BASE_API);
  } catch {
    return null;
  }
  if (url.protocol !== "https:" || url.hostname !== "www.unibet.fr" || !url.pathname.startsWith("/lvs-api/")) {
    return null;
  }
  if (brut.params && typeof brut.params === "object") {
    for (const [k, v] of Object.entries(brut.params as Record<string, unknown>)) {
      if (["string", "number", "boolean"].includes(typeof v)) url.searchParams.set(k, String(v));
    }
  }
  return { url, jeton };
}

export async function obtenirJeton(fetchImpl: typeof fetch = fetch): Promise<Response> {
  let dernierStatus = 0;
  let dernierePage: string = PAGES_JETON[0];
  let derniereErreur: string | null = null;
  for (const page of PAGES_JETON) {
    dernierePage = page;
    try {
      const r = await fetchImpl(page, {
        method: "GET",
        headers: ENTETES_HTML,
        redirect: "follow",
        signal: AbortSignal.timeout(12_000),
      });
      dernierStatus = r.status;
      if (r.status !== 200) {
        derniereErreur = `HTTP ${r.status}`;
        continue;
      }
      const html = await r.text();
      const { jeton, noeuds } = extraireEtat(html);
      if (jeton) {
        return Response.json({ status: 200, jeton, noeuds, page });
      }
      derniereErreur = "jeton absent";
    } catch (e) {
      dernierStatus = 0;
      derniereErreur = String(e).slice(0, 160);
    }
  }
  return Response.json({
    status: dernierStatus,
    jeton: null,
    noeuds: {},
    page: dernierePage,
    ...(derniereErreur ? { erreur: derniereErreur } : {}),
  });
}

export async function relayerApi(dem: DemandeApi, fetchImpl: typeof fetch = fetch): Promise<Response> {
  try {
    const r = await fetchImpl(dem.url.toString(), {
      method: "GET",
      headers: { ...ENTETES_API, "X-LVS-HSToken": dem.jeton },
      redirect: "follow",
      signal: AbortSignal.timeout(15_000),
    });
    const corps = await r.text();
    const nouveau = r.headers.get("X-Lvs-Hstoken") ?? r.headers.get("X-LVS-HSToken") ?? null;
    return Response.json({ status: r.status, corps, ...(nouveau ? { jeton: nouveau } : {}) });
  } catch (e) {
    return Response.json({ status: 0, corps: "", erreur: String(e).slice(0, 160) });
  }
}

export async function handler(req: Request, fetchImpl: typeof fetch = fetch): Promise<Response> {
  if (req.method !== "POST") return new Response("methode", { status: 405 });
  const attendu = Deno.env.get("UNIBET_RELAIS_SECRET") ?? "";
  if (!secretIdentique(req.headers.get("x-secret") ?? "", attendu)) {
    return new Response("non autorise", { status: 401 });
  }
  let brut: unknown;
  try {
    brut = await req.json();
  } catch {
    return new Response("corps", { status: 400 });
  }
  if (!brut || typeof brut !== "object") return new Response("corps", { status: 400 });
  const d = brut as Record<string, unknown>;
  const action = typeof d.action === "string" ? d.action.toLowerCase() : "jeton";
  if (action === "jeton") return obtenirJeton(fetchImpl);
  if (action === "api") {
    const dem = demandeApiDepuis(d);
    if (!dem) return new Response("demande refusee", { status: 400 });
    return relayerApi(dem, fetchImpl);
  }
  return new Response("action refusee", { status: 400 });
}

if (import.meta.main) Deno.serve((req) => handler(req));
