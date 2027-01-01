# Rollen und Rechte

Stand: Meilenstein „Web: Rollen und Rechte“ (#287–#292), Rollen nach Bereichen (#1300), Rollen II (#1350). Quelle der Wahrheit für
das, was eine Person im Adminbereich darf. Der Code dazu: `backend/services/permissions.py`
(Bereiche, Rollen, Vorstand), `backend/auth.py` (`require_area`), Web `frontend/src/lib/permissions.js`.

## Bereiche

Rechte hängen an Bereichen, nicht an einer Rangfolge. Eine Person kann mehrere haben.

| Bereich | Schlüssel | Was dazugehört |
| --- | --- | --- |
| Turnierleitung | `tournaments` | Turniere (auch Turnier-Vorlagen, `/api/tournament-templates`, und „Als Vorlage kopieren“ für Fast Lap und Event, `/api/copies`, #1658), Events, Stationen, Fast Lap, Saisons, Spiele, Gewinne, Strafen, Zugangslinks, PDF-Exporte. Keine Liga: In einer Staffel gibt der Bereich nur noch, was jede Person lesen darf (#2203) |
| Ligen | `leagues` | Alle Ligen, Seasons, Staffeln, Kader, Spiele und Ergebnisse der Liga, Vergabe der Zuständigen (#2203, [Rechte-Matrix](LIGA.md)) |
| Redaktion | `content` | News, Update-Notizen „Was ist neu“ (#3056), Galerie, Medien, Sponsoren, Partner, Referenzen, Serien (externe Wettbewerbe), Navigation, Sticker, Erfolge (Achievements), Seiten-Banner, Newsletter, Twitch-Streams |
| Vereinsverwaltung | `club` | Mitglieder und öffentliche Profile (mit CSV-Export), Anträge, Dokumente (auch gesperrte Downloads), Vorteile, Vorstand, Stammdaten und Kontakt der Vereinsdaten, Kontakt-Inbox, Benutzerliste (lesen, Rechte-Verlauf, E-Mail von Hand bestätigen, bannen mit Grund – Konten mit Adminbereich oder Admin-Rolle bannt nur der Superadmin, Superadmin-Konten niemand), Discord-Zähler |
| Finanzen | `finance` | Kosten und Abrechnung an Events (später Turnieren), Finanzübersicht mit Rechnungsaufträgen, Freigaben (#322, docs/ABRECHNUNG.md), Rechnungsangaben: Zahlungsziel, Zahlungsart, Bankkonto, Sprache der PDFs, „Steuersätze geprüft“, „gleich freigeben“ (#1358), „Zahlungs-QR-Code bei Rechnungen“ (#1244), Vereinsshop: Produkte, Preise, Varianten, Bestellungen (#1704, docs/SHOP.md), Sponsoren lesen und Sponsoring-Bericht mit Verlängerungsangebot (#2723; Sponsoren pflegen bleibt bei Redaktion) – die übrige Dolibarr-Technik bleibt bei System |
| System | `system` | Einstellungen (Mail, Branding, Discord, Auth), Game-Server, Betrieb, Logs, Audit, App-Logs, Push-Tests, App-Versionen, E-Mail-Vorlagen, Wartungsläufe für Uploads |
| Moderation | `moderation` | Moderationsseite: Meldungen, Wortfilter, Bildprüfung, Verwarnungen und Chat-Sperren (bei Konten mit Adminbereich nur der Superadmin, siehe unten); Direktnachrichten an jede Person. Keine Turnierrechte – wer zusätzlich als Helfer eingetragen ist, hat dort genau die Rechte des Einsatzes |

## Zwei-Faktor: Pflicht oder nur empfohlen (#2954)

Ab Werk ist die Zwei-Faktor-Anmeldung im Adminbereich **nur empfohlen**: Login, alle Bereiche, Rechte vergeben, Löschen
und Zahlungen gehen auch ohne. Das Adminmenü zeigt dann den Hinweis „2FA empfohlen“, der nichts sperrt. Der Superadmin
schaltet die Pflicht unter System → Zugang ein (`enforce_admin_mfa` im Einstellungs-Dokument `auth`, nur
`PUT /api/settings/auth` mit `require_super`). Einschalten geht nur mit eigener bestätigter Zwei-Faktor-Anmeldung, damit
er sich nicht selbst aussperrt. Ist die Pflicht an, gilt alles, was diese Seite unten zu „Zwei-Faktor“ sagt, unverändert;
ist sie aus, entfallen diese Bedingungen – die Bereiche selbst bleiben gleich. Wer 2FA eingerichtet hat, wird beim
Anmelden immer nach dem Code gefragt.

Technik: `services/admin_mfa_policy.py` hält den Schalter im Speicher, `get_current_user` frischt ihn vor jeder
angemeldeten Anfrage auf (höchstens alle 10 Sekunden); `needs_mfa` fragt dort. Web und App bekommen ihn als
`admin_mfa_enforced` am Konto, `GET /api/auth/mfa/status` sagt `required_for_admin` bzw. `recommended_for_admin`.
Solange der Wert nie gelesen wurde, gilt die Pflicht.

## Wer hat welchen Bereich

| Rolle | Bereiche | Zwei-Faktor (wenn Pflicht an) |
| --- | --- | --- |
| Superadmin | alle; vergibt Rollen und Freigaben; legt das Prüfkonto für die App-Stores an, sperrt und löscht es (#3146) | Pflicht |
| Club-Admin | alle | Pflicht (seit #291 auch für Mitgliederdaten und Einstellungen) |
| Turnierleitung (`tournament_admin`) | Turnierleitung, Moderation. **Nicht** Ligen: den Bereich vergibt der Superadmin einzeln (#2203) | Pflicht |
| Moderator | Moderation | nicht nötig |
| Spieler | keiner – außer Freigaben oder Vorstandsposten | – |

**Freigaben:** Der Superadmin kann einer Person einzelne Bereiche geben (Admin → Alle Benutzer):
Turnierleitung, Ligen, Redaktion, Vereinsverwaltung, Finanzen. System bleibt an Club-Admin und Superadmin gebunden.
Jede Freigabe steht im Audit-Log, die Person bekommt eine Meldung (#2125). Eine Freigabe zählt überall genauso wie die Rolle (#1350): Wer die
Turnierleitung über eine Freigabe hat, arbeitet in jedem Turnier, jeder Fast Lap, an den Stationen und bei
den Events wie mit der Rolle (Status, Turnierbaum, Anmeldungen, Check-in, Ergebnisse). Der Server prüft dafür
den Bereich (`services/permissions.is_tournament_lead`), nicht eine Rollenliste. Bei Teams zählt sie nur für die Pflege
(siehe die Team-Seite unten, #2202).

**Vorstand:** Wer einen aktiven Vorstandsposten hält oder vertritt (Admin → Vorstand), hat die
Vereinsverwaltung von selbst. Die Besetzung der Posten ist damit eine Rechtevergabe – deshalb (#1355): besetzt
wird über die Personensuche nur mit Vereinsmitgliedern (der Server lehnt andere ab), vorher nennt ein Satz die Rechte
(„… wird Kassier:in und bekommt damit die Vereinsverwaltung: Mitgliederdaten, Anträge, Dokumente, Benutzer.“), eine
Rückfrage bestätigt, und jede Besetzung steht im Protokoll (`board.assign`). Aktivieren und Deaktivieren bringt oder nimmt die Vereinsverwaltung: mit Rückfrage und Protokoll (`board.status`); dazu `board.create`, `board.update`, `board.delete` (#2125). Solange jemand einen lokalen Posten hält, lehnt der Server den Wechsel der Mitgliedschaft auf einen nicht aktiven Status ab (409): zuerst den Posten neu besetzen. Kommen die Rechte aus Dolibarr-Funktionen,
sagt der Satz „Der Posten ist nur für die Anzeige – die Rechte kommen aus Dolibarr.“ Führt Dolibarr den Vorstand,
lässt sich hier nichts ändern (Server: 409). Besetzen dürfen Vereinsverwaltung und System.

**Vorstand aus Dolibarr (#297):** Ist die Mitgliederverwaltung angebunden (Modus „Live“) und hat der
Superadmin unter Admin → Dolibarr → Bereiche freigegeben, welche Funktion die Vereinsverwaltung
öffnet, dann gilt **nur noch das**: Beginnt die Funktion in Dolibarr, ist der Bereich da; endet sie,
ist er beim nächsten Abgleich weg – ohne neues Anmelden. Der lokal gepflegte Vorstandsposten
verleiht dann nichts mehr, weil er sich redaktionell ändern lässt. Ableitbar ist allein die
Vereinsverwaltung, nie System, Moderation, Rollenvergabe oder Geldfreigaben; Rechnungsprüfung ist
eine Funktion, aber kein Vorstand. Zwei-Faktor bleibt Pflicht. Liegt der letzte gelungene Abgleich
mehr als 48 Stunden zurück, ruhen diese Rechte – die Mitgliedschaft nicht. Ausdrücklich vergebene
Freigaben bleiben davon unberührt. Anleitung: `docs/DOLIBARR.md`.

**Pro Turnier:** Unabhängig von der Rolle kann eine Person je Turnier zugewiesen werden
(Turnierseite → Staff: organizer, referee, scorekeeper, station_manager, stream_operator).
Ein `organizer` darf in seinem Turnier alles – Struktur, Ergebnisse, Check-in, Stationen und die
Gewinne dieses Turniers (#288). Ergebnisse eintragen dürfen außerdem `referee`, `scorekeeper` und die Station-Crew
(`station_manager`, Entscheidung zu #1139 – alles steht im Protokoll, die Turnierleitung kann korrigieren); sie alle
bekommen Dispute und abweichende Ergebnis-Meldungen ihres Bereichs sofort gemeldet (#1132, #1134). Das braucht
keinen Bereich und keine Zwei-Faktor-Anmeldung.
Die Ansicht „Turnierleitung“ (`/tournaments/<slug>/leitung`, in der App „Turnierleitung öffnen“, #1156) sehen alle
Helfer des Turniers; eintragen, „Rückgängig“ (nur der letzte Eintrag) und Streitfälle entscheiden (#1158) darf je Spiel
nur, wer dort Ergebnis-Recht hat – die Station-Crew nur an ihrer Station. „Braucht Aufmerksamkeit“ (#1160: Ergebnis
fehlt, Station defekt) geht an genau diese Leute. Fotos vom Ergebnis (#1157) sehen nur die Spieler des Spiels und die
Turnierleitung dieses Turniers; Moderatoren nur, wenn die Bildprüfung ein Foto zur Prüfung vorlegt. Dasselbe gilt für
weitere Nachweise in der Liga (Bilder und Video-Links zu Vorfall, Protest und Stellungnahme, #2360). Einen MOSS-Nachweis
sehen nur, wer ihn hochgeladen hat, Captain und Vertreter dieser Seite und die Liga-Leitung mit „Proteste“ oder „Ergebnisse
korrigieren“, die an dem Spiel nicht beteiligt ist – nicht die übrigen Spieler der eigenen Seite und nie die Gegenseite.
Dasselbe gilt je Fast Lap (Challenge → Staff). Turnierrechte, Fast-Lap-Zeiten, Events und Exporte
kommen nur aus dem Bereich Turnierleitung (Rolle oder Freigabe), Club-Admin, Superadmin oder einem solchen
Einsatz – auch für Moderatoren.

## Shop (#1704)

Der Vereinsshop hängt am Bereich **Finanzen** – kein eigener Bereich, Zwei-Faktor Pflicht. Der Server prüft jede
Route mit `require_area("finance")`; `scripts/check-code-patterns.py` (Regel 3) lässt keine Shop-Route ohne diesen
Wächter und keine öffentliche Shop-Route außer den dort einzeln freigegebenen durch. Jede Änderung steht mit Person und Grund in den Adminaktionen, nie mit
Anschrift (docs/SHOP.md).

| Shop-Admin (`/api/admin/shop/…`) | Spieler | Mitglied | Turnierleitung | Finanzen (Freigabe) | Club-Admin | Superadmin |
| --- | --- | --- | --- | --- | --- | --- |
| Produkte und Bestellungen lesen | – | – | – | ja | ja | ja |
| Bestellung mit Anschrift öffnen (steht im Protokoll, #1723) | – | – | – | ja | ja | ja |
| Bestellung erneut versuchen, zurück zur Zahlung, stornieren; Notiz; CSV-Export (#1723) | – | – | – | ja, mit Grund | ja, mit Grund | ja, mit Grund |
| Produkt anlegen, ändern (Preis, Sichtbarkeit) | – | – | – | ja, mit Grund | ja, mit Grund | ja, mit Grund |
| Variante anlegen, ändern | – | – | – | ja, mit Grund | ja, mit Grund | ja, mit Grund |
| Einstellungen lesen (#1706) | – | – | – | ja | ja | ja |
| Stufe Aus / Nur Admins / Vereinsmitglieder, Notschalter, Preise | – | – | – | ja, mit Grund | ja, mit Grund | ja, mit Grund |
| Stufe „Öffentlich“ einschalten (nur mit „Steuer geklärt“) | – | – | – | – | – | ja, mit Grund |
| Steuerregeln: Steuerprofil Versand, Pflichttext, Umsatzgrenze (#1701) | – | – | – | ja, mit Grund | ja, mit Grund | ja, mit Grund |
| Freigabe „Steuer geklärt“ (#1701; nur mit Steuerprofil Versand und „Steuersätze geprüft“) | – | – | – | – | – | ja, mit Grund |
| Printful-Schlüssel hinterlegen, entfernen (braucht zusätzlich System) | – | – | – | – | ja, mit Grund | ja, mit Grund |
| Printful-Verbindung testen (nur lesen) | – | – | – | ja | ja | ja |
| Designs und Druckbereiche lesen (#1708) | – | – | – | ja | ja | ja |
| Druckdatei hochladen, Shirtfarben, Druckbereich ändern (#1708) | – | – | – | ja, mit Grund | ja, mit Grund | ja, mit Grund |
| Produkt aufbauen: Printful-Produkt, Farben und Größen, Platzierungen, Designs, Preise übernehmen (#1707) | – | – | – | ja | ja | ja |
| Prüfen, zurückziehen, archivieren (#1707) | – | – | – | ja | ja | ja |
| Veröffentlichen (nur nach bestandener Prüfung, #1707) | – | – | – | ja, mit Grund | ja, mit Grund | ja, mit Grund |
| Mit Printful abgleichen (#1709) | – | – | – | ja | ja | ja |
| ohne bestätigte Zwei-Faktor-Anmeldung | – | – | – | – | – | – |

Moderator und Vereinsverwaltung (Vorstand) haben keinen Zugriff, solange ihnen Finanzen nicht ausdrücklich
freigegeben ist. Einzige öffentliche Shop-Route ist die Druckdatei für Printful
(`/api/shop/print-files/<Zufallsschlüssel>/<design>-v<version>.png`, #1708) - ohne Anmeldung, aber nur mit dem
256-Bit-Schlüssel der Version; bewusst in Regel 3 freigegeben. Shop-Seiten für Mitglieder und Öffentlichkeit gibt es noch nicht (#1712); wer sie sehen darf,
entscheidet dann die Stufe (`services/shop_access.py`):

| Stufe | Gast | Spieler | Mitglied | Turnierleitung | Finanzen | Club-Admin | Superadmin |
| --- | --- | --- | --- | --- | --- | --- | --- |
| Aus (Vorgabe) | – | – | – | – | – | – | – |
| Nur Admins (Test) | – | – | – | – | ja | ja | ja |
| Vereinsmitglieder | – | – | ja | – | ja | ja | ja |
| Öffentlich | ja | ja | ja | ja | ja | ja | ja |

Finanzen, Club-Admin und Superadmin zählen nur mit bestätigter Zwei-Faktor-Anmeldung; als Mitglied geht es ohne.

## Bannen, Strikes und Chat-Sperren (#1300, #1350)

1. **Superadmin-Konten lassen sich nicht bannen** – auch nicht von einem anderen Superadmin. Wer gebannt
   werden soll, verliert zuerst die Rolle; danach gilt der normale Weg. Der Server antwortet: „Superadmin-Konten
   lassen sich nicht bannen. Zuerst die Rolle ändern.“
2. **Konten mit Adminbereich oder Admin-Rolle** – aus Rolle, Freigabe, Vorstandsposten oder Dolibarr-Funktion –
   bannt und entbannt nur der Superadmin. Derselbe Schutz gilt in der Moderation: Strikes, Chat-Sperren
   (Hinweis, Verwarnung, Sperre), eine Meldung als „berechtigt“ (zählt als Strike), Aufheben, Zurücknehmen und
   Einsprüche bei solchen Konten setzt nur der Superadmin – bei einem Strike mit Grund, der im Protokoll steht.
   Die Moderation sieht in „Personen“ statt der Knöpfe den Satz „Konto mit Adminbereich – Strikes und
   Chat-Sperren setzt und nimmt nur der Superadmin zurück.“, die Benutzerliste den passenden Satz zum Bannen.
3. Das eigene Konto bannt niemand. Gebannt wird immer mit Grund (mindestens fünf Zeichen); der Grund steht im
   Protokoll.
4. **Team-Chats bleiben zu:** Moderatoren öffnen Team-Chats nicht ohne Meldung; gemeldete Nachrichten sehen sie
   in der Moderation.
5. Normale Konten sperrt und verwarnt die Moderation wie bisher. Automatische Strikes (Wortfilter, Bildprüfung)
   kommen vom System, nicht von einer Person.

## Alle Benutzer (#1357)

Die Liste ist nur zum Lesen: Name, Konto-Art, Rolle als Wort, Bereiche als Schilder, gesperrt ja/nein. „Bearbeiten“
öffnet ein Seitenblatt (am Handy als ganze Seite):

- **Superadmin:** ändert Rolle und Freigaben anderer Konten; die eigene Rolle ist nur lesbar, und der letzte Superadmin lässt sich weder herabstufen noch löscht er sein eigenes Konto (Server: 409, #2125). Erst mit „Speichern“ und einer Rückfrage, die in einem Satz sagt, was die
  Person bekommt oder verliert („Erika Beispiel bekommt damit Zugriff auf Vereinsverwaltung (Mitgliederdaten, Anträge,
  Dokumente und Benutzer).“). Unter „Mehr“: „Zugangs-Mail erneut senden“ (mit Rückfrage) und „Konto löschen“ (erst
  nach Eintippen des Namens).
- **Club-Admin und Vereinsverwaltung:** sehen Rolle und Bereiche als Text, ohne Auswahl, und sperren Spieler-Konten mit
  Grund. Die Person bekommt den Grund per Mail („Konto gesperrt“); er steht auch im Protokoll.
- **E-Mail von Hand bestätigen** (Vereinsverwaltung, `POST /api/users/{id}/confirm-email`, #2880): wenn die
  Bestätigungsmail nicht ankommt. Nur bei unbestätigten, aktiven Konten, nie beim eigenen, immer mit Grund (mindestens
  fünf Zeichen); Konten mit Adminbereich oder Admin-Rolle bestätigt nur der Superadmin. Im Protokoll steht
  `user.email_confirmed_by_hand` mit Person, Zeit und Grund. Weil der Zugriff aufs Postfach damit nicht bewiesen ist,
  ordnet die Website ein solches Konto **nie von selbst** einem Dolibarr-Mitglied zu – das geht nur von Hand.
- Zum Mitgliedsantrag eingeladen wird auf „Bewerbungen“ (#1356); das Blatt zeigt nur den Stand („eingeladen am …“).
- **Rechte-Verlauf** (Vereinsverwaltung, `GET /api/users/{id}/rights-history`, #2125): Rollen, Freigaben und Vorstandsposten dieser Person, nur mit Art, Werten, Zeit und Name der handelnden Person; kein Griff ins ganze Protokoll.
- Wer Rolle, Freigabe oder Posten bekommt oder verliert, bekommt eine Meldung, die sich nicht abbestellen lässt (Art `rights_change`), bei neuem Adminbereich mit dem Hinweis auf die Zwei-Faktor-Anmeldung.

## Bewerbungen (#1356)

Oben steht „+ Zum Antrag einladen“ mit der Personensuche (nur Konten ohne Mitgliedschaft; wer schon eingeladen ist,
steht mit „ist schon eingeladen – offen seit …“ da). Einladen darf nur die Vereinsverwaltung; ein Mitglied bekommt
einen Hinweis statt einer Einladung, eine zweite Einladung ist die bestehende. Jeder Stand steht als Satz mit dem
nächsten Schritt („Wartet auf Dolibarr – dort annehmen oder ablehnen, hier erscheint es von selbst“, „Offen – annehmen
oder ablehnen“, „Aufgenommen am …“); Annehmen und Ablehnen gibt es nur, wo die Website entscheidet – Anträge über
Dolibarr öffnet „In Dolibarr öffnen“.

## Newsletter am Beitrag (#1359)

Der Kasten „Verteilen“ im News- und Event-Editor zeigt, was hinausgeht: den Newsletter mit der Zahl der Empfänger (nie
Namen oder Adressen) und „Jetzt senden“ bzw. „gesendet am … an …“, die Meldung an Mitglieder oder Vorstand und die
Discord-Vorschau. Den Newsletter einer **News** schicken Redaktion und System, den eines **Events** auch, wer das Event
bearbeiten darf (Turnierleitung; Entscheidung vom 07.10.2026). **Ein zweites Mal** senden nur Redaktion und System, immer
mit Rückfrage. Entwürfe und „Nur intern“ gehen nicht als Newsletter hinaus und gelten nicht als gesendet. Unter
E-Mail → Newsletter steht für System nur noch der Verlauf.

## Adventkalender und Ostereiersuche schalten (#1360)

Wer den Adventkalender oder die Ostereiersuche füllt – **Redaktion und Vereinsverwaltung** (und System) –, schaltet sie
oben auf der eigenen Seite ein und aus und wählt, wo sie erscheinen (Website, App). Der Server-Weg
(`PUT /api/seasonal/switch/{key}`) kennt nur diese zwei; jede Änderung steht im Protokoll (`seasons.switch`). Unter
Auftritt → Jahreszeiten stehen beide nur noch zum Lesen; den Hauptschalter, Deko, Wetter und alle anderen Jahreszeiten
schaltet weiter System.

## Anmeldungen & Einlass (#1372)

Die Arbeitsseite `/events/<slug>/leitung` (`GET /api/events/{id}/lead`) und **„Nachricht an alle Angemeldeten“**
(`POST /api/events/{id}/lead/message`) sind **Turnierleitung** mit Zwei-Faktor – wie Liste und Ändern der Anmeldungen
bisher. Vorstand (Vereinsverwaltung), Moderation und Angemeldete bekommen 403; der Vorstand sieht die Teilnehmer weiter
auf der Event-Seite (#397). Eine Zeile trägt Name, Status, Plätze, Begleitpersonen, den Merker „hat Notiz“ und die Mail-Adresse nur
gekürzt (`p***@…`) – keine Konto-Kennung, kein Geld; die Notizen holt die Detailansicht je Anmeldung
(`GET /api/events/{id}/lead/registrations/{rid}`, ebenfalls Turnierleitung). Geändert wird über den vorhandenen Weg
`PATCH /api/events/{id}/registrations/{rid}` (Plätze, Preis, Belohnung). Die Nachricht geht nur mit der bestätigten
Empfängerzahl hinaus, je Person einmal an alle mit „angemeldet“ oder „da“ (ohne gesperrte, deaktivierte und gelöschte Konten), als Benachrichtigung und – wenn die Person
Mails zu „Turnier-Updates“ zulässt – als Mail über die Warteschlange; höchstens eine je Minute und Event und je Absender. Protokoll:
`event_messages` und Audit `event.message.send`. Ein Einlass-Helfer mit eingeschränkter Sicht (nur Suchen und
Einchecken) folgt mit #1375. Code: `services/event_lead.py`.

## Dienstplan für Helfer (#2635)

| Wer | Darf |
| --- | --- |
| Turnierleitung (`tournaments`) oder Vereinsverwaltung (`club`), je mit Zwei-Faktor | Überblick `GET /api/admin/duty-rosters`, Plan am Event `/api/admin/events/{id}/duty…`: Bereiche, Vorgaben, Dienst- und Pausenblöcke, „Geprüft“, Veröffentlichen; Personensuche mit dem Zweck `duty_roster` (alle Konten). Stufe 2: Änderungswünsche bestätigen (auch gleich eintragen) oder ablehnen (`…/duty/requests/{id}/approve|reject`), Pausen-Vorschläge übernehmen (`…/duty/break-suggestions`), Druck mit Namen und – per Häkchen – Telefon (`GET …/duty/print`), Vorlagen für Bereiche (`/api/admin/duty-templates`). Schichten (#2718): Schichten des Events (`PUT …/duty/shift-defs`), eigene Schicht-Zeiten je Bereich, mehrere Personen in einem Schritt (`POST …/duty/shifts/bulk`), Schicht-Sätze (`/api/admin/duty-shift-sets`), Schicht-Wünsche abfragen und beenden (`…/duty/shift-wishes`, `…/close`, `GET …/duty/wish-sources`) und alle Wünsche mit Notiz sehen. Stufe 4: begonnene Dienste als geleistet (mit Minuten) oder nicht erschienen erfassen und zurücksetzen (`POST …/duty/done`); den TV „Wer ist gerade wo“ ein- und ausschalten (`PUT …/duty/tv`, erst nach dem Veröffentlichen – den Link mit Anzeige-Schlüssel erstellt die Turnierleitung unter TV & Beamer) |
| Eingeteilte eines veröffentlichten Plans (jedes Konto, auch ohne Bereich) | `GET /api/events/{id}/dienst`: eigene Blöcke und der ganze veröffentlichte Plan mit Namen; Telefon der Ansprechperson nur im eigenen Bereich. Merker `has_duty_roster` öffnet „Mein Dienst“ (`/admin/dienst`, Abschnitt „Dienstpläne“). Stufe 2: zu eigenen veröffentlichten Blöcken einen Wunsch abgeben und zurückziehen (`POST …/dienst/wuensche`, `…/zurueckziehen`), als Tausch-Ziel zusagen oder ablehnen (`…/antwort`); eigene Dienste als Kalender-Datei (`GET /api/calendar/duty/{block}.ics`) und im persönlichen Kalender-Abo |
| Ansprechperson eines Bereichs (jedes Konto, am Bereich eingetragen) | Stufe 4, Teil 3 (#2635): `GET`/`POST /api/events/{id}/dienst/geleistet` – begonnene Dienste in den eigenen Bereichen als geleistet (mit Minuten) oder nicht erschienen erfassen und zurücksetzen, nur bei veröffentlichtem Plan und nur veröffentlichte Dienste ohne offene Änderung; Ansprechperson muss im veröffentlichten und im aktuellen Stand eingetragen sein; nie die eigenen Dienste (403), fremde Bereiche und alle anderen 404 |
| Zu Schicht-Wünschen Gefragte (#2718, jedes Konto, auch ohne Dienst) | `GET`/`PUT /api/events/{id}/dienst/schicht-wuensche`: je gefragtem Tag eine Wahl und eine Notiz, bis zur Frist; die eigene laufende Abfrage unter `shift_wishes` in `/api/users/me/duty`; `has_duty_roster` öffnet „Mein Dienst“ auch dafür |
| Alle anderen (auch Leitung ohne Einteilung, Gäste) | `…/dienst` und `…/dienst/schicht-wuensche` antworten 404, als gäbe es keinen Plan; Wünsche zu fremden Blöcken 404; die Verwaltung 403 bzw. 401 |

Der Dienst-Weg prüft selbst – auch bei vereinsinternen Events und Unter-Events, ohne die Event-Seite freizugeben. Jede Änderung
nennt den gelesenen Stand (`version`, sonst 409) und läuft unter der Sperre des Events; gesperrt ist nur die Überschneidung bei einer
Person, alles andere sind Hinweise. Audit `duty.area.*`, `duty.shift.*`, `duty.rules.update`, `duty.publish`, `duty.schedule_checked`,
`duty.request.*`, `duty.breaks.apply`, `duty.template.*`, `duty.shift_defs.update`, `duty.shift.bulk_create`, `duty.shift_set.*`,
`duty.shift_wishes.*`, `duty.tv.update` nur mit Kennungen. Ansprechpersonen bekommen erst in Stufe 4 ein Recht
(„geleistet“ für ihren Bereich). Code: `services/duty_roster.py`, `services/duty_checks.py`, `services/duty_time.py`, Stufe 2
`services/duty_requests.py`, `services/duty_breaks.py`, `services/duty_templates.py`, `services/duty_reminders.py`, Schichten
`services/duty_shift_defs.py`, `services/duty_shift_sets.py`, `services/duty_shift_wishes.py`; Handbuch:
[Dienstplan](handbuch/dienstplan.md).

## Übungsmodus für Helfer (#1685)

Jedes angemeldete Konto darf üben – auch wer noch nirgends eingeteilt ist; Gäste bekommen 401. `/api/practice` (Seite
`/turniertag/uebung`) zeigt das eigene Übungsturnier: Testspieler, zwei Stationen, Aufrufen, Freigeben, Starten, Ergebnis,
„Jetzt auslosen“ und Fast-Lap-Zeiten (`POST …/matches/{id}/call|release|start|result`, `…/draw`, `…/fastlap`), „Auf Anfang“
mit `POST …/reset`. Alles steht nur beim eigenen Konto in `practice_drills` – keine Meldungen, Benachrichtigungen, Wertungen,
Protokolle oder TV-Anzeigen; niemand sonst sieht es. Jeder Schritt nennt den gelesenen Stand (`version`, sonst 409). Beim
Löschen des Kontos geht die Übung mit (`PURGED`). Code: `services/practice_drill.py`, `routes/practice_routes.py`.

## Fotos vom Event (#1185, #1186)

**Einsenden** dürfen Mitglieder (wer Mitglieder-Inhalte sieht, siehe unten) – nur ins Album eines Events, vom ersten
Event-Tag bis sieben Tage nach dem letzten, höchstens 20 Bilder je Person und Album und nur mit dem Haken „Die Personen
auf den Fotos sind einverstanden“. Gäste sehen den Knopf nicht. Jedes Bild wird neu gespeichert (ohne EXIF und GPS-Ort),
liegt bis zur Freigabe privat und geht durch die Bildprüfung. **Freigeben oder ablehnen** dürfen Redaktion und
Vereinsverwaltung (also auch der Vorstand) – an einem Ort, Admin → Content → Galerie (Kasten „Eingesandte Fotos“); wer nur die Vereinsverwaltung hat, sieht
dort nur die Einsendungen, nicht die Alben-Verwaltung. Freigeben geht erst, wenn die Bildprüfung nichts gefunden hat;
abgelehnte Bilder werden gleich gelöscht. Jede Entscheidung steht im Protokoll (`gallery.submission_approve`,
`gallery.submission_reject`). **„Die Fotos sind da“** geht einmal je Album an die Angemeldeten des Events (Event und
Turniere, Teams mit allen Mitgliedern) unter „Turnier-Updates“ – bei Mitglieder-Alben nur an Mitglieder, unter
„Vereinsintern“. Code: `services/event_photos.py`.

## Mitglieder-Inhalte (#1350)

Inhalte mit der Sichtbarkeit „Nur Mitglieder“ – News, Events, Galerie, Dokumente wie Protokolle, Spielserver,
Seiten-Banner – und der Mitgliederbereich (Discord-Kanäle, Steam-Status) sehen **aktive Mitglieder und
Ehrenmitglieder** sowie, wer den Bereich **Vereinsverwaltung oder System** hat (über Rolle, Freigabe,
Vorstandsposten oder Dolibarr-Funktion). Die Rolle Turnierleitung allein reicht dafür nicht; Moderatoren und die
Turnierleitung sehen Mitglieder-Inhalte als Mitglied. Code: `services/visibility.sees_member_content`.

Ausnahme mit Grund: **Events, Turniere und Fast Laps** gehören zur Turnierleitung – sie legt sie an, checkt beim
Einlass ein und wertet aus. Mit dem Bereich Turnierleitung (Rolle oder Freigabe) sieht man sie deshalb auch mit
„Nur Mitglieder“ (Listen, Event-Seite, Kalender, Suche, App), Alben und News am Event dagegen nur als Mitglied
oder mit Vereinsverwaltung/System. Code: `services/visibility.lead_can_see`.

Im **Kalender** (`GET /api/calendar`, Web `/calendar`, App-Monat im Tab Events) stehen seit #1190 auch
**Versammlungen und die eigenen Helferschichten** (Art `club`, grün) – nur für Konten mit Weg zur Vereinsakte, und nur
die Sitzungen, zu denen die Person im Vereinsmodul eingeladen ist (der Vorstand so auch seine Vorstandssitzungen),
sowie die Schichten, für die sie eingetragen ist. Ohne Namen anderer, Tagesordnung oder Einwahl-Link; ein Tipp führt
in den Mitgliederbereich. Der öffentliche Abo-Feed bleibt ohne sie. Interne Events stehen nicht mehr zusätzlich im
Mitgliederbereich, sondern bei den Events und im Kalender. Code: `services/club_calendar.club_items`.

**„Nur meine“ und persönlicher Kalender-Link (#1189):** `GET /api/calendar/mine` sagt nur der angemeldeten Person, wofür
sie dabei ist (Event-Anmeldung, Turnier selbst oder mit einem eigenen Team, Fast Lap gefahren). Den privaten Abo-Link
erzeugt, erneuert und schaltet jede Person nur für sich selbst (`/api/calendar/personal`); gespeichert ist nur der Hash
des Tokens, die Adresse zeigt die Website einmal. Der Feed `GET /api/calendar/personal/{token}.ics` enthält nur, was die
Person selbst sehen darf und wofür sie angemeldet ist, dazu ihre zugesagten Versammlungen und eigenen Schichten – ohne
Sitzung gilt dort keine Zwei-Faktor-Ausnahme der Turnierleitung. Gesperrte oder abgeschaltete Konten bekommen nichts,
beim Löschen des Kontos fällt der Link weg. Code: `services/personal_calendar.py`.

Die Team-Seite in Web und App folgt dem Server: Team bearbeiten und Co-Teams dürfen Leitung, Co-Leitung, Turnierleitung,
Club-Admin und Superadmin; die Freigabe Turnierleitung zählt dabei nur für diese Pflege samt Team-Logo und nur bei öffentlichen
Teams (`can_edit_team`, #2202) – Team-Banner, Team-Chat, private Teams, Beitrittscode und Einladungen bleiben bei der Rolle. Mitglieder entfernen Leitung, Co-Leitung, Club-Admin und Superadmin; auflösen, Rollen
ändern, die Leitung übergeben und öffentlich/privat schalten Leitung, Club-Admin und Superadmin; ein aufgelöstes Team
wiederherstellen Club-Admin und Superadmin, die frühere Leitung nur nach eigenem Auflösen (#2128). Die Teamliste im Admin sehen die Bereiche
Turnierleitung und Vereinsverwaltung; alle Beitrittscodes erneuern Club-Admin und Superadmin. Moderatoren sehen auf fremden Team-Seiten keine Verwaltungs-Knöpfe. Die Admin-Rollen zählen
dabei – wie überall – nur mit bestätigter Zwei-Faktor-Anmeldung (#1469); Leitung und Co-Leitung brauchen sie für ihr
Team nicht. Seit #1479 schickt der Server das fertige Ergebnis mit (`can_manage`, `can_remove_members`,
`can_dissolve`, `can_change_roles`); fehlt einer Admin-Rolle nur die Zwei-Faktor-Anmeldung (`admin_needs_second_factor`), steht statt der
Knöpfe „2FA einrichten“ da.

**„Spielst du auch mit?“ (#1184):** nach der Event-Anmeldung meldet `POST /api/events/{id}/play-along` die gewählten
Einzel-Turniere des Events an – nur mit Konto, nur für die Person selbst. Je Turnier läuft die normale Selbstanmeldung
mit allen Regeln (Sichtbarkeit, Frist, Event-Pflicht #875, Startgeld #319, voll → Warteliste); es gibt keine Abkürzung.
Team-Turniere meldet weiter die Teamleitung auf der Turnierseite an, Turniere anderer Events lehnt der Weg ab. Die
Auswahl (`GET …/play-along`) zeigt nur Turniere und Fast Laps, die die Person sehen darf. Code:
`services/event_play_along.py`.

**Event als Klammer in der Verwaltung (#1371):** Turniere und Fast Laps verbindet nur noch das Event – Abschnitt
„Programm“ (`GET/POST /api/events/{id}/program`, `DELETE …/program/{kind}/{id}`, Anlegen mit Vorbelegung über
`POST /api/events/{id}/tournaments` und `…/fastlaps`). Das ist Turnierleitung mit Zwei-Faktor wie das Bearbeiten des Events;
Helfer eines Turniers (auch Organisation) ordnen nichts zu. Turnier- und Fast-Lap-Formular ändern das Event nicht. Welche
Sponsoren bei welchem Event erscheinen, legt nur die **Redaktion** beim Sponsor fest (bei allen oder bei ausgewählten Events);
das Event zeigt sie an und nimmt keine eigene Auswahl mehr an. Code: `services/event_program.py`.

In der App fragt die Team-Seite dieselben Rollen wie der Server: Team bearbeiten und Co-Teams dürfen Leitung,
Co-Leitung, Turnierleitung, Club-Admin und Superadmin; Mitglieder entfernen Leitung, Co-Leitung, Club-Admin und
Superadmin. Moderatoren sehen auf fremden Team-Seiten keine Verwaltungs-Knöpfe. Die Admin-Rollen zählen dabei –
wie überall – nur mit bestätigter Zwei-Faktor-Anmeldung (#1469); Leitung und Co-Leitung brauchen sie für ihr Team nicht.

## Personen, Teams und Sponsoren wählen (#1354)

Wo die Verwaltung eine Person wählt, sucht sie nach dem Namen (`GET /api/admin/people/search?purpose=…`). Treffer
tragen nur Kennung, Name, Bild und eine Zeile Zusammenhang („Mitglied“, „Team Lions Rocket“, „angemeldet“) –
höchstens zehn, nie E-Mail-Adresse oder Rolle; eine E-Mail-Adresse als Suchbegriff findet nichts. Die volle
Kontoliste mit E-Mail-Adressen bleibt bei „Alle Benutzer“ (Vereinsverwaltung).

| Zweck | Wo | Wer darf suchen | Wen findet die Suche |
| --- | --- | --- | --- |
| `tournament` | Turnier: Teilnehmer hinzufügen, Helfer | Turnierleitung (Rolle oder Freigabe) und Helfer dieses Turniers mit Organisation, Schiedsrichter oder Ergebnisdienst – nicht Stationsleitung oder Stream-Betreuung | aktive Konten |
| `fastlap` | Fast Lap: Fahrer, Fast-Lap-Team | Turnierleitung und Helfer dieser Fast Lap | aktive Konten (mit „Vereinsmitglied ja/nein“ für die Wertung) |
| `access_links` | Speziallinks | Turnierleitung; an einer Liga-Staffel (`context_id`) stattdessen „Liga verwalten“ (#2262) | aktive Konten |
| `board` | Vorstand besetzen | Vereinsverwaltung, System | nur Vereinsmitglieder (und gepflegte Mitgliederprofile ohne Konto) |
| `invite` | Bewerbungen: zum Antrag einladen | Vereinsverwaltung | Konten ohne aktive Mitgliedschaft, mit „ist schon eingeladen“ |
| `reference_series` | Serien: Captain einer Saison hinzufügen (#1749) | Redaktion | nur aktive Vereinsmitglieder |
| `season` | Jahreswertung: Punkte korrigieren (#2123) | Turnierleitung | aktive Konten |

Teams kommen als kleine Auswahl (`GET /api/admin/choices/teams?tournament_id=…`, wie `tournament`), Event-Sponsoren
mit dem Haken „Events“ nur mit Name und Logo (`GET /api/admin/choices/sponsors`: Turnierleitung, Redaktion, System).
Jede Liste lädt für sich: fehlt ein Recht, steht an der Stelle ein Satz, der Rest der Seite geht weiter.

## Externe Serien: Vorstand und Captains (#1749)

Ergebnisse externer Serien trägt der Vorstand ein – der Bereich Redaktion darf jede Serie. Zusätzlich kann der Vorstand
je Saison Captains eintragen, die nur für diese eine Saison Ergebnisse und Scoreboards hochladen.

| Was | Redaktion (Vorstand) | Captain dieser Saison | Captain einer anderen Saison, alle anderen |
| --- | --- | --- | --- |
| Spur und Saison anlegen, bearbeiten, archivieren, Regeln ändern | ja | nein | nein |
| Captains hinzufügen, Ablauf und Veröffentlichen-Recht ändern, entfernen | ja | nein | nein |
| Saison in der Verwaltung öffnen | ja | ja | nein |
| Kalender der Saison ansehen (#1742) | ja | ja, nur lesen | nein |
| Termine anlegen, einfügen, verschieben, absagen, ordnen (#1742) | ja | nein | nein |
| Ergebnisse eintragen (Entwurf, #1744) | ja | ja | nein |
| Ergebnisse veröffentlichen | ja | nur wenn die Saison auf „Captain veröffentlicht direkt“ steht oder der Captain das Recht „Darf veröffentlichen“ hat | nein |
| Entwurf eines Captains freigeben oder verwerfen (#1744) | ja | nein | nein |
| Original-Bilder je Termin hochladen und einordnen (#1933) | ja | ja – als Entwurf, eigene Entwürfe einordnen; direkt freigegeben mit Recht zum Veröffentlichen | nein |
| Original-Bild einzeln freigeben oder löschen (#1933, Löschen im Adminprotokoll) | ja | nein | nein |
| Partner-Plattform einstellen, Turniertage holen und als Entwurf übernehmen (#1964) | ja | nein | nein |
| Saisontabelle einlesen, vergangene Runden als Entwurf nachtragen (#1928) | ja | nein | nein |
| Saison- und Teamtabelle per Bild lesen, Teamwertung laut Veranstalter übernehmen (#1999) | ja | nein | nein |

- **Zwei-Faktor ist Pflicht** – für den Vorstand wie für Captains (Entscheidung 7 des Obmanns). Ohne bestätigte
  Zwei-Faktor-Anmeldung antwortet der Server mit dem Hinweis darauf; das Web führt zur Einrichtung.
- **Nur Vereinsmitglieder:** Captain kann nur werden, wer aktives Vereinsmitglied ist (aktiv oder Ehrenmitglied).
  Endet die Mitgliedschaft, endet das Captain-Recht beim nächsten Aufruf; der Vorstand sieht den Eintrag mit Hinweis.
- **Ablauf:** jeder Captain hat einen letzten Tag (`valid_until`, Wiener Tag, einschließlich, Pflicht – ein Recht ohne
  Ende gibt es nicht). Ab dem Tag danach gilt es nicht mehr, ohne neue Anmeldung: der Server prüft bei **jedem** Aufruf.
  In einer archivierten Saison haben Captains kein Recht mehr.
- **Standard:** Einträge eines Captains sind Entwürfe, der Vorstand gibt frei. Direkt veröffentlichen geht nur, wenn
  der Vorstand es je Saison (`publish_mode`) oder je Captain (`can_publish`) einschaltet.
- **Veröffentlichte Ergebnisse:** Wer nicht veröffentlichen darf, ändert ein veröffentlichtes Ergebnisblatt nie
  direkt. Die Änderung wird ein neuer Entwurf daneben, den der Vorstand freigibt; bis dahin bleibt das veröffentlichte
  Blatt sichtbar (`SeriesAccess.edit_target`).
- **Kennungen:** Termine, Ergebnisblätter und Teilnehmer gehören zur Saison aus dem Pfad; eine Kennung aus einer
  anderen Saison antwortet mit 404 – auch für den Vorstand.
- **Wo:** Captains verwaltet der Vorstand auf der Seite der Saison (Admin → Serien → Saison → „Captains“). Ein Captain
  sieht seine Saisons unter „Mein Dienst“ → „Meine Serien“ (`/admin/dienst`); `/admin` führt Captains ohne
  Verwaltungsbereich dorthin. Die Seite der Saison zeigt ihm keine Knöpfe des Vorstands.
- **Protokoll:** Hinzufügen, Ändern und Entfernen stehen im Adminprotokoll (`reference_series.staff_add`,
  `reference_series.staff_update`, `reference_series.staff_remove`) mit Vorher und Nachher; Ergebnisse mit
  `reference_result.save`, `.pending_draft`, `.approve` und `.discard`, der alte Stand als Revision
  ([API zum Eintragen](entwicklung/serien-ergebnisse.md)).
- **Code:** `services/reference_series_access.py` (`require_series_editor`, `SeriesAccess`), Verwaltung in
  `routes/reference_staff_routes.py`.

## Liga: Bereich „Ligen“, Zuständige und Befangenheit (#2203)

Die Liga hängt am Bereich **Ligen** (`leagues`), nicht mehr an der Turnierleitung. Wer ihn hat, darf alle Ligen; Superadmin und
Club-Admin haben ihn von selbst, andere per Freigabe. Die Rolle Turnierleitung hat ihn nicht. Zusätzlich vergibt der Bereich je Liga
**Zuständige** mit einzelnen Zuständigkeiten: Liga verwalten, Season konfigurieren, Teams freigeben, Kader prüfen, Spiele betreuen,
Ergebnisse korrigieren, Proteste, Strafen, Regeln veröffentlichen. Zuständige brauchen Zwei-Faktor, keinen Bereich; die Zuständigkeit öffnet die
Liga-Seiten auch neben anderen Bereichen und neben einem Helfer-Einsatz (#2230). Admin-Medien gibt sie nicht: Bilder laden Zuständige als eigene
hoch. Jede Vergabe steht im Protokoll, die Person bekommt eine Meldung.

**Befangenheit:** Wer in einem Spiel selbst beteiligt ist (Kader einer Seite, Captain, Vertreter, Hauptteam-Leitung), korrigiert dort
keine Ergebnisse, entscheidet keine Proteste, verhängt keine Strafen zum Spiel und setzt keinen Termin direkt (als Captain oder Vertreter gilt Vorschlag und Zustimmung). Es entscheidet eine zweite berechtigte Person. Nur der
Superadmin darf als Notausnahme, mit Pflichtgrund im Protokoll (`league.conflict.override`).

Dasselbe gilt für die **Anmeldung des eigenen Teams** (#2245, Entscheidung Nr. 73): Kader des Co-Teams, Captain, Vertreter, Leitung und Co-Leitung des
Hauptteams und wer den Antrag eingereicht hat, prüfen, nehmen an, lehnen ab, setzen auf die Warteliste und teilen nicht zu, auch mit „Teams freigeben“
oder dem Bereich Ligen. Anträge anderer Teams entscheiden sie weiter. Der Superadmin nur als Notausnahme mit Grund (mindestens fünf Zeichen), der Grund steht
im Verlauf des Antrags und im Protokoll.

**Helfer an Staffeln** lesen, ändern aber nichts. Sonstige Turniere bleiben unverändert. Die Matrix je Route steht in
[`LIGA.md`](LIGA.md), Abschnitt 12. Code: `services/league_permissions.py`.

**Ausrüstung und Sperrliste (#2218):** Die Bibliothek (Waffen, Aufsätze, Ausrüstung je Spiel) pflegt wie die Maps die **Turnierleitung**
(`tournaments`) - auch Unterkategorien und das Verschieben von Einträgen (#2287, `…/equipment/categories/{key}/subcategories`,
`…/equipment/move`). Die Sperrliste einer Season speichert und entfernt, wer **Season konfigurieren** hat oder den Bereich Ligen; lesen und
Versionen vergleichen darf jede Zuständigkeit der Liga. Öffentlich steht sie nur auf der Ligaseite einer sichtbaren Season und im Regelwerk.

## Liga: Co-Team mit Captain und Vertreter (#1649)

In der Liga spielt ein **Co-Team** eines Vereinsteams – Vertrag in [`LIGA.md`](LIGA.md). Jedes Co-Team hat
höchstens einen **Captain** und einen **Vertreter**; beide stehen im Kader des Co-Teams und sind verschiedene Personen.

| Was | Liga-Recht (Bereich Ligen oder Zuständigkeit, mit Zwei-Faktor) | Teamleitung, Co-Leitung des Hauptteams | Captain | Vertreter | Kader des Co-Teams |
| --- | --- | --- | --- | --- | --- |
| Co-Team einer Staffel zuteilen oder herausnehmen | ja | nein | nein | nein | nein |
| Neue Spiel-ID freigeben, Stichtag für neue Spieler, Kaderübersicht mit IDs (#2108) | ja | nein | nein | nein | nein |
| Spiel-IDs beider Seiten für die Lobby sehen (#2108) | ja | ja | ja | ja | ja |
| Kader, Captain, Vertreter, Status, Löschen, solange das Co-Team in einer nicht beendeten Staffel spielt (#2203) | ja, „Kader prüfen“ | ja | nein | nein | nein |
| Dasselbe bei allen anderen Co-Teams | Team-Admin-Rollen wie bisher | ja | nein | nein | nein |
| Die eigene Rolle abgeben („Rolle abgeben“, #2110) | – | – | ja | ja | nein |
| Termin vorschlagen, annehmen; einchecken (Anwesende wählen) und das Spiel starten (#1652) | ja, „Spiele betreuen“ – im Notfall für eine Seite mit Grund, nicht im eigenen Spiel (Befangenheit) | nur ohne Captain und Vertreter | ja | ja | nein |
| Im Veto ziehen (Map sperren oder wählen, #1618) | nein – nach Ablauf der Zeit wählt das System | nur ohne Captain und Vertreter | ja | ja | nein |
| Ins Veto eingreifen: Pause, Fortsetzen, Schritt zurück, Neustart – mit Grund (#1618) | ja, „Spiele betreuen“, nicht im eigenen Spiel (Befangenheit) | nein | nein | nein | nein |
| Ergebnis melden, bestätigen, Einspruch | ja | nur ohne Captain und Vertreter | ja | ja | nein |
| Matchchat schreiben, Spiel-Hinweise (Aufruf, Erinnerung, Ergebnis) | ja | ja | ja | ja | ja |

- **Rückfall:** Hat ein Co-Team weder Captain noch Vertreter, handeln Leitung und Co-Leitung des Hauptteams – niemand
  sperrt sich aus. Sobald eine Rolle vergeben ist, gilt sie ohne neue Anmeldung. Ein gesperrtes Konto zählt nicht als
  Captain oder Vertreter und ist nicht aufstellbar (#2202).
- **Zu kleiner Kader (#2202):** Fällt ein Kader unter den Mindestkader einer laufenden Staffel, erfahren es Captain,
  Vertreter, Leitung und Co-Leitung des Hauptteams und die Turnierleitung; die ersten vier sehen die Aufgabe „Kader
  auffüllen“. Auffüllen dürfen wie immer die Hauptteam-Leitung und die Turnierleitung.
- **Kader:** Wer Captain oder Vertreter ist, verlässt Kader und Team erst, wenn die Rolle neu vergeben oder selbst
  abgegeben ist (Neuvergabe geht auch in derselben Änderung; beim Abgeben bekommen Leitung und Co-Leitung eine
  Nachricht). Wer das Hauptteam verlässt oder entfernt wird, verlässt auch jeden Kader seiner Co-Teams; Kader,
  Captain und Vertreter zählen nur, solange sie im Hauptteam sind. Übrige Mitglieder des Hauptteams bekommen zu
  Liga-Spielen ihres Teams keine Nachrichten.
- **Löschen:** Solange eine Staffel nicht beendet ist (auch vor dem Start, nicht nur während sie läuft), lässt sich
  ein Co-Team mit Anmeldung darin nicht löschen und sein Team nicht auflösen – egal mit welchem Status, auch
  ausgetreten oder disqualifiziert.
- **Zuteilen** (Admin → Turnier → Teilnehmer → „Co-Team zuteilen“, `POST /api/tournaments/{tid}/squad-registrations`,
  Bereich Ligen oder Zuständigkeit „Teams freigeben“): Co-Team gehört zum Hauptteam, ist aktiv und fürs Spiel der Staffel, Kader mindestens Mindestkader,
  alle im Hauptteam, Staffel nicht voll, zwei Co-Teams desselben Teams nie in derselben Staffel, ein Co-Team je Season
  nur in einer Staffel (auch wenn eine abgelehnte, ausgetretene oder nicht erschienene Anmeldung wieder aktiv
  gesetzt wird). Die Anmeldung heißt „Team · Co-Team“; die Teamleitung meldet sie nicht selbst ab.
- **Selbstanmeldung** (#2205, docs/LIGA.md, B.4): Anmelden und zurückziehen dürfen nur Captain und Vertreter des Co-Teams, nicht die Hauptteam-Leitung. Prüfen, annehmen,
  ablehnen, Warteliste und Zuteilen liegen beim Bereich Ligen und bei der Zuständigkeit „Teams freigeben“ (`applications`), beim eigenen Team bei einer zweiten Person
  (Befangenheit, oben). Der Kader sieht den Stand, nicht den Grund einer Ablehnung.
  Das Zuteilen oben bleibt als Sonderweg; nimmt es einen offenen Antrag des eigenen Teams an, gilt dieselbe Befangenheit. Eine Season kann zwei Co-Teams eines Hauptteams in derselben Staffel erlauben (`sibling_squads_in_staffel`, Vorgabe Nein).
  Das Los auf mehrere Staffeln einer Liga N (`…/seasons/{id}/draws`, #1623) liegt bei derselben Zuständigkeit; steht ein eigenes Team im Los, lost, tauscht und übernimmt eine zweite Person (Superadmin als Notausnahme mit Grund).
- **Protokoll:** `team.squad.roles` (vorher und nachher), `league.squad.assign`, `league.squad.remove`,
  `league.roster.approve` (Grund, ohne die ID), `league.season.roster_deadline`.
Spielberechtigung (#2204): Die Zuständigkeit „Kader prüfen“ (`roster`) hebt auch die Wartezeit auf (`POST …/roster/{uid}/waive-wait`, Pflichtgrund, `league.roster.wait_waive`) und entscheidet Transfers
(`GET`, `POST …/seasons/{id}/transfers…`, `league.transfer.*`). Beantragen darf, wer den Kader des Ziel-Co-Teams ändern darf. Den eigenen Stand und den des Kaders (`GET /api/teams/{tid}/squads/{sid}/eligibility`)
sehen Teamleitung, Co-Leitung, Captain, Vertreter und `roster`; vom Alter nur „erfüllt“ oder „Geburtsdatum fehlt“. Die Plattform je Season (#2270) liest jede Zuständigkeit der Liga (`GET …/seasons/{id}/platform`) und speichert `season` mit der Season (`PATCH`, `league.season.platform`). Eine Teilnehmerliste tragen Captain oder Vertreter der eigenen Seite bis 48 Stunden ab der Bestätigung nach, danach die Liga-Leitung mit `results` und Grund.
- **Regelwerk (#1646):** Pflegen und veröffentlichen, den Stand der Zustimmungen und den Hinweis „Daten geändert“ sehen darf der Bereich `leagues` oder die Zuständigkeit
  `rules` in dieser Liga, mit bestätigter Zwei-Faktor-Anmeldung. Die Rolle `tournament_admin` und die Freigabe `tournaments` geben dort nichts. Zustimmen dürfen die
  Verantwortlichen des Co-Teams: Captain und Vertreter, ohne beide die Leitung des Hauptteams. Die Turnierleitung stimmt nicht für ein Co-Team zu.
- **Spiel-ID je Season (#2108):** Die IDs der Spieler sehen nur die Person selbst (Profil), die Beteiligten des Spiels
  (Matchseite, wie Aufstellungen) und wer das Liga-Recht „Kader prüfen“ hat (`/api/admin/leagues/seasons/{id}/roster`).
  Code: `services/league_roster.py`.
- **Code:** Regel in `services/match_audience.py` (`responsible_ids`, `player_ids`, `responsible_registration`),
  Zuteilen in `services/squad_registration.py`, Rollen in `routes/team_routes.py`.

## Zwei-Faktor und Anmeldung (#348)

- **Pflicht** ist Zwei-Faktor für jeden Adminbereich außer Moderation – egal, ob der Bereich aus
  der Rolle, einer Freigabe, einem Vorstandsposten oder einer Dolibarr-Funktion kommt.
- **Freiwillig** kann ihn jedes Konto einrichten (Profil → Sicherheit). Wer ihn eingerichtet hat,
  wird beim Anmelden mit Passwort nach dem Code gefragt.
- **Passkey zählt als zweiter Faktor** (Entscheidung vom 22.09., #358): Ein Passkey-Login verlangt
  immer die Gerätesperre (Fingerabdruck, Gesicht oder Geräte-PIN) – Gerät plus Sperre sind zwei
  Faktoren, so wie bei Google, Apple und GitHub. Nach dem Passkey kommt deshalb kein Code mehr, und
  die Sitzung gilt als bestätigt, auch für Adminbereiche. Die Einrichtung des Codes bleibt für
  Adminbereiche Pflicht (Rückweg, wenn das Gerät weg ist).
- Wer einen Adminbereich betritt und noch keinen hat, landet unter Profil → Sicherheit mit der
  Erklärung, warum. Das gilt auch für die Turnierleitung auf den Turnierseiten (Turniere, Fast Lap,
  Stationen, Turnierbaum-TV, #1028); Helfer mit Einsatz kommen dort ohne Zwei-Faktor hinein. Menü und
  Knöpfe zeigen ohne bestätigte Zwei-Faktor-Anmeldung keine Verwaltungs-Einträge, sondern „2FA einrichten“.
  Die Verwaltungsliste der Turniere zeigt Helfern nur die Turniere ihres Einsatzes.
- Knöpfe in Turnier, Fast Lap und Stationen (#1353) richten sich nach dem, was der Server je Turnier schickt
  (`tournament_rights` in `services/tournament_permissions.py`): `can_manage_results` (irgendwo im Turnier – öffnet die
  Turnierleitung am Handy), `can_manage_all_results` und `can_plan_matches` (alle Spiele, nur mit Einsatz für das ganze
  Turnier), `can_manage_structure`, `can_check_in`, `can_manage_participants`, `can_assign_stations`,
  `can_use_staff_tools` – dieselben Rollen und Scopes wie die Wächter der Routen. Einsätze für einzelne Spiele, Phasen,
  Gruppen oder Stationen stehen in `staff_scopes`; das Web zeigt Ergebnis- und Termin-Knöpfe nur bei den Spielen, die
  sie abdecken (`lib/tournamentRights.js`). „Neues Turnier“, „Löschen“, Team, Einstellungen und der Reiter „Bearbeiten“
  nur mit der Turnierleitung über alle Turniere (`isTournamentLead`).
- Die Startseite der Verwaltung (`/admin/dashboard`, #1353) schickt jeden Block nur dem Bereich, dem er gehört:
  Turnier-Zahlen und Termine heute der Turnierleitung, Mitgliederzahlen und Anträge der Vereinsverwaltung, Meldungen der
  Moderation, Sponsoring der Redaktion, Abrechnung und Belege den Finanzen, Betrieb, Push, App-Logs, Discord und das
  ganze Protokoll System. Die Liste „Letzte Adminaktionen“ (nur was wann) bekommen Turnierleitung, Redaktion und
  Vereinsverwaltung, der Kassier nicht; das Wachstum (`/admin/growth-stats`) und die Statistik (`/admin/statistik`, #3090) nur Vereinsverwaltung und System; das Mediadaten-Blatt (`/admin/mediadaten`, #1956) und das Vereinsjahr (`/admin/vereinsjahr` samt Beamer, #1959) Vereinsverwaltung und Redaktion. Das Vorstands-Dashboard (`/admin/vorstand-dashboard`, #1694) und die Einnahmen und Ausgaben im PDF des Vereinsjahrs (der eine Jahresbericht) nur Vereinsverwaltung: von selbst der Vorstand, dazu `club_admin`, `superadmin` und wer den Bereich einzeln bekommen hat; Beamer und öffentliche Seite zeigen nie Geldbeträge. Ein Wächter-Test (`frontend/src/lib/adminRights.test.js`) meldet `isAdmin` in
  `pages/admin`; die Bereichslisten von Web und Server vergleicht `frontend/src/lib/permissions.parity.test.js`.
- **Angemeldet bleiben** (Haken im Login, Standard an): 90 Tage, die mit jeder Nutzung neu
  beginnen. Ohne Haken endet die Sitzung mit dem Browser.

## Wer bekommt interne Meldungen (App 0.7.0-beta)

Wird ein internes Event oder eine interne News veröffentlicht, meldet der Server
das einmal – als Push in der App und in der Glocke der Website – und nur an die,
die den Inhalt sehen dürfen:

| Sichtbarkeit | Empfänger |
| --- | --- |
| Nur Mitglieder | aktive Mitglieder und Ehrenmitglieder |
| Nur intern (Vorstand) | wer die Vereinsverwaltung hat – über Rolle, Freigabe, Vorstandsposten oder Dolibarr-Funktion |
| Öffentlich / Community | niemand über diesen Weg (dafür gibt es Newsletter und Discord) |

Wer die Meldung nicht will, schaltet das Thema „Vereinsintern“ unter Profil →
Benachrichtigungen ab. Es hängt nicht am Newsletter.

## Was nicht mehr gilt

- Eine Turnierleitung darf keine News, Galerie, Sponsoren oder Partner mehr bearbeiten.
- Die Rolle `team_leader` gibt es nicht mehr; Teamleitung läuft pro Team (Teamseite). Bestehende
  Konten wurden beim Start auf `player` gesetzt, mit Audit-Eintrag.
- Mitgliederdaten, Dokumente und Einstellungen sind ohne bestätigte Zwei-Faktor-Anmeldung nicht
  erreichbar – auch nicht für Club-Admins.
- Auch wo der Server noch nach der Rolle fragt (#1469), reicht die Admin-Rolle allein nicht mehr: fremde Teams
  verwalten, private Teams sehen, News-Entwürfe (Liste, Beitrag, Suche), Erfolge und Saison-Fundstücke privater
  Profile, die Verein-Kategorie fremder Profile, Admin-Medien
  und das Upload-Protokoll sowie die Live-Aktualisierungen für die Verwaltung gehen nur mit bestätigter
  Zwei-Faktor-Anmeldung. Ohne gilt, was jede angemeldete Person sieht. Moderation bleibt ohne Zwei-Faktor.
- Geheime und interne Erfolgs-Gruppen (#2736) zeigt nur die Verwaltung unter Verwaltung → Erfolge. Im Profil (eigenem
  wie fremdem), auf der Erfolge-Seite, in der Spielerliste und in der App sehen auch Club-Admin und Superadmin
  Geheimes erst, wenn sie es selbst gefunden haben – wie jedes Mitglied.
- Inhalte „Nur intern“ und „Nur Mitglieder“ öffnet ein Adminbereich (Rolle, Freigabe, Vorstandsposten, Dolibarr)
  nur mit bestätigter Zwei-Faktor-Anmeldung; als Mitglied sieht man Mitglieder-Inhalte weiter ohne. Dasselbe gilt
  für Profilfelder mit der Stufe „Nur Admins“ (Moderation ausgenommen). Meldungen an Empfänger hängen nicht davon ab.
- Öffentliche Seiten, die Verwaltenden mehr zeigen (#1479), tun das ebenfalls nur mit bestätigter
  Zwei-Faktor-Anmeldung: die Kosten-Konfiguration an Events und Turnieren (Finanzen; die Preisangabe sehen alle),
  leere Alben in Galerie und Event-Seite und die Vorschau des Jahresrückblicks (Redaktion), Banner für „Admins“
  (Moderation ausgenommen) und der Helfer-Aufruf (Vorstand). Code: `can_use_area` in `services/permissions.py`, im Web
  `canUseArea`.

## Was andere von einem Konto sehen (#2126)

- **Keine Rollen nach außen:** Das öffentliche Profil, `/api/users/public-list`, `/api/membership/public`, Freundesliste,
  Direktnachrichten, Team-, Turnier- und Matchchat liefern weder `role` noch `internal_role`. Die Rolle steht nur im eigenen
  Konto und unter Alle Benutzer.
- **Aufgabe im Verein** (`internal_role`, früher „Interne Rolle“): sehen das Mitglied selbst und die Verwaltung; die
  CSV-Spalte heißt gleich.
- **Felder und Stufen:** Die Stufen unter Einstellungen → Datenschutz → Sichtbarkeit gelten für Kontakt, Website, Gaming-Abos und die
  bevorzugte Rolle. TikTok und die bevorzugte Rolle sind ohne gewählte Stufe privat, weil beide früher nirgends erschienen.
  Die E-Mail ist nie öffentlich und hat darum keinen Schalter.
- **Profiltexte:** Anzeigename höchstens 50, Bio 1000, bevorzugte Rolle 40 Zeichen, ohne Leerzeichen am Rand. Geprüft wird nur,
  was sich ändert; ältere längere Werte bleiben, bis jemand sie ändert. Die bevorzugte Rolle läuft durch den Wortfilter.
- **Teams im Profil:** nur öffentliche Teams, nur Name, Kürzel, Logo und Beschreibung.
- **„Erfolge öffentlich“ aus** gilt auch für Spielerliste, Jahreswertung (Zahl und Punkte stehen auf 0) und Kronen.
- **Direktnachrichten:** Die Moderation erreicht jede Person, auch bei „Nur Moderation und Admins“ oder „Niemand außer der
  Moderation“.

## Benutzermenü und Konto-Seiten (#516)

Das Benutzermenü im Kopf (am Handy im Hauptmenü) führt seit #2059 direkt in die Gruppen der **Einstellungen** (bis #2753 „Mein Bereich“)
([Handbuch](handbuch/mein-bereich.md)); jedes Ziel genau einmal:

| Eintrag | Ziel | Wer |
| --- | --- | --- |
| eigener Name („So sehen andere mich“) | `/u/<name>` – das öffentliche Profil | jedes Konto |
| Dashboard | `/dashboard` | jedes Konto |
| Einstellungen | `/einstellungen` – am Handy die Liste der Gruppen, am PC gleich Profil („Zu tun“ steht im Start) | jedes Konto |
| Profil | `/einstellungen/profil` | jedes Konto |
| Mitgliedschaft | `/einstellungen/mitgliedschaft` (ohne Mitgliedschaft der Weg zum Antrag) | jedes Konto |
| Rechnungen & Unterlagen | `/einstellungen/rechnungen` (Reiter Rechnungen, Unterlagen, Gewinne, Strafen) | jedes Konto |
| Verein | `/einstellungen/verein` (Versammlungen, Helfen, Dokumente, News, Vorteile) | Mitglieder und Verwaltung |
| Benachrichtigungen | `/einstellungen/benachrichtigungen` (die Liste selbst steht hinter der Glocke) | jedes Konto |
| Konto & Sicherheit | `/einstellungen/konto` | jedes Konto |
| Datenschutz | `/einstellungen/datenschutz` | jedes Konto |
| Admin bzw. Mein Dienst | `/admin` | wer einen Verwaltungsbereich oder einen Dienst hat |
| Abmelden | – | jedes Konto |

Gäste sehen statt des Menüs „Anmelden“ und „Mitglied werden“. Die alten Adressen (`/profile?tab=…`, `/members/*`,
`/account/*`, `/my/*`, `/privacy-account`) leiten in ihre Gruppe weiter.

## Wer sieht was im Adminbereich

Das Menü zeigt nur Gruppen und Einträge, für die ein Bereich vorhanden ist. Menüname = Seitentitel,
jede Adresse genau einmal (#512). Rollenbild des Betreibers: Vorstand pflegt Verein, Mitglieder und
Finanzen; die Turnierleitung Turniere, Stationen, Strafen und Gewinne; der Admin die Technik.

| Gruppe | Einträge | Wer |
| --- | --- | --- |
| Übersicht | Dashboard (Turnierleitung, Ligen, Redaktion, Vereinsverwaltung, Finanzen, System) · Mein Dienst (Helfer mit Einsatz, Captains externer Serien, Zuständige einer Liga, Moderation ohne Verwaltungsbereich) | Dashboard mit einem dieser Bereiche und Zwei-Faktor (Server: `require_dashboard`, #992, #1353); „Mein Dienst“ (#1352) für Helfer und reine Moderation – im Benutzermenü statt „Admin“, `/admin` führt Helfer nach `/admin/dienst`, Moderation nach `/admin/moderation`, Konten ohne Dienst auf „Kein Zugriff“ mit dem Satz „Die Verwaltung ist für Vereinsdienste …“ |
| Verein | Vereinsdaten (Vereinsverwaltung: Stammdaten und Kontakt über `/api/settings/club-data`, Rechtstexte nur lesen; System: alles, #2125) · Über uns, Sponsoren, Partner, Referenzen, Serien (Redaktion) · Vorstand, Kontakt-Inbox (Vereinsverwaltung) | je Eintrag |
| Mitglieder | Mitglieder (mit dem Reiter Öffentliche Profile), Bewerbungen, Mitgliedervorteile, Dokumente, Alle Benutzer (Vereinsverwaltung) · Dolibarr (Vereinsverwaltung und System) | Vereinsverwaltung |
| Finanzen | Finanzübersicht · Shop (Reiter Einstellungen: Stufe, Notschalter, Preise, Printful-Zugang, #1706; Reiter Produkte: Aufbau, Prüfung, Abgleich mit Printful, #1707/#1709; Reiter Designs: Druckdateien, #1708) | Finanzen |
| eSports | Liga (Bereich Ligen, Zuständige einer Liga) · Turniere (Turnierleitung, Helfer; Bereich Ligen und Zuständige mit nur ihren Staffeln, #2463) · Fast Lap, Stationen (Turnierleitung, Helfer) · Turnier-Leitfaden, Jahreswertung, Spiele, Gewinne, Strafen (Turnierleitung) · Game-Server (System) | Turnierleitung |
| Content | Events (Turnierleitung) · News, Was ist neu, Galerie, Medien, Navigation, Erfolge, Sticker (Redaktion) · Downloads & QR (Turnierleitung, Redaktion, Vereinsverwaltung, System) | Redaktion |
| Verbindungen | Alle Verbindungen (Übersicht mit Zustand: aktiv, aus, fehlt, nicht lesbar, Fehler) · je Dienst eine Seite (Google, Resend, SMTP, Discord, Twitch, Steam, …) | System |
| E-Mail | Newsletter, Mail-Warteschlange, E-Mail-Vorlagen (Versandlogs: Betrieb & Logs → Ereignisse, Quelle E-Mail) | System |
| Auftritt | Branding, Socials, SEO & Analytics | System |
| System | Betrieb & Logs (mit Ereignissen, Adminaktionen/Audit, App-Logs und Versandlogs als Reiter bzw. Quellen), Status, Push-Tests, App-Versionen, Zugang, Einrichtung & FAQ (System) · Moderation (Moderation) | System |

Seit #546 gibt es keine Seite „Einstellungen“ mehr: jeder frühere Reiter ist ein Menüeintrag
(`/admin/settings/<seite>`), alte Links mit `?tab=` leiten dorthin um. Die Reiter der Dolibarr-Seite
sind nur über die Suche im Menü erreichbar (Wegweiser), damit das Menü nicht länger wird. Eine Seite ohne
Bereich führt auf `/403` mit dem fehlenden Bereich und dem Hinweis, wer ihn vergibt. Die Antwort
des Servers sagt dasselbe („Dafür fehlt der Bereich „Redaktion“ …“).
