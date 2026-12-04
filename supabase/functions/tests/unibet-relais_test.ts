import { assertEquals } from "jsr:@std/assert@1";
import {
  demandeApiDepuis,
  extraireEtat,
  handler,
  PAGES_JETON,
  secretIdentique,
} from "../unibet-relais/index.ts";

const SECRET = "s3cr3t-unibet-relais";
const HTML_OK =
  '<html><script id="serverApp-state">' +
  JSON.stringify({
    HsToken: { hsToken: "JETON-PARIS-123" },
    Ept: { ept: [{ code: "FOOT", id: 240 }, { code: "FORM", id: 999 }, { code: "TENN", id: 300 }] },
  }) +
  "</script></html>";

function requete(corps: unknown, secret = SECRET, methode = "POST"): Request {
  return new Request("https://x.supabase.co/functions/v1/unibet-relais", {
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

Deno.test("extraireEtat : lit le jeton et filtre les sports connus", () => {
  assertEquals(extraireEtat(HTML_OK), {
    jeton: "JETON-PARIS-123",
    noeuds: { FOOT: 240, TENN: 300 },
  });
  assertEquals(extraireEtat("<html>sans script</html>"), { jeton: null, noeuds: {} });
  assertEquals(extraireEtat('<script id="serverApp-state">{invalide</script>'), { jeton: null, noeuds: {} });
});

Deno.test("demandeApiDepuis : limite strictement à www.unibet.fr/lvs-api/", () => {
  const d = demandeApiDepuis({
    chemin: "next/50/p240",
    params: { lineId: "1", originId: 3 },
    jeton: "J",
  });
  assertEquals(d?.url.toString(), "https://www.unibet.fr/lvs-api/next/50/p240?lineId=1&originId=3");
  assertEquals(d?.jeton, "J");
  assertEquals(demandeApiDepuis({ chemin: "../autre", jeton: "J" }), null);
  assertEquals(demandeApiDepuis({ chemin: "https://example.com/", jeton: "J" }), null);
  assertEquals(demandeApiDepuis({ chemin: "next/50/p240", jeton: "" }), null);
});

Deno.test("handler : secret exigé, repli football -> accueil, et relais /lvs-api", async () => {
  Deno.env.set("UNIBET_RELAIS_SECRET", SECRET);
  const vus: string[] = [];
  const faux = ((url: string, init?: RequestInit) => {
    vus.push(url);
    if (url === PAGES_JETON[0]) return Promise.resolve(new Response("refuse", { status: 403 }));
    if (url === PAGES_JETON[1]) return Promise.resolve(new Response(HTML_OK, { status: 200 }));
    const headers = init?.headers as Record<string, string> | undefined;
    return Promise.resolve(
      new Response(JSON.stringify({ items: {}, recu: headers?.["X-LVS-HSToken"] }), {
        status: 200,
        headers: { "X-Lvs-Hstoken": "JETON-RENOUVELE" },
      }),
    );
  }) as unknown as typeof fetch;

  assertEquals((await handler(requete({}, "faux"), faux)).status, 401);
  assertEquals((await handler(requete({}, SECRET, "GET"), faux)).status, 405);
  assertEquals((await handler(requete({ action: "inconnue" }), faux)).status, 400);

  const r1 = await handler(requete({ action: "jeton" }), faux);
  assertEquals(r1.status, 200);
  assertEquals(await r1.json(), {
    status: 200,
    jeton: "JETON-PARIS-123",
    noeuds: { FOOT: 240, TENN: 300 },
    page: PAGES_JETON[1],
  });
  assertEquals(vus, [PAGES_JETON[0], PAGES_JETON[1]]);

  const r2 = await handler(
    requete({ action: "api", chemin: "next/50/p240", params: { lineId: "1" }, jeton: "JETON-PARIS-123" }),
    faux,
  );
  assertEquals(r2.status, 200);
  const corps2 = await r2.json();
  assertEquals(corps2.status, 200);
  assertEquals(corps2.jeton, "JETON-RENOUVELE");
  assertEquals(JSON.parse(corps2.corps).recu, "JETON-PARIS-123");
});
