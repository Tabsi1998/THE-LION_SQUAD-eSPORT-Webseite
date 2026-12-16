import { useState } from "react";
import { api } from "@/lib/api";
import { cmText } from "@/lib/shopStorefront";

// Größentabelle eines Produkts (#1712) - Verwaltung → Finanzen → Shop → Produkte, Schritt „Farben und Größen“. Maße in
// cm je angebotener Größe; der Printful-Vertrag (Stufe 1) hat keine Größen-API, deshalb hier gepflegt. Auch bei einem
// veröffentlichten Produkt änderbar (ändert weder Druck noch Preis). Die Prüfung macht der Server.

const INPUT = "mt-1 w-full min-h-10 bg-black/40 border border-white/15 rounded-sm px-3 tls-type-small placeholder:text-white/35 focus:border-brand outline-none disabled:opacity-50";
const DEFAULT_MEASURES = ["Brustweite", "Länge"];
const MAX_MEASURES = 6;

/** Text aus dem Feld → cm (Komma oder Punkt); leer → null, Unsinn → NaN (der Server lehnt ab, die Seite sagt es vorher). */
export function parseCm(text) {
  const plain = String(text ?? "").trim().replace(",", ".");
  if (!plain) return null;
  return /^\d+(\.\d+)?$/.test(plain) ? Number(plain) : Number.NaN;
}

/** Der Entwurf aus dem gespeicherten Stand - ohne Tabelle je angebotener Größe eine leere Zeile. */
export function draftOf(chart, sizes) {
  if (chart?.measures?.length) {
    return { measures: [...chart.measures], note: chart.note || "",
      rows: chart.rows.map((row) => ({ size: row.size, values: row.values.map((value) => (value == null ? "" : cmText(value))) })) };
  }
  return { measures: [...DEFAULT_MEASURES], note: "", rows: (sizes || []).map((size) => ({ size, values: DEFAULT_MEASURES.map(() => "") })) };
}

/** Was der Server bekommt; `null`, wenn keine Zeile einen Wert hat (= Tabelle entfernen). */
export function chartOf(draft) {
  const rows = draft.rows.filter((row) => row.size.trim()).map((row) => ({ size: row.size.trim(), values: row.values.map(parseCm) }));
  if (!rows.some((row) => row.values.some((value) => value !== null))) return null;
  return { measures: draft.measures.map((name) => name.trim()), note: draft.note.trim() || null, rows };
}

export default function SizeChartForm({ view, busy, run, ReasonedButton }) {
  const { product } = view;
  const [draft, setDraft] = useState(() => draftOf(product.size_chart, product.offer?.sizes));
  const chart = chartOf(draft);
  const invalid = draft.rows.some((row) => row.values.some((value) => Number.isNaN(parseCm(value))));
  const setCell = (rowIndex, index, value) => setDraft((prev) => ({ ...prev, rows: prev.rows.map((row, i) => (
    i === rowIndex ? { ...row, values: row.values.map((old, j) => (j === index ? value : old)) } : row)) }));
  const setMeasure = (index, value) => setDraft((prev) => ({ ...prev, measures: prev.measures.map((old, j) => (j === index ? value : old)) }));
  const addMeasure = () => setDraft((prev) => ({ ...prev, measures: [...prev.measures, ""], rows: prev.rows.map((row) => ({ ...row, values: [...row.values, ""] })) }));
  const dropMeasure = (index) => setDraft((prev) => ({ ...prev, measures: prev.measures.filter((_, j) => j !== index),
    rows: prev.rows.map((row) => ({ ...row, values: row.values.filter((_, j) => j !== index) })) }));
  return (
    <div className="space-y-3" data-testid="shop-size-chart-form">
      <p className="tls-type-small text-white/55">Maße in cm je Größe – so stehen sie auf der Produktseite. Leere Felder heißen „nicht angegeben“; ganz leer entfernt die Tabelle.</p>
      <div className="overflow-auto">
        <table className="min-w-full border-collapse tls-type-small">
          <thead>
            <tr>
              <th scope="col" className="py-1 pr-2 text-left text-white/60">Größe</th>
              {draft.measures.map((name, index) => (
                // Die Stelle ist der Schlüssel: Namen ändern sich beim Tippen.
                <th key={index} scope="col" className="py-1 pr-2 text-left font-normal">
                  <label className="sr-only" htmlFor={`size-measure-${index}`}>Maß {index + 1}</label>
                  <div className="flex items-center gap-1">
                    <input id={`size-measure-${index}`} value={name} maxLength={40} onChange={(event) => setMeasure(index, event.target.value)}
                      className={`${INPUT} mt-0`} placeholder="z. B. Brustweite" data-testid={`shop-size-measure-${index}`} />
                    {draft.measures.length > 1 ? (
                      <button type="button" onClick={() => dropMeasure(index)} className="tls-btn tls-btn--quiet min-h-10 px-2 rounded-sm"
                        aria-label={`Maß „${name || index + 1}“ entfernen`}>×</button>
                    ) : null}
                  </div>
                </th>
              ))}
            </tr>
          </thead>
          <tbody>
            {draft.rows.map((row, rowIndex) => (
              <tr key={row.size} className="border-t border-white/10">
                <th scope="row" className="py-1 pr-2 text-left">{row.size}</th>
                {row.values.map((value, index) => (
                  <td key={index} className="py-1 pr-2">
                    <input value={value} inputMode="decimal" onChange={(event) => setCell(rowIndex, index, event.target.value)}
                      aria-label={`${row.size}, ${draft.measures[index] || `Maß ${index + 1}`} in cm`}
                      aria-invalid={Number.isNaN(parseCm(value)) ? "true" : undefined}
                      className={`${INPUT} mt-0 w-24 ${Number.isNaN(parseCm(value)) ? "border-warn" : ""}`} data-testid={`shop-size-cell-${row.size}-${index}`} />
                  </td>
                ))}
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      {!draft.rows.length ? <p className="tls-type-small text-white/55">Zuerst oben die Größen wählen und speichern.</p> : null}
      <div className="flex flex-wrap gap-2">
        <button type="button" onClick={addMeasure} disabled={draft.measures.length >= MAX_MEASURES}
          className="tls-btn tls-btn--secondary min-h-10 px-3 tls-type-label rounded-sm disabled:opacity-40" data-testid="shop-size-add-measure">Maß hinzufügen</button>
      </div>
      <label className="block tls-type-small">
        <span className="text-white/70">Hinweis unter der Tabelle (optional)</span>
        <input value={draft.note} maxLength={300} onChange={(event) => setDraft((prev) => ({ ...prev, note: event.target.value }))}
          className={INPUT} placeholder="z. B. Liegend gemessen, ± 2 cm" data-testid="shop-size-note" />
      </label>
      {invalid ? <p className="tls-type-small text-warn" role="alert">Bitte nur Zahlen in cm eintragen, etwa 51 oder 71,5.</p> : null}
      <ReasonedButton id="shop-size-chart" label={chart ? "Größentabelle speichern" : "Größentabelle entfernen"} busy={busy === "size-chart"}
        disabled={invalid || (!chart && !product.size_chart)} blockedHint={invalid ? "Bitte nur Zahlen in cm eintragen." : "Noch keine Maße eingetragen."}
        onSubmit={(reason) => run("size-chart", () => api.patch(`/admin/shop/products/${product.id}`, { size_chart: chart, reason }),
          chart ? "Größentabelle gespeichert." : "Größentabelle entfernt.", { reload: true })} />
    </div>
  );
}
