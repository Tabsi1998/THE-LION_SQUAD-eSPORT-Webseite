import { Link } from "react-router-dom";
import { PublicLayout } from "@/components/tls/PublicLayout";
import { Breadcrumbs } from "@/components/tls/Breadcrumbs";
import { useDocumentTitle } from "@/hooks/useDocumentTitle";
import { BEREICH } from "@/lib/meinBereich";

// Konto löschen (#3110): die Lösch-Adresse für die Store-Einträge (Google Play → Datensicherheit). Ohne Anmeldung lesbar,
// ohne Abruf vom Server - die Seite muss auch stehen, wenn jemand die App schon gelöscht hat. Was beim Löschen
// passiert, führt DATA_PROTECTION.md („Konto löschen: was mit welchen Daten passiert“); hier steht es in Kurzform.
// Wie die Rechtstexte `noindex, follow` und nicht in der Sitemap.

const LOESCHEN_IM_WEB = `${BEREICH}/datenschutz?tab=loeschung`;

const GELOESCHT = [
  "Name, E-Mail-Adresse und alle Angaben im Profil (Bio, Spiele, Plattformen, Handles)",
  "Profilbild, Banner und alle Bilder, die du für dein Profil hochgeladen hast",
  "Verknüpfte Konten wie Discord, angemeldete Geräte, Passkeys und Push-Benachrichtigungen",
  "Freundschaften, Blockierungen, Lesestände, XP, Level und Erfolge",
  "Deine Chatnachrichten – sie stehen danach als „gelöscht“ da",
];

const OHNE_NAMEN = [
  "Turnier-Ergebnisse, Rundenzeiten und Tabellen – damit Turnierbäume und Wertungen stimmen",
  "Teamhistorie und Aufstellungen – dein Konto heißt dort „Gelöschter User“",
  "Anmeldungen zu Events als reine Zählung",
];

const AUFBEWAHRT = [
  "**Rechnungen und Belege:** sieben Jahre in der Buchhaltung des Vereins (Steuerrecht)",
  "**Nachweise deiner Einwilligungen:** drei Jahre nach der Löschung, dann endgültig gelöscht",
  "**Meldungen, Verwarnungen und Sperren der Moderation:** drei Jahre nach der Löschung, dann endgültig gelöscht",
];

function Fett({ text }) {
  const match = text.match(/^\*\*(.+?)\*\*(.*)$/);
  if (!match) return text;
  return <><strong>{match[1]}</strong>{match[2]}</>;
}

function Liste({ items, testId }) {
  return (
    <ul data-testid={testId}>
      {items.map((item) => <li key={item}><Fett text={item} /></li>)}
    </ul>
  );
}

export default function AccountDeletionPage() {
  useDocumentTitle(
    "Konto löschen",
    "So löschst du dein Konto bei THE LION SQUAD - eSPORTS in der LionsAPP oder auf der Website – und was danach mit deinen Daten passiert.",
    { robots: "noindex, follow" },
  );

  return (
    <PublicLayout>
      <div className="tls-container tls-section">
        <article className="tls-read" data-testid="account-deletion-page">
          <Breadcrumbs items={[{ label: "Konto löschen" }]} />
          <p className="mt-4 tls-type-label text-brand">Datenschutz</p>
          <h1 className="tls-type-title mt-2">Konto löschen</h1>
          <p className="mt-3 tls-lead">
            Du kannst dein Konto jederzeit selbst löschen – in der LionsAPP oder auf der Website. Das geht sofort und lässt
            sich nicht rückgängig machen.
          </p>

          <div className="mt-10 prose-cms">
            <section className="border-t border-white/10 pt-6" id="app" data-testid="account-deletion-app">
              <h2>In der LionsAPP</h2>
              <ol>
                <li>Öffne die LionsAPP und melde dich an.</li>
                <li>Tippe unten auf <strong>Einstellungen</strong> und dann auf <strong>Datenschutz</strong>.</li>
                <li>Wähle <strong>Konto löschen</strong> und bestätige zweimal.</li>
              </ol>
            </section>

            <section className="border-t border-white/10 pt-6" id="website" data-testid="account-deletion-web">
              <h2>Auf der Website</h2>
              <ol>
                <li>Melde dich auf lionsquad.at an.</li>
                <li>Öffne <strong>Einstellungen</strong> → <strong>Datenschutz</strong> → <strong>Konto löschen</strong>.</li>
                <li>Tippe zur Bestätigung <strong>LÖSCHEN</strong> ein.</li>
              </ol>
              <p><Link to={LOESCHEN_IM_WEB} data-testid="account-deletion-web-link">Direkt zu „Konto löschen“</Link> (nach dem Anmelden)</p>
              <p>
                Leitest du noch ein Team oder bist Captain bzw. Vertreter eines Co-Teams, gibst du diese Rolle vorher ab. Die
                Seite zeigt dir, wie das geht.
              </p>
            </section>

            <section className="border-t border-white/10 pt-6" id="ohne-zugang" data-testid="account-deletion-no-access">
              <h2>Du kommst nicht mehr in dein Konto?</h2>
              <p>
                Probier zuerst <Link to="/forgot-password">Passwort vergessen</Link>. Klappt das nicht, schreib uns über
                das <Link to="/contact">Kontaktformular</Link>: mit deinem Benutzernamen und der E-Mail-Adresse des Kontos.
                Der Verein löscht das Konto dann für dich.
              </p>
            </section>

            <section className="border-t border-white/10 pt-6" id="was-passiert" data-testid="account-deletion-what">
              <h2>Was gelöscht wird</h2>
              <Liste items={GELOESCHT} testId="account-deletion-deleted" />
              <h3>Was ohne deinen Namen bleibt</h3>
              <Liste items={OHNE_NAMEN} testId="account-deletion-anonymous" />
              <h3>Was der Verein aufbewahren muss</h3>
              <Liste items={AUFBEWAHRT} testId="account-deletion-kept" />
              <p>
                Bist du Vereinsmitglied, bleibt deine Mitgliedschaft davon unberührt: Das Konto zu löschen ist kein Austritt.
                Den Austritt erklärst du vorher unter <strong>Einstellungen</strong> → <strong>Mitgliedschaft</strong> oder
                beim Vorstand.
              </p>
            </section>

            <section className="border-t border-white/10 pt-6" id="kontakt" data-testid="account-deletion-contact">
              <h2>Fragen?</h2>
              <p>
                Schreib uns über das <Link to="/contact">Kontaktformular</Link>. Alle Einzelheiten stehen in der{" "}
                <Link to="/privacy">Datenschutzerklärung</Link>, die Anschrift des Vereins im <Link to="/imprint">Impressum</Link>.
              </p>
            </section>
          </div>
        </article>
      </div>
    </PublicLayout>
  );
}
