import { useState } from "react";
import { Navigate, useLocation } from "react-router-dom";
import { useAuth } from "@/context/AuthContext";
import { ADMIN_AREAS, MFA_AREAS, adminHome, hasArea, hasLeagueStaff, hasSeriesCaptain, isAnyAdmin, leadWithoutSecondFactor, mfaSetupPath, needsSecondFactor } from "@/lib/permissions";
import { SkeletonDetailHeader } from "@/components/tls/Skeleton";

// Rechte nach Bereichen (#287): `requireArea` verlangt einen der genannten
// Bereiche (Turnierleitung, Redaktion, Vereinsverwaltung, System, Moderation).
// `requireAdmin` heißt „irgendein Adminbereich“, `requireClubAdmin` bleibt als
// Kurzform für System. Zwei-Faktor ist Pflicht für alles außer Moderation.
// `requireTournamentStaff` öffnet die Turnierseiten (Turniere, Fast Lap, Stationen,
// Turnierbaum-TV) für die Turnierleitung und für Helfer mit Einsatz - Moderation oder ein anderer
// Adminbereich allein nicht. Die Turnierleitung braucht dafür, wie im Server, die bestätigte
// Zwei-Faktor-Anmeldung (#1028); Helfer nicht - auch eine Turnierleitung mit eigenem Einsatz
// (`has_staff_assignment`) kommt ohne Zwei-Faktor in diesen Einsatz, die Seiten zeigen ihr dann nur dessen Aktionen.
// `adminHome` ist der Eingang /admin (#1352): die Startseite für Verwaltungsbereiche, „Mein Dienst“ für Helfer, die
// Meldungen für Moderation, sonst „Kein Zugriff“ mit dem freundlichen Satz (`adminHome` in lib/permissions).
// `requireDuty` öffnet „Mein Dienst“ für alle mit einem Dienst - Helfer, Moderation oder Verwaltung.
// `allowSeriesCaptain` (#1749) öffnet eine Seite mit `requireArea` zusätzlich für Captains externer Serien - wie im
// Server nur mit bestätigter Zwei-Faktor-Anmeldung; welche Serie, prüft der Server bei jedem Aufruf.
// `allowLeagueStaff` (#2203) öffnet eine Seite für den Bereich Ligen und für Zuständige einer Liga - nur mit bestätigter
// Zwei-Faktor-Anmeldung; welche Liga und welche Zuständigkeit, prüft der Server bei jedem Aufruf. Auf einer Seite mit Bereich reicht
// die Zuständigkeit auch neben anderen Bereichen und einem Einsatz (#2230); der Turnier-Weg einer Staffel fragt keinen Bereich und
// lässt Turnierleitung und Helfer ihren eigenen Weg gehen.

export function ProtectedRoute({ children, requireArea = null, requireAdmin = false, requireClubAdmin = false, requireMember = false, requireTournamentStaff = false, adminHome: entrance = false, requireDuty = false, allowSeriesCaptain = false, allowLeagueStaff = false }) {
  const { user, signOutTo } = useAuth();
  const loc = useLocation();
  // War diese Seite schon mit Konto offen? Dann ist ein leeres Konto ein Abmelden auf dieser Seite (#2390).
  // Ob diese Seite schon mit Konto stand - als State, weil das Rendern es liest (#3188).
  const [shownWithUser, setShownWithUser] = useState(false);
  if (user && !shownWithUser) setShownWithUser(true);
  const wantedAreas = requireArea ? [requireArea].flat() : requireClubAdmin ? ["system"] : requireAdmin ? ADMIN_AREAS : [];
  if (user === undefined) {
    return (
      <div className="min-h-screen bg-[#0A0A0A] px-4 sm:px-6 lg:px-8 py-16 max-w-5xl mx-auto">
        <SkeletonDetailHeader label="Lade Anmeldung" />
      </div>
    );
  }
  // Gewollt abgemeldet (Abmelden, „Konto löschen“, neues Passwort; #2390): dorthin, wohin das Abmelden führt. Der Weg
  // dorthin ist ein Übergang und kommt erst nach dem leeren Konto an - ohne das leitete diese Seite vorher zur Anmeldung.
  // Wer später abgemeldet eine geschützte Seite öffnet, kommt wie immer zur Anmeldung.
  if (!user && signOutTo && shownWithUser) return <Navigate to={signOutTo} replace />;
  // Das ganze Ziel mit Reiter und Anker (#2059): /einstellungen/rechnungen?tab=gewinne kommt nach dem Login wieder dort an.
  // safeNextPath (lib/returnPath.js) lässt beim Login nur Pfade dieser Website durch.
  if (!user) return <Navigate to={`/login?next=${encodeURIComponent(`${loc.pathname}${loc.search}${loc.hash}`)}`} replace />;
  if (user.consent_required && loc.pathname !== "/consent") {
    return <Navigate to="/consent" replace />;
  }
  // Neues Google-Konto (#2700): erst den Benutzernamen wählen oder bestätigen - er steht überall öffentlich.
  if (user.username_choice_required && loc.pathname !== "/benutzername" && loc.pathname !== "/consent") {
    return <Navigate to={`/benutzername?next=${encodeURIComponent(`${loc.pathname}${loc.search}${loc.hash}`)}`} replace />;
  }
  if (entrance || requireDuty) {
    const home = adminHome(user);
    if (home === "none") return <Navigate to="/403" replace state={{ noDuty: true, from: loc.pathname }} />;
    if (home === "mfa") return <Navigate to={mfaSetupPath(loc.pathname)} replace />;
    if (entrance && home === "duty") return <Navigate to="/admin/dienst" replace />;
    if (entrance && home === "moderation") return <Navigate to="/admin/moderation" replace />;
    return children;
  }
  if (allowSeriesCaptain && hasSeriesCaptain(user) && !hasArea(user, ...wantedAreas)) {
    if (needsSecondFactor(user)) return <Navigate to={mfaSetupPath(loc.pathname)} replace />;
    return children;
  }
  const leagueStaffEntry = wantedAreas.length
    ? hasLeagueStaff(user) && !hasArea(user, ...wantedAreas)
    : (hasLeagueStaff(user) || hasArea(user, "leagues")) && !hasArea(user, "tournaments") && !user.has_staff_assignment;
  if (allowLeagueStaff && leagueStaffEntry) {
    if (needsSecondFactor(user)) return <Navigate to={mfaSetupPath(loc.pathname)} replace />;
    return children;
  }
  if (wantedAreas.length && !hasArea(user, ...wantedAreas)) {
    return <Navigate to="/403" replace state={{ areas: wantedAreas, from: loc.pathname }} />;
  }
  const leadNeedsSecondFactor = requireTournamentStaff && leadWithoutSecondFactor(user) && !user.has_staff_assignment;
  if ((wantedAreas.some((area) => MFA_AREAS.has(area)) && needsSecondFactor(user)) || leadNeedsSecondFactor) {
    // Zwei-Faktor wohnt seit #258 unter „Sicherheit“ - dorthin, mit der Erklärung, warum (#348).
    return <Navigate to={mfaSetupPath(loc.pathname)} replace />;
  }
  if (requireTournamentStaff && !hasArea(user, "tournaments") && !user.is_tournament_staff) {
    return <Navigate to="/403" replace state={{ areas: ["tournaments"], from: loc.pathname }} />;
  }
  if (requireMember && !user.is_club_member && !isAnyAdmin(user)) {
    // Kein Mitglied: auf die Beitrittsseite, mit dem Grund - nicht stumm umgeleitet (#364).
    return <Navigate to="/membership/join?from=members" replace />;
  }
  return children;
}
