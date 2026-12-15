import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import worker, { istAusfall } from "../src/worker.js";

const HTML = { accept: "text/html,application/xhtml+xml" };
const env = { ORIGIN_TIMEOUT_MS: "50" };

function anfrage(pfad, init = {}) {
  return new Request(`https://lionsquad.at${pfad}`, init);
}

describe("Ausfallseite", () => {
  let fetchMock;
  beforeEach(() => {
    fetchMock = vi.fn();
    vi.stubGlobal("fetch", fetchMock);
  });
  afterEach(() => vi.unstubAllGlobals());

  it("reicht normale Antworten unverändert durch", async () => {
    fetchMock.mockResolvedValue(new Response("ok", { status: 200 }));
    const r = await worker.fetch(anfrage("/", { headers: HTML }), env);
    expect(r.status).toBe(200);
    expect(await r.text()).toBe("ok");
  });

  it("reicht 404 und 500 der Website durch", async () => {
    for (const status of [404, 500]) {
      fetchMock.mockResolvedValue(new Response("x", { status }));
      const r = await worker.fetch(anfrage("/news", { headers: HTML }), env);
      expect(r.status).toBe(status);
    }
  });

  it.each([502, 503, 504, 520, 522, 524, 527, 530])("zeigt bei Status %i die Ausfallseite", async (status) => {
    fetchMock.mockResolvedValue(new Response("kaputt", { status }));
    const r = await worker.fetch(anfrage("/", { headers: HTML }), env);
    expect(r.status).toBe(503);
    expect(r.headers.get("content-type")).toContain("text/html");
    expect(r.headers.get("cache-control")).toBe("no-store");
    expect(await r.text()).toContain("Wir sind gleich zurück");
  });

  it("zeigt die Ausfallseite, wenn der Origin einen Fehler wirft", async () => {
    fetchMock.mockRejectedValue(new TypeError("Netz weg"));
    const r = await worker.fetch(anfrage("/", { headers: HTML }), env);
    expect(r.status).toBe(503);
    expect(r.headers.get("x-tls-ausfallseite")).toBe("1");
  });

  it("gibt dem Origin ein Zeitlimit mit", async () => {
    fetchMock.mockImplementation((req, init) => {
      expect(init.signal).toBeInstanceOf(AbortSignal);
      return new Promise((_, reject) => init.signal.addEventListener("abort", () => reject(init.signal.reason)));
    });
    const r = await worker.fetch(anfrage("/", { headers: HTML }), env);
    expect(r.status).toBe(503);
    expect(await r.text()).toContain("Wir sind gleich zurück");
  });

  it("liefert Nicht-HTML-Aufrufen (Bilder, Skripte) nur Text statt HTML", async () => {
    fetchMock.mockResolvedValue(new Response("x", { status: 502 }));
    const r = await worker.fetch(anfrage("/assets/app.js", { headers: { accept: "*/*" } }), env);
    expect(r.status).toBe(503);
    expect(r.headers.get("content-type")).toContain("text/plain");
    expect(await r.text()).not.toContain("<html");
  });

  it("HEAD bekommt die Ausfallseite ohne Inhalt", async () => {
    fetchMock.mockResolvedValue(new Response("x", { status: 503 }));
    const r = await worker.fetch(anfrage("/", { method: "HEAD", headers: HTML }), env);
    expect(r.status).toBe(503);
    expect(await r.text()).toBe("");
  });

  it("lässt /api/* unverändert – auch bei 502 und 503, nie HTML", async () => {
    for (const status of [502, 503, 504]) {
      const json = new Response('{"detail":"Wartung"}', { status, headers: { "content-type": "application/json" } });
      fetchMock.mockResolvedValue(json);
      const r = await worker.fetch(anfrage("/api/news", { headers: HTML }), env);
      expect(r.status).toBe(status);
      expect(await r.text()).toBe('{"detail":"Wartung"}');
    }
  });

  it("gibt bei /api/* ohne Antwort einen JSON-Fehler", async () => {
    fetchMock.mockRejectedValue(new TypeError("Netz weg"));
    const r = await worker.fetch(anfrage("/api/health/live", { headers: HTML }), env);
    expect(r.status).toBe(503);
    expect(r.headers.get("content-type")).toBe("application/json");
    expect((await r.json()).detail).toContain("nicht erreichbar");
  });

  it("gibt bei /api/* und 521 mit HTML-Body (Cloudflare-Fehlerseite) einen JSON-Fehler", async () => {
    fetchMock.mockResolvedValue(
      new Response("<html>Web server is down</html>", { status: 521, headers: { "content-type": "text/html" } }),
    );
    const r = await worker.fetch(anfrage("/api/news", { headers: HTML }), env);
    expect(r.status).toBe(503);
    expect(r.headers.get("content-type")).toBe("application/json");
    expect(await r.text()).not.toContain("<html");
  });

  it("bricht eine lange Antwort nach dem Eintreffen der Köpfe nicht mehr ab", async () => {
    let signal;
    fetchMock.mockImplementation((req, init) => {
      signal = init.signal;
      const strom = new ReadableStream({
        start(c) {
          c.enqueue(new TextEncoder().encode("Anfang "));
          setTimeout(() => {
            c.enqueue(new TextEncoder().encode("Ende"));
            c.close();
          }, 150);
        },
      });
      return Promise.resolve(new Response(strom, { status: 200 }));
    });
    const r = await worker.fetch(anfrage("/video.mp4", { headers: { accept: "*/*" } }), env);
    expect(r.status).toBe(200);
    expect(await r.text()).toBe("Anfang Ende"); // Limit im Test: 50 ms, Strom dauert 150 ms
    expect(signal.aborted).toBe(false);
  });

  it("macht aus /apiary keine API-Ausnahme", async () => {
    fetchMock.mockResolvedValue(new Response("x", { status: 502 }));
    const r = await worker.fetch(anfrage("/apiary", { headers: HTML }), env);
    expect(r.headers.get("content-type")).toContain("text/html");
  });

  it("reicht Schreibzugriffe außerhalb der API unverändert durch", async () => {
    fetchMock.mockResolvedValue(new Response("x", { status: 502 }));
    const r = await worker.fetch(anfrage("/formular", { method: "POST", headers: HTML, body: "a=1" }), env);
    expect(r.status).toBe(502);
  });

  it("kennt die Ausfall-Statuscodes", () => {
    expect(istAusfall(500)).toBe(false);
    expect(istAusfall(429)).toBe(false);
    expect(istAusfall(521)).toBe(true);
  });

  it("reicht Websocket-Upgrades ohne Zeitlimit und ohne Ausfallseite durch", async () => {
    fetchMock.mockImplementation(() => new Promise((ok) => setTimeout(() => ok(new Response("ws", { status: 200 })), 120)));
    const r = await worker.fetch(anfrage("/live/ws", { headers: { ...HTML, upgrade: "websocket" } }), env);
    expect(r.status).toBe(200);
    expect(r.headers.get("x-tls-ausfallseite")).toBeNull();
  });
});
