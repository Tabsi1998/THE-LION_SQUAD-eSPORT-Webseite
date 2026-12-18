import { Fragment, useCallback, useEffect, useMemo, useRef, useState } from "react";
import { api, formatApiError } from "@/lib/api";
import { CheckField, INPUT_CLASS } from "@/components/tls/FormFields";
import { parseSeasonTablePaste } from "@/lib/resultPaste";
import { changeLines } from "@/lib/partnerSource";
import { parseNumber } from "@/lib/resultPaste";
import {
  HOW_TEXT, KIND_OPTIONS, POINT_MODES, SEASON_STATES, UNCLEAR_TEXT, applyBody, applySummary, buildBody, cellKey,
  confirmTableNames, decisionFor, decisionValue, imageTable, imageTeamRows, isSelectable, lastTableRound, markText, mergeDecisions,
  organizerDecisions, prefilledTableNames, proposalDecisions, rememberCandidates, roundColumns, roundOption, tableText, targetText,
  totalText, totalsSummary, unclearCells, undoTableNames,
} from "@/lib/seasonTable";
import { OfficialTeamTotals } from "./OfficialTeamTotals";
import { attachOriginal } from "./OriginalsSection";
import { ConfirmNamesBar, ResultImageButton, useResultImage } from "./ResultImageImport";
import { UnknownNamesSheet } from "./UnknownNamesSheet";
import { toast } from "sonner";
import { Check, ImagePlus, TableProperties, X } from "lucide-react";
import { kindShows, kindWord } from "@/lib/seriesKinds";

// Saisontabelle einlesen (#1928, nur Vorstand): Wer eine laufende Saison später anlegt, fügt die Gesamttabelle des
// Veranstalters ein (Fahrer, Team, Punkte je Runde, Gesamt) statt jede vergangene Runde einzeln einzutragen. Je Spalte
// zeigt die Vorschau den Termin (korrigierbar), was Übernehmen täte und die Plätze aus den Punkten; gelbe Zellen klärt
// der Vorstand, der Abgleich prüft jede Summe gegen „Gesamt“. Geschrieben wird erst mit „Übernehmen“, immer als Entwurf.
// Bild auslesen (#1999): eine Fahrer-Tabelle landet als Text im Feld (gelbe Zellen aus dem Bild prüfen, bevor übernommen
// wird); eine Team-Tabelle wird zur Teamwertung laut Veranstalter einer Runde (Vorgabe: die letzte gewertete). Das Bild
// hängt erst beim Übernehmen als Original „Tabelle“ am Termin (#1933): bei der Team-Tabelle an der gewählten Runde, bei
// der Fahrer-Tabelle an der letzten Runde der Tabelle - „Nicht anhängen“ lässt es weg.

const SELECT_CLASS = `${INPUT_CLASS} tls-type-small py-1.5`;
// Wie die übrigen Felder, nur ohne volle Breite - im Raster bestimmt die Spalte die Breite.
const ROUND_SELECT_CLASS = `${INPUT_CLASS.replace("w-full ", "")} min-w-0 tls-type-small py-1.5`;
// Tabellen-Text: feste Zeichenbreite und kein Umbruch, damit Spalten erkennbar bleiben.
const PASTE_CLASS = `${INPUT_CLASS} font-mono tls-type-small leading-relaxed [tab-size:12]`;
const DAY_PLACEHOLDER = "Pos\tSpieler\tT1\tT2\tT3\tGesamt\n1\tAda Ausgedacht\t35\t30\t--\t65\n2\tBruno Beispiel\t30\t35\t26\t91";
const PLACEHOLDER = "Pos\tFahrer\tTeam\tR1\tR2\tR3\tGesamt\n1\tAda Ausgedacht\tProbe Rot\t25\t18\tOUT\t43\n2\tBruno Beispiel\tProbe Blau\t--\t25\t18\t43";

function Badge({ state }) {
  const shown = SEASON_STATES[state] || SEASON_STATES.error;
  return <span className={`inline-flex px-1.5 py-0.5 border rounded-sm tls-type-label whitespace-nowrap ${shown.tone}`}>{shown.label}</span>;
}

function ColumnKinds({ parsed, kinds, onKind }) {
  const label = (kind) => KIND_OPTIONS.find(([key]) => key === kind)?.[1] || kind;
  const rounds = roundColumns(kinds).length;
  const named = kinds.map((kind, index) => [kind, parsed.columns[index].label]).filter(([kind]) => kind !== "round" && kind !== "ignore");
  return (
    <details className="tls-type-small text-white/70" data-testid="season-table-kinds">
      <summary className="cursor-pointer text-white/60 hover:text-white">
        Erkannt: {named.map(([kind, text]) => `${label(kind)} „${text}“`).join(" · ")}{named.length ? " · " : ""}{rounds} {rounds === 1 ? "Runde" : "Runden"} – Spalten ändern
      </summary>
      <ul className="mt-2 grid gap-2 sm:grid-cols-2 lg:grid-cols-3">
        {parsed.columns.map((column, index) => (
          <li key={index} className="flex items-center gap-2 min-w-0">
            <span className="w-24 shrink-0 tls-wrap text-white/80">{column.label}</span>
            <select value={kinds[index]} onChange={(event) => onKind(index, event.target.value)} aria-label={`Art der Spalte ${column.label}`}
              data-testid="season-table-kind" className={SELECT_CLASS}>
              {KIND_OPTIONS.map(([value, text]) => <option key={value} value={value}>{text}</option>)}
            </select>
          </li>
        ))}
      </ul>
    </details>
  );
}

function ColumnItem({ column, rounds, roundId, picked, onPick, onRound, people = "Fahrer" }) {
  // Wer neu dazukommt, steht gesammelt in einer Zeile - einzeln nur, was sich bei Vorhandenen ändert.
  const added = (column.changes || []).filter((change) => change.kind === "added");
  const lines = changeLines((column.changes || []).filter((change) => change.kind !== "added"), { removed: "fehlt in der Tabelle – fällt weg" });
  const total = lines.length + added.length;
  const problems = (column.errors || []).map((problem) => problem.message);
  const warnings = (column.warnings || []).map((problem) => problem.message);
  const selectable = isSelectable(column);
  const counts = column.counts?.rows ? `${column.counts.rows} ${people} · ${column.counts.places} mit Platz` : "";
  const how = column.round ? HOW_TEXT[column.how] : "";
  return (
    <li className="py-3 flex items-start gap-3" data-testid="season-table-column" data-state={column.state}>
      <span className="w-5 shrink-0 pt-2">
        {selectable && (
          <input type="checkbox" checked={picked} onChange={() => onPick(column.index)} data-testid="season-table-pick"
            aria-label={`Spalte ${column.label} übernehmen`} style={{ accentColor: "#23AAE1" }} className="h-4 w-4" />
        )}
      </span>
      <div className="min-w-0 flex-1 space-y-1.5">
        <div className="grid grid-cols-[minmax(0,1fr)_auto] items-center gap-x-3 gap-y-1.5 sm:grid-cols-[4.5rem_minmax(0,26rem)_auto]">
          <span className="tls-type-small font-bold text-white break-words [overflow-wrap:anywhere]" title="Kopf der Spalte in der Tabelle">{column.label}</span>
          <select value={roundId ?? column.round?.id ?? ""} onChange={(event) => onRound(event.target.value)} aria-label={`Termin für Spalte ${column.label}`}
            data-testid="season-table-round" className={`${ROUND_SELECT_CLASS} col-span-2 row-start-2 sm:col-span-1 sm:row-start-auto`}>
            {!column.round && column.state !== "skip" && <option value="">Termin wählen …</option>}
            <option value="__skip">Nicht übernehmen</option>
            {rounds.map((round) => <option key={round.id} value={round.id}>{roundOption(round)}</option>)}
          </select>
          <span className="flex items-center justify-end gap-2 sm:justify-start">
            <Badge state={column.state} />
            {column.unclear > 0 && <span className="tls-type-small font-semibold text-warn tabular-nums">{column.unclear} orange</span>}
          </span>
        </div>
        <div className="tls-type-small text-white/60">{[targetText(column), how, counts].filter(Boolean).join(" · ")}</div>
        {problems.length > 0 && (
          <ul className="tls-type-small text-warn space-y-0.5" data-testid="season-table-problems">
            {problems.map((text, index) => <li key={index}>{text}</li>)}
          </ul>
        )}
        {warnings.length > 0 && (
          <ul className="tls-type-small text-warn/90 space-y-0.5" data-testid="season-table-warnings">
            {warnings.map((text, index) => <li key={index}>{text}</li>)}
          </ul>
        )}
        {total > 0 && (
          <details className="tls-type-small text-white/70" data-testid="season-table-changes">
            <summary className="cursor-pointer text-white/60 hover:text-white">Abweichungen ansehen ({total})</summary>
            <ul className="mt-1.5 space-y-1 border-l border-white/10 pl-3">
              {lines.map((line) => <li key={line.key}><span className="font-semibold text-white">{line.name}</span>: {line.text}</li>)}
              {added.length > 0 && (
                <li><span className="font-semibold text-white">{added.length === 1 ? "Kommt neu dazu" : `${added.length} kommen neu dazu`}</span>: {added.map((change) => change.name).join(", ")}</li>
              )}
            </ul>
          </details>
        )}
      </div>
    </li>
  );
}

function UnclearList({ cells, decisions, onDecide, onProposals, onOrganizer, busy }) {
  const byKey = new Map(decisions.map((item) => [cellKey(item), item]));
  const open = cells.filter((cell) => !cell.decided).length;
  const single = cells.filter((cell) => !cell.decided && cell.candidates.length === 1).length;
  return (
    <section className={`border rounded-sm p-3 space-y-3 ${open ? "border-warn/40 bg-warn/[0.06]" : "border-white/10"}`} data-testid="season-table-unclear" aria-live="polite">
      <div className="flex flex-wrap items-start justify-between gap-2">
        <div className="min-w-0">
          <h3 className="tls-type-small font-bold text-white">{open ? `${open} ${open === 1 ? "Zelle" : "Zellen"} zum Klären` : "Alle orangen Zellen sind geklärt"}</h3>
          <p className="tls-type-small text-white/60">Hier ist der Platz aus den Punkten nicht eindeutig. Bis zur Klärung zählt der Wert der Tabelle – übernommen wird die Runde erst danach.</p>
        </div>
        {open > 0 && (
          <div className="flex flex-wrap gap-2">
            {single > 0 && (
              <button type="button" onClick={onProposals} disabled={busy} data-testid="season-table-proposals"
                className="tls-btn tls-btn--secondary px-3 py-1.5 rounded-sm tls-type-label disabled:opacity-50">
                Eindeutige Vorschläge übernehmen ({single})
              </button>
            )}
            <button type="button" onClick={onOrganizer} disabled={busy} data-testid="season-table-organizer"
              className="tls-btn tls-btn--quiet px-3 py-1.5 rounded-sm tls-type-label disabled:opacity-50">
              Offene: Punkte laut Veranstalter
            </button>
          </div>
        )}
      </div>
      <ul className="divide-y divide-warn/10">
        {cells.map((cell) => (
          <li key={cell.id} className="py-2 grid gap-2 sm:grid-cols-[minmax(0,1fr)_minmax(0,18rem)] sm:items-center" data-testid="season-table-cell" data-decided={cell.decided || undefined}>
            <div className="min-w-0 tls-type-small">
              <span className="font-semibold text-white">{cell.round}</span>
              <span className="text-white/45"> · </span>
              <span className="text-white/85 break-words [overflow-wrap:anywhere]">{cell.name}</span>
              <span className="text-white/45"> · </span>
              <span className="tabular-nums text-white">{cell.value} Punkte</span>
              <span className={`block tls-type-small ${cell.decided ? "text-ok/80" : "text-warn"}`}>{cell.decided ? "geklärt" : UNCLEAR_TEXT[cell.code] || "unklar"}</span>
            </div>
            <select value={decisionValue(byKey.get(cell.id), cell.candidates)} disabled={busy} aria-label={`Klären: ${cell.round}, ${cell.name}`}
              onChange={(event) => onDecide(cell, event.target.value)} data-testid="season-table-decide"
              className={`${SELECT_CLASS} ${cell.decided ? "" : "!border-warn/70"}`}>
              <option value="">Bitte wählen …</option>
              {cell.candidates.map((candidate, index) => <option key={index} value={`c${index}`}>{candidate.label}</option>)}
              <option value="organizer">Punkte laut Veranstalter ({cell.value})</option>
            </select>
          </li>
        ))}
      </ul>
    </section>
  );
}

/** Gelbe Zellen aus dem Bild: je Zeile, was unsicher ist - „Passt so“ oder im Feld korrigieren und neu einlesen. Dazu
 * „Alle Namen bestätigen“ (#2018) für die vorbelegten gelben Namen, mit Rückgängig (`namesUndo`). */
function ImageMarks({ marks, onConfirm, onConfirmAll, namesUndo, onConfirmNames, onUndoNames }) {
  if (!marks.length && !namesUndo) return null;
  const cells = marks.reduce((sum, mark) => sum + mark.cells.length, 0);
  const bar = <ConfirmNamesBar count={prefilledTableNames(marks)} confirmed={namesUndo?.count || 0} what="Namen" testId="season-table-confirm-names"
    onConfirm={onConfirmNames} onUndo={onUndoNames} />;
  if (!marks.length) return bar;
  return (
    <section className="border border-warn/40 bg-warn/[0.06] rounded-sm p-3 space-y-2" data-testid="season-table-image-marks" aria-live="polite">
      <div className="flex flex-wrap items-start justify-between gap-2">
        <div className="min-w-0">
          <h3 className="tls-type-small font-bold text-white">Aus dem Bild unsicher: {cells} {cells === 1 ? "Zelle" : "Zellen"} in {marks.length} {marks.length === 1 ? "Zeile" : "Zeilen"}</h3>
          <p className="tls-type-small text-white/75">Mit dem Bild vergleichen. Falsches im Feld oben korrigieren und „Neu einlesen“ – sonst „Passt so“. Übernommen wird erst danach.</p>
        </div>
        <button type="button" onClick={onConfirmAll} data-testid="season-table-image-confirm-all"
          className="tls-btn tls-btn--quiet px-3 py-1.5 rounded-sm tls-type-label inline-flex items-center gap-1.5">
          <Check className="w-3.5 h-3.5" /> Alle geprüft
        </button>
      </div>
      {bar}
      <ul className="divide-y divide-warn/10">
        {marks.map((mark) => (
          <li key={mark.row} className="py-1.5 flex flex-wrap items-start justify-between gap-2 tls-type-small" data-testid="season-table-image-mark">
            <span className="min-w-0 text-white/85">
              <span className="font-semibold text-white">{mark.name}</span> · {markText(mark)}
              {mark.notes.length > 0 && <span className="block text-warn/70">{mark.notes.join(" · ")}</span>}
            </span>
            <button type="button" onClick={() => onConfirm(mark.row)} data-testid="season-table-image-confirm"
              className="tls-btn tls-btn--quiet px-2 py-1 rounded-sm tls-type-label inline-flex items-center gap-1">
              <Check className="w-3 h-3" /> Passt so
            </button>
          </li>
        ))}
      </ul>
    </section>
  );
}

// Was mit einem Team der vorhandenen Teamwertung passiert (#1999).
const TEAM_STATES = { new: "neu", changed: "geändert", kept: "bleibt – nicht im Bild", removed: "wird entfernt – nicht im Bild" };

function originalsUrl(series, round) {
  return `/reference-series/admin/series/${series.id}/rounds/${round.id}/originals`;
}

/** Das gelesene Bild hängt beim Übernehmen als Original „Tabelle“ am Termin (#1933) - oder eben nicht. */
function PendingOriginal({ target, onDrop, testId }) {
  return (
    <p className="flex flex-wrap items-center gap-x-2 gap-y-1 tls-type-small text-white/60" data-testid={testId}>
      <ImagePlus className="w-3.5 h-3.5 text-brand" aria-hidden="true" />
      <span className="min-w-0">Das Bild hängt beim Übernehmen als Original „Tabelle“ an {target ? roundOption(target) : "der Runde"}.</span>
      <button type="button" onClick={onDrop} data-testid={`${testId}-drop`}
        className="tls-btn tls-btn--quiet px-2 py-1 rounded-sm tls-type-label inline-flex items-center gap-1">
        <X className="w-3 h-3" aria-hidden="true" /> Nicht anhängen
      </button>
    </p>
  );
}

/** Original anhängen; scheitert es, bleibt das Übernommene - mit Hinweis. Liefert den Zusatz für die Meldung. */
async function attachTable(series, round, file) {
  try {
    await attachOriginal(originalsUrl(series, round), file, { kind: "table", origin: "reading" });
    return " Original-Bild angehängt.";
  } catch (err) {
    toast.error(`Das Original-Bild wurde nicht angehängt: ${formatApiError(err.response?.data?.detail) || "bitte im Ergebnisblatt unter „Original-Bilder“ neu hinzufügen."}`);
    return "";
  }
}

/** Team-Tabelle aus dem Bild → Teamwertung laut Veranstalter einer Runde: Runde wählen (Vorgabe: die letzte gewertete),
 * Team und Punkte prüfen, Vergleich mit der eigenen Rechnung, übernehmen. */
function TeamTotalsPanel({ series, result, file = null, onClose, onChanged }) {
  const url = `/reference-series/admin/series/${series.id}/team-totals`;
  const [initialRows] = useState(() => imageTeamRows(result));
  const [totals, setTotals] = useState(() => Object.fromEntries(initialRows.map((row) => [row.team, parseNumber(row.points)]).filter(([, points]) => points !== null)));
  const [open, setOpen] = useState(0);
  const [roundId, setRoundId] = useState(null);
  const [preview, setPreview] = useState(null);
  const [error, setError] = useState("");
  const [saving, setSaving] = useState(false);
  const [attach, setAttach] = useState(Boolean(file));
  const [mode, setMode] = useState("merge");

  useEffect(() => {
    let alive = true;
    api.post(`${url}/preview`, { totals, round_id: roundId, mode }, { skipInvalidation: true })
      .then(({ data }) => { if (alive) { setPreview(data); setError(""); } })
      .catch((err) => { if (alive) { setPreview(null); setError(formatApiError(err.response?.data?.detail) || "Die Vorschau ist nicht möglich."); } });
    return () => { alive = false; };
  }, [url, totals, roundId, mode]);

  const save = async () => {
    setSaving(true);
    try {
      await api.put(url, { totals, round_id: preview.round.id, mode, expected_version: preview.expected_version });
      // Übernommen: jetzt hängt das Bild als Original „Tabelle“ an der gewählten Runde (#1933).
      const attached = attach && file ? await attachTable(series, preview.round, file) : "";
      toast.success(`Teamwertung laut Veranstalter für ${roundOption(preview.round)} übernommen.${attached}`);
      onChanged?.();
      onClose();
    } catch (err) {
      toast.error(formatApiError(err.response?.data?.detail));
    } finally {
      setSaving(false);
    }
  };

  const rows = preview?.changes || [];
  const removed = rows.filter((row) => row.state === "removed").length;
  const kept = rows.filter((row) => row.state === "kept").length;
  return (
    <section className="border border-brand/30 bg-brand/5 rounded-sm p-3 space-y-3" data-testid="season-table-team-totals">
      <div className="flex items-start justify-between gap-2">
        <div className="min-w-0">
          <h3 className="tls-type-small font-bold text-white">Team-Tabelle erkannt – Teamwertung laut Veranstalter</h3>
          <p className="tls-type-small text-white/60">Sie gilt nach der gewählten Runde für Platz und Punkte der Teamwertung; die eigene Rechnung bleibt als Prüfhinweis.</p>
        </div>
        <button type="button" onClick={onClose} aria-label="Team-Tabelle verwerfen" data-testid="season-table-team-close" className="-m-1 p-1 rounded-sm text-white/45 hover:text-white"><X className="w-4 h-4" /></button>
      </div>
      {preview && (
        <label className="block max-w-md">
          <span className="block tls-type-label text-white/60 mb-1.5">Nach Runde</span>
          <select value={preview.round.id} onChange={(event) => setRoundId(event.target.value)} data-testid="season-table-team-round" className={SELECT_CLASS}>
            {preview.rounds.map((round) => <option key={round.id} value={round.id}>{roundOption(round)}{round.sheet_status === "published" ? "" : " · Entwurf"}</option>)}
          </select>
        </label>
      )}
      {error && <p className="tls-type-small text-warn" role="alert" data-testid="season-table-team-error">{error}</p>}
      {preview && !preview.team_scoring && <p className="tls-type-small text-warn">Die Saison führt keine Teamwertung – die Werte stehen dann nur im Ergebnis.</p>}
      {preview && Object.keys(preview.previous || {}).length > 0 && (
        <fieldset className="space-y-1" data-testid="season-table-team-mode">
          <legend className="tls-type-small font-bold text-white/60 mb-1">Vorhandene Teamwertung dieser Runde</legend>
          {[["merge", "Ergänzen bzw. aktualisieren", "Teams, die im Bild fehlen, bleiben stehen."],
            ["replace", "Ersetzen", "Teams, die im Bild fehlen, werden entfernt."]].map(([value, label, hint]) => (
            <label key={value} className="flex items-start gap-2 tls-type-small text-white/80">
              <input type="radio" name={`team-mode-${series.id}`} value={value} checked={mode === value} onChange={() => setMode(value)}
                data-testid={`season-table-team-mode-${value}`} style={{ accentColor: "#23AAE1" }} className="mt-1 shrink-0" />
              <span>{label}<span className="block tls-type-small text-white/45">{hint}</span></span>
            </label>
          ))}
        </fieldset>
      )}
      <OfficialTeamTotals totals={totals} initialRows={initialRows} onChange={setTotals} onOpenChange={setOpen} teams={(preview?.rows || []).map((row) => row.team)} />
      {(preview?.unknown_teams || []).length > 0 && (
        <p className="tls-type-small text-warn" data-testid="season-table-team-unknown">Neu in der Saison: {preview.unknown_teams.join(", ")} – Schreibweise prüfen.</p>
      )}
      {rows.length > 0 && (
        <div className="tls-swipe">
          <table className="w-full tls-type-small" data-testid="season-table-team-compare">
            <thead>
              <tr className="text-left tls-type-label text-white/50">
                <th scope="col" className="py-1.5 pr-1.5 sm:pr-3 font-bold">Team</th>
                {/* Am Handy kurze Köpfe - die Zahlen bleiben lesbar, die Namen brechen nicht mitten im Wort. */}
                <th scope="col" className="py-1.5 pr-1.5 sm:pr-3 font-bold text-right whitespace-nowrap">Bisher</th>
                <th scope="col" className="py-1.5 pr-1.5 sm:pr-3 font-bold text-right whitespace-nowrap"><span className="sm:hidden">Neu</span><span className="hidden sm:inline">Danach</span></th>
                <th scope="col" className="py-1.5 pr-1.5 sm:pr-3 font-bold text-right whitespace-nowrap"><span className="sm:hidden">Eigene</span><span className="hidden sm:inline">Eigene Rechnung</span></th>
                <th scope="col" className="py-1.5 font-bold text-right whitespace-nowrap"><span className="sm:hidden">Abw.</span><span className="hidden sm:inline">Abweichung</span></th>
              </tr>
            </thead>
            <tbody className="divide-y divide-white/5">
              {rows.map((row) => (
                <tr key={row.team} data-testid="season-table-team-change" data-state={row.state}>
                  <td className="py-1.5 pr-1.5 sm:pr-3 text-white break-words">
                    {row.team}
                    {TEAM_STATES[row.state] && <span className={`block tls-type-small ${row.state === "removed" ? "text-warn" : "text-white/45"}`}>{TEAM_STATES[row.state]}</span>}
                  </td>
                  <td className="py-1.5 pr-1.5 sm:pr-3 text-right tabular-nums text-white/60">{row.previous ?? "–"}</td>
                  <td className={`py-1.5 pr-1.5 sm:pr-3 text-right tabular-nums ${row.state === "removed" ? "text-white/35 line-through" : "text-white"}`}>{row.final ?? row.previous ?? "–"}</td>
                  <td className="py-1.5 pr-1.5 sm:pr-3 text-right tabular-nums text-white/70">{row.computed_points ?? "–"}</td>
                  <td className={`py-1.5 text-right tabular-nums ${row.deviation ? "text-warn" : "text-white/45"}`}>{row.deviation ? (row.deviation > 0 ? `+${row.deviation}` : `−${Math.abs(row.deviation)}`) : "–"}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
      {(removed > 0 || kept > 0) && (
        <p className={`tls-type-small ${removed ? "text-warn" : "text-white/55"}`} data-testid="season-table-team-mode-note">
          {removed ? `${removed} ${removed === 1 ? "Team wird" : "Teams werden"} entfernt – sie fehlen im Bild.` : `${kept} ${kept === 1 ? "Team bleibt" : "Teams bleiben"} stehen – nicht im Bild.`}
        </p>
      )}
      {attach && file && preview && <PendingOriginal target={preview.round} onDrop={() => setAttach(false)} testId="season-table-team-original" />}
      <div className="flex flex-wrap items-center gap-3">
        <button type="button" onClick={save} disabled={!preview || open > 0 || saving || !Object.keys(totals).length} data-testid="season-table-team-save"
          className="tls-btn tls-btn--primary px-4 py-2 rounded-sm tls-type-label disabled:opacity-50">
          {saving ? "Übernimmt …" : "Teamwertung übernehmen"}
        </button>
        {open > 0 && <span className="tls-type-small text-warn">Erst die orangen Zeilen prüfen.</span>}
      </div>
    </section>
  );
}

function rankText(item) {
  if (!item.rank && !item.table_rank) return "–";
  if (!item.table_rank || item.rank === item.table_rank) return String(item.rank || item.table_rank);
  return `${item.table_rank} → ${item.rank || "–"}`;
}

const TOTAL_TONES = { ok: "text-white/60", explained: "text-brand", differs: "text-warn", no_total: "text-white/45" };

function TotalsTable({ totals, error, people = "Fahrer" }) {
  const [onlyIssues, setOnlyIssues] = useState(true);
  if (error) return <p className="tls-type-small text-warn" role="alert" data-testid="season-table-totals-error">{error}</p>;
  if (!totals) return null;
  const summary = totalsSummary(totals);
  const issues = totals.filter((item) => item.state !== "ok" || item.rank_differs);
  const shown = onlyIssues ? issues : totals;
  const parts = [`${summary.ok} stimmen`];
  if (summary.explained) parts.push(`${summary.explained} erklärt`);
  if (summary.differs) parts.push(`${summary.differs} ${summary.differs === 1 ? "weicht" : "weichen"} ab`);
  if (summary.none) parts.push(`${summary.none} ohne „Gesamt“`);
  if (summary.ranks) parts.push(`${summary.ranks} mit anderem Platz`);
  return (
    <section className="space-y-2" data-testid="season-table-totals">
      <div className="flex flex-wrap items-baseline justify-between gap-2">
        <h3 className="tls-type-small font-bold text-white">Abgleich mit „Gesamt“</h3>
        <span className={`tls-type-small tabular-nums ${summary.differs ? "text-warn" : "text-white/60"}`} data-testid="season-table-totals-summary">{parts.join(" · ")}</span>
      </div>
      <p className="tls-type-small text-white/55">Die eigene Rechnung nach allen Runden, als wären die Entwürfe veröffentlicht – mit Streichresultaten, Anpassungen und Boni der Saison.</p>
      <CheckField label="Nur Auffällige zeigen" checked={onlyIssues} onChange={setOnlyIssues} testId="season-table-only-issues" />
      {shown.length === 0 ? (
        <p className="tls-type-small text-ok/90" data-testid="season-table-totals-fine">Alle Summen und Plätze stimmen mit der Tabelle.</p>
      ) : (
        <div className="tls-swipe">
          <table className="w-full tls-type-small">
            <thead>
              <tr className="text-left tls-type-label text-white/50">
                <th scope="col" className="py-1.5 pr-2 sm:pr-3 font-bold">{people}</th>
                <th scope="col" className="py-1.5 pr-2 sm:pr-3 font-bold text-right">Tabelle</th>
                <th scope="col" className="py-1.5 pr-2 sm:pr-3 font-bold text-right"><span className="sm:hidden">Eigene</span><span className="hidden sm:inline">Gerechnet</span></th>
                <th scope="col" className="py-1.5 pr-3 font-bold text-right">Platz</th>
                <th scope="col" className="hidden sm:table-cell py-1.5 font-bold">Hinweis</th>
              </tr>
            </thead>
            <tbody>
              {shown.map((item) => (
                <Fragment key={item.row}>
                  <tr data-testid="season-table-total" data-state={item.state} className="align-top border-t border-white/5 first:border-t-0">
                    {/* Namen brechen nur zwischen Wörtern (#3192); ein überlanges Wort schiebt die Tabelle in die Wischfläche. */}
                    <td className="py-1.5 pr-2 sm:pr-3 text-white break-words">
                      {item.name}{item.is_new && <span className="ml-1.5 whitespace-nowrap tls-type-label text-brand">neu</span>}
                    </td>
                    <td className="py-1.5 pr-2 sm:pr-3 text-right tabular-nums text-white/80">{item.table_total ?? "–"}</td>
                    <td className="py-1.5 pr-2 sm:pr-3 text-right tabular-nums text-white">{item.computed}</td>
                    <td className={`py-1.5 pr-3 text-right tabular-nums ${item.rank_differs ? "text-warn" : "text-white/70"}`}>{rankText(item)}</td>
                    <td className={`hidden sm:table-cell py-1.5 tls-type-small ${TOTAL_TONES[item.state] || "text-white/60"}`}>{totalText(item)}</td>
                  </tr>
                  {/* Am Handy steht der Hinweis in einer eigenen Zeile über die ganze Breite - in der schmalen Namensspalte brach er mitten im Wort. */}
                  <tr className="sm:hidden" data-testid="season-table-total-hint">
                    <td colSpan={4} className={`pb-1.5 tls-type-small ${TOTAL_TONES[item.state] || "text-white/60"}`}>{totalText(item)}</td>
                  </tr>
                </Fragment>
              ))}
            </tbody>
          </table>
        </div>
      )}
    </section>
  );
}

export function SeasonTableSection({ series, onChanged }) {
  const url = `/reference-series/admin/series/${series.id}/season-table`;
  const byOrganizer = series.rules?.points_mode === "organizer";
  // Art-Profil (#2024): Beispiel und Wörter je Art - eine Turnierserie hat Spieler, Turniertage und kein Team.
  const people = kindWord(series.profile, "person_many", "Fahrer");
  const placeholder = kindShows(series.profile, "day_rounds", false) ? DAY_PLACEHOLDER : PLACEHOLDER;
  const [open, setOpen] = useState(false);
  const [text, setText] = useState("");
  const [parsed, setParsed] = useState(null);
  const [kinds, setKinds] = useState([]);
  const [roundIds, setRoundIds] = useState({});
  const [points, setPoints] = useState("scheme");
  const [decisions, setDecisions] = useState([]);
  const [known, setKnown] = useState({});
  const [preview, setPreview] = useState(null);
  const [choice, setChoice] = useState({});
  const [busy, setBusy] = useState("");
  const [error, setError] = useState("");
  const [unknownOpen, setUnknownOpen] = useState(false);
  const request = useRef(0);
  const pasteRef = useRef(null);
  const [imageMarks, setImageMarks] = useState([]);
  const [namesUndo, setNamesUndo] = useState(null); // „Alle Namen bestätigen“ (#2018): was „Rückgängig“ braucht
  const [teamImage, setTeamImage] = useState(null);
  const [tableFile, setTableFile] = useState(null);

  const body = useMemo(() => (parsed && kinds.includes("name") ? buildBody(parsed, kinds, roundIds, points, decisions) : null),
    [parsed, kinds, roundIds, points, decisions]);

  const runPreview = useCallback(async (next) => {
    const mine = ++request.current;
    setBusy("preview");
    setError("");
    try {
      // Die Vorschau schreibt nichts - sie soll die übrigen Abschnitte nicht neu laden lassen.
      const { data } = await api.post(`${url}/preview`, next, { skipInvalidation: true });
      if (mine !== request.current) return;
      setPreview(data);
      setKnown((current) => rememberCandidates(current, data.columns));
    } catch (err) {
      if (mine !== request.current) return;
      setPreview(null);
      setError(formatApiError(err.response?.data?.detail) || "Die Vorschau ist nicht möglich.");
    } finally {
      if (mine === request.current) setBusy("");
    }
  }, [url]);

  useEffect(() => {
    if (body && body.rows.length && body.columns.length) runPreview(body);
  }, [body, runPreview]);

  const startWith = (result) => {
    setParsed(result);
    setKinds(result.columns.map((column) => column.kind));
    setRoundIds({});
    setDecisions([]);
    setKnown({});
    setChoice({});
    setPreview(null);
  };
  // Bild (#1999): Fahrer-Tabelle als Text ins Feld und in die Vorschau, Team-Tabelle zur Teamwertung laut Veranstalter.
  const image = useResultImage({
    base: url, paste: false,
    onRead: (result, file) => {
      if (result.detected === "teams") {
        setTeamImage({ result, file: file || null });
        return;
      }
      setTableFile(file || null);
      const table = imageTable(result);
      setText(tableText(table.parsed));
      setImageMarks(table.marks);
      setNamesUndo(null);
      setTeamImage(null);
      startWith(table.parsed);
    },
  });

  const read = () => {
    // Nach dem Einfügen steht das Feld am Ende - zum Prüfen wieder an den Anfang der Tabelle.
    if (pasteRef.current) {
      pasteRef.current.scrollTop = 0;
      pasteRef.current.scrollLeft = 0;
    }
    // Neu eingelesen gilt der Text im Feld - was aus dem Bild gelb war, hat jemand geprüft oder korrigiert.
    setImageMarks([]);
    setNamesUndo(null);
    startWith(parseSeasonTablePaste(text));
  };

  const changeKind = (index, kind) => {
    setKinds((current) => current.map((value, position) => (position === index ? kind : value)));
    // Andere Runden-Spalten: Entscheidungen gelten für die alte Zählung der Spalten.
    setDecisions([]);
    setKnown({});
  };
  const rounds = roundColumns(kinds);
  const changeRound = (column, value) => {
    setRoundIds((current) => ({ ...current, [rounds[column]]: value === "__skip" ? "" : value }));
    // Anderer Termin, anderes Schema: Klärungen dieser Spalte gelten nicht mehr (der Server prüft sie ohnehin).
    setDecisions((current) => current.filter((item) => item.column !== column));
    setKnown((current) => Object.fromEntries(Object.entries(current).filter(([key]) => !key.startsWith(`${column}:`))));
  };
  const decide = (cell, value) => setDecisions((current) => mergeDecisions(current, [[cell.id, decisionFor(cell, value)]]));

  const columns = preview?.columns || [];
  const picked = columns.filter((column) => isSelectable(column) && (choice[column.index] ?? column.state === "new")).map((column) => column.index);
  const togglePick = (index) => setChoice((current) => ({ ...current, [index]: !picked.includes(index) }));
  const cells = unclearCells(columns, body?.rows || [], known);
  const unknown = preview?.unknown_names || [];

  const apply = async () => {
    setBusy("apply");
    try {
      const { data } = await api.post(`${url}/apply`, applyBody(body, columns, picked));
      const summary = applySummary(data.items || []);
      // Übernommen: das gelesene Bild hängt als Original „Tabelle“ an der letzten Runde der Tabelle (#1933).
      const target = lastTableRound(columns);
      const saved = (data.items || []).some((item) => item.status === "saved");
      const attached = tableFile && target && saved ? await attachTable(series, target, tableFile) : "";
      if (saved) setTableFile(null);
      (summary.ok ? toast.success : toast.error)(`${summary.text}${attached}`);
      onChanged?.();
      if (data.open_unknown) setUnknownOpen(true);
      setChoice({});
      await runPreview(body);
    } catch (err) {
      toast.error(formatApiError(err.response?.data?.detail));
    } finally {
      setBusy("");
    }
  };

  const parseErrors = parsed?.errors || [];
  return (
    <section className="border border-white/10 rounded-sm bg-[#121212] p-4" aria-labelledby="season-table-heading" data-testid="season-table">
      <div className="flex flex-wrap items-start justify-between gap-3">
        <div className="min-w-0">
          <h2 id="season-table-heading" className="tls-type-label text-brand">Saisontabelle einlesen</h2>
          <p className="mt-1 tls-type-body text-white/60">Vergangene Runden in einem Schritt nachtragen: die Gesamttabelle des Veranstalters einfügen – je Runde entsteht ein Entwurf, veröffentlicht wird nichts.</p>
        </div>
        <button type="button" onClick={() => setOpen((value) => !value)} aria-expanded={open} data-testid="season-table-toggle"
          className="tls-btn tls-btn--secondary px-4 py-2 rounded-sm tls-type-label inline-flex items-center gap-2">
          <TableProperties className="w-3.5 h-3.5" aria-hidden="true" /> {open ? "Schließen" : "Tabelle einfügen"}
        </button>
      </div>
      {open && (
        <div className="mt-4 space-y-4">
          <label className="block min-w-0">
            <span className="block tls-type-label text-white/60 mb-1.5">Tabelle des Veranstalters</span>
            <textarea ref={pasteRef} rows={8} wrap="off" spellCheck={false} value={text} onChange={(event) => setText(event.target.value)}
              placeholder={placeholder} data-testid="season-table-text" className={PASTE_CLASS} />
            <span className="mt-1 block tls-type-small text-white/45">Aus der Tabellenkalkulation oder einer Webseite kopieren: {people} (auch Name#TAG), optional Team, je Runde Punkte, optional Gesamt. OUT oder DNF = Ausfall, -- oder leer = nicht angetreten, DSQ, DNS.</span>
          </label>
          <fieldset className="space-y-1.5" disabled={byOrganizer}>
            <legend className="tls-type-label text-white/60 mb-1.5">Punkte</legend>
            {POINT_MODES.map(([value, label]) => (
              <label key={value} className="flex items-start gap-2 tls-type-small text-white/80">
                <input type="radio" name={`season-points-${series.id}`} value={value} checked={(byOrganizer ? "organizer" : points) === value}
                  onChange={() => setPoints(value)} data-testid={`season-table-points-${value}`} style={{ accentColor: "#23AAE1" }} className="mt-1 shrink-0" />
                <span>{label}
                  <span className="block tls-type-small text-white/45">
                    {value === "scheme" ? "Über das Punkteschema der Runde; nicht Eindeutiges wird orange." : "Ohne Rückrechnung, etwa wenn Boni schon im Wert stecken (21 = 18 + 3 Bingo) – mit Hinweis, wenn ein Wert nicht im Schema liegt."}
                  </span>
                </span>
              </label>
            ))}
            {byOrganizer && <p className="tls-type-small text-white/45">Die Saison zählt Punkte laut Veranstalter – zurückgerechnet wird nicht.</p>}
          </fieldset>
          <div className="flex flex-wrap items-center gap-3">
            <button type="button" onClick={read} disabled={!text.trim() || busy === "apply"} data-testid="season-table-read"
              className="tls-btn tls-btn--primary px-4 py-2 rounded-sm tls-type-label disabled:opacity-50">
              {parsed ? "Neu einlesen" : "Einlesen"}
            </button>
            <ResultImageButton image={image} pasteHint={false} testId="season-table-image" fileTestId="season-table-image-file" />
            {image.busy && <span className="tls-type-small text-white/60" role="status" data-testid="season-table-image-reading">Bild wird gelesen – das dauert ein paar Sekunden.</span>}
            {busy === "preview" && <span className="tls-type-small text-white/50" role="status">Rechnet die Vorschau …</span>}
          </div>
          {teamImage && <TeamTotalsPanel series={series} result={teamImage.result} file={teamImage.file} onClose={() => setTeamImage(null)} onChanged={onChanged} />}
          <ImageMarks marks={imageMarks} onConfirm={(row) => setImageMarks((current) => current.filter((mark) => mark.row !== row))}
            onConfirmAll={() => { setImageMarks([]); setNamesUndo(null); }} namesUndo={namesUndo}
            onConfirmNames={() => {
              const { marks, undo } = confirmTableNames(imageMarks);
              setImageMarks(marks);
              setNamesUndo(undo.count ? undo : null);
            }}
            onUndoNames={() => { setImageMarks((current) => undoTableNames(current, namesUndo)); setNamesUndo(null); }} />
          {parseErrors.length > 0 && (
            <ul className="tls-type-small text-warn space-y-0.5" data-testid="season-table-parse-errors">
              {parseErrors.map((item, index) => <li key={index}>{item.line ? `Zeile ${item.line}: ` : ""}{item.message}</li>)}
            </ul>
          )}
          {error && <p className="border border-warn/40 bg-warn/10 rounded-sm px-3 py-2 tls-type-small text-white/85" role="alert" data-testid="season-table-error">{error}</p>}
          {parsed && parsed.columns.length > 0 && <ColumnKinds parsed={parsed} kinds={kinds} onKind={changeKind} />}
          {preview && (
            <div className="space-y-5" data-testid="season-table-preview">
              <p className="tls-type-body text-white/75 tabular-nums" data-testid="season-table-summary">
                {preview.summary.rows} {people} · {preview.summary.mapped} von {preview.summary.columns} Runden zugeordnet
                {preview.summary.unclear ? ` · ${preview.summary.unclear} orange` : ""}{preview.summary.errors ? ` · ${preview.summary.errors} mit Fehler` : ""}
              </p>
              <ol className="divide-y divide-white/5 border-y border-white/10">
                {columns.map((column) => (
                  <ColumnItem key={column.index} people={people} column={column} rounds={preview.rounds || []} roundId={roundIds[rounds[column.index]] === "" ? "__skip" : roundIds[rounds[column.index]]}
                    picked={picked.includes(column.index)} onPick={togglePick} onRound={(value) => changeRound(column.index, value)} />
                ))}
              </ol>
              {cells.length > 0 && (
                <UnclearList cells={cells} decisions={decisions} onDecide={decide} busy={Boolean(busy)}
                  onProposals={() => setDecisions((current) => mergeDecisions(current, proposalDecisions(cells).map((item) => [cellKey(item), item])))}
                  onOrganizer={() => setDecisions((current) => mergeDecisions(current, organizerDecisions(cells).map((item) => [cellKey(item), item])))} />
              )}
              <TotalsTable totals={preview.totals} error={preview.totals_error} people={people} />
              {unknown.length > 0 && (
                <p className="tls-type-body text-white/70" data-testid="season-table-unknown">
                  {unknown.length} {unknown.length === 1 ? "Name ist" : "Namen sind"} neu in der Saison – beim Übernehmen werden sie offene Teilnehmer, danach ordnest du sie zu.
                </p>
              )}
              <div className="flex flex-wrap items-center gap-3">
                <button type="button" onClick={apply} disabled={!picked.length || Boolean(busy) || imageMarks.length > 0} data-testid="season-table-apply"
                  className="tls-btn tls-btn--primary px-4 py-2 rounded-sm tls-type-label disabled:opacity-50">
                  {busy === "apply" ? "Übernimmt …" : `Übernehmen (${picked.length})`}
                </button>
                {tableFile && <PendingOriginal target={lastTableRound(columns)} onDrop={() => setTableFile(null)} testId="season-table-original" />}
                <span className="tls-type-small text-white/50">Ergebnisse kommen als Entwurf. Vorhandenes wird nur ersetzt, wenn du es anhakst – ein veröffentlichtes Ergebnis bekommt einen Entwurf daneben. Runden mit orangen Zellen kommen nach dem Klären dazu.</span>
              </div>
            </div>
          )}
        </div>
      )}
      {unknownOpen && <UnknownNamesSheet series={series} onClose={() => setUnknownOpen(false)} onChanged={onChanged} />}
    </section>
  );
}
