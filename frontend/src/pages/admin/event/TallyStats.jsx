import { useEffect, useState } from "react";
import { Download } from "lucide-react";
import { toast } from "sonner";
import { api } from "@/lib/api";
import { formatWhen } from "@/lib/datetime";
import { euro, tallyError } from "@/lib/eventTally";

// Statistik der Getränke-Strichliste (#2633, Entscheidung 30.11.) - nur für die Kasse (Bereich Finanzen). Der Server
// prüft das Recht; die Seite zeigt den Teil nur, wenn die Person Finanzen hat. Zurückgenommene Striche zählen nicht,
// geschwärzte Namen kommen geschwärzt vom Server. Keine Rangliste: Personen stehen nach Namen.

async function saveCsv(path, params, name) {
  try {
    const { data: file } = await api.get(path, { params, responseType: "blob" });
    const url = URL.createObjectURL(file);
    const link = document.createElement("a");
    link.href = url;
    link.download = name;
    document.body.appendChild(link);
    link.click();
    link.remove();
    URL.revokeObjectURL(url);
  } catch (err) {
    toast.error(tallyError(err, "Die CSV konnte nicht erstellt werden."));
  }
}

function CsvButton({ onClick, label, testId }) {
  return (
    <button type="button" onClick={onClick} data-testid={testId}
      className="tls-btn tls-btn--quiet min-h-11 inline-flex items-center gap-2 px-3 rounded-sm tls-type-label">
      <Download className="w-4 h-4" aria-hidden="true" /> {label}
    </button>
  );
}

function Bar({ value, max }) {
  const width = max > 0 ? Math.max(Math.round((value / max) * 100), value > 0 ? 2 : 0) : 0;
  return (
    <span className="block h-2 rounded-sm bg-white/10" aria-hidden="true">
      <span className="block h-2 rounded-sm bg-event" style={{ width: `${width}%` }} />
    </span>
  );
}

function Figure({ label, value, testId }) {
  return (
    <div className="border border-white/10 rounded-sm px-3 py-2" data-testid={testId}>
      <span className="block tls-type-small text-quiet">{label}</span>
      <span className="block tls-type-card tls-type-num">{value}</span>
    </div>
  );
}

function useStats(path) {
  const [data, setData] = useState(null);
  const [failed, setFailed] = useState("");
  useEffect(() => {
    let alive = true;
    setData(null);
    setFailed("");
    api.get(path).then(({ data: body }) => { if (alive) setData(body); })
      .catch((err) => { if (alive) setFailed(tallyError(err, "Die Statistik konnte nicht geladen werden.")); });
    return () => { alive = false; };
  }, [path]);
  return { data, failed };
}

export function TallyStats({ eventId }) {
  const base = `/admin/events/${encodeURIComponent(eventId)}/tally/stats`;
  const { data, failed } = useStats(base);
  if (failed) return <p className="tls-type-small text-warn" data-testid="tally-stats-failed">{failed}</p>;
  if (!data) return <p className="tls-type-small text-white/60">Lade die Statistik …</p>;
  const totals = data.totals || {};
  const drinks = Array.isArray(data.drinks) ? data.drinks : [];
  const hours = Array.isArray(data.hours) ? data.hours : [];
  const people = Array.isArray(data.people) ? data.people : [];
  const maxDrink = Math.max(0, ...drinks.map((drink) => drink.count));
  const maxHour = Math.max(0, ...hours.map((hour) => hour.count));
  const download = (view) => saveCsv(`${base}/export`, { view }, `strichliste-statistik-${view}.csv`);

  return (
    <section className="space-y-5" data-testid="tally-stats" aria-labelledby="tally-stats-title">
      <div className="space-y-1">
        <h3 id="tally-stats-title" className="tls-type-section">Statistik für die Kasse</h3>
        <p className="tls-type-small text-quiet">Nur für Finanzen. Zurückgenommene Striche zählen nicht, sie bleiben im Protokoll.</p>
      </div>
      {!totals.marks ? (
        <p className="tls-type-small text-white/60" data-testid="tally-stats-empty">Noch keine Striche – die Statistik füllt sich mit dem ersten Strich.</p>
      ) : (
        <>
          <div className="grid gap-2 grid-cols-2 sm:grid-cols-4">
            <Figure label="Striche" value={totals.marks} testId="tally-stats-marks" />
            <Figure label="Gäste mit Strichen" value={totals.guests} testId="tally-stats-guests" />
            <Figure label="Summe" value={euro(totals.total_cents)} testId="tally-stats-total" />
            <Figure label="Meiste Striche" value={totals.peak_label ? `${totals.peak_label} (${totals.peak_count})` : "–"} testId="tally-stats-peak" />
          </div>
          {totals.payments || totals.payments_revoked ? (
            // Zahlungen als eigene Zeilen (#2633, Teil 3): wie oft kassiert, wer in mehreren Teilen bezahlt hat, Stornos.
            <p className="tls-type-small text-white/85" data-testid="tally-stats-payments">
              Bezahlt <span className="tls-type-num">{euro(totals.paid_cents)}</span> in {totals.payments} {totals.payments === 1 ? "Zahlung" : "Zahlungen"}
              {totals.split_payers ? ` · ${totals.split_payers} ${totals.split_payers === 1 ? "Person" : "Personen"} in mehreren Teilen` : ""}
              {totals.payments_revoked ? ` · ${totals.payments_revoked} storniert` : ""}
            </p>
          ) : null}
          {totals.revoked ? (
            <p className="tls-type-small text-quiet" data-testid="tally-stats-revoked">
              {totals.revoked} {totals.revoked === 1 ? "Strich zurückgenommen" : "Striche zurückgenommen"} – nicht mitgezählt.
            </p>
          ) : null}

          <div className="space-y-2">
            <h4 className="tls-type-card">Verbrauch je Getränk</h4>
            <ul className="space-y-2" data-testid="tally-stats-drinks">
              {drinks.map((drink) => (
                <li key={drink.id} className="grid gap-1">
                  <span className="flex flex-wrap justify-between gap-2 tls-type-small">
                    <span className="wrap-break-word">{drink.name}</span>
                    <span className="tls-type-num text-white/85">{drink.count} · {euro(drink.total_cents)}</span>
                  </span>
                  <Bar value={drink.count} max={maxDrink} />
                </li>
              ))}
            </ul>
          </div>

          <div className="space-y-2">
            <h4 className="tls-type-card">Verlauf über den Abend</h4>
            <p className="tls-type-small text-quiet">Striche je Stunde, Wiener Zeit.</p>
            <ul className="space-y-1" data-testid="tally-stats-hours">
              {hours.map((hour, index) => (
                <li key={hour.start} className="space-y-1">
                  {/* Über Mitternacht: der Tag als Zwischenzeile, sobald er wechselt (Text vom Server, Wiener Tag). */}
                  {hour.day && hour.day !== hours[index - 1]?.day ? <span className="block tls-type-label text-quiet pt-1">{hour.day}</span> : null}
                  <span className="grid grid-cols-[3.5rem_minmax(0,1fr)_2.5rem] items-center gap-2 tls-type-small">
                    <span className="tls-type-num text-white/85">{hour.label}</span>
                    <Bar value={hour.count} max={maxHour} />
                    <span className="tls-type-num text-right">{hour.count}</span>
                  </span>
                </li>
              ))}
            </ul>
          </div>

          <div className="space-y-2">
            <h4 className="tls-type-card">Je Person und Getränk</h4>
            <div className="tls-swipe border border-white/10 rounded-sm">
              <table className="w-full tls-type-small" data-testid="tally-stats-people">
                <thead className="text-quiet">
                  <tr className="border-b border-white/10">
                    <th scope="col" className="text-left px-3 py-2">Name</th>
                    {drinks.map((drink) => <th key={drink.id} scope="col" className="text-right px-3 py-2 whitespace-nowrap">{drink.name}</th>)}
                    <th scope="col" className="text-right px-3 py-2">Striche</th>
                    <th scope="col" className="text-right px-3 py-2">Summe</th>
                  </tr>
                </thead>
                <tbody>
                  {people.map((row) => (
                    <tr key={row.key} className="border-b border-white/5 last:border-b-0" data-testid={`tally-stats-person-${row.key}`}>
                      <th scope="row" className={`text-left font-normal px-3 py-2 ${row.redacted ? "text-quiet italic" : ""}`}>
                        {row.name}{row.tag ? <span className="text-quiet"> ({row.tag})</span> : null}
                        {row.kind_label && row.kind !== "user" && !row.tag ? <span className="block text-quiet">{row.kind_label}</span> : null}
                      </th>
                      {drinks.map((drink) => <td key={drink.id} className="text-right px-3 py-2 tls-type-num">{row.drinks?.[drink.id] || "–"}</td>)}
                      <td className="text-right px-3 py-2 tls-type-num">{row.count}</td>
                      <td className="text-right px-3 py-2 tls-type-num whitespace-nowrap">{euro(row.total_cents)}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </div>
        </>
      )}
      <div className="flex flex-wrap gap-2">
        <CsvButton onClick={() => download("people")} label="CSV je Person" testId="tally-stats-export-people" />
        <CsvButton onClick={() => download("hours")} label="CSV je Stunde" testId="tally-stats-export-hours" />
        <CsvButton onClick={() => download("drinks")} label="CSV Verbrauch" testId="tally-stats-export-drinks" />
      </div>
    </section>
  );
}

export function TallyCompare() {
  const { data, failed } = useStats("/admin/tallies/stats");
  if (failed) return <p className="tls-type-small text-warn" data-testid="tally-compare-failed">{failed}</p>;
  if (!data) return null;
  const events = Array.isArray(data.events) ? data.events : [];
  // Die meistgetrunkenen Getränke als Spalten - der Rest steht in der CSV.
  const drinks = (Array.isArray(data.drinks) ? data.drinks : []).slice(0, 4);
  if (!events.length) return null;
  return (
    <section className="space-y-3" data-testid="tally-compare" aria-labelledby="tally-compare-title">
      <div className="space-y-1">
        <h2 id="tally-compare-title" className="tls-type-section">Vergleich zwischen Events</h2>
        <p className="tls-type-small text-quiet">Nur für Finanzen – Grundlage für den Einkauf. Zurückgenommene Striche zählen nicht.</p>
      </div>
      <div className="tls-swipe border border-white/10 rounded-sm">
        <table className="w-full tls-type-small" data-testid="tally-compare-table">
          <thead className="text-quiet">
            <tr className="border-b border-white/10">
              <th scope="col" className="text-left px-3 py-2">Event</th>
              <th scope="col" className="text-right px-3 py-2">Gäste</th>
              <th scope="col" className="text-right px-3 py-2">Striche</th>
              <th scope="col" className="text-right px-3 py-2 whitespace-nowrap">je Gast</th>
              <th scope="col" className="text-right px-3 py-2">Summe</th>
              {drinks.map((drink) => <th key={drink.id} scope="col" className="text-right px-3 py-2 whitespace-nowrap">{drink.name}</th>)}
            </tr>
          </thead>
          <tbody>
            {events.map((row) => (
              <tr key={row.id} className="border-b border-white/5 last:border-b-0" data-testid={`tally-compare-row-${row.id}`}>
                <th scope="row" className="text-left font-normal px-3 py-2">
                  <span className="block wrap-break-word">{row.name}</span>
                  <span className="block text-quiet">{formatWhen(row.start_date, { fallback: "ohne Termin" })}</span>
                </th>
                <td className="text-right px-3 py-2 tls-type-num">{row.guests}</td>
                <td className="text-right px-3 py-2 tls-type-num">{row.marks}</td>
                <td className="text-right px-3 py-2 tls-type-num">{String(row.per_guest ?? 0).replace(".", ",")}</td>
                <td className="text-right px-3 py-2 tls-type-num whitespace-nowrap">{euro(row.total_cents)}</td>
                {drinks.map((drink) => <td key={drink.id} className="text-right px-3 py-2 tls-type-num">{row.drinks?.[drink.id] || 0}</td>)}
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      <CsvButton onClick={() => saveCsv("/admin/tallies/stats/export", undefined, "strichlisten-vergleich.csv")} label="CSV Vergleich" testId="tally-compare-export" />
    </section>
  );
}

export default TallyStats;
