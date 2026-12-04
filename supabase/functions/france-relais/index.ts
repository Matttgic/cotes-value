// Relais bookmakers français (Paris, eu-west-3) : depuis le serveur américain (Contabo, US Central), Genybet et
// Betsson (bookmakers agréés ANJ) refusent les requêtes hors France (HTTP 403). Le serveur appelle cette fonction avec
// l'en-tête x-region: eu-west-3 ; elle relaie la requête depuis Paris et renvoie { status, corps, url_finale, serveur }.
//
// Sécurité : verify_jwt est désactivé (supabase/config.toml), seul l'en-tête x-secret (FRANCE_RELAIS_SECRET)
// autorise l'appel ; seuls les hôtes Genybet et Betsson listés dans HOTES sont joignables (aucun relais ouvert).
// Fichier autonome, sans import : il se colle tel quel dans l'éditeur de fonctions du tableau de bord Supabase.
export const HOTES = new Set([
  "sport.genybet.fr",
  "www.betsson.fr",
  "velsv-bson-ssb-pr.betsson.fr",
]);
export const METHODES = new Set(["GET", "POST"]);
const CORPS_MAX = 20_000;
const USER_AGENT =
  "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/605.1.15 (KHTML, like Gecko) Version/17.6 Safari/605.1.15";

export function secretIdentique(fourni: string, attendu: string): boolean {
  const a = new TextEncoder().encode(fourni);
  const b = new TextEncoder().encode(attendu);
  let diff = a.length ^ b.length;
  for (let i = 0; i < Math.max(a.length, b.length); i++) diff |= (a[i] ?? 0) ^ (b[i] ?? 0);
  return diff === 0 && attendu.length > 0;
}

export type Demande = { methode: string; url: URL; corps: unknown; json: boolean };

// Valide le corps reçu : méthode GET ou POST, URL https vers un hôte français autorisé, paramètres ajoutés à l'URL.
export function demandeDepuis(brut: unknown): Demande | null {
  if (!brut || typeof brut !== "object") return null;
  const d = brut as Record<string, unknown>;
  const methode = typeof d.methode === "string" ? d.methode.toUpperCase() : "GET";
  if (!METHODES.has(methode) || typeof d.url !== "string") return null;
  let url: URL;
  try {
    url = new URL(d.url);
  } catch {
    return null;
  }
  if (url.protocol !== "https:" || !HOTES.has(url.hostname) || url.username || url.password || url.port) {
    return null;
  }
  if (d.params && typeof d.params === "object") {
    for (const [k, v] of Object.entries(d.params as Record<string, unknown>)) {
      if (["string", "number", "boolean"].includes(typeof v)) url.searchParams.set(k, String(v));
    }
  }
  const corps = methode === "POST" ? (d.corps ?? null) : null;
  if (corps != null && JSON.stringify(corps).length > CORPS_MAX) return null;
  const json = d.accept === "json" || url.hostname === "velsv-bson-ssb-pr.betsson.fr" || methode === "POST";
  return { methode, url, corps, json };
}

function entetesPour(dem: Demande): Record<string, string> {
  const origine = dem.url.hostname.endsWith(".betsson.fr")
    ? "https://www.betsson.fr"
    : `https://${dem.url.hostname}`;
  return {
    "User-Agent": USER_AGENT,
    Accept: dem.json
      ? "application/json, text/plain, */*"
      : "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
    "Accept-Language": "fr-FR,fr;q=0.9",
    Referer: `${origine}/`,
    ...(dem.methode === "POST" ? { Origin: origine } : {}),
    ...(dem.corps != null ? { "Content-Type": "application/json" } : {}),
  };
}

export async function relayer(dem: Demande, fetchImpl: typeof fetch = fetch): Promise<Response> {
  try {
    const r = await fetchImpl(dem.url.toString(), {
      method: dem.methode,
      headers: entetesPour(dem),
      body: dem.corps != null ? JSON.stringify(dem.corps) : undefined,
      redirect: "follow",
      signal: AbortSignal.timeout(20_000),
    });
    const corps = await r.text();
    return Response.json({
      status: r.status,
      corps,
      url_finale: r.url || dem.url.toString(),
      serveur: r.headers.get("server") ?? "",
    });
  } catch (e) {
    return Response.json({
      status: 0,
      corps: "",
      url_finale: dem.url.toString(),
      serveur: "",
      erreur: String(e).slice(0, 160),
    });
  }
}

export async function handler(req: Request, fetchImpl: typeof fetch = fetch): Promise<Response> {
  if (req.method !== "POST") return new Response("methode", { status: 405 });
  const attendu = Deno.env.get("FRANCE_RELAIS_SECRET") ?? "";
  if (!secretIdentique(req.headers.get("x-secret") ?? "", attendu)) {
    return new Response("non autorise", { status: 401 });
  }
  let brut: unknown;
  try {
    brut = await req.json();
  } catch {
    return new Response("corps", { status: 400 });
  }
  const dem = demandeDepuis(brut);
  if (!dem) return new Response("demande refusee", { status: 400 });
  return relayer(dem, fetchImpl);
}

if (import.meta.main) Deno.serve((req) => handler(req));
