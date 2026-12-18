import { adminWithoutSecondFactor, areasOf, canUseArea, hasArea, isAnyAdmin } from "@/lib/permissions";
import { clearRecentSearches } from "@/lib/recentSearches";
import { clearOfflineCard, offlineCardOwner } from "@/lib/memberCardOffline";
import { forgetWebPush } from "@/lib/webPush";
import { clearMomentMarks } from "@/lib/momentMarks";
import { gemeinsamKonto } from "@/lib/gemeinsamLaden";
import { forgetAllAccess } from "@/lib/eventAccess";
import { safeNextPath } from "@/lib/returnPath";
import { createContext, useContext, useEffect, useState, useCallback } from "react";
import { api, formatApiError } from "@/lib/api";
import { normalizeApiPath } from "@/lib/apiInvalidation";
import { useApiInvalidation } from "@/hooks/useApiInvalidation";
import { toast } from "sonner";

const AuthContext = createContext(null);

export function AuthProvider({ children }) {
  // Konto und `signOutTo` - wohin nach einem gewollten Abmelden (#2390): Die Navigation dorthin ist in React Router ein
  // Übergang und kommt nach dem leeren Konto an. Die geschützte Seite, die gerade offen war, schickt sonst zur Anmeldung
  // statt dorthin (ProtectedRoute). Gilt bis zur nächsten Anmeldung.
  // Beides in einem Zustand: Ein Konto setzt das Ziel im selben Schritt zurück. Früher tat das ein Effekt nach dem
  // Zeichnen - lief er erst nach einem schnellen Abmelden (unter Last), löschte er dessen frisches Ziel wieder.
  const [session, setSession] = useState({ user: undefined, signOutTo: null });
  const { user, signOutTo } = session;
  const setUser = useCallback((next) => {
    setSession((current) => {
      const nextUser = typeof next === "function" ? next(current.user) : next;
      const nextSignOutTo = nextUser ? null : current.signOutTo;
      if (nextUser === current.user && nextSignOutTo === current.signOutTo) return current;
      return { user: nextUser, signOutTo: nextSignOutTo };
    });
  }, []);
  const [error, setError] = useState(null);
  const [googleProcessing, setGoogleProcessing] = useState(false);
  const [mfaTicket, setMfaTicket] = useState("");

  const fetchMe = useCallback(async () => {
    try {
      let response = await api.get("/auth/me");
      if (response.headers?.["x-session-refresh"] === "required") {
        await api.post("/auth/refresh", null, { skipInvalidation: true });
        response = await api.get("/auth/me");
      }
      setUser(response.data || null);
    } catch {
      setUser(null);
    }
  }, [setUser]);

  useEffect(() => {
    sessionStorage.removeItem("tls.mfa.ticket");
    fetchMe();
  }, [fetchMe]);

  // Ein anderes Konto am selben Browser: die Mitgliedskarte des vorigen geht weg (#1256).
  useEffect(() => {
    const owner = offlineCardOwner();
    if (user?.id && owner && owner !== user.id) clearOfflineCard();
  }, [user?.id]);

  // Die geteilte Ablage von Mein Bereich (#2059) gilt nur für ein Konto: ein anderes oder keines leert sie, eine noch
  // laufende Antwort für das vorige wird verworfen. Solange die Sitzung noch geprüft wird (undefined), bleibt sie.
  const accountId = user === undefined ? undefined : user?.id || null;
  useEffect(() => {
    if (accountId !== undefined) gemeinsamKonto(accountId);
  }, [accountId]);

  const googleAuthenticate = useCallback(async (credential, options = {}) => {
    setGoogleProcessing(true);
    setError(null);
    try {
      const { data } = await api.post("/auth/google/session", {
        credential,
        intent: options.intent || "login",
        accept_privacy: !!options.acceptPrivacy,
        accept_terms: !!options.acceptTerms,
        newsletter_consent: !!options.newsletterConsent,
        remember: options.remember !== false,
      });
      if (data?.mfa_required) return { ok: true, mfaRequired: true, ticket: data.mfa_ticket };
      setUser(data);
      return { ok: true, data };
    } catch (e) {
      const msg = formatApiError(e.response?.data?.detail) || "Google-Anmeldung fehlgeschlagen.";
      setError(msg);
      return { ok: false, error: msg };
    } finally {
      setGoogleProcessing(false);
    }
  }, [setUser]);

  const googleLink = useCallback(async (credential) => {
    setGoogleProcessing(true);
    setError(null);
    try {
      const { data } = await api.post("/auth/google/link", { credential, intent: "link" });
      await fetchMe();
      return { ok: true, data };
    } catch (e) {
      const msg = formatApiError(e.response?.data?.detail) || "Google-Verknüpfung fehlgeschlagen.";
      setError(msg);
      return { ok: false, error: msg };
    } finally {
      setGoogleProcessing(false);
    }
  }, [fetchMe]);
  const userId = user?.id;
  const refreshCurrentUser = useCallback((event) => {
    const path = normalizeApiPath(event?.path);
    if (path === "auth/me" || path === "users/me" || path.startsWith("auth/")) {
      return fetchMe();
    }
    if (path.startsWith("membership/applications")) {
      return fetchMe();
    }
    if (userId && (path === `users/${userId}` || path === `membership/user/${userId}`)) {
      return fetchMe();
    }
    return undefined;
  }, [fetchMe, userId]);
  useApiInvalidation(refreshCurrentUser, ["auth", "users", "membership"]);

  const login = async (email, password, { remember = true } = {}) => {
    setError(null);
    try {
      const { data } = await api.post("/auth/login", { email, password, remember });
      if (data?.mfa_required) {
        return { ok: true, mfaRequired: true, ticket: data.mfa_ticket };
      }
      setUser(data);
      return { ok: true };
    } catch (e) {
      const msg = formatApiError(e.response?.data?.detail) || e.message;
      setError(msg);
      return {
        ok: false,
        error: msg,
        verificationRequired: e.response?.status === 403 && (
          e.response?.headers?.["x-auth-error"] === "email_verification_required"
          || /^E-Mail-Adresse noch nicht bestätigt\./.test(msg)
        ),
      };
    }
  };

  const completeMfa = async (ticket, code) => {
    setError(null);
    try {
      const { data } = await api.post("/auth/mfa/complete", { ticket, code, client: "web" });
      setMfaTicket("");
      setUser(data);
      return { ok: true, data };
    } catch (e) {
      const msg = formatApiError(e.response?.data?.detail) || "MFA-Code konnte nicht bestätigt werden.";
      setError(msg);
      return { ok: false, error: msg };
    }
  };

  const register = async (payload) => {
    setError(null);
    try {
      const { data } = await api.post("/auth/register", payload);
      if (data?.verification_required) setUser(null);
      else setUser(data);
      return { ok: true, data };
    } catch (e) {
      const msg = formatApiError(e.response?.data?.detail) || e.message;
      setError(msg);
      // `cause`: der Spamschutz (#2067) erkennt daran, ob Turnstile nachträglich verlangt wird.
      return { ok: false, error: msg, cause: e };
    }
  };

  // Was das Konto auf diesem Gerät hinterlässt.
  const clearDevice = (to) => {
    setMfaTicket("");
    // In einem Zustand mit dem leeren Konto - die offene geschützte Seite sieht beides zugleich.
    // Nur Pfade auf dieser Website - nie eine fremde Adresse, auch wenn `to` einmal aus einer URL käme.
    setSession({ user: null, signOutTo: safeNextPath(to, "/") });
    gemeinsamKonto(null);
    // Die letzten Suchen (#1145) und die gespeicherte Mitgliedskarte (#1256) gehen mit dem Konto.
    clearRecentSearches();
    clearOfflineCard();
    // Saisonende-Moment (#1639): Geräte-Schlüssel und Fertig-Marken gehören der Person - weg mit dem Konto.
    clearMomentMarks();
    // Persönliche Links von Begleitpersonen (#2615): die nächste Person im Tab sieht nicht die Sicht der Begleitung.
    forgetAllAccess();
    // Browser-Benachrichtigungen (#1163): dieser Browser bekommt nach dem Abmelden nichts mehr - der Server löscht seine Seite mit.
    void forgetWebPush();
  };

  // Scheitert das Abmelden am Server, bleibt die Sitzung sichtbar (mit Meldung): das Sitzungs-Cookie gilt dort weiter,
  // ein leeres Gerät täuschte ein Abmelden nur vor. Anders nach „Konto löschen“ (`afterDelete`, #2059): da hat der
  // Server alle Sitzungen schon beendet - das Gerät wird immer geleert, ohne zweite Meldung neben „Dein Konto ist gelöscht.“.
  // `to`: wohin es danach geht - die offene geschützte Seite leitet dann dorthin statt zur Anmeldung (#2390).
  const logout = async ({ afterDelete = false, to = "/" } = {}) => {
    try {
      await api.post("/auth/logout");
      clearDevice(to);
      return true;
    } catch (e) {
      if (afterDelete) {
        clearDevice(to);
        return true;
      }
      const msg = formatApiError(e.response?.data?.detail) || "Logout fehlgeschlagen.";
      setError(msg);
      toast.error(msg);
      return false;
    }
  };

  // Rechte nach Bereichen (#287): der Server schickt `areas` mit, sonst aus der Rolle.
  const areas = areasOf(user);
  const can = (...wanted) => hasArea(user, ...wanted);
  const isAdmin = Boolean(user) && isAnyAdmin(user);
  // Adminbereich, aber noch ohne bestätigte Zwei-Faktor-Anmeldung (#1028): Menüs zeigen „2FA einrichten“ statt „Admin“.
  const adminNeedsSecondFactor = adminWithoutSecondFactor(user);
  // Turnierleitung über alle Turniere - wie im Server nur mit bestätigter Zwei-Faktor-Anmeldung (#1028). Globale
  // Aktionen (neues Turnier, Löschen, Einstellungen, Team) hängen daran, nicht an „irgendein Adminbereich“.
  const isTournamentLead = canUseArea(user, "tournaments");
  const isModerator = Boolean(user) && (user.is_tournament_staff || isAdmin || hasArea(user, "moderation"));
  const isSuperAdmin = user?.role === "superadmin";
  const isClubMember = !!user?.is_club_member;
  const userType = user?.user_type || (user ? "community_user" : "guest");

  return (
    <AuthContext.Provider value={{ user, setUser, login, completeMfa, mfaTicket, setMfaTicket, register, logout, signOutTo, error, isAdmin, adminNeedsSecondFactor, isTournamentLead, isModerator, isSuperAdmin, isClubMember, areas, can, userType, refresh: fetchMe, googleAuthenticate, googleLink, googleProcessing }}>
      {children}
    </AuthContext.Provider>
  );
}

export const useAuth = () => {
  const ctx = useContext(AuthContext);
  if (!ctx) throw new Error("useAuth must be used within AuthProvider");
  return ctx;
};

// Für Seiten, die auch ohne Anmeldeprovider laufen (Tests, Einbettungen): null statt Fehler.
export const useOptionalAuth = () => useContext(AuthContext) || null;
