# Konfiguration durch den Betreiber

Die Plattform enthält keine Zugangsdaten eines früheren Dienstleisters. Geheimnisse
werden entweder in der Server-`.env` oder verschlüsselt über den Adminbereich gespeichert.

## 1. Erster Start

```bash
cp .env.example .env
./install.sh
```

Danach als Superadmin anmelden, MFA im Profil einrichten und `/setup` öffnen. Den dortigen
Gesundheitswert auf 100 % bringen.

## 2. Google-Anmeldung mit deinem eigenen Konto

1. In der Google Cloud Console ein eigenes Projekt auswählen oder erstellen.
2. Den OAuth-Zustimmungsbildschirm mit Vereinsname, Supportadresse, Domain sowie Links zu
   `/privacy` und `/terms` pflegen.
3. Unter „APIs & Services → Credentials“ eine OAuth-Client-ID vom Typ „Web application“
   erstellen.
4. Als autorisierte JavaScript-Quellen exakt `https://lionsquad.at` und – falls genutzt –
   `https://www.lionsquad.at` bzw. deine Staging-Domain eintragen. Keine Wildcards.
5. Im Superadminbereich `Einstellungen → Anmeldung` nur die öffentliche Client-ID im Format
   `…apps.googleusercontent.com` eintragen, testen und danach Login/Registrierung/Verknüpfung
   gezielt aktivieren.

Ein Google-Client-Secret wird für Google Identity Services nicht benötigt und gehört weder
ins Frontend noch in den Adminbereich. Bestehende Konten werden nicht allein anhand einer
gleichen E-Mail automatisch verknüpft; die Verknüpfung erfolgt angemeldet im eigenen Profil.

## 3. Passkeys für die Website

Passkeys benötigen keinen Anbieter, API-Key oder Google-Zugang. Der Backenddienst
leitet die feste Domain und Herkunft aus `FRONTEND_URL` ab. Produktion benötigt
HTTPS; Entwicklung erlaubt auch `http://localhost` mit Port. IP-Adressen sind keine Passkey-Domain.
`PASSKEY_ENABLED=true` ist der Standard und wird von Compose an das Backend übergeben.
Mit `false` lassen sich Einrichtung und Anmeldung abschalten.

1. Mit bestätigter E-Mail-Adresse anmelden und gegebenenfalls Admin-MFA abschließen.
2. Unter **Einstellungen → Sicherheit → Passkeys** einen Namen und das aktuelle Passwort
   eingeben, „Passkey hinzufügen“ wählen und den Gerätedialog bestätigen.
3. Abmelden und die Anmeldung testen: Der Knopf **Mit Passkey anmelden** öffnet den Dialog
   des Browsers ohne E-Mail, mit allen Passkeys dieser Website (auch vom Handy per QR-Code oder
   von einem Sicherheitsschlüssel). Zusätzlich schlägt der Browser gespeicherte Passkeys im
   E-Mail-Feld vor, wo er das kann (#1520). Die Geräte-PIN, Fingerabdruck oder
   Gesichtserkennung wird vom Gerät geprüft. Ein Passkey zählt als zweiter Faktor (kein Code danach); die Zwei-Faktor-Anmeldung muss für Adminbereiche trotzdem eingerichtet sein.
4. Einen zweiten Passkey bzw. den bisherigen Passwort-Zugang als Rückfall behalten.
   Entfernen ist im Profil mit Passwortbestätigung möglich; bestehende Sitzungen
   werden separat unter **Sitzungen** verwaltet.

**In der App (#919)** gelten dieselben Passkeys. Die App fragt beim Öffnen von „Anmelden“ selbst
nach einem vorhandenen Passkey; gibt es keinen, bleibt das Formular still. Nach einer Anmeldung mit
Passwort lädt sie einmal ein, einen anzulegen – auch wenn das Konto schon einen auf einem anderen
Gerät hat, dieses Handy aber keinen (#939). Dafür bekommt sie mit der Anmeldung ein Ticket (zehn
Minuten, gilt bis zum fertigen Passkey, nur für dieses Konto) und fragt das Passwort nicht noch einmal.
Lehnt der Server einen Passkey ab, steht der Grund im Backend-Log (`[passkeys] … abgelehnt: …`) und kurz in
der Meldung; jede Schreibweise des Schlüssel-Hashes (Google, Samsung Pass …) zählt (#938). Anlegen und
Entfernen später unter **Profil → Einstellungen → Passkeys**, beides mit dem aktuellen Passwort.
Die App-Herkünfte (Signaturschlüssel der Server-APK und der Play-Fassung) sind eingebaut;
`PASSKEY_APK_KEY_HASHES` ersetzt sie, leer schaltet Passkeys nur in der App ab – dann bietet die App
keine an.

Wer bisher ausschließlich Google nutzt, richtet zunächst über den E-Mail-Passwortreset
ein Passwort ein. Anmeldung und Einrichtung funktionieren nur auf derselben festen
Domain. Ein Domainwechsel erfordert die erneute Einrichtung; RP-Daten deshalb nicht
zwischen Produktion und Staging austauschen. Private Schlüssel oder biometrische
Daten werden nicht auf dem Server gespeichert. Öffentliche Schlüssel und einmalige,
fünf Minuten gültige Challenges liegen in MongoDB; Kontolöschung entfernt sie mit.

Implementierung: [py_webauthn](https://duo-labs.github.io/py_webauthn/registration.html).

## 4. E-Mail

Unter `Einstellungen → E-Mail/SMTP` entweder SMTP oder Resend mit deinem eigenen Zugang
konfigurieren. Danach Diagnose und Testmail ausführen. Maskierte Werte sind bereits gespeichert;
leer absenden überschreibt sie nicht. Die Schaltfläche zum Löschen entfernt den gespeicherten
Schlüssel tatsächlich.

## 5. Discord, Twitch und Server

- Discord: eigenen Webhook anlegen, im Adminbereich speichern und Testnachricht senden.
- Twitch: eigene Client-ID und eigenes Client-Secret verwenden; anschließend Verbindung testen.
- Gameserver: Zugangskennwörter nur im geschützten Adminbereich pflegen.
- Printful (Vereinsshop, #1706): API-Schlüssel unter Verwaltung → Finanzen → Shop hinterlegen (braucht den Bereich
  System), danach „Verbindung testen“. Keine Umgebungsvariable nötig; der Schlüssel wird nie wieder angezeigt.
- Steuerregeln des Shops (#1701): Steuerprofil für Versand, Pflichttext der Shop-Rechnung und jährliche Umsatzgrenze
  unter Verwaltung → Finanzen → Shop → Einstellungen → Steuerregeln, erst nach der schriftlichen Antwort der
  Vereinsbuchhaltung ([Abrechnung](docs/ABRECHNUNG.md), Abschnitt „Steuerliche Klärung des Shops“). Keine
  Umgebungsvariable; Sätze und Beträge stehen nie im Code oder in der `.env`.

Diese Geheimnisse liegen verschlüsselt in MongoDB. `SETTINGS_ENCRYPTION_KEY` muss deshalb stabil
bleiben und separat gesichert werden.

### Dolibarr: signierte Webhooks (Modul „Vereine“)

Das Vereinsmodul meldet Änderungen als signierten Hinweis; die Website liest danach über die API nach.

1. In Dolibarr unter **Einrichtung → Vereine → Webhooks** ein Ziel anlegen: Adresse
   `https://<deine-domain>/api/integrations/dolibarr/vereine-webhook`, als Benutzer den API-Benutzer der Website
   (braucht „Änderungsfeed verfolgen“). Dolibarr zeigt Schlüssel-Kennung und Geheimnis **genau einmal**.
2. Beides eintragen, nie ins Repository. Am einfachsten unter **Admin → Dolibarr → Verbindung → Signierter Webhook**
   (nur „System“): Das Geheimnis liegt dann verschlüsselt in den Einstellungen und wird nie wieder angezeigt.
   Oder in die `.env` des Servers:

   ```env
   DOLIBARR_WEBHOOK_SECRETS=<Kennung>:<Geheimnis>
   ```

   Die Server-Umgebung gilt zusätzlich zur Oberfläche und hat bei gleicher Kennung Vorrang. Bei einem Schlüsselwechsel
   in Dolibarr den neuen Schlüssel mit Komma dazuschreiben, den alten nach dem Wechsel entfernen. Danach
   `docker compose up -d --force-recreate backend`.
3. Unter **Admin → Dolibarr → Funktionen** steht „Benachrichtigung aus Dolibarr (signierter Webhook)“ dann auf
   „eingerichtet“. Den „Alten Webhook-Weg“ dort abschalten, sobald der signierte Webhook zustellt;
   **Betrieb → Checks** zeigt gelb, solange der alte Weg noch an ist.

Ohne Geheimnis antwortet der Empfänger mit 503 und nimmt nichts an. Der regelmäßige Abgleich alle 10 Minuten
bleibt in jedem Fall – ein Hinweis kann verloren gehen.

## 6. Rechtliches und Einwilligungsversionen

Unter `Einstellungen → Rechtliches` echte Vereinsdaten, Datenschutzkontakt und ergänzende
Nutzungsbedingungen pflegen. Danach `/imprint`, `/privacy` und `/terms` im ausgeloggten Browser
kontrollieren. Die vorformulierten Texte ersetzen keine juristische Prüfung.

Bei einer wesentlichen Änderung Versionen in `.env` erhöhen, zum Beispiel:

```env
PRIVACY_POLICY_VERSION=2026-09-15
TERMS_VERSION=2026-09-15
```

Anschließend `docker compose up -d --force-recreate backend`. Web und App verlangen dann bei der
nächsten Anmeldung erneut eine ausdrückliche Zustimmung und protokollieren sie im Consent-Ledger.

## 7. Rollen

- `moderator`: Meldungen und operative Moderation
- `tournament_admin`: Turnierbetrieb
- `club_admin`: Mitglieder, Rechtliches, Integrationen und Vereinskonfiguration
- `superadmin`: Rollen, Einladungen und Anmeldeanbieter

Adminrollen müssen MFA verwenden. Rollen nach dem Minimalprinzip vergeben und vierteljährlich
prüfen.
