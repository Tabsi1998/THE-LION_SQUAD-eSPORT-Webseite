import { useState } from "react";
import { useNavigate, useSearchParams, Link } from "react-router-dom";
import { useAuth } from "@/context/AuthContext";
import { Logo } from "@/components/tls/Logo";
import { useDocumentTitle } from "@/hooks/useDocumentTitle";
import { useSubmissionGuard } from "@/hooks/useSubmissionGuard";
import { useSpamGuard } from "@/hooks/useSpamGuard";
import { SpamGuardFields } from "@/components/tls/SpamGuardFields";
import {
  AuthCheckboxField,
  AuthFormAlert,
  AuthPasswordField,
  AuthSelectField,
  AuthTextField,
} from "@/components/tls/AuthFormFields";
import { GoogleAuthButton } from "@/components/tls/GoogleAuthButton";
import { GermanDateField } from "@/components/tls/GermanDateField";
import { usePublicSiteSettings } from "@/hooks/usePublicSiteSettings";
import { toast } from "sonner";
import { DEFAULT_RETURN_PATH, nextQuery, safeNextPath } from "@/lib/returnPath";
import { useReturnPurpose } from "@/hooks/useReturnPurpose";
import { MIN_PASSWORD_LENGTH, PASSWORD_RULE_HINT, passwordProblem } from "@/lib/passwordRules";
import { USERNAME_RULE_HINT, usernameProblem } from "@/lib/username";
import { ACCOUNT_AGE_TEXT } from "@/lib/minimumAge";
import { ShortCaps } from "@/components/tls/ShortCaps";

import { ROLE_COLORS } from "@/lib/categoryColors";
const EMAIL_RE = /^[^\s@]+@[^\s@]+\.[^\s@]+$/;

function getPasswordStrength(pw) {
  if (!pw) return { score: 0, label: "", color: "" };
  let score = 0;
  if (pw.length >= 10) score++;
  if (pw.length >= 14) score++;
  if (/[A-Z]/.test(pw)) score++;
  if (/[0-9]/.test(pw)) score++;
  if (/[^A-Za-z0-9]/.test(pw)) score++;
  if (score <= 1) return { score, label: "Schwach", color: ROLE_COLORS.warn };
  if (score <= 2) return { score, label: "Mittel", color: ROLE_COLORS.brand };
  if (score <= 3) return { score, label: "Gut", color: "#23AAE1" };
  return { score, label: "Stark", color: ROLE_COLORS.ok };
}

export default function RegisterPage() {
  useDocumentTitle(
    "Registrieren",
    "Kostenloses Community-Konto bei THE LION SQUAD - eSPORTS erstellen.",
    { robots: "noindex, follow" }
  );

  const { register } = useAuth();
  const settings = usePublicSiteSettings();
  const nav = useNavigate();
  // Ziel (#1225): kommt man vom Turnier oder vom Mitgliedsantrag, geht es nach Registrieren und Mail-Bestätigung dorthin.
  const [params] = useSearchParams();
  const next = safeNextPath(params.get("next"));
  const purpose = useReturnPurpose(next, "register");
  const [form, setForm] = useState({
    username: "",
    email: "",
    password: "",
    discord_name: "",
    birth_date: "",
    gender: "",
  });
  const [showPw, setShowPw] = useState(false);
  const [accept, setAccept] = useState(false);
  const [acceptTerms, setAcceptTerms] = useState(false);
  const [newsletter, setNewsletter] = useState(false);
  const { submitting: loading, submitOnce } = useSubmissionGuard();
  // Spamschutz (#2067): Formular-Token, unsichtbares Feld, ggf. Turnstile.
  const guard = useSpamGuard("register");
  const [err, setErr] = useState(null);
  const [fieldErrors, setFieldErrors] = useState({});

  const set = (field) => (value) => {
    setForm((current) => ({ ...current, [field]: value }));
    setErr(null);
    setFieldErrors((current) => ({ ...current, [field]: null }));
  };

  const setCheckbox = (field, setter) => (value) => {
    setter(value);
    setErr(null);
    setFieldErrors((current) => ({ ...current, [field]: null }));
  };

  const validate = () => {
    const errors = {};
    if (usernameProblem(form.username)) errors.username = usernameProblem(form.username);
    if (!form.email.trim()) errors.email = "Bitte gib deine E-Mail-Adresse ein.";
    else if (!EMAIL_RE.test(form.email.trim())) errors.email = "Bitte gib eine gültige E-Mail-Adresse ein.";
    if (!form.password) errors.password = "Bitte vergib ein Passwort.";
    else if (passwordProblem(form.password)) errors.password = passwordProblem(form.password);
    if (!accept) errors.accept = "Bitte akzeptiere die Datenschutzbestimmungen.";
    if (!acceptTerms) errors.acceptTerms = "Bitte akzeptiere die Nutzungsbedingungen.";

    setFieldErrors(errors);
    const first = ["username", "email", "password", "accept", "acceptTerms"].find((field) => errors[field]);
    const idMap = {
      username: "register-username",
      email: "register-email",
      password: "register-password",
      accept: "register-accept",
      acceptTerms: "register-accept-terms",
    };
    if (first) document.getElementById(idMap[first])?.focus();
    return Object.keys(errors).length === 0;
  };

  // Antworten des Servers, die zu einem Feld gehören (#1326): Sie stehen orange am Feld statt oben über dem Formular,
  // und das Feld verliert sein grünes Häkchen. Alles andere bleibt der Satz oben.
  const SERVER_FIELD_ERRORS = {
    "E-Mail bereits registriert": ["email", "Diese E-Mail ist schon angemeldet."],
    "Benutzername bereits vergeben": ["username", "Dieser Benutzername ist schon vergeben."],
    "Benutzername ist reserviert": ["username", "Dieser Benutzername ist reserviert."],
  };

  const submit = async (event) => {
    event.preventDefault();
    if (!validate()) return;

    setErr(null);
    const payload = {
      username: form.username.trim(),
      email: form.email.trim(),
      password: form.password,
      discord_name: form.discord_name || null,
      birth_date: form.birth_date || null,
      gender: form.gender || null,
      accept_privacy: true,
      accept_terms: true,
      newsletter_consent: newsletter,
      ...(next !== DEFAULT_RETURN_PATH ? { next } : {}),
    };
    const attempt = await submitOnce(async () => register({ ...payload, ...(await guard.prepare()) }));
    if (!attempt.started) return;
    guard.afterAttempt(attempt.error || attempt.value?.cause);
    if (attempt.error) {
      setErr("Registrierung konnte nicht abgeschlossen werden. Bitte versuche es erneut.");
      return;
    }
    const res = attempt.value;

    if (res.ok) {
      if (res.data?.verification_required) {
        toast.success("Bestätigungslink wurde gesendet.");
        nav(`/verify-email?sent=1&email=${encodeURIComponent(res.data.email || form.email.trim())}${nextQuery(next).replace("?", "&")}`);
      } else {
        toast.success("Willkommen in der TLS Community!");
        nav(next);
      }
    } else {
      const guardError = guard.handleError(res.cause);
      const fieldError = !guardError && SERVER_FIELD_ERRORS[res.error];
      if (fieldError) {
        const [field, text] = fieldError;
        setFieldErrors({ [field]: text });
        document.getElementById(`register-${field}`)?.focus();
        return;
      }
      setErr(guardError || res.error);
    }
  };

  const pwStrength = getPasswordStrength(form.password);

  if (settings.registration_enabled === false) {
    return (
      <div className="min-h-screen bg-[#0A0A0A] text-white flex items-center justify-center p-6 bg-grid">
        <div className="w-full max-w-md border border-white/10 rounded-sm bg-[#121212] p-8 md:p-10 text-center" data-testid="registration-closed">
          <div className="flex justify-center mb-8"><Logo size="xl" /></div>
          <h1 className="tls-type-title"><ShortCaps>Registrierung geschlossen</ShortCaps></h1>
          <p className="tls-type-body text-white/60 mt-3">
            Aktuell sind keine neuen Registrierungen möglich. Schau bald wieder vorbei oder melde dich mit einem bestehenden Konto an.
          </p>
          <Link to="/login" className="tls-btn tls-btn--primary inline-block mt-6 px-6 py-3 font-bold uppercase tracking-wider rounded-sm" data-testid="registration-closed-login">
            Zum Anmelden
          </Link>
        </div>
      </div>
    );
  }

  return (
    <div className="min-h-screen bg-[#0A0A0A] text-white flex items-center justify-center p-4 sm:p-6 bg-grid">
      {/* Am Handy schmaler Rand: Bei doppelter Schrift (200 %) bleibt so Platz für die Felder (#1326). */}
      <div className="w-full max-w-lg border border-white/10 rounded-sm bg-[#121212] p-5 sm:p-8 md:p-10">
        <div className="flex justify-center mb-8"><Logo size="xl" /></div>
        <h1 className="tls-type-title text-center"><ShortCaps>Konto erstellen</ShortCaps></h1>
        <p className="tls-type-small text-white/60 text-center mt-1">Werde Teil der Community von THE LION SQUAD - eSPORTS.</p>
        {/* Mindestalter (#1698): Konto ab 14 (Art. 8 DSGVO, Österreich), Vereinsmitglied ab 18. */}
        <p className="tls-type-small text-white/50 text-center mt-2" data-testid="register-age">{ACCOUNT_AGE_TEXT}</p>
        {purpose && <p className="mt-4 border border-brand/30 bg-brand/5 rounded-sm px-3 py-2 tls-type-small text-white/85 text-center" data-testid="register-purpose">{purpose}</p>}
        <form onSubmit={submit} className="mt-8 space-y-4" noValidate aria-describedby={err ? "register-error" : undefined}>
          <AuthTextField
            id="register-username"
            label="Benutzername"
            value={form.username}
            onChange={set("username")}
            required
            autoComplete="username"
            valid={!usernameProblem(form.username)}
            error={fieldErrors.username}
            testId="register-username"
          />
          {fieldErrors.username ? null : <p className="-mt-2 tls-type-small text-white/50" data-testid="register-username-hint">{USERNAME_RULE_HINT}</p>}
          <AuthTextField
            id="register-email"
            label="E-Mail"
            type="email"
            value={form.email}
            onChange={set("email")}
            required
            autoComplete="email"
            valid={EMAIL_RE.test(form.email.trim())}
            error={fieldErrors.email}
            testId="register-email"
          />
          <div>
            <AuthPasswordField
              id="register-password"
              label="Passwort"
              value={form.password}
              onChange={set("password")}
              show={showPw}
              onToggle={() => setShowPw((value) => !value)}
              required
              minLength={MIN_PASSWORD_LENGTH}
              autoComplete="new-password"
              valid={Boolean(form.password) && !passwordProblem(form.password)}
              description={`${PASSWORD_RULE_HINT} Groß-/Kleinbuchstaben, Zahlen und Sonderzeichen erhöhen die Sicherheit.`}
              error={fieldErrors.password}
              testId="register-password"
            />
            {form.password && (
              <div className="mt-2 flex items-center gap-2" aria-live="polite">
                <div className="flex-1 flex gap-1" aria-hidden="true">
                  {[1, 2, 3, 4].map((i) => (
                    <div
                      key={i}
                      className="h-1 flex-1 rounded-sm transition-all duration-300"
                      style={{ backgroundColor: pwStrength.score >= i ? pwStrength.color : "rgba(255,255,255,0.08)" }}
                    />
                  ))}
                </div>
                <span className="tls-type-label" style={{ color: pwStrength.color }}>
                  {pwStrength.label}
                </span>
              </div>
            )}
          </div>

          <div className="grid sm:grid-cols-2 gap-4">
            <AuthTextField id="register-discord" label="Discord" value={form.discord_name} onChange={set("discord_name")} autoComplete="off" optional />
            <GermanDateField id="register-birth-date" label="Geburtsdatum" value={form.birth_date} onChange={set("birth_date")} optional testId="register-birth-date" />
          </div>
          <AuthSelectField id="register-gender" label="Geschlecht" value={form.gender} onChange={set("gender")} optional>
            <option value="">Keine Angabe</option>
            <option value="male">Männlich</option>
            <option value="female">Weiblich</option>
            <option value="diverse">Divers</option>
          </AuthSelectField>
          <div className="pt-1">
            <AuthCheckboxField id="register-accept" checked={accept} onChange={setCheckbox("accept", setAccept)} required error={fieldErrors.accept} testId="register-accept">
              Ich akzeptiere die <Link to="/privacy" className="text-brand hover:underline">Datenschutzbestimmungen</Link>.
            </AuthCheckboxField>
            <AuthCheckboxField id="register-accept-terms" checked={acceptTerms} onChange={setCheckbox("acceptTerms", setAcceptTerms)} required error={fieldErrors.acceptTerms} testId="register-accept-terms">
              Ich akzeptiere die <Link to="/terms" className="text-brand hover:underline">Nutzungsbedingungen und Vereinsregeln</Link>.
            </AuthCheckboxField>
            <AuthCheckboxField id="register-newsletter" checked={newsletter} onChange={setCheckbox("newsletter", setNewsletter)} optional testId="register-newsletter">
              Newsletter & Vereinsinfos per E-Mail erhalten (jederzeit widerrufbar).
            </AuthCheckboxField>
          </div>
          <SpamGuardFields guard={guard} idPrefix="register" />
          {err && <AuthFormAlert id="register-error">{err}</AuthFormAlert>}
          <button
            data-testid="register-submit"
            disabled={loading}
            type="submit"
            className="tls-btn tls-btn--primary w-full py-3 font-bold uppercase tracking-wider rounded-sm disabled:opacity-50"
          >
            {loading ? "Registriere ..." : "Konto erstellen"}
          </button>
        </form>
        <GoogleAuthButton
          label="Mit Google registrieren"
          returnPath={next}
          intent="register"
          acceptPrivacy={accept}
          acceptTerms={acceptTerms}
          newsletterConsent={newsletter}
        />
        <div className="mt-6 tls-type-small text-white/60 text-center">
          Bereits registriert? <Link to={`/login${nextQuery(next)}`} className="text-brand hover:text-white font-bold" data-testid="register-login-link">Anmelden</Link>
        </div>
        <div className="mt-3 tls-type-small text-white/45 text-center">
          Du wirst <strong className="text-white/65">Community-Spieler</strong>. Eine offizielle Vereinsmitgliedschaft kann nur durch den Vorstand freigeschaltet werden.
        </div>
      </div>
    </div>
  );
}
