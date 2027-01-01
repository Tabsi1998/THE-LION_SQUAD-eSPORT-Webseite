import { formatWhen } from "@/lib/datetime";
import { asInstant } from "@/lib/vienna";
// Finanzübersicht (#321, #322) - reine Helfer ohne React: Beträge, Zahlungsstand, Filterquellen,
// der CSV-Export für den Kassier (ohne Formel-Injektion) und die Summenzeile je Veranstaltung.

export const SUMMARY_FIELDS = [
  ["booked_cents", "gebucht"], ["invoiced_cents", "fakturiert"], ["paid_cents", "bezahlt"],
  ["open_cents", "offen"], ["credited_cents", "gutgeschrieben"], ["waived_cents", "erlassen"], ["refunded_cents", "erstattet"],
];

// Das Angebot gibt es nicht mehr: ein Satz statt der internen Kennung (#2226). Der Server schickt ihn auch selbst.
export const SOURCE_GONE = "Angebot nicht mehr vorhanden";
export function sourceName(row) {
  return row?.source?.name || SOURCE_GONE;
}

// Wohin der Name des Angebots führt: Event- und Turnierseite, eine Shop-Rechnung zur Bestellung in der
// Bestellübersicht (#1723) - beide nur für Finanzen. Ohne Ziel `null`.
export function sourceLink(row) {
  const source = row?.source || {};
  if (source.kind === "shop") return row?.registration_id ? `/admin/shop/orders/${encodeURIComponent(row.registration_id)}` : null;
  if (source.kind === "tally") return row?.source_id ? `/admin/strichlisten/${encodeURIComponent(row.source_id)}` : null;
  if (!source.slug) return null;
  return source.kind === "tournament" ? `/tournaments/${source.slug}` : `/events/${source.slug}`;
}

// Die Person zu Auftrag oder Fall (#1377): ihr Name - fehlt er, gibt es das Konto nicht mehr. Nie die Kennung.
export const PERSON_GONE = "Gelöschtes Konto";
export function personName(row) {
  return row?.person || PERSON_GONE;
}

export function formatCents(cents, currency = "EUR") {
  const value = Number.isFinite(Number(cents)) ? Number(cents) : 0;
  const sign = value < 0 ? "-" : "";
  const abs = Math.abs(value);
  const euros = Math.floor(abs / 100);
  const rest = String(abs % 100).padStart(2, "0");
  return `${sign}${euros},${rest} ${currency === "EUR" ? "€" : currency}`;
}

// „20,50“ oder „20.5“ oder „20“ → 2050; Unsinn → null.
export function parseEuro(text) {
  const clean = String(text ?? "").trim().replace(/\s/g, "").replace(/€/g, "");
  if (!/^\d{1,7}([.,]\d{1,2})?$/.test(clean)) return null;
  const [euros, rest = ""] = clean.replace(",", ".").split(".");
  return Number(euros) * 100 + Number((rest + "00").slice(0, 2));
}

// Quellen (Events, Turniere) aus den geladenen Zeilen - jede einmal, nach Namen sortiert.
export function sourcesFrom(rows) {
  const seen = new Map();
  for (const row of rows || []) {
    const id = row?.source_id;
    if (!id || seen.has(id)) continue;
    seen.set(id, { id, kind: row.kind || row.source_kind || row.source?.kind || "event", name: sourceName(row) });
  }
  return [...seen.values()].sort((a, b) => a.name.localeCompare(b.name, "de"));
}

export function summaryLines(summary) {
  if (!summary) return [];
  // „erlassen“ (#2226) gibt es nur bei einem Abschluss mit Abzug - sonst bleibt die Zeile bei ihren sechs Zahlen.
  return SUMMARY_FIELDS.filter(([key]) => key !== "waived_cents" || summary[key] > 0)
    .map(([key, label]) => ({ key, label, value: formatCents(summary[key] || 0) }));
}

// Wo Belege hängen (#842): die drei Blicke - im Dateinamen des Exports, in der Tageszentrale in Worten.
export const ATTENTION_ORDER = ["overdue", "pdf_missing", "draft_old"];
const ATTENTION_FILE = { overdue: "überfällig", pdf_missing: "pdf-fehlt", draft_old: "entwurf-alt" };

// Der Export kommt vom Server (#2131): vollständig, ohne die Grenze der Liste. Hier nur der Dateiname - mit Blick und Zeitraum.
export function csvFilename(now = new Date(), attention = "", { from = "", to = "" } = {}) {
  const period = [from, to].filter(Boolean).join("-bis-");
  const stamp = period || now.toISOString().slice(0, 10);
  return ATTENTION_FILE[attention] ? `abrechnung-${ATTENTION_FILE[attention]}-${stamp}.csv` : `abrechnung-${stamp}.csv`;
}

// „250 von 1.234“: was die Liste zeigt und was es in dieser Auswahl gibt.
export function shownOf(shown, total) {
  return `${Number(shown || 0).toLocaleString("de-AT")} von ${Number(total ?? shown ?? 0).toLocaleString("de-AT")}`;
}

// „3 überfällig · 1 ohne PDF · 2 Entwürfe älter als 7 Tage“ - oder „alles in Ordnung“.
export function attentionLine(counts) {
  const parts = [];
  if (counts?.overdue) parts.push(`${counts.overdue} überfällig`);
  if (counts?.pdf_missing) parts.push(`${counts.pdf_missing} ohne PDF`);
  if (counts?.draft_old) parts.push(`${counts.draft_old} ${counts.draft_old === 1 ? "Entwurf" : "Entwürfe"} älter als 7 Tage`);
  return parts.length ? parts.join(" · ") : "alles in Ordnung";
}

// Der dringendste Blick mit Treffern - Ziel des Links aus der Tageszentrale.
export function firstAttention(counts) {
  return ATTENTION_ORDER.find((key) => Number(counts?.[key] || 0) > 0) || "";
}

// „Stand von Dolibarr: 23.09., 11:40“ - oder der Fehler, wenn der letzte Abgleich nicht lesen konnte.
export function syncLine(row) {
  // Ein Entwurf verschwindet in diesem Fall (#2226); ein freigegebener Beleg wird zum Prüffall.
  if (row?.sync_error === "not_found") return { tone: "text-warn", text: "In Dolibarr nicht mehr gefunden – siehe Prüffall" };
  if (row?.sync_error) return { tone: "text-warn", text: `Dolibarr nicht lesbar: ${row.sync_error_text || row.sync_error}` };
  if (!row?.synced_at) return { tone: "text-quiet", text: "noch nicht nachgelesen" };
  const at = asInstant(row.synced_at);
  return { tone: "text-quiet", text: `Stand ${Number.isNaN(at.getTime()) ? row.synced_at : formatWhen(at)}` };
}
