// Rundgang für neue Konten (#2690): wer ihn wann sieht und was der Server sich merkt (backend/services/onboarding.py).
// - Von selbst nur für Konten, die angelegt wurden, seit es den Rundgang gibt (`onboarding_auto` am Konto), und nur,
//   solange er nie erschienen ist - gemerkt am Konto, nicht im Browser, damit er auf dem Handy nicht wiederkommt.
// - Ältere Konten sehen in Mein Bereich nur den Hinweis „Kurzer Rundgang?“ (GET /users/me/onboarding → `hint`).
// - „Rundgang wiederholen“ in den Grunddaten startet ihn jederzeit (`startOnboarding`).
// - Bis zum Ende durchgegangen, setzt der Server den Erfolg „Rundgang“; Überspringen ruft das nie.
import { api } from "@/lib/api";

export const ONBOARDING_START_EVENT = "tls:onboarding-start";

// Hier erscheint er nicht von selbst: Verwaltung, Anzeigen, Druck, Einrichtung, Einwilligung und die Seiten rund um
// die Anmeldung - dort hat die Person gerade etwas anderes zu tun.
const QUIET_PREFIXES = ["/admin", "/display", "/print", "/setup", "/consent", "/benutzername", "/login", "/register", "/forgot-password",
  "/reset-password", "/verify-email", "/karte/pruefen", "/newsletter/abbestellen", "/sammel-mail"];

export function onboardingQuiet(pathname = "") {
  return QUIET_PREFIXES.some((prefix) => pathname === prefix || pathname.startsWith(`${prefix}/`));
}

/** Kommt der Rundgang für dieses Konto jetzt von selbst? */
export function onboardingDue(user) {
  return Boolean(user?.id && user.onboarding_auto === true && !user.onboarding_seen_at && !user.onboarding_completed_at);
}

/** Den Rundgang starten - von „Rundgang wiederholen“ oder dem Hinweis in Mein Bereich. `returnTo` liefert das Ziel für den
 *  Fokus danach, falls der Knopf, von dem aus gestartet wurde, dann nicht mehr da ist. */
export function startOnboarding({ returnTo = null } = {}, win = typeof window === "undefined" ? null : window) {
  win?.dispatchEvent(new CustomEvent(ONBOARDING_START_EVENT, { detail: { returnTo } }));
}

// Die Felder, die der Server zurückgibt, kommen ins Konto der Seite - so weiß sie sofort, dass er gesehen ist.
export function onboardingFields(data) {
  if (!data || typeof data !== "object") return {};
  return { onboarding_seen_at: data.seen_at || null, onboarding_completed_at: data.completed_at || null, onboarding_hint_closed_at: data.hint_closed_at || null };
}

export async function loadOnboardingState() {
  const { data } = await api.get("/users/me/onboarding", { skipInvalidation: true });
  return data && typeof data === "object" && !Array.isArray(data) ? data : null;
}

export async function markOnboardingSeen() {
  const { data } = await api.post("/users/me/onboarding/seen", null, { skipInvalidation: true });
  return data;
}

export async function closeOnboardingHint() {
  const { data } = await api.post("/users/me/onboarding/hint/close", null, { skipInvalidation: true });
  return data;
}

export async function finishOnboarding(steps) {
  const { data } = await api.post("/users/me/onboarding/complete", { steps }, { skipInvalidation: true });
  return data;
}
