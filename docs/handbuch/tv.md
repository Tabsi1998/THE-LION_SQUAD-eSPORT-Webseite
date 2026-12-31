# TV und Beamer – Handbuch

Wie der Turnierbaum, die Aufruf-Tafel, die Hallen-Tafel, die Stations-Ansicht und die Fast-Lap-Rangliste
auf einen Fernseher oder Beamer kommen, was ihr dafür einstellt und was ihr in der Halle bedenken solltet.

**Wo im Admin:**

- **Admin → eSports → TV & Beamer** (`/admin/tv`) – die eine Stelle für alles: oben die **Grundwerte für alle
  Bildschirme**, darunter der **Link für einen Bildschirm** (Baukasten), ganz unten die **Aktiven Anzeige-Schlüssel**
- **Admin → eSports → Turniere → Turnier öffnen** – der Knopf **TV-Link** (springt in den Baukasten, Turnier ist schon
  gewählt), „Pause bis“ beim Status „Pausiert“ und, im Reiter **Turnierbaum**, „Runde präsentiert von“
- **Turnier → Turnierleitung → Reiter Stationen** – **Aufrufen** an einer Station; das ist der Aufruf
- **Admin → Verein → Sponsoren → Sponsor bearbeiten** – der Haken **TV / Anzeige**
- **Admin → eSports → Fast Lap → Challenge öffnen** – der Knopf **TV-Ansicht**

Wer das sehen darf: der Bereich **Turnierleitung** (der Menüpunkt „TV & Beamer“ ist für Moderation allein nicht da).

---

## Inhalt

1. [Überblick: was alles geht](#1-überblick-was-alles-geht)
2. [Einrichten Schritt für Schritt](#2-einrichten-schritt-für-schritt)
3. [Die Funktionen einzeln](#3-die-funktionen-einzeln)
4. [Wenn etwas nicht klappt](#4-wenn-etwas-nicht-klappt)
5. [Häufige Fragen](#5-häufige-fragen)

---

## 1. Überblick: was alles geht

Es gibt fünf Ansichten. Jede hat eine eigene Adresse, die ihr im Baukasten zusammenklickt. Auf allen läuft die
Seite von selbst weiter, ohne Maus und ohne Tastatur.

| Ansicht | Was der Bildschirm zeigt | Braucht einen Anzeige-Schlüssel? |
| --- | --- | --- |
| **Turnierbaum** | Den Turnierbaum mit einer Wiedergabeliste: Baum, Live-Spiele, Aufrufe, zwischendurch Sponsor und Zahlen. Vor dem Start von selbst Anmeldung oder Check-in, bei „Pausiert“ die Pause. | ja |
| **Station** | Nur, was an dieser einen Station läuft oder als Nächstes kommt. Durchgänge als Startaufstellung, Duelle als „A gegen B“. | ja (derselbe wie beim Turnier) |
| **Event** (Hallen-Tafel) | Den Tagesplan mit „jetzt“-Linie, alle Stationen, was läuft und was als Nächstes kommt. | freiwillig – für Turniere „Nur Mitglieder“ ja (ein Schlüssel je Event) |
| **Aufrufe** (Aufruf-Tafel) | Nur die Aufrufe, über alle Turniere eines Events: wer jetzt an welche Station soll, mit Countdown. | freiwillig – für Turniere „Nur Mitglieder“ ja (derselbe wie bei der Hallen-Tafel) |
| **Fast Lap** | Podium und Rangliste einer Challenge, die Vereins-Referenz und den Bestzeit-Moment. | nein |
| **Dienstplan** („Wer ist gerade wo“) | Je Bereich, wer gerade Dienst hat, Pause macht oder als Nächstes kommt – aus dem veröffentlichten Dienstplan. Nur, wenn am Dienstplan der Schalter an ist ([Dienstplan](dienstplan.md#tv-wer-ist-gerade-wo)). | ja (derselbe wie bei der Hallen-Tafel) |

Dazu kommen Einstellungen, die für alle Bildschirme gelten (Grundwerte) oder nur für einen:

| Thema | Was passiert | Einstellen unter |
| --- | --- | --- |
| **Bild und Schrift** | Schriftgröße, Kontrast, sicherer Bereich, Pixel-Verschiebung, Jahreszeiten, Bewegung | Grundwerte, Gruppe „Bild und Schrift“ |
| **Wiedergabeliste** | Reihenfolge und Dauer der Folien am Turnierbaum-TV | Grundwerte, Gruppe „Turnierbaum-TV: Wiedergabeliste“ |
| **Aufrufe** | Wie lange ein aufgerufenes Team zum Antreten hat | Grundwerte, Gruppe „Aufrufe“ |
| **Zahlen zwischendurch** | Ab und zu ein paar Zahlen zum Turnier | Grundwerte, Gruppe „Zahlen zwischendurch“ |
| **Sponsoren am TV** | Sponsor-Moment, „Runde präsentiert von“, Laufband | Grundwerte, Gruppe „Sponsoren am TV“ |
| **Streckenwechsel** | Wie lange eine Strecke bei Fast-Lap-Meisterschaften im Bild bleibt | Grundwerte, Gruppe „Fast Lap“ |
| **Ton** | Gong beim Ergebnis und beim Aufruf (beides aus, solange ihr es nicht einschaltet) | Grundwerte, Gruppe „Ton“ |
| **Pause bis** | Der TV zählt bis „Weiter um 14:30“ herunter | beim Turnier, Status „Pausiert“ |
| **Runde präsentiert von** | Oben am Baum steht „Runde 2 präsentiert von“ mit Logo | beim Turnier, Reiter „Turnierbaum“ |

---

## 2. Einrichten Schritt für Schritt

### 2.1 Der Bildschirm in der Halle

1. Ein Gerät mit Browser an den Fernseher oder Beamer hängen (Mini-PC, Laptop, Stick mit Browser). Es braucht
   Internet, aber **kein Konto**.
2. Das Gerät so einstellen, dass der Bildschirm **nicht ausgeht**: Bildschirmschoner und Energiesparen aus. Die Seite
   versucht selbst, den Bildschirm wach zu halten. Kann der Browser das nicht, steht einmal für 20 Sekunden ein kleiner
   Hinweis im Bild – dann musste es am Gerät eingestellt werden.
3. Den Browser im Vollbild laufen lassen (meist `F11`).

### 2.2 Der Link für den Turnierbaum

1. **Admin → eSports → TV & Beamer** öffnen. (Schneller: **Admin → eSports → Turniere → Turnier öffnen → TV-Link** –
   dann ist das Turnier schon gewählt.)
2. Im Kasten **Link für einen Bildschirm** die Ansicht **Turnierbaum** wählen.
3. Bei **Turnier** das Turnier auswählen.
4. Unter **Anzeige-Schlüssel** einen **Namen des Bildschirms** eintragen, zum Beispiel „Beamer Halle“, und auf
   **Link erstellen** klicken.
5. Es erscheint der Link, daneben ein **QR-Code**. Mit **Link kopieren** den Link kopieren und am Hallen-PC im Browser
   einfügen. Mit **Öffnen** schaut ihr ihn euch selbst an. Mit dem QR-Code geht es am Handy.
6. **Wichtig:** Der Schlüssel steht nur in diesem Moment im Link. Kopiert ihn gleich. Später gibt es nur noch einen
   neuen Link (**Neuen Schlüssel**).

### 2.3 Die Hallen-Tafel, die Aufruf-Tafel und Fast Lap

Genau gleich, aber ohne Pflicht-Schlüssel – ohne Schlüssel zeigen diese Ansichten, was öffentlich ist:

1. Ansicht **Event**, **Aufrufe** oder **Fast Lap** wählen.
2. Bei **Event** beziehungsweise **Fast-Lap-Challenge** das Ziel auswählen.
3. **Link kopieren**.

**Turniere „Nur Mitglieder“ am Event:** Für sie braucht der Bildschirm einen TV-Zugang. Ohne Schlüssel fehlen sie auf
Hallen- und Aufruf-Tafel (der Bildschirm ist ja nicht angemeldet). Deshalb bei **Event** oder **Aufrufe** unter
**Anzeige-Schlüssel (freiwillig)** einen **Namen des Bildschirms** eintragen und auf **Link mit Schlüssel** klicken.
Der Link trägt dann den Schlüssel, und die Tafel zeigt am Hallen-PC ohne Anmeldung alle Turniere des Events – auch
„Nur Mitglieder“, nie „Nur intern“ oder Entwürfe. Ein Schlüssel gilt für **Hallen- und Aufruf-Tafel desselben
Events**. Wie beim Turnierbaum steht er nur in diesem Moment im Link – gleich kopieren.

### 2.4 Die Stations-Ansicht

1. Ansicht **Station** wählen, das Turnier auswählen.
2. Bei **Station** die Station wählen. (Steht dort „Dieses Turnier hat noch keine Stationen“, legt ihr die Stationen
   erst unter **Admin → eSports → Stationen** an.)
3. Den Schlüssel erstellt ihr wie beim Turnierbaum. Ein Schlüssel gilt für das Turnier **und alle seine Stationen**.

### 2.5 Grundwerte einstellen

Ganz oben auf der Seite, **Grundwerte für alle Bildschirme**. Was ihr hier ändert, kommt **ohne Neuladen** an allen
Bildschirmen an. Geändert wird erst mit **Speichern**. **Auf Standard** setzt alles zurück (Links mit eigenen
Abweichungen behalten ihre Abweichungen).

---

## 3. Die Funktionen einzeln

### 3.1 Bild und Schrift

Gilt für alle Ansichten. Lesbar sein soll alles aus etwa fünf Metern.

| Einstellung | Auswahl | Wofür |
| --- | --- | --- |
| **Schrift** | Normal / Groß | „Groß“ hebt alle Mindestgrößen um die Hälfte an – für kleine Fernseher in großen Räumen |
| **Kontrast-Modus** | An / Aus | Für helle Räume und **Beamer bei Tageslicht**: kräftige Schrift, volle Farben, dickere Linien, nichts halb Durchsichtiges |
| **Sicherer Bereich** | Aus / 3 % / 5 % | Rückt den Inhalt vom Bildrand weg – für Fernseher, die den Rand abschneiden |
| **Pixel-Verschiebung** | An / Aus | Alle paar Minuten wandert das Bild um 1 bis 3 Punkte, das schützt den Fernseher vor eingebrannten Logos |
| **Jahreszeiten in der TV-Kopfleiste** | An / Aus | Läuft auf der Website eine Jahreszeit, steht eine leise Fassung hinter Logo und Titel |
| **Bewegung reduzieren** | An / Aus | Nichts bewegt sich: keine Kamerafahrt, kein Zoom, kein Konfetti, Folien wechseln ohne Gleiten. Gilt auch, wenn das Gerät „Bewegung reduzieren“ eingestellt hat |

Einen eigenen „Beamer-Modus“ gibt es nicht. Für einen Beamer in einem hellen Raum stellt ihr **Kontrast-Modus** an,
**Schrift** auf „Groß“ und, wenn das Bild am Rand abgeschnitten wird, den **Sicherer Bereich** auf 3 % oder 5 %. Am
besten legt ihr das als Abweichung nur für diesen einen Link fest (siehe 3.8), damit der Fernseher im Foyer nicht
mitgeht.

### 3.2 Der Turnierbaum am Beamer und die Wiedergabeliste

Der Baum zeigt dieselben Daten wie die Turnierseite, auf einer festen Bühne. Zeigt der Bildschirm ein laufendes
Turnier, wechselt er durch die **Wiedergabeliste**:

| Folie | Standard | Inhalt |
| --- | --- | --- |
| **Turnierbaum** | 12 s | der Baum, mit Fahrten über die Linien, wenn jemand weiterkommt |
| **Live-Spiele** | 8 s | was gerade läuft |
| **Aufrufe** | 8 s | wer an welche Station soll; vor Ort mit Stationen die Live-Warteschlange je Station (3.3) |
| **Sponsor** | 6 s | Sponsor-Moment |
| **Zahlen** | 8 s | Zahlen zum Turnier |

- In der Liste ändert ihr mit den Pfeilen die **Reihenfolge**, bei jeder Folie die **Sekunden** (3 bis 120).
- Folien **ohne Inhalt** werden übersprungen (keine Aufrufe, kein laufendes Spiel).
- **Liga, Jeder gegen jeden, Schweizer System und Gruppen** haben keinen Baum: Die Folie „Turnierbaum“ heißt dort
  **Spieltage**, danach kommt von selbst die Folie **Tabelle** (gleich lang, bei Gruppen je Gruppe eine Tabelle). Sie
  steht nicht in der Liste und muss nicht eingestellt werden. Passen nicht alle Gruppen lesbar auf ein Bild (viele
  Gruppen, große Schrift), zeigt die Folie bei jedem Durchgang die nächsten. Nach dem Ende kommt der Sieger aus Platz 1 der Tabelle;
  Kopfzeile und QR-Code nennen die Tabelle statt des Turnierbaums.
- Kommt ein **Ergebnis**, hält die Liste an, der Baum zeigt es groß, danach läuft die Folie zu Ende.
- **Show-Auslosung:** Ist die Runde fertig und der Topf steht, zeigt der Baum oben „**Auslosung bereit · 8 Namen**“,
  die Spiele der nächsten Runde leuchten ruhig in Gold. Der Hinweis bleibt stehen, bis ihr lost – dann kommen die
  Namen als Auslosung in die Spiele.
- **Gruppenphase → K.-o.-Phase:** Ist eine Gruppe fertig, steht oben „**Gruppe A beendet – diese ziehen ein**“, und die
  Platzierten kommen nacheinander auf ihre Plätze im Baum („Sieger Gruppe A“, „Zweiter Gruppe B“). Mit der letzten
  Gruppe heißt es „**Gruppenphase beendet – diese ziehen ein**“; ein Freilos im Baum zählt dabei als besetzt. Rückt
  später noch jemand aus einer Gruppe nach (Gleichstand entschieden, ein Eingezogener fällt aus), steht dort „**Aus
  Gruppe A rückt jemand nach**“. Beim Setzmuster Auslosung lost der Server erst, wenn alle Gruppen fertig sind, und
  füllt den Baum im selben Zug – dann kommt gleich „Gruppenphase beendet …“, kein eigener Auslosungs-Moment. Bei
  „Bewegung reduzieren“ stehen die Namen sofort da. Am TV ist die Tabelle eine eigene Folie, deshalb kommen die Namen
  hier nur im Baum herein; auf der Turnierbaum-Seite im Web gleiten sie aus der Gruppentabelle.
- **Sofort zufällig:** Mit jedem Ergebnis landet der Weiterkommer auf seinem gezogenen Platz – kurz oben „Zufällig
  gezogen · Name → Spiel“, der Platz leuchtet auf.
- Ist das Turnier noch nicht gestartet, zeigt der TV von selbst **Anmeldung offen** oder **Check-in**. Beim Status
  **Pausiert** zeigt er die Pause.
- **Anmeldung und Check-in zugleich** (vor Ort üblich: Einlass mit beidem): Solange man sich anmelden kann und ein
  Platz frei ist, bleibt der Anmelde-Bildschirm mit QR-Code (bei Turnieren vor Ort der Vor-Ort-Zugang) und den freien
  Plätzen – auch wenn der Check-in-Zeitraum schon begonnen hat. Den Check-in zeigt der TV, sobald ihr ihn startet
  (Status „Check-in“), die Anmeldung zu ist oder alle Plätze vergeben sind. Ob die Anmeldung offen ist, entscheidet
  dieselbe Regel wie auf der Turnierseite.
- **QR-Code im Check-in:** Gilt der Vor-Ort-Zugang, führt der QR-Code unten auch im Check-in dorthin („Vor Ort dabei?“) –
  Gäste brauchen dafür nicht den Aushang. Ohne Vor-Ort-Zugang zeigt er die Turnierseite.
- Ist das Turnier entschieden, bleibt die Siegerkarte stehen.
- **Saisonabschluss einer Liga-Staffel mit Belohnungen:** Statt der Siegerkarte kommt das **Podest** – Platz 2, Meister,
  Platz 3 mit Team, darüber Liga, Liga N und Season. Je Platz steht die Hauptbelohnung groß (Medaille vor Emblem, Banner und
  Titel; erst die für genau diesen Platz, dann ein Platzbereich), bis zu zwei weitere klein daneben. Die Sockel steigen
  nacheinander auf (3, 2, 1), die Belohnungen heben sich und glänzen, zuletzt kommt der Meister; danach parkt er wie sonst in
  der Ecke. Am TV stehen nur Belohnungen, die Gäste sehen dürfen (Season und Staffel öffentlich) und die nicht ruhen. Ohne
  Belohnung auf Platz 1 bis 3 bleibt die Siegerkarte wie bisher. Mit **Bewegung aus** steht das Podest sofort.
- **Saisonfinale: Auf- und Absteiger.** Nach dem Sieger-Moment drückt die Liga-Leitung im Admin unter **Ligen → Season → Reiter
  Abschluss → Saisonfinale am TV** auf **Weiter**: Der TV jeder abgeschlossenen Staffel der Season zeigt je Liga N, wer aufsteigt
  (links, grün, Pfeil hinauf) und wer absteigt oder ausscheidet (rechts, Pfeil hinunter), mit Platz und Ziel-Liga. Die Zeilen
  gleiten nacheinander auf ihren Platz – Aufsteiger von unten, Absteiger von oben –, danach kommt die Ziel-Liga, zuletzt die Linie
  unter dem Titel. Jedes weitere **Weiter** zeigt die nächste Liga N, **Ende** das gewohnte Bild. Solange der Schritt steht, wartet
  die Wiedergabeliste und die Kopfleiste zeigt **Saisonfinale** mit Liga und Season statt der eigenen Staffel. Nur bei öffentlichen
  Seasons; mit **Bewegung aus** steht das Bild sofort. Vor „Liga N“ im Titel und vor jeder Ziel-Liga steht das **Liga-Abzeichen**
  (#2561) – Liga 1 mit Krone, Liga 2 mit doppeltem Rand, ab Liga 3 schlicht. Das Wappen im Titel setzt sich mit den Spaltenköpfen
  leise auf, das in der Zeile kommt mit der Ziel-Liga.
  **Viele Teams:** Je Spalte stehen höchstens **8 Zeilen**, der Rest darunter als „und N weitere“ (Nr. 235). Die 8 sind eine
  Obergrenze (Nr. 238): Brechen lange Namen oder eine lange Ziel-Liga um, kommen nur so viele Zeilen, wie samt „und N weitere“
  sicher über der Fußleiste stehen – der Rest zählt zu „und N weitere“. Kein Name wird kleiner als die Mindestgröße für TV-Namen,
  nichts wird abgeschnitten oder verdeckt. Schließt eine Staffel ab, während das Finale läuft, zeigt ihr TV sofort dieselbe
  Liga N wie die anderen (Nr. 241).

  <img src="../assets/tv/tv-saisonfinale-1920.png" alt="TV bei 1920 Pixeln: Kopfleiste Saisonfinale, Liga 2, links Aufstieg mit zwei Teams und Ziel Liga 1, rechts Abstieg mit Ziel Liga 3 und ein Team, das ausscheidet" width="820">

  <img src="../assets/tv/tv-saisonfinale-viele-teams-1920.png" alt="TV bei 1920 Pixeln: Saisonfinale Liga 2 mit sehr langen Teamnamen und langen Ziel-Ligen, je fünf Zeilen in Aufstieg und Abstieg, darunter und 3 weitere bzw. und 5 weitere, alles über der Fußleiste" width="820">

**Pause bis:** Setzt ihr ein Turnier unter **Admin → eSports → Turniere → Turnier öffnen** auf **Pausiert**, erscheint
darunter das Feld **Pause bis**. Uhrzeit wählen, **Speichern**, und der TV zeigt „Weiter um …“ mit Countdown. **Ohne
Uhrzeit** zeigt er „Kurze Pause“. Beim Weiterspielen fällt die Uhrzeit von selbst weg.

### 3.3 Die Aufruf-Tafel

Die Tafel zeigt groß, wer an welche Station soll, mit Countdown. Ohne Aufrufe steht dort „Gerade keine Aufrufe“, dazu
die nächsten geplanten Spiele.

**Was ist ein Aufruf?** Ein Spiel gilt als aufgerufen, sobald ihr es in der **Turnierleitung** im Reiter **Stationen**
mit **Aufrufen** an einer Station aufgerufen habt, es aber noch nicht gestartet ist.

**Countdown:** Hat das Spiel eine geplante Uhrzeit, läuft der Countdown bis dahin. Hat es keine, läuft er ab dem
Aufruf so lange, wie bei **Zeit zum Antreten** steht (Standard 2 Minuten, 1 bis 30).

**Live-Warteschlange (vor Ort mit Stationen):** Hat das Turnier vor Ort Stationen, zeigt die Folie **Aufrufe** am
Turnierbaum-TV jede Station als eigene Zeile: **Jetzt** mit Spiel, Namen und Spielzeit (orange ab 80 % der Dauer, darüber
orange hinterlegt mit Warn-Symbol; dieselbe Uhr wie in der Turnierleitung, nach der Serverzeit; in einer Turnierpause steht sie) und **Als Nächstes** – aufgerufen mit „antreten bis …“ und Countdown, sonst mit der voraussichtlichen Zeit und
dem Verzug. Ruft die Turnierleitung auf oder startet ein Spiel, zieht die Tafel ohne Neuladen nach. Online-Turniere
und Turniere ohne Stationen zeigen die Aufruf-Tafel wie oben.

Eine Tafel für das **ganze Event** (alle Turniere) ist die Ansicht **Aufrufe**. Für ein einzelnes Turnier nehmt ihr den
Turnierbaum mit der Wiedergabeliste „Nur hier: nur Aufrufe“ (siehe 3.8).

### 3.4 Die Hallen-Tafel (Ansicht „Event“)

Der Tagesplan eines Events mit einer „jetzt“-Linie, alle Stationen, was läuft und was als Nächstes kommt. Sie zeigt die
Turniere und Fast-Lap-Challenges, die mit dem Event verknüpft sind. Ist nichts verknüpft, steht dort „Keine
verknüpften Turniere oder Fast Laps“. Sponsor-Moment und Laufband gibt es hier auch.

**Hinweis der Turnierleitung:** Schreibt die Turnierleitung einen Hinweis mit dem Haken „Auch am TV zeigen“
([Turniere, 3.17](turniere.md#317-hinweis-der-turnierleitung-an-alle)), steht er als oranges Band unter der Kopfleiste –
am Turnierbaum-TV die Hinweise dieses Turniers und die an sein ganzes Event, an der Hallen-Tafel die an das Event und
die einzelner Turniere (mit Turniername). Höchstens zwei zugleich, der neueste oben, mit Uhrzeit und Restzeit. Läuft er
ab oder wird er entfernt, verschwindet das Band von selbst. Es zeigt nur Text und Zeit, nie, wer geschrieben hat.

### 3.5 Die Stations-Ansicht

Ein Bildschirm direkt an einer Station. Er zeigt, was dort läuft oder als Nächstes kommt. Ist das Spiel dort gerade
entschieden, bleibt das Ergebnis eine Minute stehen (weiter, Loser Bracket oder raus), dann kommt das nächste. Ist das
nächste Spiel hier aufgerufen, steht „Aufgerufen – bitte jetzt hierher“ mit demselben Countdown wie auf der
Aufruf-Tafel.

### 3.6 Sponsoren am TV

Welche Sponsoren am TV laufen, entscheidet der Haken **TV / Anzeige** bei einem Sponsor (**Admin → Verein →
Sponsoren**). Drei Schalter in den Grundwerten, frei kombinierbar:

| Einstellung | Was passiert |
| --- | --- |
| **Sponsor-Moment** (und **höchstens alle** … Min.) | Ein Sponsor groß über die ganze Breite: „Unser Partner“ mit Logo. Die Sponsoren kommen der Reihe nach dran, nie während eines Ergebnisses. Standard: alle 3 Minuten |
| **„Runde präsentiert von“** | Hat eine Runde einen Sponsor, steht oben „Runde 2 präsentiert von“ mit Logo – bis die Runde fertig ist |
| **Laufband unten** | Die Sponsoren-Leiste unten rechts. Passen alle Logos hinein, steht sie still, sonst läuft sie – jedes Logo ist höchstens einmal zu sehen. Standard aus |

Sind alle drei aus, laufen am TV **keine** Sponsoren.

**Welcher Sponsor welche Runde präsentiert:** **Admin → eSports → Turniere → Turnier öffnen → Reiter „Turnierbaum“**,
darunter der Kasten **Runde präsentiert von**. Je Runde einen Sponsor wählen (oder „Kein Sponsor“) und **Speichern**.
Zur Auswahl stehen nur Sponsoren mit dem Haken **TV / Anzeige**. Der Kasten erscheint erst, wenn das Turnier einen
Turnierbaum hat.

**Bildzeit für den Sponsoring-Bericht** (#1955): Turnier-TV und Event-TV melden alle 30 Sekunden, welcher Sponsor wie
lange im Bild war – als Sponsor-Moment oder „Runde präsentiert von“. Gespeichert wird nur die Summe in Sekunden je
Sponsor, Tag, Turnier bzw. Event; das Event eines Turniers kommt aus dem Turnier. Gezählt wird nur, solange die TV-Seite
sichtbar ist, und nur für Turniere und Events rund um den heutigen Tag. Ob der Beamer eingeschaltet war, weiß die
Website nicht. Laufen zwei Bildschirme, zählen beide („zusammengerechnet über alle Bildschirme“). Das Laufband unten
zählt bewusst nicht: Dort wechseln die Logos zu schnell für eine ehrliche Zahl. Die Fast-Lap-TV-Seite zählt ebenfalls noch nicht.

### 3.7 Zahlen zwischendurch und Ton

- **Zahlen zwischendurch** (An/Aus) und **Zahlen höchstens alle** … Min. (Standard 10): Spiele gespielt, meiste Siege,
  knappster Zieleinlauf. Es kommen nur echte Zahlen, nie während eines Ergebnisses.
- **Ton beim Ergebnis** und **Gong beim Aufruf**: je ein kurzer Gong, beide **aus**. Nur für den Bildschirm mit
  Lautsprecher. Der Browser spielt Ton erst nach einem Klick: Auf dem TV steht dann klein „Für Ton einmal klicken“.
  Am Hallen-PC einmal in die Seite klicken, dann geht es.
- **Streckenwechsel bei Meisterschaften:** Wie lange (20 bis 120 Sekunden, Standard 45) eine Strecke im Bild bleibt.
  Ein Link mit fester Strecke wechselt nie; ein Bestzeit-Moment läuft immer zu Ende.

### 3.8 Ein Bildschirm weicht ab

Die Grundwerte gelten überall. Soll **ein** Bildschirm anders sein, klickt ihr die Abweichung im Baukasten an. Nur diese
steht dann im Link, alles andere folgt weiter den Grundwerten.

Beispiele:

- Der Beamer im Saal bekommt **Kontrast-Modus** und **Schrift Groß**.
- Ein Fernseher am Eingang zeigt „**Nur hier: nur Aufrufe**“. Dafür ist die Wiedergabeliste im Baukasten da, mit
  den Vorgaben „Nur hier: nur Aufrufe“, „nur Live-Spiele“, „nur Turnierbaum“ oder „eigene Liste“.
- Der Bildschirm mit Lautsprecher bekommt **Ton beim Ergebnis** an, alle anderen nicht.

Ändert ihr im Baukasten etwas, **öffnet den neuen Link am TV**. Die Grundwerte kommen von selbst an, die
Abweichungen stehen im Link und gelten erst nach dem Öffnen des neuen Links.

Einen vorhandenen Link ändern: Ihn im Feld **Vorhandenen TV-Link einfügen, um ihn zu ändern** einfügen und auf
**Übernehmen** klicken.

### 3.9 Anzeige-Schlüssel verwalten

Ganz unten auf der Seite, **Aktive Anzeige-Schlüssel**: Jeder Link mit Schlüssel steht dort mit Name, Turnier
(beziehungsweise „Event …“), Erstellungszeit und „zuletzt da“. **Widerrufen** beendet den Schlüssel sofort: Der
Bildschirm zeigt dann „Dieser TV-Link gilt nicht mehr“. Ein neuer Link geht jederzeit oben im Baukasten. Ein Schlüssel
endet von selbst eine Woche nach dem Turnier beziehungsweise Event.

Ein Turnier-Schlüssel erlaubt **nur das Anschauen dieses einen Turniers** (und seiner Stationen), ein Event-Schlüssel
**nur das Anschauen der Tafeln dieses einen Events**. Mehr kann damit niemand tun.

### 3.10 Fast Lap am TV

Ansicht **Fast Lap** im Baukasten, oder in der Challenge der Knopf **TV-Ansicht**. Der Bildschirm zeigt Podium und
Rangliste, so viele Zeilen, wie ohne Abschneiden Platz haben. Kommt eine neue Zeit, rückt die Zeile an ihren Platz, an
der Zeile steht kurz der Abstand (zum Beispiel „−1.204 s · persönliche Bestzeit“). Bei einer **neuen Bestzeit** liegt
etwa 3 Sekunden ein Moment über der Liste („Neue Bestzeit!“, mit Bild, Name, Zeit, Abstand und dem bisherigen
Halter). Bei Meisterschaften wechselt die Strecke; mit den Pfeiltasten am Gerät geht es von Hand. Unten steht ein
QR-Code zum Mitfahren. Mehr dazu im [Fast-Lap-Kapitel](fastlap.md).

---

## 4. Wenn etwas nicht klappt

| Fehlerbild | Ursache | Lösung |
| --- | --- | --- |
| „Dieser TV-Link gilt nicht mehr“ | Der Anzeige-Schlüssel wurde widerrufen | Im Baukasten **Neuen Schlüssel** erstellen und den neuen Link am TV öffnen |
| Der Turnierbaum-Link lässt sich nicht erstellen, **Link erstellen** ist grau | Es ist noch kein Turnier gewählt | Bei **Turnier** eines auswählen |
| Im Baukasten steht „Für den Turnierbaum erst ‚Link erstellen‘“ | Der Turnierbaum braucht den Schlüssel im Link | **Link erstellen** klicken, dann erscheint der Link |
| „Dieses Turnier hat noch keine Stationen“ | Für die Stations-Ansicht gibt es keine Station | Stationen unter **Admin → eSports → Stationen** anlegen |
| „Das ist kein Link einer TV-Seite“ beim Übernehmen | Der eingefügte Text ist keine Adresse einer TV-Seite | Den ganzen Link einfügen, beginnend mit der Adresse eurer Website |
| Änderung in den Grundwerten kommt nicht an | Nicht gespeichert (Knopf **Speichern**), oder der Link hat dafür eine eigene Abweichung | Speichern. Bei der Ansicht prüfen, ob unter „Abweichungen nur für diesen Bildschirm“ der Wert steht; dann gilt der Link-Wert |
| Der Bildschirm zeigt „Keine Aufrufe“, obwohl Spiele laufen | Ein Spiel ist erst aufgerufen, wenn es an einer Station aufgerufen und noch nicht gestartet ist | In der **Turnierleitung** im Reiter **Stationen** auf **Aufrufen** tippen |
| Hallen- oder Aufruf-Tafel zeigt ein Turnier „Nur Mitglieder“ nicht | Der Link hat keinen Anzeige-Schlüssel – der Bildschirm ist nicht angemeldet und sieht nur, was öffentlich ist | Im Baukasten bei **Event** oder **Aufrufe** **Link mit Schlüssel** erstellen und den neuen Link am TV öffnen (siehe 2.3) |
| Der Turnierbaum-TV zeigt den Check-in statt der Anmeldung | Die Anmeldung ist zu, alle Plätze sind vergeben, oder der Check-in wurde gestartet | Gewollt. Solange man sich anmelden kann und ein Platz frei ist, zeigt er die Anmeldung mit QR-Code |
| Aufruf-Tafel ohne Countdown | Ein Spiel ohne geplante Zeit zählt ab dem Aufruf | Bei **Zeit zum Antreten** die Minuten einstellen |
| Kein Ton beim Ergebnis | Ton ist standardmäßig aus, oder der Browser wartet auf einen Klick | **Ton beim Ergebnis** einschalten und am TV einmal klicken („Für Ton einmal klicken“) |
| „Gerade kein Sponsor für den TV“ | Kein Sponsor hat den Haken **TV / Anzeige** | Unter **Admin → Verein → Sponsoren** beim Sponsor den Haken setzen |
| „Sponsoren am TV sind ausgeschaltet“ | Alle drei Sponsor-Schalter sind aus | In den Grundwerten **Sponsor-Moment**, **Runde präsentiert von** oder **Laufband unten** einschalten |
| Am Rand fehlt etwas | Der Fernseher schneidet den Rand ab | **Sicherer Bereich** auf 3 % oder 5 % stellen |
| Der Bildschirm wird dunkel | Das Gerät schaltet in den Energiesparmodus | Bildschirmschoner und Energiesparen am Gerät ausschalten (siehe 2.1) |
| Unten steht orange „… konnten nicht aktualisiert werden“ mit dem Knopf **Neu laden** | Das Nachladen hakt (Internet weg oder Server nicht erreichbar). Der Bildschirm zeigt solange den letzten Stand („Stand 14:20:03“) | Internet am Gerät prüfen, auf **Neu laden** klicken oder `F5` drücken |
| Kein Cookie-Hinweis auf dem TV | Gewollt: Auf Anzeige-Seiten läuft nur das Nötige, dort klickt niemand | Nichts zu tun |

---

## 5. Häufige Fragen

**Brauche ich am Hallen-PC ein Konto?**
Nein. Der Turnierbaum läuft mit dem Anzeige-Schlüssel im Link, die anderen Ansichten sind öffentlich. Hat das Event
Turniere „Nur Mitglieder“, bekommen Hallen- und Aufruf-Tafel einen Event-Schlüssel (siehe 2.3).

**Was passiert, wenn jemand den Link fotografiert?**
Mit einem Turnierbaum-Link kann man nur dieses Turnier ansehen, mit einem Event-Link nur die Tafeln dieses Events.
Ihr könnt den Schlüssel jederzeit widerrufen.

**Kann ich mehrere Bildschirme für ein Turnier haben?**
Ja. Erstellt je Bildschirm einen eigenen Link mit eigenem Namen. Dann seht ihr unter **Aktive Anzeige-Schlüssel**, welcher
zuletzt da war, und könnt einen einzeln widerrufen.

**Muss ich nach einer Änderung bei den Grundwerten die Bildschirme neu starten?**
Nein, die Grundwerte kommen ohne Neuladen an. Nur wenn ihr eine **Abweichung** im Link geändert habt, braucht der
Bildschirm den neuen Link.

**Wo stelle ich ein, welcher Sponsor eine Runde präsentiert?**
Beim Turnier, nicht unter TV & Beamer: **Admin → eSports → Turniere → Turnier öffnen → Reiter „Turnierbaum“**.

**Kann der TV ein Event ohne Turnier zeigen?**
Die Hallen-Tafel zeigt die mit dem Event verknüpften Turniere und Fast-Lap-Challenges. Ohne Verknüpfung ist sie leer.
