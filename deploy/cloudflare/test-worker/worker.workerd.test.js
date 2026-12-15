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

  // Die Website nutzt keinen Websocket, sondern einen Änderungsstrom per SSE (/api/changes/stream); der Upgrade-Pfad
  // bleibt trotzdem gesichert – auf /api und außerhalb davon (der Pfad läuft sonst durch fetchBisKopf).
  for (const pfad of ["/api/ws", "/live/ws"]) {
    it(`reicht einen echten Websocket-Upgrade auf ${pfad} als 101 mit Socket durch`, async () => {
      let gesehen;
      origin((req) => {
        gesehen = req;
        const { 0: client, 1: server } = new WebSocketPair();
        server.accept();
        server.addEventListener("message", (e) => server.send(`echo:${e.data}`));
        return new Response(null, { status: 101, webSocket: client });
      });
      const r = await SELF.fetch(`https://lionsquad.at${pfad}`, { headers: { upgrade: "websocket" } });
      expect(gesehen.headers.get("upgrade")).toBe("websocket");
      expect(r.status).toBe(101);
      expect(r.webSocket).toBeTruthy();
      const ws = r.webSocket;
      ws.accept();
      const antwort = new Promise((ok) => ws.addEventListener("message", (e) => ok(e.data)));
      ws.send("hallo");
      expect(await antwort).toBe("echo:hallo");
      ws.close();
    });
  }

  it("zeigt bei einem Upgrade nie die Ausfallseite und läuft nicht ins Zeitlimit", async () => {
    origin(async () => {
      await new Promise((ok) => setTimeout(ok, 100));
      const { 0: client, 1: server } = new WebSocketPair();
      server.accept();
      return new Response(null, { status: 101, webSocket: client });
    });
    const r = await SELF.fetch("https://lionsquad.at/live/ws", { headers: { upgrade: "websocket", accept: "text/html" } });
    expect(r.status).toBe(101);
    expect(r.headers.get("x-tls-ausfallseite")).toBeNull();
    r.webSocket.accept();
    r.webSocket.close();
  });

  it("streamt SSE (/api/changes/stream) über die Kopfzeit hinaus", async () => {
    origin(() => {
      const { readable, writable } = new TransformStream();
      const w = writable.getWriter();
      const enc = new TextEncoder();
      w.write(enc.encode("data: eins\n\n"));
      setTimeout(() => { w.write(enc.encode("data: zwei\n\n")); w.close(); }, 50);
      return new Response(readable, { status: 200, headers: { "content-type": "text/event-stream" } });
    });
    const r = await SELF.fetch("https://lionsquad.at/api/changes/stream", { headers: { accept: "text/event-stream" } });
    expect(r.status).toBe(200);
    expect(await r.text()).toBe("data: eins\n\ndata: zwei\n\n");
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
