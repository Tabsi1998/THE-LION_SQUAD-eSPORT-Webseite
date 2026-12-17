import { useCallback, useEffect, useMemo, useState } from "react";
import { Link, useSearchParams } from "react-router-dom";
import { api, formatApiError } from "@/lib/api";
import { toastLoadFailed } from "@/lib/loadProblem";
import { PublicLayout } from "@/components/tls/PublicLayout";
import { Breadcrumbs } from "@/components/tls/Breadcrumbs";
import { useAuth } from "@/context/AuthContext";
import { useApiInvalidation } from "@/hooks/useApiInvalidation";
import { useDocumentTitle } from "@/hooks/useDocumentTitle";
import { usePublicSiteSettings } from "@/hooks/usePublicSiteSettings";
import { useSubmissionGuard } from "@/hooks/useSubmissionGuard";
import { useSpamGuard } from "@/hooks/useSpamGuard";
import { reportablePath } from "@/lib/reportPath";
import { AuthFormAlert } from "@/components/tls/AuthFormFields";
import { SpamGuardFields } from "@/components/tls/SpamGuardFields";
import { toast } from "sonner";
import { Mail, MessageSquare, MapPin, Send, Check } from "lucide-react";
import { nameWithSubtitle } from "@/lib/words";
import { ShortCaps } from "@/components/tls/ShortCaps";

const EMAIL_RE = /^[^\s@]+@[^\s@]+\.[^\s@]+$/;

/**
 * Was eine Fehlermeldung mitbringt: die Seite aus der Adresse (`?from=`, nur ein Pfad ohne Kennungen - nie eine fremde
 * Adresse oder Abfrage), das Gerät und die Version (`?version=` kommt von der App, sonst die der Website).
 */
function reportContext(params) {
  const from = String(params?.get?.("from") || "");
  const page = /^\/[^?#\s]{0,299}$/.test(from) ? reportablePath(from) : "";
  const wanted = String(params?.get?.("version") || "");
  const version = /^[\w.+-]{1,40}$/.test(wanted) ? wanted : import.meta.env.VITE_APP_VERSION || "";
  return { page, device: String(globalThis.navigator?.userAgent || "").slice(0, 300), version };
}

export default function ContactPage() {
  useDocumentTitle(
    "Kontakt",
    "Kontakt zu THE LION SQUAD - eSPORTS für Mitgliedschaft, Turniere, Events, Sponsoring, Kooperationen und Gaming-Anfragen in Tirol."
  );

  const { user } = useAuth();
  const branding = usePublicSiteSettings();
  // Vorbelegt über die Adresse (#1252, #1254): „Interesse melden“ und „Unterlagen anfordern“ bringen Thema und Betreff mit.
  const [params] = useSearchParams();
  const [topics, setTopics] = useState([]);
  const [done, setDone] = useState(false);
  // Mit verknüpftem Discord-Konto öffnet der Bot einen privaten Ticket-Kanal (#2252) - dorthin führt der Link.
  const [ticketUrl, setTicketUrl] = useState("");
  const { submitting, submitOnce } = useSubmissionGuard();
  // Spamschutz (#2067): Formular-Token, unsichtbares Feld, ggf. Turnstile.
  const guard = useSpamGuard("contact");
  const [fieldErrors, setFieldErrors] = useState({});
  const [submitError, setSubmitError] = useState("");
  const [form, setForm] = useState(() => ({
    name: user?.display_name || user?.username || "",
    email: user?.email || "",
    topic: /^[a-z_]{2,20}$/.test(params.get("topic") || "") ? params.get("topic") : "general",
    subject: String(params.get("subject") || "").slice(0, 200),
    message: "",
    accept_privacy: false,
  }));
  // „Fehler melden“ (#2131): Seite, Gerät und Version gehen mit - sichtbar, bevor etwas abgeschickt wird.
  const bugContext = useMemo(() => reportContext(params), [params]);
  const isBugReport = form.topic === "report_bug";

  const loadTopics = useCallback(() => {
    api.get("/contact/topics").then(({ data }) => setTopics(data)).catch(toastLoadFailed("Die Themen konnten nicht geladen werden - bitte die Seite neu laden."));
  }, []);
  useEffect(() => { loadTopics(); }, [loadTopics]);
  useApiInvalidation(loadTopics, ["contact"]);

  const updateField = (field, value) => {
    setForm((current) => ({ ...current, [field]: value }));
    setFieldErrors((current) => ({ ...current, [field]: null }));
    setSubmitError("");
  };

  const validate = () => {
    const errors = {};
    if (form.name.trim().length < 2) errors.name = "Bitte gib deinen Namen mit mindestens 2 Zeichen ein.";
    if (!form.email.trim()) errors.email = "Bitte gib deine E-Mail-Adresse ein.";
    else if (!EMAIL_RE.test(form.email.trim())) errors.email = "Bitte gib eine gültige E-Mail-Adresse ein.";
    if (!form.topic) errors.topic = "Bitte wähle ein Thema aus.";
    if (form.subject.trim().length < 2) errors.subject = "Bitte gib einen Betreff mit mindestens 2 Zeichen ein.";
    if (form.message.trim().length < 5) errors.message = "Bitte beschreibe dein Anliegen mit mindestens 5 Zeichen.";
    if (!form.accept_privacy) errors.accept_privacy = "Bitte akzeptiere den Datenschutz-Hinweis.";
    setFieldErrors(errors);
    const first = ["name", "email", "topic", "subject", "message", "accept_privacy"].find((field) => errors[field]);
    if (first) document.getElementById(`contact-${first.replace("accept_privacy", "privacy")}`)?.focus();
    return Object.keys(errors).length === 0;
  };

  const submit = async (e) => {
    e.preventDefault();
    if (!validate()) return;
    const payload = {
      ...form,
      name: form.name.trim(),
      email: form.email.trim(),
      subject: form.subject.trim(),
      message: form.message.trim(),
      ...(isBugReport ? { context: bugContext } : {}),
    };
    setSubmitError("");
    const attempt = await submitOnce(async () => api.post("/contact/submit", { ...payload, ...(await guard.prepare()) }));
    if (!attempt.started) return;
    guard.afterAttempt(attempt.error);
    if (!attempt.error) {
      const url = attempt.value?.data?.ticket?.url || "";
      setTicketUrl(url.startsWith("https://discord.com/channels/") ? url : "");
      setDone(true);
      guard.reset();
      toast.success("Nachricht gesendet — Bestätigungsmail folgt.");
    } else {
      const err = attempt.error;
      const message = guard.handleError(err) || formatApiError(err.response?.data?.detail) || "Fehler beim Versand.";
      setSubmitError(message);
      toast.error(message);
    }
  };

  const contactEmail = branding?.contact_email;

  return (
    <PublicLayout>
      <div className="tls-container tls-section">
        <section className="max-w-4xl">
          <Breadcrumbs items={[{ label: "Start", to: "/" }, { label: "Kontakt" }]} className="mb-6" />
          <span className="tls-type-label text-brand">Kontakt</span>
          <h1 className="mt-2 tls-type-title"><ShortCaps>Sag Hallo</ShortCaps></h1>
          <p className="mt-4 text-white/70 max-w-2xl">
            Egal ob Mitgliedschaft, Turnier-Anfrage, Sponsoring oder einfach nur Hallo — schreib uns. Wir antworten schnell.
          </p>

          <div className="mt-8 grid md:grid-cols-2 gap-5">
            {/* Anker #discord: der Treffer „Discord“ der Suche springt hierher (#1237). */}
            <a id="discord" href={branding?.discord_invite_url || "https://discord.com/invite/thelionsquadesports"} target="_blank" rel="noreferrer" data-testid="contact-discord" className="scroll-mt-24 border border-white/10 hover:border-[#5865F2]/60 rounded-sm bg-[#121212] p-5 transition group">
              <MessageSquare className="w-6 h-6 text-[#5865F2] mb-3" />
              <h3 className="tls-type-card">Discord Server</h3>
              <p className="mt-1 tls-type-small text-white/60">Schnellster Weg zu uns.</p>
            </a>
            {contactEmail ? (
              <a href={`mailto:${contactEmail}`} data-testid="contact-email-link" className="border border-white/10 hover:border-brand/60 rounded-sm bg-[#121212] p-5 transition group">
                <Mail className="w-6 h-6 text-brand mb-3" />
                <h3 className="tls-type-card">E-Mail direkt</h3>
                <p className="mt-1 tls-type-small text-white/60 group-hover:text-white/80 break-all transition">{contactEmail}</p>
              </a>
            ) : (
              <div data-testid="contact-email-unavailable" className="border border-white/10 rounded-sm bg-[#121212] p-5">
                <Mail className="w-6 h-6 text-white/35 mb-3" />
                <h3 className="tls-type-card">Kontaktformular</h3>
                <p className="mt-1 tls-type-small text-white/60">Nutze bitte das Formular auf dieser Seite.</p>
              </div>
            )}
          </div>

          {/* Formular */}
          <div className="mt-10 border border-white/10 rounded-sm bg-[#121212] p-6 md:p-8">
            {done ? (
              <div className="text-center py-12" data-testid="contact-success" role="status" aria-live="polite">
                <div className="w-14 h-14 rounded-full bg-ok/10 border-2 border-ok flex items-center justify-center mx-auto mb-4">
                  <Check className="w-7 h-7 text-ok" />
                </div>
                <h2 className="tls-type-section">Nachricht gesendet</h2>
                <p className="mt-2 text-white/70">Eine Bestätigungsmail ist unterwegs. Wir melden uns so bald wie möglich.</p>
                {ticketUrl && (
                  <p className="mt-3 text-white/70" data-testid="contact-ticket">
                    Dein privater Ticket-Kanal im Discord ist offen – dort antworten wir dir.{" "}
                    <a href={ticketUrl} target="_blank" rel="noopener noreferrer" className="text-brand hover:underline" data-testid="contact-ticket-link">Ticket im Discord öffnen</a>
                  </p>
                )}
                <button type="button" onClick={() => { setDone(false); setFieldErrors({}); setSubmitError(""); setForm((current) => ({ ...current, subject: "", message: "", accept_privacy: false })); }} className="mt-5 tls-type-label text-brand hover:underline">Weitere Nachricht senden</button>
              </div>
            ) : (
              <form onSubmit={submit} className="space-y-4" noValidate>
                <h2 className="tls-type-section mb-2">Schreib uns</h2>
                <div className="grid md:grid-cols-2 gap-4">
                  <Field id="contact-name" label="Name *" error={fieldErrors.name}>
                    <input id="contact-name" required maxLength={120} value={form.name} onChange={(e) => updateField("name", e.target.value)} data-testid="contact-name" aria-invalid={!!fieldErrors.name} aria-describedby={fieldErrors.name ? "contact-name-error" : undefined} className="w-full bg-[#0A0A0A] border border-white/10 px-3 py-2 rounded-sm text-sm" />
                  </Field>
                  <Field id="contact-email" label="E-Mail *" error={fieldErrors.email}>
                    <input id="contact-email" type="email" required value={form.email} onChange={(e) => updateField("email", e.target.value)} data-testid="contact-email-input" aria-invalid={!!fieldErrors.email} aria-describedby={fieldErrors.email ? "contact-email-error" : undefined} className="w-full bg-[#0A0A0A] border border-white/10 px-3 py-2 rounded-sm text-sm" />
                  </Field>
                </div>
                <Field id="contact-topic" label="Thema *" error={fieldErrors.topic}>
                  <select id="contact-topic" required value={form.topic} onChange={(e) => updateField("topic", e.target.value)} data-testid="contact-topic" aria-invalid={!!fieldErrors.topic} aria-describedby={fieldErrors.topic ? "contact-topic-error" : undefined} className="w-full bg-[#0A0A0A] border border-white/10 px-3 py-2 rounded-sm text-sm">
                    {topics.map((t) => <option key={t.value} value={t.value}>{t.label}</option>)}
                  </select>
                </Field>
                <Field id="contact-subject" label="Betreff *" error={fieldErrors.subject}>
                  <input id="contact-subject" required minLength={2} maxLength={200} value={form.subject} onChange={(e) => updateField("subject", e.target.value)} data-testid="contact-subject" aria-invalid={!!fieldErrors.subject} aria-describedby={fieldErrors.subject ? "contact-subject-error" : undefined} className="w-full bg-[#0A0A0A] border border-white/10 px-3 py-2 rounded-sm text-sm" />
                </Field>
                <Field id="contact-message" label="Nachricht *" error={fieldErrors.message}>
                  <textarea id="contact-message" required minLength={5} maxLength={4000} rows={6} value={form.message} onChange={(e) => updateField("message", e.target.value)} data-testid="contact-message" aria-invalid={!!fieldErrors.message} aria-describedby={fieldErrors.message ? "contact-message-error" : undefined} className="w-full bg-[#0A0A0A] border border-white/10 px-3 py-2 rounded-sm text-sm resize-y" />
                </Field>
                {isBugReport && (
                  <div className="border border-white/10 rounded-sm p-3 tls-type-small text-white/60" data-testid="contact-bug-context">
                    <div className="font-bold text-white/75 mb-1">Das schicken wir mit, damit wir den Fehler finden:</div>
                    <ul className="space-y-0.5 break-all">
                      {bugContext.page && <li>Seite: {bugContext.page}</li>}
                      <li>Gerät: {bugContext.device || "unbekannt"}</li>
                      {bugContext.version && <li>Version: {bugContext.version}</li>}
                    </ul>
                  </div>
                )}
                <label className="flex items-start gap-2 tls-type-small text-white/70">
                  <input id="contact-privacy" type="checkbox" required checked={form.accept_privacy} onChange={(e) => updateField("accept_privacy", e.target.checked)} data-testid="contact-privacy" aria-invalid={!!fieldErrors.accept_privacy} aria-describedby={fieldErrors.accept_privacy ? "contact-privacy-error" : undefined} className="mt-1 accent-brand" />
                  <span>Ich habe die <Link to="/privacy" className="text-brand hover:underline">Datenschutzhinweise</Link> gelesen und stimme der Speicherung meiner Angaben zur Bearbeitung der Anfrage zu.{fieldErrors.accept_privacy && <span id="contact-privacy-error" role="alert" className="block mt-1 tls-type-small text-warn">{fieldErrors.accept_privacy}</span>}</span>
                </label>
                <SpamGuardFields guard={guard} idPrefix="contact" />
                {submitError && <AuthFormAlert id="contact-submit-error">{submitError}</AuthFormAlert>}
                <button type="submit" disabled={submitting} data-testid="contact-submit" className="tls-btn tls-btn--primary inline-flex items-center gap-2 px-6 py-3 font-bold uppercase tracking-wider rounded-sm disabled:opacity-50">
                  <Send className="w-4 h-4" /> {submitting ? "Sende…" : "Nachricht senden"}
                </button>
              </form>
            )}
          </div>

          <div className="mt-10 border border-white/10 rounded-sm bg-[#121212] p-6">
            <div className="flex items-start gap-4">
              <MapPin className="w-5 h-5 text-brand mt-1 shrink-0" />
              <div>
                <h3 className="tls-type-card">{nameWithSubtitle(branding?.club_name || "THE LION SQUAD - eSPORTS", branding?.tagline || "eSports")}</h3>
                <p className="mt-2 tls-type-small text-white/65">Offiziell eingetragener Verein, Österreich.</p>
                <p className="mt-1 tls-type-small text-white/50">Vereinsdaten und ZVR-Nummer findest du im <Link to="/imprint" className="text-brand hover:underline">Impressum</Link>.</p>
              </div>
            </div>
          </div>
        </section>
      </div>
    </PublicLayout>
  );
}

function Field({ id, label, error, children }) {
  return (
    <label htmlFor={id} className="block">
      <div className="tls-type-label text-white/60 mb-1.5">{label}</div>
      {children}
      {error && <div id={`${id}-error`} role="alert" className="mt-1 tls-type-small text-warn">{error}</div>}
    </label>
  );
}
