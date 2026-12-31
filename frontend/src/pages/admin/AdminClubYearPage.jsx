import { useCallback, useEffect, useState } from "react";
import { Link } from "react-router-dom";
import { Download, ExternalLink, MonitorPlay, Save } from "lucide-react";
import { api, formatRequestError } from "@/lib/api";
import { AdminLayout } from "@/components/tls/AdminLayout";
import { SkeletonTable } from "@/components/tls/Skeleton";
import { ShortCaps } from "@/components/tls/ShortCaps";
import { settingsBody, toggleHidden } from "@/lib/clubYear";

// Vereinsjahr in Zahlen (#1959): der Rückblick für die Generalversammlung. Jahr wählen, Abschnitte ein- und ausschalten, eigene
// Einleitung, auf Wunsch öffentlich. Ausgabe als PDF, als Beamer-Ansicht und als öffentliche Seite - alle aus demselben Dokument.
// Gespeichert wird nur die Auswahl je Jahr; die Zahlen rechnet jeder Abruf neu (services/club_year.py).
// Das PDF ist auch der Jahresbericht des Vorstands (#1694): Mit Vereinsverwaltung (`finance_pdf`) stehen darin Einnahmen und
// Ausgaben - ein Haken nimmt sie für einen Aushang heraus. Beamer und öffentliche Seite zeigen nie Geldbeträge.

const FIELD = "bg-[#121212] border border-white/15 rounded-sm px-2 py-1.5 text-white";
const INTRO_MAX = 600;

// Nur wer Vereinsverwaltung hat, bekommt die Geldbeträge überhaupt - der Server entscheidet, der Haken schaltet sie nur ab.
const pdfParams = (year, money) => (money ? { jahr: year } : { jahr: year, finanzen: 0 });

async function download(year, money, fallback, setError) {
  try {
    const { data: file } = await api.get("/admin/vereinsjahr/pdf", { params: pdfParams(year, money), responseType: "blob" });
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

function Preview({ year, version, money }) {
  const [src, setSrc] = useState("");
  const [failed, setFailed] = useState(false);
  useEffect(() => {
    let url = "";
    let alive = true;
    setFailed(false);
    setSrc("");
    api.get("/admin/vereinsjahr/vorschau.png", { params: pdfParams(year, money), responseType: "blob" })
      .then(({ data }) => { if (alive) { url = URL.createObjectURL(data); setSrc(url); } })
      .catch(() => { if (alive) setFailed(true); });
    return () => { alive = false; if (url) URL.revokeObjectURL(url); };
  }, [year, version, money]);
  if (failed) return <div className="border border-dashed border-white/15 rounded-sm p-4 tls-type-small text-white/60" data-testid="vereinsjahr-preview-error">Die Vorschau ließ sich nicht laden.</div>;
  if (!src) return <div className="aspect-[210/297] w-full bg-white/5 rounded-sm motion-safe:animate-pulse" data-testid="vereinsjahr-preview-loading" />;
  return <img src={src} width={1240} height={1754} alt="Vorschau der ersten PDF-Seite" className="block w-full h-auto rounded-sm border border-white/10 bg-white" data-testid="vereinsjahr-preview" />;
}

export default function AdminClubYearPage() {
  const [year, setYear] = useState(null);
  const [view, setView] = useState(null);
  const [settings, setSettings] = useState(null);
  const [error, setError] = useState("");
  const [notice, setNotice] = useState("");
  const [saving, setSaving] = useState(false);
  const [version, setVersion] = useState(0);
  const [money, setMoney] = useState(true);

  const load = useCallback((wanted, keepSettings = false) => {
    setError("");
    api.get("/admin/vereinsjahr", { params: wanted ? { jahr: wanted } : {} }).then(({ data }) => {
      setView(data);
      setYear(data.year);
      if (!keepSettings) setSettings(data.settings);
    }).catch((err) => setError(formatRequestError(err, "Der Rückblick konnte nicht geladen werden.")));
  }, []);
  useEffect(() => { load(null); }, [load]);

  const pickYear = (event) => {
    const next = Number(event.target.value);
    setNotice("");
    setView(null);
    setSettings(null);
    load(next);
  };
  const update = (patch) => { setSettings((prev) => ({ ...prev, ...patch })); setNotice(""); };
  const order = (view?.sections || []).map((row) => row.key);

  const save = () => {
    setSaving(true);
    setNotice("");
    api.put("/admin/vereinsjahr/einstellungen", settingsBody(settings), { params: { jahr: year } })
      .then(({ data }) => { setSettings(data.settings); setNotice("Gespeichert."); setVersion((v) => v + 1); load(year, true); })
      .catch((err) => setNotice(formatRequestError(err, "Speichern fehlgeschlagen.")))
      .finally(() => setSaving(false));
  };

  const hidden = new Set(settings?.hidden || []);
  const doc = view?.document;
  const savedPublic = Boolean(view?.settings?.public);

  return (
    <AdminLayout>
      <span className="tls-type-label text-brand">Übersicht</span>
      <h1 className="tls-type-title mt-1"><ShortCaps>Vereinsjahr</ShortCaps></h1>
      <p className="mt-2 mb-5 tls-type-body text-white/60 max-w-2xl">Der Rückblick für die Generalversammlung: die Zahlen eines Jahres als PDF, als Beamer-Ansicht und auf Wunsch als öffentliche Seite. Nur Summen, keine Personen. Abschnitte ohne Daten erscheinen nie.</p>

      <div className="flex flex-wrap items-end gap-2 mb-5" data-testid="vereinsjahr-toolbar">
        <label className="tls-type-label text-white/55 flex flex-col gap-1">Jahr
          <select value={year ?? ""} onChange={pickYear} className={FIELD} data-testid="vereinsjahr-year" disabled={!view}>
            {(view?.years || (year ? [year] : [])).map((item) => <option key={item} value={item}>{item}</option>)}
          </select>
        </label>
        <div className="flex flex-wrap gap-2 sm:ml-auto">
          <Link to={`/admin/vereinsjahr/beamer?jahr=${year ?? ""}`} target="_blank" rel="noopener" className="tls-btn tls-btn--secondary inline-flex items-center gap-2 px-4 py-2 rounded-sm font-bold uppercase tracking-wider tls-type-small" data-testid="vereinsjahr-beamer">
            <MonitorPlay className="w-4 h-4" aria-hidden="true" /> Beamer
          </Link>
          <button type="button" className="tls-btn tls-btn--primary inline-flex items-center gap-2 px-4 py-2 rounded-sm font-bold uppercase tracking-wider tls-type-small disabled:opacity-50" disabled={!doc} data-testid="vereinsjahr-pdf"
            onClick={() => download(year, Boolean(view?.finance_pdf) && money, doc?.filename || "vereinsjahr.pdf", setError)}>
            <Download className="w-4 h-4" aria-hidden="true" /> PDF laden
          </button>
        </div>
      </div>

      {error && <div className="mb-4 border border-warn/40 bg-warn/10 rounded-sm p-3 tls-type-small" role="alert" data-testid="vereinsjahr-error">{error}</div>}
      {!view && !error && <SkeletonTable rows={4} columns={2} label="Lade den Rückblick" />}

      {view && settings && (
        <div className="grid gap-6 lg:grid-cols-[minmax(0,1fr)_minmax(0,420px)]">
          <div className="min-w-0 space-y-6">
            <section data-testid="vereinsjahr-switches">
              <h2 className="tls-type-subtitle mb-1">Abschnitte</h2>
              <p className="tls-type-small text-white/45 mb-3">Abschnitte ohne Daten erscheinen nie – auch eingeschaltet nicht. Top-Inhalte zählt die Website nicht, darum fehlen sie.</p>
              <ul className="border border-white/10 rounded-sm divide-y divide-white/5 bg-[#121212]">
                {view.sections.map((row) => (
                  <li key={row.key} className="flex items-center gap-3 px-3 py-2.5">
                    <input type="checkbox" id={`vj-${row.key}`} checked={!hidden.has(row.key)} onChange={(e) => update({ hidden: toggleHidden(settings.hidden, row.key, e.target.checked, order) })}
                      className="shrink-0 accent-brand" data-testid={`vereinsjahr-key-${row.key}`} />
                    <label htmlFor={`vj-${row.key}`} className="min-w-0 flex-1 tls-type-small text-white/85 tls-wrap">{row.label}</label>
                    {!row.available && <span className="tls-type-label text-quiet" data-testid={`vereinsjahr-empty-${row.key}`}>keine Daten</span>}
                  </li>
                ))}
              </ul>
            </section>

            <section data-testid="vereinsjahr-texts">
              <h2 className="tls-type-subtitle mb-3">Einleitung</h2>
              <label className="tls-type-label text-white/55 flex flex-col gap-1">Eigener Text am Anfang (Absätze mit Zeilenumbruch)
                <textarea value={settings.intro} maxLength={INTRO_MAX} rows={4} onChange={(e) => update({ intro: e.target.value })} className={`${FIELD} tls-type-small`} data-testid="vereinsjahr-intro" />
              </label>
              <div className="tls-type-small text-quiet mt-1 text-right tabular-nums">{settings.intro.length} / {INTRO_MAX}</div>
            </section>

            <section data-testid="vereinsjahr-public">
              <h2 className="tls-type-subtitle mb-1">Öffentliche Seite</h2>
              <label className="flex items-start gap-3 tls-type-small text-white/85">
                <input type="checkbox" checked={Boolean(settings.public)} onChange={(e) => update({ public: e.target.checked })} className="mt-1 shrink-0 accent-brand" data-testid="vereinsjahr-public-toggle" />
                <span>Rückblick {year} öffentlich zeigen – unter <code className="text-white">/verein/jahr/{year}</code>, nicht in der Suche. Dieselben Abschnitte wie im PDF.</span>
              </label>
              {savedPublic && (
                <Link to={`/verein/jahr/${year}`} target="_blank" rel="noopener" className="tls-btn tls-btn--quiet inline-flex items-center gap-2 mt-2 px-3 py-2 rounded-sm tls-type-small" data-testid="vereinsjahr-public-link">
                  <ExternalLink className="w-4 h-4" aria-hidden="true" /> Öffentliche Seite ansehen
                </Link>
              )}
            </section>

            <div className="flex flex-wrap items-center gap-3">
              <button type="button" className="tls-btn tls-btn--primary inline-flex items-center gap-2 px-4 py-2 rounded-sm font-bold uppercase tracking-wider tls-type-small disabled:opacity-50" onClick={save} disabled={saving} data-testid="vereinsjahr-save">
                <Save className="w-4 h-4" aria-hidden="true" /> Speichern
              </button>
              {notice && <span className="tls-type-small text-white/60" role="status" data-testid="vereinsjahr-notice">{notice}</span>}
            </div>
          </div>

          <aside className="min-w-0 lg:sticky lg:top-4 self-start" data-testid="vereinsjahr-preview-box">
            <h2 className="tls-type-subtitle mb-1">Vorschau</h2>
            <p className="tls-type-small text-white/45 mb-3">{doc.meta} · zeigt den gespeicherten Stand.</p>
            {view.finance_pdf && (
              <label className="flex items-start gap-3 mb-3 tls-type-small text-white/85" data-testid="vereinsjahr-money">
                <input type="checkbox" checked={money} onChange={(e) => setMoney(e.target.checked)} className="mt-1 shrink-0 accent-brand" data-testid="vereinsjahr-money-toggle" />
                <span>Einnahmen und Ausgaben ins PDF – nur für den Vorstand, nie am Beamer oder auf der öffentlichen Seite.</span>
              </label>
            )}
            <Preview year={year} version={version} money={view.finance_pdf && money} />
          </aside>
        </div>
      )}
    </AdminLayout>
  );
}
