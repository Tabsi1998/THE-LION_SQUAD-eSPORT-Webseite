// Eigene Mitgliedschaft ohne Dolibarr (#2173 Teil 2, wie im Web aus #2125): Nummer öffentlich, Austritt erklären und
// zurücknehmen, den eigenen Antrag zurückziehen. Reine Logik ohne React; Texte wie in
// frontend/src/pages/user/MyMembershipPage.jsx und frontend/src/pages/public/MembershipApplyPage.jsx.
import { formatDate } from "./format";

/** Der erklärte Austritt, solange der Vorstand die Mitgliedschaft nicht beendet hat (`membership.exit_request`). */
export type ExitRequest = { declared_at?: string | null; wished_last_day?: string | null };

/** Der eigene Antrag aus `GET /membership/apply/me`. */
export type OwnApplication = {
  id?: string;
  status?: string | null;
  created_at?: string | null;
  coupled?: boolean;
  dolibarr?: { application_status?: string | null } | null;
};

export type ApplicationCard = { title: string; body: string; canWithdraw: boolean; testID: string };

/** Der erklärte Austritt in einem Satz - wie `exitLine` im Web (lib/membershipMail.js). */
export function simpleExitLine(exitRequest?: ExitRequest | null): string {
  if (!exitRequest?.declared_at) return "";
  const wished = exitRequest.wished_last_day ? `, Wunschtermin ${formatDate(exitRequest.wished_last_day, { relative: false })}` : "";
  return `Austritt erklärt am ${formatDate(exitRequest.declared_at, { relative: false })}${wished}.`;
}

/** Den einfachen Austritt gibt es nur für laufende Mitgliedschaften, die Dolibarr nicht führt - sonst geht er über „Meine Daten“. */
export function canDeclareSimpleExit(status: string, ledByDolibarr: boolean | undefined): boolean {
  return (status === "active" || status === "honorary") && !ledByDolibarr;
}

/**
 * Was die App zum eigenen Antrag zeigt. Zurückziehen geht wie im Web nur, solange der Verein nicht entschieden hat
 * („wird übermittelt“ oder „eingegangen“). Entschiedene Anträge zeigt die Seite über den Mitgliedsstatus.
 */
export function applicationCard(application?: OwnApplication | null): ApplicationCard | null {
  const status = application?.status;
  if (status === "submitting") {
    return {
      title: "Antrag wird übermittelt",
      body: "Dein Antrag ist gespeichert und geht gerade an die Mitgliederverwaltung. Klappt das nicht sofort, versuchen wir es automatisch weiter – du musst nichts tun.",
      canWithdraw: true,
      testID: "membership-application-submitting",
    };
  }
  if (status === "pending") {
    const inReview = application?.dolibarr?.application_status === "in_review";
    const since = application?.created_at ? `Eingereicht am ${formatDate(application.created_at, { relative: false })}. ` : "";
    return {
      title: inReview ? "Antrag in Prüfung" : "Antrag eingegangen",
      body: `${since}${application?.coupled ? "Der Verein prüft den Antrag in der Mitgliederverwaltung; du erhältst eine E-Mail, sobald entschieden ist." : "Du erhältst eine E-Mail, sobald entschieden ist."}`,
      canWithdraw: true,
      testID: "membership-application-pending",
    };
  }
  if (status === "withdrawn") {
    return {
      title: "Antrag zurückgezogen",
      body: "Du hast deinen Antrag zurückgezogen. Wenn du magst, stell auf der Website jederzeit einen neuen.",
      canWithdraw: false,
      testID: "membership-application-withdrawn",
    };
  }
  return null;
}
