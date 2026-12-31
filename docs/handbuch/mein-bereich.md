# Einstellungen (früher „Mein Bereich“)

Alles, was eine Person selbst pflegt – Profil, Mitgliedschaft, Rechnungen, Verein, Benachrichtigungen, Konto und
Datenschutz – liegt an **einem Ort**: **Einstellungen** unter `/einstellungen` (#2059, seit #2753 unter diesem Namen).
Vorher gab es vier Namen für fast dasselbe („Mein Profil“, „Einstellungen“, „Mitgliederbereich“, „Meine
Mitgliedschaft“), danach hieß der Ort „Mein Bereich“ unter `/mein-bereich`. Die alten Adressen leiten weiter, auch aus
Mails, Benachrichtigungen und der App.

Die klare Linie (Fabian, 01.12.2026): Der **Start** (`/dashboard`) zeigt, was gerade los ist, auch „Zu tun“. Das
**Profil** (`/u/<name>`) zeigt dich so, wie andere dich sehen. Die **Einstellungen** dienen nur zum Pflegen deiner
Daten und haben keine eigene Übersicht.

## Überblick

| Gruppe | Adresse | Was dort steht |
| --- | --- | --- |
| Einstellungen | `/einstellungen` | Am Handy die Liste aller Gruppen, die Zahl an einer Gruppe heißt „dort ist etwas offen“; am PC öffnet die Adresse gleich **Profil** |
| Profil | `/einstellungen/profil` | Für ältere Konten einmal die Hinweise **Benutzername wählen?** und **Kurzer Rundgang?** ([Rundgang](#rundgang)); Reiter Grunddaten (Anzeigename, Bild, Banner, Bio, **Rundgang wiederholen**), Gaming & Spiel-IDs, Socials; Knopf **So sehen andere mich** |
| Mitgliedschaft | `/einstellungen/mitgliedschaft` | Status, Ausweis, Beitrag, Wunschnummer, **Meine Daten** (Anschrift und Telefon ändern), Austritt; ohne Mitgliedschaft der Weg zum Antrag |
| Rechnungen & Unterlagen | `/einstellungen/rechnungen` | Reiter Rechnungen, Unterlagen, Gewinne, Strafen, Anfragen |
| Verein | `/einstellungen/verein` | Nur für Mitglieder: nächste Versammlung, Helferdienste, interne News, Dokumente, Vorteile; Unterseiten `…/verein/versammlungen`, `helfen`, `dokumente`, `news`, `vorteile` |
| Benachrichtigungen | `/einstellungen/benachrichtigungen` | Was wie kommt (Glocke, Push, Mail, Discord), Newsletter, Ruhezeit – siehe [Mails und Benachrichtigungen](mails.md) |
| Konto & Sicherheit | `/einstellungen/konto` | Reiter Sicherheit (Passwort, Passkeys, Zwei-Faktor, Google, Geräte), Darstellung, Kalender-Abo, App & Rechtliches; Knopf **Abmelden** |
| Datenschutz | `/einstellungen/datenschutz` | Reiter Sichtbarkeit (mit blockierten Konten), Einwilligungen, **Daten herunterladen**, **Konto löschen** |

Am PC steht links die Seitenleiste mit den Gruppen, rechts der Inhalt. Am Handy ist `/einstellungen` die Liste; jede
Gruppe öffnet sich als eigene Seite mit dem Knopf **Einstellungen** zurück.

## So kommt man hin

- **Benutzermenü** (Name oben rechts): Dashboard, dann **Einstellungen** und jede Gruppe direkt. Der eigene Name ganz
  oben im Menü öffnet das öffentliche Profil („So sehen andere mich“).
- **Untere Leiste am Handy**: **Einstellungen** (bis Dezember 2026 „Profil“, dann „Mein Bereich“). Gäste kommen darüber
  zur Anmeldung.
- **Links aus Mails, Push-Meldungen, der Glocke und der FAQ** zeigen noch auf die Adressen unter `/mein-bereich/…` (#2580), die im Web auf `/einstellungen/…` weiterleiten (#2753) – die App
  kennt `/einstellungen` noch nicht. Umgestellt wird zusammen mit der App.
  Die alten Adressen (`/profile?tab=…`, `/members/…`, `/my/…`, `/me/prizes`, `/account/…`) leiten weiterhin weiter, damit
  ältere Mails funktionieren. Ein Wächter (`backend/tests/test_mein_bereich_links_unit.py`) verhindert neue Links auf
  alte Adressen, und `mobile/src/navigation/backendLinks.test.ts` prüft, dass die App jeden Link an die richtige
  Stelle bringt. Profil und Konto & Sicherheit öffnen am Handy bewusst die Website, keine App-Links.
- **Dashboard (Start)**: Knopf **Einstellungen** oben neben **Mein Profil ansehen** (#2753). Die Liste der Gruppen
  steht seitdem nur noch hier; was in „Zu tun“ offen ist, zeigt der Start in seiner Liste **Zu tun**.
- Die Seite **Verein** (`/verein`): für Mitglieder ein Knopf nach Einstellungen → Verein. Im Hauptmenü Verein und in der
  Fußzeile stehen die Einstellungen nicht (Fabian 27.11.) – dafür gibt es das Benutzermenü.

Ab den Einstellungen ist jede Funktion mit höchstens zwei Klicks erreichbar: die Gruppe, dann – wo nötig – der Reiter; vom
Start aus kommt der Knopf **Einstellungen** davor. Jede Gruppe ist von jeder Seite aus mit zwei Klicks erreichbar (Benutzermenü bzw.
untere Leiste). Der Test dafür steht in `frontend/e2e/mein-bereich.spec.js`.

## Die Funktionen einzeln

### Zu tun (im Start)

Seit #2753 steht „Zu tun“ im Start (`/dashboard`), zusammen mit den offenen Aktionen; die Einstellungen haben keine
eigene Liste mehr.

„Zu tun“ kommt aus Daten, die es schon gibt – nichts Neues am Server:

| Knopf | Wann | Führt nach |
| --- | --- | --- |
| Offene Rechnung bezahlen | eine Rechnung ist offen (orange, wenn überfällig) | Rechnungen & Unterlagen |
| Mitgliedsbeitrag offen | der Beitrag ist offen und es gibt dafür noch keine Rechnung | Mitgliedschaft → Beitrag |
| Einwilligung geändert – bitte neu lesen | du hast einer Einwilligung zugestimmt und ihr Text hat sich seither geändert – die Zustimmung deckt den neuen Text nicht. Nie beantwortete oder widerrufene freiwillige Einwilligungen stehen nur unter Datenschutz → Einwilligungen | Datenschutz → Einwilligungen |
| Nummer wählen | die Wunschnummer ist frei wählbar und noch nicht gewählt | Mitgliedschaft → Meine Nummer |
| Abstimmung offen / Zur Versammlung antworten | eine Abstimmung läuft oder eine Einladung wartet auf Antwort | Verein → Versammlungen |
| Gewinn abholen | ein Gewinn ist offen oder bereit | Rechnungen & Unterlagen → Gewinne |
| Zwei-Faktor einrichten | eine Verwaltungsrolle ohne Zwei-Faktor | Konto & Sicherheit |

Die Zahl steht zusätzlich an der Gruppe in der Seitenleiste und in der Liste am Handy („1 offen“).

### Rechnungen: bezahlen oder überweisen

Offene Rechnungen stehen oben, darunter das Archiv. **Ansehen** öffnet das PDF, **Bezahlen** die Zahlungsseite des
Vereins. Seit #1244 trägt jede offene Rechnung auch die Angaben für eine Überweisung:

- **Kopieren** je Zeile: Empfänger, IBAN, BIC, Betrag und Verwendungszweck (die Rechnungsnummer). Kopiert wird ohne
  Leerzeichen; der Knopf zeigt kurz „Kopiert“.
- **Zahlungs-QR-Code:** in der Banking-App „Zahlen mit Code“ wählen und scannen – Empfänger, IBAN, Betrag und Verwendungszweck
  sind ausgefüllt. Am Handy klappt der Code mit **QR-Code für ein zweites Gerät** auf (zum Scannen mit einem anderen
  Gerät); am Tablet und PC steht er neben der Rechnung.

Fehlt beides, hat der Verein den Code ausgeschaltet oder das Vereinskonto ist gerade nicht lesbar – dann gilt
„Bezahlen“ oder die Bankverbindung auf dem PDF. Einstellung und Gründe: [Abrechnung](../ABRECHNUNG.md#zahlungs-qr-code-bei-rechnungen-1244).

### Datenschutz: Öffentliches Profil

Unter **Datenschutz → Sichtbarkeit** steht ganz oben der Schalter **Öffentliches Profil**. Unter seiner Beschreibung steht
seit #2700 dieser Satz (von Fabian freigegeben am 01.12.2026):

> Dein Benutzername erscheint immer bei Turnieren, Teams, Chats und Ranglisten. Profilbild, Anzeigename und dein Profil
> sehen andere nur, wenn dein Profil öffentlich ist.

So rechnet auch der Server: Bei einem Profil, das nicht öffentlich ist (oder gesperrt, abgeschaltet, gelöscht), stehen in
Teamseite, Matchchat, Fast-Lap-Bestenliste und Jahreswertung der Benutzername, aber kein Profilbild, kein Anzeigename und
kein Link aufs Profil. Gesperrte, abgeschaltete und gelöschte Konten heißen dort „Spieler“. Siehe
[Datenschutz](../../DATA_PROTECTION.md), [Teams](teams.md), [Fast Lap](fastlap.md) und [Erfolge](erfolge.md) (Jahreswertung).

**Nachrichten und Freunde:** Deine Kontakte – wer dir geschrieben hat, deine Freunde und wer dir eine Freundschaft
anbietet – stehen in Suche, Chatliste, Chat, Freundesliste, Blockliste und offenen Team-Einladungen mit Anzeigename und
Bild. Schreibst du einer Person mit privatem Profil oder bietest ihr eine Freundschaft an, siehst du von ihr nur den
Benutzernamen, bis sie antwortet bzw. annimmt.

In der **App** steht derselbe Schalter unter **Einstellungen → Datenschutz → Öffentliches Profil**, dort mit der kurzen
Beschreibung „Profil ist in der Community-Suche sichtbar.“ – der Satz oben steht in der App noch nicht.

### Benutzername wählen

Weil der Benutzername überall steht, wählt ihn jede Person selbst (#2700). Wer sich **mit Google** neu anmeldet, bekommt
einen neutralen Vorschlag wie „Loewe1234“ – nie den Namen aus dem Google-Konto – und landet nach dem ersten Anmelden auf
der Seite **Dein Benutzername** (`/benutzername`): Namen ändern oder mit **Übernehmen und weiter** bestätigen, erst dann geht
es weiter. Es gilt dieselbe Regel wie beim Registrieren (3 bis 32 Zeichen, Buchstaben ohne Umlaute, Ziffern, `_ . -`);
ein vergebener Name wird abgelehnt, ohne Unterschied zwischen Groß- und Kleinschreibung. Auf der Seite steht dazu: „Ändern
kannst du ihn später in den Grunddaten, höchstens alle 30 Tage.“ Das erste Wählen zählt nicht als Änderung.

**Reservierte Namen** gibt es bei Registrierung, Wahl und Änderung nicht (ohne Unterschied der Schreibweise, Antwort
„Benutzername ist reserviert“): admin, administrator, leitung, turnierleitung, support, moderator, mod, staff, system,
spieler, teilnehmer, lionsquad, tls, die Rufe an die Leitung im Matchchat (orga, organizer, referee, schiri, scorekeeper)
und „Loewe“ mit Ziffern – den vergibt nur der Server als Vorschlag. Bestehende Konten mit solchen Namen behalten sie.
Legt der Superadmin ein Konto an, sind „spieler“, „teilnehmer“ und „Loewe“ mit Ziffern ebenfalls gesperrt; Namen der
Leitung darf er dort bewusst vergeben.

Ältere Google-Konten, deren Benutzername bei der Anlage aus dem Namen gebildet wurde, sehen in der **Übersicht** einmal den
Hinweis **Benutzername wählen?** mit dem Knopf **Benutzername wählen**; das **X** schließt ihn für immer. Bis der Name
gewählt oder bestätigt ist, stehen sie bei privatem Profil in öffentlichen Listen als „Spieler“, niemand findet sie über
den exakten Namen (Nachricht, Team-Einladung, Erwähnung), und eine Einzelanmeldung zu Turnier, Event oder Solo-Liga
antwortet „Bitte wähle zuerst deinen Benutzernamen.“ – die Website führt dann zur Namenswahl und danach zurück. Ein Team
oder Co-Team anmelden geht auch vorher, dort steht der Name des Teams in der Liste. Wer sich mit E-Mail und
Passwort registriert hat, hat seinen Namen schon selbst gewählt und sieht nichts davon. Die **App** kennt keine
Google-Anmeldung und zeigt den Hinweis nicht; gewählt wird auf der Website.

### Benutzername ändern

**Einstellungen → Profil → Grunddaten → Benutzername → Ändern** (Entscheidung Fabian, #2700): Ein Fenster fragt nach dem
neuen Namen und sagt, was passiert. Es gelten dieselben Regeln wie beim Wählen (Regel, vergeben, reserviert, Wortfilter).

| Was | Wie |
| --- | --- |
| Wie oft | Höchstens alle **30 Tage**. Bis dahin ist der Knopf aus, darunter steht „Wieder änderbar ab …“. Nur die Schreibweise des eigenen Namens zu ändern zählt nicht dafür (der Server erlaubt sie auch in der Frist). |
| Alter Profil-Link | `/u/alter-name` führt **90 Tage** zum neuen Namen (auch in Link-Vorschauen), aber nur bei öffentlichem Profil – wie das Profil selbst. |
| Alter Name | 90 Tage für alle anderen gesperrt („Benutzername bereits vergeben“). Die Person selbst kann ihn in dieser Zeit zurückholen. Danach ist er frei. |
| Alte Anmeldungen | Turnier- und Event-Anmeldungen behalten den Namen von damals. |
| Erwähnungen | `@alter-name` in alten Nachrichten führt 90 Tage zum Profil; danach zu niemandem bzw. zu einer Person, die den Namen später wählt. |
| Protokoll | Nur „Benutzername geändert“ mit der Kennung, ohne Namen. |
| Datenschutz | Die früheren Namen stehen in **Daten herunterladen** (`user.username_history`) und verschwinden mit **Konto löschen**; der tägliche Aufräum-Job nimmt sie nach 90 Tagen heraus. |

Ein automatisch vergebener Name (älteres Google-Konto) wird zuerst gewählt: Statt **Ändern** steht dort **Benutzername
wählen**. Die **App** hat das Ändern nicht; es geht auf der Website.

### Rundgang

Eine kurze Führung in sechs Schritten (#2690): **Profil** (Bild und Name), **Events**, **Turniere**, **Erfolge**, die
**LionsAPP** und **Benachrichtigungen**. Je Schritt ein Satz, der Weg dorthin („So kommst du hin: Einstellungen › Profil
› Grunddaten“) und – wo es den Bereich auf dem Bildschirm gibt – ein Ring um ihn: am PC in der Kopfzeile, am Handy in der
Leiste unten bzw. am Menü. Die Karte steht am PC neben dem Bereich, am Handy über der unteren Leiste; sie verdeckt weder
die Leiste noch die Kopfzeile. Oben steht der Fortschritt („2 von 6“).

| Wer | Was passiert |
| --- | --- |
| Neues Konto (angelegt seit dem Rundgang: Registrierung im Web, mit Google, in der App, Einladung der Verwaltung) | Der Rundgang kommt **einmal von selbst** nach der ersten Anmeldung im Web – nicht in der Verwaltung, auf Anmelde- oder Einwilligungsseiten. Der Server merkt sich am Konto, dass er erschienen ist; auf einem anderen Gerät kommt er nicht wieder. |
| Älteres Konto | Er wird **nicht aufgedrängt**. In Einstellungen → Übersicht steht einmal der Hinweis **Kurzer Rundgang?** mit **Rundgang starten**; das Kreuz schließt ihn für immer. |
| Alle | **Einstellungen → Profil → Grunddaten → Rundgang wiederholen** startet ihn jederzeit. |

Bedienen: **Weiter**, **Zurück**, **Überspringen**; mit der Tastatur auch die Pfeiltasten, **Escape** überspringt. Der
Fokus bleibt im Rundgang, der Rest der Seite ist solange gesperrt. Mit „Bewegung reduzieren“ gleitet nichts.

**Erfolg „Rundgang“:** zählt nur, wer bis **Fertig** geht – dann setzt der Server den Erfolg, einmal (ein wiederholter
Rundgang zählt nicht noch einmal). Überspringen gibt keinen Erfolg. Siehe [Erfolge](erfolge.md).

**Nie zwei Fenster zugleich:** Der Rundgang wartet, bis die Cookie-Wahl getroffen ist und keine Erfolgs-Zeremonie, keine
Kronen-Feier, kein Abo-Hinweis, keine Frage nach Browser-Benachrichtigungen und kein anderes Fenster offen ist. Solange er
läuft, warten diese – eine Zeremonie (etwa für den Erfolg „Rundgang“) oder eine eroberte Krone kommt direkt danach; die
zehn Sekunden der Kronen-Feier laufen erst ab dann. Nur eine **Abstimmung** hat Vorrang, weil sie zeitkritisch ist: Der
Rundgang pausiert (ohne Abschluss), die Abstimmung erscheint, und ist sie zu („Stimme abgeben“ oder „Später“), geht der
Rundgang beim selben Schritt weiter.

**Datenschutz:** Am Konto stehen vier Merker – von selbst zeigen, erschienen am, abgeschlossen am, Hinweis geschlossen
am. Sie stehen in **Daten herunterladen** unter `user` und verschwinden mit **Konto löschen**.

**App:** Die LionsAPP bekommt den Rundgang in einem eigenen Paket. Ein dort abgeschlossener Rundgang soll dieselben Merker
setzen, damit er im Web nicht noch einmal von selbst kommt.

### Begriffe

- **Konto löschen** heißt überall so (vorher „Konto anonymisieren“). Was passiert, steht auf der Karte: persönliche
  Daten werden überschrieben, Ergebnisse bleiben ohne Namen.
- **Daten herunterladen** (vorher „Datenexport“): eine Datei mit allem, was gespeichert ist.
- **Meine Daten** steht nur noch für Anschrift und Telefon in der Mitgliedschaft.

## Alte Adressen

Alte Adressen leiten weiter; Suche (`?invoice=`, `?meeting=`, `?event=`, `?link=` …) und Anker (`#versammlung`,
`#mitgliedskarte`, `#dieser-browser`) gehen mit. Die Zuordnung steht in `frontend/src/lib/meinBereich.js`
(`legacyTarget`).

| Alte Adresse | Neu |
| --- | --- |
| `/mein-bereich/<rest>` (#2753) | `/einstellungen/<rest>`, Suche und Anker bleiben |
| `/profile`, `/profile?tab=basic` | `/einstellungen/profil` |
| `/profile?tab=gaming`, `?tab=socials` | `/einstellungen/profil?tab=gaming` bzw. `?tab=socials` |
| `/profile?tab=notifications` | `/einstellungen/benachrichtigungen` |
| `/profile?tab=security`, `?tab=sessions` | `/einstellungen/konto` |
| `/profile?tab=appearance`, `?tab=calendar`, `?tab=about` | `/einstellungen/konto?tab=…` |
| `/profile?tab=privacy` | `/einstellungen/datenschutz` |
| `/profile?tab=invoices`, `/account/invoices` | `/einstellungen/rechnungen` |
| `/account/documents` | `/einstellungen/rechnungen?tab=unterlagen` |
| `/my/prizes` | `/einstellungen/rechnungen?tab=gewinne` |
| `/my/penalties` | `/einstellungen/rechnungen?tab=strafen` |
| `/privacy-account` | `/einstellungen/datenschutz?tab=daten` |
| `/members/area`, `/mitgliederbereich`, `/member-area` | `/einstellungen/verein` |
| `/members/membership` | `/einstellungen/mitgliedschaft` |
| `/members/meetings`, `/members/helfen`, `/members/documents`, `/members/news`, `/members/benefits` | `/einstellungen/verein/versammlungen`, `…/helfen`, `…/dokumente`, `…/news`, `…/vorteile` |
| `/profile?tab=teams`, `friends`, `achievements`, `honours`, `inbox` | unverändert: Teams, Spieler, eigenes Profil, Chats |

Das öffentliche Profil bleibt öffentlich unter `/u/<name>` (`/u/me` führt zum eigenen).

**Mails und Benachrichtigungen** nennen bewusst noch die alten Adressen: Die App öffnet Links wie `/profile?tab=…` und
`/members/membership` direkt im passenden Bildschirm, `/mein-bereich` kennt sie seit 1.7.15 (#2578), `/einstellungen` noch nicht. Im Browser leiten die
alten Adressen weiter. Umgestellt wird zusammen mit der App (Mein Bereich in der LionsAPP).

## Wenn etwas nicht klappt

| Fehlerbild | Ursache | Lösung |
| --- | --- | --- |
| „Verein“ fehlt in der Seitenleiste | Das Konto ist kein Vereinsmitglied (oder noch nicht zugeordnet). | Unter Mitgliedschaft steht der Weg zum Antrag; die Zuordnung macht der Vorstand. |
| Ein alter Link landet in der Übersicht | Die Adresse ist unbekannt (Tippfehler). | Gruppe in der Seitenleiste wählen; fehlt eine Weiterleitung, im Issue melden. |
| „Zu tun“ zeigt nichts, obwohl eine Rechnung offen ist | Die Mitgliederverwaltung antwortet gerade nicht. | Rechnungen & Unterlagen zeigt den letzten Stand mit Hinweis; später neu laden. |
| Der Rundgang kommt nicht von selbst | Das Konto ist älter als der Rundgang, er ist schon einmal erschienen, oder es steht gerade ein anderes Fenster (Cookie-Wahl, Zeremonie, Hinweis). | Unter Profil → Grunddaten **Rundgang wiederholen**; ältere Konten sehen den Hinweis in der Übersicht. |
| Bei einer offenen Rechnung fehlen QR-Code und „Kopieren“ | Der Verein hat den Zahlungs-QR-Code aus, das Konto ist nicht lesbar oder die Mitgliederverwaltung antwortet gerade nicht. | „Bezahlen“ oder die Bankverbindung auf dem PDF nutzen; der Kassier sieht den Grund unter Finanzübersicht → Rechnungsangaben. |

## Häufige Fragen

**Wo stelle ich die Saison-Deko ein?** Konto & Sicherheit → Darstellung.

**Wo finde ich mein Kalender-Abo?** Konto & Sicherheit → Kalender-Abo.

**Wie sehe ich den Rundgang noch einmal?** Profil → Grunddaten → **Rundgang wiederholen**.

**Wo sehe ich, wie andere mein Profil sehen?** Profil → Knopf **So sehen andere mich**, oder im Benutzermenü auf den
eigenen Namen.
