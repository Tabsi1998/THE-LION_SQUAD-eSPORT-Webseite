import { useCallback, useEffect, useState } from "react";
import { Copy, Download, Link2, Plus, Save, Trash2 } from "lucide-react";
import { api, formatRequestError } from "@/lib/api";
import { AdminLayout } from "@/components/tls/AdminLayout";
import { SkeletonTable } from "@/components/tls/Skeleton";
import { ShortCaps } from "@/components/tls/ShortCaps";
import { LINK_DAYS_DEFAULT, LINK_DAYS_MAX, PERIODS, SOCIAL_MAX, emptySocial, linkBody, periodParams, publicLinkUrl, settingsBody, socialState, toggleHidden } from "@/lib/mediadaten";
import { viennaDate } from "@/lib/vienna";

const DAY = { day: "2-digit", month: "2-digit", year: "numeric" };

// Mediadaten-Blatt (#1956): die Zahlen des Vereins auf einer Seite für Gespräche mit neuen Sponsoren. Nur Auskunft - keine
// Pakete, keine Preise. Gespeichert wird nur die Auswahl; das Blatt rechnet bei jedem Abruf neu (docs/entwicklung/mediadaten.md).

const SOCIAL_HINT = { alt: "älter als 90 Tage – erscheint nicht", zukunft: "Datum in der Zukunft – erscheint nicht", leer: "unvollständig – erscheint nicht" };
const FIELD = "bg-[#121212] border border-white/15 rounded-sm px-2 py-1.5 text-white";

async function download(params, fallback, setError) {
  try {
    const { data: file } = await api.get("/admin/mediadaten/pdf", { params, responseType: "blob" });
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

function Preview({ params, version }) {
  const [src, setSrc] = useState("");
  const [failed, setFailed] = useState(false);
  useEffect(() => {
    let url = "";
    let alive = true;
    setFailed(false);
    api.get("/admin/mediadaten/vorschau.png", { params, responseType: "blob" })
      .then(({ data }) => { if (alive) { url = URL.createObjectURL(data); setSrc(url); } })
      .catch(() => { if (alive) setFailed(true); });
    return () => { alive = false; if (url) URL.revokeObjectURL(url); };
  }, [params, version]);
  if (failed) return <div className="border border-dashed border-white/15 rounded-sm p-4 tls-type-small text-white/60" data-testid="mediadaten-preview-error">Die Vorschau ließ sich nicht laden.</div>;
  if (!src) return <div className="aspect-[210/297] w-full bg-white/5 rounded-sm motion-safe:animate-pulse" data-testid="mediadaten-preview-loading" />;
  return <img src={src} width={1240} height={1754} alt="Vorschau des Mediadaten-Blatts" className="block w-full h-auto rounded-sm border border-white/10 bg-white" data-testid="mediadaten-preview" />;
}

// Öffentlicher Link zum Weitergeben: zeigt nur das PDF, ohne Anmeldung und ohne Cookies, mit Ablaufdatum. Die Adresse gibt
// es nur direkt nach dem Erzeugen; ein neuer Link ersetzt den alten.
function PublicLink({ params, periodLabel }) {
  const [state, setState] = useState(null);
  const [days, setDays] = useState(String(LINK_DAYS_DEFAULT));
  const [url, setUrl] = useState("");
  const [message, setMessage] = useState("");
  const [busy, setBusy] = useState(false);
  useEffect(() => {
    api.get("/admin/mediadaten/link").then(({ data }) => setState(data)).catch(() => setState({ active: false }));
  }, []);
  const run = (request, done) => {
    setBusy(true);
    setMessage("");
    request.then(({ data }) => { setState(data); done(data); })
      .catch((err) => setMessage(formatRequestError(err, "Das hat nicht geklappt.")))
      .finally(() => setBusy(false));
  };
  const create = () => run(api.post("/admin/mediadaten/link", linkBody(params, days)), (data) => setUrl(publicLinkUrl(data.path)));
  const revoke = () => run(api.delete("/admin/mediadaten/link"), () => { setUrl(""); setMessage("Link zurückgezogen."); });
  const copy = () => {
    if (!navigator.clipboard?.writeText) { setMessage("Kopieren geht hier nicht – bitte die Adresse markieren."); return; }
    navigator.clipboard.writeText(url).then(() => setMessage("Adresse kopiert."), () => setMessage("Kopieren hat nicht geklappt."));
  };
  return (
    <section data-testid="mediadaten-link">
      <h2 className="tls-type-subtitle mb-1">Link zum Weitergeben</h2>
      <p className="tls-type-small text-white/45 mb-3">Zeigt nur das PDF, ohne Anmeldung und ohne Cookies. Der Link zeigt fest den Zeitraum {periodLabel}, die Zahlen darin sind beim Öffnen aktuell. Ein neuer Link ersetzt den alten.</p>
      {state?.active && (
        <p className="tls-type-small text-white/80 mb-3" data-testid="mediadaten-link-status">Ein Link gilt bis {viennaDate(state.expires_at, DAY)}{state.last_used_at ? `, zuletzt geöffnet am ${viennaDate(state.last_used_at, DAY)}` : ", noch nicht geöffnet"}.</p>
      )}
      {state && !state.active && <p className="tls-type-small text-white/60 mb-3" data-testid="mediadaten-link-none">Gerade gilt kein Link.</p>}
      {url && (
        <div className="flex flex-wrap items-center gap-2 mb-3">
          <input readOnly value={url} aria-label="Adresse des Links" onFocus={(e) => e.target.select()} className={`${FIELD} min-w-0 flex-1 tls-type-small`} data-testid="mediadaten-link-url" />
          <button type="button" className="tls-btn tls-btn--secondary inline-flex items-center gap-2 px-3 py-2 rounded-sm tls-type-small" onClick={copy} data-testid="mediadaten-link-copy">
            <Copy className="w-4 h-4" aria-hidden="true" /> Kopieren
          </button>
          <p className="basis-full tls-type-small text-white/45">Die Adresse erscheint nur jetzt. Später lässt sich nur ein neuer Link erzeugen.</p>
        </div>
      )}
      <div className="flex flex-wrap items-end gap-2">
        <label className="tls-type-label text-white/55 flex flex-col gap-1">Gültig (Tage)
          <input type="number" min={1} max={LINK_DAYS_MAX} inputMode="numeric" value={days} onChange={(e) => setDays(e.target.value)} className={`${FIELD} w-24`} data-testid="mediadaten-link-days" />
        </label>
        <button type="button" className="tls-btn tls-btn--secondary inline-flex items-center gap-2 px-4 py-2 rounded-sm font-bold uppercase tracking-wider tls-type-small disabled:opacity-50" disabled={busy || !state} onClick={create} data-testid="mediadaten-link-create">
          <Link2 className="w-4 h-4" aria-hidden="true" /> {state?.active ? "Neuer Link" : "Link erzeugen"}
        </button>
        {state?.active && (
          <button type="button" className="tls-btn tls-btn--quiet inline-flex items-center gap-2 px-4 py-2 rounded-sm tls-type-small text-white/70 hover:text-white disabled:opacity-50" disabled={busy} onClick={revoke} data-testid="mediadaten-link-revoke">
            <Trash2 className="w-4 h-4" aria-hidden="true" /> Zurückziehen
          </button>
        )}
      </div>
      {message && <p className="tls-type-small text-white/60 mt-2" role="status" data-testid="mediadaten-link-message">{message}</p>}
    </section>
  );
}

export default function AdminMediadatenPage() {
  const [period, setPeriod] = useState({ preset: "jahr", von: "", bis: "" });
  const [params, setParams] = useState({ zeitraum: "jahr" });
  const [view, setView] = useState(null);
  const [settings, setSettings] = useState(null);
  const [error, setError] = useState("");
  const [notice, setNotice] = useState("");
  const [saving, setSaving] = useState(false);
  const [version, setVersion] = useState(0);

  const load = useCallback(() => {
    setError("");
    api.get("/admin/mediadaten", { params }).then(({ data }) => {
      setView(data);
      setSettings((prev) => prev || data.settings);
      setPeriod((prev) => (prev.von ? prev : { ...prev, von: data.period.start, bis: data.period.end }));
    }).catch((err) => setError(formatRequestError(err, "Das Mediadaten-Blatt konnte nicht geladen werden.")));
  }, [params]);
  useEffect(() => { load(); }, [load]);

  const pick = (preset) => {
    const next = { ...period, preset };
    setPeriod(next);
    if (preset !== "frei") setParams(periodParams(next));
  };
  const setDay = (field) => (event) => setPeriod((prev) => ({ ...prev, [field]: event.target.value }));
  const applyDays = () => { if (period.von && period.bis) setParams(periodParams(period)); };

  const update = (patch) => { setSettings((prev) => ({ ...prev, ...patch })); setNotice(""); };
  const setSocial = (index, patch) => update({ social: settings.social.map((row, i) => (i === index ? { ...row, ...patch } : row)) });

  const save = () => {
    setSaving(true);
    setNotice("");
    api.put("/admin/mediadaten/einstellungen", settingsBody(settings))
      .then(({ data }) => { setSettings(data.settings); setNotice("Gespeichert."); setVersion((v) => v + 1); load(); })
      .catch((err) => setNotice(formatRequestError(err, "Speichern fehlgeschlagen.")))
      .finally(() => setSaving(false));
  };

  const hidden = new Set(settings?.hidden || []);
  const sheet = view?.document;

  return (
    <AdminLayout>
      <span className="tls-type-label text-brand">Übersicht</span>
      <h1 className="tls-type-title mt-1"><ShortCaps>Mediadaten</ShortCaps></h1>
      <p className="mt-2 mb-5 tls-type-body text-white/60 max-w-2xl">Ein Blatt mit den Zahlen des Vereins für Gespräche mit neuen Sponsoren. Die Zahlen kommen automatisch aus Statistik und Sponsoren-Zählern, gerundet und nur als Summen. Nur Auskunft – keine Pakete, keine Preise.</p>

      <div className="flex flex-wrap items-end gap-2 mb-5" data-testid="mediadaten-period">
        <div className="flex flex-wrap gap-1" role="group" aria-label="Zeitraum">
          {PERIODS.map((item) => (
            <button key={item.key} type="button" aria-pressed={period.preset === item.key} onClick={() => pick(item.key)} data-testid={`mediadaten-preset-${item.key}`}
              className={`px-3 py-2 border rounded-sm tls-type-label ${period.preset === item.key ? "border-brand text-brand bg-brand/10" : "border-white/15 text-white/55 hover:text-white"}`}>
              {item.label}
            </button>
          ))}
        </div>
        {period.preset === "frei" && (
          <>
            <label className="tls-type-label text-white/55 flex flex-col gap-1">Von
              <input type="date" value={period.von} max={period.bis} onChange={setDay("von")} data-testid="mediadaten-from" className={FIELD} />
            </label>
            <label className="tls-type-label text-white/55 flex flex-col gap-1">Bis
              <input type="date" value={period.bis} min={period.von} onChange={setDay("bis")} data-testid="mediadaten-to" className={FIELD} />
            </label>
            <button type="button" className="tls-btn tls-btn--secondary inline-flex items-center gap-2 px-4 py-2 rounded-sm font-bold uppercase tracking-wider tls-type-small" onClick={applyDays} data-testid="mediadaten-apply">Anwenden</button>
          </>
        )}
        <div className="flex gap-2 sm:ml-auto">
          <button type="button" className="tls-btn tls-btn--primary inline-flex items-center gap-2 px-4 py-2 rounded-sm font-bold uppercase tracking-wider tls-type-small disabled:opacity-50" disabled={!sheet} data-testid="mediadaten-pdf"
            onClick={() => download(params, sheet?.filename || "mediadaten.pdf", setError)}>
            <Download className="w-4 h-4" aria-hidden="true" /> PDF laden
          </button>
        </div>
      </div>

      {error && <div className="mb-4 border border-warn/40 bg-warn/10 rounded-sm p-3 tls-type-small" role="alert" data-testid="mediadaten-error">{error}</div>}
      {!view && !error && <SkeletonTable rows={4} columns={2} label="Lade Mediadaten" />}

      {view && settings && (
        <div className="grid gap-6 lg:grid-cols-[minmax(0,1fr)_minmax(0,420px)]">
          <div className="min-w-0 space-y-6">
            <section data-testid="mediadaten-switches">
              <h2 className="tls-type-subtitle mb-1">Was auf dem Blatt steht</h2>
              <p className="tls-type-small text-white/45 mb-3">Werte ohne Daten erscheinen nie – auch eingeschaltet nicht.</p>
              <ul className="border border-white/10 rounded-sm divide-y divide-white/5 bg-[#121212]">
                {view.keys.map((row) => (
                  <li key={row.key} className="flex items-center gap-3 px-3 py-2.5">
                    <input type="checkbox" id={`md-${row.key}`} checked={!hidden.has(row.key)} onChange={(e) => update({ hidden: toggleHidden(settings.hidden, row.key, e.target.checked) })}
                      className="shrink-0 accent-brand" data-testid={`mediadaten-key-${row.key}`} />
                    <label htmlFor={`md-${row.key}`} className="min-w-0 flex-1 tls-type-small text-white/85 tls-wrap">{row.label}</label>
                    {!row.available && <span className="tls-type-label text-quiet" data-testid={`mediadaten-empty-${row.key}`}>keine Daten</span>}
                  </li>
                ))}
              </ul>
            </section>

            <section data-testid="mediadaten-texts">
              <h2 className="tls-type-subtitle mb-3">Text und Kontakt</h2>
              <label className="tls-type-label text-white/55 flex flex-col gap-1">Kurzbeschreibung (höchstens drei Zeilen)
                <textarea value={settings.intro} maxLength={320} rows={3} onChange={(e) => update({ intro: e.target.value })} className={`${FIELD} tls-type-small`} data-testid="mediadaten-intro" />
              </label>
              <div className="grid gap-3 sm:grid-cols-2 mt-3">
                <label className="tls-type-label text-white/55 flex flex-col gap-1">Ansprechperson (Funktion, kein Name)
                  <input value={settings.contact_role} maxLength={60} onChange={(e) => update({ contact_role: e.target.value })} className={FIELD} data-testid="mediadaten-role" />
                </label>
                <label className="tls-type-label text-white/55 flex flex-col gap-1">Mail (leer: aus den Vereinsdaten)
                  <input type="email" value={settings.contact_email} maxLength={120} onChange={(e) => update({ contact_email: e.target.value })} className={FIELD} data-testid="mediadaten-mail" />
                </label>
              </div>
            </section>

            <section data-testid="mediadaten-social">
              <h2 className="tls-type-subtitle mb-1">Social-Kanäle von Hand</h2>
              <p className="tls-type-small text-white/45 mb-3">Kanal, Follower und Datum der Eingabe. Die Website ruft dafür keinen fremden Dienst ab. Einträge älter als 90 Tage erscheinen nicht.</p>
              <ul className="space-y-2">
                {settings.social.map((row, index) => {
                  const state = socialState(row);
                  return (
                    <li key={index} className="border border-white/10 rounded-sm bg-[#121212] p-3" data-testid={`mediadaten-social-${index}`}>
                      <div className="grid gap-2 sm:grid-cols-[minmax(0,1fr)_8rem_10rem_auto] items-end">
                        <label className="tls-type-label text-white/55 flex flex-col gap-1">Kanal
                          <input value={row.channel} maxLength={40} onChange={(e) => setSocial(index, { channel: e.target.value })} className={FIELD} />
                        </label>
                        <label className="tls-type-label text-white/55 flex flex-col gap-1">Follower
                          <input type="number" min={0} inputMode="numeric" value={row.followers} onChange={(e) => setSocial(index, { followers: e.target.value })} className={FIELD} />
                        </label>
                        <label className="tls-type-label text-white/55 flex flex-col gap-1">Stand
                          <input type="date" value={row.day} onChange={(e) => setSocial(index, { day: e.target.value })} className={FIELD} />
                        </label>
                        <button type="button" className="tls-btn tls-btn--quiet inline-flex items-center justify-center min-h-9 px-3 py-2 rounded-sm text-white/60 hover:text-white" aria-label={`Kanal ${row.channel || index + 1} entfernen`}
                          onClick={() => update({ social: settings.social.filter((_, i) => i !== index) })}>
                          <Trash2 className="w-4 h-4" aria-hidden="true" />
                        </button>
                      </div>
                      {state !== "ok" && <div className="tls-type-small text-warn mt-2" data-testid={`mediadaten-social-${index}-state`}>{SOCIAL_HINT[state]}</div>}
                    </li>
                  );
                })}
              </ul>
              {settings.social.length < SOCIAL_MAX && (
                <button type="button" className="tls-btn tls-btn--secondary mt-2 inline-flex items-center gap-2 px-4 py-2 rounded-sm font-bold uppercase tracking-wider tls-type-small" onClick={() => update({ social: [...settings.social, emptySocial()] })} data-testid="mediadaten-social-add">
                  <Plus className="w-4 h-4" aria-hidden="true" /> Kanal
                </button>
              )}
            </section>

            <div className="flex flex-wrap items-center gap-3">
              <button type="button" className="tls-btn tls-btn--primary inline-flex items-center gap-2 px-4 py-2 rounded-sm font-bold uppercase tracking-wider tls-type-small disabled:opacity-50" onClick={save} disabled={saving} data-testid="mediadaten-save">
                <Save className="w-4 h-4" aria-hidden="true" /> Speichern
              </button>
              {notice && <span className="tls-type-small text-white/60" role="status" data-testid="mediadaten-notice">{notice}</span>}
            </div>

            <PublicLink params={params} periodLabel={sheet.period} />
          </div>

          <aside className="min-w-0 lg:sticky lg:top-4 self-start" data-testid="mediadaten-preview-box">
            <h2 className="tls-type-subtitle mb-1">Vorschau</h2>
            <p className="tls-type-small text-white/45 mb-3">Zeitraum {sheet.period} · zeigt den gespeicherten Stand.</p>
            <Preview params={params} version={version} />
          </aside>
        </div>
      )}
    </AdminLayout>
  );
}
