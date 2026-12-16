# Dienstplan für Helfer

Für größere Events wie die Frühjahrsmesse: Bereiche anlegen, jede Person mit Uhrzeit und Pause einteilen und den Plan
veröffentlichen. Jede eingeteilte Person sieht dann unter „Mein Dienst“, wann sie wo ist, was sie dort tut und wen sie
fragen kann – und den ganzen Plan, also wer sonst wann wo eingeteilt ist. Öffentlich ist nichts davon (#2635, Stufe 1).

Seit Stufe 2 können Eingeteilte **Änderungen wünschen** (auch einen Tausch), der Plan **schlägt Pausen vor**, Bereiche lassen
sich als **Vorlage** speichern, Helfer bekommen **Erinnerungen** und ihre Dienste **im Kalender**, und der Plan lässt sich
**drucken** – je Bereich oder je Tag.

Mit **Schichten** (#2718) plant die Leitung Früh, Spät oder Nacht: Im **Schicht-Raster** klickt sie in eine Zelle
(Bereich × Schicht) und teilt mehrere Personen in einem Schritt ein. Wer nur eine Schicht hat, hat den **halben Tag frei**.
Vorher kann sie **Schicht-Wünsche abfragen** – Helfer sagen je Tag, was ihnen passt.

Nach dem Beginn eines Dienstes hält die Leitung unter **Geleistet** fest, wer da war und wie lange (Stufe 4, Teil 1).

## Überblick

| Was | Wo | Wer |
| --- | --- | --- |
| Überblick aller Dienstpläne | Admin → eSports → **Dienstpläne** (`/admin/dienstplaene`) | Turnierleitung oder Vereinsverwaltung, mit Zwei-Faktor |
| Plan eines Events | am Event: Kasten **Dienstplan** rechts → „Dienstplan öffnen“ (`/admin/events/<id>/dienstplan`) | ebenso |
| Eigener Dienst | `/events/<event>/dienst`, verlinkt aus „Mein Dienst“ im Benutzermenü; Nachricht und Mail nennen `/dienst/<event>`, das dorthin führt | nur Eingeteilte |
| Änderungswünsche | am Plan: Reiter **Wünsche** (die Zahl nennt die offenen); im Überblick „2 Wünsche offen“ | Turnierleitung oder Vereinsverwaltung, mit Zwei-Faktor |
| Druck | am Plan: **Drucken** (`/print/events/<event>?teile=dienstplan`) | ebenso |
| Schichten und Schicht-Wünsche | am Plan: Reiter **Schichten**; im Reiter „Plan“ der Umschalter **Schichten · Uhrzeit** | Turnierleitung oder Vereinsverwaltung, mit Zwei-Faktor |
| Geleistet im eigenen Bereich | `/events/<event>/dienst/geleistet`, verlinkt aus „Mein Dienst“ | die Ansprechperson des Bereichs |
| Geleistet und Stunden | am Plan: Reiter **Geleistet** (die Zahl nennt die begonnenen, noch nicht erfassten Dienste) | Turnierleitung oder Vereinsverwaltung, mit Zwei-Faktor |
| TV „Wer ist gerade wo“ | am Plan: Reiter **Vorgaben** → Schalter **TV „Wer ist gerade wo“**; den Link erstellt die Turnierleitung unter TV & Beamer, Ansicht **Dienstplan** | Schalter: Turnierleitung oder Vereinsverwaltung, mit Zwei-Faktor; Link: Turnierleitung |
| Helfer-Aufruf aus den Lücken | Einstellungen → Verein → **Helfen**, Kasten **Helfer-Aufruf · Vorstand** (Event mit Etikett „Dienstplan“) | Vereinsverwaltung, mit Zwei-Faktor |
| Eigene Schicht-Wünsche | `/events/<event>/dienst/wuensche`, verlinkt aus „Mein Dienst“ und der Dienst-Übersicht; Nachricht und Mail nennen `/dienst/<event>/wuensche` | nur Gefragte |

Eingeteilt werden kann **jedes Konto** – Mitglieder und Community. Wer kein Konto hat, kann in Stufe 1 nicht eingeteilt
werden.

## Einrichten

1. Das Event braucht einen Termin: Beginn und Ende, oder bei mehreren Tagen die Tage mit ihren Zeiten.
2. **Bereiche** anlegen (Reiter „Bereiche“): Name, Beschreibung, Aufgaben (eine je Zeile), Standort (bei Events mit
   mehreren Standorten), Ort (Station, Raum), Ansprechperson (ein Konto), freiwillig ein Telefon und eine Farbe.
   Unter **Besetzung** je Zeitraum, wie viele Personen der Bereich mindestens braucht und wie viele gut wären.
3. **Vorgaben** prüfen (Reiter „Vorgaben“): 30 Minuten Pause ab 6 Stunden Dienst am Tag, höchstens 6 Stunden am Stück,
   11 Stunden Ruhe zwischen zwei Tagen, Raster 15 Minuten. Alles je Event einstellbar.
4. **Aufbau und Abbau** (ebenfalls unter „Vorgaben“): bis zu drei **Aufbau-Tage** vor und drei **Abbau-Tage** nach dem
   Event. Sie stehen im Plan als eigene Tage „Aufbau“ bzw. „Abbau“. Dort gibt es keine Event-Zeiten und darum auch kein
   „außerhalb der Event-Zeiten“; Pausen und Ruhezeit zählen dort wie an jedem Tag. Weniger Tage gehen erst, wenn auf den
   wegfallenden Tagen keine Dienste und Pausen mehr liegen – sonst nennt die Meldung, wie viele es noch sind.

Das Telefon der Ansprechperson sehen nur die Eingeteilten **dieses** Bereichs und die Leitung. Es steht nie in einer Mail,
einem Push oder öffentlich – im Druck nur, wenn das Häkchen „Telefon der Ansprechpersonen“ gesetzt ist.

### Vorlagen für Bereiche

- **Als Vorlage speichern:** einen Bereich öffnen → „Als Vorlage speichern“. In die Vorlage kommen Name, Beschreibung,
  Aufgaben, Farbe und die Standard-Besetzung (mindestens / gewünscht) – die höchste der Zeiträume; das Blatt nennt sie unter
  „Besetzung“. Ansprechperson, Telefon, Standort und Zeiten gehören zum Event und kommen nie hinein.
- **Aus Vorlage anlegen:** „Bereich anlegen“ → „Aus Vorlage“. Das Blatt ist dann vorbefüllt, mit einem Zeitraum je Event-Tag
  über die Zeiten des Tages (Aufbau- und Abbau-Tage haben keine Zeiten und bleiben leer). Alles bleibt änderbar.
- Vorlagen gelten für alle Events. Wer unter einem vorhandenen Namen speichert, **ersetzt** diese Vorlage – die Seite fragt
  vorher nach („Vorlage ersetzen?“). Löschen geht
  im Blatt „Bereich anlegen“, sobald die Vorlage gewählt ist; schon angelegte Bereiche bleiben, wie sie sind.

## Einteilen

- **Am PC** zeigt der Reiter „Plan“ ein Raster: je Bereich oben die Besetzung, darunter je Person eine Zeile mit ihren
  Diensten. Ein Klick in eine freie Zeile oder auf „Einteilen“ öffnet das Formular, ein Klick auf einen Block ändert ihn.
  Das Raster wischt seitlich in seinem Rahmen.
- **Am Handy** steht statt des Rasters die Tagesliste: je Bereich, was an der Besetzung fehlt, und je Person ihre Dienste
  mit den Pausen darunter. „Einteilen“ steht an jedem Bereich.
- Im Formular: Person (Suche nach Namen), Dienst oder Pause, Bereich, Tag und „von–bis“. Darunter steht gleich, was
  gespeichert wird, etwa „Sa 14. März · 22:00–02:00 (So) · 4 Std.“.
- **Nach Mitternacht:** Ein Ende früher als der Beginn heißt „am nächsten Tag“. Geht ein Event-Tag selbst über Mitternacht
  (Sa 20:00 – So 02:00), gehört ein Beginn um 01:00 in diese Nacht.
- **Pausen** sind eigene Blöcke. Eine Pause innerhalb eines Dienstes unterbricht ihn – die Person zählt dann nicht zur
  Besetzung. Am geöffneten Dienst: „Pause in diesem Dienst einteilen“.

Farben der Besetzung (immer mit Wort und Zahl): **Lücke** (unter der Mindestbesetzung), **Unter Wunsch**, **Passt**,
**Zu viele**.

## Schichten

Schichten sparen bei vielen Helfern das Eintippen von Uhrzeiten: Die Leitung legt Früh, Spät, Nacht … einmal an und teilt
danach nur noch Personen in Zellen ein.

**Anlegen** (Reiter „Schichten“ → „Schichten anlegen“ bzw. „Schichten bearbeiten“):

- Je Schicht Name, „von–bis“ und die Tage. Ohne Wahl gilt sie **an allen Tagen** des Plans, auch an Aufbau- und Abbau-Tagen
  – kommt ein Tag dazu, gilt sie dort ebenso. Ein Ende früher als der Beginn heißt „nach Mitternacht“ (Nacht 22:00–06:00).
- Gewählte Tage merkt sich der Plan **relativ zum Event** („Event-Tag 2“, „Aufbau-Tag 1 vor dem Event“). Wird das Event
  verschoben, gilt die Schicht an den neuen Tagen; ein Dienst lässt sich mit seiner Schicht auf den neuen Tag legen (im
  Formular steht der alte Tag dann als „nicht mehr im Plan“). Fällt ein gewählter Tag weg (weniger Event-, Aufbau- oder
  Abbau-Tage), sagt der Hinweis **„Schicht ohne Tag“** welcher – gilt die Schicht an keinem Tag mehr: „Tage neu wählen“.
  Im Formular steht das an der Schicht, die Tage stehen dann immer zur Wahl. Eine solche Schicht hält das Speichern der
  anderen nicht auf: Unberührt bleibt sie, wie sie war; hat der Plan nur einen Tag, gilt sie mit „Speichern“ dort.
- Ein Dienst mit Schicht, der nach einer Verschiebung auf einem Tag liegt, den der Plan nicht mehr hat, zieht bei neuen
  Schicht-Zeiten nicht mit und sperrt nichts; der Hinweis sagt: Dienst öffnen und einen Tag im Plan wählen – die Schicht geht mit.
- **Aus Schicht-Satz:** ein gespeicherter Satz wie „Früh/Spät“ füllt die Liste. **Als Satz speichern** legt die Schichten
  (ohne Tage) für das nächste Event ab; ein vorhandener Name wird aktualisiert. Schicht-Sätze gelten für alle Events.
- Eine Zeit, die es in der Nacht der Zeitumstellung nicht gibt (29.03. 02:30–03:00), lehnt der Plan mit Satz ab.

**Je Bereich anders** (Bereich öffnen → „Schichten in diesem Bereich“): „Wie die Schicht“, **eigene Zeiten** (die Bar ist
länger offen) oder **gilt hier nicht**.

**Besetzung je Schicht** (Bereich öffnen, sobald es Schichten gibt): je Tag und Schicht „Mindestens“ und „Wunsch“; leer heißt
ohne Vorgabe. Gespeichert wird je Schicht ein Zeitraum der Besetzung mit genau ihren Zeiten in diesem Bereich – ändern sich die
eigenen Zeiten im selben Formular, gehen die Zahlen mit. Zeiten außerhalb der Schichten (etwa ein Ansturm beim Einlass) stehen
darunter unter „Weitere Zeiträume“. Die Zelle im Schicht-Raster nimmt nur Zeiträume, die die Schicht **überwiegend** abdecken.
Ändern sich die Zeiten einer Schicht (Reiter „Schichten“) oder die eigenen Zeiten des Bereichs, ziehen diese Zeiträume mit –
die Seite sagt, wie viele.

**Zeiten ändern:** Ändert die Leitung die Zeiten einer Schicht (oder die eigenen Zeiten eines Bereichs), **ziehen die
eingeteilten Dienste mit**, Pausen darin um denselben Versatz; passt eine Pause nicht mehr, fällt sie weg (die Seite sagt
welche). Nach dem Veröffentlichen steht der Hinweis „Schicht geändert“, und „Änderungen veröffentlichen“ meldet jeder
Person ihre neue Zeit – in der doppelten Stunde im Oktober mit „(Sommerzeit)“ bzw. „(Winterzeit)“. Wird die Zeit wieder
zurückgestellt, ist der Hinweis weg und nichts zu melden. Gesperrt ist:

- eine Schicht löschen, einen Tag abwählen oder „gilt hier nicht“ setzen, solange dort noch Dienste mit dieser Schicht liegen
  – die Meldung nennt Schicht, Bereich und Zahl;
- neue Zeiten, mit denen eine Person zwei Dienste gleichzeitig hätte.

### Schicht-Raster

Im Reiter „Plan“ schaltet **Schichten · Uhrzeit** zwischen Schicht-Raster und Uhrzeit-Raster um (die Wahl steht in der
Adresse). Hat das Event Schichten, öffnet das Schicht-Raster zuerst.

- **Am PC** eine Tabelle: Bereiche untereinander, Schichten nebeneinander. Jede Zelle zeigt die Besetzung wie das
  Uhrzeit-Raster (etwa „1 von 2 fehlt“), bei eigenen Zeiten des Bereichs die Zeit, und die Eingeteilten. „Gilt hier nicht“
  steht in Zellen ohne diese Schicht. Fehlt kurz jemand (etwa wegen einer Pause), steht „Kurz unterbesetzt“ dabei.
- **Am Handy** eine Tagesliste nach Schichten: je Schicht die Bereiche mit Besetzung, Namen und „Einteilen“.
- **Einteilen:** „Einteilen“ in der Zelle öffnet ein Blatt. Oben die Schicht-Wünsche dieses Tages zum Antippen (passt
  zuerst, „kann nicht“ zuletzt), darunter die Personensuche – mehrere nacheinander wählen. „3 Personen einteilen“ legt alle
  in einem Schritt an. Hat jemand zur selben Zeit schon Dienst, steht der Grund dabei und Einteilen geht erst ohne diese
  Person; der Plan legt dann **niemanden** an.
- Ein Name öffnet den Dienst wie im Uhrzeit-Raster. Dort lässt sich die Schicht wechseln oder **freie Uhrzeit** wählen –
  dann zieht der Dienst bei Schicht-Änderungen nicht mehr mit. Dienste mit freier Uhrzeit stehen im Uhrzeit-Raster;
  das Schicht-Raster nennt ihre Zahl.
- **Halber Tag frei:** Wer an einem Tag mit mehreren Schichten nur einen Teil hat, trägt am Namen „ab 13:00 frei“ (bzw.
  „bis 13:00 frei“); unter dem Raster steht die Liste „Halber Tag frei“. Helfer sehen dasselbe in „Mein Dienst“.

### Schicht-Wünsche

Freiwillig und nur eine Hilfe – **die Leitung entscheidet**, ein Wunsch sperrt nie.

1. Reiter „Schichten“ → **Schicht-Wünsche abfragen**: Tage wählen, Frist (bis einschließlich) und wer gefragt wird –
   **alle bisher Eingeteilten**, **alle aus einem früheren Dienstplan** und/oder **einzelne Personen** (Personensuche,
   mehrere nacheinander). Alles lässt sich kombinieren; jede Person zählt einmal, höchstens 300 je Abfrage (das Blatt warnt
   vorher).
2. Die Gefragten bekommen eine Nachricht in Glocke und Push (Thema „Dienstplan“, nach ihren Einstellungen), mit Haken
   „Auch per Mail“ zusätzlich eine Mail. Sie öffnen ihre Abfrage und tippen je Tag eine Schicht, **ganzer Tag** oder
   **kann nicht**, dazu eine Notiz bis 200 Zeichen. Bis zur Frist lässt sich alles ändern.
3. Am Raster steht an jedem Namen der Wunsch: Häkchen bei „passt“, „wünscht Spät“, „kann nicht“ in Orange. Wer trotz
   „kann nicht“ eingeteilt ist, steht zusätzlich unter **Hinweise** („Schicht-Wunsch: kann nicht“).
4. Im Reiter „Schichten“ stehen Stand („Läuft bis …, 4 von 6 haben geantwortet“) und alle Antworten je Tag mit Notiz.
   **Abfrage beenden** schließt sie vor der Frist für alle; **Noch einmal abfragen** fragt weitere Tage und Personen oder
   erinnert die, die noch nicht geantwortet haben (vorhandene Antworten bleiben).

Die **Frist gilt je Person** und wird nur länger: Wer in einer neuen Abfrage steht, bekommt die spätere der beiden Fristen –
wird sie länger, kommt einmal „Mehr Zeit für deine Schicht-Wünsche“. Wer nicht in der neuen Abfrage steht, behält Frist und
Stand. Nach „Abfrage beenden“ öffnet eine neue Abfrage nur für die, die darin stehen.

Wünsche und Notizen sieht nur die Leitung. 30 Tage nach dem Tag werden sie ganz gelöscht.

## Prüfungen

Gesperrt ist nur eines: **Eine Person kann nicht zur selben Zeit zwei Dienste (oder zwei Pausen) haben.** Das Formular sagt
dann, mit welchem Dienst es sich überschneidet.

Alles andere ist ein **Hinweis** (Reiter „Hinweise“, kleines Warnzeichen am Block) und sperrt nie:

| Hinweis | Wann |
| --- | --- |
| Eigenes Turnierspiel | Die Person hat während des Dienstes ein angesetztes Spiel in einem Turnier dieses Events |
| Turnier-Anmeldung | Die Person ist in einem Turnier des Events angemeldet, das zur selben Zeit läuft |
| Ohne Pause | Länger als die Vorgabe am Stück (auch über zwei Bereiche hinweg) |
| Zu wenig Pause | An einem Tag mehr Dienst als die Vorgabe, aber weniger Pause |
| Ruhezeit | Zu wenig Ruhe zwischen dem letzten Dienst eines Tages und dem ersten des nächsten |
| Außerhalb der Event-Zeiten | Vor dem Einlass bzw. Beginn oder nach dem Ende des Event-Tags (Aufbau, Abbau) – oder an einem Tag, den das Event nicht mehr hat |
| Unter Mindestbesetzung | Ein Bereich hat in einem Zeitraum weniger Personen als nötig |

### Pausen-Vorschlag

Über der Hinweisliste stehen die **Pausen-Vorschläge**: für jeden Dienst, der länger als die Vorgabe am Stück läuft oder an
einem Tag zu wenig Pause hat. Der Plan legt die Pause in das längste Stück ohne Pause, auf das Raster, und zwar so, dass
**jeder Bereich seine Mindestbesetzung hält** – haben drei Personen am Einlass gleichzeitig Dienst und zwei müssen bleiben,
liegen die Pausen versetzt (13:15, 13:45, 14:15). Geht das zu keiner Zeit, kommt der Vorschlag mit „Achtung: Einlass ist dann
unter der Mindestbesetzung“.

- **Übernehmen** trägt eine Pause ein, **Alle übernehmen** alle auf einmal. Vorher passiert nichts – es ist nur ein Vorschlag.
- **Anpassen** öffnet die Pause im Formular – dort lässt sie sich verschieben, bevor sie gespeichert wird.
- Auch „Pause in diesem Dienst einteilen“ am geöffneten Dienst nimmt den Vorschlag, wenn es einen gibt.
- Wie jede Änderung nach dem Veröffentlichen gehen übernommene Pausen mit „Änderungen veröffentlichen“ hinaus.

## Veröffentlichen

„Veröffentlichen“ zeigt vorher die Hinweise und **wer was bekommt**. Jede eingeteilte Person bekommt genau **eine**
Nachricht mit ihren Diensten – in der Glocke, per Push und Mail nach ihren Einstellungen (Thema „Dienstplan“).

Danach werden Änderungen **gesammelt**: Blöcke, die neu, geändert oder entfernt sind, stehen gestrichelt da, entfernte unter
„Entfernt, noch nicht gemeldet“. Die Helfer sehen weiter den veröffentlichten Stand. Mit **„Änderungen veröffentlichen“**
bekommt jede betroffene Person genau eine Nachricht mit genau ihren Änderungen – „Neu“, „Geändert (vorher …)“,
„Entfällt“ oder „Bereich Einlass: Ort geändert“. Wer neu dazukommt, bekommt den Dienstplan; wem alles entfällt,
„Dein Dienst entfällt“.

Arbeiten zwei Personen gleichzeitig am Plan, gewinnt die erste Änderung; die zweite bekommt „Inzwischen hat jemand
anderes den Dienstplan geändert“, und die Seite lädt neu.

## Änderungswünsche

Nach dem Veröffentlichen können Eingeteilte unter „Mein Dienst“ an jedem eigenen Dienst **„Änderung wünschen“**:

| Wunsch | Was die Person angibt |
| --- | --- |
| Andere Zeit | Tag und „von–bis“ (mit Vorschau wie beim Einteilen) – auch für eine Pause („Andere Zeit wünschen“) |
| Anderer Bereich | einen anderen Bereich, gleiche Zeit |
| Tausch mit Person | einen Dienst einer anderen Person aus dem Plan: Sie übernimmt ihn, die andere Person ihren |
| Kann nicht | einen Grund (Pflicht) |
| Sonstiges | einen Grund (Pflicht) |

Der Grund ist sonst freiwillig, höchstens 500 Zeichen, und nur für die Leitung. Je Dienst gibt es höchstens **einen offenen
Wunsch**; solange er offen ist, kann die Person ihn **zurückziehen**. Zu einem vergangenen Dienst oder bei einem abgesagten
Event geht kein Wunsch.

**Tausch:** Zuerst bekommt die andere Person eine Nachricht und sagt unter „Mein Dienst“ (ganz oben, „Tausch-Anfragen“) zu
oder ab. Erst nach der Zusage liegt der Wunsch bei der Leitung; bis dahin steht er im Reiter „Wünsche“ unter „Tausch wartet
auf Zusage“. Den Grund sieht die andere Person nicht.

Kommt ein Wunsch bei der Leitung an (beim Tausch nach der Zusage), bekommt die Person, die den Plan zuletzt veröffentlicht hat,
einmal die Nachricht **„Neuer Änderungswunsch“** mit Link zum Reiter „Wünsche“ – nur, solange sie Turnierleitung oder
Vereinsverwaltung mit Zwei-Faktor ist. Den Grund nennt die Nachricht nicht, er steht am Plan.

**Entscheiden** (Reiter „Wünsche“, älteste oben):

- **Bestätigen und eintragen** (bei anderer Zeit, anderem Bereich und Tausch): Die Änderung steht gleich im Plan – beim Tausch
  wechseln die beiden Dienste die Person, Pausen in den Diensten gehen mit. Bei anderer Zeit wandern die Pausen im Dienst um
  dieselbe Zeit mit; passt eine danach nicht mehr hinein, fällt sie weg, und die Seite sagt es. Überschneidet sich etwas, sagt
  das Blatt, womit. Hat die Leitung einen der Dienste inzwischen geändert, wird nichts eingetragen („Der Plan hat sich
  inzwischen geändert“). Wie jede Änderung nach dem Veröffentlichen geht sie mit „Änderungen veröffentlichen“ an alle Betroffenen.
- **Bestätigen, selbst ändern:** öffnet erst den Dienst, mit dem Wunsch vorbefüllt. Erst nach dem Speichern (oder „Entfernen“)
  ist der Wunsch bestätigt und die Person benachrichtigt; wer das Blatt ohne Speichern schließt, lässt den Wunsch offen. Für
  „kann nicht“ und „Sonstiges“ oder wenn die Leitung es anders lösen will. **Nicht beim Tausch:** Ein Tausch geht nur mit
  „Bestätigen und eintragen“, beide Dienste wechseln in einem Schritt. Hat sich einer der Dienste inzwischen geändert, bitte
  ablehnen – dann kann die Person neu fragen.
- **Ablehnen:** nur mit Antwort.

Die Person (beim Tausch beide) bekommt die Entscheidung in Glocke und Push, mit der Antwort der Leitung; in „Mein Dienst“
steht sie am Dienst. Fällt ein Dienst mit „Änderungen veröffentlichen“ weg oder geht er an eine andere Person, sind seine
offenen Wünsche erledigt – ebenso, wenn die andere Person beim Tausch ihr Konto löscht. Die Person bekommt dann „Dein Wunsch hat
sich erledigt, weil sich der Plan geändert hat“, und in „Mein Dienst“ steht er als erledigt. Wird das Event abgesagt, sind alle
offenen Wünsche erledigt (ohne eigene Nachricht – „Dienst entfällt“ sagt es schon); Zusagen und Bestätigen gehen dann nicht
mehr, und wird die Absage zurückgenommen, öffnen sie sich nicht von selbst wieder. Im Protokoll stehen nur Kennungen.

## Erinnerungen

- **Am Vortag um 17 Uhr** (Wiener Zeit): je Person und Event eine Nachricht mit allen Diensten des nächsten Tages – „Morgen
  hast du 2 Dienste: 10:00–14:00 Einlass (Haupteingang); 14:00–18:00 Bar“. Beginnt ein Dienst vor 6 Uhr, heißt es „Heute Nacht
  um 00:30 hast du Dienst“ (gemischt: „heute Nacht …; morgen …“).
- **Kurz vor Beginn** (etwa eine Stunde vorher): „Dein Dienst beginnt um 10:00“. Hat die Person direkt davor schon Dienst, kommt
  keine – sie ist ja schon da.
- In Glocke und per Push nach den Einstellungen (Thema „Dienstplan“), keine Mail. Nie mit Telefon oder fremden Namen.
- **Ruhezeit:** Die Erinnerung kurz vor Beginn kommt auch in der Ruhezeit, wenn der Dienst bis 2 Stunden nach ihrem Ende beginnt
  (wie Absage und neuer Termin). Die Erinnerung am Vortag wartet bis nach der Ruhezeit.
- **Es gilt der veröffentlichte Stand** – wie in „Mein Dienst“ und im Kalender: Wer veröffentlicht eingeteilt ist, wird erinnert,
  auch wenn die Leitung den Dienst danach entfernt oder umgeteilt, aber noch nicht neu veröffentlicht hat. Wer etwas ändert, sollte
  also vor dem Dienst „Änderungen veröffentlichen“. Nie an Pausen und nie bei abgesagten Events. Wird ein Dienst verschoben und
  veröffentlicht, kommt die Erinnerung zum neuen Beginn. Jede Erinnerung kommt genau einmal, auch in den Nächten der Zeitumstellung
  (der Tag hat dann 23 bzw. 25 Stunden).

## Kalender

- In „Mein Dienst“ hat jeder eigene Dienst **„In den Kalender“**: die Kalender-Datei vom Server (mit Erinnerung eine Stunde
  vorher und den eigenen Pausen im Text), dazu Google und Outlook.
- Im **persönlichen Kalender-Abo** und unter „Mein Kalender“ stehen die eigenen Dienste als „Dienst: Einlass · Frühjahrsmesse“.
  Ohne fremde Namen und ohne Telefon – das Abo läuft ohne Anmeldung. Dienste bei abgesagten Events und bei Events „Nur intern“
  stehen nie im Abo. Auch hier gilt der veröffentlichte Stand.

## Drucken

„Drucken“ am Plan öffnet die Druckansicht mit dem Teil **Dienstplan** (nur für Turnierleitung und Vereinsverwaltung):

- **Je Bereich:** jeder Bereich auf eigenen Seiten – zum Aushängen an der Station; Ort und Ansprechperson stehen über dem ersten
  Tag.
- **Je Tag:** alle Bereiche eines Tages.
- Je Dienst Zeit, Name, die Pausen der Person darin und eine Linie für Notizen. Lange Namen brechen um, nichts wird abgeschnitten.
- **Schicht-Spalten** (nur mit Schichten; „Drucken“ öffnet dann diese Wahl): je Tag eine Tabelle Bereich × Schicht, in jeder
  Zelle die Namen untereinander, bei eigenen Zeiten des Bereichs die Zeit darüber, „—“ wo die Schicht nicht gilt. Dienste mit
  freier Uhrzeit stehen in der Spalte „Freie Uhrzeit“ mit Zeit.
- **Telefon der Ansprechpersonen** nur mit dem Häkchen.
- Gedruckt wird der Stand der Verwaltung. Ist der Plan noch nicht veröffentlicht oder hat er unveröffentlichte Änderungen, sagt
  ein Hinweis das oben. Der QR-Code führt Eingeteilte zu „Mein Dienst“.

## Wenn das Event verschoben wird

Ändern sich Termin oder Tage des Events, steht am Plan **„Das Event wurde verschoben – Dienstplan prüfen“**. Die Dienste
bleiben, wo sie sind; was jetzt außerhalb liegt, zeigt die Hinweisliste. Liegt ein Dienst danach auf einem anderen
Tag als beim Einteilen (der alte Event-Tag ist jetzt der Aufbau-Tag), steht **„Tag geändert“** dabei und oben die Zahl
(„3 Dienste liegen jetzt auf einem anderen Tag“) – bis der Dienst wieder gespeichert ist oder die Leitung „Geprüft“ sagt.
Nach dem Prüfen: „Geprüft“. Wird das Event gelöscht, geht ein
Plan im Entwurf mit; mit veröffentlichtem Plan lässt es sich nicht löschen – und vor seinem Ende auch nicht archivieren,
solange es nicht abgesagt ist.

## Wenn das Event abgesagt wird

Alle veröffentlicht Eingeteilten bekommen **„Dienst entfällt – Event abgesagt“** mit ihren Diensten (je Absage einmal).
Wird die Absage zurückgenommen – das Event steht wieder auf geplant, Anmeldung, Check-in, läuft oder pausiert, auch über
den Umweg Entwurf – und ist es noch nicht vorbei, bekommen sie **„Event findet doch statt – dein Dienst gilt wieder“** mit
ihren Zeiten, per Glocke, Push und Mail, je Absage einmal. Wird ein abgesagtes Event auf „beendet“ gesetzt, geht nichts
hinaus. Die Leitung sieht dazu unter Hinweise **„Absage zurückgenommen“** mit der Zahl der Benachrichtigten und oben
**„Absage zurückgenommen – Dienstplan prüfen“** mit dem Knopf „Geprüft“ – bis „Geprüft“ oder zum nächsten Veröffentlichen.

## Geleistet

Nach dem Event – oder schon währenddessen – hält die Leitung fest, was wirklich war. Der Reiter **Geleistet** zeigt alle
Dienste, die schon begonnen haben, je Tag. Pausen erscheinen hier nicht.

- **Geleistet** erfasst den Dienst mit der geplanten Zeit **ohne die eigenen Pausen darin**. Ist jemand später gekommen
  oder länger geblieben, ändert **Zeit ändern** die Minuten (1 bis 1440).
- **Nicht erschienen** zählt null Minuten.
- **Alle offenen als geleistet** erfasst alle begonnenen, noch offenen Dienste in einem Schritt, jeweils mit der geplanten
  Zeit. Einzelne Zeiten lassen sich danach ändern.
- **Zurücksetzen** macht den Dienst wieder offen.
- Oben stehen die **Stunden je Person** und wie viele Dienste noch offen sind.

Das ist kein Umplanen: Niemand bekommt eine Nachricht, und „Änderungen veröffentlichen“ bleibt, wie es ist. Erfassen geht
erst, wenn der Plan veröffentlicht ist und der Dienst begonnen hat. Ein erfasster Dienst lässt sich nicht mehr
verschieben, umteilen oder entfernen. Dafür zuerst zurücksetzen. Ändern sich danach die Zeiten einer Schicht oder eines
Bereichs, ziehen nur die noch offenen Dienste mit. Erfasste Dienste bleiben, wie sie waren – so lassen sich bei
mehrtägigen Events die späteren Tage weiter planen.

**Ins Vereinsmodul:** Ist der Schalter „Teilnahmen in die Mitgliederakte“ an (Dolibarr → Funktionen),
gehen geleistete Dienste von Mitgliedern als **Helferdienst mit Stunden** in ihre Akte – je Event und Tag
eine Meldung, erst am Tag danach. Sie zählen für Ehrenamt, Jahresbericht und die Erfolge „Helfer“ und
„Helferstunden“. Ändert die Leitung danach die Zeit, setzt zurück, teilt um oder entfernt den Dienst, zieht die Akte
mit – der Abgleich schaut dafür 30 Tage zurück (frühestens ab dem Einschalten des Schalters). Ältere Korrekturen und spät
Erfasstes holt der Knopf „Letzte 12 Monate nachtragen“ unter Dolibarr → Funktionen. Mehr dazu in
[DOLIBARR.md](../DOLIBARR.md#teilnahmen-in-der-mitgliederakte-vereine-ab-180-847).

**In „Mein Dienst“** sieht jede Person an ihren eigenen Diensten „Geleistet · 4 Std.“ bzw. „Nicht
erschienen“ – im ganzen Plan steht das bei niemandem.

**Ansprechpersonen** erfassen „Geleistet“ für ihren Bereich selbst: In „Mein Dienst“ führt „Du bist Ansprechperson – geleistete
Dienste in deinem Bereich festhalten“ auf `/events/<event>/dienst/geleistet`. Dort stehen die begonnenen Dienste der anderen in
ihren Bereichen, mit denselben Knöpfen wie bei der Leitung. Ihre eigenen Dienste erfasst die Leitung – niemand bestätigt sich
selbst Stunden. Das geht erst nach dem Veröffentlichen, und es gilt der veröffentlichte Stand: Neue, umgeteilte oder verschobene
Dienste erscheinen dort erst, wenn die Leitung die Änderungen veröffentlicht hat. Eine neu eingetragene Ansprechperson bekommt die Seite
ebenfalls erst mit dem Veröffentlichen; wird sie am Bereich ausgetragen, ist die Seite sofort weg. Wer selbst keinen Dienst hat, findet
die Seite in der Verwaltung unter „Mein Dienst“ („Geleistet · <Event>“) – bis kurz nach dem letzten Dienst im Bereich, solange
noch etwas offen ist bis zu sieben Tage danach.

Wird das Konto einer Person gelöscht, bleiben ihre erfassten Dienste ohne Namen stehen. Ihre Stunden zählen weiter,
unter „Gelöschtes Konto“. Solche Dienste sind nur noch lesbar: Zurücksetzen oder Ändern geht nicht mehr, Entfernen schon –
dann fallen ihre Stunden weg. Sind für ein Event geleistete Dienste erfasst, lässt es sich nicht löschen, nur archivieren.

## TV „Wer ist gerade wo“

Ein Bildschirm in der Halle zeigt je Bereich, **wer gerade Dienst hat**, **wer Pause macht** (bis wann) und **wer als Nächstes
kommt** (die nächsten drei Stunden). Dazu Ort und Ansprechperson des Bereichs. So finden Helfer und Leitung schnell, wer wo ist.

1. Den Plan **veröffentlichen** – die Tafel zeigt nur den veröffentlichten Stand. Änderungen im Entwurf erscheinen dort erst nach
   „Änderungen veröffentlichen“.
2. Am Plan im Reiter **Vorgaben** den Schalter **TV „Wer ist gerade wo“** einschalten.
3. Unter Admin → eSports → **TV & Beamer** die Ansicht **Dienstplan** und das Event wählen und **Link erstellen**. Der Link trägt
   den Anzeige-Schlüssel des Events (derselbe wie für Hallen- und Aufruf-Tafel) und läuft am Hallen-PC ohne Anmeldung.

Was die Tafel zeigt und was nicht:

- Namen, Bereich, Ort und Ansprechperson, die Uhrzeit „bis 16:00“ bzw. „ab 16:00“. **Nie** Telefon, Aufgaben, Geleistet-Stand
  oder Wünsche.
- Wer gerade Pause hat, steht unter „Pause“ und nicht unter „Jetzt im Dienst“.
- Bis sechs Bereiche auf einem Bild, mehr blättern alle 12 Sekunden („Seite 1/2“). Je Liste stehen bis zu vier Namen, der Rest
  als „+ 3 weitere“ – auch bei „Als Nächstes“: Dort zählen alle, die in den nächsten drei Stunden beginnen. Wird es eng (lange Namen, kleiner Bildschirm), zeigt die Tafel weniger Namen bzw. weniger Bereiche je Bild –
  sie kürzt nie mit „…“.
- Unten führt ein QR-Code zu „Mein Dienst“.
- Die Tafel lädt zu jedem Dienstbeginn, -ende und Pausenwechsel neu, sonst alle 30 Sekunden.
- Schalter aus: Die Tafel zeigt nur „Die TV-Ansicht des Dienstplans ist ausgeschaltet …“. Schlüssel widerrufen oder abgelaufen
  (eine Woche nach dem Event): „Dieser TV-Link gilt nicht mehr“. Vereinsinterne Events haben keinen TV-Link.
- Ist das Event abgesagt, steht dort nur „Das Event ist abgesagt“.

## Helfer-Aufruf aus den Lücken

Fehlen im Plan noch Leute, ruft der Vorstand mit einem Knopf um Hilfe: Einstellungen → Verein → **Helfen**, Kasten
**Helfer-Aufruf · Vorstand**. Events mit Dienstplan stehen dort mit dem Etikett **Dienstplan** neben den Veranstaltungen aus
Dolibarr.

- **Angeboten** wird jede Zeit, in der ein Bereich unter seiner **Mindestbesetzung** liegt (im Raster „Lücke“), solange sie
  nicht vorbei ist. Freie Plätze sind die, die bis zur Mindestbesetzung fehlen. „Unter Wunsch“ zählt nicht.
- Der **Text** nennt höchstens sechs Zeiten, etwa „Es fehlen noch 2 Helfer: Sa 10–14 Uhr Einlass, Sa 12–13 Uhr Kassa.“, den
  Rest als „und 3 weitere“.
- **Empfänger** sind alle aktiven Konten, die das Event sehen dürfen: bei einem öffentlichen Event alle, bei „Nur Mitglieder“
  nur Mitglieder. Gesperrte Konten und der Vorstand selbst bekommen nichts. Wer das Thema „Helferdienste“ ausschaltet, auch nicht.
- Die Meldung führt zur **Event-Seite** und bittet, sich bei der Leitung zu melden. Eingeteilt wird weiter nur im Plan.
- Je Event geht **höchstens ein Aufruf am Tag** hinaus. Entwürfe, abgesagte und vorbei Events stehen nicht in der Liste.
- Veranstaltungen aus Dolibarr laufen wie bisher (nur an Mitglieder, „Ich helfe“ unter **Helfen**). Website und Dolibarr kennen
  keine gemeinsame Kennung. Hat ein Event beides, stehen beide Einträge da.

## „Mein Dienst“ für Helfer

- Nachricht und Mail führen über `/dienst/<event>` auf „Mein Dienst“ (`/events/<event>/dienst`). In der App öffnen Glocke und
  Push „Mein Dienst“ direkt; Mail-Links auf `/dienst/…` öffnen die Website. Dazu steht „Mein Dienst“ im Benutzermenü – in der
  App unter Mein Bereich – auch für Konten ohne Bereich in der Verwaltung, mit „Neu für dich“, solange die Person den Stand
  noch nicht angesehen hat.
- Oben die eigenen Dienste je Tag: Uhrzeit, Dauer, Bereich, Ort, Aufgaben, Pausen, Ansprechperson und – nur im eigenen
  Bereich – ihr Telefon zum Antippen. Mit Schicht steht ihr Name vor der Zeit („Frühschicht · 08:00–13:00“), und am Tag
  „Halber Tag frei · ab 13:00 frei“, wenn die Person nur einen Teil der Schichten hat.
- Läuft eine Abfrage der Schicht-Wünsche, führt oben ein Kasten dorthin („Welche Schicht passt dir?“). Gefragte ohne Dienst
  finden die Abfrage in der Dienst-Übersicht und über die Nachricht.
- Darunter der ganze Plan: je Bereich, wer wann da ist, die eigene Zeile hervorgehoben. Keine Telefonnummern.
- Das gilt auch bei vereinsinternen Events und Unter-Events: Der Dienst ist sichtbar, die Event-Seite bleibt, wie sie ist.

## Wenn etwas nicht klappt

| Fehlerbild | Ursache | Lösung |
| --- | --- | --- |
| „Das Event hat noch keinen Termin“ | Beginn und Ende bzw. Tage fehlen | Am Event eintragen |
| „… hat zu dieser Zeit schon einen Dienst“ | Überschneidung bei derselben Person | Zeit anpassen oder den anderen Dienst ändern |
| „Inzwischen hat jemand anderes …“ | Jemand hat gleichzeitig gespeichert | Die Seite lädt neu – Änderung noch einmal machen |
| „Diese Uhrzeit gibt es in der Nacht der Zeitumstellung nicht“ | Ende in der fehlenden Stunde im März | Beginn oder Ende verschieben |
| Bereich lässt sich nicht löschen | Dort ist noch jemand eingeteilt, oder Entferntes ist noch nicht gemeldet | Dienste umteilen bzw. erst „Änderungen veröffentlichen“ |
| Helfer sieht „Kein Dienst gefunden“ | Noch nicht veröffentlicht, oder die Person ist nicht eingeteilt | Veröffentlichen bzw. einteilen |
| „Zu diesem Dienst hast du schon einen offenen Wunsch“ | Je Dienst geht nur ein offener Wunsch | Den offenen zurückziehen, dann neu wünschen |
| „Die andere Person hat dem Tausch noch nicht zugesagt“ | Beim Tausch sagt erst die andere Person zu | Warten, bis sie zusagt |
| „Der Plan hat sich inzwischen geändert …“ beim Eintragen | Der Dienst wurde schon geändert oder umgeteilt | „Bestätigen, selbst ändern“ – beim Tausch ablehnen, dann kann die Person neu fragen |
| „Die Vorschläge haben sich inzwischen geändert“ | Jemand hat den Plan gleichzeitig geändert | Seite neu laden und noch einmal übernehmen |
| „Dort sind noch Dienste mit dieser Schicht eingeteilt …“ | Schicht gelöscht, Tag abgewählt oder „gilt hier nicht“, obwohl dort Dienste liegen | Dienste entfernen oder auf freie Uhrzeit stellen, dann ändern |
| „Mit den neuen Zeiten hätte eine Person zwei Dienste gleichzeitig“ | Die neuen Schicht-Zeiten überschneiden einen anderen Dienst | Erst einen der beiden Dienste ändern |
| Einteilen im Schicht-Raster: „Es wurde niemand eingeteilt“ | Eine gewählte Person hat zur selben Zeit schon Dienst | Diese Person aus der Auswahl nehmen, dann noch einmal |
| Helfer sieht „Keine Abfrage gefunden“ | Die Person wurde nicht gefragt | „Schicht-Wünsche abfragen“ mit ihr (einzelne Person) |
| „Dieser Dienst ist schon als geleistet bzw. nicht erschienen erfasst …“ | Der Dienst ist unter „Geleistet“ erfasst | Dort zurücksetzen, dann ändern |
| „Dieser Dienst gehört zu einem gelöschten Konto und ist nur noch lesbar …“ | Das Konto der Person ist gelöscht | Nichts zu tun – entfernen geht, dann fallen die Stunden weg |
| „Für dieses Event sind geleistete Dienste erfasst …“ beim Löschen des Events | Unter „Geleistet“ sind Stunden erfasst | Event archivieren statt löschen |
| „Erfassen geht nur bei Diensten, die schon begonnen haben …“ | Der Dienst liegt noch in der Zukunft | Ab dem Beginn erfassen |
| Schalter „TV „Wer ist gerade wo““ lässt sich nicht einschalten | Der Plan ist noch nicht veröffentlicht | Erst veröffentlichen |
| TV zeigt „Die TV-Ansicht des Dienstplans ist ausgeschaltet“ | Der Schalter am Plan ist aus | Am Plan unter **Vorgaben** einschalten |
| „Die Frist für die Schicht-Wünsche ist vorbei“ | Frist abgelaufen oder Abfrage beendet | Noch einmal abfragen oder direkt mit der Person reden |

## Häufige Fragen

**Bekommen Helfer jede kleine Änderung sofort?** Nein. Änderungen sammeln sich, bis die Leitung „Änderungen
veröffentlichen“ drückt – dann genau eine Nachricht je betroffener Person.

**Sieht die Öffentlichkeit den Plan?** Nein. Nur die Eingeteilten und die Leitung. Schaltet die Leitung die TV-Ansicht ein,
zeigt ein Bildschirm in der Halle, wer gerade wo ist – nur mit dem Anzeige-Schlüssel, nie auf der Website.

**Wie lange bleibt der Grund eines Wunsches?** Grund und Antwort fallen 30 Tage nach dem Ende des Dienstes weg; ein bis dahin
offener Wunsch ist dann erledigt.

**Was kommt noch?** „Geleistet“ in der App. „Mein Dienst“ gibt es auch in der App.
