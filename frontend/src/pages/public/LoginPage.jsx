import { useEffect, useRef, useState } from "react";
import { useLocation, useNavigate, useSearchParams, Link } from "react-router-dom";
import { ArrowLeft } from "lucide-react";
import { useAuth } from "@/context/AuthContext";
import { Logo } from "@/components/tls/Logo";
import { useDocumentTitle } from "@/hooks/useDocumentTitle";
import { useSubmissionGuard } from "@/hooks/useSubmissionGuard";
import { AuthFormAlert, AuthPasswordField, AuthTextField } from "@/components/tls/AuthFormFields";
import { GoogleAuthButton } from "@/components/tls/GoogleAuthButton";
import { usePublicSiteSettings } from "@/hooks/usePublicSiteSettings";
import { toast } from "sonner";
import { api } from "@/lib/api";
import { enrollPasskey, passkeyAutofillAvailable, passkeyError, passkeysSupported, signInWithPasskey, startPasskeyAutofill } from "@/lib/passkeys";
import { deviceLabel, dismissPasskeyOffer, readRemember, shouldOfferPasskey, writeRemember } from "@/lib/loginComfort";
import { nextQuery, safeNextPath } from "@/lib/returnPath";
import { useReturnPurpose } from "@/hooks/useReturnPurpose";
import { ShortCaps } from "@/components/tls/ShortCaps";
import { useLatestRef } from "@/hooks/useLatestRef";
import { Shake } from "@/components/tls/motion/Shake";

const EMAIL_RE = /^[^\s@]+@[^\s@]+\.[^\s@]+$/;

export default function LoginPage() {
  useDocumentTitle("Anmelden", "Anmelden für Mitglieder und Community-User von THE LION SQUAD - eSPORTS.", { robots: "noindex, follow" });

  const { login, completeMfa, setUser, mfaTicket, setMfaTicket } = useAuth();
  const settings = usePublicSiteSettings();
  const [params] = useSearchParams();
  // Ziel nach dem Anmelden (#1225): nur ein Pfad auf dieser Website, sonst das Dashboard.
  const next = safeNextPath(params.get("next"));
  const purpose = useReturnPurpose(next, "login");
  const nav = useNavigate();
  // „Zurück zur Website“ (#1242): zur Seite, von der man kam; ohne Vorseite (direkt geöffnet) zur Startseite.
  const hasPreviousPage = useLocation().key !== "default";
  const backToSite = (event) => {
    if (!hasPreviousPage) return;
    event.preventDefault();
    nav(-1);
  };
  const [email, setEmail] = useState("");
  const [pw, setPw] = useState("");
  const [mfaCode, setMfaCode] = useState("");
  const [showPw, setShowPw] = useState(false);
  const { submitting: loading, submitOnce } = useSubmissionGuard();
  const [err, setErr] = useState(null);
  const [fieldErrors, setFieldErrors] = useState({});
  // Abgelehnte Anmeldungen zählen (#1680): jede neue schüttelt das Passwortfeld einmal kurz.
  const [rejected, setRejected] = useState(0);
  const [verificationRequired, setVerificationRequired] = useState(false);
  // Passkeys an dieser Website: "unknown" bis der Server antwortet, dann "on" oder "off".
  const [passkeyStatus, setPasskeyStatus] = useState(() => (passkeysSupported() ? "unknown" : "off"));
  const passkeysEnabled = passkeyStatus === "on";
  const [remember, setRemember] = useState(readRemember);
  const [offerPasskey, setOfferPasskey] = useState(false);
  const [enrolling, setEnrolling] = useState(false);
  // Vorschlag im E-Mail-Feld (#1520): "checking" bis klar ist, ob der Browser das kann, "on" solange er läuft,
  // "off" ohne ihn, "ended" wenn er von selbst endete (etwa nach einer Ablehnung durch den Server). Der Knopf
  // „Mit Passkey anmelden“ steht unabhängig davon immer da: nicht jeder Browser zeigt jeden Passkey im Feld.
  const [autofill, setAutofill] = useState("checking");
  const [autofillRound, setAutofillRound] = useState(0);
  // Neu starten nur nach einer Handlung: Passwort gescheitert, oder - höchstens einmal je Seitenaufruf - der
  // Fokus kehrt ins E-Mail-Feld zurück. So entsteht keine Schleife aus Optionen und Prüfung.
  const focusRestartsLeftRef = useRef(1);
  const rememberRef = useLatestRef(remember);
  const stopAutofillRef = useRef(null);
  const passwordForm = settings.password_login_enabled !== false;
  useEffect(() => {
    if (!passkeysSupported()) return;
    api.get("/auth/passkeys/status").then(({ data }) => setPasskeyStatus(data.enabled === true ? "on" : "off")).catch(() => setPasskeyStatus("off"));
  }, []);
  const passkeysOff = passkeyStatus === "off";

  const finishPasskeySignIn = (data) => {
    if (data.mfa_required) {
      setMfaTicket(data.mfa_ticket);
    } else {
      setUser(data);
      toast.success("Willkommen zurück!");
      nav(next);
    }
  };
  // Der Vorschlag läuft über mehrere Darstellungen - eine Anmeldung darüber nimmt das aktuelle Ziel (#937).
  const finishPasskeyRef = useLatestRef(finishPasskeySignIn);

  // Beendet den Vorschlag; das Promise ist erfüllt, wenn der Browser die Anfrage abgeschlossen hat.
  const stopAutofill = () => {
    const stop = stopAutofillRef.current;
    stopAutofillRef.current = null;
    return stop ? Promise.resolve(stop()) : Promise.resolve();
  };

  // Gespeicherte Passkeys schlägt der Browser im E-Mail-Feld von selbst vor (#348, #1520). Die Anfrage startet
  // sofort, ohne auf den Status zu warten: wer schnell ins Feld klickt, sieht den Vorschlag sonst erst beim zweiten
  // Mal. Die Prüfung am Server läuft über dieselbe Sperre wie das Formular - nie zwei Anmeldungen zugleich.
  useEffect(() => {
    if (passkeysOff || mfaTicket || !passwordForm) {
      setAutofill("off");
      return undefined;
    }
    let cancelled = false;
    setAutofill("checking");
    passkeyAutofillAvailable().then((available) => {
      if (cancelled) return;
      if (!available) { setAutofill("off"); return; }
      setAutofill("on");
      stopAutofillRef.current = startPasskeyAutofill({
        remember: () => rememberRef.current,
        exclusive: submitOnce,
        onSignedIn: (data) => finishPasskeyRef.current(data),
        // Kein onError: der stille Vorschlag zeigt nie eine Meldung (#1242) - Fehler gibt es nur nach dem Klick auf den Knopf.
        onEnd: () => {
          stopAutofillRef.current = null;
          setAutofill("ended");
        },
      });
    });
    return () => {
      cancelled = true;
      stopAutofill();
    };
  }, [passkeysOff, mfaTicket, passwordForm, autofillRound, submitOnce, rememberRef, finishPasskeyRef]);

  const restartAutofillOnFocus = () => {
    if (autofill !== "ended" || focusRestartsLeftRef.current < 1) return;
    focusRestartsLeftRef.current -= 1;
    setAutofillRound((round) => round + 1);
  };

  const changeRemember = (value) => {
    setRemember(value);
    writeRemember(value);
  };

  const passkeyLogin = async () => {
    setErr(null);
    // Es darf nur eine Passkey-Anfrage geben: erst die stille beenden und warten, bis der Browser sie abgeschlossen hat.
    const attempt = await submitOnce(async () => {
      await stopAutofill();
      return signInWithPasskey({ remember });
    });
    if (!attempt.started) return;
    if (attempt.error) {
      setErr(passkeyError(attempt.error));
      // Abgebrochen oder abgelehnt: der Vorschlag im E-Mail-Feld darf wieder laufen.
      setAutofillRound((round) => round + 1);
      return;
    }
    finishPasskeySignIn(attempt.value);
  };

  // Nach einer Anmeldung mit Passwort: einmal fragen, ob es nächstes Mal ohne geht.
  const afterPasswordLogin = async () => {
    let passkeyCount = 0;
    try {
      const { data } = await api.get("/auth/passkeys");
      passkeyCount = Array.isArray(data) ? data.length : 0;
    } catch {
      passkeyCount = 1; // im Zweifel nicht fragen
    }
    if (pw && shouldOfferPasskey({ supported: passkeysSupported(), enabled: passkeysEnabled, passkeyCount })) {
      setOfferPasskey(true);
      return;
    }
    nav(next);
  };

  const answerOffer = async (answer) => {
    if (answer === "setup") {
      setEnrolling(true);
      try {
        await enrollPasskey(deviceLabel(), pw);
        toast.success("Passkey eingerichtet – nächstes Mal reicht Fingerabdruck oder Gesicht.");
      } catch (error) {
        toast.error(passkeyError(error));
        dismissPasskeyOffer("later");
      } finally {
        setEnrolling(false);
      }
    } else {
      dismissPasskeyOffer(answer);
    }
    setPw("");
    nav(next);
  };

  const setField = (field, setter) => (value) => {
    setter(value);
    setErr(null);
    setVerificationRequired(false);
    setFieldErrors((current) => ({ ...current, [field]: null }));
  };

  const validate = () => {
    const errors = {};
    if (!email.trim()) errors["login-email"] = "Bitte gib deine E-Mail-Adresse ein.";
    else if (!EMAIL_RE.test(email.trim())) errors["login-email"] = "Bitte gib eine gültige E-Mail-Adresse ein.";
    if (!pw) errors["login-password"] = "Bitte gib dein Passwort ein.";

    setFieldErrors(errors);
    const firstError = ["login-email", "login-password"].find((id) => errors[id]);
    if (firstError) document.getElementById(firstError)?.focus();
    return Object.keys(errors).length === 0;
  };

  const submit = async (event) => {
    event.preventDefault();
    if (mfaTicket) {
      if (!mfaCode.trim()) {
        setErr("Bitte gib den sechsstelligen MFA- oder einen Wiederherstellungscode ein.");
        return;
      }
      const attempt = await submitOnce(() => completeMfa(mfaTicket, mfaCode.trim()));
      if (!attempt.started) return;
      const result = attempt.value;
      if (result?.ok) {
        toast.success("Anmeldung bestätigt.");
        await afterPasswordLogin();
      } else {
        setErr(result?.error || "MFA-Anmeldung fehlgeschlagen.");
      }
      return;
    }
    if (!validate()) return;

    setErr(null);
    // Erst innerhalb der Sperre beenden: prüft der Server gerade einen gewählten Passkey, bleibt der stehen.
    const attempt = await submitOnce(() => {
      stopAutofill();
      return login(email.trim(), pw, { remember });
    });
    if (!attempt.started) return;
    if (attempt.error) {
      setErr("Die Anmeldung konnte nicht abgeschlossen werden. Bitte versuche es erneut.");
      setAutofillRound((round) => round + 1);
      return;
    }
    const res = attempt.value;

    if (res.ok) {
      if (res.mfaRequired) {
        setMfaTicket(res.ticket);
        setErr(null);
        return;
      }
      toast.success("Willkommen zurück!");
      await afterPasswordLogin();
    } else {
      setErr(res.error);
      setRejected((count) => count + 1);
      setVerificationRequired(!!res.verificationRequired);
      // Das Passwort hat nicht gereicht: der Browser darf seine Passkeys wieder vorschlagen.
      setAutofillRound((round) => round + 1);
    }
  };

  if (offerPasskey) {
    return (
      <div className="min-h-screen bg-[#0A0A0A] text-white flex items-center justify-center p-6 bg-grid">
        <div className="w-full max-w-md border border-white/10 rounded-sm bg-[#121212] p-8 md:p-10" data-testid="passkey-offer">
          <div className="flex justify-center mb-8"><Logo size="xl" /></div>
          <h1 className="tls-type-title text-center"><ShortCaps>Nächstes Mal ohne Passwort?</ShortCaps></h1>
          <p className="tls-type-body text-white/65 text-center mt-3">
            Mit einem Passkey meldest du dich auf diesem Gerät mit Fingerabdruck, Gesicht oder Geräte-PIN an – schneller und sicherer als ein Passwort.
            Dein Passwort bleibt als zweiter Weg bestehen.
          </p>
          <div className="mt-8 space-y-3">
            <button type="button" disabled={enrolling} onClick={() => answerOffer("setup")} data-testid="passkey-offer-setup"
              className="tls-btn tls-btn--primary w-full py-3 font-bold uppercase tracking-wider rounded-sm disabled:opacity-50">{enrolling ? "Richte ein …" : "Jetzt einrichten"}</button>
            <button type="button" disabled={enrolling} onClick={() => answerOffer("later")} data-testid="passkey-offer-later"
              className="tls-btn tls-btn--quiet w-full py-3 font-bold uppercase tracking-wider rounded-sm disabled:opacity-50">Später</button>
            <button type="button" disabled={enrolling} onClick={() => answerOffer("never")} data-testid="passkey-offer-never"
              className="w-full tls-type-small text-white/45 hover:text-white">Nicht mehr fragen</button>
          </div>
        </div>
      </div>
    );
  }

  return (
    <div className="min-h-screen bg-[#0A0A0A] text-white flex items-center justify-center p-6 bg-grid">
      <div className="w-full max-w-md border border-white/10 rounded-sm bg-[#121212] p-8 md:p-10">
        <Link to="/" onClick={backToSite} data-testid="login-back" className="inline-flex min-h-11 items-center gap-2 -mt-3 mb-3 tls-type-small text-white/60 hover:text-white">
          <ArrowLeft className="w-4 h-4" aria-hidden="true" /> Zurück zur Website
        </Link>
        <div className="flex justify-center mb-8"><Logo size="xl" /></div>
        <h1 className="tls-type-title text-center"><ShortCaps>Anmelden</ShortCaps></h1>
        <p className="tls-type-small text-white/60 text-center mt-1">{mfaTicket ? "Gib den Code aus deiner Authenticator-App ein." : "Willkommen bei THE LION SQUAD - eSPORTS."}</p>
        {!mfaTicket && purpose && <p className="mt-4 border border-brand/30 bg-brand/5 rounded-sm px-3 py-2 tls-type-small text-white/85 text-center" data-testid="login-purpose">{purpose}</p>}

        {mfaTicket ? (
          <form onSubmit={submit} className="mt-8 space-y-4" noValidate>
            <AuthTextField
              id="login-mfa-code"
              label="MFA- oder Wiederherstellungscode"
              value={mfaCode}
              onChange={(value) => { setMfaCode(value); setErr(null); }}
              autoComplete="one-time-code"
              inputMode="text"
              required
              testId="login-mfa-code"
            />
            {err && <AuthFormAlert id="login-error">{err}</AuthFormAlert>}
            <button disabled={loading} type="submit" className="tls-btn tls-btn--primary w-full py-3 font-bold uppercase tracking-wider rounded-sm disabled:opacity-50" data-testid="login-mfa-submit">
              {loading ? "Prüfe …" : "Anmeldung bestätigen"}
            </button>
            <button type="button" disabled={loading} onClick={() => { setMfaTicket(""); setMfaCode(""); setErr(null); }} className="w-full tls-type-small text-white/45 hover:text-white">Zurück zur Anmeldung</button>
          </form>
        ) : settings.password_login_enabled !== false ? <form onSubmit={submit} className="mt-8 space-y-4" noValidate aria-describedby={err ? "login-error" : undefined}>
          <AuthTextField
            id="login-email"
            label="E-Mail"
            type="email"
            value={email}
            onChange={setField("login-email", setEmail)}
            onFocus={restartAutofillOnFocus}
            required
            autoComplete="username webauthn"
            description={autofill === "on" ? "Passkey gespeichert? Dann schlägt dein Browser ihn hier vor." : undefined}
            error={fieldErrors["login-email"]}
            testId="login-email"
          />
          <Shake trigger={rejected} data-testid="login-password-shake">
            <AuthPasswordField
              id="login-password"
              label="Passwort"
              value={pw}
              onChange={setField("login-password", setPw)}
              show={showPw}
              onToggle={() => setShowPw((value) => !value)}
              required
              autoComplete="current-password"
              error={fieldErrors["login-password"]}
              testId="login-password"
            />
          </Shake>
          <label className="flex items-start gap-2 tls-type-small text-white/75" htmlFor="login-remember">
            <input id="login-remember" type="checkbox" checked={remember} onChange={(e) => changeRemember(e.target.checked)} data-testid="login-remember" className="mt-0.5 accent-brand" />
            <span>Angemeldet bleiben <span className="block tls-type-small text-white/45">{remember ? "Auf diesem Gerät bleibst du angemeldet, solange du es alle paar Wochen benutzt." : "Du wirst abgemeldet, sobald du den Browser schließt – richtig für fremde Geräte."}</span></span>
          </label>
          {err && <AuthFormAlert id="login-error">{err}</AuthFormAlert>}
          {verificationRequired && (
            <div className="space-y-2 tls-type-small" data-testid="login-verification-recovery">
              <p className="text-white/70">Dein Konto bleibt bestehen. Bestätige zuerst deine E-Mail-Adresse; danach meldest du dich mit deinem bisherigen Passwort und gegebenenfalls MFA an.</p>
              <Link to="/verify-email" state={{ email: email.trim() }} className="inline-block py-2 text-brand underline">Bestätigungslink anfordern</Link>
            </div>
          )}
          <button
            data-testid="login-submit"
            disabled={loading}
            type="submit"
            className="tls-btn tls-btn--primary w-full py-3 font-bold uppercase tracking-wider rounded-sm disabled:opacity-50"
          >
            {loading ? "Melde an …" : "Anmelden"}
          </button>
        </form> : (
          <div className="mt-8 border border-white/10 bg-white/5 p-4 tls-type-small text-white/60" data-testid="password-login-disabled">
            Die Anmeldung mit E-Mail und Passwort ist derzeit deaktiviert.
          </div>
        )}
        {!mfaTicket && <GoogleAuthButton label="Mit Google anmelden" returnPath={next} intent="login" remember={remember} />}
        {/* Der sichtbare Weg zum Passkey (FIDO-Empfehlung, wie bei Google, GitHub, Apple): öffnet den Dialog des
            Browsers ohne E-Mail - mit allen Passkeys dieser Website, auch vom Handy oder Sicherheitsschlüssel. */}
        {!mfaTicket && passkeysEnabled && (
          <div className="mt-4 space-y-2">
            <button type="button" disabled={loading} onClick={passkeyLogin} data-testid="login-passkey"
              className="tls-btn tls-btn--secondary w-full min-h-11 py-3 rounded-sm font-bold disabled:opacity-50">Mit Passkey anmelden</button>
            {!passwordForm && err && <AuthFormAlert id="passkey-error">{err}</AuthFormAlert>}
          </div>
        )}
        <div className="mt-6 tls-type-small text-white/60 text-center space-y-2">
          {settings.registration_enabled !== false && (
            <div>Kein Konto? <Link to={`/register${nextQuery(next)}`} className="text-brand hover:text-white font-bold" data-testid="login-register-link">Registrieren</Link></div>
          )}
          <div><Link to="/forgot-password" className="text-white/45 hover:text-brand">Passwort vergessen?</Link></div>
          <div><Link to="/verify-email" state={{ email: email.trim() }} className="text-white/60 hover:text-brand">Keine Bestätigungs-E-Mail erhalten?</Link></div>
        </div>
      </div>
    </div>
  );
}
