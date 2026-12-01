# Dienstplan für Helfer

Für größere Events wie die Frühjahrsmesse: Bereiche anlegen, jede Person mit Uhrzeit und Pause einteilen und den Plan
veröffentlichen. Jede eingeteilte Person sieht dann unter „Mein Dienst“, wann sie wo ist, was sie dort tut und wen sie
fragen kann – und den ganzen Plan, also wer sonst wann wo eingeteilt ist. Öffentlich ist nichts davon (#2635, Stufe 1).

## Überblick

| Was | Wo | Wer |
| --- | --- | --- |
| Überblick aller Dienstpläne | Admin → eSports → **Dienstpläne** (`/admin/dienstplaene`) | Turnierleitung oder Vereinsverwaltung, mit Zwei-Faktor |
| Plan eines Events | am Event: Kasten **Dienstplan** rechts → „Dienstplan öffnen“ (`/admin/events/<id>/dienstplan`) | ebenso |
| Eigener Dienst | `/events/<event>/dienst`, verlinkt aus „Mein Dienst“ im Benutzermenü; Nachricht und Mail nennen `/dienst/<event>`, das dorthin führt | nur Eingeteilte |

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
einem Push oder öffentlich.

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

## „Mein Dienst“ für Helfer

- Nachricht und Mail führen über `/dienst/<event>` auf „Mein Dienst“ (`/events/<event>/dienst`); die App öffnet dafür bis
  zu ihrer eigenen Ansicht die Glocke mit dem vollen Text. Dazu steht im Benutzermenü „Mein Dienst“ – auch für Konten
  ohne Bereich in der Verwaltung – mit „Neu für dich“, solange die Person den Stand noch nicht angesehen hat.
- Oben die eigenen Dienste je Tag: Uhrzeit, Dauer, Bereich, Ort, Aufgaben, Pausen, Ansprechperson und – nur im eigenen
  Bereich – ihr Telefon zum Antippen.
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

## Häufige Fragen

**Bekommen Helfer jede kleine Änderung sofort?** Nein. Änderungen sammeln sich, bis die Leitung „Änderungen
veröffentlichen“ drückt – dann genau eine Nachricht je betroffener Person.

**Sieht die Öffentlichkeit den Plan?** Nein. Nur die Eingeteilten und die Leitung.

**Was kommt noch?** Änderungswünsche und Tausch, Pausen-Vorschlag, Vorlagen, Erinnerungen, Kalender und Druck (Stufe 2),
„Mein Dienst“ in der App (Stufe 3), „geleistet“ mit Übergabe ins Vereinsmodul und die TV-Ansicht „Wer ist wo“ (Stufe 4).
