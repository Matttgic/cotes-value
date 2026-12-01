import { assertEquals } from "jsr:@std/assert@1";
import { demandeDepuis, handler, secretIdentique } from "../betfair-relais/index.ts";

const SECRET = "s3cr3t-relais";

function requete(corps: unknown, secret = SECRET, methode = "POST"): Request {
  return new Request("https://x.supabase.co/functions/v1/betfair-relais", {
    method: methode,
    headers: { "x-secret": secret, "Content-Type": "application/json" },
    body: methode === "POST" ? JSON.stringify(corps) : undefined,
  });
}

Deno.test("secret : identique seulement si non vide et égal", () => {
  assertEquals(secretIdentique("a", "a"), true);
  assertEquals(secretIdentique("a", "b"), false);
  assertEquals(secretIdentique("", ""), false);
});

Deno.test("demande : hôtes Betfair seulement, https, paramètres ajoutés", () => {
  const d = demandeDepuis({ methode: "get", url: "https://ero.betfair.com/www/x", params: { _ak: "k", n: 2 } });
  assertEquals(d?.methode, "GET");
  assertEquals(d?.url.toString(), "https://ero.betfair.com/www/x?_ak=k&n=2");
  assertEquals(demandeDepuis({ methode: "GET", url: "https://example.com/" }), null);
  assertEquals(demandeDepuis({ methode: "GET", url: "http://ero.betfair.com/" }), null);
  assertEquals(demandeDepuis({ methode: "GET", url: "https://ero.betfair.com:8443/" }), null);
  assertEquals(demandeDepuis({ methode: "DELETE", url: "https://ero.betfair.com/" }), null);
  assertEquals(demandeDepuis({ methode: "GET", url: "https://evil.com@ero.betfair.com/" }), null);
  assertEquals(demandeDepuis("x"), null);
});

Deno.test("handler : secret exigé, statut et corps de Betfair renvoyés", async () => {
  Deno.env.set("BETFAIR_RELAIS_SECRET", SECRET);
  const appels: { url: string; init?: RequestInit }[] = [];
  const faux = ((url: string, init?: RequestInit) => {
    appels.push({ url, init });
    return Promise.resolve(new Response('{"ok":1}', { status: 403 }));
  }) as unknown as typeof fetch;
  assertEquals((await handler(requete({}, "faux"), faux)).status, 401);
  assertEquals((await handler(requete({}, SECRET, "GET"), faux)).status, 405);
  assertEquals((await handler(requete({ methode: "GET", url: "https://example.com/" }), faux)).status, 400);
  const r = await handler(requete({ methode: "POST", url: "https://scan-inbf.betfair.com/s", corps: { a: 1 } }), faux);
  assertEquals(r.status, 200);
  assertEquals(await r.json(), { status: 403, corps: '{"ok":1}' });
  assertEquals(appels.length, 1);
  assertEquals(appels[0].init?.method, "POST");
  assertEquals(appels[0].init?.body, '{"a":1}');
});
