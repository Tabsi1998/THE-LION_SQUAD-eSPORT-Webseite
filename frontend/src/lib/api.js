import axios from "axios";
import { emitApiInvalidation } from "./apiInvalidation";
import { noteFresh, noteRequestFailed } from "./network";
import { isWritePauseError, noteWritePause, retryAfterSeconds } from "./writePause";
import { holdUpdate } from "./autoUpdate";
import { formatMonth, formatWhen } from "@/lib/datetime";
import { asInstant } from "@/lib/vienna";
import { CHANNEL_HEADER } from "./newsChannels";

const configuredBackendUrl = (import.meta.env.VITE_BACKEND_URL || "").trim().replace(/\/+$/, "");
const configuredUploadBackendUrl = (import.meta.env.VITE_UPLOAD_BACKEND_URL || "").trim().replace(/\/+$/, "");

export const API_BASE =
  configuredBackendUrl || (typeof window !== "undefined" ? window.location.origin : "");
export const API = `${API_BASE}/api`;
export const UPLOAD_API_BASE = configuredUploadBackendUrl || API_BASE;
export const UPLOAD_API = `${UPLOAD_API_BASE}/api`;

function normalizeUploadPath(pathname) {
  const normalized = String(pathname || "").replace(/^\/+/, "");
  if (normalized.startsWith("api/static/uploads/")) return `/${normalized}`;
  if (normalized.startsWith("static/uploads/")) return `/api/${normalized}`;
  if (normalized.startsWith("uploads/")) return `/api/static/${normalized}`;
  return null;
}

export function resolveMediaUrl(url) {
  if (!url) return "";
  const value = String(url).trim();
  if (/^(data:|blob:)/i.test(value)) return value;
  if (/^https?:/i.test(value)) {
    try {
      const parsed = new URL(value);
      const uploadPath = normalizeUploadPath(parsed.pathname);
      const apiHost = API_BASE ? new URL(API_BASE).host : "";
      const legacyLocalHost = ["localhost", "127.0.0.1"].includes(parsed.hostname);
      if (uploadPath && (parsed.host === apiHost || legacyLocalHost)) return `${API_BASE}${uploadPath}`;
    } catch {
      // Keine gültige Adresse: sie bleibt, wie sie ist - umschreiben lässt sich nur, was sich lesen lässt (#937).
    }
    return value;
  }
  const uploadPath = normalizeUploadPath(value);
  if (uploadPath) return `${API_BASE}${uploadPath}`;
  const normalized = value.replace(/^\/+/, "");
  return `${API_BASE}/${normalized}`;
}

function getCookie(name) {
  if (typeof document === "undefined") return "";
  const prefix = `${name}=`;
  return document.cookie
    .split(";")
    .map((part) => part.trim())
    .find((part) => part.startsWith(prefix))
    ?.slice(prefix.length);
}

function decodeCookieValue(value) {
  if (!value) return "";
  try {
    return decodeURIComponent(value);
  } catch {
    return value;
  }
}

function ensureHeaders(config) {
  if (!config.headers) config.headers = {};
  return config.headers;
}

function setHeader(headers, name, value) {
  if (!headers || !value) return;
  if (typeof headers.set === "function") headers.set(name, value);
  else headers[name] = value;
}

function deleteHeader(headers, name) {
  if (!headers) return;
  if (typeof headers.delete === "function") headers.delete(name);
  else delete headers[name];
}

function applyCsrfHeader(config) {
  const csrf = decodeCookieValue(getCookie("csrf_token"));
  if (csrf) setHeader(ensureHeaders(config), "X-CSRF-Token", csrf);
}

export const api = axios.create({
  baseURL: API,
  withCredentials: true,
  headers: { "Content-Type": "application/json" },
});

/**
 * Ein Schreibaufruf, der das Schließen oder Neuladen des Tabs überlebt (#1048): fetch mit keepalive, mit Cookies und
 * CSRF-Header wie bei `api`. Liefert die Antwortdaten; ein Fehler trägt `response` ({ status, data }) wie bei axios.
 */
export async function keepaliveRequest(method, path, body, headers = {}) {
  const csrf = decodeCookieValue(getCookie("csrf_token"));
  const response = await fetch(`${API}${path}`, {
    method,
    keepalive: true,
    credentials: "include",
    headers: { "Content-Type": "application/json", ...(csrf ? { "X-CSRF-Token": csrf } : {}), ...headers },
    body: JSON.stringify(body ?? {}),
  });
  let data = null;
  try {
    data = await response.json();
  } catch {
    data = null;
  }
  if (!response.ok) {
    const error = new Error(`Anfrage fehlgeschlagen (${response.status})`);
    error.response = { status: response.status, data, headers: { "retry-after": response.headers?.get?.("retry-after") ?? undefined } };
    if (isWritePauseError(error)) noteWritePause(retryAfterSeconds(error));
    throw error;
  }
  return data;
}

export const uploadApi = axios.create({
  baseURL: UPLOAD_API,
  withCredentials: true,
  headers: { "Content-Type": "application/json" },
});

const UNSAFE_METHODS = new Set(["POST", "PUT", "PATCH", "DELETE"]);

function attachRequestInterceptors(client) {
  client.interceptors.request.use((config) => {
    const method = (config.method || "get").toUpperCase();
    const headers = ensureHeaders(config);
    // Kanal (#1532): die Website meldet sich als „web“ - ohne Kopfzeile gilt ein Aufruf als App, die sie nicht sendet.
    setHeader(headers, CHANNEL_HEADER, "web");
    if (config.data instanceof FormData) {
      deleteHeader(headers, "Content-Type");
      deleteHeader(headers, "content-type");
    }
    if (method === "GET") {
      setHeader(headers, "Cache-Control", "no-cache");
      setHeader(headers, "Pragma", "no-cache");
    }
    if (UNSAFE_METHODS.has(method)) {
      applyCsrfHeader(config);
      // Speichern, Check-in, Bezahlen, Upload (#3024): solange die Anfrage läuft, lädt keine neue Website-Version.
      config._tlsReleaseUpdate?.();
      config._tlsReleaseUpdate = holdUpdate();
    }
    return config;
  });
}

let refreshPromise = null;

function attachResponseInterceptors(client) {
  client.interceptors.response.use(
    (response) => {
      response.config?._tlsReleaseUpdate?.();
      // Eine echte Antwort: das Netz ist da (#1152, Offline-Leiste).
      noteFresh();
      const method = (response.config?.method || "get").toUpperCase();
      if (UNSAFE_METHODS.has(method) && response.status < 400 && !response.config?.skipInvalidation) {
        emitApiInvalidation({
          source: "client",
          method,
          path: response.config?.url || "",
          status: response.status,
        });
      }
      return response;
    },
    async (error) => {
      error.config?._tlsReleaseUpdate?.();
      // Kein Netz: der Abruf kam ohne Antwort zurück (abgebrochene Abrufe zählen nicht) - die Leiste kommt nur, wenn auch
      // der Browser offline meldet. Ein einzelner geblockter Abruf (Werbeblocker, Firmen-Filter) ist kein „Offline“.
      if (!error.response && error.code !== "ERR_CANCELED" && !axios.isCancel(error)) noteRequestFailed();
      // Schreibpause fürs Backup (#1009): die Leiste „gleich wieder da“; den Text zeigt die Seite selbst.
      if (isWritePauseError(error)) noteWritePause(retryAfterSeconds(error));
      const original = error.config;
      const url = original?.url || "";
      const authRequest = url.includes("/auth/login") || url.includes("/auth/register") || url.includes("/auth/refresh") || url.includes("/auth/passkeys/");
      const detail = formatApiError(error.response?.data?.detail);
      const csrfError = error.response?.status === 403 && /csrf token missing or invalid/i.test(detail);
      if (error.response?.status === 401 && original && !original._retry && !authRequest) {
        original._retry = true;
        refreshPromise = refreshPromise || api.post("/auth/refresh", null, { skipInvalidation: true }).finally(() => { refreshPromise = null; });
        await refreshPromise;
        return client(original);
      }
      if (csrfError && original && !original._csrfRetry && !authRequest) {
        original._csrfRetry = true;
        refreshPromise = refreshPromise || api.post("/auth/refresh", null, { skipInvalidation: true }).finally(() => { refreshPromise = null; });
        await refreshPromise;
        applyCsrfHeader(original);
        return client(original);
      }
      return Promise.reject(error);
    }
  );
}

attachRequestInterceptors(api);
attachResponseInterceptors(api);
attachRequestInterceptors(uploadApi);
attachResponseInterceptors(uploadApi);

export function formatApiError(detail) {
  if (detail == null) return "Ein Fehler ist aufgetreten.";
  let message;
  if (typeof detail === "string") message = detail;
  else if (Array.isArray(detail))
    message = detail
      .map((e) => (e && typeof e.msg === "string" ? e.msg : JSON.stringify(e)))
      .filter(Boolean)
      .join(" | ");
  else if (detail && typeof detail.msg === "string") message = detail.msg;
  // Antworten mit Code und Text (etwa die Rückfragen vor dem Löschen, #2120): der Text statt „[object Object]“.
  else if (detail && typeof detail.message === "string") message = detail.message;
  else message = String(detail);
  if (/valid email/i.test(message)) return "Bitte gib eine gültige E-Mail-Adresse ein.";
  return message;
}

export function suggestSlug(value) {
  const base = String(value || "eintrag")
    .toLowerCase()
    .normalize("NFD").replace(/[\u0300-\u036f]/g, "")
    .replace(/ß/g, "ss")
    .replace(/[^a-z0-9]+/g, "-")
    .replace(/^-|-$/g, "")
    .slice(0, 70) || "eintrag";
  return `${base}-${new Date().getFullYear()}`;
}

// Kurze Text-Antwort statt JSON (z. B. 400 „Invalid host header“ der Host-Prüfung, Proxy-Meldungen): lieber diesen
// Text zeigen als „Request failed with status code 400“. HTML-Seiten und lange Texte bleiben draußen.
function plainTextReason(error) {
  const data = error?.response?.data;
  if (typeof data !== "string") return "";
  const text = data.trim();
  if (!text || text.length > 200 || text.startsWith("<")) return "";
  return text;
}

export function formatRequestError(error, fallback = "Ein Fehler ist aufgetreten.", context = {}) {
  const detail = error?.response?.data?.detail;
  const message = formatApiError(detail);
  if (/slug bereits vergeben/i.test(message)) {
    const suggestion = suggestSlug(context.slug || context.title || context.name);
    return `${message} Vorschlag: ${suggestion}`;
  }
  if (message && message !== "Ein Fehler ist aufgetreten.") return message;
  const plain = plainTextReason(error);
  if (plain) return `Der Server hat die Anfrage abgelehnt (${error.response.status}): ${plain}`;
  if (error?.message) return error.message;
  return fallback;
}

export function formatUploadError(error, fallback = "Upload fehlgeschlagen.", options = {}) {
  const { appLimitMb } = options;
  const status = error?.response?.status;
  const detail = error?.response?.data?.detail;
  const detailMessage = formatApiError(detail);

  // Die Meldung ist für die Person am Bildschirm (#2122): was los ist und was sie tun kann, keine Technik.
  if (status === 413) {
    return `Die Datei ist zu groß.${appLimitMb ? ` Erlaubt sind höchstens ${appLimitMb} MB.` : ""} Bitte eine kleinere Datei wählen.`;
  }
  if (status) {
    if (detailMessage && detailMessage !== "Ein Fehler ist aufgetreten.") return `Upload fehlgeschlagen: ${detailMessage}`;
    return `Upload fehlgeschlagen (${status}): ${plainTextReason(error) || fallback}`;
  }
  if (error?.code === "ERR_CANCELED") return "Upload abgebrochen.";
  if (error?.code === "ERR_NETWORK" || (error?.request && !error?.response)) {
    return "Upload fehlgeschlagen: Keine Antwort vom Server. Bitte die Verbindung prüfen und noch einmal versuchen – große Dateien brechen bei schwacher Verbindung leichter ab.";
  }
  if (error?.message) return error.message;
  return fallback;
}

export function formatMs(ms) {
  if (ms == null) return "-";
  const m = Math.floor(ms / 60000);
  const s = Math.floor((ms % 60000) / 1000);
  const mil = ms % 1000;
  return `${m}:${String(s).padStart(2, "0")}.${String(mil).padStart(3, "0")}`;
}

export function formatMemberSince(value, precision = "day") {
  if (!value) return "-";
  const date = asInstant(value);
  if (Number.isNaN(date.getTime())) return String(value);
  if (precision === "year") return String(date.getFullYear());
  if (precision === "month") {
    return formatMonth(date);
  }
  return formatWhen(date, { time: false });
}
