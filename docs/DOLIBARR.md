# Dolibarr-Anbindung

Dolibarr mit dem Modul **Vereine** führt Mitgliedschaft, Beiträge und
Vereinsfunktionen. Die Website übernimmt den Stand – für Konten, deren
Zuordnung zu einem Mitglied **bestätigt** ist. Dieses Dokument ist die
Anleitung für den Betrieb: einrichten, umstellen, Fehler lesen, zurückdrehen.

Stand: Dolibarr I (#316 Teil 1, #295, #297, #330 Teil 1). Rechnungen, Vereinsakte, Versammlungen
und Teilnahmen kamen später dazu und haben eigene Abschnitte weiter unten.

## Grundsätze

- **Dolibarr führt, die Website bildet ab.** Status, Mitgliedsart, Nummer,
  Beginn, Beitragsstand und Funktionen kommen aus Dolibarr. Login, Profil und
  Gaming-Daten bleiben bei der Website.
- **Eine Zuordnung gilt erst, wenn sie bestätigt ist.** E-Mail und
  Mitgliedsnummer finden Kandidaten, beweisen aber nichts: Familien teilen sich
  Adressen, und eine Nummer kann jeder abschreiben.
- **Ein Mitglied, ein Konto.** Zwei Konten können nie dasselbe Mitglied
  beanspruchen. Mitglied und Geschäftspartner (für Rechnungen) sind getrennte
  Angaben; der Geschäftspartner kommt erst mit der Abrechnung dazu.
- **Der Abgleich schreibt niemanden an.** Keine Mails, keine Discord-Meldungen,
  keine Erfolge – auch nicht bei der Umstellung.
- **Ein Ausfall kündigt niemanden.** Fehlt eine Antwort, bleibt alles stehen.
  Beitragsrückstand ist kein Austritt; ein eingetragener Austritt wirkt erst
  mit dem Tag, den Dolibarr nennt.

## Wer sieht was

| Wer | Was |
| --- | --- |
| **System** (Club-Admin, Superadmin) | Adresse, API-Schlüssel (nur „gespeichert“, nie der Wert), Modus, Webhook |
| **Vereinsverwaltung** | Stand des Abgleichs, Zuordnungen Konto ↔ Mitglied, Vorschau der Umstellung |
| **Superadmin** | Freigabe „Vorstand → Bereiche“, weil sie Rechte vergibt |
| Redaktion, Turnierleitung, Moderation | nichts davon |
| Das Mitglied selbst | eigener Beitragsstand und eigene Funktionen unter „Meine Mitgliedschaft“ |

## Datenfluss: was die Website liest und was sie schreibt (#1542)

Die Anbindung ist **nicht nur lesend**. Der Abgleich holt den Stand aus Dolibarr; daneben schreibt die
Website an genau den Stellen, die unten stehen, und nur auf einen Auftrag hin: eine Person schickt etwas ab,
die Verwaltung klickt, oder ein Job trägt einen schon erteilten Auftrag nach. Einen stillen Rückweg, der Daten
aus der Website über Dolibarr schreibt, gibt es nicht.

**Lesen (Dolibarr → Website):** Status, Mitgliedsart, Nummer, Beginn, Austritt, Beitragsstand und Funktionen,
Vereinsdaten und Vorstand, Ehrungen, Sponsoren, Dokumente und Statuten, Belege, Versammlungen und
Abstimmungen. Der Abgleich läuft alle 10 Minuten für das Geänderte und einmal am Tag für alles; ein
signierter Webhook stößt ihn sofort an, offene Einträge arbeitet ein Job alle 30 Sekunden ab. Vereinsdaten
und Sponsoren holt ein eigener Job stündlich, die Preise der Sponsoring-Leistungen `SPO-…` der
Sponsoring-Bericht beim Öffnen (höchstens stündlich, #2723).

**Schreiben (Website → Dolibarr):** Jeder schreibende Aufruf geht mit dem Schreib-Schlüssel (sonst dem
Lese-Schlüssel des Website-Benutzers) und **ohne automatische Wiederholung im Aufruf selbst**. Wo
nachgetragen wird, macht das ein Job, der vorher prüft, ob es den Eintrag schon gibt (feste Kennung je
Auftrag). Nichts davon läuft im Modus „Aus“ oder „Vorschau“.

| Was | Aufruf | Auslöser | Führend | Wenn Dolibarr nicht antwortet | Nachtrag |
| --- | --- | --- | --- | --- | --- |
| Beitrittsantrag (Schalter „Anträge nach Dolibarr senden“) | `POST /vereine/applications`, Rücknahme `…/{id}/withdraw` | Person schickt „Mitglied werden“ ab bzw. zieht zurück | Dolibarr entscheidet; die Website zeigt den Stand | Antrag bleibt „wird übermittelt“, nie „abgelehnt“; ein fachliches Nein (400) wird „fehlgeschlagen“ | mit dem Abgleich alle 10 Minuten, gleiche Kennung `web-<Antrag>` |
| Einwilligungen | `POST /vereine/members/{id}/consents` | Person stimmt unter „Meine Mitgliedschaft“ zu oder widerruft | Dolibarr; die Website hebt einen Nachweis auf (`consent_decisions`) | Meldung „noch nicht bestätigt“, der Nachweis bleibt offen; ein späterer Widerruf in Dolibarr gewinnt | nein: die Person schickt erneut, dieselbe Entscheidung ist derselbe Auftrag |
| Vereinsakte verbinden | `POST /vereine/identities/claim` | Person löst einen Einladungscode ein | Dolibarr (Bindung je Person) | Fehlermeldung, nichts gebunden | nein |
| Eigene Kontaktdaten | `POST /vereine/me/profile/changes` | Person reicht eine Änderung ein | Dolibarr; Änderungen sind Anträge, außer das Modul übernimmt ein Feld sofort | Fehlermeldung; hat sich der Stand inzwischen geändert (409), überschreibt die Website nichts | nein |
| Austritt | `POST /vereine/me/exit` | Person erklärt den Austritt | Dolibarr (letzter Tag nach der Kündigungsregel) | Fehlermeldung, kein Austritt vermerkt | nein |
| Website-Profil (Gamertag, Kurztext, Spiele, Plattformen) | `PUT /vereine/me/website-profile` | Person speichert unter „Meine Mitgliedschaft“ | Dolibarr; das Verzeichnis übernimmt es beim nächsten Abgleich | Fehlermeldung, nichts geändert | nein |
| Konten in der Akte (Discord, Twitch, Steam) | `PUT`/`DELETE /vereine/me/accounts/{netzwerk}` | Schalter je Konto; Trennen auf der Website nimmt es mit heraus | Website (nur geprüfte Verknüpfungen) | Fehlermeldung, Schalter bleibt, wie er war | nein |
| Zu- und Absage, Anträge, Stimmen | `PUT …/meetings/{id}/response`, `POST …/motions`, `POST …/ballots/{id}/votes` | Person, Stimme nach Rückfrage | Dolibarr (Stimmrecht, Ergebnis) | Die Website behauptet nie, es sei abgestimmt, wenn sie es nicht weiß | nein; eine Stimme hat eine feste Kennung, ein zweites Senden ist dieselbe Stimme |
| Einlass bei der Generalversammlung | `PUT`/`DELETE /vereine/meetings/{id}/attendance/{mitglied}` | Vorstand scannt die Karte bzw. nimmt zurück | Dolibarr (prüft die Vorstandsfunktion) | Fehlermeldung am Eingang | nein |
| Helferdienste | `PUT`/`DELETE /vereine/me/events/{id}/shifts/{dienst}` | Person fragt einen Dienst an bzw. zieht zurück | Dolibarr; erst ein bestätigter Dienst zählt | Fehlermeldung | nein |
| Teilnahmen (Schalter „Teilnahmen melden“) | `POST`/`DELETE /vereine/members/{id}/participations` | Check-in, Turnierabschluss, geleisteter Dienst im Dienstplan (Art `shift` mit Stunden), Widerruf | Website für die Teilnahme | wird beim nächsten Lauf gemeldet | Job alle 10 Minuten über die letzten 30 Tage, Kennung `ev.…`/`tn.…` |
| Wunschnummer | `PUT /members/{id}` (ergänzendes Attribut) | Mitglied wählt eine Nummer; Austritt und Kontolöschung leeren sie | Website (das Mitglied hat sie gewählt) | Nummer bleibt auf der Website gesichert | Job `jersey_numbers` alle 10 Minuten |
| Geschäftspartner | `POST /thirdparties` | Rechnungsauftrag ohne passenden Partner; Finanzverwaltung legt bewusst einen neuen an | Dolibarr | Auftrag wartet; bei gleicher E-Mail entscheidet die Finanzverwaltung | mit dem Rechnungs-Job |
| Rechnungen und Gutschriften (Schalter „Schreiben erlaubt“) | `POST /invoices`, `…/validate`, `PUT /documents/builddoc` | Anmeldung mit Preis bei Event oder Turnier; Gutschrift nur als Entwurf | Dolibarr für den Beleg, Website für die Buchung | Auftrag bleibt offen; fehlt nur das PDF, bleibt der Beleg gültig | Rechnungs-Job alle 2 Minuten, Abgleich alle 10 Minuten, prüft vorher `ref_ext` |

Was die Website nie schreibt: Mitgliedsstatus, Mitgliedsart, Mitgliedsnummer, Beitragsstand, Funktionen,
Zahlungen. Gelöscht wird in Dolibarr nur, was die Website selbst eingetragen hat und ausdrücklich zurücknimmt
(Teilnahme, Einlass, Helferdienst, Konto in der Akte, Wunschnummer). Die Einzelheiten stehen in den
Abschnitten weiter unten; was davon Personendaten betrifft, fasst [DATA_PROTECTION.md](../DATA_PROTECTION.md) zusammen.

## Einrichten (einmalig)

**In Dolibarr**

1. Module *API REST* und *Vereine* sind aktiv.
2. *Start → Benutzer & Gruppen → Neuer Benutzer*: Login `website`, kein
   Administrator.
3. Reiter *Berechtigungen*, Modul *Vereine*: **Vereinsübersicht und Vereinsdaten
   lesen** und **Mitglieder-Zusammenfassung für die Website über die API lesen**
   anhaken. Sonst nichts – der Benutzer kann weder Mitglieder noch Rechnungen
   direkt lesen.
4. *Ändern* auf der Benutzerkarte: **API-Schlüssel** erzeugen.

**Auf der Website** (Admin → Mitglieder → Dolibarr, Reiter *Verbindung*)

5. Adresse von Dolibarr (nur `https://`), API-Schlüssel, eine Kennung der
   Installation (z. B. `verein`) eintragen, *Speichern*, dann *Verbindung
   testen*. Der Schlüssel wird verschlüsselt gespeichert und nie wieder gezeigt.
   Leeres Feld beim Speichern heißt „behalten“ – außer bei einer **neuen
   Adresse**: Dann muss der API-Schlüssel neu mit, und ein eigener
   Schreib-Schlüssel wird entfernt (beide gelten nur für die bisherige Adresse).
   In der Produktion sind Adressen der Plattform selbst (localhost, 127.x),
   Link-local-Adressen und Heimnetz-IPs als Zahl nicht erlaubt; ein Name mit
   Host-Eintrag ins Heimnetz geht weiter. Weg muss er mit **Schlüssel
   entfernen** (mit Rückfrage): Danach ist die Anbindung aus (Modus *Aus*). Den
   optionalen Schreib-Schlüssel entfernt der gleichnamige Knopf unter
   *Schreibzugriff für Rechnungen*; dann schreibt die Website mit dem Lese-Schlüssel,
   gibt es keinen, geht der Schreibzugriff aus. Beides steht im Protokoll.
6. Modus **Vorschau** wählen. Jetzt wird gelesen, aber nichts übernommen.

## Umstellen

7. Reiter *Umstellung* → **Vorschau erstellen**. Die Liste zeigt je Konto:
   - *Treffer über die bestätigte E-Mail* → mit **Bestätigen** zuordnen;
   - *Treffer über die E-Mail – am Konto nicht bestätigt* → die Adresse stimmt,
     aber das Konto hat sie nie bestätigt (ältere Konten). Kurz prüfen, ob es
     wirklich diese Person ist, dann **Bestätigen**;
   - *kein Treffer* → rechts in der Zeile das **Mitglied aus der Liste wählen**
     und **Zuordnen** (z. B. wenn das Konto eine andere E-Mail-Adresse hat als
     das Mitglied in Dolibarr);
   - *mehrere Mitglieder teilen sich die E-Mail* → in Dolibarr nachsehen, wer
     gemeint ist, dann von Hand zuordnen;
   - *lokal Mitglied, in Dolibarr nicht gefunden* → in Dolibarr anlegen oder
     die E-Mail-Adresse dort angleichen;
   - *Status ändert sich* → z. B. hier noch „aktiv“, in Dolibarr gekündigt.
     Nach der Zuordnung gilt Dolibarr.
8. **Mitgliedsarten zuordnen.** Eine Art ohne Zuordnung bleibt Mitglied, aber
   ohne Mitgliedsart – nie still „ordentlich“.
9. Reiter *Funktionen* (Superadmin): anhaken, welche Funktion die
   Vereinsverwaltung öffnet (üblich: Obmann/Obfrau, Kassier:in, Schriftführung
   samt Stellvertretungen; **nicht** Rechnungsprüfung). *Wer bekäme was?*
   ansehen, dann *Freigeben*.
10. Reiter *Verbindung* → Modus **Live**. Das geht erst nach einem gelungenen
    Abgleich in der Vorschau.

Mitglieder, die noch nicht zugeordnet sind, bleiben, wie sie sind, und werden
weiter hier gepflegt. Niemand verliert durch das Umschalten seinen Zugang.

### Was braucht es, damit ein Konto von selbst erkannt wird?

1. Im Dolibarr-Mitglied steht **dieselbe E-Mail-Adresse** wie im Website-Konto
   (Groß- und Kleinschreibung egal).
2. Diese Adresse hat in Dolibarr **genau ein** Mitglied. Teilen sich zwei die
   Adresse (Familie), wird nie geraten – von Hand zuordnen.
3. Für die Zuordnung **ohne** Zutun der Vereinsverwaltung zusätzlich: Das Konto
   hat seine E-Mail bestätigt, und der Schalter *Konten über die bestätigte
   E-Mail von selbst zuordnen* ist an.

Alles andere geht von Hand: In der Vorschau steht bei jedem Konto ohne Treffer
die Auswahl aller Mitglieder ohne Konto.

**Mitgliedsnummern** kommen nach der Zuordnung aus Dolibarr (dort die *Ref.Nr.*)
und lassen sich hier nicht mehr ändern. Soll die Nummer ein Format wie
`TLS-2026-0007` haben, stellt man das in Dolibarr ein (*Einstellungen → Module →
Mitglieder → Nummerierung*) – die Website übernimmt, was dort steht.

**Beendete Mitgliedschaften** stehen in der Vorschau in einem eigenen Kasten.
Ein zugeordnetes Konto, dessen Mitgliedschaft in Dolibarr beendet ist, wird im
Live-Betrieb „ehemalig“ und verliert den Mitgliederzugang.

## Eigene Rechnungen (Dolibarr II)

Jedes Konto sieht unter **Profil → Rechnungen** (auch im Konto-Menü und unter
`/account/invoices`; in der App im Profil und unter Mehr → Konto) seine Belege aus
Dolibarr – der Mitgliederbereich bleibt Verein und verweist nur dorthin: offene und überfällige
oben, bezahlte, Gutschriften und aufgegebene im Archiv. „Ansehen“ öffnet das PDF
im Betrachter der Website, „Bezahlen“ führt auf Dolibarrs Zahlungsseite (Stripe,
PayPal oder was dort eingerichtet ist) – ohne zweite Anbieter-Einrichtung auf der
Website. Jeder Beleg trägt seine Quelle – Mitgliedsbeitrag, Event oder Turnier
mit Datum, Personen oder Team –, und sobald es mehr als eine Quelle gibt, lässt
sich danach filtern (Abrechnung I, #320).

- **Wer sieht was:** nur das eigene Konto. Mitglieder sehen alle Belege ihres
  Mitglieds (bestätigte Zuordnung; Ehemalige behalten ihre alten Belege).
  **Nicht-Mitglieder** sehen genau die Belege ihrer eigenen Vorgänge – Startgeld,
  Event-Teilnahme –, einzeln nachgelesen; nie „alle Rechnungen des
  Geschäftspartners“, denn den kann eine Familie teilen. Für diese Belege gibt
  es keinen Online-Zahlungsweg (den kennt nur das Vereinsmodul): bezahlt wird
  per Überweisung, die Bankdaten stehen auf der Rechnung. Kein Admin sieht hier
  fremde Rechnungen; dafür gibt es Dolibarr.
- **Bezahlen** prüft der Server im Moment des Klicks neu: eigener Beleg, noch
  offen, Ziel auf der eigenen Dolibarr-Installation. Keine Gutschrift, nichts
  Bezahltes, kein fremdes Ziel. Ob eine Zahlung angekommen ist, sagt Dolibarr –
  die Website liest es beim nächsten Abgleich.
- **PDFs** werden durchgereicht und nie gespeichert; die Bytes bleiben, wie
  Dolibarr sie liefert, der SHA-256 steht im Betrachter.
- **Ausfall:** Antwortet Dolibarr nicht, zeigt die Seite den letzten bekannten
  Stand mit Datum und ohne Bezahlen-Knopf – nie „keine Rechnungen“.
- Voraussetzung im Modul: `GET /vereine/members/{id}/invoices` und `…/pdf`
  (Vereine ab 0.3). Der Website-Benutzer braucht dafür keine Rechnungsrechte.

### Shop als Rechnungsquelle (#1717, #1701)

Jede Shop-Bestellung wird genau eine Rechnung in Dolibarr, mit der Quelle **Vereinsshop** (Filter „shop“ in der
Finanzübersicht und unter Profil → Rechnungen). Der Rechnungs-Job legt den Beleg an; die externe Referenz verhindert
einen zweiten Beleg. Auf der Rechnung stehen Artikel, Versand und Zusatzkosten brutto, darunter „Shop-Bestellung
LSW-… am TT.MM.JJJJ“ und der Pflichttext der Steuerregeln – **nie** Gamertag oder Vereinsnummer. Geschäftspartner
wie bei Events: Mitglieder ihren eigenen, neue Käufer nach der an der Kasse bestätigten Rechnungsanschrift. Neue
Rechte braucht der Website-Benutzer dafür nicht; der Abgleich der Produkte `SHOP-…` (#3035) braucht die Rechte aus
[Abrechnung](ABRECHNUNG.md). Einzelheiten in [Abrechnung](ABRECHNUNG.md), Abschnitte „Shop-Bestellungen“ und
„Steuerliche Klärung des Shops“, und in [`docs/SHOP.md`](SHOP.md).

| Meldung | Bedeutung | Was tun |
| --- | --- | --- |
| Shop-Rechnung bleibt Entwurf | eine Zeile ohne Steuerprofil, kein „Zahlungsziel Shop“ oder „Steuersätze geprüft“ fehlt | Steuerregeln und Produktprofil setzen, Rechnungsangaben ergänzen; den Entwurf in Dolibarr prüfen und freigeben |
| `billing_error` an der Bestellung | die Zeilen ergeben nicht den Betrag der Bestellung | kein Beleg entsteht; von Hand abrechnen und den Fall melden |
| „Zuordnung prüfen“ | gleiche E-Mail bei einem anderen Geschäftspartner | in der Finanzübersicht den richtigen Partner wählen |
| Prüffall „Storniert, Beleg existiert“ | Storno nach dem Beleg | Gutschrift-Entwurf prüfen und in Dolibarr freigeben |
| Bestellung bleibt „wartet auf Zahlung“ | in Dolibarr noch nicht voll bezahlt | Zahlung in Dolibarr buchen; der nächste Lauf trägt „bezahlt“ nach |

## Mitgliedsbeitrag auf „Mitglied werden“ (#1251)

„Mitglied werden“ nennt die Beiträge offen – ohne Anmeldung: alle Mitgliedsarten **für Personen** aus
*Mitglieder → Mitgliedsarten* mit Betrag, Zeitraum, Aufnahmegebühr und dem Hinweis „anteilig“. Gepflegt wird
nur in Dolibarr; die Website liest die Liste höchstens einmal je Stunde (dazu der stündliche Abgleich) und zeigt
dieselben Zahlen in der Auswahl des Antrags – auch, wenn die Anträge nicht nach Dolibarr gehen. Antwortet
Dolibarr nicht, bleibt der letzte Stand mit Datum stehen; gibt es keinen Stand oder ist die Anbindung aus, steht
dort „Die Beiträge nennen wir dir im Antrag“. Den Satz, wofür das Geld verwendet wird, und die vier
Vorteils-Kacheln pflegt der Vorstand unter *Verwaltung → Bewerbungen → Seite „Mitglied werden“*.

Ein **einmaliger Zusatz im Eintrittsjahr** (#2957, Vereine #292) – etwa „Vereins-T-Shirt (einmalig)“ 25,00 € – wird
in Dolibarr an der Mitgliedsart gepflegt (*Einmaliger Zusatz: Bezeichnung / Betrag / anteilig wie der Beitrag*). Das
Modul setzt ihn als eigene Zeile auf die erste Beitragsrechnung und in den Antrag, nie in den Beitrag. Die Website
nennt ihn neben dem Beitrag („einmalig 25,00 € Vereins-T-Shirt (einmalig) im Eintrittsjahr“); ein Modul ohne den
Zusatz schickt ihn nicht, dann bleibt die Anzeige wie bisher. Den SEPA-Block im Antrag schaltet *Einrichtung →
Mitgliedsantrag* im Modul ein (Standard aus).

## Mitgliedskarte (App 0.7.0-beta)

Aktive Mitglieder sehen unter **Meine Mitgliedschaft** (Web) und in der LionsAPP
unter **Mehr → Mitgliederbereich → Mitgliedskarte** eine digitale Karte mit
QR-Code. Ein Partner (Shop, Lokal, Einlass) scannt den Code mit der Handykamera
und landet auf `lionsquad.at/karte/pruefen/…` – ohne Anmeldung.

- **Was der Partner sieht:** gültig oder nicht, Vorname mit Anfangsbuchstaben des
  Nachnamens, Mitgliedsart, gültig bis. Keine Nummer, keine E-Mail, kein
  Beitragsstand. Warum eine Karte nicht gilt, sagt die Seite nicht.
- **Warum ein Foto nichts nützt:** Der Code gilt fünf Minuten und erneuert sich
  von selbst. Ein Screenshot von gestern zeigt „nicht gültig“.
- **Wann die Karte gilt:** solange die Mitgliedschaft aktiv ist (aktiv oder
  Ehrenmitglied). Ein offener Beitrag beendet sie nicht; ein in Dolibarr
  eingetragener Austritt beendet sie mit dem letzten Tag. „Gültig bis“ zeigt
  das Austrittsdatum, sonst „bezahlt bis“, sonst „solange die Mitgliedschaft
  besteht“.
- **Als Bild und ohne Netz (#1256):** „Als Bild speichern“ legt die Karte – Logo, Name, Nummer, Art, gültig
  bis – ins Fotoalbum (am Handy über das Teilen-Menü, am PC als Download). Den Prüfcode hat das Bild bewusst
  nicht, dort steht „Prüfcode braucht Netz“. Ohne Netz zeigt „Meine Mitgliedschaft“ die zuletzt geladene Karte
  mit „Stand“, die installierte Website zeigt sie auf der Seite „Keine Verbindung“. Gespeichert wird nur, was
  auf der Karte steht; Abmelden löscht es. Die App macht es genauso: ohne Netz die zuletzt geladene Karte mit
  „Stand“ und „Prüfcode braucht Netz“, gespeichert im sicheren Speicher des Geräts, Abmelden löscht sie.
- **Wallet:** Google Wallet gibt es, sobald der Betreiber ein Ausstellerkonto
  einrichtet (#2692, [Betrieb](BETRIEB.md#google-wallet-2692)): Pass ohne Foto und
  ohne Prüfcode, der Link „Prüfcode öffnen“ führt zur Karte. Apple Wallet gibt es,
  sobald der Betreiber Pass Type ID und Pass-Zertifikat einträgt (#3243,
  [Betrieb](BETRIEB.md#apple-wallet-3243)): derselbe Pass als signierte Datei, ohne
  Update-Dienst.

## Einlass bei der Generalversammlung (Vereine ab 1.7.0, #845)

Am Eingang scannt ein Vorstandsmitglied mit dem Handy die Mitgliedskarte (App oder Web) – unter
*Admin → Mitglieder → Einlass (Versammlung)*. Die Anwesenheit steht sofort in Dolibarr auf der
Anwesenheitsliste. Damit gelten Stimmrecht und Beschlussfähigkeit, und Anwesende können online abstimmen.

**Einrichten:** In Dolibarr braucht der API-Benutzer der Website das Recht **„Mitglieder bei einer
Generalversammlung einlassen“** (Benutzer → Rechte → Vereine). Wer scannt, braucht auf der Website den
Bereich „Verein“ und ein Konto mit bestätigter Zuordnung. Bei einer Bindung per Einladungscode braucht die
Bindung die Fähigkeit „Einlass bei der Generalversammlung“.

**Wer einlassen darf, entscheidet das Vereinsmodul:** nur wer am Versammlungstag eine Funktion im Vorstand
hat. Jeder Einlass steht in Dolibarr auf der Sitzung unter *Einlass über Anwendungen* – wann, wer, im
Namen von wem.

**Am Eingang:**

- Die Seite zeigt nur Generalversammlungen von **heute**, zu denen das scannende Vorstandsmitglied
  eingeladen ist.
- Nach dem Scan steht groß da, was passiert ist: „Anwesend: Paula B. – stimmberechtigt“, „ohne Stimmrecht
  (laut Einladung)“ oder der Grund, warum nicht (Karte abgelaufen, nicht eingeladen, kein Vorstand heute …).
- Darüber die Zahlen: anwesend, stimmberechtigt eingeladen, beschlussfähig ab – und ob die Versammlung
  beschlussfähig ist.
- **Doppelt scannen ändert nichts.** Ohne Karte geht die **Mitgliedsnummer**.
- **Rücknahme** („war ein Versehen“) nur mit Grund; der Grund steht in Dolibarr bei der Sitzung.
- Der QR-Code der Karte gilt fünf Minuten – ein abfotografierter Code ist danach wertlos.
- Der Scanner läuft im Browser des Handys (Kamera erlauben). Klappt die Kamera nicht, die
  Mitgliedsnummer eintippen.

## Im Betrieb

- **Abgleich:** alle 10 Minuten das Geänderte, einmal am Tag alles. *Jetzt
  abgleichen* stößt einen Lauf von Hand an.
- **Signierter Webhook (empfohlen, #1540):** Im Vereinsmodul unter *Einrichtung →
  Vereine → Webhooks* die Adresse aus Reiter *Verbindung* → *Signierter Webhook*
  eintragen, Schlüssel-Kennung und Geheimnis dort übernehmen und speichern (nur
  „System“, mit Rückfrage). Das Geheimnis liegt verschlüsselt in den
  Einstellungen, kommt nie zurück und steht in keinem Protokoll. Wer es lieber
  auf dem Server hält, setzt `DOLIBARR_WEBHOOK_SECRETS` (`<Kennung>:<Geheimnis>`,
  mehrere mit Komma): Die Server-Umgebung gilt zusätzlich und hat bei gleicher
  Kennung Vorrang. Ohne Webhook dauert eine Änderung bis zu 10 Minuten.
- **Alter Webhook-Weg (Token in der Adresse):** Reiter *Verbindung* → *Neue Adresse
  erzeugen* ersetzt das Token nach einer Rückfrage; die bisherige Adresse gilt dann
  nicht mehr. In Dolibarr Modul *Webhooks*: Ziel mit dieser Adresse, Ereignis
  *Vereine: Mitglieds-Zusammenfassung geändert*, Typ *Nicht blockierend*. Bleibt nur
  bis zur Umstellung; abschalten unter *Funktionen*.
- **Neue Mitglieder:** Auf „Meine Mitgliedschaft“ gibt es *Zuordnung anfragen*.
  Die Anfrage steht unter *Zuordnungen*; bestätigt wird sie unter *Umstellung*.
  Wer es bequemer will, schaltet *Konten über die bestätigte E-Mail von selbst
  zuordnen* ein: nur bei genau einem Treffer und wenn das Mitglied noch keinem
  Konto gehört.
- **Vereinsrechte:** Beginnt eine Funktion in Dolibarr, öffnet sich die
  Vereinsverwaltung beim nächsten Abgleich; endet sie, ist sie weg – ohne neues
  Anmelden. Zwei-Faktor bleibt Pflicht. Ist die Freigabe aktiv, verleiht der
  lokal gepflegte Vorstandsposten keine Rechte mehr.
- **Gesperrt in der Website:** Für zugeordnete Mitglieder lassen sich Status,
  Art, Nummer und Beginn hier nicht mehr ändern (Meldung „wird in Dolibarr
  geführt“). Notiz, Aufgabe im Verein und Sichtbarkeit der Nummer bleiben.

## Fehler lesen

Betrieb → Checks zeigt **Dolibarr-Abgleich**; die Seite *Dolibarr* nennt den
Grund. Es steht nie ein Schlüssel oder ein Antworttext darin.

| Meldung | Bedeutung | Was tun |
| --- | --- | --- |
| kennt den API-Schlüssel nicht (401) | Schlüssel falsch oder Benutzer deaktiviert | neuen Schlüssel erzeugen und eintragen |
| fehlt ein Recht im Modul Vereine (403) | dem Benutzer `website` fehlt ein Haken | Schritt 3 prüfen |
| Modul Vereine ist deaktiviert (501) | in Dolibarr abgeschaltet | Modul aktivieren |
| Diese Adresse gibt es nicht | Tippfehler im Namen | Adresse Buchstabe für Buchstabe prüfen |
| Zertifikat wird nicht akzeptiert | abgelaufen, selbst signiert oder für einen anderen Namen | Zertifikat in Dolibarr bzw. am Proxy erneuern |
| antwortet nicht rechtzeitig / nimmt keine Verbindung an | Dolibarr steht, Firewall, falscher Port – oder Dolibarr steht im selben Heimnetz und der Router leitet die öffentliche Adresse nicht zurück | prüfen, ob Dolibarr **vom Webserver aus** erreichbar ist; im Heimnetz den Host-Eintrag in `docker-compose.override.yml` anlegen (`UPDATE.md`, einmalig – `update.sh` fasst die Datei nie an) |
| Dolibarr leitet um | `http` statt `https`, fehlender Unterordner | Adresse so eintragen, wie sie im Browser steht |
| keine Dolibarr-API unter dieser Adresse | Modul *API REST* aus, oder Dolibarr liegt in einem Unterordner | Modul aktivieren bzw. Unterordner in die Adresse |
| Modul „Vereine“ bietet keine Schnittstelle | Modul aus oder zu alt | aktivieren, aktualisieren |
| antwortet etwas, aber nicht die API | Anmeldeseite, Wartungsseite | Adresse prüfen |
| nicht erreichbar | sonstiger Netzfehler | später läuft es von selbst weiter; nichts wird ausgetragen |
| Schlüssel lässt sich nicht entschlüsseln | `SETTINGS_ENCRYPTION_KEY` am Server geändert | Schlüssel neu eintragen |
| gelb: „steht seit … min“ | der letzte gelungene Lauf ist über eine Stunde her | Ursache oben suchen |
| rot | Live und seit über einem Tag kein gelungener Lauf | **nach 48 Stunden ruhen die Rechte aus Funktionen**; Mitgliedschaften bleiben |

Niemals bei einer unklaren Lage blind etwas doppelt anlegen: Der Abgleich selbst
schreibt **nichts** nach Dolibarr. Was die Website sonst schreibt, steht unter „Datenfluss“ oben;
wo ein Job nachträgt, prüft er vorher die feste Kennung des Auftrags.

## Zurückdrehen

- **Modus Aus:** Die Übernahme stoppt sofort. Der zuletzt übernommene Stand
  bleibt stehen; die Rechte aus Funktionen enden, der lokale Vorstandsposten
  zählt wieder.
- **Eine Zuordnung lösen** (Reiter *Zuordnungen*): Der Stand bleibt und wird
  wieder hier gepflegt; Rechte aus Funktionen enden sofort.
- **Freigabe zurücknehmen:** alle Haken entfernen und freigeben.
- In Dolibarr wird dabei nie etwas gelöscht oder geändert.

## Abstimmung live: Popup in Web und App (Vereine ab 1.7.0, #844)

Bei der Generalversammlung macht die Versammlungsleitung alles in Dolibarr. Öffnet sie dort eine
Abstimmung, bekommen die Mitglieder mit offenem Stimmrecht **sofort ein Popup** – auf der Website auf
jeder Seite, in der App über jedem Screen – und einmal eine Benachrichtigung (Glocke, Push in der App).
Antwort wählen, „Stimme abgeben“, fertig; die Stimme geht direkt an Dolibarr.

**Einrichten:** In Dolibarr braucht der API-Benutzer der Website das Recht **„Änderungen abholen
(Änderungsfeed)“** (Benutzer → Rechte → Vereine). Darüber erfährt die Website binnen Sekunden, dass eine
Abstimmung aufging: Sie liest den Feed alle fünf Sekunden, solange eine Versammlung läuft (*Sitzung
beginnen* bis *Sitzung beenden* in Dolibarr), sonst jede Minute. Fehlt das Recht, fragen offene Seiten
am Versammlungstag selbst alle 15 Sekunden nach – langsamer, aber es geht.

**Im Popup:**

- Frage, Tagesordnungspunkt und je Stimmrecht die Antworten – das eigene und jede Vollmacht.
- **Offene Abstimmung:** Die Stimme wird mit dem Namen gespeichert; eine Stimme lässt sich nicht ändern.
- **Geheime Wahl:** Nur der Hinweis „auf Papier im Saal“ – über Website und App wird nicht geheim
  abgestimmt.
- **„Später“** macht daraus ein Band am unteren Rand, bis abgestimmt ist oder die Abstimmung schließt.
- Abstimmen kann nur, wer auf der Anwesenheitsliste steht – am einfachsten über den Einlass mit der
  Mitgliedskarte. Sonst sagt das Popup, was fehlt.
- Ist die Abstimmung geschlossen, verschwindet das Popup; das Ergebnis steht unter *Mitgliederbereich →
  Versammlungen*, sobald die Versammlungsleitung es bestätigt hat.

## Vereinsdaten und Vorstand aus Dolibarr (Rechtliches II)

Seit Vereinsmodul 0.7.0 liefert Dolibarr den Verein (`/vereine/organization`: Name, ZVR,
Vereinsbehörde, Anschrift, Kontakt, Gründung, Zweck) und die Funktionen mit ihren heutigen
Inhabern (`/vereine/board`; Namen nur, wo die Person der Nennung zugestimmt hat). Die Website
liest beides stündlich und hält den Stand mit Zeitpunkt. Ein Ausfall ändert nichts: Der letzte
Stand bleibt, der Fehler steht daneben.

**Einschalten:** Admin → Dolibarr → Funktionen (seit #510 liegen alle „aus Dolibarr“-Schalter dort;
die Seite Vereinsdaten zeigt nur noch den Stand) → „Jetzt nachlesen“ (zeigt, was Dolibarr
liefert), dann Haken **„Vereinsdaten aus Dolibarr übernehmen“** und speichern. Danach kommen
Name, ZVR, Vereinsbehörde, Anschrift, Telefon und die vertretungsbefugte Person aus Dolibarr –
die Felder stehen im Reiter nur lesbar da. Von Hand bleiben: Rechtsform, Sitz, Bundesland,
inhaltlich Verantwortlicher, Datenschutz-E-Mail, Hosting, UID, Zusatztexte.

**Vertretungsbefugte Person:** Die Vorstandsfunktion mit „vertritt den Verein nach außen“
(bevorzugt Obmann/Obfrau). Liefert Dolibarr keinen Namen (keine Einwilligung), bleibt der
Handeintrag – die Website rekonstruiert nie einen Namen aus anderen Quellen. Ist der letzte
Stand älter als zwei Tage, hält die Website Personennamen zurück, damit ein Widerruf in
Dolibarr zeitnah wirkt; die Vereinsdaten selbst bleiben.

**Kanäle:** Pflegt der Verein seine öffentlichen Kanäle im Modul unter *Einrichtung > Vereine >
Kanäle und Konten* (Twitch, YouTube, Discord, Instagram …), nimmt die Website sie mit dem Haken
**„Kanäle aus Dolibarr übernehmen“** (Admin → Auftritt → Socials) für den Footer und die
Social-Erkennung der Suchmaschinen – in der Reihenfolge des Vereins, stündlich nachgelesen. Stehen
dort keine Kanäle, gilt weiter die Liste von Hand; sie bleibt auch der Rückfall bei einem Ausfall.

**Datenschutzerklärung:** `/privacy` baut ihre Abschnitte aus den Schaltern, die wirklich an
sind (Statistik-Anbieter, Google-Login, Discord-Webhooks und -Bot, Twitch-Einbettung,
E-Mail-Versand über Resend oder eigenen Mailserver, Dolibarr und Rechnungen, App mit Push und
Absturzberichten). Wer einen Dienst ein- oder ausschaltet, ändert damit die Erklärung – ohne
Text zu pflegen. Was die Website nicht kennt, gehört weiterhin in „Zusätzliche
Datenschutzhinweise“.

**Statuten:** Gibt der Verein seine Statuten im Modul unter *Einrichtung > Statuten* für die
Öffentlichkeit frei, zeigt die Vorstandsseite mit demselben Schalter die geltende Fassung (Nummer,
beschlossen am, gültig seit) mit PDF sowie frühere und künftige Fassungen. Das PDF holt die Website
aus Dolibarr und prüft es gegen die Prüfsumme der Vereinsakte – passt es nicht, gibt es die Datei
nicht (Fehler 502). Den Entwurf, an dem der Vorstand arbeitet, kennt die Website nie. Ohne Freigabe
oder mit einem Modul vor 0.11 bleibt der Hinweis auf den Mitgliederbereich; unter Admin → Verein → Vereinsdaten
steht, was Sache ist.

**Statuten öffentlich zeigen (#1252):** ein eigener Schalter unter *Dolibarr → Funktionen*, ab Werk **an**.
Mit „Vereinsdaten aus Dolibarr“ zeigt „Vorstand“ nur, was der Verein im Modul freigibt (die Freigabe bleibt
dort, die Zeile sagt, ob eine Fassung freigegeben ist); ohne Dolibarr das Dokument der Kategorie „Statuten“
aus *Verwaltung → Dokumente* (angepinnt oder das neueste, nie ein internes) als PDF für alle. Aus: die
Statuten stehen wie früher nur im Mitgliederbereich. Der Link „Vereinsstatuten“ im Mitgliedsantrag führt
auf genau diese Fassung.

## Ehrungen im Profil (Vereine ab 1.8.0, #848)

Ehrenmitgliedschaft, Verdienstnadel, Jubiläum: Was der Vorstand in Dolibarr an der Mitgliedskarte unter
*Ehrungen* einträgt, sieht das Mitglied im eigenen Profil – auf der Website unter *Profil → Ehrungen &
Teilnahmen*, in der App in der Übersicht des Profils. Dort stehen **alle** eigenen Ehrungen, jeweils mit dem Hinweis, ob
der Verein sie veröffentlichen lässt.

**Öffentlich nur mit beidem:** Aufs öffentliche Profil (Reiter *Ehrungen*) kommt eine Ehrung nur, wenn
der Vorstand in Dolibarr *darf veröffentlicht werden* angehakt hat **und** das Mitglied den Schalter
„Ehrungen auf meinem öffentlichen Profil zeigen“ eingeschaltet hat. Der Schalter ist aus, bis das
Mitglied ihn einschaltet. Die interne Notiz des Vorstands kommt nie auf die Website.

**Einrichten:** Nichts Neues auf der Website. Mitglieder mit bestätigter Zuordnung sehen ihre Ehrungen
von selbst; bei einer Bindung per Einladungscode braucht die Bindung die Fähigkeit
**„Mitgliederakte: eigene Teilnahmen und Ehrungen lesen“** (Einrichtung → Externe Identitäten). Die
Arten von Ehrungen pflegt ihr im Wörterbuch *Vereine: Arten von Ehrungen*.

**Wann es sich ändert:** Die eigene Liste kommt jedes Mal frisch aus der Akte. Das öffentliche Profil
fragt Dolibarr nie selbst: Die Website merkt sich die freigegebenen Ehrungen und frischt sie stündlich
auf. Zieht der Vorstand den Haken zurück, verschwindet die Ehrung spätestens nach einer Stunde;
schaltet das Mitglied aus, sofort.

**Jubiläen als Erfolge:** 5, 10 und 25 Jahre im Verein gibt es als Erfolg „Vereinsjubiläum“ mit eigenem
Abzeichen – gerechnet ab dem Mitgliedsbeginn aus der Mitgliederverwaltung, nur für aktive Mitglieder.

## Mitgliederverzeichnis aus der Einwilligung

Das Mitgliederverzeichnis auf der Website (*Verein → Mitglieder*) kann der Abgleich füllen, ohne
dass ein Mitglied etwas tun muss:

1. Im Vereinsmodul unter *Einrichtung > Vereine > Einwilligungen* einen Text anlegen, etwa
   „Nennung im Mitgliederverzeichnis“, und ihn den Mitgliedern zur Zustimmung geben (beim
   Beitritt oder in der Mitgliederverwaltung).
2. Auf der Website unter *Dolibarr → Funktionen → Mitgliederverzeichnis aus der Einwilligung*
   diesen Text auswählen.

Ab dann legt jeder Abgleich für ein Mitglied mit bestätigter Zuordnung und erteilter Einwilligung
den Eintrag an: Name aus der Mitgliederverwaltung, Foto und Spiele vom Website-Konto. Alles
Weitere – Foto, Bio, Spiele, Anzeigename – pflegt der Vorstand unter *Mitglieder → Mitglieder → Öffentliche Profile*;
der nächste Abgleich lässt es stehen. Der Klarname folgt der Mitgliederverwaltung nur, solange der
Vorstand ihn nicht selbst gesetzt hat – soll bei jemandem der Nachname nicht öffentlich stehen,
trägt der Vorstand nur den Vornamen ein; ein leeres Feld holt den Namen wieder aus Dolibarr.

**Öffentlich nur mit Einwilligung (#1536):** Ob ein Profil mit Namen und Foto im Verzeichnis steht,
folgt allein der Einwilligung und der aktiven Mitgliedschaft. Fehlt die Einwilligung oder ist sie
widerrufen, geht jedes Profil dieses Mitglieds beim nächsten Abgleich offline – auch eins, das der
Vorstand angelegt oder das Mitglied früher selbst eingetragen hat; die Pflege bleibt, eine Zustimmung
holt es zurück. Der Vorstand kann ein solches Profil nicht freischalten. Einen eigenen Schalter hat das
Mitglied nicht mehr. Aktive Mitglieder ohne Einwilligung zeigt das Verzeichnis nur als Zahl („Dazu 3
weitere Mitglieder ohne Namen und Bild“); die Website merkt sich dafür nur die Mitgliedsnummern. Ein
gesperrter Eintrag bleibt gesperrt, und was der Vorstand selbst offline schaltet, schaltet der Abgleich
nicht wieder ein. Wird ein Mitglied in Dolibarr gelöscht, geht sein Profil offline, auch ohne
verknüpftes Konto: Der Vollabgleich liest jedes Profil mit Mitgliedsnummer nach, das er nicht mehr in
der Liste sieht, und das Nachlesen per Webhook macht dasselbe. Ein neues Profil, das der Vorstand anlegt,
wartet offline, bis der Abgleich das Mitglied mit Einwilligung findet (über Konto oder Namen). Profile,
die nach dem Vollabgleich keinem Mitglied zugeordnet sind (etwa alte Karten ohne Nummer und Konto), gehen
ebenfalls offline (Grund „keine Einwilligung“). Alte, früher selbst eingetragene und damals ausgetragene
Einträge (ohne Grund) schaltet der Abgleich nicht von selbst ein – das macht der Vorstand, sobald die
Einwilligung da ist. Ohne ausgewählte Einwilligung ändert der Abgleich am Verzeichnis nichts.

**Profil in Dolibarr pflegen (ab Vereine 1.1):** Auf der Mitgliedskarte, Reiter *Verein*, Abschnitt
*Website-Profil*, pflegt der Vorstand wahlweise Gamertag, Kurztext, Spiele und Plattformen; das Foto
ist das Foto der Mitgliedskarte. Eine Quelle je Feld (#1536): Ist ein Feld auf der Website leer, füllt
es der Abgleich von dort (das Foto als Datei unter den Uploads, nur wenn es sich geändert hat), und
solange es niemand auf der Website ändert, folgt es weiter Dolibarr. Was auf der Website gepflegt ist,
überschreibt der Abgleich nicht; leert der Vorstand das Feld, kommt wieder der Stand aus Dolibarr.
Profile von vor dieser Regel wissen nicht, welche Felder aus Dolibarr kamen – dort gilt ein befülltes Feld
als gepflegt und folgt Dolibarr erst wieder, wenn der Vorstand es leert. Die Einwilligung dafür wählt ihr im Modul unter *Einrichtung >
Einwilligungen*; die Website nimmt dieselbe für das Verzeichnis, wenn hier keine eigene gewählt ist.
Ein Modul ohne diese Funktion ändert nichts – dann gilt nur, was auf der Website steht.

**Keine Doppelten, kein Konto nötig:** Der Abgleich sucht zuerst nach der Mitgliedsnummer am Profil,
dann nach dem zugeordneten Konto, dann nach Gamertag oder Klarname – eine Karte, die der Vorstand
schon von Hand angelegt hat, wird also weitergeführt (Einwilligung und Nummer kommen dazu, Foto und
Kurztext bleiben), nie verdoppelt. Hat ein früherer Lauf doch eine zweite Karte angelegt, geht sie
beim nächsten Abgleich in der gepflegten auf. Ein Website-Konto braucht es nicht: Wer in Dolibarr
zugestimmt hat, bekommt seine Karte aus der Vereinsakte allein („Mitglied Nr. … · ohne Konto“ im
Admin); das Konto verknüpft der Vorstand später.

**Ab Vereine 1.2 besteht das Website-Profil aus Zusatzfeldern, die der Verein wählt** (Modul →
Einrichtung → Vereine → Website-Profil): Text, langer Text, Zahl, Datum, Ja/Nein, eine oder mehrere
Optionen – und je Feld, ob das Mitglied es selbst ändern darf. Nach dem Update aus 1.1 heißen die
alten Felder `gamertag`, `bio`, `games`, `platforms`. Auf der Website legst du unter Dolibarr →
Funktionen → „Felder des Website-Profils“ fest, welches Feld als Gamertag, Kurztext, Spiele und
Plattformen erscheint; alle anderen Felder stehen auf dem Profil unter „Weitere Angaben“.

**Mitglieder pflegen es selbst:** Unter *Meine Mitgliedschaft → Mein Website-Profil* (Web und App)
ändert ein Mitglied mit Verbindung und Fähigkeit „eigene Daten“ die Felder, die der Verein dafür
freigegeben hat – gespeichert wird in der Vereinsakte, der Vorstand sieht es auf der Mitgliedskarte,
und die Website liest das Mitglied gleich nach, damit das Verzeichnis den neuen Stand zeigt. Sichtbar
wird das Profil weiterhin nur mit der Einwilligung zur Nennung; der Kasten sagt, ob sie erteilt ist.

## Teilnahmen in der Mitgliederakte (Vereine ab 1.8.0, #847)

Wer bei einem Vereinsevent eingecheckt wurde oder ein Turnier gespielt hat, steht damit beim Mitglied
in Dolibarr (Mitgliedskarte → Teilnahmen) – für Ehrungen, den Jahresbericht und „aktive Mitglieder“.
Helferdienste aus dem Dolibarr-Helferaufruf trägt das Vereinsmodul selbst ein, sobald der Vorstand sie
bestätigt hat; die meldet die Website nicht noch einmal. Dienste aus dem **Dienstplan der Website** (#2635)
meldet dagegen die Website, sobald sie dort als geleistet erfasst sind (siehe unten).

**Das Mitglied sieht sie selbst (#906):** Unter den Ehrungen steht „Meine Teilnahmen“ – alles, was die Akte
als Teilnahme führt, neueste zuerst und je Jahr gruppiert, mit der Herkunft in Worten („vom Verein
eingetragen“, „von der Website gemeldet“, „Helferdienst“). Web: *Profil → Ehrungen & Teilnahmen*; App: in
der Übersicht des Profils. Dafür braucht es nichts Neues: dieselbe Zuordnung bzw. Fähigkeit
„Mitgliederakte“ wie bei den Ehrungen (`GET /vereine/me/participations`). Die Liste sieht nur die Person
selbst, aufs öffentliche Profil kommt davon nichts.

**Einrichten:**

1. In Dolibarr dem API-Benutzer der Website das Recht **„Teilnahmen von Mitgliedern erfassen und
   lesen“** geben (Benutzer → Rechte → Vereine).
2. Im Wörterbuch *Vereine: Arten von Teilnahmen* müssen `event` (Vereinsevent), `competition`
   (Wettbewerb) und `shift` (Helferdienst) eingeschaltet sein – so sind sie vorbelegt.
3. Auf der Website unter *Dolibarr → Funktionen* den Schalter **„Teilnahmen in die Mitgliederakte“**
   einschalten.

**Was gemeldet wird:**

- Ein **Check-in** bei einem Event (Admin → Events → Event-Anmeldungen, Status „Eingecheckt“) – mit
  dem Tag des Events.
- Ein **Turnier**, sobald es abgeschlossen ist – egal ob von Hand oder automatisch zum Ende. Bei
  Teamturnieren zählt, wer zum Turniertag im Team war; wer erst danach dazukam, nicht.
- Ein **Helferdienst aus dem Dienstplan** (#2635), sobald die Leitung ihn unter *Dienstplan → Geleistet*
  erfasst hat – als Art `shift` mit Stunden, eine Meldung je Mitglied, Event und Tag (Summe der Minuten,
  auf zwei Nachkommastellen). Gemeldet wird erst nach dem Tag, damit am Abend noch nachgetragen werden
  kann. „Nicht erschienen“ zählt nicht. Diese Meldungen zählen auch für die Erfolge „Helfer“ und
  „Helferstunden“.
- Nur für Konten mit **bestätigter Zuordnung** zu einem Mitglied. Gäste und Konten ohne Zuordnung
  bleiben außen vor.

Der Abgleich läuft alle zehn Minuten und schaut auf die letzten 30 Tage, frühestens ab dem Tag, an
dem der Schalter eingeschaltet wurde. Ältere Teilnahmen holt der Knopf **„Letzte 12 Monate
nachtragen“** in derselben Zeile – in Portionen, der Rest folgt mit den nächsten Abgleichen.

**Doppelt gibt es nicht:** Jede Meldung hat eine feste Kennung je Event oder Turnier und Mitglied;
dieselbe Meldung noch einmal ist in Dolibarr derselbe Eintrag. Wird ein Event umbenannt, ersetzt die
Website ihre Meldung. Wird ein Check-in aufgehoben, eine Anmeldung abgelehnt oder ein Turnier wieder
geöffnet, nimmt sie die Meldung zurück. Beim Helferdienst ersetzen geänderte Minuten die Meldung; ist
an dem Tag nichts mehr als geleistet erfasst (zurückgesetzt oder „nicht erschienen“), geht sie zurück.
Ein gelöschtes Event, ein gelöschtes Konto oder ein Teamwechsel nimmt dagegen nichts aus der Akte. Was der Vorstand in Dolibarr selbst einträgt, fasst die Website nie an.

**Wenn etwas nicht klappt**, steht es in der Zeile unter *Funktionen*: Fehlt das Recht, hört der
Abgleich auf und nennt es. Lehnt Dolibarr eine einzelne Meldung ab (etwa weil die Art im Wörterbuch
ausgeschaltet ist), steht sie mit Grund in der Liste und wird nach sechs Stunden oder mit dem Nachzug
erneut versucht. Ist das Modul älter als 1.8.0, steht „braucht Vereine 1.8.0“ da, und es geht nichts
hinaus.

## Erfolge aus der Vereinsakte (#615)

Vier Erfolge der Kategorie „Verein“ zählen, was die Mitgliederverwaltung je Mitglied führt:

| Erfolg | Was zählt | Woher |
| --- | --- | --- |
| Versammlungsbesucher | Generalversammlungen, bei denen das Mitglied da war | Einlass am Eingang (Karte gescannt oder Nummer eingetippt) oder eine dort abgegebene Stimme |
| Mitgliederstimme | Abstimmungen, bei denen eine Stimme abgegeben wurde – **dass**, nie wie | Abstimmungen des Mitglieds (`me/ballots`) |
| Helfer | bestätigte Helferdienste, deren Tag vorbei ist | Teilnahmen der Art „Helferdienst“ (`me/participations`) |
| Helferstunden | die Stunden dieser Dienste | dieselben Zeilen |

Die Website fragt dafür nicht eigens nach, sondern zählt mit, wo sie die Daten der Person ohnehin liest: auf der Seite
„Versammlungen“, im Abstimmungs-Popup und im Reiter „Ehrungen & Teilnahmen“. Weil diesen Reiter nicht jeder öffnet,
liest der stündliche Lauf die Teilnahmen nach – je aktivem Mitglied höchstens einmal am Tag, höchstens 25 Abrufe je
Lauf. Behalten werden nur Zahlen und Zeitpunkte im Stand der Zähler des Kontos. Antwortet Dolibarr nicht, bleibt der
letzte Stand; ist das Modul älter als 1.8.0, ruht der Nachlauf.

Zwei Schutzregeln: Ein Einlass zählt erst fünf Minuten nach dem Scan (bis dahin lässt sich ein Versehen zurücknehmen),
und eine bestätigte Schicht zählt erst am Tag danach.

**Nicht messbar** (es fehlen die Daten): LAN-Crew – ein Helferdienst trägt keine Art der Veranstaltung; Pünktlicher
Beitrag – Rechnungen nennen Status und Fälligkeit, aber kein Zahldatum; Förderer – Spenden kommen über die
Schnittstelle nicht; Mitglieder werben – Einladungslinks gibt es nicht.

## Vereinsakte ohne Einladungscode (Vereine ab 1.4.0, #531)

Seit Vereinsmodul **1.4.0** braucht ein Mitglied keinen Einladungscode mehr: Ist sein Website-Konto
unter *Dolibarr → Zuordnungen* seinem Mitgliedseintrag zugeordnet (bestätigt – von selbst über die
bestätigte E-Mail-Adresse oder durch den Vorstand), ruft die Website die Akte mit der
Mitgliedsnummer auf (`?member_id=` statt `?subject=`). Unterlagen, Statuten für Mitglieder,
„Meine Daten“ samt Änderung und Austritt sowie das eigene Website-Profil kommen dann von selbst.

Dafür braucht der API-Benutzer der Website im Vereinsmodul das Recht **„Über die API im Namen jedes
Mitglieds handeln“** (Benutzer → Rechte → Vereine). Fehlt es, antwortet das Modul 403: das Mitglied
sieht nur das Öffentliche, unter *Meine Mitgliedschaft → Vereinsakte* steht der Grund, und *Dolibarr
→ Stand* zeigt bei „Vereinsakte ohne Einladungscode“ **Recht fehlt**. Sobald das Recht gesetzt ist,
geht der nächste Abruf durch – ohne weiteren Schritt auf der Website.

Die Modulversion merkt sich die Website beim Verbindungstest und bei jedem Abgleich. Ist das Modul
älter als 1.4.0, zeigt *Stand* das an („braucht Vereine 1.4.0“), und für die Mitglieder bleibt der
Einladungscode der Weg – der Abschnitt unten gilt dann unverändert. Hat ein Konto beides
(Zuordnung und alte Bindung), zählt ab 1.4.0 die Zuordnung.

## Konten in der Mitgliederakte (#846)

Wer auf der Website ein Konto verknüpft hat (Discord, Twitch, Steam, YouTube, TikTok, X – per Anmeldung bei der
Plattform geprüft), kann es unter *Meine Mitgliedschaft → Meine Konten in der Mitgliederakte* in seine Akte
übernehmen: je Konto ein Schalter, **nur auf eigenen Wunsch**. In Dolibarr steht es dann am Mitglied als
„bestätigt durch Anwendung“. Ausschalten oder Trennen auf der Website nimmt es wieder heraus; war es übernommen
und wird neu verknüpft, bringt es seinen neuen Namen mit.

- Voraussetzung: die Vereinsakte ist verbunden (ab Vereine 1.4.0 über die Mitgliedsnummer, sonst Einladungscode
  mit der Fähigkeit **„Konten“**). Fehlt die Fähigkeit, sagt die Karte das.
- Netzwerke, die der Verein abfragt, zeigt die Karte mit „Der Verein wünscht“; fehlt die Verknüpfung, führt
  „Jetzt verknüpfen“ ins Profil (Web: *Socials*, App: *Bearbeiten*).
- Kennt Dolibarr ein Netzwerk nicht (nicht im Wörterbuch der sozialen Netzwerke), lehnt das Modul ab – die Karte
  sagt, dass der Vorstand es dort aufnimmt.
- Übertragen werden nur Name und Kennung bei der Plattform, nie Kennwörter oder Tokens.

## Vereinsakte verbinden (Dolibarr III, #324 Teil 1)

Der API-Schlüssel der Website liest Mitgliedsdaten **mehrerer** Personen – er beweist nicht, wer
gerade angemeldet ist. Für **persönliche Unterlagen** (Beitrittsbestätigung, Schreiben, Beschlüsse,
Protokolle für Mitglieder) verlangt das Vereinsmodul deshalb eine Verbindung je Person:

1. Im Vereinsmodul dem technischen Benutzer der Website das Recht **„Für Personen handeln“**
   geben (Benutzer → Rechte → Vereine).
2. Für ein Mitglied unter *Einrichtung > Externe Identitäten* eine **Einladung** für die
   Website erzeugen, Fähigkeit „Dokumente“ anhaken. Der Code wird einmal angezeigt, gilt eine
   Stunde und genau einmal – ihn dem Mitglied persönlich geben (nicht in einen offenen Kanal).
3. Das Mitglied löst den Code auf der Website unter *Meine Mitgliedschaft → Vereinsakte* ein.
   Ab dann stehen die Unterlagen für Mitglieder (Protokolle, Beschlüsse) unter *Vereinsdokumente*
   mit dem Hinweis „Vereinsakte“, die Schreiben nur für diese Person (Beitrittsbestätigung,
   Spendenbestätigung) seit #1255 im eigenen Profil unter *Nur für dich → Deine Unterlagen*
   (`/account/documents`) - die Vereinsdokumente sind so für alle Mitglieder gleich. Das PDF holt die
   Website je Abruf aus Dolibarr, das dabei selbst prüft, ob die Person es sehen darf, und prüft die
   Datei gegen die Prüfsumme. Ältere App-Versionen fragen die Liste ohne Trennung ab und sehen
   beides weiter unter *Dokumente*.

Die Statutenfassungen stehen für Mitglieder ebenfalls unter *Vereinsdokumente* (Kategorie
„Statuten“, geltende Fassung angepinnt): öffentlich freigegebene für jedes Mitglied, nur für
Mitglieder freigegebene über die Verbindung.

Ohne Verbindung sehen Mitglieder nur, was der Verein unter *Mitglieder > Verein > Vereinsakte* für
die **Öffentlichkeit** veröffentlicht hat. Widerruft ihr eine Verbindung im Modul, wirkt das beim
nächsten Abruf: die Website merkt sich „widerrufen“, das Mitglied sieht wieder nur Öffentliches und
kann mit einem neuen Code neu verbinden. Bei Modulen vor 1.4.0 ersetzen E-Mail-Adresse,
Mitgliedsnummer oder die bestätigte Zuordnung der Website den Code nicht; ab 1.4.0 reicht die
Zuordnung (Abschnitt oben).

**Eigene Daten und Austritt (#329 Teil 2):** Trägt die Einladung auch die Fähigkeit **„eigene
Daten“**, zeigt *Meine Mitgliedschaft* den Kasten „Meine Daten“ aus der Vereinsakte: Anschrift,
Telefon, Mobil und E-Mail lassen sich ändern (Name und Geburtsdatum nicht). Felder, die der Verein
im Modul als „sofort“ führt (in der Regel Telefon und Mobil), sind gleich übernommen; alles andere
und jede neue E-Mail-Adresse prüft der Vorstand in Dolibarr – der Stand jeder Einreichung steht
darunter. Hat sich der Datensatz in Dolibarr inzwischen geändert, wird nichts still überschrieben,
die Person lädt neu. Der Austritt geht mit heutigem Eingang ein; den letzten Tag der Mitgliedschaft
ergibt eure Kündigungsregel im Modul – ein früheres Wunschdatum wird nicht übernommen, ein späteres
schon. Einmal erklärt, lässt er sich auf der Website nicht zurücknehmen (das macht der Vorstand).

**Einmalige Freigabe (ab Vereine 1.8.0):** Soll ein Mitglied seine Daten ausnahmsweise selbst richtigstellen,
gibt der Vorstand es in Dolibarr an der Mitgliedskarte für **eine** direkte Änderung frei. Im Kasten „Meine
Daten“ steht dann grün: „Deine nächste Änderung gilt sofort – auch eine neue E-Mail-Adresse.“ Diese eine
Änderung ist gleich übernommen; danach liegt wieder alles beim Vorstand.

**Meine Einwilligungen (#329, #1537):** *Meine Mitgliedschaft* zeigt im Web und in der App je Zweck den Stand aus
Dolibarr. Gelesen wird über `GET /vereine/me/consents` – mit der Zuordnung ab Vereine 1.4.0 (Recht „Über die API im
Namen jedes Mitglieds handeln“), mit einer Bindung per Einladungscode nur mit der Fähigkeit **„Einwilligungen“**.
Kennt die Website die Modulversion noch nicht, liest sie für eine bestätigte Zuordnung wie bisher
`members/{id}/consents`. Zustimmen und Widerrufen gehen über `POST /vereine/members/{id}/consents` mit fester
`reference`: Bleibt eine Antwort aus, schickt der nächste Versuch denselben Auftrag mit derselben Kennung und
demselben Zeitpunkt – das Modul speichert keinen zweiten Nachweis. Den Text der zugestimmten Fassung zeigt die
Website immer; ändert der Verein den Text, stehen beide Fassungen da, die alte aber nur, wenn die Website sie
schon einmal gelesen hat (das Modul liefert nur die aktuelle; die Website legt jede gelesene Fassung in
`consent_text_versions` ab).

## Sponsoren und Partner aus Dolibarr (#405, #2694)

Mit dem Schalter *Dolibarr → Funktionen → Sponsoren und Partner aus Dolibarr* führt Dolibarr die Sponsoren- und
Partnerliste der Website. Gelesen wird stündlich und auf Knopfdruck („Jetzt nachlesen“).

- **Kategorien:** Geschäftspartner in einer Kunden-Kategorie für Sponsoren und einer für Partner. Die Namen stellt
  ihr im Admin ein (Vorgabe „Sponsor“ und „Partner“), Groß- und Kleinschreibung zählen nicht.
- **Stufe bzw. Art:** die Unterkategorie. Für Sponsoren erkennt die Website Hauptsponsor, Platin, Gold, Silber und
  Bronze (auch englisch); ohne Unterkategorie gilt Bronze. Bei Partnern wird der Name der Unterkategorie zur Art.
- **Laufzeit:** zwei ergänzende Attribute am Geschäftspartner (*Einrichtung → Module/Anwendungen → Geschäftspartner*
  → Reiter *Ergänzende Attribute*), Typ *Datum*:

  | Code | Bedeutung | Ältere Codes, gelten weiter |
  | --- | --- | --- |
  | `laufzeit_von` | Beginn des Sponsorings | `sponsor_start`, `sponsoring_start` |
  | `laufzeit_bis` | Ende des Sponsorings | `sponsor_end`, `sponsoring_end` |

  Gilt der erste gefüllte Code. Die REST-API schickt Datumsfelder als Unix-Sekunden für Mitternacht in der Zeitzone
  des Dolibarr-Servers; die Website liest sie als Wiener Tag, damit aus dem 1. Jänner nicht der 31. Dezember wird.
  Ohne Laufzeit gilt ein Sponsor, solange er in der Kategorie steht.
- **Ehemalige:** Fällt eine Firma aus der Kategorie oder wird sie in Dolibarr geschlossen, endet ihr Sponsoring zum
  Stichtag und sie steht bei den ehemaligen Unterstützern.
- **Was auf der Website bleibt:** Logo (bis Bilder aus Dolibarr kommen, siehe unten), Link, Platzierungen,
  Reihenfolge, Beschreibung und Notizen. Name, Stufe, Laufzeit, E-Mail und Telefon sind im Admin gesperrt,
  solange der Schalter an ist.

## Sponsoren und Partner: Logo und Banner aus Dolibarr (Vereine ab 1.9.0, #880)

Sind Sponsoren und Partner aus Dolibarr eingeschaltet (*Dolibarr → Funktionen*, #405), holt die Website
ab Vereinsmodul 1.9.0 auch ihre **Bilder** aus Dolibarr – je Partner bis zu vier:

1. In Dolibarr unter *Einstellungen > Vereine > Kanäle, Konten und Partner* die Kategorien der
   Geschäftspartner wählen, die an die Website gehen – dieselben wie auf der Website („Sponsor“,
   „Partner“ samt Unterkategorien). Nur deren Partner liefert das Modul.
2. Am Geschäftspartner, Reiter *Verein*: **Logo** und **Banner**, je **für hellen** und **für dunklen**
   Hintergrund. Jeder Platz ist freiwillig; ohne eigenes helles Logo nimmt das Modul das Logo der
   Dolibarr-Karte.

Was die Website zeigt:

| Wo | Hintergrund | Reihenfolge |
| --- | --- | --- |
| Website, App, TV-Anzeige | dunkel | Dolibarr dunkel → Dolibarr hell → Logo, das auf der Website hochgeladen ist |
| Mails, PDFs | hell | Dolibarr hell → Upload → Dolibarr dunkel |

Ein Logo für dunklen Grund ist oft weiß – auf einer Mail oder einem PDF wäre es unsichtbar, darum dort
die helle Fassung. **Banner** erscheinen auf der Sponsorenseite in der Karte, für den
**Hauptsponsor** groß auf der Startseite und in der App unter *Info → Sponsoren* – im eigenen
Seitenverhältnis, nichts wird abgeschnitten. Eine Karte zeigt **genau ein Bild**: mit Banner nur das
Banner, sonst das Logo – auch wenn Banner und Logo zwei verschiedene Dateien sind (TAB-745). Ist das
Banner dieselbe Datei wie das Logo, gilt es als nicht da (TAB-548). Sind beide gesetzt, steht im Admin
„Banner statt Logo“.

- **Wann:** beim stündlichen Abgleich und auf Knopfdruck („Jetzt nachlesen“). Geladen wird nur, was
  eine neue Prüfsumme hat; ein in Dolibarr entferntes Bild verschwindet auch auf der Website.
- **Sicher:** Gespeichert wird nur ein Bild, das zur Prüfsumme aus Dolibarr passt (PNG, JPEG, WebP,
  höchstens 8 MB) – sonst bleibt die bisherige Fassung stehen.
- **Im Admin** (*Inhalte → Sponsoren* bzw. *Partner*): Das Vorschaubild ist das, was die Website zeigt;
  „Bilder: Dolibarr“ und ein Satz im Formular sagen, welche Fassungen da sind. Euer hochgeladenes Logo
  bleibt gespeichert und springt ein, wo Dolibarr nichts liefert.
- Ältere Module (vor 1.9.0) fragt die Website nicht; dort bleibt alles wie bisher.

## Sponsoring-Bericht: Preise aus den Leistungen `SPO-…` (#2723)

Der Bericht mit Verlängerungsangebot je Sponsor (*Inhalte → Sponsoren → Bericht & Verlängerung*, Handbuch
[Inhalte](handbuch/inhalte.md)) nimmt **Betrag** und **Preise** aus den Dolibarr-Leistungen (Produkte vom Typ
Dienstleistung) mit diesen Referenzen:

| Stufe | Referenz |
| --- | --- |
| Bronze | `SPO-BRONZE` |
| Silber | `SPO-SILBER` |
| Gold | `SPO-GOLD` |
| Platin | `SPO-PLATIN` |
| Hauptsponsor | `SPO-INDIVIDUELL` (ohne Preis = „Preis nach Vereinbarung“) |

- **Welcher Preis:** der Verkaufspreis inklusive Steuer (`price_ttc`, sonst `price`); mit Steuersatz über 0 steht
  „inkl. … % USt.“ unter dem Preis. Leistungen, die nicht mehr im Verkauf sind, zählen nicht.
- **Wann:** beim Öffnen des Berichts (und bei jeder Vorschau) höchstens stündlich, auf Knopfdruck („Preise neu
  lesen“) immer. Der letzte Stand liegt in `dolibarr_public` (`sponsor_prices`). Antwortet Dolibarr nicht, gilt
  dieser Stand, der Fehler steht im Blatt daneben, und die Website fragt **zehn Minuten** nicht von selbst nach –
  sonst wartete jeder Abruf erneut auf die Zeitüberschreitung; der Knopf fragt auch in dieser Pause. Ohne Anbindung
  oder ohne Stand trägt die Verwaltung einen eigenen Betrag ein. Ein eigener Betrag geht immer vor.
- **Laufzeit und Stufe** kommen wie oben aus `laufzeit_von` / `laufzeit_bis` und der Unterkategorie. Die nächste
  Laufzeit schlägt der Bericht als Tag nach dem Ende bis ein Jahr später vor.
- **Vereinsdaten** im PDF (Name, Anschrift, ZVR, Kontakt) kommen aus dem Stand von `/vereine/organization`
  (siehe „Vereinsdaten und Vorstand aus Dolibarr“), ohne Stand aus den Vereinsdaten der Website. Was fehlt,
  bleibt leer.
- Die Website **schreibt nichts** nach Dolibarr und verschickt nichts: Das PDF lädt der Vorstand herunter und
  schickt es selbst. Rechnungen für die Verlängerung legt ihr wie bisher in Dolibarr an.

## Wunschnummer als ergänzendes Attribut (#2034)

Die Wunschnummer eines Mitglieds steht in Dolibarr als **ergänzendes Attribut beim Mitglied**. Die Website liest und
schreibt es über Dolibarrs eigene Schnittstelle für Mitglieder (`GET /members`, `PUT /members/{id}`), nicht über das
Vereinsmodul – dessen Änderungswünsche kennen nur Anschrift, Telefon und E-Mail.

- **Anlegen:** *Einrichtung → Module/Anwendungen → Mitglieder* (Zahnrad) → Reiter *Ergänzende Attribute (Mitglieder)* →
  neues Attribut, Code `trikotnummer`, Typ *Ganzzahl*. Einen anderen Code tragt ihr im Admin unter *Mitglieder → Nummern →
  Regeln* ein.
- **Rechte:** Der Website-Benutzer braucht in Dolibarr Lesen und Ändern bei den Mitgliedern, und unter *Dolibarr → Verbindung*
  muss Schreiben erlaubt sein.
- **Eindeutig:** Dolibarr selbst prüft das nicht. Vor dem Festlegen sieht die Website alle aktiven Mitglieder in Dolibarr
  durch (ausgetretene und ausgeschlossene zählen nicht) und dazu ihren eigenen Stand. Wer dieselbe Nummer in Dolibarr bei zwei
  Mitgliedern einträgt, sieht das im Admin als Warnung.
- **Nichts geht verloren:** Fehlt das Attribut, ist Schreiben aus oder Dolibarr nicht erreichbar, bleibt die Nummer auf der
  Website gesichert; der Job `jersey_numbers` trägt sie alle zehn Minuten nach. Austritt und Kontolöschung löschen den Wert in
  Dolibarr gleich mit.
- **Schon eingetragen:** Steht beim Mitglied bereits eine Nummer, übernimmt die Website sie, sobald das Mitglied seine Seite öffnet.
- **Zuordnung gelöst oder gewechselt:** Die Nummer gehört dem Website-Konto (das Mitglied hat sie gewählt). Beim bisherigen
  Mitglied löscht die Website den Wert, beim neuen trägt sie ihn ein. Ist Schreiben aus, wartet das Löschen als Nachtrag; bis
  dahin zählt der alte Wert dort nicht mehr als vergeben.
- **Kein veralteter Stand:** Jede Zeile hat einen Zähler. Der Nachtrag schreibt immer den aktuellen Stand und meldet „steht in
  Dolibarr“ nur, wenn sich währenddessen nichts geändert hat - sonst schreibt er gleich noch einmal.

## Einnahmen und Ausgaben im Vorstands-Dashboard (#1694)

Das **Vorstands-Dashboard** (Admin → Übersicht) und der **Jahresbericht** (das PDF des Vereinsjahrs, nur mit
Vereinsverwaltung) zeigen Einnahmen und Ausgaben je Jahr. Die
Website liest dafür über Dolibarrs eigene REST-API die **Bewegungen aller Bankkonten**
(`GET /bankaccounts/{id}/lines`, eingeschränkt auf die fünf Jahre des Verlaufs) – nur lesen, nur Summen, keine
Einzelbuchung verlässt den Server.

- **Einrichten:** Der API-Benutzer der Website braucht in Dolibarr das Recht **„Bankkonten einsehen“** (Benutzer →
  Rechte → Banken). Dasselbe Recht nutzt schon der Zahlungs-QR-Code.
- **Gezählt** wird jede Bewegung nach ihrem Buchungstag: Zugang = Einnahme, Abgang = Ausgabe. Der **Eröffnungssaldo**
  (Art `SOLD`) zählt nicht. Im laufenden Jahr endet die Abfrage heute, vordatierte Buchungen fehlen noch. Konten in
  fremder Währung zählen nicht mit; ihre Zahl steht als Hinweis da.
- **Abfrage:** Der Filter nennt das Feld `dateo` ohne Tabellen-Kurznamen – bis Dolibarr 20 liest `getLines` die Tabelle
  `llx_bank` ohne Alias `t`, neuere Versionen mit; ohne Kurznamen geht beides.
- **Umbuchungen** zwischen zwei eigenen Konten zählen weder als Einnahme noch als Ausgabe. Dolibarr verknüpft beide Hälften
  einer Umbuchung (Art `banktransfert`). Die Website fragt diese Verknüpfung
  (`GET /bankaccounts/{id}/lines/{line_id}/links`) nur bei Paaren mit gleichem Tag und gleichem Betrag auf zwei Konten nach –
  ein zufälliges Paar (20 € bar in die Kassa, 20 € Abbuchung am Girokonto) zählt also normal. Scheitert die Nachfrage, gilt
  das Paar als Umbuchung. Kennt ein älteres Dolibarr den Endpunkt nicht (404) oder fehlt das Recht, fragt die Website
  nicht weiter nach, und alle Paare gelten als Umbuchung – lieber eine Bewegung zu wenig als dieselbe doppelt.
- **Abrufe:** Dashboard, Vorschau und PDF desselben Jahres rechnen einmal; das Ergebnis bleibt fünf Minuten im Speicher
  des Servers. Im Dashboard zählt nur neues Rechnen zur Grenze von 60 Abrufen je Stunde.
- **Fehlt etwas**, steht der Grund im Dashboard: Dolibarr nicht verbunden, Recht fehlt, kein Bankkonto oder Dolibarr
  antwortet nicht. Die übrigen Zahlen bleiben; im PDF fehlt dann der Abschnitt Einnahmen und Ausgaben.

## Was das Modul heute kann – und worauf gewartet wird

Die Seite *Dolibarr* zeigt es unter *Stand*. Die Website setzt nur voraus, was
das Modul ausliefert (festgehalten in `backend/tests/contracts/manifest.json`):

| Vorhanden und genutzt | Im Modul vorhanden, auf der Website noch nicht genutzt |
| --- | --- |
| Zusammenfassung je Mitglied mit Beitragsstand und Funktionen | Änderungsfeed mit Revisionen und Löschhinweisen (dolibarr-vereine#154, seit 0.8.0-beta; kommt mit #844) |
| Suche über E-Mail oder Nummer | |
| signierte Webhooks (dolibarr-vereine#155, seit 0.8.0-beta; Empfänger seit #1540) | |
| nur geänderte Mitglieder (`changed_since`) | Einlass über eine App (ab Vereine 1.7.0), Teilnahmen und Ehrungen (ab 1.8.0) – kommen mit Vereinsmodul 1.5 |
| Benachrichtigung bei Änderung (ohne Personendaten) | |
| Rechnungen mit PDF (Dolibarr II) | |
| Vereinsdaten, Vorstand, Statuten (Rechtliches II, ab Vereine 0.11) | |
| persönlicher Zugriff und Dokumente aus der Vereinsakte (ab Vereine 0.11) | |
| Vereinsakte über die Mitgliedsnummer statt Einladungscode, eigene Rechnungen über die Bindung, PDF-Prüfsummen (ab Vereine 1.4.0) | |
| Dokumente als Datei mit ETag und Fortsetzen (ab Vereine 1.3.0, #849) | |
| geheime Wahl auf Papier (ab Vereine 1.7.0, #882) | |
| Partner mit Logo und Banner für hellen und dunklen Hintergrund (ab Vereine 1.9.0, #880) | |

Solange die Website den Änderungsfeed nicht liest, bemerkt sie ein **gelöschtes** Mitglied erst beim
täglichen vollständigen Lauf – und liest vor dem Austragen jedes fehlende Mitglied einzeln nach.

## Für die Entwicklung

- Ein Adapter für alles: `backend/services/dolibarr_client.py` (feste Wege,
  nur https, maskierte Fehler, Wiederholen nur beim Lesen). Zuordnungen in
  `dolibarr_links.py`, Übernahme in `dolibarr_sync.py`, Rechte in
  `dolibarr_policy.py`, Routen in `routes/dolibarr_routes.py`.
- **Vertragstests:** `backend/tests/contracts/vereine-openapi.json` ist die
  API-Beschreibung des Moduls; das Test-Dolibarr (`tests/dolibarr_fake.py`)
  prüft jede seiner Antworten dagegen. Das Modul prüft seine echten Antworten
  in Dolibarr 22, 23 und 24 gegen dieselbe Datei. Bei einer neuen Modulversion:
  Datei und `manifest.json` ersetzen, Tests laufen lassen. Festgehalten ist
  Vereine **1.4.0** (Tag `v1.4.0`, Commit `a249918`).
- Keine produktiven Schlüssel oder Personendaten in Tests; nie gegen die
  Produktion testen.
