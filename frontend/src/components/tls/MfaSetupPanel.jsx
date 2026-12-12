import { useCallback, useEffect, useState } from "react";
import { QRCodeSVG } from "qrcode.react";
import { api, formatApiError } from "@/lib/api";
import { toast } from "sonner";

// Zwei-Faktor ist freiwillig - außer für den Adminbereich (#348). Ob er Pflicht ist, sagt der
// Server (`required_for_admin`): Ein Bereich kann auch aus einer Freigabe, einem Vorstandsposten
// oder einer Dolibarr-Funktion kommen, nicht nur aus der Rolle.
export function MfaSetupPanel({ onChanged, highlight = false }) {
  const [status, setStatus] = useState(null);
  const [password, setPassword] = useState("");
  const [code, setCode] = useState("");
  const [setup, setSetup] = useState(null);
  const [recoveryCodes, setRecoveryCodes] = useState([]);
  const [busy, setBusy] = useState(false);
  // Ohne Stand sähe die Seite aus wie „noch nicht eingerichtet“ - das sagt sie jetzt offen und bietet einen neuen Versuch
  // an (#937).
  const [loadFailed, setLoadFailed] = useState(false);

  const load = useCallback(async () => {
    try {
      const { data } = await api.get("/auth/mfa/status");
      setStatus(data);
      setLoadFailed(false);
    } catch {
      setLoadFailed(true);
    }
  }, []);
  useEffect(() => { load(); }, [load]);
  const required = !!status?.required_for_admin;
  // Adminbereich, aber Zwei-Faktor nur empfohlen (#2954): eigener Satz, nichts gesperrt.
  const recommended = !required && !!status?.recommended_for_admin;

  const begin = async () => {
    setBusy(true);
    try {
      const { data } = await api.post("/auth/mfa/setup", { current_password: password });
      setSetup(data);
      setPassword("");
      setCode("");
    } catch (error) {
      toast.error(formatApiError(error.response?.data?.detail) || "MFA-Einrichtung fehlgeschlagen.");
    } finally { setBusy(false); }
  };

  const enable = async () => {
    setBusy(true);
    try {
      const { data } = await api.post("/auth/mfa/enable", { code });
      setRecoveryCodes(data.recovery_codes || []);
      setSetup(null);
      setCode("");
      await load();
      await onChanged?.();
      toast.success("MFA aktiviert. Speichere jetzt die Wiederherstellungscodes.");
    } catch (error) {
      toast.error(formatApiError(error.response?.data?.detail) || "Code ist ungültig.");
    } finally { setBusy(false); }
  };

  const disable = async () => {
    setBusy(true);
    try {
      await api.post("/auth/mfa/disable", { current_password: password, code });
      setPassword("");
      setCode("");
      await onChanged?.();
      toast.success("MFA deaktiviert. Bitte melde dich neu an.");
      window.location.assign("/login");
    } catch (error) {
      toast.error(formatApiError(error.response?.data?.detail) || "MFA konnte nicht deaktiviert werden.");
    } finally { setBusy(false); }
  };

  const copyRecoveryCodes = async () => {
    await navigator.clipboard.writeText(recoveryCodes.join("\n"));
    toast.success("Wiederherstellungscodes kopiert.");
  };

  return (
    <div className={`border rounded-sm p-5 space-y-4 ${required || highlight ? "border-warn/40 bg-warn/5" : "border-white/10 bg-[#0A0A0A]"}`} data-testid="profile-mfa-panel">
      <div>
        <h3 className="tls-type-card">Zwei-Faktor-Anmeldung</h3>
        <p className="tls-type-small text-white/55 mt-1" data-testid="profile-mfa-intro">
          {required
            ? "Für deinen Adminbereich Pflicht. Du brauchst eine Authenticator-App (z. B. Google Authenticator, Aegis, 2FAS); die Einmalcodes bewahrst du offline auf."
            : recommended
              ? "Für deinen Adminbereich empfohlen, aber keine Pflicht. Beim Anmelden fragt die Seite dann zusätzlich nach einem Code aus deiner Authenticator-App."
              : "Freiwillig. Beim Anmelden fragt die Seite dann zusätzlich nach einem Code aus deiner Authenticator-App. Ein Passkey schützt dein Konto genauso gut und ist bequemer."}
        </p>
      </div>
      {loadFailed ? (
        <p className="tls-type-small text-warn" role="alert" data-testid="profile-mfa-load-failed">
          Der Stand der Zwei-Faktor-Anmeldung lässt sich gerade nicht laden.{" "}
          <button type="button" onClick={load} className="font-bold text-brand hover:underline" data-testid="profile-mfa-retry">Nochmal versuchen</button>
        </p>
      ) : null}
      {recoveryCodes.length > 0 ? (
        <div className="space-y-3">
          <div className="tls-type-small text-warn font-bold">Diese Codes werden nur einmal angezeigt.</div>
          <pre className="grid grid-cols-2 gap-2 bg-black/40 border border-white/10 p-4 text-center tls-type-label select-all">{recoveryCodes.join("\n")}</pre>
          <button type="button" onClick={copyRecoveryCodes} className="tls-btn tls-btn--primary px-4 py-2 tls-type-label rounded-sm">Codes kopieren</button>
        </div>
      ) : status?.enabled ? (
        <div className="space-y-3">
          <p className="tls-type-small text-ok">MFA ist aktiviert · {status.recovery_codes_remaining} Wiederherstellungscodes verbleiben.</p>
          {required && !status.session_verified && <p className="tls-type-small text-warn">Melde dich einmal neu an, um den Adminbereich freizuschalten.</p>}
          <input type="password" value={password} onChange={(e) => setPassword(e.target.value)} placeholder="Aktuelles Passwort" autoComplete="current-password" className="w-full bg-black/40 border border-white/10 px-3 py-2.5" />
          <input value={code} onChange={(e) => setCode(e.target.value)} placeholder="MFA- oder Wiederherstellungscode" autoComplete="one-time-code" className="w-full bg-black/40 border border-white/10 px-3 py-2.5" />
          <button type="button" disabled={busy || !password || !code} onClick={disable} className="tls-btn tls-btn--danger px-4 py-2 tls-type-label disabled:opacity-40 rounded-sm">MFA deaktivieren</button>
        </div>
      ) : setup ? (
        <div className="space-y-4">
          <div className="bg-white p-3 w-fit"><QRCodeSVG value={setup.provisioning_uri} size={180} level="M" /></div>
          <div><div className="tls-type-small text-white/45">Manueller Schlüssel</div><code className="tls-type-small break-all select-all">{setup.secret}</code></div>
          <input value={code} onChange={(e) => setCode(e.target.value)} placeholder="Sechsstelliger Code" inputMode="numeric" autoComplete="one-time-code" className="w-full bg-black/40 border border-white/10 px-3 py-2.5" />
          <button type="button" disabled={busy || !code} onClick={enable} className="tls-btn tls-btn--primary px-4 py-2 tls-type-label disabled:opacity-40">MFA bestätigen</button>
        </div>
      ) : (
        <div className="space-y-3">
          <p className={`tls-type-small ${required ? "text-warn" : "text-white/60"}`}>{required ? "Noch nicht eingerichtet. Bis dahin bleibt dein Adminbereich gesperrt." : "Noch nicht eingerichtet."}</p>
          <input type="password" value={password} onChange={(e) => setPassword(e.target.value)} placeholder="Aktuelles Passwort" autoComplete="current-password" className="w-full bg-black/40 border border-white/10 px-3 py-2.5" />
          <button type="button" disabled={busy || !password} onClick={begin} className="tls-btn tls-btn--primary px-4 py-2 tls-type-label disabled:opacity-40 rounded-sm">MFA einrichten</button>
        </div>
      )}
    </div>
  );
}
