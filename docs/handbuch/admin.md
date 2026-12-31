# Erste Schritte im Admin – Handbuch

Wie ihr in den Admin-Bereich kommt, wer dort was sieht, wie ihr euch zurechtfindet und wie ihr Rechte vergebt. Das
Kapitel ist der Einstieg: Alle anderen Kapitel setzen voraus, dass ihr hier einmal durch seid.

**Wo im Admin:**

- **Admin** (`/admin`) – die Startseite, im Menü „Dashboard“, auf der Seite „Kommandozentrale“
- **Mein Dienst** (`/admin/dienst`) – der Eingang für Helfer und Moderation (3.7)
- **Admin → Mitglieder → Alle Benutzer** (`/admin/users`) – Rollen und Freigaben vergeben (nur der Superadmin ändert sie)
- **Admin → System → Einrichtung & FAQ** (`/admin/setup`) – Antworten auf „Wo stelle ich was ein?“ (nur Bereich System)
- **Benutzermenü → Konto & Sicherheit** (`/einstellungen/konto`) – Zwei-Faktor-Anmeldung einrichten

---

## Inhalt

1. [Überblick: was alles geht](#1-überblick-was-alles-geht)
2. [Einrichten Schritt für Schritt](#2-einrichten-schritt-für-schritt)
3. [Die Funktionen einzeln](#3-die-funktionen-einzeln)
4. [Wenn etwas nicht klappt](#4-wenn-etwas-nicht-klappt)
5. [Häufige Fragen](#5-häufige-fragen)

---

## 1. Überblick: was alles geht

| Funktion | Was passiert | Wo |
| --- | --- | --- |
| **Bereiche** | Rechte hängen an Bereichen (Turnierleitung, Redaktion, Vereinsverwaltung, Finanzen, System, Moderation), nicht an einer Rangfolge | Admin → Mitglieder → Alle Benutzer |
| **Menü** | Zeigt nur die Seiten, für die du einen Bereich hast; Gruppen lassen sich zuklappen | linke Leiste im Admin |
| **Suche** | „Admin suchen …“ findet Seiten und Reiter, auch über Stichwörter | oben in der linken Leiste |
| **Kommandozentrale** | Offene Aufgaben, Termine heute, Zahlen, Schnellzugriff | Admin |
| **Zwei-Faktor** | Pflicht für jeden Bereich außer Moderation; ohne sie öffnet sich die Verwaltung nicht | Benutzermenü → Konto & Sicherheit |
| **Freigaben** | Einzelne Bereiche an eine Person geben, ohne die Rolle zu ändern | Admin → Mitglieder → Alle Benutzer → Bearbeiten |
| **Helfer-Einsatz** | Eine Person hilft bei einem Turnier oder einer Fast Lap und sieht nur das | Turnier bzw. Fast Lap öffnen, Reiter „Helfer“ bzw. Kasten „Fast-Lap-Helfer“ |
| **Einrichtung & FAQ** | Fragen und Antworten zur Einrichtung, mit Weg zur richtigen Seite | Admin → System → Einrichtung & FAQ |

---

## 2. Einrichten Schritt für Schritt

### 2.1 Zwei-Faktor einrichten (alle mit einem Adminbereich)

Ohne bestätigte Zwei-Faktor-Anmeldung zeigt das Benutzermenü statt „Admin“ den Eintrag **2FA einrichten**, und im
Admin-Menü steht oben ein oranger Kasten **2FA einrichten**. Beide führen an dieselbe Stelle.

1. Du brauchst eine **Authenticator-App** auf dem Handy (zum Beispiel Google Authenticator, Aegis oder 2FAS).
2. **Benutzermenü (dein Name oben rechts) → Konto & Sicherheit**. Dort steht der Kasten
   **Zwei-Faktor-Anmeldung**. (Kommst du über den Hinweis „2FA einrichten“, bist du schon da.)
3. **Aktuelles Passwort** eintragen und **MFA einrichten** klicken.
4. Den **QR-Code** mit der App scannen (oder den **Manuellen Schlüssel** eintippen).
5. Den **sechsstelligen Code** aus der App eintragen und **MFA bestätigen**. Der Code muss innerhalb von zehn Minuten
   nach Schritt 3 kommen, sonst Schritt 3 wiederholen.
6. Es erscheinen **Wiederherstellungscodes**. Sie werden **nur einmal** angezeigt. Mit **Codes kopieren** sichern und
   offline aufbewahren (Passwort-Manager oder Ausdruck). Sie sind der Rückweg, wenn das Handy weg ist.
7. **Einmal ab- und wieder anmelden.** Erst die neue Anmeldung gilt als bestätigt, danach öffnet sich der Admin.

### 2.2 Erste Orientierung

1. Benutzermenü → **Admin**. Du landest auf der **Kommandozentrale**.
2. Schau links ins Menü: Du siehst nur Gruppen und Seiten, für die du einen Bereich hast (3.2).
3. Probier die Suche oben („Admin suchen …“) mit einem Stichwort aus, zum Beispiel „logo“ oder „check-in“ (3.3).
4. Mit **Public Seite** ganz unten im Menü kommst du zurück auf die normale Website.

### 2.3 Rechte an eine Person vergeben

Das kann nur der **Superadmin**. Siehe 3.6.

---

## 3. Die Funktionen einzeln

### 3.1 Bereiche und Rollen

Jede Person hat null, einen oder mehrere **Bereiche**. Sie kommen aus der **Rolle**, aus einer **Freigabe** oder aus
einem Vorstandsposten.

| Bereich | Gehört dazu |
| --- | --- |
| **Turnierleitung** | Turniere, Events, Stationen, Fast Lap, Jahreswertung, Spiele, TV & Beamer, Gewinne, Strafen |
| **Redaktion** | News, Galerie, Medien, Sponsoren, Partner, Referenzen, Serien, Navigation, Erfolge, Sticker, Adventkalender, Ostereiersuche |
| **Vereinsverwaltung** | Mitglieder, Bewerbungen, Dokumente, Vorteile, Vorstand, Kontakt-Inbox, Benutzer, Dolibarr |
| **Finanzen** | Finanzübersicht, Kosten und Startgelder |
| **System** | Verbindungen, E-Mail, Auftritt, Betrieb & Logs, Status, Zugang, App-Versionen, Game-Server |
| **Moderation** | Meldungen, Wortfilter, Sperren – siehe [Moderation](../MODERATION.md) |

Welche Rolle welche Bereiche mitbringt:

| Rolle | Bereiche | Zwei-Faktor |
| --- | --- | --- |
| Superadmin | alle; vergibt Rollen und Freigaben | Pflicht |
| Club-Admin | alle | Pflicht |
| Turnierleitung | Turnierleitung und Moderation | Pflicht |
| Moderator | Moderation | nicht nötig |
| Spieler | keiner | – |

Die Rolle „Turnierleitung“ heißt im Admin genauso wie der Bereich „Turnierleitung“. Den Bereich kann auch eine Person
mit anderer Rolle per Freigabe haben. **Vereinsverwaltung** bekommt außerdem, wer einen aktiven Vorstandsposten hält
(Details in [Rollen](../ROLLEN.md)).

### 3.2 Das Menü je Rolle

Die linke Leiste ist in Gruppen gegliedert. Ein Eintrag erscheint, wenn du einen der genannten Bereiche hast **und**
die Zwei-Faktor-Anmeldung bestätigt ist (Moderation ausgenommen).

| Gruppe | Einträge (Bereich) |
| --- | --- |
| **Übersicht** | Dashboard (Turnierleitung, Redaktion, Vereinsverwaltung, Finanzen, System) · Mein Dienst (Helfer mit Einsatz, Moderation ohne Verwaltungsbereich) · Statistik (Vereinsverwaltung, System) · Mediadaten (Vereinsverwaltung, Redaktion) · Vereinsjahr (Vereinsverwaltung, Redaktion) · Vorstands-Dashboard (Vereinsverwaltung) |
| **Verein** | Vereinsdaten (Vereinsverwaltung: Stammdaten und Kontakt; System: auch Rechtstexte) · Über uns, Sponsoren, Partner, Referenzen, Serien (Redaktion) · Vorstand, Kontakt-Inbox (Vereinsverwaltung) |
| **Mitglieder** | Mitglieder (mit dem Reiter Öffentliche Profile), Bewerbungen, Mitgliedervorteile, Dokumente, Einlass (Versammlung), Alle Benutzer (Vereinsverwaltung) · Dolibarr (Vereinsverwaltung, System) |
| **Finanzen** | Finanzübersicht (Finanzen) |
| **eSports** | Turniere, Fast Lap, Stationen (Turnierleitung und Helfer mit Einsatz) · Liga (Bereich Ligen und Zuständige einer Liga) · Events, Turnier-Leitfaden, Jahreswertung, Spiele, TV & Beamer, Gewinne, Strafen, Rückmeldungen (Turnierleitung) · Teams (Turnierleitung, Vereinsverwaltung) · Game-Server (System) |
| **Content** | News, Medien, Navigation, Erfolge, Sticker (Redaktion) · Galerie, Adventkalender, Ostereiersuche (Redaktion, Vereinsverwaltung) · Downloads & QR (Turnierleitung, Redaktion, Vereinsverwaltung, System) |
| **Verbindungen** | Alle Verbindungen, dazu eine Seite je Dienst (System) |
| **E-Mail** | Newsletter, Mail-Warteschlange, E-Mail-Vorlagen (System) |
| **Auftritt** | Branding, Socials, SEO & Analytics, Jahreszeiten (System) |
| **System** | Betrieb & Logs, Status, Push-Tests, App-Versionen, Zugang, Einrichtung & FAQ (System) · Moderation (Moderation) |

**Nur Liga:** Wer nur die Liga leitet (Bereich **Ligen** oder zuständig in einer Liga, ohne Turnierleitung und ohne Helfer-Einsatz),
sieht unter eSports nur **Liga**. Die Turnierliste zeigt keine Liga-Staffeln mehr; `/admin/tournaments` führt diese Personen zur Liga.
Staffeln bedient ihr auf der Staffel-Seite ([Liga-Handbuch, 2.5](liga.md#25-co-teams-zuteilen)).

<img src="../assets/verwaltung/menue-liga-leitung-1440.png" alt="Liga-Übersicht am PC für den Bereich Ligen: im Menü links nur Dashboard und Liga, kein Eintrag Turniere" width="720">

Gut zu wissen:

- Die **Gruppen** lassen sich mit einem Klick auf den Gruppennamen **zuklappen**. Das merkt sich der Browser. Beim
  Wechsel auf eine Seite geht ihre Gruppe von selbst wieder auf.
- Zugeklappt zeigt die Gruppe die Zahl ihrer Einträge, ein blauer Punkt markiert die Gruppe der aktuellen Seite.
- Ganz oben steht **Zuletzt**: die bis zu fünf Verwaltungsseiten, die du zuletzt geöffnet hast (neueste zuerst, ohne
  die Seite, auf der du gerade bist). Das merkt sich der Browser je Konto; es erscheinen nur Seiten, die du sehen
  darfst. Während einer Suche ist „Zuletzt“ ausgeblendet.

  <img src="../assets/verwaltung/menue-zuletzt.png" alt="Admin-Menü mit der Gruppe Zuletzt ganz oben" width="720">
- Wer **abgehakte Plattformen** unter „Alle Verbindungen“ hat, sieht diese nicht mehr als Menüpunkt.
- Am **Handy und am Tablet hochkant** (bis 1023 px Breite) ist das Menü eingeklappt: oben links der **Menü-Knopf**
  (drei Striche) klappt die Leiste aus, ein Tipp daneben schließt sie wieder. So hat die Seite die volle Breite. Ab
  1024 px (Tablet quer, PC) steht das Menü fest links.

  <img src="../assets/verwaltung/tablet-menue-offen.png" alt="Verwaltung am Tablet hochkant mit ausgeklapptem Menü" width="360">
- Wer **keinen** Bereich und keinen Einsatz hat, sieht kein Menü.
- Redaktion, Vereinsverwaltung und Finanzen sehen **keine** Turnierseiten – weder im Menü noch über die Adresse. Die
  gibt es nur mit dem Bereich Turnierleitung oder einem Helfer-Einsatz.

### 3.3 Die Suche

Oben links im Menü: **Admin suchen …**.

- Sie findet **Seiten** nach Menüname, Gruppe und Stichwörtern. „Logo“ führt zu Branding, „Check-in“ zum Leitfaden.
- Sie findet auch **Reiter**, die nicht im Menü stehen: zum Beispiel die fünf Reiter der Seite Dolibarr („Dolibarr:
  Verbindung“, „… Funktionen (Schalter)“, „… Umstellung“, „… Zuordnungen“, „… Bereiche (Vorstand → Rechte)“). Diese
  Wegweiser erscheinen nur, solange du suchst.
- Während der Suche sind alle Treffer aufgeklappt.
- Sie zeigt nur Seiten, die du auch öffnen darfst.
- Texte mit `@` oder `http` werden sofort wieder gelöscht: Die Suche ist für Seiten da, nicht für Adressen.
- Findet sie nichts, steht dort „Keine Admin-Seite gefunden.“ mit dem Knopf **Suche leeren**.

### 3.4 Die Kommandozentrale

**Admin** (Menü: Dashboard). Alle mit einem Verwaltungsbereich – auch der Kassier mit dem Bereich Finanzen – sehen
dieselbe Seite, aber **nur die Teile ihres Bereichs**: Jede Kachel, jede Zahl, jede Aufgabe und jeder Knopf hängt an
dem Bereich der Seite dahinter – der Server schickt die übrigen Zahlen gar nicht erst. Der Kassier sieht so nur Abrechnung
und Belege, keine Turnier-, Mitglieder- oder Betriebszahlen. Eine eigene Startseite je Rolle kommt noch.

Von oben nach unten:

| Block | Was drinsteht |
| --- | --- |
| **Deine Einsätze** | Nur, wenn du zusätzlich als Helfer eingetragen bist: deine Turniere wie unter „Mein Dienst“ (3.7) |
| **Statusleiste** | Nur mit System: Datenbank, Mail / SMTP, Discord, Scheduler, Mail-Warteschlange, Push-Tokens mit grünem, gelbem oder rotem Punkt; ein Klick führt zur Seite dahinter |
| **Plattform-Setup** | Nur mit System, und nur wenn die Grundeinrichtung noch nicht vollständig ist: Fortschritt in Prozent und was fehlt |
| **Tageszentrale – Offene Aufgaben** | Nur, wo wirklich etwas wartet (Ergebnis-Konflikte, Liga-Streitfälle, gemeldete Ergebnisse, Terminvorschläge, Moderation, Kontaktanfragen, Mitgliedsanträge, Turnier-Anmeldungen, Gewinne und mehr). Steht nichts an, heißt es „Nichts offen.“ |
| **Termine heute** | Matches, Check-ins und Events des Tages |
| **Weitere Werkzeuge** | Aufklappbar: Links zu Seiten, bei denen gerade nichts ansteht |
| **Schnellzugriff** | Nur mit Turnierleitung: **+ Turnier**, **+ Fast-Lap-Challenge**, **Events**, **Stationen** |
| **Zahlen im Überblick** | Spieler, Teams, Aktive Turniere, Anmeldung offen, Spiele heute, Fast Lap Live, Events Gesamt |
| **Wachstum** | Logins, neue Konten, Konten gesamt und neue Vereinsmitglieder (aus der Mitgliedschaft) der letzten 30 Tage – nur Vereinsverwaltung und System |
| **Einstellungen-Zentrale** | Kacheln zu Login, Konten verknüpfen, Branding, E-Mail, Discord, Twitch, Socials und mehr – je Kachel nur mit dem passenden Bereich (fast alles System) |
| **Letzte Adminaktionen** | Die letzten acht Einträge; **Alle Logs** öffnet Betrieb & Logs |

**Turniere und Liga getrennt:** **Ergebnis-Konflikte**, **Gemeldete Ergebnisse**, **Terminvorschläge**, **Aktive Turniere** und
**Anmeldung offen** zählen nur Turniere – ihre Wege führen in die Turnierliste, und dort stehen keine Staffeln. Streitfälle der Liga
stehen für den Bereich **Ligen** als eigene Aufgabe **Liga-Streitfälle**: Der Weg führt in den **Leitstand** der Season (Gruppe
„Verfahren“), liegen sie in mehreren Seasons, auf die Liga-Übersicht.

<img src="../assets/verwaltung/startseite-liga-streitfaelle-390.png" alt="Startseite am Handy: Offene Aufgaben mit Ergebnis-Konflikte, Liga-Streitfälle (2 offene Streitfälle – im Leitstand unter Verfahren) und Mitgliedsanträge" width="300">
<img src="../assets/verwaltung/startseite-liga-streitfaelle-1440.png" alt="Startseite am PC: Tageszentrale mit drei offenen Aufgaben, darunter Liga-Streitfälle neben Ergebnis-Konflikte" width="720">

Die Zahlen laden von selbst nach (regelmäßig von selbst) und mit dem Knopf oben rechts (zeigt die Uhrzeit der letzten
Aktualisierung).

### 3.5 Zwei-Faktor im Alltag

- **Pflicht** ist sie für jeden Bereich außer **Moderation**. Es zählt nicht, woher der Bereich kommt (Rolle, Freigabe,
  Vorstandsposten): Ohne bestätigte Zwei-Faktor-Anmeldung bleibt die Verwaltung zu und der Server lehnt Anfragen ab.
- Betroffen sind auch die **Turnierseiten**. Die **Turnierleitung** verwaltet Turniere, Fast Lap und Stationen nur mit
  bestätigter Zwei-Faktor-Anmeldung. Ohne sie erscheint **2FA einrichten**.
- **Helfer mit Einsatz** (3.7) brauchen sie für ihren Einsatz nicht. Auch eine Turnierleitung ohne 2FA, die als Helfer
  eingetragen ist, kommt in diesen Einsatz, sieht dort aber nur dessen Aktionen.
- **Anmelden:** Mit Passwort fragt die Seite danach den Code aus der App. Statt des Codes geht ein **Wiederherstellungscode**.
- **Passkey** (Fingerabdruck, Gesicht oder Geräte-PIN) zählt als zweiter Faktor: Nach einer Passkey-Anmeldung kommt
  kein Code mehr, die Sitzung gilt als bestätigt. Eingerichtet sein muss die Zwei-Faktor-Anmeldung trotzdem – sie ist
  der Rückweg, wenn das Gerät weg ist.
- **Ausschalten** geht an derselben Stelle mit Passwort und Code (**MFA deaktivieren**); danach meldest du dich neu
  an. Mit einem Adminbereich bleibt die Verwaltung dann zu, bis du sie wieder einrichtest.
- Läuft dein Konto **nur über Google**, richte zuerst ein eigenes Passwort ein („Passwort vergessen“), sonst lässt sich
  die Zwei-Faktor-Anmeldung nicht einrichten.

### 3.6 Freigaben vergeben

Nur der **Superadmin**. **Admin → Mitglieder → Alle Benutzer**:

1. Person in der Suche finden (Name, Benutzername oder E-Mail), **Bearbeiten** klicken. Es öffnet sich ein Blatt.
2. Im Abschnitt **Rolle und Freigaben** die **Rolle** wählen und unter **Freigaben** Haken setzen: **Turnierleitung**,
   **Redaktion**, **Vereinsverwaltung**, **Finanzen**. Was die Rolle schon mitbringt, ist grau mit „schon in der Rolle“.
3. Unter dem Auswahlfeld steht ein Satz, was die Person dadurch bekommt oder verliert. **Speichern** und die Rückfrage
   bestätigen. Erst dann gilt es.

Wichtig:

- **System** lässt sich nicht freigeben. Es gehört zu Club-Admin und Superadmin.
- Eine Freigabe gilt überall genauso wie die Rolle.
- Die Person braucht für die neuen Bereiche **Zwei-Faktor** (3.5).
- **Club-Admin und Vereinsverwaltung** sehen Rolle und Bereiche im Blatt nur als Text. Sie können Spieler-Konten
  **sperren** (mit Grund, mindestens fünf Zeichen; die Person bekommt den Grund per Mail), aber keine Rechte ändern.
- Konten mit Adminbereich sperrt und entsperrt nur der Superadmin. Superadmin-Konten lassen sich nicht sperren, das
  eigene Konto auch nicht.
- **Profil zurücksetzen** (Vereinsverwaltung, im Blatt eines fremden Kontos): für unpassende Angaben, etwa einen
  anstößigen Anzeigenamen. Haken bei **Anzeigename**, **Bio**, **Profilbild** und/oder **Banner** setzen, einen **Grund**
  eintragen (mindestens fünf Zeichen), **Zurücksetzen …** und die Rückfrage bestätigen. Die Person bekommt eine
  Benachrichtigung mit den Feldern und dem Grund und kann selbst Neues eintragen; ohne Anzeigename steht ihr
  Benutzername da. Der Grund steht im Protokoll, die alten Angaben nicht. Andere Felder (Einwilligungen,
  Datenschutz-Schalter) ändert nur die Person selbst; Superadmin-Konten fasst nur der Superadmin an.
- **Rollen bleiben intern.** Das öffentliche Profil, die Spielerliste, Chats und Freundeslisten zeigen weder die Rolle
  noch die **Aufgabe im Verein** (Admin → Mitglieder, früher „Interne Rolle“). Die Aufgabe sieht nur das Mitglied selbst
  und die Verwaltung.
- **Benutzer anlegen:** Der Benutzername hat 3 bis 32 Zeichen: Buchstaben ohne Umlaute, Ziffern und `_ . -`, keine
  Leerzeichen, mindestens ein Buchstabe oder eine Ziffer. „Max“ und „max“ gelten als derselbe Name. Das gilt nur für neue Konten: Ältere Konten behalten ihren Namen,
  melden sich weiter mit ihrer E-Mail an und ihr Profil bleibt erreichbar. Nachträglich umbenennen lässt sich niemand.
- Weitere Rechte-Themen (Vorstand besetzen, Dolibarr-Funktionen als Rechtequelle) stehen in [Rollen](../ROLLEN.md).

### 3.7 Helfer, Moderation – und „Mein Dienst“

Es gibt zwei Wege zu einer Rolle ohne Verwaltungsbereich:

- **Helfer in einem Turnier oder einer Fast Lap:** Die Turnierleitung trägt die Person im Turnier unter **Admin →
  eSports → Turniere → Turnier öffnen → Reiter „Helfer“** ein: Person suchen, Rolle wählen, **Eintragen** (Rollen:
  Organisation, Schiedsrichter, Ergebnisdienst, Stationsleitung, Stream-Betreuung). Unter der Rolle steht in einem Satz,
  was sie darf – aus denselben Regeln, die der Server prüft:

  | Rolle | Darf hier |
  | --- | --- |
  | Organisation, Schiedsrichter | Ablauf und Baum, Teilnehmer, Ergebnisse, Check-in und Stationen |
  | Ergebnisdienst | Teilnehmer, Ergebnisse und Check-in – den Baum nicht |
  | Stationsleitung | Ergebnisse, Check-in und Stationen |
  | Stream-Betreuung | nur ansehen |

  Wer eingetragen wird oder eine neue Rolle bekommt, erhält genau eine Nachricht mit Rolle, diesem Satz und dem Link zu
  **Mein Dienst** – in der Glocke, per Push und per Mail (wenn die Person „Turnier-Updates“ per Mail bekommt). Speichern
  ohne neue Rolle und ein pausierter Einsatz schicken nichts. Am Handy steht jeder Helfer als Karte mit Rolle und Satz.
  Bei der Fast Lap geht das im Kasten „Fast-Lap-Helfer“, siehe [Fast Lap](fastlap.md). Helfer sehen in der Verwaltung **nur ihr Turnier** bzw. **ihre Fast Laps**; im Menü stehen
  ihnen **Turniere**, **Fast Lap** und **Stationen**. Sie brauchen dafür keinen Bereich und keine Zwei-Faktor-Anmeldung.
- **Moderator** (nur Bereich Moderation): sieht im Menü **Mein Dienst** und **System → Moderation**.

Für beide steht im **Benutzermenü** (am Handy im ausklappenden Menü) der Eintrag **„Mein Dienst“** statt „Admin“. Er
führt nach `/admin`, und das öffnet die eigene Arbeit statt „Kein Zugriff“:

- **Helfer** landen auf **Mein Dienst** (`/admin/dienst`): ihre Turniere und Fast Laps, **heute zuerst**, je mit
  Uhrzeit, ihrer **Rolle** samt dem Satz, was sie darf, und dem Knopf **Turnierleitung öffnen** (die Ansicht `/tournaments/<Name>/leitung`, siehe
  [Turniere](turniere.md)) bzw. **Fast Lap öffnen**. **Vorbereiten** führt in die Turnierverwaltung,
  bei einem alten Einsatz in einer Liga-Staffel auf deren Staffel-Seite (**Einstellungen → TV und Helfer**, nur lesend). Solche
  alten Staffel-Einsätze stehen nur bei Personen, die in dieser Liga ein Recht haben; sie zählen auch nicht als Turnier-Einsatz
  (kein Menüpunkt „Turniere“ nur deswegen). Abgeschaltete
  Einsätze und Turniere, die vorbei sind, stehen nicht mehr da.
- **Moderatoren** landen direkt bei den **Meldungen** (`/admin/moderation`). Unter „Mein Dienst“ steht die Zahl der
  offenen Meldungen.
- Wer einen Verwaltungsbereich **und** einen Helfer-Einsatz hat, behält „Admin“; seine Einsätze stehen oben auf der
  Kommandozentrale und unter „Mein Dienst“.
- Eine Turnierleitung ohne Zwei-Faktor-Anmeldung, die als Helfer eingetragen ist, sieht „Mein Dienst“ und daneben
  „2FA einrichten“.

Die Knöpfe in Turnier, Fast Lap und Stationen richten sich nach der **Rolle im Turnier**: Eine Stream-Betreuung sieht
zum Beispiel keinen Check-in und kein „Entfernen“, der Ergebnisdienst kein „Zurücksetzen“. Den Reiter „Helfer“, „Neues
Turnier“, „Löschen“ und den Reiter „Bearbeiten“ hat nur die Turnierleitung. Wer nur für einzelne Spiele oder eine Station
eingetragen ist, sieht „Ergebnis eintragen“ und Termin nur bei diesen Spielen.

**„Kein Zugriff“** zeigt Angemeldeten keinen „Anmelden“-Knopf. Wer einen Dienst hat, liest genau den Bereich, der für
die Seite fehlt, und kommt mit **Zu meinem Dienst** bzw. **Zur Verwaltung** zurück. Wer gar keinen Dienst hat, liest:
„Die Verwaltung ist für Vereinsdienste. Du möchtest mithelfen? Schreib uns.“ – mit dem Weg zum Kontaktformular.

### 3.8 Einrichtung & FAQ

**Admin → System → Einrichtung & FAQ** (nur Bereich System, Seitenname „Einrichtung“). Fragen und Antworten in
Alltagssprache, nach Themen gegliedert (Verein, Mitglieder, Dolibarr, Turniere und eSports, Discord, E-Mail, Login und
Konten, Inhalte und Auftritt, LionsAPP, Betrieb und Sicherheit), mit Suchfeld und dem Weg zur passenden Seite. Bei
Diensten wie Discord, Twitch, Google oder Resend gibt es Schritt-für-Schritt-Anleitungen mit Links zu den
Entwickler-Konsolen.

Die Antworten sind kurz. Dieses Handbuch geht tiefer. Wo beide sich widersprechen, gilt das Handbuch; sagt es der
Oberfläche, gilt die Oberfläche.

### 3.9 Wo steht welches Thema?

Jedes Thema hat genau **einen** Ort:

| Ich will … | Dann hier | Kapitel |
| --- | --- | --- |
| Discord-Bot, Meldungen, Kanäle, Rollen | Admin → Verbindungen → Discord | [Discord](discord.md) |
| Turnier anlegen und leiten | Admin → eSports → Turniere | [Turniere](turniere.md) |
| Welches Turnierformat passt? | Admin → eSports → Turnier-Leitfaden | [Turniere](turniere.md) |
| Fernseher und Beamer | Admin → eSports → TV & Beamer | [TV und Beamer](tv.md) |
| Fast-Lap-Challenge | Admin → eSports → Fast Lap | [Fast Lap](fastlap.md) |
| Event anlegen, Anmeldung, Kalender | Admin → eSports → Events | [Events](events.md) |
| Teams, verwaiste und aufgelöste Teams, Beitrittscodes | Admin → eSports → Teams | [Teams](teams.md) |
| Erfolge vergeben, Level, Jahresrückblick | Admin → Content → Erfolge | [Erfolge, Level und Jahreswertung](erfolge.md) |
| Jahreswertung (Saison, Punkte) | Admin → eSports → Jahreswertung | [Erfolge, Level und Jahreswertung](erfolge.md) |
| Logo, Farbe, Hinweisleisten | Admin → Auftritt → Branding | [Auftritt](auftritt.md) |
| Impressum, Datenschutz, Vereinsdaten | Admin → Verein → Vereinsdaten | [Auftritt](auftritt.md) |
| Jahreszeiten, Adventkalender, Ostereiersuche | Auftritt → Jahreszeiten, Content → Adventkalender / Ostereiersuche | [Auftritt](auftritt.md) |
| Mitglieder, Dolibarr | Admin → Mitglieder | [Dolibarr](../DOLIBARR.md) |
| Rechnungen, Startgeld, Kosten | Admin → Finanzen → Finanzübersicht | [Abrechnung](../ABRECHNUNG.md) |
| Vereinsshop: Produkte, Preise, Printful | Admin → Finanzen → Shop | [Vereinsshop](../SHOP.md) |
| Meldungen, Sperren, Wortfilter | Admin → System → Moderation | [Moderation](../MODERATION.md) |
| Rollen und Freigaben | Admin → Mitglieder → Alle Benutzer | dieses Kapitel, [Rollen](../ROLLEN.md) |
| Server, Updates, Sicherungen | Admin → System → Betrieb & Logs, Status | [Betrieb](../BETRIEB.md) |
| Fehler von Server, Website und App, Statusseite | Admin → System → Betrieb & Logs → Fehler | 3.10, [Betrieb](../BETRIEB.md#fehler-sammler-1657) |
| App-Versionen, Play Store | Admin → System → App-Versionen | [Play Store](../PLAY_STORE.md) |
| Game-Server, AMP-Zugang | Admin → eSports → Game-Server | dieser Abschnitt (unten) |

**Kassa: welcher Weg in Dolibarr?** Ein Hinweis, keine Steuerberatung; Details in der [Abrechnung](../ABRECHNUNG.md).

| Was passiert ist | Weg in Dolibarr | In der Finanzübersicht |
| --- | --- | --- |
| Leistung fiel weg | Teil-Gutschrift, auf die Rechnung anwenden | bezahlt |
| Verein übernimmt das Essen wegen eines Gewinns | Teil-Gutschrift mit dem Grund im Text, auf die Rechnung anwenden | bezahlt |
| Festes Preisgeld wird verrechnet | Zahlung als Verrechnung, Preisgeld als Ausgabe | bezahlt |
| Echter Nachlass | „Bezahlt (mit Abzug)“ mit Anmerkung | bezahlt mit Abzug, Betrag als erlassen, Grund und Anmerkung nur für die Verwaltung |
| Geld kam auf eine stornierte Buchung | erstatten oder Gutschrift mit Bezug anlegen und in ein Guthaben umwandeln | Prüffall „Zahlung auf stornierte Buchung“ schließt sich von selbst und kommt nicht wieder; erst weiteres Geld öffnet einen neuen |
| Stornierte Person ist wieder angemeldet, die Rechnung gibt es schon | nichts gutschreiben, nichts erstatten; einen Gutschrift-Entwurf zur Abmeldung löschen | Prüffall „Wieder angemeldet, Beleg gilt weiter“ schließt sich von selbst, sobald die Rechnung unverändert gilt; eine spätere Gutschrift öffnet ihn wieder |
| Guthaben bezahlt eine andere Rechnung | Guthaben auf die Rechnung anwenden | bezahlt (bleibt ein Rest stehen und schließt ihr sie mit Abzug: bezahlt mit Abzug) |

Löscht ihr einen Entwurf in Dolibarr, verschwindet er aus den Rechnungen. Der Auftrag fragt dann: **Freigeben** rechnet neu ab,
**Keine neue Rechnung** beendet ihn.

**Game-Server pflegen:** **Live-Daten von** sagt, woher Status und Spielerzahl kommen; **Automatisch erkennen** reicht
meistens. **Technik** (eingeklappt) braucht ihr nur, wenn das Abrufen nicht klappt: eigene Abfrage-Adresse, Abfrage-Port,
RCON-Port. Schlägt ein Abruf fehl, steht der echte Fehler orange am Server (nur in der Verwaltung), darunter, ebenfalls orange, was er
bedeutet; der Erfolg beim nächsten Abruf räumt beides weg. Das **Symbol** eines Servers kommt per Hochladen oder aus der
Mediathek; ohne eigenes gilt das Logo des Spiels. Der Knopf **Demo-Startliste** erscheint nur in Testumgebungen.

**Game-Server über das AMP-Panel (#2112):** Steht ein Server bei **Live-Daten von** auf **AMP-Panel**, fragt die Website das
Panel nach dem Stand der Instanz (Feld **AMP-Instanz**: Name oder ID wie im Panel). Den Zugang tragt ihr oben auf der
Game-Server-Seite im aufklappbaren Bereich **AMP-Panel** ein: **Adresse** (nur `https://`), **Benutzer** (am besten
ein eigener mit Leserechten), **Passwort** und **Panel abfragen**. Das Passwort wird verschlüsselt gespeichert und nie
wieder gezeigt; leer lassen heißt „behalten“ – außer bei einer **neuen Adresse**: Dann muss das Passwort neu mit, das
gespeicherte gilt nur für die bisherige. Adressen der Plattform selbst (localhost, 127.x), Link-local-Adressen und
Heimnetz-IPs als Zahl sind nicht erlaubt; ein Name, der ins Heimnetz zeigt, schon. **Verbindung testen** nennt die
Instanzen, die das Panel kennt.
**Passwort entfernen** (mit Rückfrage) beendet die Abfrage – Server auf „AMP-Panel“ zeigen dann beim Abrufen einen Fehler.

**Shop-Preise (#2135):** Mitglieder zahlen genau, was der Verein an Printful zahlt – brutto, also Ware, Versand und
Steuer. Im Produkt unter **Schritt 4 Preise** steht je Variante *Printful brutto*, daraus der *Mitgliederpreis*, ein
*Versandbeispiel nach Österreich* und *Katalog netto* nur als Prüfwert („prüfen“ erscheint nur bei starker Abweichung).
**Brutto bei Printful schätzen** holt die Zahlen neu, **Preise übernehmen** setzt sie. Den genauen Betrag rechnet Printful
an der Kasse für den ganzen Warenkorb; er wird mit der Bestellung eingefroren. Wird Printful bis zum Auslösen um mehr
als die **Toleranz bei Preisänderung** (Shop → Einstellungen, Vorgabe 0,50 €) teurer, wartet die Bestellung mit „Preis
geändert“ auf die Leitung; wird es günstiger, bleibt die Differenz beim Verein.

---

### 3.10 Fehler sehen und die Statusseite

**Wo:** Admin → System → Betrieb & Logs → **Fehler**. Nur mit dem Bereich System und bestätigter Zwei-Faktor-Anmeldung.

Hier landen Fehler vom **Server**, von der **Website** und später von der **App** – zusammengefasst zu Gruppen. Fehler aus
Website und App kommen nur an, wenn unter **Alarme** „Fehler aus Website und App sammeln“ an ist (ab Werk aus). Eine Zeile
zeigt: Quelle, Fehlerart, Seite, die Stelle im Code, wie oft, wann zuerst und zuletzt, und die Version.

1. Oben steht die **Erreichbarkeit**: Website, API und Datenbank – „läuft“, „weg seit …“ oder „nicht geprüft“.
2. **Quelle** wählen (Alle, Server, Website, App) und bei Bedarf **suchen** (Fehlerart, Seite, Stelle oder die Kennung von
   der Fehlerseite).
3. Zeile antippen: die Code-Stellen klappen auf.
4. Behoben? **Als gelöst markieren** – oder mehrere ankreuzen und **Ausgewählte als gelöst**. Tritt der Fehler wieder auf,
   ist die Gruppe von selbst wieder offen.

**Was nie gespeichert wird:** der Text der Fehlermeldung, Namen, E-Mail-Adressen, Tokens, IP-Adressen und Inhalte. Darum
steht in der Zeile die Stelle im Code statt einer Meldung.

**Kennung auf der Fehlerseite:** Stürzt eine Seite ab, sehen Admins unter „Technische Angaben“ eine Kennung.
**Unter „Betrieb & Logs“ ansehen** öffnet genau diese Gruppe.

**Meldungen** (unter **Alarme**, je Zeile Discord und/oder E-Mail):

| Ereignis | Was du einstellen kannst |
| --- | --- |
| Häufung von Fehlern | **Häufung ab** (Vorgabe 20) und **Zeitfenster** (Vorgabe 10 Minuten) – sofort nur beim Server; Website und App stehen in der Tageszusammenfassung |
| Tageszusammenfassung | **um** wie viel Uhr (Vorgabe 8) – an ruhigen Tagen kommt nichts |
| Erreichbarkeit | **Ausfall nach Fehlversuchen in Folge** (Vorgabe 2) und **Wieder da nach Erfolgen in Folge** (Vorgabe 2) – Meldung bei Ausfall und bei Wiederkehr |
| alle Arten | **Meldungen je Ereignisart und Stunde** (Vorgabe 10) – danach eine Sammelmeldung |

**Obergrenze:** höchstens 200 neue Fehlergruppen aus Website und App je Tag (unter Alarme änderbar). Was darüber
kommt, zählt in der Gruppe „Weitere Fehler (Obergrenze)“.

**Aufbewahrung:** Fehlergruppen 30 Tage ab dem letzten Auftreten, unter Alarme änderbar.

**Statusseite:** `lionsquad.at/status` zeigt allen nur **„Alles läuft“** („Website und Server laufen.“) oder **„Störung,
wir sind dran“**. Sie schaltet von selbst um und nennt keine Einzelheiten; geprüft werden Website, Server und Datenbank.
Verlinkt ist sie klein in der Fußzeile und auf den Fehlerseiten. Grenze: Die Prüfung läuft auf demselben Server – fällt der ganze Server aus,
meldet sie nichts. Dafür braucht es eine Prüfung von außen ([Betrieb](../BETRIEB.md#externe-überwachung)).

### 3.11 Statistik: die Zahlen des Vereins an einem Ort

**Wo:** Admin → Übersicht → **Statistik**. Nur mit dem Bereich Vereinsverwaltung oder System.

Oben stehen acht Kacheln: Mitglieder, neue Konten, Turniere, App-Nutzung, Sponsoren-Anzeigen und -Klicks, Verfügbarkeit
und Klicks aus der Google-Suche. Darunter folgt je Quelle ein eigener Abschnitt. Alles sind Summen, ohne Namen.

1. **Zeitraum** wählen: 7, 30 oder 90 Tage, dieses Jahr – oder Von und Bis selbst setzen (höchstens ein Jahr).
2. **CSV** lädt dieselben Zahlen als Tabelle, etwa für den Vorstand oder einen Förderantrag.
3. **Jetzt abrufen** holt Uptime Kuma und die Search Console sofort. Sonst passiert das jeden Morgen von selbst.

Jede externe Quelle zeigt ihren Stand: **Verbunden**, **Fehler** (mit Grund, die alten Zahlen bleiben) oder **Nicht
eingerichtet**. Eingerichtet wird am Server, nicht hier – die Schritte stehen in
[Betrieb: Statistik-Übersicht](../BETRIEB.md#statistik-übersicht-3090).

Gut zu wissen:

- **App** zählt nur Geräte mit erlaubten Benachrichtigungen. Die App meldet sich bei jedem Öffnen, daher „im Zeitraum
  geöffnet“.
- **Mitglieder neu** zählt nur einen Beginn, der auf den Tag genau bekannt ist.
- **Search Console** hinkt zwei bis drei Tage hinterher. Die **Verfügbarkeit** gibt es ab dem Tag der Einrichtung.
- Die Reichweite eines einzelnen Sponsors mit Bericht steht weiter unter Verein → Sponsoren. Suche, Turniere und App aus dieser
  Statistik stehen dort im Sponsoring-Bericht als **Reichweite des Vereins** (#3122), nur als Auskunft.

### 3.12 Mediadaten: ein Blatt für Gespräche mit neuen Sponsoren

**Wo:** Admin → Übersicht → **Mediadaten**. Mit dem Bereich Vereinsverwaltung oder Redaktion.

Ein PDF auf einer Seite A4 mit den Zahlen des Vereins: Mitglieder, Discord, Events und Turniere, Teilnehmer vor Ort,
Reichweite, Spiele und Erfolge. **Nur Auskunft** – keine Pakete, keine Preise. Die Zahlen kommen bei jedem Abruf frisch
aus der Website, gespeichert wird nur deine Auswahl.

1. **Zeitraum** wählen: dieses Jahr (Vorgabe), letztes Jahr, letzte 12 Monate oder frei (höchstens ein Jahr).
2. **Schalter** für jeden Wert. „keine Daten“ heißt: Der Wert fehlt gerade auf dem Blatt, auch wenn er eingeschaltet ist.
3. **Kurzbeschreibung**, **Ansprechperson** (Funktion, kein Name) und Mail eintragen. Ohne Mail nimmt das Blatt die der
   Vereinsdaten.
4. **Social-Kanäle** von Hand: Kanal, Follower, Datum. Einträge älter als 90 Tage erscheinen nicht.
5. **Speichern**, dann zeigt die **Vorschau** das Blatt. **PDF laden** holt die Datei für das Gespräch.
6. **Link zum Weitergeben** (wenn du das Blatt per Mail schicken willst): Tage wählen (Vorgabe 30, höchstens 90) und
   **Link erzeugen**. Der Link zeigt nur das PDF, ohne Anmeldung, fest mit den Tagen von oben (auch nach dem
   Jahreswechsel) und den aktuellen Zahlen dazu. Die Adresse erscheint nur einmal – gleich kopieren. **Neuer Link**
   ersetzt den alten, **Zurückziehen** beendet ihn sofort.

Gut zu wissen:

- Große Zahlen sind **abgerundet** („über 1.000“), nie aufgerundet. Was 0 ist, erscheint nicht.
- **Sponsorenflächen** ist die Summe über alle Sponsoren. Einzelne Sponsoren stehen nie auf dem Blatt.
- **Website-Aufrufe** fehlen noch: Die Statistik sammelt sie erst mit Teil 2 (#3090).
- Passt nicht alles auf die Seite, fallen zuerst die Erfolge weg, dann das Diagramm.

### 3.13 Vereinsjahr: der Rückblick für die Generalversammlung

**Wo:** Admin → Übersicht → **Vereinsjahr**. Mit dem Bereich Vereinsverwaltung oder Redaktion.

Die Zahlen eines Vereinsjahres auf einen Blick: Mitglieder, Events und Turniere mit Teilnehmern, Fast-Lap-Bestzeiten je
Strecke, Erfolge aus der Ehrentafel, Galerie, Sponsoren und Partner und die Schichten der Helferinnen und Helfer. **Nur
Summen, keine Personen.** Die Zahlen kommen bei jedem Abruf frisch aus der Website, gespeichert wird nur deine Auswahl – je
Jahr eigen.

1. **Jahr** wählen. Das laufende Jahr zählt bis heute.
2. **Abschnitte** ein- oder ausschalten. „keine Daten“ heißt: Der Abschnitt erscheint nirgends, auch eingeschaltet nicht.
3. **Einleitung** schreiben (Absätze mit Zeilenumbruch, höchstens 600 Zeichen).
4. Auf Wunsch **öffentlich zeigen**: Dann steht der Rückblick unter `/verein/jahr/<Jahr>`, nicht in der Suche.
5. **Speichern**. Die **Vorschau** zeigt die erste PDF-Seite.

Ausgabe:

- **PDF laden** – für die Mappe der Versammlung, mehrseitig im Stil der Vereins-PDFs. Das ist zugleich **der Jahresbericht**
  für Hauptversammlung, Gemeinde und Förderanträge (3.14): Wer Vereinsverwaltung hat, bekommt darin am Ende auch
  **Einnahmen und Ausgaben** aus Dolibarr. Der Haken über der Vorschau nimmt sie heraus, etwa für einen Aushang. Mit
  Redaktion allein stehen nie Geldbeträge darin.
- **Beamer** öffnet die Folien in einem neuen Fenster. Blättern mit Pfeiltasten, Leertaste oder Bild auf/ab (Presenter),
  Pos1 und Ende springen an den Anfang und das Ende, der Knopf rechts unten schaltet auf Vollbild. Die Zahlen zählen je
  Folie ruhig hoch; mit „Bewegung reduzieren“ am Gerät stehen sie sofort da.
- **Öffentliche Seite** – dieselben Abschnitte wie PDF und Beamer, zum Verlinken in News und Social Media.

Gut zu wissen:

- **Neue Mitglieder** zählt jeden Beginn im Jahr, auch wenn die Person inzwischen ausgetreten ist. **Mitglieder** und
  **Ehrenmitglieder** sind der Stand von heute.
- **Fast Lap** zeigt je Strecke nur die beste gültige Zeit, ohne Fahrer. Entwürfe und interne Challenges zählen nicht.
- **Sponsoren und Partner:** Einblendungen und Klicks sind die Summe über alle Sponsoren. Die Namen der aktiven Sponsoren
  stehen als Dank da, ohne Zahlen je Sponsor.
- **Helfer:** gezählt werden veröffentlichte Schichten bei Events des Jahres und wie viele Personen sie hatten – nie Namen.
  **Helferstunden** sind die als „geleistet“ erfassten Minuten am Dienstplan, nach dem Tag des Dienstes.
- **Geldbeträge** stehen nie am Beamer und nie auf der öffentlichen Seite – auch nicht für den Vorstand.
- **Top-Inhalte** und **Liga-Aufstiege** fehlen: Diese Zahlen sammelt die Website (noch) nicht. **Ehrungen** (Verdienstnadel,
  Jubiläum) stehen in Dolibarr, die Website kennt nur die freigegebenen – darum zählt der Rückblick nur die Ehrenmitglieder.

### 3.14 Vorstands-Dashboard und Jahresbericht

**Wo:** Admin → Übersicht → **Vorstands-Dashboard**. Nur mit dem Bereich Vereinsverwaltung – den hat jeder mit einem
aktiven Vorstandsposten von selbst, dazu die Rollen Club-Admin und Superadmin und wer den Bereich einzeln freigegeben
bekommen hat. Wer ihn hat, sieht auch Einnahmen und Ausgaben. Redaktion, Finanzen allein oder System reichen nicht.

Die Entwicklung des Vereins auf einen Blick, über die letzten fünf Jahre. **Nur Summen, keine Personen.** Gespeichert
wird nichts; die Zahlen bleiben fünf Minuten im Speicher des Servers, danach rechnet der nächste Abruf neu.

- **Mitglieder** am Jahresende, **neue** und **ausgetretene** (Ende der Mitgliedschaft aus Dolibarr). Ruhende
  Mitglieder zählen mit; wer zum Jahresende gekündigt hat, zählt bis zum Ende seiner Mitgliedschaft.
- **Aktiv dabei:** wer im Jahr Mitglied war und mindestens einen Check-in bei einem Event, eine Turnier-Anmeldung oder
  einen geleisteten Dienst hatte. Was jemand als Gast vor dem Eintritt oder nach dem Austritt gemacht hat, zählt nicht.
- **Event-Besuche** (Check-ins samt Begleitung) und **Turnier-Teilnahmen** (gültige Anmeldungen, ohne Liga). Gezählt
  werden alle stattgefundenen Events, auch die nur für Mitglieder.
- **Helferstunden:** die als „geleistet“ erfassten Minuten am Dienstplan, in ganzen Stunden – wie im PDF.
- **Einnahmen und Ausgaben** aus den Bankkonten in Dolibarr, ohne Umbuchungen (siehe `docs/DOLIBARR.md`).

Die Zahlen zählen beim ersten Anzeigen einmal hoch, die Kurven zeichnen sich nach; mit „Bewegung reduzieren“ am Gerät
steht alles sofort. Unter den Kurven steht derselbe Verlauf als Tabelle.

**Jahresbericht als PDF** lädt den Bericht des gewählten Jahres – für Hauptversammlung, Gemeinde und Förderanträge. Es gibt
nur **einen** Jahresbericht: das PDF des Vereinsjahrs (3.13), für dich samt Einnahmen und Ausgaben. **Bericht anpassen**
führt dorthin – Abschnitte, Einleitung und Vorschau stellst du dort ein.

Gut zu wissen:

- Ehemalige Mitglieder **ohne bekanntes Austrittsdatum** fehlen im Verlauf; ihre Zahl steht unter der Tabelle.
- Mitglieder **ohne bekanntes Eintrittsdatum** fehlen ebenso im Verlauf; auch ihre Zahl steht unter der Tabelle.
- Die Kachel „Mitglieder“ zählt wie der Verlauf (samt ruhenden, ohne die ohne Eintrittsdatum). Im PDF steht unter
  „Mitglieder“ der heutige Stand der aktiven und Ehrenmitglieder – die beiden Zahlen können daher abweichen.
- Fehlen Einnahmen und Ausgaben, steht der Grund im Dashboard (Dolibarr nicht verbunden, Recht „Bankkonten einsehen“
  fehlt …). Im PDF fehlt dann der Abschnitt ganz – keine Nullen, die nach einem Ergebnis aussehen.

## 4. Wenn etwas nicht klappt

| Fehlerbild | Ursache | Lösung |
| --- | --- | --- |
| Im Benutzermenü steht „2FA einrichten“ statt „Admin“, im Admin-Menü ein oranger Kasten | Du hast einen Adminbereich, aber noch keine bestätigte Zwei-Faktor-Anmeldung | 2.1 durchgehen, danach neu anmelden |
| 2FA ist eingerichtet, das Menü zeigt trotzdem „2FA einrichten“ | Die laufende Sitzung ist noch nicht bestätigt | Ab- und neu anmelden |
| „Für den Adminbereich ist eine bestätigte Zwei-Faktor-Anmeldung erforderlich.“ | Dasselbe, die Meldung kommt vom Server | wie oben |
| „Bitte zuerst ein eigenes Passwort über Passwort vergessen setzen.“ | Das Konto läuft nur über Google, die Einrichtung braucht ein Passwort | „Passwort vergessen“ auf der Anmeldeseite nutzen, dann 2.1 |
| Das Einrichten klappt nicht, der Code wird nicht angenommen | Der Code ist älter als zehn Minuten, oder die Uhr am Handy geht falsch | MFA einrichten erneut anklicken und mit dem neuen QR-Code arbeiten; Uhrzeit am Handy automatisch einstellen |
| Handy verloren, kein Code | – | Mit einem Wiederherstellungscode anmelden (jeder gilt einmal) oder mit einem Passkey |
| „Kein Zugriff“ mit „Dafür fehlt dir der Bereich …“ | Die Seite verlangt einen Bereich, den du nicht hast | Beim Superadmin die Freigabe erfragen (3.6) |
| Du bist Moderator oder Helfer und findest „Admin“ nicht | Beide haben keinen Verwaltungsbereich | Benutzermenü → **Mein Dienst** (3.7) |
| Statt einer Liste steht „Dafür fehlt dir …“ | Der Server hat die Liste abgelehnt: der Bereich fehlt, oder die Zwei-Faktor-Anmeldung | Was der Satz nennt: Freigabe erfragen (3.6) oder 2FA (2.1) |
| Ein Menüpunkt aus einer Anleitung fehlt | Er gehört zu einem Bereich, den du nicht hast, oder es ist nur ein Reiter | Suche nutzen (3.3) |
| Du kannst die Rolle einer Person nicht ändern | Nur der Superadmin darf das; du siehst nur Text | Superadmin fragen |
| „Benutzername: 3 bis 32 Zeichen …“ beim Anlegen | Der Name hat Leerzeichen, Umlaute oder andere Zeichen | Name anpassen (3.6) |
| „Benutzername oder E-Mail bereits vergeben“, obwohl der Name anders geschrieben ist | Groß- und Kleinschreibung zählen nicht: „max“ und „Max“ sind derselbe Name | Anderen Namen wählen |
| Eine Person lässt sich nicht sperren | Superadmin-Konto, eigenes Konto, oder ein Konto mit Adminbereich (das sperrt nur der Superadmin) | Siehe 3.6 |
| Freigabe gespeichert, die Person sieht nichts | Sie hat noch keine bestätigte Zwei-Faktor-Anmeldung, oder sie muss sich neu anmelden | 3.5 |
| Am Event: „Zu viele Anmeldungen aus diesem Netz. Bitte versuche es in … erneut.“ | Viele Handys im selben WLAN teilen sich eine Adresse, die Grenze je Netz ist erreicht | Eine Minute warten; für das Event unter System → Zugang → **Grenze je Netz** einen Event-Zeitraum mit höherem Wert setzen ([Betrieb](../BETRIEB.md#anmelde-grenze-je-netz-für-events-1802)) |
| Auf der Kommandozentrale fehlt eine Kachel, die eine andere Person sieht | Jede Kachel zeigt sich nur mit dem Bereich ihrer Seite | Gewollt; Freigabe beim Superadmin erfragen (3.6) |

---

## 5. Häufige Fragen

**Ist die Zwei-Faktor-Anmeldung wirklich für alle Pflicht?**
Für jeden Adminbereich außer Moderation: ja, egal ob er aus der Rolle, einer Freigabe oder einem Vorstandsposten kommt.
Für Helfer mit Einsatz in einem Turnier nein.

**Reicht ein Passkey statt der Authenticator-App?**
Für die Anmeldung ja. Die Zwei-Faktor-Anmeldung muss aber trotzdem eingerichtet sein, damit der Adminbereich aufgeht.
Der Hinweistext im Passkey-Kasten („Eine eingerichtete Admin-MFA wird weiterhin abgefragt“) ist hier ungenau.

**Warum sehe ich weniger im Menü als mein Vorstandskollege?**
Weil das Menü nach Bereichen filtert. Prüft unter Alle Benutzer, welche Bereiche ihr jeweils habt.

**Kann ich einem Spieler nur „Turnierleitung“ geben?**
Ja, per Freigabe. Er sieht dann alle Turniere, Fast Laps, Stationen, Events und das TV-Werkzeug, aber nichts aus
Redaktion oder Verein.

**Kann die Turnierleitung News schreiben?**
Nein. News, Galerie, Sponsoren und Partner gehören zur Redaktion.

**Wer sieht welche Turniere?**
Die Turnierleitung (mit bestätigter Zwei-Faktor-Anmeldung) alle. Helfer nur die Turniere, in denen sie eingetragen sind.

**Brauche ich als Moderator Zwei-Faktor?**
Nein, Moderation ist die Ausnahme. Hast du aber zusätzlich einen anderen Bereich, gilt er für diesen.

**Wo ist das Menü am Handy?**
Das Symbol oben links (drei Striche, „Admin-Menü öffnen“).

**Gibt es ein Hilfe-„?“ auf jeder Seite?**
Noch nicht. Hilfe gibt es unter Admin → System → Einrichtung & FAQ und in diesem Handbuch.

**Wo verbinde ich ein Turnier mit einem Event?**
Nur im Event: Admin → eSports → Events → Event öffnen → **Programm** (**+ Turnier in diesem Event**, **+ Fast Lap**,
**Bestehendes hinzufügen**, **Lösen**). In der Eventliste erscheint **Rückblick schreiben** erst, wenn das Event vorbei ist.
