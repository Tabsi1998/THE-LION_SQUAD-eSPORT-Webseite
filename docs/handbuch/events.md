# Events – Handbuch

Alles rund um Vereinsabende, LAN-Partys, Messen und Co.: wie ihr ein Event anlegt (auch über mehrere Tage und Orte), Turniere
und Fast Laps darunter hängt, die Anmeldung steuert, den Kalender füllt und nach dem Event Rückblick, Fotos und Newsletter
bedient. Turniere und Fast Laps selbst stehen in ihren eigenen Kapiteln ([Turniere](turniere.md), [Fast Lap](fastlap.md)); hier
steht, was das **Event** darum herum tut.

**Wo im Admin:**

- **Admin → eSports → Events** (`/admin/events`) – die Liste mit Suche und Filtern, **Neues Event**, je Zeile **Anm.**, **Rückblick**, **Bearbeiten**
- **Anmeldungen & Einlass** (`/events/<name>/leitung`) – die Arbeitsseite für die Anmeldungen eines Events: Suche, „noch nicht da“,
  Einchecken, Nachrücken, Nachricht an alle, Drucken. Erreichbar über **Anm.** in der Liste und auf der Event-Seite.
- **Admin → eSports → Events → Neues Event** bzw. **Bearbeiten** (`/admin/events/new`, `/admin/events/<id>`) – das Formular mit allem unten
- **Admin → Content → Galerie** – Alben und eingesandte Fotos, siehe [Inhalte](inhalte.md)

Wer das sieht: der Bereich **Turnierleitung**. Den Newsletter zu einem Event verschickt, wer das Event bearbeiten darf; ein zweites
Mal senden nur Redaktion und System.

Öffentlich: **/events** (Liste), **/events/<name>** (das einzelne Event), **/calendar** (Kalender mit Abo), mit Konto
**/calendar/mine** („Mein Kalender“ mit persönlichem Abo).

---

## Inhalt

1. [Überblick: was alles geht](#1-überblick-was-alles-geht)
2. [Einrichten Schritt für Schritt](#2-einrichten-schritt-für-schritt)
3. [Die Funktionen einzeln](#3-die-funktionen-einzeln)
4. [Wenn etwas nicht klappt](#4-wenn-etwas-nicht-klappt)
5. [Häufige Fragen](#5-häufige-fragen)

---

## 1. Überblick: was alles geht

| Funktion | Was passiert | Einstellen unter |
| --- | --- | --- |
| **Event anlegen** | Name, Typ, Zeiten, Ort, Bild, Beschreibung; startet als Entwurf | Events → Neues Event |
| **Mehrere Tage** | Jeder Tag mit eigenem Beginn, Ende, Einlass, Titel und Ort | Formular, Kasten „Zeiten und Plätze“ |
| **Mehrere Standorte** | Treffpunkt, Halle, Lokal – je mit Adresse, Zeiten und Karte | Formular, Kasten „Ort und Veranstalter“ |
| **Eintritt beim fremden Veranstalter** | Bei Events anderer Veranstalter: Eintritt frei, kostenpflichtig (Preis als Text) oder noch nicht bekannt, Ticket-Link zum Shop des Veranstalters | Formular, Kasten „Ort und Veranstalter“ (ohne Haken „Event von uns“) |
| **Plan A, B, C je Standort** | Ausweichorte je Standort, Abstimmung je Standort; Leitung sagt Pläne oder Standorte ab oder legt fest, die Event-Zeit rückt nach, Nachricht mit Vorschau | Formular, Kasten „Ort und Veranstalter“ |
| **Komme nur zu …** | Bei der Anmeldung einzelne Standorte abwählen; Zählung je Standort für die Leitung | Event-Seite, Anmeldung |
| **Abstimmungen** | Angemeldete stimmen ab, etwa Rodelbahn A/B/C oder Garage/Garten; Frist und Ergebnis einstellbar; Live-Abstimmung am Event-Abend mit TV-Balken und Abzeichen (#1670) | Formular, Abschnitt „Abstimmungen“ |
| **Getränke-Strichliste** | Getränke aus Dolibarr, Striche am Handy oder am Terminal, Summen und „bezahlt“ vor Ort | Formular, Abschnitt „Getränke-Strichliste“ |
| **Event als Klammer** | Turniere und Fast Laps gehören zum Event und stehen in seiner Karte | Formular, Kasten „Programm“ → „+ Turnier in diesem Event“ (3.4) |
| **Umbenennen** | Neuer Name → neue Adresse, die alte leitet weiter | Formular, Kasten „Das Event“ (3.1) |
| **Helfer** | Turnier-Helfer (Rechte), Dienstplan am Event (Einteilung mit Uhrzeit), alte Schichten aus Dolibarr – drei getrennte Dinge | 3.16 |
| **Unter-Event** | Ein vereinsinternes Event hängt an einem öffentlichen, etwa die LAN nach der Messe; „Dazu gehört“ nur für alle, die es sehen dürfen (3.15) | Formular, Kasten „Gehört zu Event“ |
| **Anmeldung** | Plätze, Begleitpersonen, Warteliste, Frist, optional Kosten | Formular, Kasten „Anmeldung“ |
| **Begleitpersonen mit Namen** | Wer mitkommt, steht mit Namen in der Anmeldung; persönlicher Link zum Event, Stimme bei Abstimmungen | Event-Seite, Kasten „Dein Event“ (3.5) |
| **Mindestanzahl** | Findet nur statt, wenn bis zu einer Frist genug dabei sind; sonst Hinweis an die Turnierleitung, nie von selbst abgesagt | Formular, Kasten „Anmeldung“ |
| **Spielst du auch mit?** | Nach der Event-Anmeldung gleich für die Turniere des Events anmelden | von selbst, sobald das Event Turniere hat |
| **Kosten** | Kostenbeitrag je Person oder Anmeldung, Rechnung über Dolibarr | Formular, Kasten „Anmeldung“ (Bereich Finanzen) |
| **Kalender und Abo** | Monatsansicht, „In den Kalender“, Abo-Link für alle Termine, persönlicher Link | `/calendar`, Knopf am Event |
| **Nur meine** | Filter auf Events, Turniere und Fast Laps, bei denen jemand selbst dabei ist | Events-Liste und Kalender |
| **Rückblick** | Nach dem Event: Sieger, Zahlen, Bericht, „Du warst dabei“ | von selbst; Bericht über „Rückblick“ in der Liste |
| **Freunde beim Event** | Wer von den eigenen Freunden angemeldet ist | von selbst, jede Person steuert es im Profil |
| **Fotos** | Album am Event, Hinweis „Die Fotos sind da“, Einsendungen von Mitgliedern | Galerie, siehe [Inhalte](inhalte.md) |
| **Verteilen** | Newsletter, Meldung an Mitglieder oder Vorstand, Discord-Vorschau | Formular, rechts der Kasten „Verteilen“ |
| **Speziallinks** | Gezielt Zugang zu einem gesperrten oder internen Event geben | Formular, rechts, nur bei einem gespeicherten Event |
| **Rückmeldungen** | Was die Teilnehmenden nach dem Event sagen – ohne Namen | Formular, ganz unten |

---

## 2. Einrichten Schritt für Schritt

1. **Event anlegen:** Admin → eSports → Events → **Neues Event**. **Name** eintragen, der **Slug** (die Adresse) entsteht daraus.
   Das genügt zum Speichern; das Event startet als **Entwurf** und ist nicht öffentlich (3.1).
2. **Zeiten und Ort:** Start, Ende und Einlass setzen, den Ort eintragen. Geht das Event über mehrere Tage oder Orte, die
   Schalter dafür nutzen (3.2, 3.3).
3. **Bild und Text:** Kopfbild, Beschreibung, bis zu sechs Highlights und die Liste „Mitbringen“ (3.1).
4. **Turniere dazuhängen:** Das Event einmal speichern, dann im Kasten **Programm** unter „Turniere und Fast Laps“ **+ Turnier in
   diesem Event** bzw. **+ Fast Lap** tippen oder unter **Bestehendes hinzufügen …** ein vorhandenes wählen (3.4).
5. **Anmeldung festlegen:** Haken **Registrierung/Anmeldung für dieses Event anzeigen**, Frist, Plätze, Begleitpersonen (3.5).
6. **Sichtbarkeit und Status:** rechts **Sichtbarkeit** wählen und den Status von **Entwurf** auf **Angekündigt** stellen (3.1).
7. **Speichern** und die öffentliche Seite ansehen: **/events/<name>**. Beim Veröffentlichen geht der Newsletter von selbst hinaus
   (3.9).
8. **Testen:** Mit einem Test-Konto anmelden, stornieren, den Kalender-Knopf ausprobieren.

---

## 3. Die Funktionen einzeln

### 3.1 Event anlegen und veröffentlichen

**Admin → eSports → Events → Neues Event.** Die Seite hat links die Kästen (**Das Event**, **Gehört zu Event**, **Fakten-Kasten und
Highlights**, **Ort und Veranstalter**, **Anmeldung**, **Abstimmungen**, **Getränke-Strichliste**, **Programm**, **Live-Stream
(optional)**, **Darstellung und Sponsoren**, **Rückmeldungen**), rechts **Veröffentlichung**, **Zeiten und Plätze**, **Dienstplan**,
**Verteilen**, die Vorschau beim Teilen und die Speziallinks. Abstimmungen, Strichliste, Dienstplan, Speziallinks, Rückmeldungen und
die Turniere im Programm gibt es erst, wenn das Event gespeichert ist. Beim Anlegen heißt die Auswahl rechts **Veröffentlichung** statt **Status**.

- **Das Event:** **Name**, **Slug**, **Beschreibung** (Markdown; HTML wird nicht roh gezeigt), **Kopfbild (Banner)**.
  Beim Anlegen entsteht der Slug aus dem Namen.
- **Umbenennen:** Ändert ihr den **Namen** eines gespeicherten Events, baut der Server beim Speichern den **Slug** neu aus dem Namen –
  auch wenn er vorher von Hand gesetzt war. Die **alte Adresse leitet weiter**: Links aus Newsletter, Discord, Kalender und Suchmaschinen
  führen auf das umbenannte Event, auch nach mehrmaligem Umbenennen; zurück auf einen alten Namen gibt keine Schleife. Die Link-Vorschau
  (WhatsApp, Suchmaschinen) nennt bei öffentlichen, veröffentlichten Events gleich die neue Adresse. Eine eigene Adresse: im selben
  Speichern auch den **Slug** ändern – der eingetragene gilt. Ist er schon von einem anderen Event belegt, hängt der Server eine Zahl an
  (`-2`). Bekommt später ein anderes Event den alten Namen, gehört ihm die alte Adresse, und die Weiterleitung endet dort. Bei News
  ([Inhalte 3.1](inhalte.md#31-news-schreiben)) und Turnieren ([Turniere](turniere.md)) ist es genauso.
  Beginnt die Beschreibung mit dem Titel, warnt das Formular, denn der Titel steht auf der Seite schon groß im Kopf – am besten
  die erste Zeile löschen. Gespeichert wird trotzdem.
- **Kopfbild zeigen als:** **Automatisch erkennen**, **Foto – füllt das Banner** oder **Logo – klein auf einer Fläche**. Bei Fotos
  klickt ihr ins Bild und setzt damit den **Fokuspunkt**, der beim Zuschneiden sichtbar bleibt. Dasselbe Bild steht auf der Karte
  in der Liste.
- **Fakten-Kasten und Highlights:** **Mitbringen** (eine Zeile je Punkt, höchstens acht) und bis zu **sechs Highlights** mit Symbol
  und kurzem Text (höchstens 60 Zeichen). Wann, Wo und Eintritt kommen aus den Feldern des Formulars (Eintritt bei fremden
  Veranstaltern siehe 3.3). Der Kasten steht oben
  auf der Event-Seite.
- **Typ:** Allgemein, Öffentliches Event, Vereinsabend, LAN-Party, Online Event, Messe / Expo stehen in der Auswahl; dazu gibt es
  noch Community-Abend, Grillabend, Mario Kart Event, F1 Event, Interner Termin, Sponsorenaktion und Turnier-Finals für schon
  bestehende Events.
- **Sichtbarkeit:** **Öffentlich**, **Nur registrierte Community**, **Nur Vereinsmitglieder** oder **Nur intern**. Wer das Event
  nicht sehen darf, bekommt „Dieses Event ist nicht öffentlich zugänglich“.
- **Status:** **Entwurf**, **Angekündigt**, **Check-in offen**, **Läuft**, **Pausiert**, **Beendet**, **Ergebnisse veröffentlicht**,
  **Archiviert**, **Abgesagt**. Für neue Events reichen **Entwurf** und **Angekündigt**: Ob die Anmeldung offen ist, ob das Event läuft
  und wann es beendet ist, rechnet die Seite aus den Datumsfeldern selbst. Darum stehen **Anmeldung offen** und **Anmeldung geschlossen**
  nicht zur Wahl (nur bei einem Event, das schon so steht). Früher schließen: **Anmeldung schließt** setzen. Von Hand wirken sofort
  Entwurf, Pausiert, Beendet, Ergebnisse veröffentlicht, Archiviert und Abgesagt; **Check-in offen** gilt bis zum Beginn.
- **Austragung** (rechts unter „Zeiten und Plätze“): **Vor Ort**, **Online** oder **Hybrid (vor Ort und online)**. Bei Online
  fehlen Einlass, Ort, Adresse und Karte – es gibt sie dort nicht.
- **Darstellung und Sponsoren:** **Teilnehmer öffentlich anzeigen**, **Event von uns** (nur dann zeigt
  das Event Sponsoren) und **Sponsoren beim Event anzeigen**. Eine eigene Sponsorenauswahl hat das Event nicht: Welche Sponsoren bei
  welchem Event erscheinen, legt die Redaktion beim Sponsor fest – Haken **Events**, dann **Bei allen Events** oder **Bei ausgewählten
  Events** ([Inhalte 3.6](inhalte.md#36-sponsoren-und-sponsor-werden)). Der Kasten **Event-Sponsoren** zeigt nur, wer gerade erscheint.
  Hat ein älteres Event noch eine eigene Auswahl, steht dort der Haken **Alte eigene Auswahl dieses Events aufheben – dann gilt, was
  beim Sponsor steht**. Dazu die Partner, die auf der Partnerseite unter „Gemeinsam“ stehen.
- **Vorschau beim Teilen:** Bei „Nur registrierte Community“ und „Nur Vereinsmitglieder“ erlaubt der Haken **Beim Teilen Titel und
  Bild zeigen**, dass WhatsApp & Co. mehr als eine neutrale Karte zeigen. Bei „Nur intern“ gibt es immer nur die neutrale Karte.
- **Live-Stream (optional):** Haken **Live Stream hinterlegt**, dann **Plattform** und **Stream URL / Channel**.
- **Absagen:** Status **Abgesagt** und speichern. Es öffnet sich das Blatt **Event absagen**: Es nennt die Zahl der Anmeldungen (samt
  Warteliste) und hat das Feld **Grund**. Der Grund ist freiwillig; nur bei einem Event mit **Mindestanzahl** (3.5) ist er Pflicht
  (mindestens 5 Zeichen). Steht ein Grund da, kommt er in die Benachrichtigung, die Mail und oben auf die Event-Seite; ohne Grund
  sehen Nachricht und Mail aus wie bisher. **Event absagen** im Blatt sagt ab. Danach gelten
  alle Anmeldungen als storniert, jede Person bekommt eine Benachrichtigung und – wenn sie Mails zu Turnier-Updates zulässt –
  die Mail „Event abgesagt“ (je Absage und Person nur einmal; Text unter E-Mail → E-Mail-Vorlagen). Offene und fehlgeschlagene Rechnungsaufträge werden storniert; eine
  schon gestellte Rechnung kommt als Prüffall in die Finanzübersicht. Die Event-Seite zeigt **Event abgesagt** statt der
  Anmeldung; in der öffentlichen Liste bleibt das Event bis zum Termin unter **Kommend** stehen, gedämpft und mit dem Kennzeichen **Abgesagt**
  (die Startseite zeigt es nicht mehr). Die Zahl zählt alle bestehenden Anmeldungen, auch wenn die Anmeldung inzwischen ausgeschaltet ist. Wird die Absage
  zurückgenommen, bleiben die Anmeldungen storniert. Solange die Absage steht, lässt sich unter **Anmeldungen & Einlass** niemand wieder
  aktivieren oder einchecken. Wird die Absage zurückgenommen, fällt der Grund weg.
- **Termin oder Ort ändern:** Gibt es Anmeldungen, fragt das Formular beim Speichern **Angemeldete informieren?**.
  **Informieren** schickt allen (samt Warteliste) den neuen Termin und Ort, **Ohne Nachricht speichern** nur das Formular. Turniere und Fast
  Laps bleiben auf ihrem Tag: Liegen sie danach außerhalb des Events, sagt das Speichern das, und im Programm steht bei ihnen **Liegt außerhalb
  des Events – Tag prüfen**.
- **Löschen:** in der Liste das Papierkorb-Symbol. Gelöscht wird endgültig und nur, wenn nichts mehr daran hängt: keine
  Anmeldung (sonst zuerst absagen), keine gestellte Rechnung (dann archivieren) und kein verknüpftes Turnier mit Anmeldungen.
  Turniere, Fast Laps und Alben bleiben, sind danach aber keinem Event mehr zugeordnet. Das Löschen steht im Protokoll.

Die **Liste** hat Suche, Filter für Status, Typ und Sichtbarkeit, die Zahl der Plätze (bei wartenden Personen auch die Warteliste und was frei
ist) und einen **CSV**-Export der gefilterten Zeilen. Sie lädt die neuesten 100 Events; **Weitere laden** holt die nächsten. Suche und Filter
gelten für die geladenen.

**Als Vorlage kopieren (#1658):** In der Liste kopiert der Knopf mit den zwei Blättern (am Handy „Als Vorlage kopieren“) ein
Event als **Entwurf**. Gefragt werden nur **Name** und **Beginn** – vorgeschlagen ist derselbe Wochentag ein Jahr später. Alle
anderen Zeiten (Ende, Einlass, Anmeldefenster, die Tage eines mehrtägigen Events) wandern um denselben Abstand mit; Orte,
Programm, Highlights und Anzeige kommen mit. Mit **Mit seinen Turnieren und Fast Laps** (Vorgabe an) entstehen auch diese als
Entwürfe im neuen Event, gleich verschoben – Turniere wie unter „Aus Vorlage“ ([Turniere 2.1](turniere.md#21-das-turnier-anlegen)),
Liga-Staffeln nicht. Nie übernommen: Anmeldungen, Teilnehmer, Ergebnisse, Zugangs-Links und das **Startgeld**.

### 3.2 Mehrtägige Events

Im Kasten **Zeiten und Plätze** der Schalter **Mehrere Tage mit eigenen Zeiten**. Er ersetzt die Felder Start, Ende und Einlass:
Beginn und Ende des Events ergeben sich aus dem ersten und letzten Tag.

- Je Tag: **Datum**, **Beginn**, **Ende**, **Einlass**, **Titel (optional)** und, wenn es Standorte gibt, der **Standort**
  (sonst gilt der Hauptort). Tage lassen sich verschieben und entfernen; **+ Tag** legt den nächsten an.
- Mindestens **zwei** Tage, jeder Tag nur einmal, Beginn und Ende nicht gleich, der Einlass nicht nach dem Beginn. Sonst steht der
  Fehler direkt unter den Tagen.
- Zeiten sind Wiener Uhrzeiten. Endet ein Tag nach Mitternacht, tragt ihr die Endzeit einfach ein (zum Beispiel 02:00); sie zählt
  zum nächsten Morgen.
- Folge: Das Event gilt nur **innerhalb der Tageszeiten** als „Läuft“, dazwischen steht der nächste Tag mit seinem Beginn da.
  Kalender und Discord bekommen je Tag einen Termin.
- Ausschalten: Der Schalter geht wieder aus, Start, Ende und Einlass kommen aus dem ersten und letzten Tag zurück ins Formular.

### 3.3 Mehrere Standorte

Im Kasten **Ort und Veranstalter** der Knopf **+ Standort**. Mit einem Ort reichen die Felder darüber (Veranstaltungsort, Adresse,
PLZ, Stadt, Land).

- Je Standort: **Veranstaltungsort (Name, optional)**, **Adresse**, **PLZ**, **Stadt**, **Land**, **Plätze (Hinweis)**, **Start**,
  **Ende**, **Einlass** und ein **Hinweis**. Ohne eigene Zeit gilt die des Events.
- Der **erste Standort**, der stattfindet, ist der Hauptort und steht in Listen und in der App.
- Die **Anmeldung gilt für das ganze Event**. „Plätze“ je Standort ist nur ein Hinweis, kein Limit.
- **Komme nur zu …** (#2636): Bei mindestens zwei Standorten fragt die Anmeldung „Wo bist du dabei?“ – alle sind angehakt, wer nur zur
  Party kommt, nimmt den Haken beim Rodeln weg. Einer bleibt immer. Begleitpersonen folgen der Auswahl. Ändern geht unter **Anmeldung
  ändern** bis zum Beginn. Über die Pläne eines Standorts stimmt nur ab, wer dort dabei ist. In der Teilnehmerliste der Leitung steht die
  Auswahl bei der Anmeldung, beim Standort die Zahl.
- Die Event-Seite zeigt „n Standorte“ und je Standort eine Karte mit Zeiten und Landkarte.
- Weiter: **Veranstalter**, **Veranstalter-Link**, **Kontakt** und der Haken **Karte anzeigen**.

**Eintritt beim fremden Veranstalter (#1689).** Ist der Haken **Event von uns** (Kasten „Darstellung und Sponsoren“) aus, machen
Tickets und Preise der Veranstalter. Dann stehen unter **Veranstalter** die Felder:

- **Eintritt beim Veranstalter:** **noch nicht bekannt** (Vorgabe), **Eintritt frei** oder **kostenpflichtig**.
- **Preisangabe** (nur kostenpflichtig, höchstens 80 Zeichen): kurzer Text in Euro, etwa „ab 12 €“ oder „Tageskarte 15 €, Wochenende 25 €“.
- **Ticket-Link** (optional): der Shop des Veranstalters, nur `https://…`.
- **Hinweis zum Eintritt** (optional, höchstens 120 Zeichen): etwa „Kinder bis 6 frei“.

Der Fakten-Kasten zeigt bei **Eintritt** die Angabe mit „Tickets beim Veranstalter“ und den Knopf **Tickets kaufen** (bei freiem
Eintritt **Ticket holen**), der den Shop in einem neuen Tab öffnet – in der App im Browser. Die Karte in der Event-Liste zeigt
„Eintritt ab 12 €“ bzw. „Eintritt frei“, Google bekommt Preis und Ticket-Link in den strukturierten Daten. Ein fremdes Event ohne
Angabe zeigt „noch nicht bekannt“, nie „frei“. Eigene Events nehmen den Preis weiter aus der Abrechnung (Kosten und Bezahlen).

**Pläne A, B, C je Standort (#2636).** Hängt ein Standort vom Wetter ab (Schnee, Regen), bekommt er Pläne – die anderen Standorte
bleiben fix. Beispiel Silvester: **Rodeln** mit Plan A, B und C (es wird abgestimmt), danach die **Silvesterparty im Vereinsheim** (fix).
Auch ein einzelner Standort mit Plänen geht.

- **Anlegen:** Im Kasten **Ort und Veranstalter** bei einem Standort den Umschalter **Ort** von **Fix** auf **Pläne A, B, C** stellen.
  Plan A übernimmt, was am Standort schon eingetragen war; **+ Plan C** legt den nächsten an (zwei bis fünf Pläne). Ohne Standortliste
  macht **Ausweichort hinterlegen (Plan B)** aus dem eingetragenen Ort den Standort 1 mit Plan A und B.
- **Je Plan:** **Ort oder Treffpunkt (Name)**, **Adresse**, **PLZ**, **Stadt**, **Land**, **Hinweis** – Name oder Adresse muss sein.
  Die Zeit kommt vom Standort; unter **Eigene Uhrzeit** bekommt ein Plan eigene Zeiten (Start, Ende, Einlass), etwa weil die Bahn weiter
  weg ist. Der Standort selbst braucht mit Plänen nur einen **Namen** („Rodeln“) und seine Zeiten.
- **Eigener Beginn je Standort:** Hat ein Event mehrere Standorte und einer davon Pläne, braucht jeder Standort mindestens einen eigenen
  **Start** – sonst kann die Zeit des Events nicht nachrücken. Die Maske sagt es beim Speichern („Party: Bei mehreren Standorten mit
  Plänen braucht jeder Standort einen eigenen Beginn“), auch bei älteren Events, sobald ihr sie öffnet.
- **Was gilt:** der festgelegte Plan, sonst der erste offene – auf der Seite dann mit „noch offen“. Ohne Eingriff der Leitung entscheidet
  die Abstimmung über die Pläne (3.13): Endet sie mit einem klaren Sieger, ist er festgelegt („abgestimmt“). Ändert das Zeit oder Ort des
  Events (etwa Plan C mit eigener Uhrzeit), bekommen die, die zu diesem Standort kommen, automatisch eine Nachricht, etwa „Abgestimmt:
  Rodeln findet als Plan C statt – Rodelbahn Kühtai, ab Do 31. Dezember · 15:00.“ Bleiben Zeit und Ort gleich, reicht das Ergebnis bei
  der Abstimmung. Bei Gleichstand oder ohne Stimmen bleibt der Standort offen, bis ihr festlegt.
- **Leitung geht vor** – die Knöpfe wirken sofort (nur bei gespeicherten Standorten und ohne ungespeicherte Änderungen, sonst steht
  „Erst speichern, dann absagen oder festlegen“):
  - **Absagen** (beim Plan, mit **Grund**): Der Plan ist durchgestrichen und nicht mehr wählbar. Wer ihn gewählt hat, bekommt eine
    Nachricht „Bitte neu abstimmen“; bei mehreren Antworten fällt nur dieser Plan aus der Stimme, der Rest bleibt. Gewertet wird nur
    unter den übrigen Plänen. War es der Plan, den die Abstimmung entschieden hatte, gilt der nächstbeste offene nach ihrem Ergebnis
    (mit Nachricht); gibt es keinen klaren, ist der Standort offen und die Vorschau sagt „bitte Plan festlegen“. Eine Nachricht geht nur
    an die, die zu diesem Standort kommen. **Absage zurücknehmen** macht den Plan wieder möglich (die gelöschten Stimmen kommen nicht
    zurück).
  - **Festlegen** (beim Plan): überstimmt die Abstimmung und beendet sie. Das Ergebnis bleibt sichtbar. Auf den schon festgelegten Plan
    geht es nicht noch einmal; eine neue Abstimmung über einen festgelegten Standort auch nicht.
  - **Standort absagen** (mit **Grund**): Der Standort fällt weg. **Findet doch statt** nimmt das zurück – hatte die Abstimmung einen
    Sieger, gilt er wieder; sonst sagt die Vorschau „Die Abstimmung ist beendet – bitte danach einen Plan festlegen“.
  - Sind **alle Pläne** eines Standorts abgesagt, fällt er ebenfalls weg; **Absage zurücknehmen** bei einem Plan holt ihn dann zurück
    (einen Standort, den ihr selbst abgesagt habt, nur **Findet doch statt**). Der letzte Standort lässt sich nicht absagen – dann bitte
    das ganze Event absagen.
- **Wer nur zu einem Teil kommt:** Fällt ein Standort weg, zu dem jemand als einzigem kommen wollte („komme nur zur Party“), bleibt
  seine Auswahl, wie sie ist. Die Vorschau zählt diese Personen („2 Personen kommen nur zu diesem Standort“), und ihre Nachricht hat einen
  eigenen Satz: „Der Teil, zu dem du kommen wolltest, fällt aus. Kommst du trotzdem zu …? Sonst melde dich bitte auf der Event-Seite ab.“
- **Mindestanzahl (3.5):** Rückt der Beginn so weit vor, dass die Frist der Mindestanzahl nicht mehr mindestens eine Stunde davor liegt,
  zeigt die Vorschau es und der Knopf bleibt gesperrt – erst die Frist früher setzen.
- **Die Maske bei nachgerückter Zeit:** Unter **Zeiten und Plätze** steht dann „Die Zeit ergibt sich gerade aus den Standorten (Rodeln
  abgesagt) … Geplant war …“, und die Felder heißen **Geplanter Start** usw. Was ihr dort ändert, ist die geplante Zeit – sie gilt
  wieder, wenn alle Standorte stattfinden.
- **Die Zeit rückt nach:** Fällt ein Standort weg oder hat der geltende Plan eigene Zeiten, leiten sich Beginn (frühester Standort),
  Ende (spätester) und Einlass (des ersten Standorts) aus den übrigen Standorten ab – überall gleich: Event-Seite, Countdown,
  Fakten-Kasten, Liste, Kalender, ICS-Datei und Abo, Erinnerungen, TV, Mails, Discord und App. Der erste Standort, der stattfindet,
  steht mit seinem Plan in Listen und Kalender. Kommt alles zurück, gilt wieder die geplante Zeit. Auch ein neuer Einlass zählt als
  Zeitänderung. **Mehrtägige Events (3.2) bleiben, wie sie sind:** Ihre Zeit kommt weiter aus den Tagen, ein abgesagter Standort ändert
  sie nicht – nur ein Tag, der an einem abgesagten Standort liegt, verschwindet aus Kalender und ICS.
- **Nachricht mit Vorschau:** Jeder Knopf öffnet ein Blatt: erst der Grund, dann was sich ändert („Neuer Beginn: …“) und der
  vorgeschlagene Text, etwa „Rodeln fällt aus: zu wenig Schnee. Wir starten am Do 31. Dez · 19:00 – Silvesterparty, Dorfstraße 1“. Ihr
  passt ihn an. Fällt ein Standort weg oder ändert sich die Zeit, bekommen die Angemeldeten (samt Warteliste) **immer** diese Nachricht;
  sonst fragt das Blatt **Angemeldete informieren**. Bei den Plänen eines Standorts (absagen, festlegen) erfahren es nur die, die zu
  diesem Standort kommen. Mit **Grund ändern** geht es nach der Vorschau zurück zum Grund. Bei Entwurf, Archiviert und Abgesagt geht keine
  Nachricht hinaus.
- **Teilnehmer je Standort:** Beim Standort steht, wie viele Personen kommen (samt Begleitung, Warteliste extra).
- **Gleichzeitig:** Sagt ihr einen Plan ab, während jemand dafür stimmt, gilt eines von beiden zuerst: Die Stimme fällt mit Nachricht
  weg, oder die Person liest „Dieser Plan ist abgesagt“. Ändern zwei aus der Leitung gleichzeitig etwas an verschiedenen Standorten,
  gehen beide durch, jede mit eigener Nachricht. Hat sich seit eurer Vorschau etwas geändert, kommt „Inzwischen hat jemand an den
  Standorten etwas geändert – bitte neu laden“. Wer mit einer alten Maske speichert, überschreibt Absagen nicht.
- Über die Pläne läuft eine Abstimmung: Dann lässt sich ein Plan darin nicht entfernen – absagen statt entfernen.
- Protokoll: `event.site` (Aktion, Standort, Plan, Grund, wie viele informiert, wie viele Stimmen weggefallen).

**Ältere Events mit Plänen fürs ganze Event (#2613).** Events, die vor #2636 Pläne ohne Standortliste bekommen haben, laufen unverändert
weiter: Die Pläne ersetzen dort die Ortsfelder, und es wird umgeschaltet statt festgelegt:

- **Speichern**, dann steht bei jedem anderen Plan **Auf Plan B umschalten**. Ein Klick genügt. Gibt es Anmeldungen, kommt die bekannte
  Frage **Angemeldete informieren?**: **Informieren** schickt allen (samt Warteliste) genau eine Nachricht mit dem neuen Ort und dem
  Hinweis, **Ohne Nachricht umschalten** schaltet nur um. Bei Entwurf, Archiviert und Abgesagt geht nie eine Nachricht hinaus.
- Danach gilt der neue Plan überall: Event-Seite (oben **Plan B aktiv** mit Ort und Hinweis, unter „Infos“ alle Pläne), Fakten-Kasten,
  Liste, Kalender (**Plan B aktiv** beim Termin), ICS-Datei und Abo (Ort und „Plan B aktiv“ in der Beschreibung), Erinnerungen und App.
- Unter den Plänen steht **Umgeschaltet**: wann, von welchem auf welchen Plan, wer und wie viele informiert wurden. Dasselbe steht im
  Protokoll (`event.place_plan`).
- Schalten zwei aus der Leitung gleichzeitig um, zählt das erste. Auf denselben Plan geht keine zweite Nachricht hinaus; auf einen anderen
  bekommt der zweite „Inzwischen ist Plan B aktiv – bitte die Seite neu laden“.
- Ändert ihr beim Speichern den Plan, der gerade gilt (zum Beispiel seine Adresse), fragt das Formular wie beim Verschieben, ob die
  Angemeldeten es erfahren sollen. Ein Plan, der gerade gilt, lässt sich nicht einzeln entfernen – erst umschalten.
- Hat jemand anderer umgeschaltet, während ihr die Maske offen hattet, speichert sie nicht über den neuen Plan drüber: Beim Ort steht
  **Inzwischen wurde umgeschaltet – bitte neu laden**, mit **Neu laden**. Eure Änderungen am Ort sind dann nicht gespeichert.
- **Ausweichorte entfernen** (oben im Kasten, mit Rückfrage): Danach gibt es nur noch einen Ort – den Plan, der gerade gilt. Er steht wieder
  in den normalen Ortsfeldern; wirksam mit **Speichern**.
- Ein entfernter Plan kommt nicht als neuer Plan mit derselben Kennung zurück. Eine Abstimmung über die Pläne kann so nie auf einen Ort
  zeigen, über den gar nicht abgestimmt wurde.
- Ändert jemand nur die Ortsfelder (über die Schnittstelle oder den Inhalte-Helfer), ändert sich der Plan, der gerade gilt, mit. Ort und
  aktiver Plan stehen nie auseinander.

### 3.4 Event als Klammer: Turniere und Fast Laps

Ein Event ist die Klammer um seine Turniere und Fast Laps. Zugeordnet wird **nur im Event**, im Kasten **Programm** (sobald das
Event gespeichert ist). Haken für Turniere gibt es dort nicht:

- **Programm / Tagesablauf:** der Text des Programms (Markdown, zum Beispiel „17:00 Einlass“), dazu Karten für Turniere und Fast Laps.
- **Turniere und Fast Laps:** die Liste von allem, was zum Event gehört, je mit Tag. **Ins Programm** setzt die Karte in den Text des
  Programms, **Lösen** (mit Rückfrage) nimmt es aus dem Event – Turnier bzw. Fast Lap bleiben bestehen. Liegt eines nicht im Zeitraum
  des Events, steht **Liegt außerhalb des Events – Tag prüfen** dabei.
- **+ Turnier in diesem Event** bzw. **+ Fast Lap** legt neu an; das Neue übernimmt Ort, Tag, Partner und Discord-Einstellungen vom
  Event, und der Tag muss im Event liegen.
- **Bestehendes hinzufügen …** hängt ein vorhandenes Turnier oder eine Fast Lap an. Ein Turnier gehört zu höchstens einem Event.
- Im Turnier bzw. in der Fast Lap selbst lässt sich das Event nicht wählen: Dort steht nur „Gehört zu … – ändern im Event“ (siehe
  [Turniere](turniere.md), [Fast Lap](fastlap.md)). Der Server lehnt eine Änderung des Events von dort ab.

Was die Besucher davon sehen:

- **Events-Liste (`/events`):** Eine Karte für das Event; darin aufklappbar jedes Turnier und jede Fast Lap mit Tag, Uhrzeit und
  Spielart. Turniere und Fast Laps ohne Event stehen einzeln daneben.
- **Filterzeile:** **Alle**, **Events**, **Turniere**, **Fast Laps**. Dazu **Kommende** und **Vergangene**, der Typ und der Link
  zum Kalender.
- **Turniere im Event** oder **Zusätzlich einzeln:** Bei „Zusätzlich einzeln“ steht jedes Turnier auch als eigene Karte da.
  Die Wahl merkt sich das Gerät.
- **Event-Seite:** Abschnitt **Was läuft beim Event** mit allen Turnieren und Fast Laps; der Reiter **Live** zeigt den laufenden Stand (solange das Event nicht vorbei ist).
  Für die Turnierleitung gibt es dazu **Display** (die Hallen-Tafel, siehe [TV und Beamer](tv.md)).
- **Anmeldung nur mit Event-Anmeldung:** Ein Turnier kann verlangen, dass die Person zuerst beim Event angemeldet ist (Turnierformular,
  siehe [Turniere](turniere.md)).

### 3.5 Anmeldung, Warteliste und Stornieren

Im Kasten **Anmeldung** den Haken **Registrierung/Anmeldung für dieses Event anzeigen** setzen. Dann stehen da:

- **Anmeldung öffnet** und **Anmeldung schließt** (beide leer: sofort offen). Dazu **Max. Teilnehmer** unter „Zeiten und Plätze“
  (leer = unbegrenzt, sonst mindestens 1).
- **Externer Anmeldelink:** Wer die Anmeldung woanders führt, trägt die Adresse ein; dann zeigt die Seite nur einen Knopf
  **Anmelden** dorthin, und Kosten, Warteliste und Discord entfallen. Auch **Max. Teilnehmer** und die Begleitpersonen sind dann
  ausgeblendet, die Liste zeigt **Extern** statt der Plätze und keinen Knopf **Anm.** – die Anmeldungen stehen ja woanders.
- **Begleitpersonen erlauben** und **Max. Begleitpersonen pro Anmeldung** (bis 20). Jede Begleitperson braucht einen Platz. Auf der
  Website stehen Begleitpersonen mit Namen in der Anmeldung (siehe **Begleitpersonen mit Namen** unten).
- **Anmeldung über Discord erlauben:** an ab Werk. Mit externem Link oder Begleitpersonen gilt sie nur auf der Website.
  Einrichtung im [Discord-Kapitel](discord.md).

**Was die Besucher erleben:**

1. Auf der Event-Seite zeigt der Fakten-Kasten **Anmelden** (ohne Konto: **Einloggen zum Anmelden**). Das Formular steht unter
   **Dein Event** mit Begleitpersonen, einem optionalen Hinweis und, bei Kosten, der Summe vor dem Absenden.
2. Ist das Event **voll** (oder reicht der Platz nur wegen der Begleitpersonen nicht), sagt das Formular das schon vorher: Der Knopf heißt
   **Auf die Warteliste** und nennt keinen Preis. Bezahlt wird erst beim Nachrücken. Die Warteliste rückt **nicht von selbst** nach,
   weil Plätze etwas kosten können: Die Leitung sieht den freien Platz und rückt per Knopf nach.
3. Danach steht da **Du bist dabei** (oder **Warteliste**) mit der Zahl der Plätze. Dazu kommt eine Nachricht in der Glocke und, wenn die
   Person Mails zu Turnier-Updates zulässt, die Mail **Event: Stand der Anmeldung** (siehe unten).
4. **Stornieren** (leiser Link, mit Rückfrage) geht **bis zum Beginn** des Events und **nicht nach dem Check-in**. Danach bittet die
   Seite, sich an die Turnierleitung zu wenden. Die Regel gilt gleich auf Website, App und Discord.
5. **Anmeldung ändern** (Website): Begleitpersonen und Hinweis lassen sich mit derselben Frist selbst ändern. Mehr
   Begleitpersonen brauchen freie Plätze. Bei Kosten rechnet der Beitrag neu, solange noch keine Rechnung erstellt ist;
   danach ändert die Begleitpersonen nur die Turnierleitung, der Hinweis geht weiter.
6. **Wer als angemeldet steht:** Bei **Teilnehmer öffentlich anzeigen** nennt die Event-Seite unter **Angemeldet** nur, wer einen Platz hat; die
   **Warteliste** steht getrennt darunter. Beide sind ein Raster mit Bild und Name wie die Teilnehmer eines Turniers (#2676). Das
   **Profilbild** folgt derselben Regel wie überall auf der Website (Turnier-Teilnehmer, Turnierbaum, Spielseite): Das eigene Bild
   siehst du immer, die Bilder anderer nur bei öffentlichem Profil. Wer sein Profil verbirgt oder gesperrt ist, steht mit den
   Anfangsbuchstaben da; das gilt auch in der Ansicht der Leitung. Ein gelöschtes Konto steht als **Gelöschter User** mit einem
   neutralen Personen-Symbol da, auch in der Teilnehmerliste eines Turniers. Über **Angemeldet** steht eine Zeile mit grünem Balken.
   Sie ist die **einzige Stelle** für diese Zahlen im Kasten **Dein Event** und steht auch, wenn die Liste nicht öffentlich ist. Sie
   trennt Anmeldungen (Personen, die sich angemeldet haben) und Plätze (samt Begleitung): vorher **6 Anmeldungen · 8 Plätze belegt ·
   22 frei** (oder **voll**; noch niemand: **Noch keine Anmeldung · 30 Plätze frei**), dazu **1 auf der Warteliste**. Die Karte in der
   Event-Liste sagt dasselbe kurz: **8/30 Plätze belegt** bzw. ohne Grenze **6 Anmeldungen**. Beim Einlass zählt die Zeile Personen
   samt Begleitung: **6 von 8 Personen da · 2 fehlen noch** (oder **8 Personen da · alle da**). Ob Einlass ist, entscheidet der Server: Das Event hat begonnen (läuft,
   Tagespause, Pause) oder ist im Check-in, **und** die Leitung hat mindestens eine Anmeldung eingelassen. Vor dem Beginn nie, auch
   wenn an der Tür schon jemand eingetragen ist; ein Event ohne Einlass (etwa online) bleibt bei den Anmeldungen. Website und App
   lesen dasselbe Feld. Beim Einlass trägt, wer da ist, ein grünes Häkchen am Bild, und nur wer noch fehlt, ein Schild
   **Fehlt noch**. Unter dem Namen steht **+2 Begleitung**. Begleitpersonen stehen dort nie mit Namen und haben kein eigenes Bild. Deine
   eigene Kachel trägt die Ecken und **Du**. Nach zwölf Kacheln steht **+N weitere**, ein Tipp zeigt alle.

**Begleitpersonen mit Namen** (#2615): Wer sich auf der Website anmeldet, trägt je Begleitperson eine Zeile ein – **Name** (Pflicht) und
**E-Mail** (freiwillig). Die Zahl der Plätze ergibt sich aus den Zeilen; Höchstzahl, freie Plätze, Warteliste und Preis gelten wie bisher.
Unter den Zeilen steht ein kurzer Hinweis, dass hier Daten anderer Personen weitergegeben werden.

- **Persönlicher Link:** Im Kasten **Dein Event** steht unter **Deine Begleitung** je Person **Link erstellen**. Der Link wird einmal gezeigt
  (zum Kopieren); ein neuer ersetzt den alten. Ist eine E-Mail-Adresse eingetragen, schickt **Per Mail schicken** den Link an die
  Begleitung – nur so, nie von selbst. Die Mail-Vorlage heißt **Event: Link für eine Begleitperson**.
- **Grenzen gegen Missbrauch:** Mails gehen nur, wenn die eigene E-Mail-Adresse bestätigt ist. Je Begleitung höchstens fünf Mails mit
  mindestens zehn Minuten dazwischen – auch mit einer neuen Adresse; je Konto höchstens zehn Mails und 30 Links am Tag. Nach dem Versand
  steht der Text der Mail nicht mehr in der Warteschlange (er enthielt den Link) – auch nicht, wenn sie fehlschlug oder der Versand aus
  war. Eine solche Mail lässt sich darum nicht „nochmal versuchen“: einfach einen neuen Link erzeugen. Gezählt wird nur, was wirklich
  entsteht; eine Mail zählt als Mail, nicht zusätzlich als Link.
- **Was die Begleitung sieht:** Mit dem Link öffnet sie genau dieses Event, auch wenn es sonst nur für Mitglieder oder die Community
  sichtbar ist – keine anderen Events, keine Turniere dahinter, und eine eigene Anmeldung öffnet der Link nicht. Sie liest **Du bist als
  Begleitung dabei** mit ihrem Namen und der Person, mit der sie kommt, aber nie die anderen Begleitungen. Nach dem Öffnen steht der Link
  nicht mehr in der Adresszeile (die Seite merkt ihn sich für diesen Tab).
- **Konto verknüpfen:** Hat die Begleitung ein Konto, tippt sie angemeldet **Mit meinem Konto verknüpfen**. Danach öffnet ihr Konto das
  Event auch ohne Link, und der Link gilt nur noch mit diesem Konto. Wer selbst angemeldet ist, kann nicht zusätzlich Begleitung sein, und
  ein Konto ist je Event nur einmal Begleitung.
- **Verknüpfung lösen:** Hat das falsche Konto den Link verknüpft (etwa weil er weitergegeben wurde), tippt die anmeldende Person unter
  **Deine Begleitung** auf **Verknüpfung lösen** – die Leitung kann das unter **Anmeldungen & Einlass** in den Details (**Lösen**). Das Konto
  sieht das Event danach nicht mehr, seine Stimme als Begleitung fällt weg; die Begleitung bekommt einen neuen Link. Auch **Neuen Link
  erstellen** fragt bei einer verknüpften Begleitung, ob die Verknüpfung gelöst werden soll.
- **Wann der Zugang endet:** wenn die Begleitung entfernt wird, wenn ein neuer Link erstellt wird und spätestens eine Woche nach dem Event.
  **Endgültig** endet er, wenn die anmeldende Person sich abmeldet, die Leitung die Anmeldung storniert oder auf „Nicht erschienen“ setzt
  und wenn das Event abgesagt wird: Holt die Leitung die Anmeldung zurück oder wird die Absage zurückgenommen, braucht die Begleitung einen
  neuen Link, und eine Verknüpfung mit einem Konto muss neu gemacht werden; auch ihre Stimmen sind dann gelöscht und kommen nicht
  zurück. Steht die Anmeldung auf der Warteliste, sieht die Begleitung das Event, stimmt aber nicht ab.
- **Ändern:** Unter **Anmeldung ändern** lassen sich Namen und Mail-Adressen berichtigen, Begleitpersonen dazunehmen (mit freien Plätzen)
  oder entfernen – dieselbe Frist wie beim Stornieren. Eine ältere Anmeldung ohne Namen (oder aus Discord und App) bleibt, wie sie ist;
  bekommt sie Namen, gilt ab dann die Liste. Mit Namen lässt sich nur noch die Liste ändern, nicht die Zahl allein.
- **Datenschutz:** Namen und Mail-Adressen sehen nur die Turnierleitung und die anmeldende Person selbst – nicht die öffentliche
  Teilnehmerliste, nicht der Kalender, nicht das Protokoll (dort stehen nur Kennungen und Zahlen). Sie gehen mit dem Event, mit dem Konto
  der anmeldenden Person (die Zahl der Plätze bleibt) und nach der Frist des Adminprotokolls, sobald das Event vorbei ist – jeweils samt
  den Kopien der Einladungsmails in Warteschlange und Versandlog; ebenso beim Entfernen einer Begleitung. In der Datenauskunft der
  anmeldenden Person stehen sie so, wie sie sie selbst sieht (ohne das Konto der Begleitung); eine Begleitung mit verknüpftem Konto findet
  ihren eigenen Eintrag in ihrer Auskunft.
- **Hinweis zu Daten Dritter:** Unter den Feldern steht ein kurzer Hinweis, dass hier Daten anderer Personen weitergegeben werden
  (freigegeben am 29.11.2026). Ein Haken zum Bestätigen ist nicht nötig.
- **Turniere** kennen keine eigenen Begleitpersonen: Begleitung läuft immer über das Event, zu dem das Turnier gehört.

**Nachrichten zur Anmeldung** (Glocke, Push, Discord nach Einstellung und die Mail **Event: Stand der Anmeldung**, wenn die Person Mails zu
Turnier-Updates zulässt):

| Was passiert | Nachricht |
| --- | --- |
| Selbst angemeldet (Website, App, Discord) | **Du bist dabei** – ohne Push, die Person sieht es schon |
| Event voll | **Warteliste** – ebenfalls ohne Push |
| Die Leitung rückt nach | **Nachgerückt**, bei Kosten mit dem Betrag |
| Die Leitung setzt auf **Storniert** oder **Nicht erschienen** | **Anmeldung storniert** bzw. **Nicht erschienen**, bei Kosten mit dem Satz zur Rechnung |
| Die Leitung holt jemanden zurück oder setzt auf die Warteliste | **Du bist wieder dabei** bzw. **Warteliste** |

Einchecken, **Rückgängig** und das eigene Abmelden schicken nichts. Personen ohne Konto (an der Tür eingetragen) erreicht keine Nachricht.

**Anmeldungen verwalten – Anmeldungen & Einlass:** In der Events-Liste führt der Knopf **Anm.** (nur bei Events mit Anmeldung) auf die
Seite **Anmeldungen & Einlass** (`/events/<name>/leitung`); auf der Event-Seite steht für die Turnierleitung derselbe Link. Es gibt nur
diese eine Liste der Anmeldungen.

- **Oben, fest beim Scrollen:** der Zähler **„84 von 120 da“** (Personen; darunter die Plätze mit Begleitpersonen), das Suchfeld und
  die Filter **Noch nicht da** (Start), **Da**, **Warteliste**, **Alle** – jeweils mit Anzahl.
- **An der Tür (Handy):** Namen tippen (Groß/klein und Umlaute egal, „zoe“ findet „Zoë“), dann **Da**. Der Zähler stimmt sofort, das
  Suchfeld ist wieder leer für den nächsten Namen. Unten und in der Zeile steht 10 Sekunden lang **Rückgängig**; danach ändert ihr den **Status** in den
  Details der Person.
- **1 Platz frei:** Ist ein Platz frei und jemand wartet, steht über der Liste **1 Platz frei · 2 auf der Warteliste** mit dem Namen, der als
  Nächstes dran ist, und **Zur Warteliste**. Die Warteliste steht in der Reihenfolge der Anmeldung.
- **Nachrücken:** Unter **Warteliste** der Knopf **Nachrücken**. Die Person bekommt Bescheid. Ist kein Platz frei, kommt „Kapazität wäre
  überschritten“.
- **Begleitpersonen mit Namen:** In der Zeile steht, wer mitkommt („+2 Begleitpersonen: …“) – für den Einlass auch beim Tür-Helfer. In den
  Details steht je Begleitung **Entfernen** (mit Rückfrage): Ihr Link endet, ihre Stimmen und Einladungsmails fallen weg, der Platz wird
  frei. Bringt jemand an der Tür eine Person mehr mit, trägt ihr sie unten mit Namen ein (**Dazu**) – solange die Höchstzahl reicht und Platz
  frei ist. Plätze und Preis rechnen dabei wie bei jeder Änderung der Begleitpersonen durch die Leitung. Die Zahl mit − und + gibt es bei
  Namen nicht, sie folgt der Liste. Ist eine Begleitung mit einem Konto verknüpft, steht **Lösen** daneben.
- **Details:** Ein Tipp auf den Namen zeigt Plätze, **Begleitpersonen** (mit − und +), die Notiz der Person, die **Interne Notiz** (für die
  Leitung, **Notiz speichern**; leer speichern löscht sie. Die Person sieht sie nicht in der Anmeldung, bei einer Datenauskunft wird sie aber
  mitgeliefert – schreibt also nur hinein, was sie lesen darf), die Mail-Adresse **gekürzt** (`p***@…`) und den **Status** zum Ändern:
  **Angemeldet**, **Da**, **Warteliste**, **Nicht erschienen**, **Storniert**. Am Handy klappen die Details unter der Zeile auf, auf Tablet
  quer und PC stehen sie rechts neben der Liste.
- **Da** (eingecheckt) heißt: die Person war da. Das bringt ihr einen Eintrag in der Jahreswertung, XP und kann Erfolge
  freischalten (siehe [Erfolge, Level und Jahreswertung](erfolge.md)). Wird **Da** zurückgenommen (auch durch **Storniert**, **Nicht erschienen**
  oder die Absage des Events), gehen Punkte und XP zurück – auch bei mehrfachem Hin und Her nie doppelt. Eine abgeschlossene Jahreswertung
  bleibt, wie sie ist; schon freigeschaltete Erfolge bleiben ebenfalls.
- **Storniert** oder **Nicht erschienen** fragt vorher nach und sagt, was folgt: Offene Rechnungsaufträge werden storniert, eine schon
  gestellte Rechnung kommt als Prüffall in die Finanzübersicht, die Person bekommt eine Nachricht.
- **Person an der Tür:** Jemand steht ohne Anmeldung da? Knopf **Person an der Tür**, Name eintragen (dazu Begleitpersonen, wenn erlaubt),
  **Eintragen**. Das geht ohne Konto und ohne Preis; die Person ist gleich **Da**, belegt einen Platz und steht im Protokoll. Ist das Event
  voll, sagt die Seite das: erst **Max. Teilnehmer** erhöhen oder eine Anmeldung stornieren. Eintragungen ohne Konto stehen nicht in der
  öffentlichen Teilnehmerliste, bekommen keine Nachricht, keine Punkte und keine Rückfrage „Wie war …?“. Ein Tipp auf den Namen zeigt
  **Name speichern** (bei einem Tippfehler) und **Eintrag löschen**. Ohne Konto gibt es keine Datenauskunft und keine Kontolöschung: Fragt jemand
  danach, läuft das über die Turnierleitung – sie schaut in der Liste nach, berichtigt oder löscht den Eintrag. Im Protokoll steht nur die Kennung,
  nicht der Name. Nach der Frist des Adminprotokolls bleibt von selbst nur die Zählung; Name und Notizen werden gelöscht.
- **CSV:** lädt die Liste des gewählten Filters herunter – Name, Status, Plätze, Begleitpersonen, **Begleitung (Namen)**, Anmeldedatum. Keine Mail-Adressen, keine Notizen,
  kein Geld. Jeder Abruf steht im Protokoll.
- **Drucken:** öffnet die Druckansicht – Liste der Angemeldeten mit Kästchen zum Abhaken, Begleitpersonen, Warteliste,
  Druckzeit und QR-Code; auf Wunsch mit Tagesplan (Plan B auf Papier, siehe [Turniere 3.13](turniere.md#313-plan-b-auf-papier)).

**Nachricht an alle Angemeldeten:** Knopf **Nachricht an alle**. Text schreiben oder eine Vorlage antippen („Der Parkplatz ist
gesperrt – bitte den Hintereingang nehmen.“), höchstens 1000 Zeichen. Darunter steht, an wie viele Personen sie geht. **Weiter**
zeigt die Nachricht noch einmal mit der Zahl; erst **An … senden** schickt sie.

- Empfänger sind alle mit **Angemeldet** oder **Da** – je Person einmal. Warteliste, Stornierte, Nicht erschienene sowie gesperrte,
  deaktivierte und gelöschte Konten bekommen nichts.
- Sie kommt als Benachrichtigung (Glocke, App, Push, Discord-Direktnachricht nach Einstellung) und als Mail, wenn die Person Mails zu
  **Turnier-Updates** zulässt. Die Mail-Vorlage heißt **Event: Nachricht an alle** (System → E-Mail-Vorlagen).
- Hat sich die Zahl der Angemeldeten zwischen Vorschau und Senden geändert, geht nichts hinaus – die Seite zeigt die neue Zahl, ihr
  bestätigt noch einmal. Gleich nach einer Nachricht (1 Minute) geht keine zweite – weder beim selben Event noch von derselben
  Person bei einem anderen Event.
- Jede Nachricht steht unter der Liste bei **Nachrichten an alle** (wann, wer, an wie viele) und im Protokoll.

#### Mindestanzahl bis zu einer Frist

Für Events, die sich erst ab einer bestimmten Zahl lohnen (Silvester, Ausflug, Grillabend): Im Kasten **Anmeldung** den Haken
**Findet nur mit Mindestanzahl statt** setzen. Das geht nur mit der Anmeldung auf der Website, nicht mit einem externen Anmeldelink.
Ohne Haken bleibt alles wie bisher. Schaltet ihr die Anmeldung aus oder tragt einen externen Link ein, verschwindet der Abschnitt,
und beim Speichern ist die Mindestanzahl aus.

| Feld | Bedeutung | Vorgabe |
| --- | --- | --- |
| **Mindestanzahl** | So viele müssen bis zur Frist dabei sein (1 bis 10 000, nicht mehr als **Max. Teilnehmer**) | – |
| **Frist** | Bis wann; mindestens 1 Stunde vor dem Beginn des Events (sonst käme der Hinweis erst nach dem Beginn) | – |
| **Begleitpersonen zählen mit** | An: jede Anmeldung samt Begleitpersonen (gezählt werden Personen). Aus: nur die Anmeldungen. Steht nur da, wenn Begleitpersonen erlaubt sind – sonst zählen die Anmeldungen | an |
| **Auf der Event-Seite zeigen** | Im Fakten-Kasten „Findet ab 8 Personen statt“ (bzw. „Anmeldungen“) mit „Noch 3 bis Fr 18. Dezember · 18:00“. Aus: Die Zeile fehlt für alle, auch für die Verwaltung auf der Event-Seite; den Stand seht ihr im Formular | an |

- **Gezählt** wird wie bei den Plätzen: **Angemeldet** und **Da**, nicht die Warteliste.
- **Stand:** Unter den Feldern steht, sobald das Event gespeichert ist, das Schild **Noch offen**, **Erreicht** oder **Zu wenige**
  und der Satz „5 von 8 Personen (davon 2 Begleitpersonen) · Frist …“. Auf der Event-Seite steht nach Erreichen „Mindestzahl
  erreicht.“, nach der Frist ohne genug Anmeldungen „Bis zur Frist nicht erreicht – der Verein entscheidet, ob das Event stattfindet.“
- **Frist vorbei, zu wenige:** Die Turnierleitung bekommt **einmal** die Benachrichtigung **Zu wenige Anmeldungen** (Glocke, App, Push
  nach Einstellung, keine Mail) mit Link auf das Event. Die Seite prüft alle 15 Minuten; nach dem Beginn des Events kommt kein Hinweis
  mehr. Ging der Hinweis an eine Leitung nicht durch, holt der nächste Lauf sie nach – wer ihn schon hat, bekommt ihn nicht noch
  einmal. Ist die Zahl erreicht, kommt kein Hinweis.
  Wird die Frist verschoben, gilt die neue Frist – ist sie wieder vorbei und es sind weiter zu wenige, kommt ein neuer Hinweis.
- **Nie von selbst abgesagt.** Ihr entscheidet: so stattfinden lassen, die Frist verschieben oder absagen.
- **Absagen in einem Schritt:** Knopf **Event absagen …** unter dem Stand. Im Blatt steht der Vorschlag als Grund schon drin („Zu wenige
  Anmeldungen: Bis Fr 18. Dezember · 18:00 waren 5 von mindestens 8 Personen dabei.“); ihr könnt ihn ändern. Zeigt die Event-Seite
  den Stand nicht, steht dort ohne Zahlen „Zu wenige Anmeldungen bis zur Frist.“ – der Grund ist nach der Absage öffentlich. **Event absagen** storniert
  Anmeldungen und Warteliste und schickt jeder Person genau eine Nachricht samt Mail mit dem Grund (siehe **Absagen** in 3.1). Gibt es
  noch andere ungespeicherte Änderungen, zuerst speichern.

### 3.6 Kosten und Rechnung

Mit der Anmeldung sind **Kosten und Abrechnung** (Haken **Teilnahme kostet etwas**) möglich. Ihr seht diesen Abschnitt nur ohne
externen Anmeldelink; bearbeiten darf ihn der Bereich **Finanzen**. Kurz:

- Positionen wie „Kostenbeitrag 20 € je Person inkl. Essen“ mit **Bezeichnung**, **Betrag**, **Preisbasis**, **Steuer**, einer
  **Beschreibung (auf der Rechnung)** und, mit Dolibarr, einer **Leistung aus Dolibarr**. Positionen können **optional** sein; dann
  haken die Teilnehmenden sie selbst an.
- **Rechnung anlegen:** **gleich nach der verbindlichen Anmeldung** oder **erst nach Freigabe in der Finanzübersicht**.
- Der Preis wird bei der **verbindlichen** Anmeldung eingefroren; spätere Änderungen betreffen nur neue Anmeldungen. Die
  **Warteliste** bezahlt erst beim Nachrücken. Holt die Leitung eine stornierte Anmeldung zurück oder meldet sich jemand nach dem
  Stornieren selbst wieder an, gilt der aktuelle Preis mit einem neuen Rechnungsauftrag. Gibt es schon eine Rechnung (auch als Entwurf in
  Dolibarr, auch bezahlt), bleibt sie: Es entsteht kein zweiter Auftrag, die Anmeldung zeigt wieder diese Rechnung, und die Rückkehr kommt
  als Prüffall **Wieder angemeldet, Beleg gilt weiter** mit altem und neuem Betrag in die Finanzübersicht (nichts gutschreiben, nichts
  erstatten; gilt die Rechnung in Dolibarr unverändert weiter, schließt er sich von selbst). Die Nachricht an die Person nennt dann
  keinen Betrag, sondern sagt, dass es schon eine Rechnung gibt und der Verein sie prüft. Ein vorgemerkter Gutschrift-Entwurf fällt weg.
  Ein in Dolibarr gelöschter Entwurf zählt nicht mehr als Rechnung, ebenso eine voll gutgeschriebene oder aufgegebene: Dann gilt der
  aktuelle Preis mit einem neuen Rechnungsauftrag, und die Nachricht nennt ihn.
- Die Rechnung entsteht in Dolibarr, sobald der Schreibzugriff eingerichtet ist (Einstellungen → Dolibarr). Teilnehmende finden sie unter **Meine
  Rechnungen**. Alles Weitere: [Abrechnung](../ABRECHNUNG.md), [Dolibarr](../DOLIBARR.md).

### 3.7 „Spielst du auch mit?“

Hat ein Event Turniere, bietet die Seite direkt **nach der Event-Anmeldung** ein Fenster **Spielst du auch mit?**: Die Turniere des
Events in einem Schritt anmelden.

- Jedes Einzel-Turnier hat einen Haken mit Tag, Uhrzeit, Spielart, Startgeld und freien Plätzen.
- **Team-Turniere** haben keinen Haken; dort steht, dass die Teamleitung das Team anmeldet, die Teamleitung bekommt den Knopf **Team
  anmelden**. **Fast Laps** brauchen keine Anmeldung: Man fährt einfach die Zeit.
- Geschlossene oder deaktivierte Turniere stehen ohne Haken mit dem Grund da. Vorbeigegangene, abgesagte und Entwurfs-Turniere fehlen.
- **Anmelden** meldet je Haken ganz normal an, mit **allen Regeln der Turnierseite**: Sperren, Fristen, Event-Pflicht, Startgeld, voll
  heißt Warteliste. Danach steht je Turnier, was passiert ist: angemeldet, Warteliste, wartet auf Freigabe, schon angemeldet oder der Grund
  für den Fehler. Regeln und Kosten bestätigt die Person mit Haken.
- **Nein danke** beendet das Fenster ohne Rückfrage. Gab es kein passendes Turnier, erscheint es gar nicht.
- Kam jemand von einem Turnier mit Event-Pflicht, geht es danach zurück zu diesem Turnier.
- Dasselbe Fenster gibt es in der App.

### 3.8 Kalender, „Mein Kalender“ und Abo

**Kalender (`/calendar`):** Zwei Reiter: **Alle** und **Mein Kalender**. Liste oder Monatsansicht (die letzte Wahl merkt sich das
Gerät), filterbar nach **Event**, **Turnier**, **Fast Lap** und **Verein**. Angemeldete Termine tragen einen blauen Rahmen. Für
Mitglieder stehen Versammlungen und die eigenen Helferschichten dabei.

- **Kalender abonnieren:** Eine Adresse für **alle öffentlichen Termine**, ohne Personendaten – die dürft ihr weitergeben.
  **Im Kalender öffnen** oder die Adresse einfügen. **So geht's in deinem Kalender** klappt die Kurzanleitung für Google, Apple
  und Outlook auf. Änderungen kommen von selbst nach.
- **In den Kalender** am einzelnen Event (im Fakten-Kasten): ein einzelner Termin, bei mehrtägigen Events auch je Tag. Nach dem Ende
  des Events fällt der Knopf weg.
- **Nur meine:** In der Events-Liste zeigt der Knopf **Nur meine**, wofür man selbst oder das eigene Team angemeldet ist, bei Fast
  Laps, wo man eine Zeit gefahren ist. Auf Karten steht ein goldenes Kennzeichen **Dabei**, mit Teamname.

**Mein Kalender (`/calendar/mine`, nur mit Konto):** Nur die **eigenen** Termine – auch ohne Abo. Dabei sind Anmeldungen zu Events
und Turnieren (auch über das eigene Team), Fast Laps mit gefahrener Zeit, zugesagte Versammlungen und die eigenen Schichten.
Wer angemeldet ist, sieht den Termin auch bei „Nur Mitglieder“ ohne Mitgliedschaft (etwa nach der Anmeldung über den
Vor-Ort-QR-Code oder einen Zugangslink). Abgesagtes und „Nur intern“ stehen nie darin – dieselbe Regel wie im persönlichen Abo.

- **Als Nächstes** gruppiert nach **Heute**, **Diese Woche** und **Später**; **Monat** zeigt das Raster wie im Vereinskalender.
- Je Termin steht der eigene **Stand** als Plakette: angemeldet, Warteliste, eingecheckt, „Du bist dabei · mit Team“, gefahren,
  zugesagt oder der Stand der Schicht. Ein Tipp öffnet den Termin (Turnierseite, Event, Mitgliederbereich).
- Leer heißt: noch nirgends angemeldet – mit Wegen zu **Turniere** und **Events**.
- Erreichbar über den Reiter im Kalender und über **Mein Bereich → Konto & Sicherheit → Kalender-Abo**.

<img src="../assets/kalender/mein-kalender-liste.png" alt="Mein Kalender, Als Nächstes mit dem angemeldeten Turnier und seinem Stand" width="560">

**Automatisch in deinen Kalender (persönliches Abo):** Der Kasten unter „Mein Kalender“ und in den Einstellungen. Ein Abo mit genau
diesen Terminen – einmal einrichten, danach erscheint jede Anmeldung von selbst im Handy- oder PC-Kalender.

- **Abo einrichten** erzeugt die private Adresse. Sie erscheint **nur dieses eine Mal**, also gleich **Kopieren** (kurzer Haken
  „Kopiert“), **Im Kalender öffnen** (Apple, Outlook) oder **Google Kalender** antippen.
- Danach steht dort nur noch der Stand: **Aktiv seit …, zuletzt abgerufen …**.
- **Neu erzeugen** (mit Rückfrage) macht die alte Adresse sofort ungültig – Kalender damit bekommen nichts mehr. **Abschalten** (mit
  Rückfrage) beendet das Abo.
- Die Adresse ist privat: nicht weitergeben. Gespeichert ist sie nur verschlüsselt (als Prüfwert); sie steht in keinem Protokoll.

<img src="../assets/kalender/mein-kalender-abo.png" alt="Kasten Automatisch in deinen Kalender mit der Adresse und Kopiert-Haken" width="420">

**Hinweis nach der Anmeldung:** Wer sich zu einem Event oder Turnier anmeldet (auch über „Spielst du auch mit?“) und noch kein Abo
hat, sieht unten einmal den Hinweis **Deine Termine automatisch im Kalender?** mit **Einmal abonnieren** (führt zum Kasten) und
**Nicht jetzt**. Er kommt je Konto nur einmal – gemerkt am Konto, also auch nicht auf einem anderen Gerät. Mit aktivem Abo kommt er
nie. Fast Laps haben keine eigene Anmeldung (die Zeit trägt die Leitung ein), dort gibt es den Hinweis nicht.

<img src="../assets/kalender/mein-kalender-hinweis.png" alt="Hinweis Deine Termine automatisch im Kalender mit Einmal abonnieren" width="380">

### 3.9 Verteilen: Newsletter, Meldung, Discord

Rechts im Formular der Kasten **Verteilen** (am Handy zugeklappt):

- **Newsletter:** Er zeigt, an wie viele Personen er geht („mit Newsletter-Zustimmung“) – nie Namen oder Adressen. Ein Event im
  Status Entwurf schickt ihn **beim Veröffentlichen von selbst**. Danach steht **Gesendet am … an …**. Steht der Kasten bei **Noch
  nicht verschickt**, gibt es **Jetzt senden** (mit Rückfrage). **Mail ansehen** zeigt die Mail, wie sie hinausgeht. **Nochmal senden …** gibt es nur für Redaktion und System. **Nur
  intern** geht nie per Mail hinaus. Mehr dazu: [Mails und Benachrichtigungen](mails.md).
- **Meldung:** Der Kasten sagt, wohin die Meldung geht (Mitglieder, Vorstand …) und wann sie ging.
- **Discord-Vorschau** („So sieht die Meldung aus“) mit dem Haken **Ohne Discord veröffentlichen**. Wohin die Meldung geht, entscheidet
  die Sichtbarkeit; Einzelheiten im [Discord-Kapitel](discord.md).

### 3.10 Speziallinks

Bei einem gespeicherten Event steht rechts **Speziallinks**: Damit gebt ihr einzelnen Personen Zugriff auf ein **gesperrtes oder
internes** Event. Anlegen mit einer **Notiz** (zum Beispiel „Presse“), **Gültig Tage**, **Max.** Nutzungen, auf Wunsch für eine Person
(Konto oder E-Mail, mit **Person benachrichtigen**); bei Events mit Anmeldung erlaubt **Anmeldung freigeben** auch das Anmelden.
Der Link wird gleich kopiert. Aktive Links lassen sich einzeln deaktivieren oder mit **Alte deaktivieren** aufräumen. Ein Link steht mit Zustand da: **Aktiv**, **Deaktiviert**,
**Abgelaufen**, **Limit erreicht**.

### 3.11 Nach dem Event: Rückblick, Fotos, Rückmeldungen

**Rückblick auf der Event-Seite:** Ab dem Tag **nach dem letzten Event-Tag** (oder wenn das Event beendet oder archiviert ist; nie bei einer
Absage) ersetzt der Rückblick oben den Satz „Das Event ist vorbei“. Er besteht aus:

- **Du warst dabei** mit dem eigenen Platz je Turnier und der besten Runde je Fast Lap. Das sieht nur die Person selbst, und nur bei
  echter Teilnahme (Event-Anmeldung angemeldet oder eingecheckt, Turnier-Anmeldung oder gefahrene Zeit; die Warteliste zählt nicht).
- **Zahlen** als Kacheln: Teilnehmer, Spiele, Turniere, Fast Laps, Fotos – nur Summen.
- **Sieger** je Turnier und Fast Lap als kleines Treppchen. Es zählen nur **veröffentlichte** Ergebnisse (Turnier beendet bzw. Ergebnisse
  veröffentlicht; Fast Laps nur gültige Zeiten einer vorbeigegangenen Challenge, keine Referenzzeiten). Sichtbar ist nur, was die Person
  auch sonst auf dem Event sehen darf. Konten, die gesperrt, abgeschaltet oder gelöscht sind, stehen wie überall als „Spieler“
  da (#2700). Fahrer einer Fast Lap ohne öffentliches Profil stehen mit ihrem Benutzernamen da, ohne Anzeigename.
- **Bericht:** ein verlinkter Beitrag zum Event.
- Fehlen die Daten, steht der Satz mit den Links zu den Turnieren.

**Rückblick-Beitrag vorbereiten:** In der Events-Liste der Knopf **Rückblick**. Er legt einen **Entwurf** in den News an (Kategorie
Rückblick, verknüpft mit dem Event, mit den Ergebnissen als Text) und öffnet ihn. Ein zweiter Klick öffnet denselben Entwurf. Ihr
überarbeitet und veröffentlicht ihn wie jede News ([Inhalte](inhalte.md)).

**Fotos:** Hängt ein Album am Event (Admin → Content → Galerie, Feld **Event**), zeigt die Event-Seite den Abschnitt **Fotos**.
Leere Alben sehen Besucher nicht; ist eines angelegt, aber noch leer, steht bis 14 Tage nach dem Event **Fotos folgen in den nächsten
Tagen**. Dazu gehören:

- der Hinweis **„Die Fotos sind da“** an alle Angemeldeten, einmal je Person, sobald zehn Minuten lang kein Bild mehr dazukommt;
- **Fotos einsenden** durch Mitglieder bis sieben Tage nach dem letzten Event-Tag, mit Freigabe durch Redaktion oder Vereinsverwaltung.

Beides steht ausführlich in [Inhalte](inhalte.md) (3.3 und 3.4) und [Mails und Benachrichtigungen](mails.md).

**Rückmeldungen:** Am Tag nach dem Event werden alle, die dabei waren, zwei Wochen lang nach ihrer Meinung gefragt („Wie war …?“).
Im Formular des Events steht ganz unten der Abschnitt **Rückmeldungen**: Schnitt, Verteilung, gelobte und kritisierte Stichworte und
die Sätze – **ohne Namen**. Unter drei Rückmeldungen steht nur die Zahl, damit niemand erkennbar ist. Alle Turniere und Events auf einen
Blick stehen unter **Admin → eSports → Rückmeldungen**: Zahl und Schnitt je Veranstaltung und der Gesamtschnitt; Veranstaltungen unter drei
Antworten zählen dort nicht in den Schnitt.

### 3.12 Freunde beim Event

Auf der Event-Seite steht für angemeldete Personen **Von deinen Freunden dabei** (nach dem Event **Deine Freunde waren dabei**) mit
Name, Bild und dem Ort: Event und Turniere, bei Teams mit Teamname. Wichtig für euch als Betreiber:

- Es zählen nur **bestätigte Freundschaften**. Blockierte, gesperrte und gelöschte Konten fehlen.
- Jede Person steuert selbst, ob ihre Freunde sehen, wo sie angemeldet ist (Profil → Privatsphäre). Ab Werk ist es an; bei Personen
  unter 14 Jahren (mit hinterlegtem Geburtsdatum) ist es aus, bis sie es selbst einschalten.
- Beim ersten Mal erscheint ein Hinweis „Deine Freunde sehen, zu welchen Events du angemeldet bist“ mit **Verstanden** und **Ausschalten**.
- Warteliste, Storno und „nicht erschienen“ zählen nicht. Nur Turniere, die die fragende Person selbst sehen darf, erscheinen.
- In der App gibt es dieselbe Karte. Freunde auf den **Turnier- und Fast-Lap-Seiten** sind noch nicht da (geplant, #1500).

### 3.13 Abstimmungen am Event

Mit einer Abstimmung entscheiden die Angemeldeten mit, etwa welche Rodelbahn oder ob Garage oder Garten (#2612). Sie läuft auf der
Website selbst – die Abstimmungen der Generalversammlung kommen weiter aus der Mitgliederverwaltung, sehen aber gleich aus.

**Anlegen:** Event bearbeiten → Abschnitt **Abstimmungen** → **Neue Abstimmung**. Was hier passiert, wirkt sofort, nicht erst mit
**Speichern** des Formulars.

- **Frage** (3 bis 200 Zeichen) und **Antworten** (2 bis 12, je bis 80 Zeichen, keine doppelt).
- **Frist (optional):** Bis dahin wird abgestimmt; genau zur Frist ist die Abstimmung zu. Ohne Frist bleibt sie offen, bis ihr
  **Jetzt beenden** tippt. Eine Frist in der Vergangenheit nimmt das Formular nicht – auch nicht beim Ändern einer laufenden
  Abstimmung, denn dann fielen schon abgegebene Stimmen still heraus. Zum sofortigen Schließen gibt es **Jetzt beenden**.
- **Erinnerung vor der Frist** (#2618, nur mit Frist): **1 Tag vorher** ist die Vorgabe; wählbar sind 1, 3, 6 und 12 Stunden,
  2 Tage oder **Keine Erinnerung**. Zu dem Zeitpunkt bekommen alle, die abstimmen dürfen und noch nicht abgestimmt haben, einmal die
  Benachrichtigung „Abstimmung endet bald“ – in der Glocke, als Push in der App, im Browser und in Discord, je nach den Einstellungen
  der Person beim Thema **Turnier-Updates** (keine Mail). Begleitpersonen mit eigenem Konto zählen mit, wenn sie bei dieser Abstimmung
  abstimmen; Warteliste und Abgemeldete bekommen nichts. Je Person und Abstimmung genau einmal: Auch eine verlängerte Frist
  erinnert nicht ein zweites Mal. Klappt es bei einzelnen Personen nicht (etwa eine kurze Störung), holt die Seite nur sie in den
  nächsten Minuten nach. In der **Ruhezeit** einer Person warten Push und Discord wie sonst bis zu ihrem Ende; endet die Ruhezeit erst
  nach der Frist, liegt die Erinnerung nur in der Glocke – ein Push danach käme zu spät. Ist die Abstimmung kürzer als der Vorlauf
  (etwa 6 Stunden Laufzeit bei 1 Tag vorher), entfällt die Erinnerung – die Leute haben gerade erst davon erfahren. In der Liste steht
  „Erinnerung … an alle ohne Stimme“ bzw. danach „Erinnert am …“; ändern lässt sie sich unter **Bearbeiten**, solange sie noch nicht
  hinausgegangen ist (danach antwortet die Seite „Die Erinnerung ist schon hinausgegangen“).
- **Ergebnis zeigen:** **Sofort** (der Stand läuft mit) oder **Erst nach der Frist bzw. dem Ende**.
- **Mehrere Antworten erlauben** mit **bis zu** (2 bis Zahl der Antworten); sonst gilt eine Antwort.
- **Wer stimmt ab:** **Nur die Angemeldeten** (Vorgabe) oder **Angemeldete und ihre Begleitpersonen** – Begleitpersonen nur mit eigenem,
  verknüpftem Konto. Ändern geht nur, solange noch niemand abgestimmt hat.
- **Angemeldete informieren:** Alle, die abstimmen dürfen, bekommen einmal die Nachricht „Neue Abstimmung“ – über die Nachricht zum
  Event (Postfach, Push und Mail nach den Einstellungen der Person). Sie ist eine normale Info: Ruhezeit und Sammel-Mail gelten, anders
  als bei einer Absage. Nicht bei Entwurf, Archiviert und Abgesagt.
- **Über die Pläne von „Rodeln“ abstimmen** (je Standort mit Plänen, #2636): legt je offenem Plan eine Antwort an („Plan A: Name“,
  lange Namen werden auf 80 Zeichen gekürzt). Die Abstimmung gehört zum Standort: Abstimmen kann nur, wer dort dabei ist (wer den
  Standort bei der Anmeldung abgewählt hat, liest „Zu diesem Standort kommst du laut deiner Anmeldung nicht“), die Nachricht „Neue
  Abstimmung“ geht nur an sie. Die Antworten sind die Pläne – umbenennen ja, dazu oder weg nein. Ein abgesagter Plan steht darunter
  durchgestrichen mit Grund. Endet sie mit einem klaren Sieger, ist er der festgelegte Plan; festlegt ihr vorher selbst, endet sie. Je
  Standort eine solche Abstimmung. Auf der Event-Seite steht sie beim Standort im **Ablauf**.
- **Über die Ort-Pläne abstimmen** (nur bei älteren Events mit Plänen fürs ganze Event, #2613): legt je Plan eine Antwort an. Ist die
  Abstimmung entschieden, steht **Als Ort übernehmen** daneben – ein Klick schaltet auf den Gewinner um, mit der Frage **Angemeldete
  informieren?**.

- **Live-Abstimmung am Event-Abend** (#1670): Das Publikum stimmt am Handy ab, der TV zeigt die Balken. Art wählen: **Spiel des
  Abends**, **Publikumsliebling** oder **Beste Aktion**; die Frage ist freiwillig (ohne heißt sie wie die Art). Je Antwort lässt sich
  eine **Person** wählen. Eine Live-Abstimmung hat immer genau eine Stimme je Person, der Stand ist immer sofort sichtbar, eine Frist
  ist meist nicht nötig. Sie **wartet**, bis ihr **Jetzt öffnen** tippt – vorher steht auf der Event-Seite „Gleich offen“, und eine
  Stimme nimmt die Seite nicht an. Solange sie wartet oder läuft, laden die Event-Seite im Browser und die App den Stand alle paar
  Sekunden nach. **Beim Öffnen Angemeldete informieren** schickt die Nachricht „Jetzt live: …“ erst beim Öffnen, nicht beim Anlegen.
  Eine Erinnerung vor der Frist gibt es bei einer Live-Abstimmung nicht.
  Mit **Jetzt beenden** endet sie, danach nimmt sie keine Stimme mehr an und öffnet nicht wieder. Setzt du das Event auf
  **Beendet** oder **Archiviert**, endet eine laufende oder wartende Live-Abstimmung genauso mit – eine Absage endet sie nicht,
  die lässt sich zurücknehmen. Gewinnt eine Antwort mit klarer
  Mehrheit und steht eine Person dabei, bekommt sie das Abzeichen **Vom Publikum gewählt** ([Erfolge](erfolge.md)); ein Gleichstand
  zählt nicht. Wer eine Antwort meint, sieht nur die Verwaltung – nie die Event-Seite oder der TV. Nach dem Ende steht die Person
  fest: umbenennen geht noch, eine andere Person eintragen oder sie herausnehmen nicht mehr.
  **TV:** TV & Beamer → Ansicht **Live-Abstimmung** mit dem Anzeige-Schlüssel des Events (`/display/event/<Event>/abstimmung?key=…`).
  Der TV zeigt die zuletzt geöffnete, laufende Abstimmung; ist keine offen, die zuletzt beendete mit ihrem Gewinner. Die Balken wachsen
  weich, bei einem Führungswechsel gleitet die Reihenfolge, der Gewinner bekommt einen kurzen goldenen Moment; mit „Bewegung
  reduzieren“ steht alles still. Unten ein QR-Code zur Event-Seite zum Abstimmen. Nur Zahlen je Antwort.

**Wer abstimmt:** nur, wer angemeldet oder eingecheckt ist. Die **Warteliste**, Abgemeldete und als „nicht erschienen“ Eingetragene stimmen
nicht ab: Die Abstimmung entscheidet über den Ablauf für die, die fix dabei sind, und eine Warteliste soll keine Stimmen sammeln. Wer
nachrückt, stimmt ab dann mit. Sagt jemand ab, solange die Abstimmung läuft, zählt seine Stimme nicht mehr. **Begleitpersonen** (#2615)
stimmen mit, wenn die Abstimmung auf **Angemeldete und ihre Begleitpersonen** steht – aber nur mit ihrem eigenen Konto, das sie mit dem
persönlichen Link verknüpft haben. Über den Link allein sieht die Begleitung das Event und liest „Zum Abstimmen melde dich an und
verknüpfe deinen Link mit deinem Konto.“ So gibt es keine Stimmen für erfundene Namen, und niemand stimmt über einen fremden Link ein
zweites Mal ab. Ein Konto stimmt je Event genau einmal – als Angemeldete oder als Begleitung. Begleitungen zählen, solange die Anmeldung
zählt, mit der sie kommen, und solange sie darin stehen. Wird eine Begleitung entfernt oder ihre Verknüpfung gelöst, ist auch ihre Stimme weg. Ebenso bei **Storniert**,
**Nicht erschienen** und der **Absage** des Events: Die Stimmen der Begleitungen dieser Anmeldung werden gelöscht und kommen auch dann
nicht zurück, wenn die Anmeldung wieder aktiviert oder die Absage zurückgenommen wird (anders als die eigene Stimme der anmeldenden
Person). Ein schon eingefrorenes Ergebnis einer beendeten Abstimmung ändert das nicht.

**Eine Stimme je Person:** Ändern geht bis zur Frist, danach nicht mehr. Tippt jemand zweimal oder auf zwei Geräten gleichzeitig,
bleibt es eine Stimme. Kommt eine Stimme im selben Moment wie **Jetzt beenden**, zählt sie entweder im Ergebnis, oder die Person liest
„Die Abstimmung ist beendet“ – nie dazwischen.

**Ende und Ergebnis:** Die Abstimmung endet mit der Frist oder mit **Jetzt beenden**. Ab dann steht das Ergebnis fest: Spätere
Abmeldungen und gelöschte Konten ändern es nicht mehr (gelöschte Konten nehmen ihre Stimme trotzdem mit – das Ergebnis enthält nur
Zahlen). Festgeschrieben wird es spätestens eine Minute nach der Frist, ohne dass jemand die Abstimmung ansehen muss (#2627). Setzt ihr
gleich nach der Frist jemanden auf **Nicht erschienen** oder **Storniert**, entfernt eine Begleitung, meldet sich jemand ab oder sagt ihr
das Event ab, schreibt die Seite das Ergebnis vorher fest – die Stimmen, die bis zur Frist abgegeben wurden, zählen also immer. Steht das Event auf **Beendet**, **Archiviert** oder **Abgesagt**, zeigt die Seite die Abstimmung als beendet und nimmt keine
Stimme an; das Ergebnis bleibt so sichtbar oder verdeckt wie eingestellt und wird nicht festgeschrieben. Wird eine Absage
zurückgenommen, läuft die Abstimmung normal weiter.

**Geheim:** Wer wie gestimmt hat, steht nirgends. Jede Person sieht ihre eigene Stimme, ihr seht in der Verwaltung nur Zahlen:
„3 von 12 abgestimmt“ und je Antwort die Zahl – auch vor der Frist, wenn das Ergebnis für alle noch verdeckt ist. Das Protokoll hält
Anlegen, Ändern, Beenden und Löschen fest, nie eine Stimme.

**Ändern:** **Bearbeiten** ändert Frage, Antworten, Frist und Einstellungen. Eine Antwort, für die es schon Stimmen gibt, lässt sich
nicht entfernen – nur ihre Beschriftung ändern. Hat schon jemand mehrere Antworten gewählt, lässt sich die Zahl der erlaubten Antworten
nicht mehr senken. Die Frist verlängern geht, solange die Abstimmung läuft; eine beendete oder abgelaufene Abstimmung öffnet keine neue
Frist wieder – dann lassen sich nur noch Frage und Beschriftungen berichtigen. **Löschen** nimmt die Abstimmung samt Stimmen weg
(mit Rückfrage).

**Auf der Event-Seite** steht nach „Dein Event“ der Abschnitt **Abstimmungen**: je Abstimmung Frage, Frist, Regel und das Schild
**Offen**, **Abgestimmt** oder **Beendet**. Angemeldete wählen und tippen **Abstimmen** bzw. **Stimme ändern**; alle anderen lesen, warum
sie nicht abstimmen können (nicht angemeldet, Warteliste, abgemeldet). Das Ergebnis steht als Balken da – oder der Satz, wann es kommt.
Die App zeigt die Abstimmungen und lässt abstimmen (seit #2638). Ab LionsAPP 1.7.16 zeigt sie auch den Ablauf mit den Plänen je
Standort, die Abstimmung beim Standort und „Wo bist du dabei?“ bei Anmeldung und „Anmeldung ändern“ – wie im Web.

### 3.14 Getränke-Strichliste

Am Event gibt es eine Getränkeliste mit Preisen (#2616). Jede Person setzt ihre Striche selbst, am Handy auf der Event-Seite oder am
Terminal im Vereinsheim, und sieht ihre eigene Summe. Bezahlt wird vor Ort, ihr hakt in der Verwaltung **bezahlt** ab. Online
bezahlen gibt es nicht. Nach dem Abend bucht die Kasse das Abgehakte als Barverkauf in
Dolibarr (siehe unten).

**Einschalten:** Event bearbeiten → Abschnitt **Getränke-Strichliste** → Haken **Getränke-Strichliste bei diesem Event**. Was hier
passiert, wirkt sofort, nicht erst mit **Speichern** des Formulars. Ohne Haken bleibt das Event, wie es ist. Ausschalten blendet die
Liste aus, Striche und Zahlungen bleiben gespeichert.

**Wer was darf:**

- **Turnierleitung:** alles – einschalten, Getränke, Terminals, Korrekturen, abschließen.
- **Finanzen (Kassier):** unter **Admin → Finanzen → Strichlisten** (`/admin/strichlisten`) alle Events mit Strichliste und ihre
  Summen; je Event ansehen, kassieren, Guthaben auszahlen und CSV. Getränke, Terminals, Korrekturen und Personen ohne Anmeldung
  bleiben bei der Turnierleitung.
  Nur Finanzen sieht die **Statistik** (unten).

**Getränke:**

- **Aus Dolibarr hinzufügen:** Gibt es in Dolibarr eine Produkt-Kategorie **Getränke**, zeigt die Auswahl nur deren Artikel. Sonst
  zeigt sie alle verkäuflichen Waren, mit Suche. Leistungen wie Mitgliedsbeiträge stehen nie in der Auswahl.
- **Name und Preis werden beim Hinzufügen festgehalten**, mit Bruttopreis wie bei den Kosten (3.6). Ändert sich der Preis später in
  Dolibarr, bleibt die Liste, wie sie ist, bis ihr **Aus Dolibarr neu übernehmen** tippt.
- **Jeder Strich behält seinen Preis.** Ein neuer Preis gilt erst ab dem nächsten Strich.
- **Eigener Eintrag (ohne Dolibarr):** Ist Dolibarr nicht eingerichtet, gerade nicht erreichbar oder zu langsam, steht oben ein
  Hinweis, und ihr nehmt das Getränk mit Name und Preis von Hand auf. Es ist als **eigener Eintrag** gekennzeichnet, weil für eine
  spätere Rechnung in Dolibarr das Produkt fehlt. Name und Preis lassen sich bei eigenen Einträgen mit **Ändern** anpassen.
- **aktiv:** Ein inaktives Getränk verschwindet aus der Auswahl am Handy und am Terminal, seine Striche bleiben. Entfernen geht nur,
  solange es keine Striche hat.
- Höchstens 40 Getränke je Event, je Getränk 0 bis 100 €. Aus Dolibarr kommen höchstens 1000 Artikel. Bei mehr sagt die Auswahl,
  dass nicht alle dastehen – dann hilft die Kategorie **Getränke**.

**Bilder der Getränke** (#2634):

- **Vorgabe:** PNG oder WebP mit durchsichtigem Hintergrund, quadratisch 1:1, **512 × 512 px** (mindestens 256 px), Motiv mittig
  mit etwas Rand, **höchstens 1 MB**.
- **Aus Dolibarr:** Das Bild ist die **erste Bilddatei unter „Verknüpfte Dateien“** des Produkts in Dolibarr. Beim Hinzufügen holt
  die Website es einmal, prüft es und legt es als eigenes Bild ab, wie den Preis. In Dolibarr ändert die Website nichts. Ein neues
  Bild in Dolibarr kommt erst mit **Aus Dolibarr neu übernehmen** (das übernimmt Name, Preis und Bild). Ist Dolibarr dabei nur kurz
  nicht erreichbar, bleibt das bisherige Bild. Hat das Produkt in Dolibarr kein Bild mehr, ist es auch an der Strichliste weg.
- **Eigener Eintrag:** **Bild hochladen** am Getränk (oder **Bild wählen** schon beim Anlegen), **Bild ersetzen** und **Bild
  entfernen**. Es gilt dieselbe Prüfung.
- **Geprüft wird der Inhalt, nicht die Endung:** nur PNG oder WebP, kein SVG, kein JPG, kein bewegtes Bild, höchstens 1 MB, an der
  langen Seite 256 bis 2048 px. Passt etwas nicht (oder ist Dolibarr nicht erreichbar oder zu langsam), kommt das Getränk trotzdem,
  **ohne Bild**, und am Getränk steht in Gelb, woran es liegt. Ein Bild ohne durchsichtigen Hintergrund geht, mit einem leisen
  Hinweis: auf dunklem Grund wirkt es wie ein Kasten.
- **Wo es steht:** am Terminal groß in der Kachel und in der Bestätigung, am Handy bei den Getränken und klein bei den eigenen
  Strichen, in der Verwaltung beim Getränk und klein bei jedem Strich (auch in der Kasse). Ohne Bild steht ein Glas-Symbol da.
- **Das Bild gehört zum Getränk, nicht zum Strich.** Ein neues Bild ändert keinen Strich. Ein ersetztes Bild bleibt als unbenutzt
  in der Medienverwaltung stehen und lässt sich dort löschen.

**Bestand aus dem Dolibarr-Lager** (#2655, Fabians Entscheidung vom 30.11.):

- **Lager wählen:** Abschnitt **Bestand aus dem Dolibarr-Lager** → **Lager wählen**. Die Auswahl zeigt die offenen Lager aus dem
  Dolibarr des Vereins (die Anbindung unter Einstellungen → Dolibarr). **– ohne Bestand –** schaltet den Bestand wieder ab.
- **Was dann passiert:** Jeder Strich bucht in Dolibarr eine Lagerbewegung **−1**, Zurücknehmen bucht **+1** zurück. Das betrifft
  nur Getränke aus Dolibarr; eigene Einträge zählen ohne Bestand. Der Barverkauf (unten) bucht deshalb nichts mehr vom Lager ab.
- **Das Terminal wartet nie auf Dolibarr.** Der Strich zählt sofort. Gebucht wird gleich danach im Hintergrund, alle paar
  Sekunden. Jede Bewegung trägt die Kennung des Strichs (in Dolibarr als Code `LSW-STRICH-…`, die Rückbuchung mit `-ZURUECK`, Text
  „Strichliste: <Event>“, nie ein Name). So wird **jeder Strich genau einmal** gebucht, auch wenn das Netz hakt: Vor einem zweiten
  Versuch sieht die Website in Dolibarr nach, ob die Bewegung schon da ist. Stürzt der Server genau zwischen Strich und Vormerken
  ab, holt der Hintergrund-Job die Buchung (oder die Rückbuchung) nach einer Minute von selbst nach.
- **Dolibarr nicht erreichbar:** Die Striche zählen weiter, die Buchungen warten und werden von selbst nachgeholt. Klappt es nach
  mehreren Versuchen nicht, steht die Buchung als **fehlgeschlagen** da.
- **Zurücknehmen:** War der Strich noch nicht gebucht, fallen beide weg – in Dolibarr passiert nichts. War er gebucht, kommt die
  Rückbuchung +1.
- **Anzeige:** Die Verwaltung (und die Kasse) sieht je Getränk den Stand genau: **verfügbar** (Dolibarr minus noch nicht gebuchte
  Striche), **in Dolibarr**, **offen**, **fehlgeschlagen**. Der Stand wird kurz zwischengespeichert und etwa jede Minute neu gelesen;
  **Bestand neu lesen** holt ihn sofort, etwa nachdem in Dolibarr eine Kiste eingebucht wurde.
- **Am Terminal und am Handy** steht ab **5 Stück** „Nur noch X“. Bei **0** liegt ein schräger Stempel **Ausverkauft** quer über der
  Kachel, und sie nimmt keinen Tipp. Tippen zwei gleichzeitig auf das letzte Stück, bekommt es nur einer; der andere sieht
  „… ist ausverkauft“.
- **Die Verwaltung trägt trotzdem nach**, etwa wenn doch noch eine Kiste da war. Lehnt Dolibarr die Buchung ab, weil dort zu wenig
  im Lager ist, steht sie als **fehlgeschlagen** da: die Ware in Dolibarr einbuchen, dann **Fehlgeschlagene erneut senden**.
- **Rechte in Dolibarr:** Der Website-Benutzer braucht „Produkte/Leistungen einsehen“ und im Modul **Lager** „Warenlager und
  Lagerbestände einsehen“ und „Warenlager erstellen/bearbeiten“ (Dolibarrs Schnittstelle verlangt dieses Recht für
  Lagerbewegungen; „Lagerbewegungen einsehen“ und „… erstellen/bearbeiten“ schaden nicht), dazu den Schreibzugriff unter Einstellungen → Dolibarr (Modus „live“). Ist Schreiben aus, zählt die Strichliste **wie bisher, ohne
  Bestand**. Fehlt nur ein Recht, steht im Abschnitt in Gelb, welches; es gibt dann keine Anzeige „Nur noch X“ und keine Sperre bei
  0, aber **jeder Strich wird weiter vorgemerkt** – seine Buchung steht als fehlgeschlagen da. Nach dem Nachtragen des Rechts
  **Bestand neu lesen** und **Fehlgeschlagene erneut senden**: das holt alle vorgemerkten Buchungen nach.
- Laufen zwei Events gleichzeitig mit demselben Lager, kann ein Bestand kurz zu hoch stehen, bis er neu gelesen ist. Lieber je Event
  ein eigenes Lager (z. B. „Bar“) nehmen.

**Wer Striche bekommt:**

- Wer angemeldet oder eingecheckt ist, nicht die Warteliste und nicht Abgemeldete.
- **An der Tür Eingetragene** ohne Konto haben am Terminal eine eigene Kachel und eine eigene Liste, aber nichts am Handy. Ihr Name
  fällt an Strichen und „bezahlt“ mit der Frist ihrer Anmeldung weg (ist die Anmeldung gelöscht, zählt das Event), wie an der
  Anmeldung.
- Gelöschte Konten bekommen keine Striche mehr.
- **Begleitpersonen mit Namen** (#2615) haben am Terminal eine eigene Kachel mit „Begleitung von …“ und eine eigene Liste; sie
  zahlen selbst, die Verwaltung hakt sie einzeln ab. Am Terminal steht nur ihr Name, nie Mail-Adresse oder Link. Wer aus der
  Anmeldung genommen oder mit ihr abgemeldet wird, verliert die Kachel; seine Striche bleiben in der Kasse. Werden die
  Begleitungen geschwärzt (Frist oder Kontolöschung der anmeldenden Person), verlieren auch ihre Striche den Namen.

**Wann:** Am Handy und am Terminal gehen Striche ab **zwei Stunden vor Beginn** bis **zwölf Stunden nach dem Ende**. Bei mehrtägigen
Events zählt das Ende des letzten Tags. Davor und danach steht ein Satz, wann es losgeht bzw. dass es vorbei ist. Hat das Event
keinen Beginn, bleiben Handy und Terminal zu, bis einer eingetragen ist. Die Verwaltung korrigiert jederzeit.

**Am Handy:**

- Auf der Event-Seite steht nach den Abstimmungen der Abschnitt **Getränke-Strichliste**. Ein Tipp auf ein Getränk setzt einen Strich
  für dich.
- Darüber steht **Deine Summe** mit **Offen** oder **Bezahlt**, darunter **Deine Striche** mit Uhrzeit und Weg (Handy oder Terminal).
- **Zurücknehmen** geht nur für Striche, die du selbst am Handy gesetzt hast, bis die Liste abgeschlossen ist. Striche vom Terminal
  und Korrekturen der Verwaltung korrigiert die Verwaltung.
- Andere sehen deine Summe nie.

**Am Terminal (Tablet im Vereinsheim):**

1. Unter **Terminals vor Ort** einen Namen eintragen (z. B. „Tablet Bar“) und **Terminal-Link anlegen** tippen. Anlegen geht
   jederzeit. Der Link steht nur jetzt da: am Tablet öffnen und als Lesezeichen speichern. Mehrere Tablets bekommen je einen eigenen
   Link.
2. Das Tablet zeigt große Kacheln mit den Namen der Angemeldeten (ab 13 Namen mit Suche). **Name antippen, Getränk wählen, fertig.**
   Keine PIN, kein QR. Die Getränke stehen als große Kacheln mit ihrem Bild da.
3. Heißen zwei gleich, steht ein Zusatz unter dem Namen: der Anfangsbuchstabe des Nachnamens, sonst der Benutzername, an der Tür
   „an der Tür“. Nie eine Mail-Adresse.
4. Danach steht kurz **Bier für Paula**, die Summe dieser Person und **Rückgängig**. Nach fünf Sekunden oder mit **Fertig** geht es
   zurück zu den Namen. Kam der Tipp schon an (Netz hakte), steht **War schon eingetragen**: es gibt keinen zweiten Strich.
5. **Zurücknehmen am Terminal** geht nur in den ersten zwei Minuten und nur für Striche dieses Tablets: in der Bestätigung oder beim
   Namen unter **Letzten Strich zurücknehmen**. Danach am Handy oder in der Verwaltung. Nach dem Zurücknehmen zeigt das Terminal keine
   Summe.

Der Link öffnet nur diese Strichliste dieses Events, und nur im Zeitfenster: die Namen und die Getränke lesen und Striche setzen. Er
zeigt in der Namensliste keine Summen (erst **Geld einwerfen** nennt, was bei dieser Person offen ist), keine Event-Seite und nichts aus der Verwaltung. **Widerrufen** sperrt ihn sofort, etwa wenn ein Tablet
verloren geht. Beim Abschließen der Liste werden alle Terminal-Links von selbst widerrufen. Terminal-Links stehen nicht bei den
Speziallinks (3.10).

**Datenschutz am Terminal:**

- Das Terminal zeigt die Namen der Angemeldeten **auch dann, wenn die Teilnehmerliste nicht öffentlich ist** (Fabians Entscheidung
  vom 29.11.). Es steht vor Ort und gilt nur im Zeitfenster.
- Statt der Konto-Kennung bekommt das Terminal je Person nur die Kennung der Anmeldung.
- Im Zugriffsprotokoll steht der Schlüssel aus dem Link nie: der Server schreibt „***“, nginx lässt solche Anfragen ganz weg – wie
  bei den TV-Links.

**Gleichzeitig und doppelt:** Jeder Strich ist ein eigener Eintrag. Striche, die gleichzeitig an zwei Tablets und am Handy kommen,
gehen nicht verloren. Ein Doppeltipp zählt einmal, auch wenn das Netz hakt und die Seite die Anfrage noch einmal schickt. Nach einer
Minute ohne Antwort oder zurück bei den Namen ist ein neuer Tipp ein neuer Strich.

**Selbst zahlen, auf Vertrauen:** Jede Person wirft ihr Geld selbst in die Kassa und trägt es selbst ein. Nachzählen muss niemand.

- **Am Terminal:** Namen antippen, dann **Geld einwerfen**. Dort steht, was offen oder Guthaben ist. Danach den Betrag antippen:
  **Passend**, 5, 10, 20, 50 € oder ein eigener Betrag. Nach einem Getränk geht es auch über **Gleich zahlen**.
- **Am Handy:** Auf der Event-Seite unter **Geld eingeworfen? Hier eintragen**, nur für sich selbst.
- Mehr als offen wird **Guthaben**, die nächsten Getränke gehen davon ab. Man kann also auch vor dem ersten Getränk aufladen.
- **Vertippt:** Am Terminal lässt sich der Betrag zwei Minuten lang zurücknehmen, am Handy bis zum Abschluss der Liste. Alles andere
  storniert die Verwaltung unter **Kasse**.
- Bei jeder Zahlung steht in der Verwaltung, dass sie **selbst am Terminal** oder **selbst am Handy** eingetragen wurde. Oben steht,
  wie viel in der Kassa liegen muss. So fällt am Ende auf, wenn etwas fehlt.
- Guthaben herausnehmen kann niemand selbst, das zahlt die Verwaltung aus.
- Außerhalb des Zeitfensters und nach dem Abschluss geht Selbst-Eintragen nicht mehr.

**Summen je Person:** Oben stehen Gesamt, bezahlt und offen, darunter je Person die Striche, die Summe und **Offen**, **Bezahlt** oder
**Keine Striche**.

- **bezahlt** abhaken bucht eine **Zahlung** über das, was gerade offen ist, mit wer und wann. Das geht nur für Personen dieses
  Events. Zweimal abhaken (zwei Kassen, Doppeltipp) bucht nicht doppelt.
- Kommt danach noch ein Strich dazu, steht die Person wieder auf **Offen**, mit dem Rest. Das nächste Abhaken bucht nur den Rest als
  weitere Zahlung (**bezahlt 9,00 € in 2 Zahlungen**).
- **Haken weg** storniert nur die **letzte** Zahlung. Frühere Teilzahlungen bleiben bezahlt.
- **Freier Betrag:** Unter **Kasse** bei der Person **Bar bekommen €** eintragen oder **Offen**, **10 €**, **20 €**,
  **50 €** antippen, dann **Einnehmen**. Das geht jederzeit, auch mitten am Abend und vor dem ersten Getränk. Eingetragen wird, was
  in der Kassa bleibt, also ohne Wechselgeld. Vor dem Buchen steht da, was danach offen oder Guthaben ist.
- **Guthaben:** Zahlt jemand mehr, als offen ist, steht der Rest als **Guthaben** bei der Person, auch bei ihr am Handy. Die
  nächsten Striche zehren es auf; reicht es nicht mehr, steht sie wieder auf **Offen**.
- **Vom letzten Mal:** Guthaben oder kleine offene Beträge von der letzten Strichliste zählen bei Personen mit Website-Konto
  automatisch mit, auch am Handy und am Terminal.
- **Guthaben auszahlen:** Am Ende bei der Person antippen und das Geld zurückgeben. Mehr als das Guthaben geht nicht. Wurde etwas
  ausgezahlt, lässt sich die Zahlung davor erst stornieren, wenn die Auszahlung storniert ist.
- Ist Guthaben da, steht oben, wie viel aus der Strichliste **in der Kassa** liegen muss und wie viel davon Guthaben ist.
- Unter **Kasse** stehen bei der Person alle **Zahlungen**, neueste zuerst: Betrag, wann, wer. **Stornieren** nimmt eine bestimmte
  Zahlung zurück, ein Grund ist freiwillig. Stornierte Zahlungen bleiben durchgestrichen stehen, mit wer, wann und Grund.
- Wer abgesagt hat, aber Striche hat, steht weiter in der Liste (**nicht mehr angemeldet**).
- Zurückgenommene Striche stehen je Person als Zahl daneben (**2 zurückgenommen**).

**Jemand kommt ohne Anmeldung dazu:** Über der Liste den Namen eintragen und **Person hinzufügen** tippen. Die Person hat sofort eine
eigene Liste und nach höchstens 30 Sekunden eine Kachel am Terminal, wo sie selbst bucht. Sie zählt beim Event als anwesend und belegt
einen Platz – ist das Event voll, zuerst **Max. Teilnehmer** erhöhen. Es ist derselbe Eintrag wie **Person an der Tür** in der
Event-Leitung. Am eigenen Handy buchen nur Angemeldete mit Konto.

**Striche einsehen und korrigieren:** **Kasse** bei einer Person klappt alle ihre Striche auf: Getränk, Preis, wann, über welchen Weg
(Handy, Terminal mit Name, Verwaltung) und wer zurückgenommen hat. **Zurücknehmen** und **Nachtragen** gehen für jeden Strich.
Zurückgenommene Striche bleiben durchgestrichen stehen.

**Abschließen:** **Liste abschließen** nach dem Abend. Danach gehen am Handy und am Terminal keine neuen Striche und kein Zurücknehmen
mehr. Korrekturen macht nur noch die Verwaltung, und jede braucht einen **Grund**, der im Protokoll steht. Beim Abschließen werden
**alle Terminal-Links widerrufen**, jeder mit Eintrag im Protokoll. **Wieder öffnen** geht, falls ihr zu früh abgeschlossen habt.
Auch das steht im Protokoll. Die Terminal-Links kommen dabei nicht zurück – für ein Tablet einen neuen Link anlegen.

**Abrechnen** (#3328, Entscheidung des Obmanns vom 01.01.2027): nach dem Abschließen, unten in der Strichliste, nur die Kasse
(Bereich Finanzen). Zuerst oben alles kassieren, was noch bar kommt. Dann zeigt **Abrechnen** je Person, was passiert, und **ein**
Knopf löst alles zusammen aus:

- **Offen ab 5 €, mit Website-Konto:** eine **Rechnung** aus Dolibarr mit den offenen Getränken. Die Person bekommt „Deine Rechnung
  ist da“; das PDF mit QR-Code liegt in ihrem Konto unter **Rechnungen & Unterlagen**. Zahlt sie, wird die Zahlung in Dolibarr auf
  diese Rechnung gebucht, und die Strichliste zeigt **Bezahlt**. Mahnungen laufen wie bei allen anderen Rechnungen.
- **Offen unter 5 €:** kommt auf die **nächste Strichliste** und steht dort als „vom letzten Mal“.
- **Guthaben:** geht genauso auf die nächste Strichliste. Es gilt nur für Getränke und ist jederzeit auszahlbar.
- **Kein Website-Konto** (an der Tür, Begleitung): steht unter **Vor Ort abrechnen**. Das kassiert ihr am Abend.
- **Alle anderen mit Konto** bekommen ihre Aufstellung **Deine Getränke** per E-Mail und ins Postfach: was sie genommen und bezahlt
  haben und was mit dem Rest passiert. Sie ist keine Rechnung. Abbestellbar unter **Rechnungen**.
- **Nach dem Barverkauf storniert** (Zahlung oder Strich): Der Betrag steht schon auf dem Beleg. Damit er nicht doppelt verbucht wird,
  gibt es weder Rechnung noch Übertrag. Die Person steht unter **Vor Ort abrechnen**: bar kassieren oder auszahlen und den Beleg in
  Dolibarr richtigstellen.

Hat sich seit dem Öffnen etwas geändert, passiert nichts, und die Vorschau lädt neu. Zweimal drücken löst nichts doppelt aus.

- **Zurücknehmen:** unter **Kasse** bei der Person. Eine Rechnung nur, solange sie noch nicht in Dolibarr liegt; danach dort
  gutschreiben. Einen Übertrag nur, solange ihn keine andere Liste geholt hat.
- **Getränkekonten:** auf der Übersicht **Strichlisten** steht, wer gerade Guthaben oder etwas offen hat, und wie viel Guthaben in der
  Kassa liegt. Ein Klick führt zur letzten Liste, dort unter **Kasse** auszahlen oder kassieren. Dort steht auch die Grenze
  **Rechnung ab (€)**.
- **Damit die Rechnung gleich hinausgeht,** müssen bei den Rechnungsangaben Zahlungsziel, Zahlungsart, Konto und die Steuersätze
  bestätigt sein. Sonst bleibt sie Entwurf, und die Vorschau sagt es.

**Barverkauf in Dolibarr** (#2633, Entscheidungen des Obmanns vom 07. und 08.12.): **ein Barverkauf je Event, ohne Namen.**

- **Wer:** nur die Kasse (Bereich Finanzen), unten in der Strichliste unter **Barverkauf in Dolibarr**.
- **Wann:** erst nach **Liste abschließen**. Vorher alles kassieren und abhaken.
- **Was:** nur das Abgehakte. Wer ganz bezahlt hat, steht je Getränk und Preis auf dem Beleg, Teilzahlungen stehen zusammen in
  einer Zeile **Teilzahlungen Getränke**. Offene Beträge und stornierte Zahlungen kommen nicht auf den Beleg. Was auf
  einer Rechnung steht oder auf die nächste Liste geht, auch nicht. Übriges Guthaben ist kein Verkauf: Es kommt erst auf den Beleg
  der Liste, auf der es vertrunken wird. Wurde vom letzten Mal Offenes bezahlt, steht es als **Getränke vom letzten Mal** dabei.
- **Buchen:** Kassakonto wählen (nur Konten der Art **Kasse**) → **In Dolibarr buchen** → bestätigen. Dolibarr bekommt eine freigegebene Rechnung an
  **Barverkauf Getränke** (legt die Website beim ersten Mal an), bar bezahlt auf das gewählte Konto. Belegdatum ist der letzte
  Tag des Events. Den Steuersatz übernimmt jede Zeile vom Produkt in Dolibarr, eigene Einträge gehen ohne Steuer.
- **Lager:** bucht schon jeder Strich ab, der Beleg zieht nichts ein zweites Mal ab. Ohne gewähltes Lager wurde nichts abgebucht.
- **Klappt es nicht** (Dolibarr weg, Recht fehlt): Grund lesen, beheben, **Noch einmal buchen**. Es entsteht nie ein zweiter
  Beleg und keine zweite Zahlung. Liegt der Beleg schon in Dolibarr, wird er mit **seinem** Betrag fertig gebucht; was seither
  abgehakt wurde, steht als Unterschied da.
- **Nach der Buchung** noch abgehakt oder zurückgenommen: Die Verwaltung zeigt den Unterschied, nachgetragen wird in Dolibarr von Hand.
- **Rechte in Dolibarr** für den Website-Benutzer: Rechnungen erstellen und freigeben, Zahlungen erfassen, Bankkonten einsehen,
  Geschäftspartner anlegen. Dazu ein Kassakonto und die Zahlungsart **Bar**.

**Statistik für die Kasse** (#2633, Entscheidung vom 30.11.): **nur Finanzen** (Vorstand bzw. Kassier). Die Turnierleitung sieht
sie nicht, Mitglieder sehen am Handy weiter nur ihre eigene Summe. Eine öffentliche Rangliste gibt es nicht.

- **Je Event:** unter **Admin → Finanzen → Strichlisten** → Event, unter der Strichliste **Statistik für die Kasse**. Oben Striche,
  Gäste mit Strichen, Summe und die Stunde mit den meisten Strichen. Darunter:
  - **Verbrauch je Getränk** – meistgetrunken zuerst, Grundlage für den Einkauf,
  - **Verlauf über den Abend** – Striche je Stunde in Wiener Zeit, Stunden ohne Strich mit 0 (über mehrere Tage mit Datum),
  - **Je Person und Getränk** – wer wie viel wovon, nach Namen.
- **Vergleich zwischen Events:** auf der Übersicht **Strichlisten** unten – je Event Gäste mit Strichen, Striche, Striche je Gast,
  Summe und die meistgetrunkenen Getränke. Getränke gleichen Namens zählen über die Events zusammen.
- **Zurückgenommene Striche** zählen nicht. Sie stehen nur als Anzahl da und bleiben im Protokoll (**CSV alle Striche**).
- **Zahlungen:** bezahlt gesamt, wie viele Zahlungen, wie viele Personen in mehreren Teilen bezahlt haben und wie viele storniert
  sind. **CSV je Person** nennt dazu je Person bezahlt und die Zahl der Zahlungen.
- **Geschwärzte Namen** (Kontolöschung, Frist bei Begleitungen und Gästen an der Tür) bleiben geschwärzt und stehen kursiv am Ende
  der Tabelle. Ihre Zahlen zählen weiter mit.
- **CSV:** **CSV je Person** (je Getränk eine Spalte), **CSV je Stunde**, **CSV Verbrauch** und auf der Übersicht **CSV Vergleich**.
  Nur Namen, keine Mail-Adresse und keine Konto-Kennung. Jeder Abruf steht im Protokoll.

**CSV:** **CSV je Person** liefert Name, Striche, Summe, bezahlt, offen und wer wann abgehakt hat. **CSV alle Striche** liefert jeden
Strich mit Zeitpunkt, Weg, Gerät und Rücknahme. **CSV alle Zahlungen** liefert jede Zahlung mit Betrag, wann, wer abgehakt hat
und, falls storniert, wann, von wem und warum. Das Datum ist amtlich („31.12.2026 23:45“), Beträge stehen als Zahl („3,50“).
Mail-Adressen stehen nicht drin. Jeder Abruf steht im Protokoll.

**Datenschutz:** Striche und Zahlungsstand gehören zur Person. Die Auskunft (Datenexport im Profil) nennt die eigenen Striche, den
Stand **bezahlt** und jede eigene Zahlung (Betrag, wann, storniert), auch Rechnung und Übertrag. Beim Löschen des Kontos bleiben Beträge und Zählung für die Kasse des Vereins, der Name wird überschrieben, wie bei
den Anmeldungen. Aufbewahrt wird wie die Anmeldungen, mit dem Event. Der Barverkauf in Dolibarr enthält keine Namen. Ein Event mit
Strichen (auch zurückgenommenen) oder einem **bezahlt** lässt sich nicht löschen, nur absagen.

In der App folgt die Strichliste in einem eigenen App-Paket. Die Daten liefert die Event-Seite schon mit (`tally`). Den Bestand
(„Nur noch X“, Stempel „Ausverkauft“) zeigt die App noch nicht; einen Tipp auf ein leeres Getränk lehnt der Server dort mit
„… ist ausverkauft“ ab.

### 3.15 Vereinsinternes Event an ein öffentliches hängen

Beispiel: Die **Tiroler Frühjahrsmesse** ist öffentlich, mit öffentlichem Turnier. Danach gibt es für die Aussteller aus dem Verein
eine **private LAN-Party**. Die LAN ist ein ganz normales Event – mit eigener Anmeldung, eigener Zeit, eigenen Plätzen und eigener
Strichliste. Neu ist nur, dass sie zur Messe **gehört**.

So geht's:

1. Die LAN als eigenes Event anlegen (3.1) und rechts die **Sichtbarkeit** auf **Nur Vereinsmitglieder** (oder **Nur intern**) stellen.
2. Im Formular der LAN den Kasten **Gehört zu Event** öffnen und die Messe wählen. Die Suche findet das Event nach Name oder Slug.
   **Gehört zu keinem Event** löst den Bezug wieder.
3. **Speichern.**

Was danach passiert:

- **Seite der Messe:** Nach dem Ablauf steht der Kasten **Dazu gehört** mit Titel, Zeit, Ort, dem Schild **Nur Vereinsmitglieder**
  bzw. **Nur intern** und dem Link zur LAN. Den Kasten sieht nur, wer die LAN sehen darf. Das sind dieselben Regeln wie auf der
  Seite der LAN selbst: Mitglieder bei „Nur Vereinsmitglieder“, die Vereinsverwaltung bei „Nur intern“, die Turnierleitung bei
  beidem außer „Nur intern“, dazu alle mit einem gültigen **Speziallink** der LAN.
- **Außenstehende sehen nichts:** Gäste und Community ohne Mitgliedschaft sehen auf der Messe-Seite keinen Kasten, keinen Titel und
  keinen Hinweis. Auch Liste, Suche, Kalender, Abo, ICS-Datei, Sitemap und die Vorschau beim Teilen der Messe zeigen die LAN nicht.
  Für die LAN selbst gelten die Regeln ihrer Sichtbarkeit wie bei jedem Event.
- **Seite der LAN:** Unter dem Titel steht **Teil von: Tiroler Frühjahrsmesse** mit Link – sofern die Person die Messe sehen darf.
- **Entwürfe und abgesagte** Unter-Events stehen nie im Kasten. Die Verwaltung sieht sie trotzdem: Im Formular der Messe zeigt der
  Kasten **Gehört zu Event** die Unter-Events mit Status, auch Entwürfe und abgesagte – jeder Person die, die sie sehen darf. Die
  Turnierleitung ohne Bereich Vereinsverwaltung sieht ein Unter-Event mit **Nur intern** dort nur als Zahl („Dazu gehören 2 weitere
  Events, die du nicht sehen darfst“). Hängt ein Event an einem Haupt-Event, das sie nicht sehen darf, steht das ohne Namen da, und
  den Bezug ändert, wer beide Events sieht.

**Nicht-Mitglieder dabei?** Wer kein Mitglied ist (zum Beispiel ein Aussteller von außen), bekommt wie bisher einen **Speziallink
der LAN** (3.10). Der Link führt direkt auf die LAN-Seite, dort steht auch der Rückverweis zur Messe. Auf der Messe-Seite selbst
sieht die Person den Kasten nicht: Der Rückverweis nimmt den Speziallink bewusst nicht mit, damit er beim Teilen der Messe-Adresse
nicht weitergegeben wird. Wer mit Begleit-Link und verknüpftem Konto kommt (3.5), sieht die LAN auch im Kasten.

Regeln, die der Server prüft:

- Ein Event kann nicht zu sich selbst gehören.
- **Nur eine Ebene:** Ein Unter-Event hat selbst keine Unter-Events, und ein Event mit Unter-Events hängt an keinem anderen.
- Das Haupt-Event muss es geben und darf nicht **archiviert** sein.
- Wer das Event bearbeiten darf, setzt auch das Feld – aber nur auf ein Haupt-Event, das die Person selbst sehen darf. Ein Event,
  das sie nicht sehen darf, gilt dabei als nicht vorhanden.
- **Messe gelöscht oder archiviert:** Die Unter-Events bleiben bestehen und verlieren nur den Bezug. Sie stehen danach für sich.

Ein Event ohne Unter-Events sieht aus wie vorher. In der App folgt der Kasten in einem eigenen App-Paket.

### 3.16 Helfer: Turnier-Helfer, Dienstplan und Dolibarr-Schichten

„Helfer“ meint drei verschiedene Dinge. Sie hängen nicht voneinander ab: Wer im Dienstplan steht, bekommt dadurch keine Rechte im
Turnier, und wer Turnier-Helfer ist, steht dadurch in keinem Dienstplan.

| Was | Wofür | Wo | Mehr dazu |
| --- | --- | --- | --- |
| **Turnier-Helfer** | **Rechte**: Die Person darf in einem Turnier oder einer Fast Lap mithelfen (Check-in, Ergebnisse, Stationen, je nach Rolle) – ohne Uhrzeit | Turnier öffnen → Reiter **Helfer**; bei der Fast Lap der Kasten **Fast-Lap-Helfer** | [Admin 3.7](admin.md#37-helfer-moderation--und-mein-dienst), [Helfer am Turniertag](helfer.md) |
| **Dienstplan am Event** | **Einteilung**: wer wann in welchem Bereich ist, mit Uhrzeit und Pausen; die Eingeteilten sehen ihren Dienst unter **Mein Dienst** | Event bearbeiten → rechts Kasten **Dienstplan** → **Dienstplan öffnen**; alle Pläne unter Admin → eSports → **Dienstpläne** | [Dienstplan für Helfer](dienstplan.md) |
| **Helferdienste aus Dolibarr** | Der alte Weg: Schichten und Plätze legt der Verein in Dolibarr an, Mitglieder fragen unter **Mein Bereich → Verein → Helfen** an | Dolibarr | [Verein 3.8](verein.md#38-helferdienste) |

- **Für neue Events** teilt ihr Helfer im **Dienstplan** ein. Er ersetzt künftig den Helfer-Aufruf über Dolibarr.
- **Dolibarr-Schichten** gelten nur noch für ältere Events und für Veranstaltungen, die es nur in Dolibarr gibt.
- Der Kasten **Dienstplan** im Event zeigt nur den Stand („Noch kein Plan …“ bzw. Stand, Bereiche und Personen) und den Weg zur eigenen
  Seite des Plans. Wird das Event verschoben, steht dort **Verschoben – Dienstplan prüfen**. Alles Weitere steht im Kapitel
  [Dienstplan für Helfer](dienstplan.md).

### 3.17 Druck-PDFs: Flyer und Plakat

Im Event unter **Druck-PDFs** (#2781) entstehen druckfertige Dateien für die Druckerei – keine Vorlage mehr von Hand.

- **Flyer A6** und **Flyer A5**, doppelseitig. Vorn: Titelbild, Name, Datum, Uhrzeit, Ort und der erste Absatz der
  Beschreibung als Kernbotschaft. Hinten: das Programm (die Turniere des Events mit Startzeit und Spiel, ohne Turniere
  die Zeilen aus **Programm / Tagesablauf**), der QR-Code zur Event-Seite, die Kanäle aus dem Footer und die Sponsoren.
- **Plakat A3** und **Plakat A2**: Bild, Spiel, Name, Datum, Beginn, Ort, Plätze und der QR-Code zur Anmeldung.
- **Aussehen** wie der Stations-Aufsteller: türkise Kante oben, Logo mittig, Text mittig, über dem QR-Code der Aufruf
  in Großbuchstaben (aus „Jetzt anmelden“ wird `SCANNEN UND ANMELDEN`, aus „Alle Infos“ `SCANNEN FÜR ALLE INFOS`, ein
  eigener Aufruf steht ebenfalls in Großbuchstaben), darunter die Adresse. Sponsoren stehen unter `UNTERSTÜTZT VON` in
  weißen Feldern (Flyer höchstens 4, Plakat höchstens 6), ohne Sponsoren steht die Vereinszeile. Der Flyer zeigt
  höchstens 8 Programmpunkte, der Rest steht als „+ … weitere – alles online“ da.
- **Woher die Daten kommen:** aus den gespeicherten Angaben – erst **Speichern**, dann herunterladen. Das Bild ist
  das Kopfbild (Fokuspunkt gilt); ein Kopfbild im Stil „Logo“ füllt keine Fläche, dann steht der dunkle Vereinsgrund da.
- **Druck-Einstellungen** (oben im Abschnitt, eigener Knopf **Druck-Einstellungen speichern**): ein eigenes **Bild für
  den Druck** mit Bildausschnitt, eigener **Titel**, **Zeile über dem Titel**, **Kernbotschaft** (höchstens 220 Zeichen)
  und **Aufruf beim QR-Code**. Leere Felder übernehmen die Event-Angaben, die grau im Feld stehen. Gilt nur für Flyer
  und Plakat, die Event-Seite bleibt, wie sie ist. Das Druckbild nutzen auch die Plakate und Aufsteller der Turniere
  des Events, wenn ein Turnier kein eigenes Bild hat.
- **Sponsoren:** nur freigegebene – aktiv, Vertrag läuft, „auf PDFs“ an. In den Druck-Einstellungen wählbar:
  - **Wie beim Event:** mit eigener Auswahl am Event nur diese, sonst die dem Event zugeordneten. Ist „Sponsoren
    zeigen“ aus oder das Event nicht vom Verein, entfällt das Band.
  - **Eigene Auswahl nur für den Druck:** genau die angehakten (weiterhin nur freigegebene).
  - **Keine Sponsoren auf dem Druck.**

  Reihenfolge immer nach Stufe, die Partner des Events dahinter. Die Auswahl gilt auch für die Turniere des Events.
- **Vorschau:** Fassung wählen, dann steht die Seite als Bild im Endformat da (beim Flyer Vorder- und Rückseite zum
  Blättern). Nach dem Speichern der Druck-Einstellungen lädt sie neu.
- **Bildschirm-PDF (Mail, Social):** dieselbe Fassung in RGB, ohne Beschnitt und klein genug zum Anhängen. Nicht für
  die Druckerei.
- **Druck prüfen** baut alle Fassungen und meldet, was im Druck schwach wird: ein Bild unter 150 dpi im jeweiligen
  Format (Ziel 300 dpi), ein zu kleiner QR-Code, kein Foto, keine Sponsoren, kein Datum. Dazu liest die Prüfung jeden
  QR-Code aus dem fertigen Blatt zurück; lässt er sich nicht lesen oder führt er woanders hin, steht das als Warnung da.
- **Technik:** Endformat plus 3 mm Beschnitt rundum (TrimBox und BleedBox stehen im PDF), Text mindestens 5 mm (Flyer)
  bzw. 10 mm (Plakat) vom Rand, Farben in CMYK (Türkis C73 M13 Y0 K0), Gesamtfarbauftrag unter 300 %, Schriften Asap
  und Rajdhani eingebettet, QR-Code als Vektor in reinem Schwarz. Bei der Druckerei das Endformat bestellen, nicht das
  Format mit Beschnitt.
- **Noch nicht dabei:** PDF/X-4 mit Farbprofil (ISO Coated v2 300 %). Bis dahin prüft die Druckerei-Vorschau beim
  Hochladen.

Plakat und Stations-Aufsteller eines einzelnen Turniers stehen im Turnier, siehe [Turniere](turniere.md) (3.8).

### 3.18 Erinnerung am Tag vorher

Im Event unter **Erinnerung am Tag vorher** (#1676):

- **Einschalten:** „Am Tag vorher um 17 Uhr an Angemeldete und Turnier-Spieler erinnern“. Aus ist die Vorgabe.
- **Kurzer Gruß** und **Anfahrt und Parken** (je höchstens 500 Zeichen) stehen in der Nachricht.
- **Packliste je Spiel:** Spiel wählen, eine Zeile je Punkt (höchstens acht). Die Person bekommt „Mitbringen“ des Events plus die
  Zeilen der Spiele, für die sie – selbst oder mit ihrem Team – bei einem Turnier dieses Events angemeldet ist. Doppeltes
  („Headset“ und „headset“) steht nur einmal da.

Die Nachricht kommt am Vortag um 17:00 Wiener Zeit, wenn das Event am nächsten Tag beginnt: „Morgen ist es so weit“ mit Einlass
bzw. Beginn, Gruß, Packliste, Ort und Anfahrt. Sie geht an alle, die beim Event dabei sind (angemeldet oder eingecheckt), und an
alle, die bei einem Turnier des Events spielen – selbst oder im Team, mit Aufstellung nur die Aufgestellten. Das klappt auch ohne
eigene Anmeldung am Event. Wer beim Event auf der Warteliste steht, aber ein Turnier spielt, bekommt sie auch. Nur Warteliste
ohne Turnier und Personen ohne Konto bekommen nichts. Glocke, Push und Mail richten sich nach dem Thema **Turnier-Updates** in den
Benachrichtigungen der Person; die Mail wird nie gesammelt. Je Person kommt sie genau einmal, auch wer bei Event und Turnier
angemeldet ist. Wird das Event auf einen anderen Tag verschoben, kommt am neuen Vortag eine neue Erinnerung. Abgesagte Events
und Entwürfe erinnern nicht, abgesagte, archivierte und Entwurfs-Turniere zählen nicht mit. Die Erinnerung gilt als wichtig: Wer
nur Wichtiges zulässt, bekommt sie trotzdem. Die Mail hat eine eigene Vorlage „Event: Erinnerung am Tag vorher“.

- **Online-Events:** Ort und Anfahrt fallen weg.
- **Einmal heißt einmal:** Die Person wird vor dem Versand als erinnert vermerkt. Der Vermerk wird 14 Tage nach Beginn
  gelöscht. Klappt der Versand bei einer Person nicht (etwa eine kurze Störung), kommt kein zweiter Versuch – lieber einmal zu wenig als doppelt.
- **Abschalten:** Wer unter **Turnier-Updates** alles ausschaltet, bekommt auch diese Erinnerung nicht.

---

## 4. Wenn etwas nicht klappt

| Fehlerbild | Ursache | Lösung |
| --- | --- | --- |
| Das Event ist nicht zu sehen | Es steht noch auf **Entwurf**, oder die **Sichtbarkeit** schließt die Person aus | Status auf **Angekündigt**, Sichtbarkeit prüfen; für Einzelne einen Speziallink geben |
| „Dieses Event ist nicht öffentlich zugänglich“ | Die Person darf das Event nicht sehen (Community, Mitglieder, intern) | Sichtbarkeit ändern oder Speziallink |
| Kasten „Dazu gehört“ fehlt auf der Messe-Seite | Die Person darf das Unter-Event nicht sehen, oder es ist ein **Entwurf** bzw. **abgesagt** | Status des Unter-Events prüfen; Nicht-Mitgliedern einen Speziallink des Unter-Events geben (3.15) |
| „Zu welchem Event das gehört, änderst du im Event unter „Programm““ | Im Turnier bzw. in der Fast Lap (oder über die Schnittstelle) wurde ein anderes Event gewählt | Im Event unter **Programm** hinzufügen oder lösen (3.4) |
| „Welche Sponsoren beim Event erscheinen, legt die Redaktion beim Sponsor fest“ | Am Event wurde eine eigene Sponsorenauswahl geschickt (etwa über die Schnittstelle) | Beim Sponsor unter **Events** auswählen ([Inhalte 3.6](inhalte.md#36-sponsoren-und-sponsor-werden)) |
| Alter Link auf das Event zeigt ein anderes Event | Das Event wurde umbenannt, und ein neues Event hat später den alten Namen bekommen | Gewollt: Die Adresse gehört dem, das sie gerade trägt. Den neuen Link weitergeben (3.1) |
| „… lassen sich nicht verschachteln“ beim Speichern | Das gewählte Haupt-Event gehört selbst schon zu einem anderen, oder dieses Event hat eigene Unter-Events | Nur eine Ebene: das oberste Event wählen (3.15) |
| Kein Anmelden-Knopf | Haken Anmeldung aus, Frist noch nicht offen oder schon vorbei, Entwurf, oder es gibt einen externen Anmeldelink | Haken, **Anmeldung öffnet** und **schließt** prüfen |
| „Die Anmeldung ist aktuell nicht offen“ | Außerhalb der Frist | Fristen im Kasten Anmeldung ändern |
| Person landet auf der Warteliste | Alle Plätze (mit Begleitpersonen) sind vergeben | **Max. Teilnehmer** erhöhen oder die Person unter **Anmeldungen & Einlass** nachrücken lassen |
| Platz frei, aber niemand rückt nach | Gewollt: Plätze können etwas kosten, die Leitung entscheidet | Unter **Anmeldungen & Einlass** bei **1 Platz frei** auf **Zur Warteliste** und **Nachrücken** |
| „Das Event ist voll“ bei **Person an der Tür** | Alle Plätze sind vergeben | **Max. Teilnehmer** erhöhen oder eine Anmeldung stornieren |
| Knopf **Anm.** fehlt, **Extern** steht in der Liste | Das Event hat einen externen Anmeldelink | Gewollt; die Anmeldungen stehen auf der anderen Seite. Sonst den Link entfernen |
| Status **Anmeldung geschlossen** fehlt in der Auswahl | Ob die Anmeldung offen ist, rechnet die Seite aus den Fristen | **Anmeldung schließt** auf jetzt setzen |
| Punkte nach zurückgenommenem Check-in noch da | Die Jahreswertung ist schon abgeschlossen | Gewollt: abgeschlossene Wertungen bleiben |
| „Kapazität wäre überschritten“ beim Nachrücken | Nicht genug freie Plätze | Plätze erhöhen oder erst eine andere Anmeldung stornieren |
| Person kann nicht mehr stornieren | Das Event hat begonnen oder sie ist schon eingecheckt | Unter **Anmeldungen & Einlass** in den Details den Status auf **Storniert** setzen |
| „Die Zahl der Empfänger hat sich geändert“ | Zwischen Vorschau und Senden hat sich jemand an- oder abgemeldet | Neue Zahl prüfen und noch einmal senden |
| „Gerade ist schon eine Nachricht an alle hinausgegangen“ | Innerhalb einer Minute wurde schon eine Nachricht geschickt | Kurz warten; doppelt antippen schickt nicht zweimal |
| Mehrere Tage speichern nicht | Weniger als zwei Tage, doppeltes Datum, Beginn gleich Ende, Einlass nach dem Beginn | Die Meldung unter den Tagen lesen und korrigieren |
| Event gilt nachts als „nicht laufend“ | Bei mehreren Tagen zählen nur die Tageszeiten | Gewollt; Zeiten je Tag prüfen |
| Titel steht auf der Seite doppelt | Die Beschreibung beginnt mit dem Titel | Erste Zeile der Beschreibung löschen |
| Kein Rückblick nach dem Event | Das Event ist abgesagt, noch nicht vorbei, oder die Ergebnisse sind nicht veröffentlicht | Status und Turniere prüfen: Turnier auf **Beendet** bzw. **Ergebnisse veröffentlicht** |
| Foto-Abschnitt fehlt | Das Album ist leer oder nicht am Event verknüpft | Album mit dem Event verknüpfen und Bilder hochladen |
| Newsletter geht nicht hinaus | Event ist **Nur intern**, noch Entwurf, oder schon verschickt | Kasten **Verteilen** lesen |
| „Nochmal senden“ fehlt | Nur Redaktion und System dürfen ein zweites Mal senden | Redaktion fragen |
| Abschnitt Kosten fehlt | Es gibt einen externen Anmeldelink, oder die Anmeldung ist aus | Link entfernen bzw. Anmeldung einschalten |
| Kosten lassen sich nicht ändern | Dafür ist der Bereich **Finanzen** nötig | Rechte klären ([Rollen](../ROLLEN.md)) |
| Persönliches Abo zeigt nichts | Die Adresse wurde neu erzeugt oder das Abo abgeschaltet | Unter **Mein Kalender** bzw. **Mein Bereich → Konto & Sicherheit → Kalender-Abo** **Neu erzeugen** und im Kalender die neue Adresse eintragen |
| Termin fehlt in „Mein Kalender“ | Abgemeldet, abgesagt oder „Nur intern“ | Gewollt; Abgesagtes und Internes stehen nie darin |
| Der Abo-Hinweis kommt nicht mehr | Er erscheint je Konto nur einmal und nie mit aktivem Abo | Abo über **Mein Kalender** einrichten |
| Freunde-Abschnitt fehlt | Keine bestätigten Freunde angemeldet, oder sie teilen ihre Anmeldungen nicht | Gewollt; jede Person steuert es selbst |
| „Für dieses Event gibt es noch … Anmeldungen“ beim Löschen | Löschen geht nur ohne Anmeldungen | Status **Abgesagt** speichern (alle werden informiert), dann löschen |
| „Zu diesem Event gibt es schon eine Rechnung“ beim Löschen | Die Anmeldungen bleiben als Nachweis der Rechnung | Event absagen bzw. **Archiviert** setzen statt löschen |
| „Ein Turnier dieses Events hat noch Anmeldungen“ beim Löschen | Ein verknüpftes Turnier hat noch Anmeldungen | Das Turnier aus dem Programm lösen oder dort die Anmeldungen klären |
| Absage wieder zurückgenommen, Anmeldungen fehlen | Die Absage hat alle Anmeldungen storniert | Gewollt; die Personen melden sich neu an |
| Max. Teilnehmer: Fehler beim Speichern | 0 oder eine negative Zahl | Feld leeren (unbegrenzt) oder eine Zahl ab 1 eintragen |
| „Die Frist für die Mindestzahl muss mindestens 1 Stunde vor dem Beginn des Events liegen“ | Frist zu nah am oder nach dem Beginn, oder der Beginn wurde verschoben | Frist früher setzen oder den Beginn prüfen |
| „Die Mindestzahl … ist größer als die Plätze“ | Mindestanzahl über **Max. Teilnehmer** – sie würde nie erreicht | Mindestanzahl senken oder Plätze erhöhen |
| Mindestanzahl lässt sich nicht einschalten | Externer Anmeldelink oder Anmeldung aus – die Website zählt dann nichts | Anmeldung auf der Website einschalten |
| „Bitte zuerst die Mindestanzahl ausschalten“ | Anmeldung aus oder externer Link, während eine Mindestanzahl gespeichert ist (etwa über die Schnittstelle) | Mindestanzahl ausschalten, dann die Anmeldung ändern; das Formular macht das beim Speichern selbst |
| Absagen geht nicht, „Bitte einen Grund angeben“ | Bei einer Mindestanzahl ist der Grund Pflicht (sonst freiwillig) | Grund mit mindestens 5 Zeichen eintragen |
| Kein Hinweis „Zu wenige Anmeldungen“ | Frist noch nicht vorbei, genug dabei, Event schon begonnen oder abgesagt – oder der Hinweis kam schon (einmal je Frist) | Stand im Kasten **Anmeldung** lesen |
| **Auf Plan B umschalten** fehlt oder ist grau | Pläne noch nicht gespeichert, oder er gilt schon | Erst **Speichern**, dann umschalten |
| „Inzwischen ist Plan B aktiv“ | Jemand anderer hat gerade umgeschaltet | Seite neu laden und prüfen, ob noch umgeschaltet werden muss |
| **Ausweichort hinterlegen** fehlt | Das Event hat mehrere Standorte oder ist online | Standorte entfernen; online gibt es keinen Ort |
| Person kann nicht abstimmen | Sie steht auf der Warteliste, ist abgemeldet oder nicht angemeldet | Gewollt; nach dem Nachrücken geht es |
| Begleitung kann nicht abstimmen | Kein verknüpftes Konto, die Abstimmung steht auf **Nur die Angemeldeten**, oder die Anmeldung steht auf der Warteliste | Begleitung meldet sich an und verknüpft den Link; die Einstellung lässt sich nur ändern, solange niemand abgestimmt hat |
| „Es wurde schon abgestimmt – wer abstimmt, lässt sich nicht mehr ändern“ | Es gibt schon Stimmen | Gewollt; bei Bedarf eine neue Abstimmung anlegen |
| Link der Begleitung geht nicht mehr | Abgemeldet oder storniert (auch wenn die Anmeldung zurückkam), Begleitung entfernt, neuer Link, Konto verknüpft, Event abgesagt oder eine Woche vorbei | Gewollt; die anmeldende Person erstellt einen neuen Link bzw. die Begleitung meldet sich mit ihrem Konto an |
| Ein fremdes Konto hat den Link verknüpft | Der Link wurde weitergegeben | **Verknüpfung lösen** (anmeldende Person) bzw. **Lösen** (Leitung), dann neuen Link schicken |
| „Bestätige zuerst deine E-Mail-Adresse“ beim Mailen | Die eigene Adresse ist nicht bestätigt | Adresse bestätigen; den Link kann man ohne Mail weitergeben |
| „Die Mail ist gerade erst hinausgegangen“ oder „schon viele Einladungen“ | Grenze je Begleitung oder je Konto | Kurz warten oder den Link selbst weitergeben |
| „Die Zahl allein lässt sich nicht mehr ändern“ | Die Anmeldung führt Begleitpersonen mit Namen | Die Liste unter **Anmeldung ändern** ändern; die Leitung entfernt einzeln |
| „Die Frist ist vorbei – die Abstimmung ist zu“ | Die Frist ist erreicht oder die Abstimmung beendet | Gewollt; Frist unter **Bearbeiten** verlängern, solange sie noch läuft |
| „Eine neue Frist öffnet sie nicht wieder“ | Die Abstimmung ist schon beendet oder abgelaufen | Gewollt; bei Bedarf eine neue Abstimmung anlegen |
| „Weniger erlauben geht nicht mehr“ | Jemand hat schon mehrere Antworten gewählt | Die Zahl so lassen, oder eine neue Abstimmung anlegen |
| „Inzwischen wurde umgeschaltet – bitte neu laden“ | Jemand anderer hat den Ort-Plan umgeschaltet, während die Maske offen war | **Neu laden**, Änderungen am Ort noch einmal eintragen |
| Ausweichorte lassen sich nicht einzeln bis auf einen entfernen | Pläne brauchen mindestens zwei Orte | **Ausweichorte entfernen** tippen – der Plan, der gilt, bleibt als Ort |
| Antwort lässt sich nicht entfernen | Für sie gibt es schon Stimmen | Nur die Beschriftung ändern, oder die Abstimmung löschen und neu anlegen |
| „Gerade wird das Ergebnis einer Abstimmung festgeschrieben – bitte gleich noch einmal absagen“ | Eine abgelaufene Abstimmung wird im selben Moment eingefroren oder hängt kurz | Ein paar Sekunden warten und noch einmal absagen; gespeichert war noch nichts |
| Keine Erinnerung vor der Frist angekommen | Keine Frist, **Keine Erinnerung** gewählt, die Abstimmung ist kürzer als der Vorlauf, die Person hat schon abgestimmt, oder sie hat Turnier-Updates abgeschaltet | Einstellung in der Liste lesen („Erinnerung …“); die Person prüft ihre Benachrichtigungen |
| Erinnerung lässt sich nicht mehr ändern | Sie ist schon hinausgegangen („Erinnert am …“) | Gewollt: je Person und Abstimmung genau eine |
| „Dolibarr ist nicht eingerichtet“, „nicht erreichbar“ bzw. „zu langsam“ bei den Getränken | Keine Anbindung, Dolibarr gerade weg oder überlastet | Getränk als **eigenen Eintrag** aufnehmen; später aus Dolibarr ergänzen |
| Ein Getränk fehlt in der Auswahl aus Dolibarr | Es gibt eine Kategorie **Getränke** und es steht nicht darin, oder es ist eine Leistung | In Dolibarr in die Kategorie **Getränke** legen |
| Neuer Preis aus Dolibarr kommt nicht an | Die Liste hält den Preis vom Hinzufügen fest | **Aus Dolibarr neu übernehmen** tippen; alte Striche behalten ihren Preis |
| Getränk ohne Bild, „kein Bild“ am Getränk | Das Produkt hat in Dolibarr unter **Verknüpfte Dateien** keine Bilddatei | In Dolibarr ein PNG oder WebP hinzufügen, dann **Aus Dolibarr neu übernehmen** |
| „kein PNG oder WebP“, „ein SVG“ oder „keine lesbare Bilddatei“ | Die erste Bilddatei ist ein JPG, ein SVG oder etwas anderes mit falscher Endung | Als PNG oder WebP mit durchsichtigem Hintergrund exportieren und an die erste Stelle legen, dann neu übernehmen |
| „größer als 1 MB“, „zu klein“ bzw. „größer als 2048 px“ | Das Bild passt nicht zur Vorgabe | Auf 512 × 512 px bringen (höchstens 1 MB), dann neu übernehmen bzw. neu hochladen |
| „Dolibarr war beim Laden des Bilds nicht erreichbar“ bzw. „zu lange gebraucht“ | Dolibarr gerade gestört oder langsam | Später **Aus Dolibarr neu übernehmen**; ein bisheriges Bild bleibt solange |
| „darf die Dateien der Produkte nicht lesen“ | Dem Website-Benutzer in Dolibarr fehlt das Recht **Produkte lesen** | Recht in Dolibarr ergänzen |
| Neues Bild in Dolibarr kommt nicht an | Das Bild ist eine Momentaufnahme wie der Preis | **Aus Dolibarr neu übernehmen** tippen |
| Getränk lässt sich nicht entfernen | Es hat schon Striche | Haken **aktiv** weg, dann ist es aus der Auswahl |
| Name fehlt am Terminal | Die Person steht auf der Warteliste, ist abgemeldet oder ihr Konto ist gelöscht | Nachrücken lassen; an der Tür Eingetragene stehen mit „an der Tür“ da |
| „Dieser Terminal-Zugang gilt nicht (mehr)“ | Link widerrufen oder falsch kopiert | Neuen Terminal-Link anlegen und am Tablet öffnen |
| „Die Strichliste öffnet …“ bzw. „… ist am Handy und am Terminal zu“ | Außerhalb des Zeitfensters (zwei Stunden vor Beginn bis zwölf Stunden nach dem Ende) | Gewollt; Korrekturen in der Verwaltung gehen immer |
| Am Handy fehlt **Zurücknehmen** bei einem Strich | Der Strich kam vom Terminal oder von der Verwaltung | Gewollt; die Verwaltung korrigiert unter **Kasse** |
| Kassier sieht die Strichliste nicht in der Event-Maske | Die Event-Maske braucht den Bereich Turniere | **Admin → Finanzen → Strichlisten** öffnen |
| „Am Terminal geht Zurücknehmen nur gleich nach dem Tippen“ | Mehr als zwei Minuten her, oder der Strich kam von einem anderen Tablet | Am Handy (eigene Handy-Striche) oder in der Verwaltung unter **Kasse** zurücknehmen |
| „Die Strichliste ist abgeschlossen“ | Die Liste ist zu | Korrektur in der Verwaltung mit Grund, oder **Wieder öffnen** |
| „… hat Striche oder Zahlungen – so ein Event lässt sich nicht löschen“ | Striche (auch zurückgenommene) und „bezahlt“ sind Geld mit Nachweis | Event absagen bzw. **Archiviert** setzen |
| Stempel **Ausverkauft** am Terminal, aber es ist noch etwas da | Dolibarr kennt den Nachschub noch nicht | Ware in Dolibarr ins gewählte Lager einbuchen, dann **Bestand neu lesen**; bis dahin trägt die Verwaltung nach |
| Bestand: „fehlt das Recht „Warenlager und Lagerbestände einsehen““ bzw. „„Warenlager erstellen/bearbeiten““ | Dem Website-Benutzer in Dolibarr fehlt das Recht im Modul Lager | Recht ergänzen, dann **Bestand neu lesen** und **Fehlgeschlagene erneut senden** – das holt alle vorgemerkten Buchungen nach; bis dahin ohne Anzeige und ohne Sperre bei 0 |
| Bestand: „Schreiben in Dolibarr ist aus“ | Modus nicht „live“ oder Schreibzugriff aus | Einstellungen → Dolibarr; bis dahin ohne Bestand |
| Buchung **fehlgeschlagen**: „meist zu wenig Bestand im Lager“ | Nachgetragen, obwohl Dolibarr 0 kennt | Ware in Dolibarr einbuchen, dann **Fehlgeschlagene erneut senden** |
| Buchung **fehlgeschlagen**: „chargen- bzw. seriennummernpflichtig“ | Das Produkt verlangt in Dolibarr eine Charge, die Strichliste kennt keine | In Dolibarr beim Produkt die Chargen-/Seriennummernpflicht abschalten, dann **Fehlgeschlagene erneut senden** |
| Buchung **fehlgeschlagen**: „Nachsehen in Dolibarr brachte keine eindeutige Antwort“ | Nach einer verlorenen Antwort ließ sich nicht sicher klären, ob die Bewegung schon gebucht ist – lieber gar nicht als doppelt | In Dolibarr unter Lagerbewegungen nach dem genannten Code sehen; Adresse und Proxy der Anbindung prüfen, dann **Fehlgeschlagene erneut senden** |
| Buchungen bleiben **offen** | Dolibarr ist gerade nicht erreichbar | Nichts tun – sie werden nachgeholt; nach mehreren Fehlversuchen stehen sie als fehlgeschlagen da |

---

## 5. Häufige Fragen

**Wie lege ich ein Event an, das nur Mitglieder sehen?**
Sichtbarkeit **Nur Vereinsmitglieder**. Der Haken **Beim Teilen Titel und Bild zeigen** entscheidet, was WhatsApp & Co. zeigen.

**Muss ich Status „Anmeldung offen“ von Hand setzen?**
Nein. Mit dem Haken Anmeldung und den Fristen rechnet die Seite aus, ob die Anmeldung offen ist. **Angekündigt** reicht.

**Kann ein Turnier ohne Event leben?**
Ja. Es steht dann einzeln in der Liste.

**Kann ein Turnier in mehreren Events stehen?**
Nein, ein Turnier hat ein Event. Zugeordnet wird im Event unter **Programm** (3.4).

**Was passiert mit dem Link, wenn wir das Event umbenennen?**
Die Adresse folgt dem neuen Namen, die alte leitet weiter (3.1).

**Wo teile ich Helfer für das Event ein?**
Im **Dienstplan** am Event. Der Reiter **Helfer** im Turnier vergibt nur Rechte im Turnier (3.16).

**Rückt die Warteliste von selbst nach?**
Nein, weil Plätze etwas kosten können. Die Seite **Anmeldungen & Einlass** zeigt **1 Platz frei**; ihr tippt bei der Person auf **Nachrücken**,
der Preis wird dabei eingefroren und sie bekommt Bescheid.

**Sehen Teilnehmende, wer sonst angemeldet ist?**
Die Event-Seite zeigt eine Liste der Angemeldeten und getrennt die Warteliste, wenn **Teilnehmer öffentlich anzeigen** an ist. An der Tür
Eingetragene stehen dort nicht, Begleitpersonen nie mit Namen. Ein Profilbild steht nur bei Personen mit öffentlichem Profil (3.5).
Freunde sehen sich nur, wenn beide das erlauben (3.12).

**Braucht eine Begleitperson ein Konto?**
Zum Ansehen nicht: Sie kommt über ihren persönlichen Link aufs Event. Zum Abstimmen braucht sie ein eigenes Konto, das sie mit dem Link
verknüpft – dann braucht sie den Link auch nicht mehr (3.5).

**Gibt es Begleitpersonen auch bei Turnieren?**
Nein, das läuft über das Event: Wer zum Turnier mitkommt, wird bei der Anmeldung zum Event als Begleitperson eingetragen.

**Sagt die Seite ein Event ab, wenn die Mindestanzahl nicht erreicht ist?**
Nein, nie. Die Turnierleitung bekommt nach der Frist einen Hinweis mit dem Vorschlag abzusagen und entscheidet selbst (3.5).

**Zählen Begleitpersonen bei der Mindestanzahl?**
Wie eingestellt: Mit **Begleitpersonen zählen mit** zählt jede Person, sonst nur die Anmeldungen. Die Warteliste zählt nie.

**Wie viele Fotos kann ein Mitglied einsenden?**
Bis zu 20 je Album, bis sieben Tage nach dem Event; Einzelheiten in [Inhalte](inhalte.md).

**Warum wird der Kalender-Link nur einmal gezeigt?**
Die Website speichert nur einen Fingerabdruck. Braucht jemand die Adresse noch einmal, erzeugt er eine neue; die alte gilt dann nicht mehr.

**Gibt es das Event auch auf dem Fernseher?**
Ja, als Hallen-Tafel und Aufruf-Tafel, siehe [TV und Beamer](tv.md).

**Sieht jemand, wie ich abgestimmt habe?**
Nein. Du siehst deine eigene Stimme, die Verwaltung nur die Zahlen je Antwort (3.13).

**Kann ich das Ergebnis bis zur Frist verdecken?**
Ja: **Ergebnis zeigen → Erst nach der Frist bzw. dem Ende**. Bis dahin sehen alle nur „Das Ergebnis erscheint nach der Frist“; die
Verwaltung sieht die Zahlen trotzdem.

**Werden die Leute erinnert, bevor eine Abstimmung endet?**
Ja, wenn sie eine Frist hat: Vorgabe ist 1 Tag vorher, einstellbar unter **Erinnerung vor der Frist**. Es kommt genau eine
Benachrichtigung an alle, die noch nicht abgestimmt haben (3.13).

**Bekommen alle eine Nachricht, wenn wir auf Plan B wechseln?**
Nur, wenn ihr bei der Frage **Angemeldete informieren?** auf **Informieren** tippt – dann jede Person (samt Warteliste) genau einmal je
Umschaltung (3.3).

**Sieht jemand meine Getränke-Summe?**
Nein. Deine Summe siehst du auf der Event-Seite, am Terminal steht sie nur kurz nach dem Setzen eines Strichs. Die Verwaltung sieht alle Summen,
weil sie kassiert (3.14).

**Brauchen wir für die Strichliste Dolibarr?**
Nein. Ohne Dolibarr nehmt ihr Getränke als eigenen Eintrag mit Name und Preis auf. Mit Dolibarr kommen Name und Preis von dort, und
eine spätere Rechnung kann daran anknüpfen.

**Zählt die Strichliste den Bestand mit?**
Ja, wenn ihr im Abschnitt **Bestand aus dem Dolibarr-Lager** ein Lager wählt: Dann bucht jeder Strich −1 im Lager, Zurücknehmen +1,
und bei 0 steht am Terminal und am Handy **Ausverkauft**. Ohne Lager zählt sie wie bisher ohne Bestand (3.14).

**Kann der Kassier ohne Turnier-Rechte kassieren?**
Ja: **Admin → Finanzen → Strichlisten** zeigt alle Events mit Strichliste; dort hakt er **bezahlt** ab und lädt die CSV. Er sieht
auch den Bestand und offene oder fehlgeschlagene Lagerbuchungen, liest den Bestand neu und sendet Fehlgeschlagenes erneut; das Lager
wählt die Turnierleitung.

**Was ist noch nicht da?**
Freunde auf Turnier- und Fast-Lap-Seiten (#1500) sind noch in Arbeit. Abstimmungen, Strichliste, die Pläne je Standort, den Ablauf
und „Wo bist du dabei?“ hat die App ab LionsAPP 1.7.16 wie das Web; ältere App-Versionen melden zu allen Standorten an.
Die Belegfrist der Strichliste folgt mit dem letzten Teil von Stufe 2 (#2633).
