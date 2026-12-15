import { SELF } from "cloudflare:test";
import { afterEach, describe, expect, it, vi } from "vitest";

// Läuft im echten Worker (workerd): Request/Response/Headers wie bei Cloudflare, der Origin wird nachgestellt.
function origin(antwort) {
  const spion = vi.spyOn(globalThis, "fetch").mockImplementation(async (req) => antwort(req));
  return spion;
}

describe("Worker in workerd", () => {
  afterEach(() => vi.restoreAllMocks());

  it("reicht Köpfe und mehrere Set-Cookie unverändert durch", async () => {
    origin(() => {
      const h = new Headers({ "content-type": "text/html", "x-eigen": "ja" });
      h.append("set-cookie", "a=1; Path=/; HttpOnly");
      h.append("set-cookie", "b=2; Path=/; Secure");
      return new Response("hallo", { status: 200, headers: h });
    });
    const r = await SELF.fetch("https://lionsquad.at/", { headers: { accept: "text/html" } });
    expect(r.status).toBe(200);
    expect(r.headers.get("x-eigen")).toBe("ja");
    expect(r.headers.getSetCookie()).toEqual(["a=1; Path=/; HttpOnly", "b=2; Path=/; Secure"]);
    expect(await r.text()).toBe("hallo");
  });

  it("gibt Anfrageköpfe und Cookies an den Origin weiter", async () => {
    let gesehen;
    origin((req) => {
      gesehen = req;
      return new Response("ok");
    });
    await SELF.fetch("https://lionsquad.at/api/me", { headers: { cookie: "s=abc", authorization: "Bearer x" } });
    expect(gesehen.headers.get("cookie")).toBe("s=abc");
    expect(gesehen.headers.get("authorization")).toBe("Bearer x");
  });

  it("reicht Upgrade: websocket unverändert durch (101 samt Socket)", async () => {
    let gesehen;
    origin((req) => {
      gesehen = req;
      return new Response("ws", { status: 200 });
    });
    await SELF.fetch("https://lionsquad.at/api/ws", { headers: { upgrade: "websocket" } });
    expect(gesehen.headers.get("upgrade")).toBe("websocket");
  });

  it("zeigt die Ausfallseite bei 521 und bleibt bei /api/* JSON", async () => {
    origin(() => new Response("<html>down</html>", { status: 521, headers: { "content-type": "text/html" } }));
    const seite = await SELF.fetch("https://lionsquad.at/", { headers: { accept: "text/html" } });
    expect(seite.status).toBe(503);
    expect(await seite.text()).toContain("Wir sind gleich zurück");
    const api = await SELF.fetch("https://lionsquad.at/api/news", { headers: { accept: "text/html" } });
    expect(api.status).toBe(503);
    expect(api.headers.get("content-type")).toContain("application/json");
  });
});
