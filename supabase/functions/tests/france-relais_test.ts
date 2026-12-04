import { assertEquals } from "jsr:@std/assert@1";
import { demandeDepuis, handler, HOTES, secretIdentique } from "../france-relais/index.ts";

const SECRET = "s3cr3t-france-relais";

function requete(corps: unknown, secret = SECRET, methode = "POST"): Request {
  return new Request("https://x.supabase.co/functions/v1/france-relais", {
    method: methode,
    headers: { "x-secret": secret, "Content-Type": "application/json" },
    body: methode === "POST" ? JSON.stringify(corps) : undefined,
  });
}

Deno.test("secret : identique seulement si non vide et égal", () => {
  assertEquals(secretIdentique("abc", "abc"), true);
  assertEquals(secretIdentique("abc", "abd"), false);
  assertEquals(secretIdentique("", ""), false);
});

Deno.test("demandeDepuis : limite strictement aux hôtes Genybet et Betsson", () => {
  assertEquals(HOTES.has("sport.genybet.fr"), true);
  assertEquals(HOTES.has("www.betsson.fr"), true);
  assertEquals(HOTES.has("velsv-bson-ssb-pr.betsson.fr"), true);

  const d1 = demandeDepuis({ url: "https://sport.genybet.fr/football", params: { page: 1 } });
  assertEquals(d1?.methode, "GET");
  assertEquals(d1?.url.toString(), "https://sport.genybet.fr/football?page=1");
  assertEquals(d1?.json, false);

  const d2 = demandeDepuis({
    methode: "POST",
    url: "https://velsv-bson-ssb-pr.betsson.fr/services/content/get",
    corps: { clientContext: { language: "FR" } },
  });
  assertEquals(d2?.methode, "POST");
  assertEquals(d2?.json, true);

  assertEquals(demandeDepuis({ url: "https://example.com/" }), null);
  assertEquals(demandeDepuis({ url: "http://sport.genybet.fr/football" }), null);
  assertEquals(demandeDepuis({ methode: "DELETE", url: "https://sport.genybet.fr/" }), null);
  assertEquals(demandeDepuis({ url: "https://user:pass@sport.genybet.fr/" }), null);
  assertEquals(demandeDepuis({ url: "https://sport.genybet.fr:8443/" }), null);
});

Deno.test("handler : exige le secret et relaie GET Genybet puis POST Betsson", async () => {
  Deno.env.set("FRANCE_RELAIS_SECRET", SECRET);
  const vus: Array<{ url: string; method?: string; origin?: string; accept?: string }> = [];
  const faux = ((url: string, init?: RequestInit) => {
    const h = (init?.headers ?? {}) as Record<string, string>;
    vus.push({ url, method: init?.method, origin: h.Origin, accept: h.Accept });
    if (url.includes("genybet")) {
      return Promise.resolve(
        new Response("<html>window.__NUXT__=(function(){return {}})()</html>", {
          status: 200,
          headers: { server: "nginx" },
        }),
      );
    }
    return Promise.resolve(
      new Response(JSON.stringify({ ok: true, recu: init?.body }), {
        status: 200,
        headers: { server: "cloudflare" },
      }),
    );
  }) as unknown as typeof fetch;

  assertEquals((await handler(requete({}, "faux"), faux)).status, 401);
  assertEquals((await handler(requete({}, SECRET, "GET"), faux)).status, 405);
  assertEquals((await handler(requete({ url: "https://example.com/" }), faux)).status, 400);

  const r1 = await handler(requete({ url: "https://sport.genybet.fr/football" }), faux);
  assertEquals(r1.status, 200);
  const j1 = await r1.json();
  assertEquals(j1.status, 200);
  assertEquals(j1.serveur, "nginx");
  assertEquals(j1.corps.includes("__NUXT__"), true);

  const r2 = await handler(
    requete({
      methode: "POST",
      url: "https://velsv-bson-ssb-pr.betsson.fr/services/content/get",
      corps: { a: 1 },
    }),
    faux,
  );
  assertEquals(r2.status, 200);
  const j2 = await r2.json();
  assertEquals(j2.status, 200);
  assertEquals(JSON.parse(j2.corps).ok, true);
  assertEquals(vus[1].origin, "https://www.betsson.fr");
  assertEquals(vus[1].accept?.includes("application/json"), true);
});
