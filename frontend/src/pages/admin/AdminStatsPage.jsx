import { useCallback, useEffect, useState } from "react";
import { Download, RefreshCw } from "lucide-react";
import { api, formatRequestError } from "@/lib/api";
import { AdminLayout } from "@/components/tls/AdminLayout";
import { SkeletonTable } from "@/components/tls/Skeleton";
import { ShortCaps } from "@/components/tls/ShortCaps";
import { formatWhen } from "@/lib/datetime";
import { RANGE_PRESETS, clickRate, formatCount, formatPercent, formatPosition, presetRange, sourceState } from "@/lib/clubStats";

// Statistik (#3090, Teil 1): eigene Zahlen, Sponsoren-Reichweite, Uptime Kuma und Search Console an einem Ort. Nur
// Summen, keine Namen. Fehlt eine Quelle, steht das da - statt still einer Null.

const TONE = { ok: "border-ok/40 text-ok", warn: "border-warn/40 text-warn", quiet: "border-white/15 text-white/55" };

function Tile({ label, testId, children, hint }) {
  return (
    <div className="border border-white/10 rounded-sm bg-[#121212] p-4" data-testid={testId}>
      <div className="tls-type-section text-white">{children}</div>
      <div className="tls-type-label text-white/45 mt-1">{label}</div>
      {hint && <div className="tls-type-small text-white/40 mt-1">{hint}</div>}
    </div>
  );
}

function Section({ title, status, testId, children }) {
  const state = status ? sourceState(status) : null;
  return (
    <section className="mt-8" data-testid={testId}>
      <div className="flex flex-wrap items-center gap-2 mb-3">
        <h2 className="tls-type-subtitle">{title}</h2>
        {state && <span className={`border rounded-sm px-2 py-0.5 tls-type-label ${TONE[state.tone]}`} data-testid={`${testId}-state`}>{state.label}</span>}
        {status?.ok_at && <span className="tls-type-small text-white/40">Zuletzt abgeholt {formatWhen(status.ok_at)}</span>}
      </div>
      {children}
    </section>
  );
}

function Missing({ testId, children }) {
  return (
    <div className="border border-dashed border-white/15 rounded-sm p-4 tls-type-small text-white/60" data-testid={testId}>{children}</div>
  );
}

function SourceProblem({ status, testId, setup }) {
  if (status?.state === "error") {
    return <div className="mb-3 border border-warn/40 bg-warn/10 rounded-sm p-3 tls-type-small" data-testid={`${testId}-error`}>Letzter Abruf fehlgeschlagen: {status.message || "unbekannter Grund"}. Bereits gesammelte Tage bleiben sichtbar.</div>;
  }
  if (!status || status.state === "missing") return <Missing testId={`${testId}-missing`}>{setup}</Missing>;
  return null;
}

export default function AdminStatsPage() {
  const [range, setRange] = useState(() => presetRange("30"));
  const [preset, setPreset] = useState("30");
  const [data, setData] = useState(null);
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  const [notice, setNotice] = useState("");

  const load = useCallback(() => {
    setError("");
    api.get("/admin/statistik", { params: range }).then(({ data: next }) => setData(next))
      .catch((err) => setError(formatRequestError(err, "Die Statistik konnte nicht geladen werden.")));
  }, [range]);
  useEffect(() => { load(); }, [load]);

  const refresh = () => {
    setBusy(true);
    setNotice("");
    api.post("/admin/statistik/abrufen").then(() => { setNotice("Externe Quellen neu abgeholt."); load(); })
      .catch((err) => setNotice(formatRequestError(err, "Abruf fehlgeschlagen.")))
      .finally(() => setBusy(false));
  };

  const pick = (key) => { setPreset(key); setRange(presetRange(key)); };
  const setDay = (field) => (event) => { if (event.target.value) { setPreset(""); setRange((prev) => ({ ...prev, [field]: event.target.value })); } };

  const own = data?.own;
  const sponsors = data?.sponsors;
  const uptime = data?.uptime_kuma;
  const search = data?.search_console;
  const uptimeAverage = uptime?.monitors?.length ? uptime.monitors.reduce((sum, row) => sum + row.uptime, 0) / uptime.monitors.length : null;
  const exportHref = `/api/admin/statistik/export.csv?von=${encodeURIComponent(range.von)}&bis=${encodeURIComponent(range.bis)}`;

  return (
    <AdminLayout>
      <span className="tls-type-label text-brand">Übersicht</span>
      <h1 className="tls-type-title mt-1"><ShortCaps>Statistik</ShortCaps></h1>
      <p className="mt-2 mb-5 tls-type-body text-white/60 max-w-2xl">Zahlen aus der eigenen Datenbank, die Reichweite der Sponsoren, die Verfügbarkeit aus Uptime Kuma und die Google-Suche an einem Ort. Nur Summen, keine Namen. Externe Quellen werden jeden Morgen abgeholt.</p>

      <div className="flex flex-wrap items-end gap-2 mb-5" data-testid="stats-range">
        <div className="flex gap-1" role="group" aria-label="Zeitraum">
          {RANGE_PRESETS.map((item) => (
            <button key={item.key} type="button" aria-pressed={preset === item.key} onClick={() => pick(item.key)} data-testid={`stats-preset-${item.key}`}
              className={`px-3 py-2 border rounded-sm tls-type-label ${preset === item.key ? "border-brand text-brand bg-brand/10" : "border-white/15 text-white/55 hover:text-white"}`}>
              {item.label}
            </button>
          ))}
        </div>
        <label className="tls-type-label text-white/55 flex flex-col gap-1">Von
          <input type="date" value={range.von} max={range.bis} onChange={setDay("von")} data-testid="stats-from" className="bg-[#121212] border border-white/15 rounded-sm px-2 py-1.5 text-white" />
        </label>
        <label className="tls-type-label text-white/55 flex flex-col gap-1">Bis
          <input type="date" value={range.bis} min={range.von} onChange={setDay("bis")} data-testid="stats-to" className="bg-[#121212] border border-white/15 rounded-sm px-2 py-1.5 text-white" />
        </label>
        <div className="flex gap-2 sm:ml-auto">
          <a href={exportHref} className="tls-btn tls-btn--quiet" data-testid="stats-export"><Download className="w-4 h-4" aria-hidden="true" /> CSV</a>
          <button type="button" className="tls-btn tls-btn--secondary" onClick={refresh} disabled={busy} data-testid="stats-refresh">
            <RefreshCw className={`w-4 h-4 ${busy ? "animate-spin" : ""}`} aria-hidden="true" /> Jetzt abrufen
          </button>
        </div>
      </div>
      {notice && <div className="mb-4 tls-type-small text-white/60" role="status" data-testid="stats-notice">{notice}</div>}

      {error && <div className="mb-4 border border-warn/40 bg-warn/10 rounded-sm p-3 tls-type-small" data-testid="stats-error">{error}</div>}
      {!data && !error && <SkeletonTable rows={4} columns={4} label="Lade Statistik" />}

      {data && (
        <>
          <section data-testid="stats-board">
            <h2 className="tls-type-subtitle mb-3">Auf einen Blick</h2>
            <div className="grid gap-3 grid-cols-2 lg:grid-cols-4">
              <Tile label="Mitglieder" testId="stats-members" hint={`${formatCount(own.members_new)} neu im Zeitraum`}>{formatCount(own.members_active)}</Tile>
              <Tile label="Neue Konten" testId="stats-accounts-new" hint={`${formatCount(own.accounts_total)} aktive Konten`}>{formatCount(own.accounts_new)}</Tile>
              <Tile label="Turniere" testId="stats-tournaments" hint={`${formatCount(own.tournament_registrations)} Anmeldungen dazu`}>{formatCount(own.tournaments)}</Tile>
              <Tile label="App im Zeitraum geöffnet" testId="stats-app-active" hint={`${formatCount(own.app_devices)} Geräte mit Push`}>{formatCount(own.app_devices_active)}</Tile>
              <Tile label="Sponsoren-Anzeigen" testId="stats-sponsor-views">{formatCount(sponsors.views)}</Tile>
              <Tile label="Sponsoren-Klicks" testId="stats-sponsor-clicks" hint={sponsors.views ? `Klickrate ${formatPercent(clickRate(sponsors.clicks, sponsors.views))}` : null}>{formatCount(sponsors.clicks)}</Tile>
              <Tile label="Verfügbarkeit" testId="stats-uptime">{uptimeAverage == null ? "–" : formatPercent(uptimeAverage, 2)}</Tile>
              <Tile label="Klicks aus der Google-Suche" testId="stats-search-clicks">{search.status?.state === "ok" || search.summary.impressions ? formatCount(search.summary.clicks) : "–"}</Tile>
            </div>
          </section>

          <Section title="Eigene Zahlen" testId="stats-own">
            <div className="grid gap-3 grid-cols-2 lg:grid-cols-4">
              <Tile label="Neue Anmeldungen" testId="stats-registrations-new" hint="An Turnieren, ohne Liga-Staffeln">{formatCount(own.registrations_new)}</Tile>
              <Tile label="Personen mit App" testId="stats-app-users">{formatCount(own.app_users)}</Tile>
              {Object.entries(own.app_by_platform || {}).map(([platform, count]) => (
                <Tile key={platform} label={`Geräte ${platform === "ios" ? "iPhone" : platform === "android" ? "Android" : platform}`} testId={`stats-app-${platform}`}>{formatCount(count)}</Tile>
              ))}
            </div>
            <p className="tls-type-small text-white/40 mt-2">Die App zählt nur, wenn Benachrichtigungen erlaubt sind: Sie meldet ihr Gerät bei jedem Öffnen. Mitglieder: aktiv und Ehrenmitglieder; neu heißt Beginn auf den Tag genau im Zeitraum.</p>
          </Section>

          <Section title="Sponsoren" testId="stats-sponsors">
            {sponsors.views + sponsors.clicks === 0 ? (
              <Missing testId="stats-sponsors-empty">Im Zeitraum keine Anzeigen und Klicks gezählt.</Missing>
            ) : (
              <div className="grid gap-4 lg:grid-cols-2">
                <StatTable caption="Je Stelle" testId="stats-sponsors-places" head={["Stelle", "Anzeigen", "Klicks"]}
                  rows={sponsors.by_source.map((row) => [row.label, formatCount(row.views), formatCount(row.clicks)])} />
                <StatTable caption="Stärkste Sponsoren" testId="stats-sponsors-top" head={["Sponsor", "Anzeigen", "Klicks"]}
                  rows={sponsors.top.map((row) => [row.name, formatCount(row.views), formatCount(row.clicks)])} />
              </div>
            )}
            <p className="tls-type-small text-white/40 mt-2">Gezählt wird ohne Cookie und ohne IP-Adresse. Anzeigen nur an Stellen, an denen das Logo fest steht. Einzelne Sponsoren mit Bericht: Verwaltung → Sponsoren.</p>
          </Section>

          <Section title="Uptime Kuma" status={uptime.status} testId="stats-kuma">
            <SourceProblem status={uptime.status} testId="stats-kuma" setup={<>Noch nicht eingerichtet. Am Server in der <code>.env</code> <code>STATS_UPTIME_KUMA_URL</code> und <code>STATS_UPTIME_KUMA_SLUG</code> (öffentliche Statusseite) eintragen – Anleitung im Handbuch (Verwaltung, Abschnitt Statistik).</>} />
            {(uptime.monitors.length > 0 || uptime.status?.detail?.monitors?.length > 0) && (
              <StatTable caption="Dienste" testId="stats-kuma-monitors" head={["Dienst", "Gerade", "Schnitt im Zeitraum"]}
                rows={mergeMonitors(uptime).map((row) => [row.monitor, row.up == null ? "–" : row.up ? "erreichbar" : "gestört", row.uptime == null ? "–" : formatPercent(row.uptime, 2)])} />
            )}
          </Section>

          <Section title="Google Search Console" status={search.status} testId="stats-search">
            <SourceProblem status={search.status} testId="stats-search" setup={<>Noch nicht eingerichtet. Ein Google-Dienstkonto bekommt in der Search Console Leserecht; dann am Server <code>STATS_SEARCH_CONSOLE_SITE</code> und <code>STATS_SEARCH_CONSOLE_CREDENTIALS</code> eintragen – Anleitung im Handbuch (Verwaltung, Abschnitt Statistik).</>} />
            {(search.summary.impressions > 0 || search.status?.state === "ok") && (
              <>
                <div className="grid gap-3 grid-cols-2 lg:grid-cols-4">
                  <Tile label="Klicks" testId="stats-search-sum-clicks">{formatCount(search.summary.clicks)}</Tile>
                  <Tile label="Impressionen" testId="stats-search-impressions">{formatCount(search.summary.impressions)}</Tile>
                  <Tile label="Klickrate" testId="stats-search-ctr">{formatPercent(search.summary.ctr)}</Tile>
                  <Tile label="Mittlere Position" testId="stats-search-position">{formatPosition(search.summary.position)}</Tile>
                </div>
                {search.status?.detail?.top_queries?.length > 0 && (
                  <div className="mt-4">
                    <StatTable caption="Häufigste Suchbegriffe (letzte 28 Tage)" testId="stats-search-queries" head={["Suchbegriff", "Klicks", "Impressionen"]}
                      rows={search.status.detail.top_queries.map((row) => [row.query, formatCount(row.clicks), formatCount(row.impressions)])} />
                  </div>
                )}
                <p className="tls-type-small text-white/40 mt-2">Google meldet die Zahlen mit zwei bis drei Tagen Verzug.</p>
              </>
            )}
          </Section>
        </>
      )}
    </AdminLayout>
  );
}

/** Aktueller Stand der Dienste (letzter Abruf) und Schnitt im Zeitraum in einer Zeile je Dienst. */
function mergeMonitors(uptime) {
  const rows = new Map();
  for (const row of uptime.status?.detail?.monitors || []) rows.set(row.monitor, { monitor: row.monitor, up: row.up, uptime: null });
  for (const row of uptime.monitors || []) rows.set(row.monitor, { up: null, ...rows.get(row.monitor), monitor: row.monitor, uptime: row.uptime });
  return [...rows.values()].sort((a, b) => a.monitor.localeCompare(b.monitor, "de"));
}

function StatTable({ caption, head, rows, testId }) {
  return (
    <div className="border border-white/10 bg-[#121212] rounded-sm overflow-x-auto">
      <table className="w-full tls-type-small" data-testid={testId}>
        <caption className="text-left tls-type-label text-white/55 px-3 pt-3 pb-1">{caption}</caption>
        <thead>
          <tr className="text-white/45">
            {head.map((label, index) => <th key={label} scope="col" className={`px-3 py-2 font-normal ${index ? "text-right" : "text-left"}`}>{label}</th>)}
          </tr>
        </thead>
        <tbody className="divide-y divide-white/5">
          {rows.map((cells, row) => (
            <tr key={row}>
              {cells.map((cell, index) => <td key={index} className={`px-3 py-2 ${index ? "text-right tabular-nums" : "tls-wrap"}`}>{cell}</td>)}
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}
