import { useState } from "react";
import { Link } from "react-router-dom";
import { toast } from "sonner";
import { api, formatRequestError } from "@/lib/api";
import { formatDate } from "@/lib/datetime";
import { usernameProblem } from "@/lib/username";
import { usePrompt } from "@/components/tls/ConfirmDialog";
import { useSubmissionGuard } from "@/hooks/useSubmissionGuard";
import { FieldError } from "./fields";

// Benutzername ändern (#2700, Entscheidung Fabian Runde 4): in den Grunddaten, höchstens alle 30 Tage (der Server prüft es,
// PUT /users/me/username). Der alte Profil-Link führt 90 Tage zum neuen Namen, so lange bekommt den alten niemand sonst.
// Ein automatisch vergebener Name wird zuerst gewählt (/benutzername) - das erste Wählen zählt nicht als Änderung.
export const USERNAME_CHANGE_DAYS = 30;

/** Ab wann der Name nach der letzten Änderung wieder geändert werden kann - `null`, wenn es jetzt geht. */
export function usernameLockedUntil(changedAt, now = new Date()) {
  if (!changedAt) return null;
  const changed = new Date(changedAt);
  if (Number.isNaN(changed.getTime())) return null;
  const until = new Date(changed.getTime() + USERNAME_CHANGE_DAYS * 24 * 60 * 60 * 1000);
  return until > now ? until : null;
}

export function UsernameField({ user, onChanged }) {
  const prompt = usePrompt();
  const { submitting, submitOnce } = useSubmissionGuard();
  const [error, setError] = useState("");
  const current = user?.username || "";
  if (!current) return null;
  const lockedUntil = usernameLockedUntil(user.username_changed_at);
  const mustChoose = user.username_chosen === false;

  const change = async () => {
    setError("");
    const wanted = await prompt({
      title: "Benutzernamen ändern",
      label: "Neuer Benutzername",
      description: `Danach geht es erst in ${USERNAME_CHANGE_DAYS} Tagen wieder. Dein alter Profil-Link führt 90 Tage zum neuen Namen; so lange bekommt den alten niemand sonst. Alte Turnier- und Event-Anmeldungen behalten den bisherigen Namen.`,
      defaultValue: current,
      multiline: false,
      required: true,
      confirmLabel: "Ändern",
      validate: (value) => (value.trim() === current ? "Das ist schon dein Benutzername." : usernameProblem(value) || ""),
    });
    if (!wanted) return;
    const attempt = await submitOnce(() => api.put("/users/me/username", { username: wanted.trim() }));
    if (!attempt.started) return;
    if (attempt.error) {
      setError(formatRequestError(attempt.error, "Der Benutzername konnte nicht geändert werden."));
      return;
    }
    await onChanged?.();
    toast.success("Dein Benutzername ist geändert.");
  };

  return (
    <div role="group" aria-labelledby="profile-username-title" data-testid="profile-username">
      <div id="profile-username-title" className="tls-type-label text-white/60 mb-1.5">Benutzername</div>
      <div className="flex flex-wrap items-center gap-3">
        <span className="font-bold break-all" data-testid="profile-username-current">{current}</span>
        {mustChoose ? (
          <Link to="/benutzername?next=%2Fmein-bereich%2Fprofil" data-testid="profile-username-choose" className="tls-btn tls-btn--secondary inline-flex min-h-11 items-center px-4 py-2 rounded-sm tls-type-label">
            Benutzername wählen
          </Link>
        ) : (
          <button type="button" onClick={change} disabled={Boolean(lockedUntil) || submitting} data-testid="profile-username-change" className="tls-btn tls-btn--secondary inline-flex min-h-11 items-center px-4 py-2 rounded-sm tls-type-label disabled:opacity-50 disabled:cursor-not-allowed">
            Ändern
          </button>
        )}
      </div>
      <p className="tls-type-small text-white/45 mt-1.5" data-testid="profile-username-hint">
        {lockedUntil
          ? `Steht bei Turnieren, Teams, Chats und Ranglisten. Wieder änderbar ab ${formatDate(lockedUntil, { relative: false })}.`
          : `Steht bei Turnieren, Teams, Chats und Ranglisten. Ändern geht höchstens alle ${USERNAME_CHANGE_DAYS} Tage.`}
      </p>
      <FieldError message={error} testId="profile-username-error" />
    </div>
  );
}
