// Schicht-Wünsche (#2718): /events/<slug>/dienst/wuensche - nur für Personen, die die Leitung gefragt hat (der Server antwortet allen
// anderen 404). Je Tag eine Wahl: eine Schicht des Events, „ganzer Tag“ oder „kann nicht“, dazu eine kurze Notiz. Bis zur Frist
// änderbar; die Leitung sieht die Wünsche beim Einteilen und entscheidet. Am Handy zuerst gedacht: große Flächen zum Antippen, die
// Leiste mit „Speichern“ bleibt unten stehen. Die Tage steigen beim ersten Öffnen gestaffelt auf, gespeicherte leuchten einmal.
import { useCallback, useEffect, useMemo, useState } from "react";
import { Link, useParams } from "react-router-dom";
import { AlertTriangle, ArrowRight, Check, Clock } from "lucide-react";
import { toast } from "sonner";
import { PublicLayout } from "@/components/tls/PublicLayout";
import { Breadcrumbs } from "@/components/tls/Breadcrumbs";
import { StatusChip } from "@/components/tls/StatusChip";
import { SkeletonDetailHeader, SkeletonLines } from "@/components/tls/Skeleton";
import { Glow } from "@/components/tls/motion/Glow";
import { SavedCheck } from "@/components/tls/motion/SavedCheck";
import { StaggerIn } from "@/components/tls/motion/StaggerIn";
import { useDocumentTitle } from "@/hooks/useDocumentTitle";
import { api, formatRequestError } from "@/lib/api";
import { dayLabel } from "@/lib/dutyRoster";
import { WISH_CANNOT, WISH_NOTE_MAX } from "@/lib/dutyShifts";
import { wishDeadline } from "@/pages/public/EventDutyPage";

/** Die Antworten als Formular: Tag → Wahl und Notiz. */
export function answersFrom(view) {
  return Object.fromEntries((view?.days || []).map((day) => [day.date, { choice: day.choice || "", note: day.note || "" }]));
}

/** Was sich gegenüber dem gespeicherten Stand geändert hat - nur das geht an den Server. */
export function changedAnswers(view, form) {
  return (view?.days || []).filter((day) => (form[day.date]?.choice || "") !== (day.choice || "") || (form[day.date]?.note || "").trim() !== (day.note || ""))
    .map((day) => ({ event_day: day.date, choice: form[day.date].choice || null, note: (form[day.date].note || "").trim() }));
}

export default function EventDutyWishesPage() {
  const { slug } = useParams();
  const [view, setView] = useState(null);
  const [form, setForm] = useState({});
  const [missing, setMissing] = useState(false);
  const [failed, setFailed] = useState(false);
  const [saving, setSaving] = useState(false);
  const [problem, setProblem] = useState("");
  const [savedRound, setSavedRound] = useState(0);

  const load = useCallback(async () => {
    try {
      const { data } = await api.get(`/events/${encodeURIComponent(slug)}/dienst/schicht-wuensche`);
      setView(data);
      setForm(answersFrom(data));
      setMissing(false);
      setFailed(false);
    } catch (err) {
      if (err?.response?.status === 404) setMissing(true);
      else setFailed(true);
    }
  }, [slug]);
  useEffect(() => { load(); }, [load]);
  useDocumentTitle(view ? `Schicht-Wünsche · ${view.event.name}` : "Schicht-Wünsche", "Welche Schicht passt dir?", { robots: "noindex, nofollow" });

  const changes = useMemo(() => changedAnswers(view, form), [view, form]);
  const set = (date, patch) => { setForm((current) => ({ ...current, [date]: { ...current[date], ...patch } })); setProblem(""); };

  const save = async (event) => {
    event.preventDefault();
    if (!changes.length) return;
    setSaving(true);
    try {
      const { data } = await api.put(`/events/${encodeURIComponent(slug)}/dienst/schicht-wuensche`, { answers: changes });
      setView(data);
      setForm(answersFrom(data));
      setSavedRound((round) => round + 1);
      toast.success("Gespeichert – die Leitung sieht deine Wünsche beim Einteilen.");
    } catch (err) {
      setProblem(formatRequestError(err, "Deine Wünsche konnten nicht gespeichert werden."));
      if (err?.response?.status === 409) load();
    } finally {
      setSaving(false);
    }
  };

  if (missing) {
    return (
      <PublicLayout>
        <section className="mx-auto max-w-3xl px-4 py-16 text-center" data-testid="duty-wishes-missing">
          <h1 className="tls-type-title">Keine Abfrage gefunden</h1>
          <p className="mt-3 text-white/70">Für dich gibt es bei diesem Event keine Abfrage der Schicht-Wünsche. Bist du sicher gefragt worden, sprich mit der Leitung.</p>
          <Link to="/events" className="tls-btn tls-btn--secondary mt-6 inline-flex min-h-11 items-center rounded-sm px-4 tls-type-label">Zu den Events</Link>
        </section>
      </PublicLayout>
    );
  }
  if (!view) {
    return (
      <PublicLayout>
        <div className="tls-container tls-section">
          <section className="tls-read">
            {failed ? (
              <p className="rounded-sm border border-warn/30 bg-warn/5 px-4 py-3 text-white/75" role="alert" data-testid="duty-wishes-error">
                Die Abfrage konnte gerade nicht geladen werden. Versuch es gleich noch einmal.
              </p>
            ) : (<><SkeletonDetailHeader label="Lade die Abfrage" /><SkeletonLines lines={6} className="mt-6" label="Lade die Abfrage" /></>)}
          </section>
        </div>
      </PublicLayout>
    );
  }

  const open = view.open;
  return (
    <PublicLayout>
      <div className="tls-container">
        <form onSubmit={save} className="max-w-3xl pt-6" data-testid="duty-wishes-page" noValidate>
          <Breadcrumbs className="mb-4" items={[{ label: "Events", to: "/events" }, { label: view.event.name }, { label: "Schicht-Wünsche" }]} />
          <header className="mb-8">
            <h1 className="tls-type-title tls-wrap" data-testid="duty-wishes-title">Welche Schicht passt dir?</h1>
            <p className="mt-2 text-lg text-white/85 tls-wrap">{view.event.name}</p>
            <div className="mt-3 flex flex-wrap items-center gap-2">
              {open ? (
                <StatusChip kind="waiting" label={`Bis ${wishDeadline(view.deadline_at)}`} testId="duty-wishes-deadline" />
              ) : (
                <StatusChip kind="done" label={view.event.cancelled ? "Event abgesagt" : "Frist vorbei"} testId="duty-wishes-deadline" />
              )}
              {view.assigned ? (
                <Link to={`/events/${encodeURIComponent(view.event.slug || view.event.id)}/dienst`} className="inline-flex min-h-11 items-center gap-1 tls-type-label text-brand hover:underline">
                  Mein Dienst <ArrowRight className="h-3.5 w-3.5" aria-hidden="true" />
                </Link>
              ) : null}
            </div>
            <p className="mt-4 text-white/75">
              {open ? "Tipp je Tag an, was dir passt. Die Leitung sieht deine Wünsche beim Einteilen und entscheidet – ein Wunsch ist noch keine Einteilung."
                : "Deine Wünsche lassen sich nicht mehr ändern. Die Leitung teilt ein – du erfährst es, sobald der Dienstplan veröffentlicht ist."}
            </p>
            {view.varies ? <p className="mt-2 tls-type-small text-white/55">In manchen Bereichen weichen die Zeiten etwas ab.</p> : null}
          </header>

          <StaggerIn as="ul" className="space-y-4">
            {view.days.map((day) => (
              <li key={day.date}>
                <DayCard day={day} value={form[day.date] || { choice: "", note: "" }} open={open} glow={savedRound} onChange={(patch) => set(day.date, patch)} />
              </li>
            ))}
          </StaggerIn>

          {problem ? <p className="mt-6 rounded-sm border border-warn/40 bg-warn/10 px-3 py-2 tls-type-small text-white" role="alert" data-testid="duty-wishes-problem">{problem}</p> : null}

          {open ? (
            // Bleibt beim Scrollen unten stehen - am Handy über der Leiste der Navigation (4rem), ab Desktop am Rand.
            <div className="sticky bottom-[calc(4rem+env(safe-area-inset-bottom,0px))] z-30 -mx-4 mt-6 border-t border-white/10 bg-[#0A0A0A]/95 px-4 py-3 backdrop-blur sm:-mx-6 sm:px-6 lg:bottom-0"
              data-testid="duty-wishes-bar">
              <div className="flex flex-wrap items-center justify-between gap-3">
                <div className="flex items-center gap-2">
                  {/* Haken nach dem Speichern (#1680): zeichnet sich bei jedem Speichern, verschwindet bei der nächsten Änderung. */}
                  <SavedCheck saved={savedRound > 0 && !changes.length} trigger={savedRound} data-testid="duty-wishes-saved" />
                  <p className="tls-type-small text-white/65" aria-live="polite" data-testid="duty-wishes-dirty">
                    {changes.length ? (changes.length === 1 ? "1 Tag geändert" : `${changes.length} Tage geändert`) : "Alles gespeichert"}
                  </p>
                </div>
                <button type="submit" disabled={saving || !changes.length} data-testid="duty-wishes-save"
                  className="tls-btn tls-btn--primary inline-flex min-h-11 items-center justify-center rounded-sm px-5 tls-type-label">
                  {saving ? "Speichere …" : "Wünsche speichern"}
                </button>
              </div>
            </div>
          ) : null}
        </form>
      </div>
    </PublicLayout>
  );
}

function DayCard({ day, value, open, glow, onChange }) {
  const label = `${dayLabel(day.date)}${day.title ? ` · ${day.title}` : ""}`;
  return (
    <Glow as="article" trigger={glow} className="block rounded-sm border border-white/10 bg-[#121212] p-4 sm:p-5" data-testid={`duty-wishes-day-${day.date}`}>
      <h2 className="font-bold text-white">{label}</h2>
      <div className="mt-3 grid gap-2 sm:grid-cols-2" role="radiogroup" aria-label={`Wunsch für ${label}`}>
        {day.options.map((option) => {
          const on = value.choice === option.key;
          const cannot = option.key === WISH_CANNOT;
          return (
            <button key={option.key} type="button" role="radio" aria-checked={on} disabled={!open}
              onClick={() => onChange({ choice: on ? "" : option.key })} data-testid={`duty-wishes-option-${day.date}-${option.key}`}
              className={`flex min-h-12 items-center gap-3 rounded-sm border px-3 py-2 text-left transition-[background-color,border-color] duration-fast ease-tls disabled:cursor-default ${on
                ? cannot ? "border-warn bg-warn/15" : "border-brand bg-brand/10"
                : "border-white/10 hover:bg-white/[0.04]"}`}>
              <span className={`inline-flex h-5 w-5 shrink-0 items-center justify-center rounded-full border ${on ? cannot ? "border-warn bg-warn text-black" : "border-brand bg-brand text-black" : "border-white/40"}`} aria-hidden="true">
                {on ? (cannot ? <AlertTriangle className="h-3 w-3" /> : <Check className="h-3 w-3" />) : null}
              </span>
              <span className="min-w-0 flex-1">
                <span className="block font-semibold text-white tls-wrap">{option.label}</span>
                {option.time ? <span className="flex items-center gap-1 tls-type-small tabular-nums text-white/60"><Clock className="h-3.5 w-3.5" aria-hidden="true" />{option.time}</span> : null}
              </span>
            </button>
          );
        })}
      </div>
      <label className="mt-3 block">
        <span className="tls-type-label text-white/60">Notiz an die Leitung (freiwillig)</span>
        <textarea value={value.note} onChange={(event) => onChange({ note: event.target.value.slice(0, WISH_NOTE_MAX) })} disabled={!open} rows={2}
          maxLength={WISH_NOTE_MAX} placeholder="Zum Beispiel: erst ab 9 Uhr da" data-testid={`duty-wishes-note-${day.date}`}
          className="mt-1.5 w-full rounded-sm border border-white/10 bg-[#0A0A0A] px-3 py-2 text-white placeholder:text-quiet focus:border-brand focus:outline-none disabled:opacity-60" />
        <span className="mt-1 block text-right tls-type-small tabular-nums text-white/45">{value.note.length}/{WISH_NOTE_MAX}</span>
      </label>
    </Glow>
  );
}
