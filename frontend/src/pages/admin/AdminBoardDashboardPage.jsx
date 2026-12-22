import { useCallback, useEffect, useState } from "react";
import { Download } from "lucide-react";
import { api, formatRequestError } from "@/lib/api";
import { AdminLayout } from "@/components/tls/AdminLayout";
import { SkeletonTable } from "@/components/tls/Skeleton";
import { ShortCaps } from "@/components/tls/ShortCaps";
import { CountUp } from "@/components/tls/motion";
import { TrendCard } from "@/components/tls/board/TrendCard";
import { formatCount } from "@/lib/countUp";
import { deltaText, formatEuro, formatHours } from "@/lib/boardDashboard";

// Vorstands-Dashboard (#1694): die Entwicklung des Vereins auf einen Blick - Mitglieder, aktive Mitglieder, Event-Besuche,
// Turnier-Teilnahmen, Helferstunden, Einnahmen und Ausgaben aus Dolibarr - und der Jahresbericht als PDF auf Knopfdruck.
// Nur Summen, keine Personen; nur für den Bereich Vereinsverwaltung (der Vorstand hat ihn von selbst). Die Zahlen rechnet
// backend/services/board_dashboard.py bei jedem Abruf; gespeichert wird nichts.

const FIELD = "bg-[#121212] border border-white/15 rounded-sm px-2 py-1.5 text-white";

async function download(year, fallback, setError) {
  try {
    const { data: file } = await api.get("/admin/vorstand/jahresbericht.pdf", { params: { jahr: year }, responseType: "blob" });
    const url = URL.createObjectURL(file);
    const link = document.createElement("a");
    link.href = url;
    link.download = fallback;
    document.body.appendChild(link);
    link.click();
    link.remove();
    URL.revokeObjectURL(url);
  } catch (err) {
    setError(formatRequestError(err, "Das PDF konnte nicht erstellt werden."));
  }
}

function Preview({ year }) {
  const [src, setSrc] = useState("");
  const [failed, setFailed] = useState(false);
  useEffect(() => {
    let url = "";
    let alive = true;
    setFailed(false);
    setSrc("");
    api.get("/admin/vorstand/jahresbericht/vorschau.png", { params: { jahr: year }, responseType: "blob" })
      .then(({ data }) => { if (alive) { url = URL.createObjectURL(data); setSrc(url); } })
      .catch(() => { if (alive) setFailed(true); });
    return () => { alive = false; if (url) URL.revokeObjectURL(url); };
  }, [year]);
  if (failed) return <div className="border border-dashed border-white/15 rounded-sm p-4 tls-type-small text-white/60" data-testid="vorstand-preview-error">Die Vorschau ließ sich nicht laden.</div>;
  if (!src) return <div className="aspect-[210/297] w-full bg-white/5 rounded-sm motion-safe:animate-pulse" data-testid="vorstand-preview-loading" />;
  return <img src={src} width={1240} height={1754} alt="Vorschau der ersten Seite des Jahresberichts" className="block w-full h-auto rounded-sm border border-white/10 bg-white" data-testid="vorstand-preview" />;
}

function Tile({ label, value, format = formatCount, note = "", testId, index = 0 }) {
  const empty = value === null || value === undefined;
  return (
    <div className="min-w-0 border border-white/10 rounded-sm bg-[#121212] p-3" data-testid={testId}>
      <div className="tls-type-title text-white tabular-nums tls-wrap">
        {/* Eine Null zählt nicht hoch, und CountUp schriebe sie ohne `format` („0“) - darum steht sie als fertiger Text („0,00 €“). */}
        {empty ? "–" : <CountUp value={Number(value) ? Number(value) : format(0)} format={format} delay={index * 25} />}
      </div>
      <div className="tls-type-label text-white/55 mt-1">{label}</div>
      {note && <div className="tls-type-small text-quiet mt-0.5">{note}</div>}
    </div>
  );
}

const signed = (cents) => formatEuro(cents, { sign: true });

export default function AdminBoardDashboardPage() {
  const [year, setYear] = useState(null);
  const [view, setView] = useState(null);
  const [error, setError] = useState("");

  const load = useCallback((wanted) => {
    setError("");
    api.get("/admin/vorstand", { params: wanted ? { jahr: wanted } : {} })
      .then(({ data }) => { setView(data); setYear(data.year); })
      .catch((err) => setError(formatRequestError(err, "Das Dashboard konnte nicht geladen werden.")));
  }, []);
  useEffect(() => { load(null); }, [load]);

  const pickYear = (event) => {
    setView(null);
    load(Number(event.target.value));
  };

  const tiles = view?.tiles || {};
  const trend = view?.trend || [];
  const finance = view?.finance || {};
  const money = finance.years || [];

  return (
    <AdminLayout>
      <span className="tls-type-label text-brand">Übersicht</span>
      <h1 className="tls-type-title mt-1"><ShortCaps>Vorstands-Dashboard</ShortCaps></h1>
      <p className="mt-2 mb-5 tls-type-body text-white/60 max-w-2xl">Die Entwicklung des Vereins über fünf Jahre und der Jahresbericht für Hauptversammlung, Gemeinde und Förderanträge. Nur Summen, keine Personen.</p>

      <div className="flex flex-wrap items-end gap-2 mb-5" data-testid="vorstand-toolbar">
        <label className="tls-type-label text-white/55 flex flex-col gap-1">Jahr
          <select value={year ?? ""} onChange={pickYear} className={FIELD} data-testid="vorstand-year" disabled={!view}>
            {(view?.years || (year ? [year] : [])).map((item) => <option key={item} value={item}>{item}</option>)}
          </select>
        </label>
        <button type="button" className="tls-btn tls-btn--primary sm:ml-auto inline-flex items-center gap-2 px-4 py-2 rounded-sm font-bold uppercase tracking-wider tls-type-small disabled:opacity-50" disabled={!view} data-testid="vorstand-pdf"
          onClick={() => download(year, view?.filename || "jahresbericht.pdf", setError)}>
          <Download className="w-4 h-4" aria-hidden="true" /> Jahresbericht als PDF
        </button>
      </div>

      {error && <div className="mb-4 border border-warn/40 bg-warn/10 rounded-sm p-3 tls-type-small" role="alert" data-testid="vorstand-error">{error}</div>}
      {!view && !error && <SkeletonTable rows={4} columns={3} label="Lade das Dashboard" />}

      {view && (
        <div className="grid gap-6 xl:grid-cols-[minmax(0,1fr)_minmax(0,360px)]">
          <div className="min-w-0 space-y-6">
            <p className="tls-type-small text-white/45">{view.running ? `Laufendes Jahr, Stand ${view.stand}.` : `Jahr ${view.year}.`}</p>

            <section aria-labelledby="vorstand-members" data-testid="vorstand-tiles">
              <h2 id="vorstand-members" className="tls-type-subtitle mb-3">Mitglieder und Aktivität</h2>
              <div className="grid gap-3 grid-cols-2 lg:grid-cols-4">
                <Tile index={0} label="Mitglieder" value={tiles.members} note={deltaText(trend, "total") || (view.running ? `Stand ${view.stand}` : `am 31.12.${view.year}`)} testId="vorstand-tile-members" />
                <Tile index={1} label="Neue Mitglieder" value={tiles.members_new} note={`${formatCount(tiles.members_left || 0)} ausgetreten`} testId="vorstand-tile-new" />
                <Tile index={2} label="Aktiv dabei" value={tiles.active_members} note="Event, Turnier oder Dienst" testId="vorstand-tile-active" />
                <Tile index={3} label="Event-Besuche" value={tiles.visits} note={`bei ${formatCount(tiles.events || 0)} Events`} testId="vorstand-tile-visits" />
                <Tile index={4} label="Turnier-Teilnahmen" value={tiles.participations} note={`bei ${formatCount(tiles.tournaments || 0)} Turnieren`} testId="vorstand-tile-participations" />
                <Tile index={5} label="Helferstunden" value={tiles.hours} format={formatHours} note={`${formatCount(tiles.shifts || 0)} Dienste · ${formatCount(tiles.helpers || 0)} Personen`} testId="vorstand-tile-hours" />
              </div>
            </section>

            <section aria-labelledby="vorstand-money" data-testid="vorstand-finance">
              <h2 id="vorstand-money" className="tls-type-subtitle mb-1">Einnahmen und Ausgaben</h2>
              <p className="tls-type-small text-white/45 mb-3">Aus den Bankkonten in Dolibarr, ohne Umbuchungen zwischen eigenen Konten.</p>
              {finance.status !== "ok" && <div className="mb-3 border border-warn/40 bg-warn/10 rounded-sm p-3 tls-type-small" role="status" data-testid="vorstand-finance-note">{finance.text}</div>}
              {finance.status === "ok" && finance.text && <p className="mb-3 tls-type-small text-warn" role="status">{finance.text}</p>}
              {finance.status === "ok" && (
                <div className="grid gap-3 grid-cols-2 lg:grid-cols-3">
                  <Tile index={6} label="Einnahmen" value={tiles.income} format={formatEuro} testId="vorstand-tile-income" />
                  <Tile index={7} label="Ausgaben" value={tiles.expenses} format={formatEuro} testId="vorstand-tile-expenses" />
                  <Tile index={8} label="Ergebnis" value={tiles.balance} format={signed} testId="vorstand-tile-balance" />
                </div>
              )}
            </section>

            <section aria-labelledby="vorstand-trend" data-testid="vorstand-trend">
              <h2 id="vorstand-trend" className="tls-type-subtitle mb-3">Verlauf</h2>
              <div className="grid gap-3 sm:grid-cols-2">
                <TrendCard title="Mitglieder" rows={trend} field="total" testId="vorstand-curve-members" />
                <TrendCard title="Aktiv dabei" rows={trend} field="active_members" testId="vorstand-curve-active" />
                <TrendCard title="Event-Besuche" rows={trend} field="visits" testId="vorstand-curve-visits" />
                <TrendCard title="Turnier-Teilnahmen" rows={trend} field="participations" testId="vorstand-curve-participations" />
                <TrendCard title="Helferstunden" rows={trend} field="hours" format={formatHours} testId="vorstand-curve-hours" />
                {finance.status === "ok" && <TrendCard title="Einnahmen" rows={money} field="income" format={formatEuro} testId="vorstand-curve-income" />}
              </div>

              <div className="mt-4 tls-swipe border border-white/10 rounded-sm">
                <table className="w-full tls-type-small tabular-nums" data-testid="vorstand-table">
                  <caption className="sr-only">Verlauf als Tabelle</caption>
                  <thead className="text-white/55 text-left">
                    <tr>
                      <th scope="col" className="px-3 py-2">Jahr</th>
                      <th scope="col" className="px-3 py-2 text-right">Mitglieder</th>
                      <th scope="col" className="px-3 py-2 text-right">Neu</th>
                      <th scope="col" className="px-3 py-2 text-right">Aus</th>
                      <th scope="col" className="px-3 py-2 text-right">Aktiv</th>
                      <th scope="col" className="px-3 py-2 text-right">Besuche</th>
                      <th scope="col" className="px-3 py-2 text-right">Teilnahmen</th>
                      <th scope="col" className="px-3 py-2 text-right">Stunden</th>
                      {finance.status === "ok" && <th scope="col" className="px-3 py-2 text-right">Einnahmen</th>}
                      {finance.status === "ok" && <th scope="col" className="px-3 py-2 text-right">Ausgaben</th>}
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-white/5">
                    {[...trend].reverse().map((row) => {
                      const cash = money.find((item) => item.year === row.year);
                      return (
                        <tr key={row.year} data-testid={`vorstand-row-${row.year}`}>
                          <th scope="row" className="px-3 py-2 text-left font-normal text-white">{row.year}</th>
                          <td className="px-3 py-2 text-right">{formatCount(row.total)}</td>
                          <td className="px-3 py-2 text-right">{formatCount(row.new)}</td>
                          <td className="px-3 py-2 text-right">{formatCount(row.left)}</td>
                          <td className="px-3 py-2 text-right">{formatCount(row.active_members)}</td>
                          <td className="px-3 py-2 text-right">{formatCount(row.visits)}</td>
                          <td className="px-3 py-2 text-right">{formatCount(row.participations)}</td>
                          <td className="px-3 py-2 text-right">{formatHours(row.hours)}</td>
                          {finance.status === "ok" && <td className="px-3 py-2 text-right whitespace-nowrap">{formatEuro(cash?.income)}</td>}
                          {finance.status === "ok" && <td className="px-3 py-2 text-right whitespace-nowrap">{formatEuro(cash?.expenses)}</td>}
                        </tr>
                      );
                    })}
                  </tbody>
                </table>
              </div>
              {view.unknown_exit > 0 && (
                <p className="mt-2 tls-type-small text-quiet" data-testid="vorstand-unknown-exit">
                  {view.unknown_exit === 1 ? "1 ehemaliges Mitglied hat" : `${formatCount(view.unknown_exit)} ehemalige Mitglieder haben`} kein bekanntes Austrittsdatum und {view.unknown_exit === 1 ? "fehlt" : "fehlen"} im Verlauf.
                </p>
              )}
              {view.unknown_since > 0 && (
                <p className="mt-2 tls-type-small text-quiet" data-testid="vorstand-unknown-since">
                  {view.unknown_since === 1 ? "1 aktives Mitglied hat" : `${formatCount(view.unknown_since)} aktive Mitglieder haben`} kein bekanntes Eintrittsdatum und {view.unknown_since === 1 ? "zählt" : "zählen"} nur beim Stand heute, nicht im Verlauf.
                </p>
              )}
            </section>
          </div>

          <aside className="min-w-0 xl:sticky xl:top-4 self-start" data-testid="vorstand-preview-box">
            <h2 className="tls-type-subtitle mb-1">Jahresbericht</h2>
            <p className="tls-type-small text-white/45 mb-3">Die erste Seite des PDFs - genau das, was „Jahresbericht als PDF“ lädt.</p>
            <Preview year={year} />
          </aside>
        </div>
      )}
    </AdminLayout>
  );
}
