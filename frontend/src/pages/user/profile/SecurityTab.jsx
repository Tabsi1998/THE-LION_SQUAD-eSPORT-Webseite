import { ShieldCheck } from "lucide-react";
import { useSearchParams } from "react-router-dom";
import { toast } from "sonner";
import { api } from "@/lib/api";
import { useConfirm } from "@/components/tls/ConfirmDialog";
import { GoogleAuthButton } from "@/components/tls/GoogleAuthButton";
import { MfaSetupPanel } from "@/components/tls/MfaSetupPanel";
import { PasskeysPanel } from "@/components/tls/PasskeysPanel";
import { Section } from "./fields";
import { PasswordPanel } from "./PasswordPanel";
import { SessionsPanel } from "./SessionsPanel";
import { KontoAngaben } from "../PrivacyAccountPage";

// Reiter Sicherheit (#258): Passwort, Passkeys, Zwei-Faktor, Google-Konto und
// angemeldete Geräte an einem Ort. Vorher standen Zwei-Faktor und Google
// unter Grunddaten und die Geräte hatten einen eigenen Reiter.
export function SecurityTab({ user, refresh, siteSettings }) {
  const confirm = useConfirm();
  const googleLinked = !!user?.google_linked;
  const googleOnly = user?.auth_provider === "google";
  const [params] = useSearchParams();
  // Von einer Adminseite hierher geschickt, weil Zwei-Faktor fehlt (#348).
  const sentHereForMfa = params.get("mfa") === "required";
  // Vom Hinweis im Adminbereich, solange Zwei-Faktor nur empfohlen ist (#2954).
  const sentHereRecommended = params.get("mfa") === "recommended";

  const unlinkGoogle = async () => {
    if (!await confirm({
      title: "Google trennen?",
      description: "Du kannst dich danach wieder mit E-Mail und Passwort anmelden.",
      confirmLabel: "Trennen",
    })) return;
    try {
      await api.post("/auth/google/unlink");
      await refresh();
      toast.success("Google-Verknüpfung entfernt.");
    } catch (e) {
      toast.error(e.response?.data?.detail || "Google konnte nicht getrennt werden.");
    }
  };

  return (
    <Section>
      <p className="tls-type-body text-white/60">Passwort, Passkeys, Zwei-Faktor, Google-Konto und angemeldete Geräte an einem Ort.</p>

      {/* Die Angaben zum Konto (#2059) - vorher unten auf „Meine Daten“. */}
      <KontoAngaben />

      {sentHereForMfa && (
        <div className="border border-warn/40 bg-warn/10 rounded-sm p-4 flex items-start gap-3" data-testid="profile-mfa-required">
          <ShieldCheck className="w-5 h-5 text-warn mt-0.5 shrink-0" />
          <div className="tls-type-small text-white/80">
            <strong>Für den Adminbereich brauchst du die Zwei-Faktor-Anmeldung.</strong> Richte sie unten ein (dauert zwei Minuten),
            melde dich danach einmal neu an – dann geht es weiter{params.get("next") ? ` zu ${params.get("next")}` : ""}.
          </div>
        </div>
      )}

      {sentHereRecommended && (
        <div className="border border-white/10 bg-white/[0.03] rounded-sm p-4 flex items-start gap-3" data-testid="profile-mfa-recommended">
          <ShieldCheck className="w-5 h-5 text-brand mt-0.5 shrink-0" />
          <div className="tls-type-small text-white/80">
            <strong>Zwei-Faktor wird für Admins empfohlen.</strong> Sie schützt dein Konto, falls jemand dein Passwort kennt. Die Verwaltung
            geht auch ohne – richte sie unten ein, wann es dir passt.
          </div>
        </div>
      )}

      <div id="passwort" className="scroll-mt-32"><PasswordPanel googleOnly={googleOnly} /></div>

      <PasskeysPanel />

      <MfaSetupPanel onChanged={refresh} highlight={sentHereForMfa} />

      {siteSettings?.google_linking_enabled !== false ? (
        <div className="border border-white/10 rounded-sm p-5 bg-[#0A0A0A]" data-testid="profile-google-link">
          <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-4">
            <div>
              <h3 className="tls-type-card mb-1">Google-Konto</h3>
              {googleLinked ? (
                <p className="tls-type-small text-ok" data-testid="profile-google-status">Verknüpft{user?.google_email ? ` · ${user.google_email}` : ""} · schnell anmelden mit einem Klick.</p>
              ) : (
                <p className="tls-type-small text-white/50" data-testid="profile-google-status">Verbinde dein Google-Konto, um dich künftig mit einem Klick anzumelden.</p>
              )}
            </div>
            {googleLinked ? (
              <button
                type="button"
                onClick={unlinkGoogle}
                disabled={googleOnly}
                title={googleOnly ? "Setze zuerst ein Passwort, dann kannst du Google trennen." : undefined}
                data-testid="profile-google-unlink"
                className="px-4 py-2.5 rounded-sm border border-live/40 text-live tls-type-label hover:bg-live/10 disabled:opacity-40 disabled:cursor-not-allowed shrink-0"
              >
                Trennen
              </button>
            ) : (
              <div data-testid="profile-google-link-button"><GoogleAuthButton label="Google verknüpfen" intent="link" onSuccess={refresh} /></div>
            )}
          </div>
        </div>
      ) : null}

      <SessionsPanel />
    </Section>
  );
}
