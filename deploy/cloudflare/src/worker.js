import { AUSFALLSEITE_HTML } from "./ausfallseite.js";

// Statuscodes, bei denen die Website als „nicht erreichbar“ gilt (Cloudflare-eigene 52x inklusive 530).
const AUSFALL_STATUS = new Set([502, 503, 504, 520, 521, 522, 523, 524, 525, 526, 527, 530]);
const STANDARD_TIMEOUT_MS = 10000;

export function istAusfall(status) {
  return AUSFALL_STATUS.has(status);
}

function wirdHtmlErwartet(request) {
  const methode = request.method;
  if (methode !== "GET" && methode !== "HEAD") return false;
  const accept = request.headers.get("accept") || "";
  return accept.includes("text/html");
}

function ausfallAntwort(request) {
  const kopf = {
    "cache-control": "no-store",
    "retry-after": "60",
    "x-tls-ausfallseite": "1",
  };
  if (wirdHtmlErwartet(request)) {
    return new Response(request.method === "HEAD" ? null : AUSFALLSEITE_HTML, {
      status: 503,
      headers: { ...kopf, "content-type": "text/html; charset=utf-8" },
    });
  }
  return new Response("Wir sind gleich zurück.", {
    status: 503,
    headers: { ...kopf, "content-type": "text/plain; charset=utf-8" },
  });
}

function apiFehler() {
  return new Response(JSON.stringify({ detail: "Der Server ist gerade nicht erreichbar." }), {
    status: 503,
    headers: {
      "content-type": "application/json",
      "cache-control": "no-store",
      "retry-after": "60",
    },
  });
}

function istApi(url) {
  return url.pathname === "/api" || url.pathname.startsWith("/api/");
}

export default {
  async fetch(request, env) {
    const url = new URL(request.url);
    const api = istApi(url);
    const timeout = Number(env?.ORIGIN_TIMEOUT_MS) || STANDARD_TIMEOUT_MS;

    // API-Aufrufe: unverändert durchreichen, nie eine HTML-Seite. Nur wenn gar nichts kommt, JSON-Fehler.
    if (api) {
      try {
        return await fetch(request);
      } catch {
        return apiFehler();
      }
    }

    // Nur lesende Seitenaufrufe bekommen die Ausfallseite; Schreibzugriffe laufen unverändert.
    if (request.method !== "GET" && request.method !== "HEAD") {
      return fetch(request);
    }

    let antwort;
    try {
      antwort = await fetch(request, { signal: AbortSignal.timeout(timeout) });
    } catch {
      return ausfallAntwort(request);
    }
    if (istAusfall(antwort.status)) return ausfallAntwort(request);
    return antwort;
  },
};
