import { useState } from "react";
import { useNavigate, useSearchParams } from "react-router-dom";
import { api, formatRequestError } from "@/lib/api";
import { useAuth } from "@/context/AuthContext";
import { PublicLayout } from "@/components/tls/PublicLayout";
import { ShortCaps } from "@/components/tls/ShortCaps";
import { safeNextPath } from "@/lib/returnPath";
import { USERNAME_RULE_HINT, usernameProblem } from "@/lib/username";
import { toast } from "sonner";

// Benutzername wählen (#2700, Entscheidung 01.12.2026): Der Benutzername steht bei Turnieren, Teams, Chats und Ranglisten
// immer da. Neue Google-Konten kommen nach dem ersten Anmelden hierher (ProtectedRoute, GoogleAuthButton), ältere mit
// automatisch vergebenem Namen über den Hinweis in Mein Bereich. Vorausgefüllt ist der Vorschlag des Servers - übernehmen
// bestätigt ihn (POST /users/me/username). Ändern geht später in den Grunddaten, höchstens alle 30 Tage (PUT, BasicTab).
export default function UsernamePage() {
  const { user, refresh } = useAuth();
  const navigate = useNavigate();
  const [params] = useSearchParams();
  const [name, setName] = useState(user?.username || "");
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  const next = safeNextPath(params.get("next") || "/dashboard");

  const submit = async (event) => {
    event.preventDefault();
    const problem = usernameProblem(name);
    if (problem) {
      setError(problem);
      return;
    }
    setBusy(true);
    setError("");
    try {
      await api.post("/users/me/username", { username: name.trim() });
      await refresh();
      toast.success("Dein Benutzername ist gespeichert.");
      navigate(next, { replace: true });
    } catch (failure) {
      setError(formatRequestError(failure, "Der Benutzername konnte nicht gespeichert werden."));
    } finally {
      setBusy(false);
    }
  };

  return (
    <PublicLayout>
      <main className="max-w-2xl mx-auto px-4 py-16">
        <div className="border border-[#29B6E8]/25 bg-[#121212] rounded-sm p-6 md:p-8" data-testid="username-choice">
          <span className="tls-type-label text-[#29B6E8]">Benutzername</span>
          <h1 className="tls-type-title mt-2"><ShortCaps>Dein Benutzername</ShortCaps></h1>
          <p className="mt-3 tls-type-body text-white/60">
            Dein Benutzername steht bei Turnieren, Teams, Chats und Ranglisten – für alle sichtbar, auch wenn dein Profil privat ist.
            Wir haben dir einen neutralen Namen vorgeschlagen: Ändere ihn oder übernimm ihn so. Ändern kannst du ihn später in den Grunddaten, höchstens alle 30 Tage.
          </p>
          <form onSubmit={submit} className="mt-6 space-y-4" noValidate>
            <label className="block">
              <span className="block tls-type-label text-white/60 mb-1">Benutzername</span>
              <input
                value={name}
                onChange={(event) => { setName(event.target.value); setError(""); }}
                autoComplete="username"
                autoCapitalize="none"
                spellCheck={false}
                maxLength={32}
                aria-invalid={Boolean(error)}
                aria-describedby="username-choice-rule"
                data-testid="username-choice-input"
                className="w-full bg-[#0A0A0A] border border-white/10 px-3 py-2 rounded-sm"
              />
              <span id="username-choice-rule" className="mt-1 block tls-type-small text-quiet">{USERNAME_RULE_HINT}</span>
            </label>
            {error ? <p role="alert" data-testid="username-choice-error" className="tls-type-small text-warn">{error}</p> : null}
            <button disabled={busy} data-testid="username-choice-submit" className="tls-btn tls-btn--primary w-full py-3 font-black uppercase tracking-wider disabled:opacity-40">
              {busy ? "Speichere …" : "Übernehmen und weiter"}
            </button>
          </form>
        </div>
      </main>
    </PublicLayout>
  );
}
