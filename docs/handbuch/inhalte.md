# Inhalte: News, Galerie und Seiten – Handbuch

Was auf der Website steht und wer es pflegt: News schreiben und verteilen, Galerie und Alben (mit den Fotos, die
Mitglieder von Events einsenden), die Medien-Bibliothek, „Über uns“ mit Zeitstrahl, Werten und Vereinsfoto, Sponsoren
und Partner, die Seite „Sponsor werden“, die Referenzen und die Serien (externe Wettbewerbe über eine Saison).

**Wo im Admin:**

- **Admin → Content → News** (`/admin/news`) – Beiträge, **Neuer Beitrag** (`/admin/news/new`)
- **Admin → Content → Galerie** (`/admin/gallery`) – Alben und **Eingesandte Fotos**
- **Admin → Content → Medien** (`/admin/media`) – alle hochgeladenen Dateien
- **Admin → Verein → Über uns** (`/admin/about`) – die Texte der Seite „Über den Verein“
- **Admin → Verein → Sponsoren** (`/admin/sponsors`) – Sponsoren und die Seite „Sponsor werden“
- **Admin → Verein → Partner** (`/admin/partners`) – befreundete Vereine, Veranstalter, Communitys
- **Admin → Verein → Referenzen** (`/admin/references`) – Turnierteilnahmen des Vereins
- **Admin → Verein → Serien** (`/admin/reference-series`) – Turnierserien, Rennligen und Team-Ligen über eine Saison
- **Admin → Content → Navigation** (`/admin/nav`) – das Menü der Website (3.10)

Öffentlich: **/news**, **/gallery**, **/about**, **/sponsors**, **/partners**, **/references**.

Wer das darf: der Bereich **Redaktion**. Zwei Ausnahmen: **Eingesandte Fotos** in der Galerie geben auch die
**Vereinsverwaltung** (der Vorstand) frei, ohne Alben pflegen zu dürfen; **Events** und deren Newsletter gehören zur
Turnierleitung. Die Turnierleitung allein darf keine News, Galerie, Sponsoren oder Partner bearbeiten.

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
| **News** | Beitrag mit Bild, Video, Verknüpfungen, geplantem Termin, Newsletter und Discord-Meldung | Content → News |
| **Galerie** | Alben mit Abschnitten, Bildern und Videos, an ein Event gehängt | Content → Galerie |
| **Eingesandte Fotos** | Mitglieder schicken Fotos vom Event, ihr gebt frei oder lehnt ab | Content → Galerie, oben |
| **Medien** | Eine Bibliothek für alles Hochgeladene, mit Drehen, Aufräumen, Prüfen | Content → Medien |
| **Über uns** | Leitbild, Zeitstrahl, Werte und Ziele, Vereinsfoto, Zahlen | Verein → Über uns |
| **Sponsoren** | Logo, Stufe, Laufzeit, wo der Sponsor erscheint | Verein → Sponsoren |
| **Sponsor werden** | Zahlen, Leistungen je Stufe, Mappe als PDF | Verein → Sponsoren, Kasten unten |
| **Partner** | Eigene Seite je Partner mit Kanälen, Tools und gemeinsamen News | Verein → Partner |
| **Referenzen** | Turnierteilnahmen mit Platzierung, für den Auftritt des Vereins | Verein → Referenzen |
| **Serien** | Externe Wettbewerbe über eine Saison: Spur, Saisons und ihre Regeln | Verein → Serien |

---

## 2. Einrichten Schritt für Schritt

1. **Über uns** füllen: Admin → Verein → Über uns (3.5). Das Vereinsfoto, ein paar Zeitstrahl-Einträge, Werte und Ziele.
2. **Sponsoren und Partner** anlegen (3.6, 3.7), sofern ihr welche habt. Mit Dolibarr-Anbindung kommen Name und Art von dort
   ([Dolibarr](../DOLIBARR.md)).
3. **Referenzen** eintragen (3.8), sobald es Turnierteilnahmen gibt.
4. **Erste News** schreiben (3.1) und veröffentlichen.
5. Für jedes Event ein **Album** anlegen (3.3), wenn die Fotos da sind.

---

## 3. Die Funktionen einzeln

### 3.1 News schreiben

1. **Admin → Content → News → Neuer Beitrag**. Ein neuer Beitrag ist immer ein **Entwurf** – beim ersten Speichern geht
   nichts hinaus.
2. **Titel**, **Adresse (Link)** (entsteht aus dem Titel, z. B. `/news/herbst-lan-2026`), **Kurzbeschreibung** (steht in der
   Liste, in Suchmaschinen und beim Teilen), **Inhalt**. Formatiert wird mit den Knöpfen über dem Text; Karten für Turniere,
   Events und Fast Laps setzt ihr unter **Personen und Verknüpfungen** mit **Einbetten** hinein.

   **Umbenennen:** Ändert ihr den **Titel** eines gespeicherten Beitrags, baut der Server beim Speichern die **Adresse (Link)** neu aus
   dem Titel – auch wenn sie vorher von Hand gesetzt war. Die **alte Adresse leitet weiter**, auch nach mehrmaligem Umbenennen; Links
   aus Newsletter und Discord funktionieren also weiter. Die Link-Vorschau (WhatsApp, Suchmaschinen) nennt bei öffentlichen,
   veröffentlichten Beiträgen auf der Website gleich die neue Adresse („Nur App“ nicht). Eine eigene Adresse: im selben Speichern auch
   **Adresse (Link)** ändern – die eingetragene gilt; ist sie belegt, hängt der Server eine Zahl an (`-2`). Bekommt später ein anderer
   Beitrag den alten Titel, gehört ihm die alte Adresse. Bei Events und Turnieren ist es genauso ([Events 3.1](events.md#31-event-anlegen-und-veröffentlichen)).
3. **Bild** (oben und beim Teilen). Optional **Video (YouTube-Link)**: erscheint oben als Player, statt des Bilds, und erst
   nach Zustimmung zu externen Medien.
4. **Kategorie**: Verein, Turniere, Events, Community, Sponsoren, Mitglieder, Teams, Ankündigung, Rückblick, Wartung.
5. **Sichtbarkeit**: **Öffentlich**, **Nur registrierte Community**, **Nur Vereinsmitglieder**, **Nur intern (Admins)**.
   Direkt darunter **Wo erscheint der Beitrag?**: **Website und App** (Standard, wie bisher), **Nur App** oder **Nur Website**.
   Beides gilt zusammen – „Nur App“ und „Nur Vereinsmitglieder“ heißt: nur Mitglieder, nur in der App. Was die Wahl bewirkt,
   steht unter [News nur in der App oder nur auf der Website](#news-nur-in-der-app-oder-nur-auf-der-website).
6. **Wann erscheint der Beitrag?** – eine von drei Möglichkeiten:
   - **Entwurf**: nur das Admin-Team sieht ihn, nichts wird verschickt.
   - **Jetzt veröffentlichen**: erscheint beim Speichern.
   - **Geplant**: mit **Termin**; der Beitrag erscheint dann von selbst. Ein Termin in der Vergangenheit wird nicht gespeichert.

   Vor dem Veröffentlichen oder Planen kommt eine **Rückfrage**, was hinausgeht: „Der Newsletter geht sofort an 214 Personen
   mit Newsletter-Zustimmung. Discord bekommt eine Meldung.“ Abbrechen speichert nichts. Ein schon verschickter Newsletter geht
   nie ein zweites Mal von selbst hinaus. **Anpinnen** hält den Beitrag oben in der News-Liste und auf der Startseite –
   bis zum Tag unter **Angepinnt bis** (einschließlich; vorgeschlagen sind 14 Tage ab dem Tag, an dem der Beitrag
   erscheint – bei einem geplanten Beitrag ab seinem Termin; ein Ende davor nimmt der Server nicht an). Danach rutscht er
   von selbst normal in die Liste, auf der Website und in der App. Die News-Liste der Verwaltung zeigt das Ende
   („Angepinnt bis 21.10.2026“) bzw. „Anpinnen abgelaufen“; erneut anpinnen schlägt wieder 14 Tage vor. Beiträge, die schon
   vor dieser Umstellung angepinnt waren, bleiben 14 Tage ab ihrem Erscheinen angepinnt, frühestens aber bis 14 Tage nach
   der Umstellung am 20.11.2026, also bis 04.12.2026.
7. **Personen und Verknüpfungen**: Benutzer markieren (nur aktive öffentliche Profile; ein Klick setzt den Profil-Link in den
   Text) und **Verknüpfte Events**, **Turniere** und **Fast-Lap Challenges** – mit Suchfeld, Gewähltes steht oben, Entwürfe
   sind gekennzeichnet (deren Karte sehen Besucher erst, wenn sie veröffentlicht sind). **Einbetten** setzt die Karte in den Text.
8. Die **Checkliste** zeigt, was noch fehlt (Titel, Kurzbeschreibung, Bild, Text, Sichtbarkeit, Google und Teilen). Darunter
   **So erscheint der Beitrag**: bei Google, beim Teilen, mit Link und ob Suchmaschinen ihn finden dürfen. Ohne Bild nimmt die
   Seite ein allgemeines Bild.
9. Speichern.

**Autor und Verlauf** (rechts, bei bestehenden Beiträgen): Den **Autor** ändert ihr über die Personensuche – er steht auf der
News-Seite unter „Von“. Darunter steht, wer den Beitrag **zuletzt geändert** hat, und der **Verlauf** (aufklappen): angelegt,
geändert (mit den Feldern), zurückgezogen, wiederhergestellt – wer und wann.

**Vorschau:** Öffentliche Listen (News-Seite, Startseite, Vereinsseite, Mitgliederbereich, Suche) zeigen auch dem Admin-Team nur,
was Besucher sehen – nie Entwürfe oder geplante Beiträge. Die Vorschau gibt es über **Vorschau ansehen** im Editor oder
**Vorschau** in der Liste: die echte Seite mit dem Band **„Noch nicht öffentlich“** und dem Weg zurück in den Editor.

Die Liste unter Content → News hat Suche, Filter nach Stand (Veröffentlicht, Geplant, Entwurf, Zurückgezogen), Kategorie und
Sichtbarkeit und eine CSV mit Begriffen statt Rohwerten. Beiträge, die nicht überall erscheinen, tragen unter der Sichtbarkeit
ein kleines Schild **Nur App** bzw. **Nur Website**; die CSV hat dafür die Spalte „Kanal“.

**Zurückziehen statt Löschen:** Was schon öffentlich war, wird **zurückgezogen**: Der Beitrag verschwindet aus allen Listen,
seine Adresse bleibt – wer einem Link aus Newsletter oder Discord folgt, sieht „Beitrag zurückgezogen“ statt „nicht gefunden“.
**Wiederherstellen** holt ihn als Entwurf zurück; veröffentlicht wird dann wieder bewusst im Editor. Nur Entwürfe, die nie
hinausgingen, lassen sich **löschen** (endgültig, mit Rückfrage). Zurückziehen geht in der Liste oder im Editor (bei einem
schon öffentlichen Beitrag heißt die Wahl dort **Zurückziehen** statt „Entwurf“). **Eine schon gepostete Discord-Meldung bleibt
stehen** – die Website löscht sie nicht; wer auf den Link tippt, sieht den Hinweis. Soll die Meldung weg, löscht ihr sie in
Discord von Hand. Ein verschickter Newsletter lässt sich ohnehin nicht zurückholen.

Die Vorschau sehen alle, die News pflegen – das Admin-Team und, wer den Bereich **Redaktion** über eine Freigabe oder einen
Vorstandsposten hat. Als **Autor** lässt sich nur ein aktives Konto aus der Redaktion wählen. „Jetzt veröffentlichen“ nimmt die
Uhr des Servers.

**Verteilen** (Kasten am Beitrag; am Handy zugeklappt): Zeigt, was hinausgeht – den **Newsletter** mit der Zahl der Empfänger
(nie Namen), die Meldung an Mitglieder oder Vorstand und die Discord-Vorschau.

- Schon vor dem ersten Speichern steht dort, an wie viele Personen der Newsletter bei dieser Sichtbarkeit ginge.
- Veröffentlicht ihr, geht der Newsletter von selbst an die Abonnenten: „Geht beim Veröffentlichen von selbst an …“. Mit
  **Jetzt senden** schickt ihn die Redaktion von Hand. Danach steht dort „gesendet am … an …“. **Mail ansehen** zeigt die Mail
  vorher so, wie sie hinausgeht (mit eurem Namen als Anrede).
- Ein **zweites Mal** senden nur Redaktion und System, immer mit Rückfrage.
- **Entwürfe** und **Nur intern** gehen nicht als Newsletter hinaus.
- Die Meldung „intern“ geht per Benachrichtigung nur an die, die den Inhalt sehen dürfen: bei **Nur Vereinsmitglieder** an aktive
  Mitglieder und Ehrenmitglieder, bei **Nur intern** an die Vereinsverwaltung. Öffentliche Beiträge melden so niemanden
  (dafür sind Newsletter und Discord da). Wer das nicht will, schaltet das Thema „Vereinsintern“ ab, siehe [Mails und
  Benachrichtigungen](mails.md).
- Discord: Öffentliche News gehen über den Bot in den Kanal, den ihr unter Verbindungen → Discord gewählt habt
  ([Discord](discord.md)). Alles Nicht-Öffentliche geht nie in einen öffentlichen Kanal.
- **Nur App** geht weder als Newsletter noch nach Discord hinaus – beide führen zur Website, die den Beitrag nicht zeigt.
  Ist der Beitrag öffentlich (oder „Nur registrierte Community“), steht in der Box **App-Push**: Beim Veröffentlichen geht
  ein Push an alle App-Nutzer, die „News & Events“ per Push bekommen wollen – danach „App-Push gesendet am … an …“.

#### News nur in der App oder nur auf der Website

Mit **Wo erscheint der Beitrag?** erreicht ihr gezielt die Nutzer der LionsAPP (etwa „Update da“ oder eine Aktion nur in der
App) – oder lasst einen Beitrag aus der App heraus.

| | Website und App | Nur App | Nur Website |
|---|---|---|---|
| News-Seite, Startseite, Suche, Event-Seite der Website | ja | nein | ja |
| Google, Sitemap, Link-Vorschau mit Titel und Bild | ja | nein | ja |
| News-Liste, Startseite und Suche der App | ja | ja | nein |
| Newsletter-Mail, Discord-Meldung | ja | nein | ja |
| App-Push an alle App-Nutzer mit Zustimmung für „News & Events“ (nur öffentlich bzw. Community) | nein | ja, einmal beim Veröffentlichen | nein |
| Meldung an Mitglieder bzw. Vorstand und Erwähnungen | App-Push, Browser, Glocke | nur App-Push und Postfach der App | Browser und Glocke, kein App-Push |

- **Link zu „Nur App“ auf der Website:** Wer die Adresse im Browser öffnet (etwa weil jemand den Beitrag aus der App geteilt
  hat), sieht keinen Inhalt, sondern **„Nur in der LionsAPP“** mit den Knöpfen zum Store. Die Link-Vorschau in WhatsApp & Co.
  zeigt nur „News in der LionsAPP“, ohne Titel und Bild, und Suchmaschinen nehmen die Seite nicht auf.
- **Link zu „Nur Website“ auf dem Handy:** Ist die App installiert, öffnet Android Links auf `/news/…` in der App. Dort öffnet
  sich der Beitrag trotzdem – sonst landeten Newsletter- und Discord-Links bei „nicht gefunden“. In Listen der App steht er nie.
- Die **Vorschau** der Redaktion zeigt einen „Nur App“-Beitrag auch auf der Website, mit dem Band **„Nur in der App“**.
- Alte Beiträge gelten als **Website und App**; es ändert sich nichts, solange ihr die Auswahl nicht umstellt.
- **App-Push bei „Nur App“:** einmal je Person, wenn der Beitrag erscheint (auch zum geplanten Termin), nur an Personen mit
  App und Push-Zustimmung für „News & Events“; die Ruhezeit gilt wie bei allen Meldungen. Klappt die Zustellung an den
  Push-Dienst nicht, versucht es das System nach einer Minute noch einmal (bis zu fünfmal); niemand bekommt den Push doppelt.
  „Gesendet … an N Personen“ in der Box zählt nur, wer den Push wirklich bekam – ohne Personen ohne gültiges Gerät und ohne
  gescheiterte Zustellungen. Erneutes Speichern, Zurückziehen und wieder Veröffentlichen schicken keinen zweiten Push. Wird ein schon öffentlicher Beitrag erst später auf „Nur App“
  gestellt, geht kein Push hinaus – das sagt die Box schon beim Umstellen. Ist ein Beitrag beim Erscheinen älter als
  24 Stunden (etwa ein alter Entwurf mit früherem Datum), geht ebenfalls kein Push hinaus; die Box nennt den Grund.
  Mitglieder- und Vorstands-News „Nur App“ gehen wie bisher nur an Mitglieder bzw. Vorstand. Wird so eine News später
  öffentlich, bekommt den App-Push nur, wer die Mitglieder-Meldung noch nicht hatte.
- „Alle gelesen“ und „Gelesene löschen“ in der Glocke der Website lassen Meldungen, die nur in der App stehen, unberührt –
  und umgekehrt.
- **Adventkalender:** Ein Türchen mit einer News „Nur App“ zeigt auf der Website nur seinen Text, in der App die News –
  und umgekehrt. Im Editor steht beim Beitrag „Nur App“ bzw. „Nur Website“.

<img src="../assets/news/news-kanal-editor.png" alt="News-Editor: unter Sichtbarkeit die Auswahl „Wo erscheint der Beitrag?“ mit Hinweis, was „Nur App“ bewirkt" width="360">

**So erscheint ein Beitrag auf der Website** – die Redaktion muss dafür nichts extra tun:

- **Angepinnt** heißt: Der Beitrag steht als breiter **Aufmacher** oben auf **/news** und auf der Startseite – Bild links,
  Kategorie, Titel, Kurzbeschreibung und „Weiterlesen“ rechts (am Handy untereinander). Sind mehrere angepinnt, ist der
  neueste der Aufmacher, die anderen stehen vorne im Raster. Ohne angepinnten Beitrag zeigt die Startseite den neuesten.
- **Ohne Banner** bekommt der Beitrag eine **Text-Karte**: eine Fläche in der Farbe der Kategorie (Turniere Cyan, Events
  Violett, Verein und Mitglieder Gold, sonst Grau) mit dem ersten Satz der Kurzbeschreibung und dem Vereinslöwen. Ist ein
  Turnier mit veröffentlichten Ergebnissen verknüpft, zeigt die Karte stattdessen Pokal und den Sieger. Dasselbe Bild steht
  nie zweimal nebeneinander – die Wiederholung bekommt ebenfalls die Text-Karte.
- **Filter** über der Liste: nur Kategorien, in denen der Besucher wirklich etwas sieht, mit Anzahl; eine Zeile zum Wischen,
  die Suche als Lupe am Ende.
- **Verknüpfte Turniere und Events** (höchstens drei) stehen als Karte **nach dem ersten Absatz**: Beginn, freie Plätze und
  **Anmelden** – das führt direkt zur Anmeldung auf der Turnier- bzw. Event-Seite. Ist die Anmeldung zu, steht dort der Stand
  (ausgebucht, öffnet am …, läuft, Ergebnisse). Schreibt den wichtigsten Satz also in den ersten Absatz.

#### News-Entwurf aus Ergebnissen (Turnier, Fast Lap, Serie)

Nach einem **beendeten Turnier**, einer **vorbeigegangenen Fast Lap** und einer **abgeschlossenen Serien-Saison** steht oben
in der Verwaltung der Knopf **„News-Entwurf erstellen“** – nur für die Redaktion. Er schreibt einen Bericht aus den Daten,
ohne KI, aus festen Textbausteinen:

- **Titel** und **Kurzbeschreibung** mit dem Sieger, dazu ein kurzer Einstieg.
- **Kurz zusammengefasst:** was, wann, wo, wie viele dabei waren, Stand „abgeschlossen“.
- **Das Podest** (Plätze 1–3; bei Rennserien mit Teamwertung auch das Podest der Teams).
- **Besonderheiten:** meiste Siege, gespielte Partien, Bestzeiten je Strecke, Pole-Positions, schnellste Runden, Fahrer des
  Tages – je nachdem, was die Daten hergeben.
- **Unsere Spieler:** jedes Vereinsmitglied mit einem Satz Lob – nach Platz, mit Verbesserung gegenüber der Saison davor
  (Serie) und eigenen Bestleistungen. Im Podest steht „(Vereinsmitglied)“, in der Tabelle sind ihre Zeilen fett.
- **Endstand** bzw. **Gesamtwertung** (die ersten 16, der Rest steht auf der Seite) und der **Link** zur Turnier-, Fast-Lap-
  bzw. Serienseite. Das **Titelbild** kommt vom Turnier bzw. der Fast Lap, sonst vom Event; bei der Serie das Logo.

**Bei Serien** (vor allem Rennserien) stehen die Vereinsfahrer vorne: Das beste Mitglied wird – wenn es unter den
ersten zehn oder im ersten Drittel landet – schon im Einstieg genannt und bekommt einen eigenen Absatz **„Im Blick“** mit
Platz, Punkten, Siegen, Podien, gefahrenen Rennen von gesamt, Ausfällen, Team und dem Vergleich zur Vorsaison derselben
Serie („Platz 16 in 2025 / 2 (+13 Plätze)“). In „Unsere Spieler“ steht jedes Mitglied mit diesen Zahlen in einer Zeile,
darunter die Vereinsteams in der Teamwertung. Namen mit Vereinsprofil sind auf das Profil verlinkt (Podest, Absätze,
Tabelle); Mitglieder weiter hinten bleiben in der Tabelle, ausgelassen werden nur Plätze ohne Mitglied. Vor dem Erstellen
fragt ein Dialog nach **eigenen Auszeichnungen** (z. B. „Driver of the Season“ – Titel und Name, freie Zeilen); sie stehen
unter „Auszeichnungen“ und bleiben am Entwurf gemerkt.

**Je nach Art:** Turniere nennen den **Modus** (K.-o., Doppel-K.-o., Gruppen, Schweizer System, Liga …), im Baum den
Weg aufs Podest („Finale gewonnen“) und das **Finale** mit Ergebnis; bei Schweizer System, Liga und „Jeder gegen jeden“
steht je Mitglied die **Bilanz** (Siege und Niederlagen). Serien sprechen die Sprache ihrer Art: Rennserien „Rennen“ und
„Fahrerwertung“, Turnierserien (etwa TFT) „Turniertage“, „Tagessiege“ und den **besten Turniertag**. Fehlt eine Angabe,
entfällt ihr Baustein. Mitglieder mit öffentlichem Profil sind bei Turnier und Fast Lap auf ihr Profil verlinkt; das
gilt wie eine @-Erwähnung – beim Veröffentlichen bekommen sie die übliche Erwähnungs-Meldung.

**Grafiken:** Der Entwurf bekommt von selbst bis zu drei Bilder im Stil der Teilen-Bilder – das **Podest**, die Karte
**„Im Blick“** des besten Mitglieds und die **Tabelle** (die ersten zwölf und jedes Mitglied weiter hinten). Mitglieder
tragen darin ein goldenes Schild „VEREIN“. Die Bilder liegen in der Medienverwaltung; bei einer Serie ist das Podest das
Titelbild, bei Turnier und Fast Lap bleibt das eigene Titelbild (bzw. das des Events). Ändern sich die Daten nicht, legt
ein zweiter Klick keine neuen Bilder an. Im Dialog der Serie lassen sich außerdem **Bilder des Veranstalters**
auswählen – nur die, die die Serienseite öffentlich zeigt (freigegeben, Ergebnis veröffentlicht, kein ausgeblendeter
Name darin). Sie werden als eigene Bilder übernommen und stehen unter „Bilder des Veranstalters“ mit Termin und Art.

Es entsteht **immer nur ein Entwurf** (Kategorie „Rückblick“, gleiche Sichtbarkeit wie die Quelle, nie offener). Ihr prüft
ihn im Editor und veröffentlicht ihn selbst – vorher geht nichts hinaus (kein Newsletter, kein Discord, kein Push).
**Ein zweiter Klick** öffnet denselben Entwurf: Habt ihr ihn noch nicht angefasst, kommen die neuesten Daten hinein;
habt ihr ihn bearbeitet oder schon veröffentlicht, bleibt er, wie er ist. Wer einen frischen Bericht will, löscht den
Entwurf und klickt erneut.

**Welche Namen drinstehen:** nur, was die öffentlichen Seiten auch zeigen. Bei der Fast Lap steht, wer kein öffentliches
Profil hat, so da wie auf der Bestenliste, bei der Serie fehlen ausgeblendete Namen ganz, gesperrte oder gelöschte Konten
heißen „Spieler“. Bei Team-Turnieren steht das Team, nicht die einzelnen Spieler.

<table><tr>
<td><img src="../assets/news/news-aufmacher.png" alt="News-Seite: angepinnter Beitrag als breiter Aufmacher, darüber die Filterzeile" width="560"></td>
<td><img src="../assets/news/news-anmeldekarte-handy.png" alt="Anmelde-Karten im Beitrag am Handy: Turnier mit freien Plätzen und Anmelden, Event ausgebucht" width="220"></td>
</tr></table>

### 3.2 Die Medien-Bibliothek

**Admin → Content → Medien.** Hier liegt alles Hochgeladene: News-Bilder, Galerie, Sponsoren, Banner.

- **Medien hochladen** (Bilder und Videos). Wie groß eine Datei sein darf, sagt der Server: Das Bildfeld zeigt seine Grenze an,
  ist etwas zu groß, steht das in der Meldung.
- Die Liste zeigt **alle** Dateien, je 60 auf einer Seite (**Zurück**, **Weiter**). Suche (auch nach dem ursprünglichen
  Dateinamen) und Filter (Art, Bereich, Ungenutzt, Nicht erfasst, Duplikate) gelten für alle Dateien, nicht nur für die Seite.
- Ein Klick auf eine Datei öffnet ein Blatt mit Vorschau, Angaben und **Verwendet in** (wo sie eingebaut ist), dazu **Links** und
  **Rechts** (drehen), **Adresse kopieren**, **Herunterladen** und **Löschen**. „Datei endgültig löschen?“ fragt vorher nach.
- **Drehen** fragt nach und nennt, an wie vielen Stellen das Bild steht. Danach erscheint es überall gedreht, auch die kleineren
  Fassungen und in alten Chats. Nur gespeicherte Ergebnisse (Ergebnisblatt, Liga-Spiel) behalten ihre Adresse: Dort kann es im Browser
  noch bis zu 30 Tage ungedreht zu sehen sein. Der Dateiname bleibt, Links in Newslettern oder auf Discord funktionieren weiter.
  Animierte Bilder und Bilder aus der Mitgliederverwaltung lassen sich nicht drehen.
- **Sticker** in alten Nachrichten zählen als Verwendung: Das Bild eines gelöschten Stickers bleibt, solange ein Chat es zeigt.
- Die **Medien-Prüfung** zeigt unter anderem Verweise ins Leere (Bildfelder zeigen auf Dateien, die es nicht mehr gibt), Einträge
  ohne Datei, doppelte Dateien und Dateien ohne Verwendung. **Alte Uploads einsortieren** ordnet alte Uploads einem Bereich zu. Das
  braucht ihr nur bei Bedarf.
- Überall, wo ein Bild gewählt wird (Banner, Album, Sponsorenlogo …), könnt ihr neu hochladen **oder aus den schon hochgeladenen
  Medien wählen**, mit Suche und **Mehr laden**.

**Löschen** prüft vorher auch Stellen, die „Verwendet in“ nicht aufzählt, etwa die Map in einem gespeicherten Ergebnisblatt. Zeigt so eine
Stelle die Datei noch, fragt die Mediathek nach; bestätigt ihr, fehlt das Bild dort danach.

**Aufräumen** – beides fragt vorher nach und steht im Protokoll:

- **Ungenutzte löschen** nennt, wie viele Dateien und wie viel Platz es sind. Beim Löschen prüft der Server jede Datei noch einmal,
  auch in Feldern, die die Liste „Verwendet in“ nicht kennt; was inzwischen verwendet wird, bleibt und steht in der Meldung. Nie
  gelöscht werden Uploads der letzten 24 Stunden (das Formular dazu ist vielleicht noch offen), Uploads von Mitgliedern, Dateien
  ohne Upload-Eintrag und Kamera-Originale. Bei mehr als 500 Dateien nennt die Rückfrage „die ersten 500 von …“, die übrigen löscht
  ein weiterer Klick.
- **Diese Datei behalten, Kopien ersetzen** (im Blatt einer Datei mit Duplikaten): Jede Stelle, die eine inhaltsgleiche Kopie zeigt,
  zeigt danach diese Datei, die Kopien werden gelöscht. Es bleiben: Kopien aus Uploads von Mitgliedern und Kopien, die gespeicherte
  Ergebnisse noch zeigen (Map im Ergebnisblatt, Liga-Spiel, Preisbild) – die Meldung nennt ihre Zahl, die Zeile der Kopie trägt den
  Hinweis „wird noch von gespeicherten Ergebnissen gezeigt“.

### 3.3 Galerie und Alben

**Admin → Content → Galerie.** Oben **Neues Album**.

- Ein Album hat **Titel**, **Slug** (der Name in der Adresse), **Beschreibung**, **Cover-Bild**, **Aufgenommen am**, **Verknüpftes
  Event**, **Sichtbarkeit** (Öffentlich, Community, Nur Mitglieder), **Sortierung** und den Haken **Veröffentlicht**.
- Im Album: Bilder aus der **Medienbibliothek** wählen (**Auswahl hinzufügen**) oder hochladen; **Videos** als Link (YouTube,
  Twitch, Kick, Vimeo oder direkte MP4/WebM-Adresse) mit **Vorschaubild**; **Titel / Caption** je Medium.
- **Nachträglich ändern:** Der Stift auf einer Kachel (am Handy immer sichtbar, am PC beim Darüberfahren) öffnet
  **Medium bearbeiten** mit **Beschriftung** und **Reihenfolge** – eine kleinere Zahl steht im Abschnitt weiter vorn.
  Beim Hochladen wird der Dateiname zur Beschriftung; hier macht ihr daraus etwa „Siegerehrung“.
- **Abschnitte** gliedern ein Album (zum Beispiel „Aufbau, Tag 1, Tag 2“). Löscht ihr einen Abschnitt, bleiben die Medien im
  Album unter „Ohne Abschnitt“.
- Ein Album, das an ein Event hängt, zeigt dort seine Kachel; das Album verweist mit „Vom Event: …“ zurück.
- **Mehrere auf einmal:** Die Häkchen auf den Kacheln (**Alle auswählen** darüber) wählen Medien aus. Danach **Verschieben nach …**
  oder **Aus dem Album nehmen** – mit Rückfrage und im Protokoll. Die Medienauswahl hat eine Suche; was ihr angekreuzt habt, bleibt
  beim Suchen erhalten.
- **Löschen** eines Albums oder Eintrags nimmt die Einträge weg, die **Dateien bleiben in den Medien** (dort löscht ihr sie, wenn
  sie weg sollen). Nur eingesandte Fotos, die noch auf Freigabe warten, gehen mit dem Album mit.

**Hinweis „Die Fotos sind da“:** Veröffentlicht ihr ein Event-Album, meldet ein Job das **einmal je Person** an die Angemeldeten
des Events (Event-Anmeldung, Turniere des Events, Teams mit allen Mitgliedern). Er wartet, bis zehn Minuten lang keine Fotos
mehr dazukommen; alte Alben melden nichts. Bei Alben mit „Nur Mitglieder“ erfahren es nur Mitglieder. Mehr: [Mails und
Benachrichtigungen](mails.md).

### 3.4 Fotos vom Event einsenden und freigeben

**Einsenden:** Mitglieder (wer Mitglieder-Inhalte sieht) sehen im Album eines Events **Fotos einsenden** („Warst du dabei?“),
vom ersten Event-Tag bis **sieben Tage nach dem letzten**. Bis zu **20 Bilder** je Person und Album, aus der Galerie oder vom PC, am
Handy auch mit der Kamera. Pflicht ist der Haken **Die Personen auf den Fotos sind einverstanden, dass die Bilder in der
Galerie erscheinen**. Mit **Mit meinem Namen zeigen („Foto: …“)** wählt die Person, ob ihr Name dabeisteht. Gäste sehen den Knopf
nicht. Jedes Bild wird neu gespeichert (ohne Ort und Kamera-Daten), liegt bis zur Freigabe privat und geht durch die Bildprüfung.

**Freigeben:** **Admin → Content → Galerie**, Kasten **Eingesandte Fotos** (nach Album sortiert). Der einzige Ort dafür.
Freigeben dürfen **Redaktion und Vereinsverwaltung**; wer nur die Vereinsverwaltung hat, sieht dort nur die Einsendungen, nicht
die Alben.

- **Freigeben** (einzeln oder alle) geht erst, wenn die Bildprüfung fertig ist. Steht ein Foto bei **Bildprüfung läuft**, wartet ihr; steht
  es bei **Bei der Moderation** oder **Von der Bildprüfung entfernt**, ist es ein Fall für die [Moderation](../MODERATION.md).
- **Ablehnen** löscht das Foto sofort, auf Wunsch mit einem **Grund (freiwillig)**.
- Die einsendende Person bekommt in beiden Fällen Bescheid. Jede Entscheidung steht im Protokoll.

### 3.5 Über uns

**Admin → Verein → Über uns.** Die Seite „Über den Verein“ besteht aus euren Texten und aus Daten, die sie selbst zieht
(Zahlen, Spiele, Vorstand, Events, Vereinsdaten). Rechts im Formular steht „Was die Seite sonst zeigt“, damit niemand danach sucht.

- **Kopf der Startseite:** die große Überschrift ganz oben auf der Startseite – **erste Zeile**, **zweite Zeile** (leuchtet)
  und der **Satz darunter**. Leere Felder zeigen die Vorgabe („Ein Rudel. Eine Familie.“). **Startseite ansehen** öffnet sie.
- **Texte:** Kopf von „Über uns“, Spiele-Text, Aktivitäten (eine je Zeile) und der Aufruf.
- **Vereinsfoto:** Ein Foto für den ganzen Verein, steht im Kopf von „Über uns“. Nur eines, mit dem alle Abgebildeten einverstanden
  sind. Mit **Fokuspunkt setzen** (ins Bild klicken) legt ihr fest, welcher Punkt beim Zuschneiden immer sichtbar bleibt.
- **Zeitstrahl „So sind wir gewachsen“:** je Eintrag Jahr, ein Satz und auf Wunsch ein Bild (Gründung, erste LAN, erster
  Podestplatz …).
- **Werte & Ziele:** je Wert ein Satz mit Beispiel („Nach jedem Match ein GG“), dazu **Unsere Ziele** (eines je Zeile). Die alte
  Seite `/values` leitet auf diesen Abschnitt weiter.
- **Der Verein in Zahlen:** Haken je Zähler mit dem echten Stand, die Pfeile bestimmen die Reihenfolge. Gezählt, nicht getippt;
  Zähler mit null bleiben weg.
- **Gründung, Zweck, gemeinnützig:** kommen mit Dolibarr aus der Mitgliederverwaltung (Schalter **Vereinsdaten aus Dolibarr
  übernehmen** unter Verein → Vereinsdaten). Dann sind die Felder hier gesperrt – sie wären nur der Rückfall. Mit dem
  **Gründungstag** feiern Web und App jedes Jahr den Vereinsgeburtstag.

### 3.6 Sponsoren und „Sponsor werden“

**Admin → Verein → Sponsoren.** Sponsoren unterstützen den Verein mit Geld oder Sachleistungen; befreundete Vereine und Veranstalter
stehen unter **Partner** (3.7). Je Sponsor ein Blatt (**Sponsor bearbeiten**):

- **Name**, **Logo**, **Link (URL)**, **Stufe** (Hauptsponsor, Platin, Gold, Silber, Bronze), **Beschreibung**, **Reihenfolge**.
- **Ausblenden** geht über einen Schalter: **Öffentlich zeigen**. Aus heißt archiviert (auch mit dem Archiv-Knopf auf der Karte):
  überall von der Website weg, hier noch da und mit einem Klick zurückzuholen.
- **Laufzeit:** **Start**, **Ende**. Vor dem Start ist der Sponsor noch nicht zu sehen, nach dem Ende steht er bei den ehemaligen
  Unterstützern; die Vorschau „Ausspielung“ sagt „Wird ausgespielt“ oder „Nicht öffentlich“.
- **Löschen** geht nur, wenn der Sponsor nirgends verwendet wird (Event-Auswahl, Sponsor je Runde); sonst nennt die Meldung, wo er
  noch steht. Archivieren, Zurückholen und Löschen stehen im Protokoll.
- **Wo er erscheint:** **Auf der Startseite**, **In der Fußzeile**, **Events**, **TV / Anzeige**, **PDFs**, **E-Mails**, **Im Stream zeigen**. **Vorgabe der Stufe** ist nur eine Vorlage; die
  Haken entscheiden. Mit dem Haken **Events** wählst du **Bei allen Events** oder **Bei ausgewählten Events** (dann
  mindestens eines). Nur hier wird das festgelegt – das Event zeigt die Sponsoren nur an (#1371).
- **Ansprechpartner**, **Kontakt E-Mail**, **Telefon**, **Interne Notizen** (nie öffentlich).
- Sponsoren am TV: Haken **TV / Anzeige**, siehe [TV und Beamer](tv.md).
- Sponsoren im Stream: Haken **Im Stream zeigen** – das Logo erscheint im Twitch-/YouTube-Stream des Vereins. Das
  Stream-System zeigt nur Sponsoren mit diesem Haken, Sponsoren immer vor den Partnern; Partner haben keinen Haken und werden
  im Stream je Sendung geschaltet. Keine Stufe gibt den Haken vor, **Vorgabe der Stufe** lässt ihn stehen; neue Sponsoren
  starten ohne. Beim Update auf diese Version übernimmt jeder bestehende Sponsor einmalig seinen Haken **TV / Anzeige**, im
  Stream ändert sich also nichts. Danach sind TV und Stream getrennt (#2783).
- Mit Dolibarr-Anbindung kommen Name, Stufe, Laufzeit und Kontakt von dort (diese Felder sind gesperrt); Link, Platzierungen,
  Reihenfolge und Texte bleiben hier. Logo und Banner kommen ab Vereinsmodul 1.9 aus Dolibarr. Technik: [Dolibarr](../DOLIBARR.md).
  **Löschen** ist gesperrt, solange die Firma in der Kategorie steht: Der nächste Abgleich legte sie sonst neu an, ohne Logo und
  Texte. Nehmt sie in Dolibarr aus der Kategorie, dann steht sie hier als ehemalig und lässt sich löschen. Archivieren geht.
- Die Bild-Wartung (**Bilder prüfen**, **Adressen reparieren**, **Fehlende leeren**, **Externe Bilder lokal speichern**) gilt für alle
  Bilder der Website und steht unter **Admin → System → Status**.
- Auf der Kommandozentrale erinnert „Sponsoring läuft aus“ 30 Tage vorher.
- **Klicks zählen** (#1955): Ein Klick auf ein Sponsor-Logo (Startseite, Fußzeile, Sponsorenseite, Event-Seite, TV, LionsAPP) läuft über
  eine kurze Weiterleitung der Website (`/api/sponsors/<id>/besuch`), die nur einen Tageszähler je Sponsor und Stelle erhöht – keine
  IP, kein Cookie, keine Kennung. Auch nginx und der Server schreiben diese Weiterleitung nicht ins Zugriffsprotokoll. Bots und
  Browser mit „Do Not Track“ bzw. „Global Privacy Control“ zählen nicht. Ohne Link beim Sponsor gibt es keinen Klick. Die Zahlen
  stehen im Sponsoring-Bericht unter **Reichweite in Zahlen** (siehe unten).
- **QR-Codes** (#1955): Auf jeder Sponsor-Karte steht der **Link für QR-Codes**. Macht daraus den Code für Flyer, Banner vor Ort
  oder den TV – jeder Scan zählt dann unter „QR-Code“, getrennt von den Klicks auf der Website und in der App („LionsAPP“). Nehmt
  ein QR-Werkzeug, das den Link unverändert in den Code schreibt, und keinen Dienst, der einen eigenen Kurz-Link mit eigener
  Zählung dazwischenschaltet. Die Website selbst erzeugt noch kein QR-Bild, und der TV zeigt keinen Sponsor-QR.
  - Der Link führt immer auf die beim Sponsor hinterlegte Website; ändert sich die, braucht es keinen neuen Code.
  - Der Link hängt an der Kennung des Sponsors. **Archiviert** ihr den Sponsor oder legt ihn neu an, führt ein gedruckter Code
    ins Leere. Vor dem Druck also prüfen, dass der Sponsor aktiv bleibt.
  - Manche Scanner-Apps rufen den Link schon für eine Vorschau ab. Ein Scan kann dann doppelt zählen; die Zahl ist eher etwas zu hoch.
- **App:** Tipps auf ein Sponsor-Logo in der LionsAPP zählen immer unter „LionsAPP“, auch auf Event-Seiten der App. Welches Event
  es war, steht bei diesen Klicks nicht dabei.
- **Sichtbarkeit zählen** (#1955): Auf der Sponsorenseite und auf Event-Seiten zählt ein Logo einmal je Seitenaufruf, wenn es
  mindestens zur Hälfte im Bild ist – nur als Tagessumme je Sponsor und Stelle, ohne IP und Cookie; Bots und „Do Not Track“ bzw.
  „Global Privacy Control“ zählen nicht. Das Laufband (Startseite, Fußzeile) zählt bewusst nicht: Dort wechseln die Logos zu
  schnell für eine ehrliche Zahl je Sponsor.

**Sponsor werden** (Kasten **Sponsor werden** unten auf derselben Seite): Einleitung, **Zahlen – nur echte** (selbst eingetragen
oder von der Website gezählt, zum Beispiel „Besuche im Monat“), **Stufen in der Tabelle**, **Was jede Stufe bekommt** (Leistungen
je Stufe, bis zu 40, je mit einem **Bereich** wie „Website“ oder „Social Media“) und eine **Mappe als PDF** zum Hochladen.
Dieselben Leistungen stehen im **Sponsoring-Bericht** (unten); dort gliedert der Bereich sie, und eine Stufe, die alle
Leistungen der Stufe darunter hat, zeigt „beinhaltet alle Leistungen aus …“ und nur, was dazukommt. Eine Leistung gilt nur für
Stufen, die in der Tabelle angehakt sind – für einen Bericht über Platin muss Platin dort also an sein (ohne Pflege sind
Platin, Gold, Silber und Bronze an). Ist die Liste leer, setzt **Leistungen aus den Sponsoring-Paketen einsetzen** die
Leistungen der vier Pakete wie in der Paketbeschreibung ein (Stand 12/2026, `frontend/src/lib/sponsoringPackages.js`);
danach prüfen und **Speichern**. Gepflegte Leistungen überschreibt der Knopf nie. Interessierte sehen auf der Sponsoren-Seite die Tabelle, **Unterlagen anfordern** (führt ins Kontaktformular, Betreff vorbelegt; die Nachricht landet in der Kontakt-Inbox, siehe
[Verein und Mitglieder](verein.md)). Bleibt der Kasten leer, steht dort nur die kleine Karte „Sponsor werden“ zum Kontaktformular.

**Bericht & Verlängerung** (Knopf auf jeder Sponsor-Karte, #2723): ein PDF je Sponsor mit Leistungsnachweis und
Verlängerungsangebot, im Stil der Paketbeschreibung „Sponsoring“. Verschickt wird nichts – du lädst das PDF herunter und schickst
es selbst. Das Blatt hat vier Reiter in der Reihenfolge des PDFs; ein Punkt am Reiter heißt „noch nicht gespeichert“:

- **Eckdaten:** Stufe, Laufzeit und Ansprechperson des Sponsors (zu ändern unter **Sponsor bearbeiten** bzw. in Dolibarr), der
  **Zeitraum des Berichts** (Vorgabe: die Laufzeit; ohne Laufzeit-Beginn ab dem Tag, an dem der Sponsor angelegt wurde; gezählt
  wird nie vor dem Sponsor selbst, auch wenn du früher wählst), der **Betrag** – der Preis der
  Dolibarr-Leistung der Stufe (`SPO-GOLD` …) oder ein eigener – und die Vereinsdaten (Name, Anschrift, ZVR, Kontakt) aus Dolibarr
  bzw. aus **Verein → Vereinsdaten**. Mit dem Haken **Nur Auskunft** (#3122) fehlen im PDF Betrag, Paket, Preise und das ganze
  Angebot – etwa als Zwischenbericht mitten in der Laufzeit. Der Reiter **Angebot** bleibt dann leer.
- **Reichweite in Zahlen** (#1955, im PDF ganz oben im Leistungsnachweis): **Klicks** auf die Website des Sponsors über sein Logo
  (mit Aufteilung nach Stelle), wie oft das Logo **im Bild** war (Sponsorenseite, Event-Seiten) und die **Bildzeit am TV** – zusammengerechnet über alle Bildschirme, als Tabelle je Turnier bzw.
  Event (das Event eines Turniers steht dahinter). In leichten Sätzen, etwa „42 Klicks auf deine Website über dein Logo bei uns“.
  Eine Zahl erscheint nur, wenn sie größer als null ist; ist für den Zeitraum noch nichts gemessen (die Messung läuft erst seit
  #1955), steht ein klarer Satz statt einer Null. Der **Vorjahresvergleich** erscheint nur, wenn derselbe Zeitraum ein Jahr
  früher vollständig gemessen war. Im Reiter **Leistungen** steht der Block mit einem Haken für Klicks, Bildzeit, jede Zeile der
  Bildzeit und den Vorjahresvergleich – was keinen Haken hat, fehlt im PDF. Auf jeder Sponsor-Karte stehen zusätzlich Klicks
  und Bildzeit der **letzten 30 Tage**.
- **Leistungen:** was die Website im Zeitraum bis heute weiß, nach den heutigen Haken des Sponsors – Sponsorenseite und LionsAPP,
  Startseite, Fußzeile, E-Mails (nur die ersten drei Sponsoren mit Logo), **Event-Seiten mit Logo** (gezählt wird die Seite des
  Events auf der Website, mit derselben Regel wie dort – was vor Ort hing, ist eine eigene Ergänzung), **Turniere**, deren PDFs das Logo tragen (nur, wenn der Sponsor unter den ersten sechs im Fuß
  steht), **„präsentiert von“** je Runde und Sponsor-Moment bzw. Laufband am TV. Events und Turniere zählen wie die Vereinszahlen:
  nur öffentliche und erst, wenn sie begonnen haben (eine Seite nur für Mitglieder sieht kein Kunde des Sponsors). Ohne Logo steht
  ein Sponsor nur auf der Sponsorenseite und in den PDFs (mit Namen) – Startseite, Fußzeile, Event-Seiten und TV zeigen nur Logos, also
  stehen sie dann nicht im Bericht. Gezählte Aufrufe, gedruckte PDFs oder wie lange
  die TV-Ansicht lief, hält niemand fest – das steht deshalb nicht im Bericht (Reichweite folgt mit #1955). Haken weg = fehlt im PDF.
  **Eigene Ergänzungen** (Datum, auf Wunsch ein Event, Text – etwa „Rollup bei der Frühjahrsmesse“) bleiben beim Sponsor und
  stehen in jedem Bericht, in dessen Zeitraum ihr Datum fällt.
- **Zahlen:** dieselben gezählten Zahlen wie bei „Sponsor werden“ (null fällt weg) und eigene Zahlen nur für diesen Bericht,
  vorbelegt mit denen von „Sponsor werden“.
- **Reichweite des Vereins** (#3122, im Reiter **Zahlen**, im PDF zwischen Leistungsnachweis und Vereinszahlen): was der ganze
  Verein im Zeitraum erreicht hat, aus der [Statistik](admin.md) – wie oft die Website in den **Google-Suchergebnissen** stand
  und wie viele Besuche von dort kamen (Search Console; beginnt die Messung im Zeitraum, steht „erfasst seit …“ dabei), die
  **Turniere** des Vereins mit ihren Anmeldungen (öffentlich, ohne Liga-Staffeln, schon begonnen) und auf wie vielen Geräten die
  **LionsAPP** mit Benachrichtigungen angemeldet ist (Stand des Berichts). Nur Summen, nur Auskunft. Eine Quelle ohne Zahl fehlt,
  statt als 0 dazustehen. Website-Besuche, Follower und Installationen aus den App-Stores kommen dazu, sobald die Statistik
  sie sammelt. Jede Zeile hat einen Haken.
- **Angebot:** **Nächste Laufzeit** (Vorgabe: der Tag nach dem Ende bis ein Jahr später; leer = „nach Vereinbarung“), **Stufe** mit
  Preis aus Dolibarr oder eigenem Preis, die Leistungen der Stufe aus „Sponsor werden“ als Vorschau, auf Wunsch die nächsthöhere
  Stufe als **Upgrade-Vorschlag** und ein **persönlicher Text** vor dem Angebot (Leerzeile = neuer Absatz).

**Entwurf speichern** hält alles je Sponsor fest; **PDF herunterladen** und **PDF ansehen** speichern den Entwurf mit, damit derselbe
Bericht später wieder entsteht. Dateiname `Sponsoring-<Sponsor>-<Jahr>.pdf`, das Jahr ist das der nächsten Laufzeit. Das PDF
trägt die Ansprechperson und (ohne „Nur Auskunft“) den Betrag – es ist für den Sponsor, nicht für die Öffentlichkeit. Den Bericht macht, wer den Bereich
**Inhalte** oder **Finanzen** hat (je mit Zwei-Faktor). Mit Finanzen allein siehst du die Sponsoren nur lesend: Anlegen, Bearbeiten,
„Sponsor werden“ und die Dolibarr-Anbindung bleiben bei Inhalte. Das Protokoll nennt nur, wer wann gespeichert oder ein PDF erstellt hat. Wird ein
Sponsor gelöscht, gehen Entwurf und Ergänzungen mit. Preise und Vereinsdaten aus Dolibarr: [Dolibarr](../DOLIBARR.md).

### 3.7 Partner

**Admin → Verein → Partner.** Partner arbeiten mit dem Verein zusammen und zahlen nichts dafür; wer mit Geld oder Sachleistungen
unterstützt, steht unter **Sponsoren** (3.6). Jeder Partner hat eine eigene Seite unter `/partners/<Name>` (die alte Adresse leitet weiter).

- **Name**, Art (Verein, Messe, Community), **Kurzbeschreibung** (Partnerliste und Kopf der Seite), **Über den Partner**
  (längerer Text), Logo/Bild.
- **Kanäle:** **Discord-Einladung** und **Discord-Server-ID** (für „x gerade online“ muss der Partner im Discord das Widget
  einschalten: Servereinstellungen → Widget), **Twitch-Kanal** (Live-Anzeige läuft über die Twitch-App unter Verbindungen → Twitch),
  und eine Liste **Socials**: mit „+ Social“ eine Zeile, Plattform aus der Liste, Adresse; bei „Eigener Link“ eine Beschriftung.
- **Tools & Projekte:** Seiten des Partners; **Auf der Partnerseite einbetten** zeigt sie direkt, wenn die Seite des Partners
  das zulässt – sonst bleibt der Link.
- Partner können Referenzen und News mit ihrem Namen verknüpfen; sie erscheinen auf der Partnerseite unter „Gemeinsam“.
- **Ligen und Serien mit uns:** Ist ein Partner an einer Spur oder Saison eingetragen (3.9, „Partner an Spur und Saison“),
  zeigt seine Seite die Spur mit ihren Saisons – neueste zuerst, mit Spiel, unserem Stand bzw. Endplatz und „Läuft
  gerade“; jede Saison führt zu ihrer Serienseite. Interne Spuren und Saisons erscheinen dort nie.
- **Nur aktive Partner** erscheinen auf Serienseiten, in der Übersicht und in der Auswahl. Wird ein Partner archiviert (Archiv-Knopf
  auf der Karte oder **Öffentlich zeigen** aus), verschwindet er überall, ohne dass ihr Spuren oder Saisons anfassen müsst. Seine
  Verknüpfungen bleiben, auch wenn ihr eine Referenz, ein Event oder ein Turnier speichert; nach dem Zurückholen ist alles wieder da.
  In der Auswahl steht dann „archivierter Partner bleibt verknüpft“, dort löst **Verknüpfung lösen** den Link.
- **Löschen** geht nur, wenn der Partner nirgends verwendet wird (Referenzen, Events, Turniere, Serien, Saisons); sonst nennt die
  Meldung, wo er noch steht. Archivieren, Zurückholen und Löschen stehen im Protokoll.
- Mit Dolibarr kommen Name, Art und „Öffentlich zeigen“ von dort (gesperrt, mit Hinweis): Inaktiv wird der Partner, wenn die Firma in
  Dolibarr geschlossen oder aus der Kategorie genommen wird. Löschen ist gesperrt, solange sie in der Kategorie steht. Ist sie aus der Kategorie genommen, steht der Partner als inaktiv hier und lässt sich zurückholen; der Abgleich fasst das nicht mehr an.

<img src="../assets/serien/serien-partner-partnerseite.png" alt="Partnerseite: Bereich Ligen und Serien mit uns mit einer Spur, zwei Saisons, Stand, Endplatz und Läuft gerade" width="420">

### 3.8 Referenzen

**Admin → Verein → Referenzen.** Eine Referenz ist eine **Turnierteilnahme des Vereins**: **Titel** (nur der Turniername),
**Plattform**, **Format**, **Liga**, **Saison** als eigene Felder, Spiele (Mehrfachauswahl), Turnier-Webseite, Turnierbaum/Tabelle.
**Beschreibung** und **Highlights** sind öffentlich (auch in der Vorschau bei Suchmaschinen); was nur euch etwas angeht, gehört in
**Interne Notizen**. Dazu **Einträge**: ein **Team** mit gemeinsamer Platzierung oder mehrere **Einzelstarter** mit je eigener
Platzierung, beides in derselben Teilnahme möglich. Spieler wählt ihr aus den Vereinsprofilen; externe Spieler tragt ihr als Namen ein.

**Schnell-Eintrag für ein Tagesturnier:** Oben im Formular steht nur, was ein Tagesturnier braucht – **Turniername**,
**Spiel**, **Datum** (ein Tag, das Ende folgt von selbst), **wer** angetreten ist (ein Team oder ein Spieler aus den
Vereinsprofilen), **Platz von N** und optional ein **Link**. Eine neue Referenz beginnt schon mit einem Team-Eintrag.
**Wie letztes Mal** übernimmt Spiel, Veranstalter und Teamname der zuletzt angelegten Referenz – die Spieler wählt ihr
jedes Mal neu. Alles andere – Veranstalter
und Partner, Liga und Saison, Format, Plattformen, Ende bei mehreren Tagen, Ort, Modus, weitere Links, Bezeichnung und zweite
Feldgröße der Einträge, Status, Sichtbarkeit, Reihenfolge, Texte – klappt unter **Weitere Angaben** auf. Beim Bearbeiten
ist der Bereich offen, wenn dort etwas steht. Vorgaben: Der Status folgt dem Datum (vorbei = abgeschlossen, später =
geplant, heute abgeschlossen, sobald ein Eintrag einen Platz hat; maßgeblich ist der Tag beim Speichern), bis ihr ihn selbst wählt; sichtbar für alle, öffentlich gezeigt, Reihenfolge 0 = automatisch
nach Datum. Die Seite der Referenz zeigt nur, was ausgefüllt ist.

**Die Liste** hat eine Suche (Turnier, Veranstalter, Team, Namen), Filter nach **Spiel**, **Jahr** und **Status** und Seiten mit je 25
Einträgen. **Archivieren** (Knopf in der Zeile oder **Öffentlich zeigen** aus) nimmt die Referenz von der Website, aus den
Profilen und aus den Erfolgen; zurückholen geht jederzeit. Der **Status** sagt nur noch, wie weit die Teilnahme ist (Laufend,
Geplant, Abgeschlossen). **Löschen** geht nur, wenn sie zu keiner Saison gehört, nicht Hauptkarte der Vitrine ist und keine
Mitglieder eingetragen sind. Archivieren, Zurückholen und Löschen stehen im Protokoll.

<table>
<tr>
<td><img src="../assets/referenzen/referenzen-schnell-eintrag.png" alt="Neue Referenz am Handy: oben Wie letztes Mal, Turniername, Spiel, Datum und Link" width="220"></td>
<td><img src="../assets/referenzen/referenzen-schnell-eintrag-platz.png" alt="Neue Referenz am Handy: Eintrag mit Spieler aus den Vereinsprofilen, Platz 3 von 12" width="220"></td>
</tr>
</table>

**Einzelne Turniere und Cups hier – Ligen und Saisons unter Serien** (3.9): Deren Referenz entsteht beim **Abschluss der
Saison** automatisch, mit Endplatz, Feldgröße und Spielern; das steht auch oben auf der Seite. Eine Referenz, die zu einer
Saison gehört, trägt in der Liste das Abzeichen **aus Saison …** mit Link zur Saison. Für ältere Referenzen gibt es im
Formular unter **Weitere Angaben** die Auswahl **Gehört zur Saison**: verknüpft, führt die Karte auf der Website zur Seite der Saison, und beim
Abschluss der Saison wird diese Referenz aktualisiert statt doppelt angelegt. Sichtbar ist sie dann höchstens so offen
wie Saison und Spur (eine Saison „Nur Mitglieder“ macht auch die Referenz „Nur Mitglieder“). Ist es die Referenz des
Saisonabschlusses, sagt das Formular, dass ihr Endplatz in der Saison gepflegt wird. Hat jemand die Referenz geändert,
während ihr das Formular offen hattet – etwa beim Abschluss der Saison –, speichert es nicht still darüber, sondern bittet,
neu zu laden.

<table>
<tr>
<td><img src="../assets/referenzen/referenzen-aus-saison-liste.png" alt="Referenzen am Handy: Hinweis auf Serien oben, Abzeichen aus Saison an der Referenz einer Liga" width="220"></td>
<td><img src="../assets/referenzen/referenzen-gehoert-zur-saison.png" alt="Referenz bearbeiten am Handy: Auswahl Gehört zur Saison und Hinweis, dass der Endplatz in der Saison gepflegt wird" width="220"></td>
</tr>
</table>

**Prüfung beim Speichern:** Das Formular prüft Datum und Platzierung und zeigt einen orangen Hinweis direkt am Feld –
wenn das Ende vor dem Start liegt, mehr als ein Jahr nach dem Start (Tippfehler beim Jahr?), eine abgeschlossene
Teilnahme erst in der Zukunft endet oder der Platz größer ist als die Zahl der Teilnehmer bzw. Teams. Das sind nur
Hinweise: gespeichert wird trotzdem, die Meldung danach nennt die Zahl der Hinweise. Unter **Auffälligkeiten** stehen
alle Referenzen mit Hinweis, auch alte, jede mit Stift zum Bearbeiten. Dort stellt ihr auch ein, ab wie vielen Tagen
zwischen Start und Ende ein Hinweis kommt (Vorgabe 365) und ob ein Ende in der Zukunft auffallen soll.

<table>
<tr>
<td><img src="../assets/referenzen/referenzen-pruefung-formular.png" alt="Referenz bearbeiten: orange Hinweise unter dem Platz und unter dem Enddatum" width="420"></td>
<td><img src="../assets/referenzen/referenzen-auffaelligkeiten.png" alt="Bereich Auffälligkeiten mit zwei Referenzen, ihren Hinweisen und den Einstellungen der Prüfung" width="420"></td>
</tr>
</table>

Mit **Vorschläge speichern** pflegt ihr die Auswahllisten für Formate und Platzierungen. Einen Partner als Veranstalter oder per Haken
zu nennen, zeigt die Referenz auch auf seiner Seite.

**Die Übersicht /references** („Erfolge & Referenzen“) zeigt von oben nach unten:

- **Ehrentafel:** Siege, Zweite und Dritte (je Eintrag gezählt), darunter Teilnahmen, Spiele, laufende Saisons, Aufstiege
  und „seit“ dem ersten Jahr. Die Sprungmarken daneben führen zu den Abschnitten.
- **Läuft gerade:** die laufenden Saisons der Serien (3.9).
- **Vitrine:** der größte Erfolg als **Hauptkarte**, daneben die übrigen Podestplätze, die neuesten zuerst. Gold, Silber
  und Bronze stehen nur als Ring und Schrift.
- **Serien & Ligen:** je Spur der Liga-Weg (3.9).
- **Chronik:** alle Teilnahmen als Liste je Jahr, mit Platz, Veranstalter, Spiel, Format, unseren Startern (jeder Name nur
  einmal) und Datum. Darüber filtern **Spiel-Chips** und **Nur Podest**; rechts steht „x von y Teilnahmen“. Kommt man über
  „Alle Referenzen“ aus einem Mitgliederprofil, steht vorne der Chip „Nur …“ – ein Klick hebt ihn auf.
- **Mitmachen:** „Mitglied werden“ und – wenn unter Einstellungen eine Discord-Einladung steht – „Discord beitreten“.

Die Chronik ordnet jede Teilnahme nach dem Jahr ihres **Startdatums** ein (Wiener Zeit; ohne Start zählt das Enddatum).
Teilnahmen ganz ohne Datum stehen am Ende unter **Ohne Datum** – tragt also ein Datum ein.

**Kurzer Titel:** Ist das Feld **Liga** gefüllt, steht in der Chronik und im Mitgliederprofil statt des langen
Veranstalter-Titels kurz „Veranstalter · Liga · Saison“ (bei einer Saison aus 3.9 deren Stufe und Saison). Der lange Titel
steht im Tooltip und auf der Detailseite. Ohne Liga bleibt der Titel, wie er ist.

**Im Mitgliederprofil** (`/members/…`) stehen die **Vereinsplatzierungen** als Ausschnitt dieser Übersicht – nur mit
Werten über null:

- **Kopf:** die eigenen Medaillen, die es gibt. Ohne Podest steht dort **Bestes Ergebnis** mit Platz, Liga, Monat und
  „von N Teams“. Daneben Teilnahmen, Spiele und „seit“.
- **Liga-Weg:** nur, wenn die Person in mindestens zwei Saisons derselben Spur stand (3.9) – wie in der App; eine einzelne
  Saison steht schon in der Chronik. Je Spur die Saisons der Person mit ihrem Platz und dem Vermerk der Saison (Aufstieg,
  läuft …), dazu **Zur Serie**. Am Handy lässt sich die Reihe wischen.
- **Chronik je Jahr:** eine Zeile je Teilnahme mit dem eigenen Platz, kurzem Titel, Spiel, Team mit „von N Teams“ und
  Datum. Ein Klick klappt die Details auf: langer Titel, Format und Plattform, die Aufstellung (die Person selbst
  hervorgehoben), **Saison ansehen** (nur mit Saison), **Details** (die Seite der Referenz mit Bericht, Partnern und Ort)
  und **Beim Veranstalter** (Turnierseite, sonst Ergebnis oder Bracket). Offen steht immer nur eine Zeile. Ist die
  Referenz mit einer Saison verknüpft, steht bei der Aufstellung, wie oft die Person dabei war – etwa
  **Aufstellung · 5 von 7 Spielen** (alte Team-Liga-Saison, aus Aufstellung und Kader) bzw. **Einsätze · 3 von 5 Rennen**
  (Rennliga).

**Alle Referenzen** öffnet die Chronik oben mit „Nur …“.

<table>
<tr>
<td><img src="../assets/referenzen/referenzen-mitgliederprofil-breit.png" alt="Mitgliederprofil am PC: Bestes Ergebnis, Teilnahmen, Liga-Weg und die Chronik je Jahr mit einer aufgeklappten Zeile" width="560"></td>
<td><img src="../assets/referenzen/referenzen-mitgliederprofil-handy.png" alt="Mitgliederprofil am Handy: Medaillen, Liga-Weg und kompakte Chronik" width="220"></td>
</tr>
</table>

**Welche Teilnahme die Hauptkarte bekommt,** stellt ihr oben auf der Seite unter **Vitrine: Hauptkarte** ein:
**Automatisch** (Vorgabe) nimmt den höchsten Platz in der höchsten Stufe, bei Gleichstand den neuesten. Die Stufe kommt aus
der Saison, zu der die Referenz gehört, sonst aus dem Feld **Liga**; es zählt die Zahl nach Liga, Division, Div, Stufe,
Tier oder League („Liga 1“ vor „Liga 2“, ohne solche Zahl ganz unten). Oder ihr wählt eine der Podest-Referenzen fest – dann steht auf der Karte „Ausgewählt vom Verein“.
Gehört die Hauptkarte zu einer Saison, führt sie zur Seite der Saison, sonst zur Referenz. Dasselbe gilt für jede Karte einer
Referenz aus einer Saison – in Vitrine, Chronik, „Über uns“ und /verein; im Mitgliederprofil führt **Saison ansehen** in
der aufgeklappten Zeile dorthin. Ihre Detailseite zeigt **aus Saison …** mit Link.

<table>
<tr>
<td><img src="../assets/referenzen/referenzen-uebersicht-breit.png" alt="Referenzen-Übersicht am PC: Ehrentafel, Läuft gerade, Vitrine mit Hauptkarte, Serien und Ligen, Chronik" width="560"></td>
<td><img src="../assets/referenzen/referenzen-uebersicht-handy.png" alt="Dieselbe Übersicht am Handy" width="220"></td>
</tr>
</table>

<img src="../assets/referenzen/referenzen-hauptkarte-verwaltung.png" alt="Admin Referenzen: Auswahl Vitrine Hauptkarte mit Automatisch und den Podest-Referenzen" width="560">

### 3.9 Serien

**Admin → Verein → Serien** (`/admin/reference-series`). Für externe Wettbewerbe, die über eine ganze Saison laufen:
monatliche **Turnierserien** und **Rennligen** mit Fahrer- und Teamwertung. Der Aufbau hat zwei Stufen:

- Eine **Spur** ist die Klammer, etwa „Lion Racing F1“: Titel, Art, Bezeichnung (F1, 4vs4 …), Veranstalter, Spiel und
  Sichtbarkeit, bei Rennligen dazu die **Vorlage für Ergebnis-Bilder** (siehe „Bild auslesen“ unten). **Neue Spur**
  öffnet das Blatt.
- Darunter je **Saison und Stufe** eine Serie: an der Spur **Saison**. Saison und Stufe (etwa „2026“ und „Division 1“)
  ergeben die Adresse. Dazu Status, Standard-Wochentag und -Uhrzeit (Wiener Zeit), die eigenen Teams, Links und wie
  Einträge eines Captains erscheinen – Standard: als Entwurf, den der Vorstand freigibt.
- **Eigene Teams:** Fährt der Verein mit mehreren Teams (etwa Hauptteam, Academy und ein drittes Team), stehen alle in
  der Liste – je Team der Name wie beim Veranstalter und weitere **Schreibweisen**, mit Komma getrennt. Groß/klein,
  Leer- und Bindestriche erkennt die Seite selbst: „TLS-DarkFriday“ und „TLS DarkFriday“ sind dasselbe Team. **+ Team**
  fügt eines an, das **×** nimmt es weg. Garage, Teamwertung, „Unser Platz“ und Liga-Weg zählen alle Teams der Liste;
  eine ältere Saison hat ihr bisheriges „Eigenes Team“ als erstes Team.
- **Aus Bildern gelernt** (Rennligen): Team-Schreibweisen, die die Bild-Erkennung aus euren Korrekturen gelernt hat
  („Rotr Racng“ → Rotor Racing, siehe „Bild auslesen“). Das **×** entfernt eine, gespeichert wird mit dem Formular.

<img src="../assets/serien/serien-eigene-teams.png" alt="Saison bearbeiten: Liste Eigene Teams mit drei Teams und ihren Schreibweisen" width="420">

**Team-Liga – ausgebaut (#2025):** Die Art **Team-Liga** (etwa CoD bei der DeSBL) gibt es nicht mehr. Eine Teilnahme
an einer Team-Liga tragt ihr als **Referenz** ein ([3.8](#38-referenzen)) – mit Platz bzw. Ergebnis, Team und
Aufstellung. Neu anlegen geht nicht mehr: weder als Spur noch als neue Saison einer alten Team-Liga noch über
**Bündeln**; im Feld **Art** steht sie nur noch bei Spuren, die schon eine sind.

- **Alte Saisons sind Referenzen:** Das Update hat jede Team-Liga-Saison in genau eine Referenz umgewandelt. Eine schon
  vorhandene Referenz der Saison bleibt, wie sie ist. Eine abgeschlossene Saison mit Tabelle bekommt den Platz wie beim
  **Saison abschließen**. Eine laufende Saison wurde eine laufende Referenz ohne Platz – das Ergebnis tragt ihr dort
  nach. Was vorher archiviert oder verborgen war, bleibt es; eine Referenz ist nie offener als ihre Saison.
- **Alte Spuren** sind archiviert, ihre Saisons eingefroren: die Verwaltung zeigt dort nur einen Hinweis und den Weg zur
  Referenz, gerechnet wird nichts mehr. Einsätze im Mitgliederprofil („Aufstellung · 5 von 7 Spielen“) bleiben.
- **Alte Adressen** der Saison- und Rundenseite (`/references/series/…`) führen zur Referenz – auf der Website und in
  der App („Jetzt als Referenz“, **Referenz ansehen**). Wer die Referenz nicht sehen darf, bekommt „nicht gefunden“.
- **Gesichert** ist alles vorher (`team_league_backups`), gelöscht wurde nichts. Den Rückweg beschreibt
  [Serien und Ergebnisse](../entwicklung/serien-ergebnisse.md#team-liga-rückweg).

**Partner an Spur und Saison:** Im Blatt der Spur steht unter **Partner** je aktivem Partner ein Haken; ein gewählter
Partner bekommt eine Rolle – **Veranstalter** oder **Mitwirkender** (Vorgabe). Wird ein Partner Veranstalter und ist das
Feld **Veranstalter** noch leer, steht sein Name dort als Vorschlag. Jede Saison erbt die Partner ihrer Spur („Von der
Spur: …“) und kann eigene ergänzen, etwa einen Sponsor nur dieser Season.

- **Serienseite:** oben „Veranstaltet von“ mit dem Logo des Partners im Original und seinem Namen, beides führt zur
  Partnerseite; mitwirkende Partner stehen in einer Zeile darunter.
- **Übersicht Erfolge & Referenzen:** „Läuft gerade“, Serien & Ligen und die Chronik tragen ein kleines Partner-Abzeichen,
  wenn ein Partner veranstaltet. In der Chronik gilt das auch für eine Referenz, deren Veranstalter genau wie ein
  verknüpfter Partner heißt.
- **Partnerseite:** „Ligen und Serien mit uns“ (3.7).

<table>
<tr>
<td><img src="../assets/serien/serien-partner-spur.png" alt="Spur bearbeiten: Partner mit Haken und Rolle Veranstalter oder Mitwirkender" width="420"></td>
<td><img src="../assets/serien/serien-partner-kopf.png" alt="Serienseite: Veranstaltet von mit Partner-Logo, darunter die Mitwirkenden" width="420"></td>
</tr>
</table>

<img src="../assets/serien/serien-partner-chronik.png" alt="Chronik: Zeile mit kleinem Partner-Abzeichen des Veranstalters" width="560">

**Logo der Spur und der Saison:** Im Blatt der Spur steht das Feld **Logo**: **Hochladen** (am besten SVG, sonst PNG
mit durchsichtigem Hintergrund – leere Ränder schneidet der Upload ab), **Medien wählen** aus der Mediathek
oder **Entfernen**. Darunter zeigt die Vorschau das Logo auf **hellem und dunklem Grund**. Eine Adresse von außen lässt
sich nicht eintragen. Jede Saison erbt das Logo ihrer Spur; im Blatt der Saison lässt sich ein **eigenes Logo** setzen,
etwa ein Saison-Logo „Season 2“ – das geht dann vor. Das Logo steht wie hochgeladen, nie eingefärbt:

- im Kopf der **Serienseite** und der **Rundenseite**,
- auf der Übersicht bei **Läuft gerade** (statt des Spiel-Logos), bei **Serien & Ligen** und in der **Chronik**,
- im **Mitgliederprofil** (Vereinsplatzierungen) und auf der **Partnerseite** („Ligen und Serien mit uns“),
- als Bild beim **Teilen** von Serie und Runde,
- in der Liste der Spuren unter Admin → Verein → Serien.

Ohne Logo bleibt alles wie bisher: Spiel-Logo bzw. Partner-Abzeichen. Die Mediathek zählt das Logo als verwendet,
solange eine Spur oder Saison es trägt – auch eine archivierte.

<table>
<tr>
<td><img src="../assets/serien/serien-logo-saison.png" alt="Saison bearbeiten: Feld Logo mit Vorschau auf hellem und dunklem Grund" width="420"></td>
<td><img src="../assets/serien/serien-logo-serienseite.png" alt="Serienseite am Handy mit dem Saison-Logo im Kopf" width="200"></td>
</tr>
</table>

<img src="../assets/serien/serien-logo-uebersicht.png" alt="Serien und Ligen: Karte der Spur mit ihrem Logo, daneben eine Spur ohne Logo" width="560">

<table>
<tr>
<td><img src="../assets/serien/serien-liste.png" alt="Serien: eine Spur mit ihrer Saison, Status, Freigabe und Regel-Version" width="420"></td>
<td><img src="../assets/serien/serien-saison-anlegen.png" alt="Blatt Neue Saison mit Vorlage, Saison, Stufe und den Regeln" width="420"></td>
</tr>
</table>

**Regeln:** Die **Punkteschema-Vorlage** füllt alle Regeln vor. Sie werden kopiert – eine spätere Änderung der Vorlage
ändert die Saison nicht. Einstellbar ist alles: Punkte je Platz oder **laut Veranstalter**, Boni für schnellste Runde und
Pole (bis Platz X), Punkte bei Ausfall, Nichtstart und Disqualifikation, **alle Runden**, **beste N** oder **N
Streichergebnisse** (es zählen die besten „Runden im Kalender minus N“), Aktivitätspunkte ab Runde X, die Finalgrenze,
der Vorrang bei Gleichstand (der Reihe nach, sonst teilen sich beide den Platz) und die Teamwertung (wie viele Fahrer je
Rennen zählen, ob Gäste zählen). In einer Saison mit Läufen ist jede Runde eine Einheit: Streichergebnisse, „beste N“, Aktivitätspunkte und „gefahrene
Runden“ zählen Runden, gestrichen wird immer eine ganze Runde (die Summe ihrer Läufe), nie ein einzelner Lauf. Eine
Turnierserie kann dazu **Turniertage** mit mehreren Runden je Termin führen, eigene **Sonderboni** und den Vorrang
**„Mehr Plätze unter den besten N“** – siehe „Turniertage“ unten.

Ändert ihr eine Regel mitten in der Saison, steigt die **Version**, der **Hinweis zur Regeländerung** steht bei der Saison
und im Protokoll, und alle Tabellen der Saison werden neu gerechnet.

<img src="../assets/serien/serien-saison-seite.png" alt="Seite einer Saison mit Regeln, Version und Hinweis zur letzten Änderung" width="560">

**Auf- und Abstieg:** An jeder Saison gibt es das Feld **Ergebnis der Saison** (Aufstieg, Abstieg, Klassenerhalt,
Meister oder leer). Steht dort etwas, gilt es – auch wenn die Stufen keine Zahl im Namen tragen. Ist es leer, wird
Auf- und Abstieg aus den Stufen abgeleitet. Die **Reihenfolge der Stufen** (höchste zuerst) steht an der Spur: Vorgabe
ist die Zahl im Namen („Liga 1“ vor „Liga 2“); mit den Pfeilen legt ihr eine eigene Reihenfolge fest, etwa für
„Gold“ und „Silber“, **Vorgabe aus den Namen** nimmt sie zurück. Der Vermerk steht klein im Liga-Weg – unter
**Serien & Ligen** auf der Übersicht (Aufstieg grün, Meister gold, Abstieg und
Klassenerhalt grau); die Ehrentafel zählt die Aufstiege mit, die Vitrine wählt mit der Reihenfolge der Spur.

<table>
<tr>
<td><img src="../assets/serien/serien-stufen-reihenfolge.png" alt="Spur bearbeiten: Reihenfolge der Stufen mit Pfeilen und dem Knopf Vorgabe aus den Namen" width="420"></td>
<td><img src="../assets/serien/serien-ergebnis-der-saison.png" alt="Saison bearbeiten am Handy: Feld Ergebnis der Saison mit Aufstieg" width="200"></td>
</tr>
</table>

<img src="../assets/serien/serien-liga-weg-vermerk.png" alt="Serien und Ligen: Liga-Weg Bronze, Silber, Gold mit dem Vermerk Aufstieg ohne Zahl im Stufennamen" width="560">

**Archivieren statt Löschen:** Spur und Saison lassen sich nur archivieren; **Archivierte zeigen** blendet sie ein,
**Zurückholen** macht es rückgängig. Ein Klick auf die Saison öffnet ihre Seite mit Regeln, Version und Kalender.
Teilnehmer, Ergebnisse und Captains stehen weiter unten. Die bestehenden
Referenzen bleiben, wie sie sind.

**Saison abschließen.** Auf der Seite der Saison (nur Vorstand, auch nachträglich für eine schon beendete
Saison) öffnet **Saison abschließen** den Vorschlag mit dem Endstand aus der letzten gewerteten Runde:

- **Team:** je eigenem Team der Platz aus der Teamwertung, „von N Teams“. Dazu die Fahrer des Teams.
- **Einzelwertungen:** je Vereinsmitglied der Platz in der Fahrer- bzw. Gesamtwertung, etwa „Platz 3 von 12 ·
  Fahrerwertung“. Steht die Person im veröffentlichten Finale, gilt der Platz im Finale.
- Gäste und ausgeblendete Namen stehen nicht darin. Fehlen noch Ergebnisse, sagt ein Hinweis, wie viele Termine offen sind.
- Ohne Endstand bleibt der Knopf gesperrt, der Hinweis sagt, was fehlt.

**Referenz anlegen** legt die Referenz an, die Saison gilt dann als abgeschlossen. Gehört schon eine Referenz zur Saison
(„Gehört zur Saison“, 3.8), ist sie vorgewählt und wird **aktualisiert** statt doppelt angelegt; hat die Saison ihre
Referenz schon, gibt es nur diese. Erneut abschließen – etwa nach einer Korrektur der Tabelle – aktualisiert dieselbe
Referenz: Platz und Feldgröße kommen aus der Saison, soweit sie sie hat; Titel, Texte, eigene Bezeichnungen, von Hand
eingetragene Namen und Zahlen bleiben. Die Spieler aus der Saison folgen ihr – wer inzwischen ausgeblendet, Gast oder nicht
mehr dabei ist, verschwindet aus der Referenz; von Hand dazugenommene Spieler und Einträge bleiben. Die Referenz wird nie
offener als Saison und Spur. Stellst du Saison oder Spur später strenger (etwa „Öffentlich“ → „Nur Mitglieder“), folgen
ihre Referenzen sofort; das Adminprotokoll nennt, wie viele angepasst wurden. Lockern öffnet keine Referenz – das machst du
bei Bedarf in der Referenz selbst. So zählt die Vitrine jede Saison genau einmal. Danach steht im Kopf der Saison **Referenz: Platz 6 von 8 ·
ansehen**. Jahreswertungs-Punkte gibt es dafür keine, nur Abzeichen ([Erfolge](erfolge.md) 3.6). Eine abgebrochene Saison
(Status **Abgebrochen**, siehe „Sonderregeln“ unten) bekommt keine Platzierung und bleibt beim Abschließen abgebrochen.

<table>
<tr>
<td><img src="../assets/serien/serien-saison-abschliessen.png" alt="Blatt Saison abschließen am Handy: Hinweis auf einen offenen Termin, Endstand Platz 6 von 8 Teams, Auswahl der Referenz" width="220"></td>
<td><img src="../assets/serien/serien-saison-kopf-referenz.png" alt="Kopf der Saison am Handy mit Referenz Platz 6 von 8 und dem Knopf Saison abschließen" width="220"></td>
</tr>
</table>

**Referenzen bündeln.** Alte Referenzen einer Liga (etwa eine Referenz je Saison) fasst **Referenzen bündeln** oben auf
der Seite *Serien* zu einer Spur mit Saisons zusammen (nur Vorstand, Captains sehen den Knopf nicht). Der Assistent
schlägt Gruppen aus Referenzen vor, die noch zu keiner Saison gehören: gleicher Veranstalter bzw. Partner, gleiches
Spiel, gleicher Modus (2vs2, 4vs4 … aus Format oder Titel) und gleiche Bezeichnung. Die Saison kommt aus dem Feld
**Saison**, sonst aus dem Titel („Season 3“, „Saison 3“, „Split 2“), sonst aus dem Jahr des Datums; die Stufe aus dem
Feld **Liga**. Eine Gruppe erscheint ab zwei Referenzen oder wenn es die Spur schon gibt.

- **Vorschau je Gruppe:** Spur (vorhanden oder neu – bei einer neuen änderst du Titel und Art), je Referenz ihre Saison
  (vorhanden oder neu) und der **Liga-Weg** mit dem Platz der Referenzen. Ein Haken nimmt eine Referenz aus der Gruppe.
- **Hinweise aus den Altdaten:** fehlendes Datum, doppelte Referenzen in einer Saison, widersprüchliche Platzierung,
  eine Referenz strenger als ihre Saison, eine Saison mit schon vorhandener Referenz, und welche Referenz durch eine
  strengere Spur bzw. Saison strenger wird.
- **Bündeln** legt Spur und Saisons an bzw. wählt die vorhandenen und ordnet die Referenzen zu („Gehört zur Saison“).
  Neue Saisons bleiben leer – keine Termine, keine Ergebnisse, nur Status, eigenes Team und Sichtbarkeit aus der
  Referenz; Ergebnisse trägst du wie gewohnt ein. Geöffnet wird nichts: eine neue Saison ist so streng wie ihre
  strengste Referenz, eine strengere vorhandene Spur oder Saison macht die Referenz strenger. Das Adminprotokoll nennt,
  wie viele Referenzen gebündelt wurden. Eine Referenz lässt sich nur einmal bündeln.
- **Rückgängig** (unter *Zuletzt gebündelt*) löst die Zuordnung wieder. Neu angelegte Saisons und die Spur verschwinden
  nur, wenn sie seitdem unverändert und leer sind; sonst bleiben sie stehen. Eine beim Bündeln strenger gestellte
  Sichtbarkeit bleibt streng – wie beim Lockern einer Saison öffnet sich nichts von selbst. Der Hinweis nennt je Referenz
  die alte Sichtbarkeit („Sichtbarkeit war vorher ‚öffentlich‘“) mit **Referenz bearbeiten**, um sie bei Bedarf dort
  wieder zu öffnen. Auch das steht im Protokoll.
- Die Referenzen bleiben unter ihrer Adresse (`/references/…`) abrufbar, Titel und Vorschau für Suchmaschinen ändern sich
  nicht. Auf der Übersicht erscheinen sie zusätzlich im Liga-Weg der Spur; ohne eingetragene Ergebnisse zeigt der Liga-Weg
  den Platz der Referenz.

<table>
<tr>
<td><img src="../assets/serien/serien-referenzen-buendeln.png" alt="Blatt Referenzen bündeln am PC: neue Spur Probe Liga mit zwei Referenzen, Saisons, Liga-Weg mit Aufstieg und Hinweisen" width="560"></td>
<td><img src="../assets/serien/serien-referenzen-buendeln-handy.png" alt="Blatt Referenzen bündeln am Handy mit Vorschau einer Gruppe" width="220"></td>
</tr>
</table>

**Kalender der Saison.** Auf der Seite der Saison stehen alle Termine in ihrer Reihenfolge, jeder mit Status:
**Geplant**, **Heute**, **Ergebnis fehlt** (Tag vorbei, nichts eingetragen), **Verschoben**, **Abgesagt** und
**Gewertet**. Gezählt wird immer nach dem Wiener Kalendertag.

- **Liste einfügen:** je Zeile ein Termin, etwa `R1 · 05.11. · Strecke` – Kürzel, Datum (TT.MM. oder TT.MM.JJJJ),
  optional Uhrzeit und Ort; trennen mit Leerzeichen, `·`, `|` oder `;`. Ohne Jahr gilt das erste Jahr der Saison, über
  Neujahr zählt es weiter. Eine Zeile ohne Datum bekommt den nächsten **Standard-Wochentag** nach der Zeile davor,
  ohne Uhrzeit gilt die **Standard-Uhrzeit**. Stehen die Tage noch nicht fest, schreibt ihr **offen**, **?** oder
  **tbd** an Stelle des Datums – etwa `T5 · offen` oder `T6 · ? · 20:30 · Halle Nord`: Der Termin steht als **Termin
  offen** im Kalender (ohne Eintrag in einem Kalender-Abo), hinter den Terminen mit Datum. Das Datum tragt ihr später
  am Termin nach (Bearbeiten); die Uhrzeit bleibt bis dahin gemerkt, und der Termin rückt dann vor die noch offenen.
  **Vorschau** zeigt, was daraus wird; hat eine Zeile einen Fehler, steht
  er mit Zeilennummer da, und übernommen wird erst eine fehlerfreie Liste. Aus dem Ort kommt die **Flagge**, etwa
  `R1 · 18.06.2026 · Aserbaidschan`.
- **Flagge:** Jeder Termin bekommt sein Land automatisch aus Strecke oder Ort, sonst aus dem Titel – deutsche und
  englische Ländernamen, bekannte Strecken und Städte (Monza, Spa, Suzuka, Interlagos, COTA, Baku, Yas Marina …) und
  Zusätze wie „USA (Miami)“. Ohne Treffer bleibt der Termin ohne Flagge. Im Termin wählt ihr unter **Land (Flagge)**
  ein anderes Land oder **Ohne Flagge** – diese Wahl bleibt, auch wenn sich die Strecke später ändert; **Automatisch aus
  der Strecke** nimmt sie zurück. Die Flagge steht im Kalender, im Rennraster, im Fahrer-Detail, im Ergebnisblatt und
  bei „Läuft gerade“ und „Heute im Einsatz“.
- **Termin:** einzeln anlegen; Tag und Uhrzeit sind mit dem nächsten Standard-Wochentag und der Standard-Uhrzeit
  vorbefüllt. Art **Finale** und **Zählt zur Wertung** (aus: steht im Kalender, geht aber nicht in die Tabelle). Die
  Notiz sieht nur die Verwaltung.
- **Verschieben** (Kalender-Symbol): neuer Tag und Uhrzeit. Der ursprüngliche Tag bleibt beim Termin stehen, auch wenn
  ihr noch einmal verschiebt.
- **Absagen** (Verbotszeichen): ein abgesagter Termin fehlt nie und zählt nicht zur Rundenzahl der Wertung;
  **Wieder ansetzen** nimmt es zurück.
- **Geplante Termine** (Saison bearbeiten): die Zahl der Termine der Saison, auch wenn die Daten noch offen sind –
  etwa 9 Turniere. Die Serienseite und „Läuft gerade“ zeigen dann „3 von 9“, und Streichergebnisse („Runden minus N“)
  rechnen mit 9, solange erst weniger Termine im Kalender stehen. Steht die Zahl höher als der Kalender, legt
  **Fehlende Termine anlegen** im Kalender die übrigen als **Termin offen** mit den nächsten Kürzeln an (nach T4 also
  T5 … T9).
- **Reihenfolge:** mit den Pfeilen oder **Nach Datum ordnen**. **Archivieren** nimmt einen Termin aus dem Kalender,
  unter **Archiviert** lässt er sich zurückholen. Gewertete Termine lassen sich weder absagen noch archivieren.

<img src="../assets/serien/serien-termine-offen.png" alt="Kalender einer TFT-Saison: T1 bis T4 gewertet, T5 bis T9 als Termin offen mit 19:00 nach Fehlende Termine anlegen" width="560">

Hat ein Termin kein Ergebnis, obwohl danach schon gewertet ist, steht oben der Hinweis **Lücke im Kalender** – meist
fehlt das Ergebnis, oder der Termin wurde abgesagt.

**Runde mit Läufen (Rennliga).** Eine Runde (gleiches Kürzel, etwa R1) kann mehrere **Läufe** haben:
Qualifying, Shootout (Sprint-Qualifying), Sprint, Rennen, Hauptrennen, Lauf 1, Lauf 2 oder ein eigener Name. Jeder Lauf
ist ein eigener Termin mit eigenem Ergebnisblatt, gezeigt wird aber eine Runde. Bestehende Termine ohne Lauf sind Rennen
und bleiben, wie sie sind: Gleiche Kürzel bilden nur dann eine Runde, wenn Termine einen Lauf haben oder die Saison einen
Ablauf je Runde hat – eine alte Saison mit zweimal „R1“ behält zwei Runden.

- **Ablauf je Runde** (Saison bearbeiten, nur bei einer Rennliga): **Ablauf festlegen** legt Format 1 an, etwa
  „Quali + Sprint + Hauptrennen“. Je Lauf gibt es Name, **Versatz** in Minuten ab der Uhrzeit der Zeile, **Punkte**
  (**Wie Rennen** = das Schema der Saison, **Keine Punkte** oder **Eigene Liste** wie `12-9-7-6-5-4-3-2-1`; darunter
  steht die Vorschau „P1 35 · P2 30 …“), **Startplatz** (Eingabe, aus dem Qualifying, **Umgekehrte WM-Reihenfolge vor
  der Runde** oder **… nach dem Lauf davor** – dann zählt für das Hauptrennen auch der Sprint derselben Runde –,
  **Umgekehrtes Qualifying** oder **Umgekehrtes Ergebnis des Laufs davor**, beide mit **Nur die ersten … umdrehen**),
  **Zählt zur Wertung**, **Punkte trotz DNF** und den **Bonus für die schnellste Runde** (leer: wie die
  Saison). Ein Qualifying zählt nicht – mit eigener Liste (etwa P1 = 2 Punkte) zählt es von selbst. Ändert sich der
  Ablauf mitten in der Saison, kommt mit **Format ab Runde …** ein weiteres Format dazu, etwa ab Runde 5 ohne Qualifying.
  Ändert ihr Punkte oder Startplatz, rechnet die Seite alle Stände neu. Beispiel F1-Liga: Shootout und Qualifying ohne Punkte, Sprint `12-9-7-6-5-4-3-2-1`, Rennen wie die
  Saison (`35-30-26-…-1`); F2-Liga: Qualifying `2` (die Pole bringt 2 Punkte), Sprint und Rennen wie die Saison.
- **Liste einfügen:** Eine Zeile je Runde (`R1 · 07.03.2026 · Australien`) legt alle Läufe der Vorgabe an – 8 Zeilen
  ergeben bei Quali, Sprint und Rennen 24 Läufe. Eine Zeile mit Lauf legt nur diesen an: `R1 Sprint`, `R1S`, `R1 S`,
  `R1-Sprint`, `R1 Q`, `R1 Quali`, `R1 Shootout`, `R1 Rennen`, `R1 Race` oder `R1 Feature`. Ein Lauf-Wort zählt nur,
  wenn danach ein Trenner (`·`, `-`, `|` …) oder das Zeilenende kommt: `R1 Race of Champions` ist ein Rennen namens „Race
  of Champions“, kein Lauf. Eine Zeile ohne Kürzel bekommt eines (`R3`), damit ihre Läufe eine Runde bleiben. Ein
  negativer Versatz ohne Uhrzeit bleibt am Tag der Zeile. Einen Lauf, den es in der Runde schon gibt, weist die Vorschau ab.
- **Termin:** Feld **Lauf**. Ob ein Lauf zählt, sagt der Ablauf je Runde (ein Qualifying ohne Punkte nicht), und ändert
  sich der Ablauf, gehen alle Läufe mit. Setzt ihr den Haken **Zählt zur Wertung** von Hand, bleibt er – **Wertung wie
  der Ablauf** gibt ihn an die Vorgabe zurück. Jeder Lauf lässt sich einzeln verschieben, absagen und archivieren.
- **Ergebnis eines Qualifyings:** Platz, Startnummer, Name, Team, **Zeit** und Abstand. Ohne Zeit (`--:--.---`) geht
  auch. Die **Pole** bekommt von selbst der erste gültige Platz – ist Platz 1 disqualifiziert oder nicht gestartet, der
  nächste; überall gilt dieselbe Regel. Eine Pole-Marke von Hand auf einer anderen Zeile fällt weg, die Prüfung sagt
  es an der Zeile („Pole hat Platz 1 – Marke entfernt“). Ist kein Platz gültig (alle DNS oder DSQ), hat niemand die
  Pole („Kein gültiger Platz im Qualifying – Pole-Marke entfernt“). Im Shootout gibt es keine Pole, er setzt nur den
  Startplatz des Sprints. Das Einfügen liest die Quali-Liste mit Time und Gap.
- **Startplatz:** Ist er im Lauf leer, kommt er nach der Vorgabe: das Rennen aus dem Qualifying derselben Runde, der
  Sprint aus dem Shootout, wenn es einen gibt (sonst aus dem Qualifying), oder aus der umgekehrten Fahrerwertung. Ein
  eingetragener Startplatz, etwa nach einer Strafe, bleibt. Die Pole zählt am Rennen, das seinen Startplatz aus dem
  Qualifying nimmt, samt Pole-Bonus der Saison; eine Pole-Marke im Rennen auf einem anderen Fahrer fällt dann weg
  („Pole hat Platz 1 im Qualifying – Marke entfernt“), ohne gültigen Platz im Qualifying jede. Nur ein Rennen ohne
  Qualifying behält seine Pole-Marke.
- **Ergebnisse eintragen:** je Runde eine Zeile, jeder Lauf ein Chip in der Farbe seines Status – ein Tipp öffnet sein
  Blatt.

<table>
<tr>
<td><img src="../assets/serien/serien-laeufe-je-runde.png" alt="Saison bearbeiten: Ablauf je Runde mit Qualifying, Sprint mit eigenem Schema und Hauptrennen, ab Runde 5 anders" width="420"></td>
<td><img src="../assets/serien/serien-laeufe-kalender.png" alt="Kalender der Verwaltung: je Runde ein Kopf, darunter Qualifying, Sprint und Hauptrennen mit eigenem Status" width="420"></td>
</tr>
</table>

<table>
<tr>
<td><img src="../assets/serien/serien-kalender-einfuegen.png" alt="Blatt Terminliste einfügen mit der Vorschau der erkannten Termine" width="420"></td>
<td><img src="../assets/serien/serien-kalender-verwaltung.png" alt="Kalender der Saison mit verschobenem und abgesagtem Termin" width="420"></td>
</tr>
<tr>
<td><img src="../assets/serien/serien-kalender-flaggen.png" alt="Kalender einer Rennliga mit 24 Rennen, jedes mit der Flagge seines Landes" width="420"></td>
<td><img src="../assets/serien/serien-termin-land.png" alt="Termin bearbeiten am Handy: Land automatisch aus der Strecke, erkannt Australien" width="200"></td>
</tr>
</table>

**Öffentlich** steht der Kalender unter `/references/series/<spur>/<saison>` – mit der Sichtbarkeit von Spur und Saison
(eine Saison „Nur Mitglieder“ sehen Gäste nicht), ohne Notizen; statt „Ergebnis fehlt“ steht dort „Ergebnis folgt“.

**Seite Turnierserie:** Dieselbe Adresse zeigt die ganze Saison – oben Spur, Veranstalter und Spiel, dann der
**Fortschritt** (ein Feld je Wertungsrunde, das Finale in Gold, darunter das nächste Turnier mit Datum) und die **Regeln**
(Punkteschlüssel, Streichergebnisse oder „beste N“, Vorrang bei Gleichstand, Finalgrenze). Die **Gesamtwertung** zeigt das
Ergebnis je Runde; gestrichene Ergebnisse sind durchgestrichen und blass, Pfeile zeigen den Weg seit der Runde davor, eine
goldene Linie die **Finalgrenze** (Top N aus den Regeln der Saison). Vereinsmitglieder sind cyan markiert und verlinken auf
ihr Profil; fremde Namen stehen nur als Text in der Tabelle, ein ausgeblendeter Name als „Name ausgeblendet“. **Nur
Vereinsspieler** blendet alle anderen aus. Am Handy stehen Karten statt der breiten Tabelle: die ersten zehn und alle
Vereinsspieler, **Ganze Tabelle zeigen** klappt den Rest auf. **Was braucht es fürs Finale?** rechnet für einen gewählten
Spieler den Abstand zur Finalgrenze und den nötigen Schnitt je offener Runde – ausdrücklich ein Richtwert. Das **Finale**
(Termin mit Art „Finale“) steht als eigene Runde mit eigener Endplatzierung darunter. Die Seite liest nur den
gespeicherten Stand und ist nicht für Suchmaschinen gedacht (`noindex`).

<table>
<tr>
<td><img src="../assets/serien/serien-seite-turnierserie.png" alt="Seite einer Turnierserie mit Fortschritt, Regeln, Gesamtwertung, gestrichenen Ergebnissen und Finalgrenze" width="560"></td>
<td><img src="../assets/serien/serien-seite-turnierserie-handy.png" alt="Dieselbe Seite am Handy mit Karten statt Tabelle" width="220"></td>
</tr>
</table>

**Turniertage (mehrere Runden an einem Termin):** Manche Turnierserien spielen an einem Termin mehrere Runden bzw.
Lobbys (etwa R1–R5 mit je acht Plätzen). Die Summe der Runden (**GES P**) ergibt den Tagesplatz, daraus kommen die
Saisonpunkte nach dem Punkteschlüssel der Saison.

- **Einrichten** (Saison bearbeiten, Bereich **Turniertage**): **Runden je Turniertag** (leer oder 0 heißt aus),
  **Rundenpunkte je Platz** (Vorgabe 8, 7 … 1 – Platz in der Lobby samt Bots) und eigene **Sonderboni** mit Name und
  Punkten, etwa „Bingo 3“. Sonderboni zählen zusätzlich und werden nie gestrichen, auch nicht bei „beste N“. Beim
  **Vorrang bei Gleichstand** gibt es **Mehr Plätze unter den besten N** mit eigenem N (etwa: Siege, dann Top 4, dann
  zweite Plätze …). Der Haken **Namen ohne Tag der Spielkennung zeigen** zeigt „TheLostFriday#TLS“ auf der Serienseite
  als „TheLostFriday“. Ob mit oder ohne Tag: beides ist dieselbe Person, auch beim Einfügen.
- **Ergebnis eintragen:** Je Zeile stehen R1…Rn und GES P. In die Runden kommen die **Punkte wie beim Veranstalter** –
  ist eine Lobby nicht voll, füllt das Spiel sie mit Bots, und wer hinter einem Bot Letzter wird, bekommt 2 statt 1
  Punkt; darum rechnet das Blatt nichts aus der Reihenfolge der Spieler. Unter **Mehr** lassen sich je Runde der
  **Platz in der Lobby** (samt Bots) und die **Lobby** eintragen; ohne Punkte zählt dann der Platz nach den
  Rundenpunkten, die Punkte stehen blass im Feld. GES P leer heißt Summe der Runden; trägt ihr den Wert des Veranstalters
  ein, gilt er (weicht er ab, sagt es die Vorschau). Ohne eingetragenen Platz **bestimmt GES P den Platz** –
  gleiche Summe heißt **Gleichstand** (zweimal Platz 4, danach Platz 6) ohne Warnung. **Double Up** oben im Blatt
  schaltet Zweierteams ein: je Zeile **mit …** den Partner wählen, beide bekommen denselben Platz (den **Team-Platz**)
  und dieselben Punkte. Welche Punkte, sagt **Double-Up-Punkte** im Bereich Turniertage der Saison: **Wie Einzelplatz
  des besseren Spielers (2k−1)** (Vorgabe, so rechnet PineApps – Team 1 bekommt die Punkte von Platz 1, Team 2 die von
  Platz 3, Team 3 die von Platz 5; teilen sich zwei Teams Platz 6, bekommen alle vier die Punkte von Platz 11) oder
  **Nach Team-Platz (k)** (Team 2 → Platz 2). Siege und Vorrang zählen den Team-Platz. Saisons, die vor dieser Wahl
  schon Double Up hatten, rechnen weiter nach Team-Platz – umstellen ist eine Regeländerung mit neuer Version.
  Sonderboni stehen als Chip an der Zeile („Bingo +3“), die Marke **Ausgestiegen** zählt die restlichen Runden mit 0.
- **Liste einfügen:** eine Tabelle mit Kopfzeile aus Excel oder von der Seite des Veranstalters – Name, **R 1 … R 5**,
  **GES P**, gern mit Platz und je Sonderbonus einer Spalte mit seinem Namen (x, ja oder ✓ heißt abgehakt).
- **Serienseite:** Unter der Gesamtwertung (mit eigener Spalte **Boni**) stehen die **Turniertage**: je Termin die
  Runden mit Platzfarben (Gold, Silber, Bronze, Top 4 grün), GES P und die Saisonpunkte; im Double Up mit Partner,
  Team-Platz und dem Hinweis, wie die Punkte zählen („Punkte wie Einzelplatz 2k−1“).
  **Lobbys** zeigt je Runde die Lobbys wie beim Veranstalter, wenn sie eingetragen sind. Ein Name öffnet das
  **Spieler-Detail** mit Tagesplatz, Runden, Tages- und Saisonpunkten je Turniertag; am Handy stehen die Runden unter dem
  Termin.

<table>
<tr>
<td><img src="../assets/serien/serien-turniertage-seite.png" alt="Serienseite: Turniertag T2 mit Runden R1 bis R5, Platzfarben, GES P, Gleichstand auf Platz 4 und Ausgestiegen" width="560"></td>
<td><img src="../assets/serien/serien-turniertage-detail-handy.png" alt="Spieler-Detail am Handy mit Tagesplatz, Runden, GES P und Saisonpunkten je Turniertag" width="220"></td>
</tr>
<tr>
<td><img src="../assets/serien/serien-turniertage-ergebnisblatt.png" alt="Ergebnis eintragen: je Zeile R1 bis R5 und GES P, Platz aus der Tagessumme, Double Up oben" width="560"></td>
<td><img src="../assets/serien/serien-turniertage-regeln.png" alt="Saison bearbeiten: Runden je Turniertag, Rundenpunkte je Platz und Sonderbonus Bingo" width="220"></td>
</tr>
</table>

<img src="../assets/serien/serien-turniertage-lobbys.png" alt="Lobby-Ansicht einer Runde mit zwei Lobbys und Platzfarben" width="560">

<table>
<tr>
<td><img src="../assets/serien/serien-double-up-tag.png" alt="Turniertag T3 im Double Up: Team-Platz 1, 2, 3, 4 und zweimal 6 mit 35, 26, 20, 16 und 9 Punkten" width="560"></td>
<td><img src="../assets/serien/serien-double-up-punkte.png" alt="Saison bearbeiten am Handy: Double-Up-Punkte wie Einzelplatz des besseren Spielers (2k−1)" width="220"></td>
</tr>
</table>

**Turniertage von der Partner-Plattform holen:** Führt der Veranstalter seine Turniere auf einer eigenen Plattform
(etwa das TFT-Dashboard von PineApps), holt die Website Turniertage, Runden, Lobbys und Punkte von dort – nur lesend und
immer als **Entwurf**. Veröffentlicht wird wie gewohnt vom Vorstand. Nur in einer Turnierserie, nur für den Vorstand.

- **Einrichten** (Seite der Saison, Abschnitt **Partner-Plattform**): **Plattform** wählen, die **Adresse** kommt aus
  einer festen Liste (frei eintippen lässt sich keine). Unter **Serie beim Partner** stehen die Serien der Plattform zur
  Wahl. **Hinweis „Daten von …“ verlinkt** wählt den Partner der Saison, auf dessen Seite der Hinweis auf der
  Serienseite führt – vorgewählt ist der Veranstalter; ohne Partner führt er zur Plattform. **Quelle speichern**. In der
  Saison müssen die **Runden je Turniertag** eingestellt sein, sonst meldet die Vorschau einen Fehler.
- **Jetzt holen** zeigt je Turnier, was passieren würde – gespeichert wird dabei nichts: der **Termin** (schon
  verknüpft, ein Termin am selben Tag oder **Neuer Termin** mit Kürzel T1, T2 …), was mit dem Ergebnis geschieht
  (**Ergebnis als Entwurf**, **Entwurf wird ersetzt** oder **Entwurf neben dem veröffentlichten Ergebnis**), Spieler,
  Runden, Lobbys, Bots, Gäste und **unbekannte Namen**. Steht schon ein Ergebnis da, öffnet **Abweichungen ansehen** die
  Unterschiede je Person (Platz, Tagespunkte, Runden, Ausgestiegen, wer neu dazukommt oder wegfällt).
- **Übernehmen:** Vorgewählt ist nur, was nichts Vorhandenes ersetzt (neue Ergebnisse, neue Termine). Ein Turnier mit
  **Abweichungen** hakt ihr selbst an. Ein veröffentlichtes Ergebnis wird nie überschrieben: es bekommt einen Entwurf
  daneben, den ihr im Ergebnisblatt freigebt. Sonderboni (etwa Bingo), Notizen, Punkte von Hand, Marken wie DSQ oder
  DNS und der offizielle Gesamtstand bleiben erhalten – nur „Ausgestiegen“ kommt vom Partner.
  Danach öffnet sich **Unbekannte Namen** zum Zuordnen; Spieler stehen mit Riot-ID (Name#TAG), Gäste des Partners nur
  mit Namen.
- **Was übernommen wird:** Tagesplatz in der Reihenfolge des Veranstalters, Punkte je Runde **wie beim Partner** (ein
  Bot ist kein Teilnehmer, verschiebt aber die Punkte), Lobby, GES P, im Double Up der Partner und der Team-Platz (zwei
  Teams mit gleicher GES P teilen ihn; die Punkte rechnet die Saison nach **Double-Up-Punkte**). Nicht übernommen werden
  Riot-Kennungen, Avatare und Ränge. Ein zweites „Jetzt holen“ legt nichts doppelt an – Übernommenes steht als
  **Übernommen**, offene Turniere als **Noch offen**. Hat sich beim Partner zwischen Vorschau und Übernehmen etwas
  geändert, wird nichts übernommen – einfach neu holen. Ist die Plattform nicht erreichbar, steht das im Abschnitt; die
  Seite bleibt bedienbar.
- **Serienseite:** unter den Partnern der Hinweis **Daten von …** mit Link zum Partner.

<table>
<tr>
<td><img src="../assets/serien/serien-partner-plattform-vorschau.png" alt="Partner-Plattform: Vorschau mit drei Turnieren, Abweichungen aufgeklappt, Übernehmen mit drei Haken" width="560"></td>
<td><img src="../assets/serien/serien-partner-plattform-handy.png" alt="Dieselbe Vorschau am Handy" width="220"></td>
</tr>
<tr>
<td><img src="../assets/serien/serien-partner-plattform-einrichten.png" alt="Quelle einrichten: Plattform, Adresse aus der festen Liste, Serie beim Partner und Partner für den Hinweis" width="560"></td>
<td><img src="../assets/serien/serien-partner-plattform-hinweis.png" alt="Serienseite: unter Veranstaltet von der Hinweis Daten von mit Link zum Partner" width="220"></td>
</tr>
</table>

<img src="../assets/serien/serien-partner-plattform-uebernommen.png" alt="Nach dem Übernehmen: zwei Turniere übernommen, eines noch offen" width="560">

**Saisontabelle einlesen (vergangene Runden nachtragen):** Legt ihr eine laufende Saison erst später an, müsst ihr
nicht jede vergangene Runde einzeln eintragen. Die Gesamttabelle des Veranstalters reicht – je Runde entsteht ein
**Entwurf**, veröffentlicht wird nichts. Nur für den Vorstand, in Rennligen und Turnierserien.
Zuerst den **Kalender** der Saison anlegen (etwa mit **Termine einfügen**), damit es die Runden schon gibt.

- **Einfügen** (Seite der Saison, Abschnitt **Saisontabelle einlesen**, **Tabelle einfügen**): die Tabelle aus der
  Tabellenkalkulation oder von der Seite des Veranstalters kopieren – Platz, **Fahrer** (auch Name#TAG), optional
  **Team**, je Runde die **Punkte**, optional **Gesamt** (auch „Punkte“) und Abstand. In den Zellen heißt **OUT** oder
  **DNF** Ausfall, **--** oder leer **nicht angetreten**, dazu **DSQ** und **DNS**. **Einlesen** zeigt die Vorschau –
  gespeichert wird dabei nichts. Unter **Erkannt: … – Spalten ändern** lässt sich jede Spalte anders zuordnen.
- **Punkte:** **Platz aus den Punkten zurückrechnen** (Vorgabe) sucht über das Punkteschema der Runde den Platz – bei
  einer Runde mit Läufen das Schema des Laufs. **Punkte laut Veranstalter übernehmen** übernimmt jeden Wert ohne Platz,
  etwa wenn Boni schon im Wert stecken (21 = 18 + 3 Bingo); liegt ein Wert nicht im Schema, steht ein Hinweis dabei.
- **Runden:** Jede Spalte bekommt ihren Termin – über das **Kürzel** (R1, auch „R1 Sprint“ für den Lauf), die
  **Strecke**, die **Flagge** bzw. das Land oder die **Reihenfolge** im Kalender. Stimmt die Zuordnung nicht, wählt ihr
  den Termin in der Auswahl oder **Nicht übernehmen**. Je Runde steht, was passiert (**Ergebnis als Entwurf**,
  **Entwurf wird ersetzt** oder **Entwurf neben dem veröffentlichten Ergebnis**) und **Abweichungen ansehen** zeigt,
  was sich gegenüber einem vorhandenen Ergebnis ändert.
- **Orange zum Klären:** Wo der Platz aus den Punkten nicht eindeutig ist – mehrere Plätze möglich, ein Bonus im Wert
  (schnellste Runde, Pole, Sonderbonus), Punkte außerhalb des Schemas oder derselbe Platz zweimal –, wählt ihr den
  Vorschlag („Platz 1 + schnellste Runde“) oder **Punkte laut Veranstalter**. Wählt ihr danach für die Spalte einen anderen
  Termin, gelten ihre Klärungen nicht mehr (anderes Punkteschema) – die Zellen sind wieder orange. **Eindeutige Vorschläge übernehmen** und
  **Offene: Punkte laut Veranstalter** erledigen alle auf einmal. Eine Runde mit offenen orangen Zellen wird nicht
  übernommen. 0 Punkte heißt hinter den Punkterängen – ohne Platz, ohne Meldung.
- **Abgleich mit „Gesamt“:** Je Fahrer die eigene Rechnung nach allen Runden gegen „Gesamt“ und den Platz der Tabelle –
  mit Streichresultaten, Anpassungen, Aktivitätspunkten und Boni der Saison. **stimmt**, **erklärt** (etwa
  „erklärt: Anpassungen −5“, wenn der Veranstalter eure Anpassung nicht kennt) oder **weicht ab** (dann lohnt ein Blick
  in die Tabelle). **Nur Auffällige zeigen** blendet die stimmigen aus.
- **Übernehmen:** Vorgewählt sind neue Runden; eine Runde mit **Abweichungen** hakt ihr selbst an. Ein veröffentlichtes
  Ergebnis wird nie überschrieben – es bekommt einen Entwurf daneben. Notizen, Startnummern, Zeiten und Runden eines
  Turniertags aus einem vorhandenen Ergebnis bleiben. Danach öffnet sich **Unbekannte Namen** zum Zuordnen; die
  Entwürfe gebt ihr im Ergebnisblatt der Runde frei. Ein zweites Einlesen derselben Tabelle zeigt **Schon übernommen**.

<table>
<tr>
<td><img src="../assets/serien/serien-saisontabelle-vorschau.png" alt="Saisontabelle: erkannte Spalten, Runden mit Termin aus der Flagge, eine Runde mit Abweichungen aufgeklappt, eine Runde zum Klären" width="560"></td>
<td><img src="../assets/serien/serien-saisontabelle-handy.png" alt="Eine Runde mit Abweichungen am Handy" width="220"></td>
</tr>
<tr>
<td><img src="../assets/serien/serien-saisontabelle-klaeren.png" alt="Drei orange markierte Zellen zum Klären mit Vorschlägen und Punkte laut Veranstalter" width="560"></td>
<td><img src="../assets/serien/serien-saisontabelle-abgleich-handy.png" alt="Abgleich mit Gesamt am Handy: eine Abweichung, eine erklärt durch Anpassungen" width="220"></td>
</tr>
</table>

<img src="../assets/serien/serien-saisontabelle-einfuegen.png" alt="Tabelle des Veranstalters eingefügt, Wahl der Punkte" width="560">

<img src="../assets/serien/serien-saisontabelle-abgleich.png" alt="Abgleich mit Gesamt: 34 stimmen, eine erklärt, eine weicht ab" width="560">

**Saison- und Teamtabelle per Bild:** Statt Text geht auch ein Screenshot der Tabelle (etwa die PRL-Tabelle mit Flaggen
über den Rennen) – **Bild auslesen** im selben Abschnitt. Gelesen wird auf dem eigenen Server wie bei Ergebnis-Bildern;
das Bild wird nicht gespeichert.

- **Fahrer-Tabelle:** Die Tabelle landet als Text im Feld und geht in dieselbe Vorschau wie eingefügter Text. Die
  Rundenspalten heißen „Runde 1“, „Runde 2“ … (Flaggen sind Bilder, keine Schrift) und werden über die Reihenfolge den
  Terminen zugeordnet – in der Vorschau korrigierbar. Namen werden mit den Teilnehmern der Saison abgeglichen; grün ist
  ein Name, wenn er genau so ein Teilnehmer (bzw. bei der Teamtabelle ein Team der Saison) ist oder wenn beide Leser
  ihn gleich lesen – nur über eine Verwechslung der Schrift erkannt ist er vorgeschlagen, aber orange, wie bei
  Ergebnis-Bildern. **Alle Namen bestätigen** nimmt die orangen, vorbelegten Namen auf einmal (orange Zahlen bleiben),
  mit **Rückgängig**; in der Teamwertung laut Veranstalter ebenso die Teams.
- **Orange = unsicher:** Wo die Lesungen nicht übereinstimmen, steht die Zelle unter **Aus dem Bild unsicher** – mit dem,
  was sonst gelesen wurde. Orange wird auch, was genauso aussieht wie eine Zelle mit anderem Wert (dieselbe Zahl sieht in
  einer Tabelle immer gleich aus), und „Punkte“ und „Dif.“, wenn sie nicht zusammenpassen. Ergibt die Summe der Runden
  nicht die Punkte, wird die Zeile orange – außer die Saison erklärt es (Streichresultate, Anpassungen,
  Aktivitätspunkte); dann steht nur ein Hinweis da. Falsches im Feld korrigieren und **Neu einlesen** – sonst **Passt
  so** bzw. **Alle geprüft**. Übernommen wird erst danach.
- **Original-Bild:** Beim Übernehmen hängt das Bild als Original „Tabelle“ an der letzten Runde der Tabelle (siehe
  Original-Bilder); **Nicht anhängen** lässt es weg.
- **Team-Tabelle:** Heißt die Namensspalte „Team“, wird daraus die **Teamwertung laut Veranstalter**. Vorgewählt ist die
  letzte gewertete Runde, jede andere Runde mit Ergebnis geht auch. Die Liste zeigt Team und Punkte (orange Zeilen mit
  **Passt so** bestätigen), darunter der Vergleich **Laut Bild** gegen die **Eigene Rechnung** – sie bleibt als
  Prüfhinweis. Dass die Summe der Runden nicht die Punkte ergibt, ist bei Teamtabellen normal (oft zählt die aktuelle
  Besetzung): es steht nur als Hinweis an der Zeile. Steht in der Runde schon eine Teamwertung, zeigt die Liste je Team
  **Bisher** und **Danach**: Vorgabe ist **Ergänzen bzw. aktualisieren** – Teams, die im Bild fehlen, bleiben stehen;
  **Ersetzen** entfernt sie (die Liste sagt, welche). **Teamwertung übernehmen** schreibt sie ins Ergebnis der Runde (bei
  einem veröffentlichten Ergebnis wird neu gerechnet; ein Entwurf daneben bekommt dieselben Werte) und hängt das Bild als
  Original „Tabelle“ an diese Runde.
- **Im Ergebnisblatt** einer Runde hat **Teamwertung laut Veranstalter** denselben Knopf **Bild auslesen**; orange
  Zeilen halten dort das Übernehmen auf wie orange Zeilen aus einem Ergebnis-Bild. Das Bild steht danach unter
  **Original-Bilder** (Art „Tabelle“) und hängt beim Übernehmen am Termin.

<table>
<tr>
<td><img src="../assets/serien/serien-saisontabelle-bild-unsicher.png" alt="Aus dem Bild unsicher: je Zeile die orange markierten Zellen mit dem, was sonst gelesen wurde, und Passt so" width="560"></td>
<td><img src="../assets/serien/serien-saisontabelle-bild-team-handy.png" alt="Team-Tabelle am Handy: Runde, Team und Punkte, Vergleich mit der eigenen Rechnung" width="220"></td>
</tr>
</table>

<img src="../assets/serien/serien-saisontabelle-bild-team.png" alt="Team-Tabelle erkannt: Teamwertung laut Veranstalter nach Runde 3, zwei orange markierte Zeilen, Vergleich laut Bild und eigene Rechnung" width="560">

**Map-Pool der Saison:** Hat die Spur ein **Spiel**,
wählt der Vorstand auf der Seite der Saison im Abschnitt **Map-Pool der Saison** die Maps der Saison – je Modus aus der
Map-Bibliothek des Spiels (**Admin → eSports → Spiele → Zahnrad → Maps**, siehe [Turniere 3.14](turniere.md#314-maps-und-map-pools)).
Anhaken, mit den Pfeilen sortieren, **Vorgabe des Spiels** lädt den Standard-Pool des Spiels (ohne ihn alle freigegebenen
Maps), **Übernehmen von … Pool der Saison 2025** startet mit dem Pool einer anderen Saison der Spur. **Speichern** legt eine neue Version an: Spätere
Änderungen an der Bibliothek (Name, Bild, archiviert) ändern den gespeicherten Pool und alte Ergebnisse nicht. Die
Serienseite zeigt den Pool unten als Karten mit Bild.

<table>
<tr>
<td><img src="../assets/serien/serien-map-pool-saison.png" alt="Abschnitt Map-Pool der Saison: je Modus die gewählten Maps mit Reihenfolge" width="460"></td>
<td><img src="../assets/serien/serien-map-pool-seite.png" alt="Serienseite: Map-Pool der Saison als Karten mit Bild, je Modus" width="400"></td>
</tr>
</table>

**Seite Rennliga:** Eine Spur der Art **Rennliga** zeigt unter derselben Adresse ihre eigene Seite:

- Oben der **Umschalter** zwischen den Saisons und Ligen der Spur (etwa 2026 · F1, 2026 · F2, die Vorsaison) –
  laufende Saisons tragen „läuft“. Der Fortschritt zählt Rennen.
- **Vereins-Garage:** je Vereinsteam die Fahrer mit Platz und Punkten und das **Teamduell** – wer in gemeinsamen
  Rennen fürs Team öfter vor dem anderen ins Ziel kam, dazu die Punkte, die jeder laut Teamwertung fürs Team geholt hat
  (nur gezählte Rennen, Gäste nur, wenn sie mitzählen). Garage und Duell sind keine Tabelle: Gäste und Fremde stehen dort
  als **Gastfahrer** ohne Namen (Gäste mit **Gast**), ihre Namen nur in den Tabellen. Vereinsteams sind alle **eigenen
  Teams** der Saison (auch eines ohne Rennen) und jedes Team, für das ein Vereinsmitglied zuletzt gefahren ist.
- **Fahrer-Detail:** Ein Klick auf einen Vereinsfahrer (Garage, Tabelle oder Kalender) zeigt Platz, Punkte, Rennen,
  Siege, Podien, schnellste Runden, Ausfälle und je Rennen einen Balken mit Punkten und Platz. Die Adresse merkt sich den
  Fahrer (`?fahrer=…`), so lässt sich das Detail teilen. Ein Detail gibt es nur für Vereinsmitglieder mit aktivem Profil
  und sichtbarem Namen – wie beim Profil-Link; für alle anderen öffnet auch die Adresse keins. Ist der Startplatz
  eingetragen, steht unter jedem Rennen, wie viele **Plätze gutgemacht** (Cyan, Pfeil nach oben) oder verloren
  wurden, und oben die Summe der Saison und wie oft der Fahrer **Fahrer des Tages** war; unter den Rennen die Flaggen.
- **Fahrerwertung** als Rennraster: je Rennen der Platz, das Podium in Gold, Silber und Bronze, eine Stoppuhr für die
  schnellste Runde, ein goldener Stern für den **Fahrer des Tages**, **DNF**, **DNS** und **DSQ**, dazu Punkte und
  **Abstand** zur Spitze; über jeder Spalte die Flagge des Rennens. Fährt man mit der Maus über eine Zelle, stehen dort
  Startplatz, gutgemachte Plätze, Zeit, Abstand und die Zeit der schnellsten Runde. Weicht der **Gesamtstand laut
  Veranstalter** von der eigenen Summe ab (meist Strafen), steht die Abweichung klein in Orange neben den Punkten.
- **Teamwertung** (wenn die Regeln sie einschalten): ein Balken je Team, die Punkte je Rennen, Vereinsteams in Cyan,
  Gäste markiert; darüber, wie viele Fahrer je Rennen zählen und ob Gäste mitzählen.
- **Rennkalender:** alle Termine mit Status; bei gewerteten Rennen der Sieger, wenn er aus dem Verein ist, sonst der
  beste Vereinsfahrer mit Platz.
- **Runde mit Läufen:** Hat die Saison Läufe, steht im Kalender je Runde eine Zeile mit Flagge, Ort und den **Lauf-Chips**
  „Quali · Sprint · Rennen“ (Uhrzeit und Status), der Sieger je zählendem Lauf darunter. Im Rennraster steht über Sprint
  und Rennen ein Kopf mit Flagge und Kürzel, darunter S, R, HR …; die Tabelle summiert alle zählenden Läufe, die Punkte
  je Lauf stehen über der Tabelle. Zählen mehrere Arten von Läufen, schaltet **Gesamt · Rennen · Sprint · Quali** um –
  etwa auf die eigene **Sprint-Tabelle** mit den Sprint-Punkten allein (Rang nach Punkten, dann mehr Siege, zweite
  Plätze … in diesen Läufen). Der Fortschritt zählt Runden, „Nächstes Rennen“ nennt den Lauf („R3 ·
  Qualifying“). Das Fahrer-Detail nennt **Poles**, **Ø Start** (nur in Saisons mit Läufen) und das **Quali-Duell**
  gegen den Teamkollegen. „Läuft
  gerade“ und „Heute im Einsatz“ zeigen den heutigen Lauf und die Chips der Runde.

<table>
<tr>
<td><img src="../assets/serien/serien-laeufe-seite.png" alt="Rennraster einer F2 mit Kopf je Runde über Sprint und Hauptrennen, Flaggen und Punkten je Lauf" width="560"></td>
<td rowspan="2"><img src="../assets/serien/serien-laeufe-handy.png" alt="Rennkalender am Handy mit Lauf-Chips Quali, Sprint und Hauptrennen" width="220"></td>
</tr>
<tr>
<td><img src="../assets/serien/serien-laeufe-sprint-tabelle.png" alt="Wertung je Lauf: Umschalter Gesamt, Rennen, Sprint mit der eigenen Sprint-Tabelle" width="560"></td>
</tr>
</table>

Das Team je Rennen kommt aus der Spalte **Team** im Ergebnisblatt – was dort steht, zählt; ein leeres Feld heißt kein
Team. Am Handy stehen Karten statt der Tabellen.

**Sonderregeln (Rennliga).** Regelwerke externer Ligen haben Fälle, die kein Rennergebnis sind. Alles ist je Saison
einstellbar, nichts ist für eine Liga fest eingebaut:

- **Anpassungen** (Seite der Saison, nur Vorstand): ±Punkte ohne Rennergebnis – etwa **−5** für Nichtteilnahme nach
  Anmeldung, verspätete Ab- oder Anmeldung oder ein fehlendes Video. Je Anpassung **Teilnehmer** (Fahrerwertung) oder
  **Team** (Teamwertung), **Punkte** (Minus zieht ab), **Grund**, **Tag** und optional der **Termin**. Mit Termin zählt
  sie ab dessen Stand, sonst ab dem Stand an ihrem Tag. Öffentlich steht sie als kleines **−5** an den Punkten (der
  Grund im Tooltip) und im Fahrer-Detail mit Grund, Termin und Tag – der Grund ist also für alle lesbar. So erklärt sich
  eine Abweichung zur offiziellen Tabelle: Stimmen die Anpassungen, verschwindet die orange Abweichung.
- **Fahrer-Anpassung auch fürs Team:** Mit Teamwertung hat jede Fahrer-Anpassung den Haken **Zählt auch für die
  Teamwertung** – etwa wenn der Veranstalter einen WM-Abzug auch dem Team abzieht. Die Vorgabe für neue Anpassungen
  steht in den Regeln der Saison unter **Fahrer-Anpassungen zählen auch für die Teamwertung** (Vorgabe aus). **Je
  Rennen:** Sie zählt für das Team, für das der Fahrer im Termin der Anpassung gefahren ist – ohne Termin für das Team
  seiner letzten Fahrt bis zum Tag; ein späterer Teamwechsel ändert nichts. Fuhr er dort als Ersatz oder ohne Team,
  zählt sie für keines; die Liste der Anpassungen sagt es orange („zählt für kein Team – im Termin als Ersatz
  gefahren“), sonst „zählt auch fürs Team · Team A“. **Aktuelle Besetzung:** Die Anpassung steckt in den Saisonpunkten
  des Fahrers und zählt so für sein aktuelles Team; ohne Haken wird sie aus der Teamsumme herausgerechnet – nie doppelt.
  Öffentlich steht bei der Teamsumme klein **−5 (Fahrer)** mit Grund im Tooltip, im Fahrer-Detail „zählt auch fürs
  Team“. Ältere Anpassungen ohne Haken rechnen wie bisher (je Rennen nur für den Fahrer, in der aktuellen Besetzung
  mit). Die Teamwertung laut Veranstalter geht weiter vor; der Prüfhinweis vergleicht mit der eigenen Rechnung samt
  Anpassung.

  <table>
  <tr>
  <td><img src="../assets/serien/serien-anpassung-team-teamwertung.png" alt="Teamwertung: bei der Teamsumme der Probe Löwen klein −5 (Probe Lion Eins)" width="560"></td>
  <td><img src="../assets/serien/serien-anpassung-team-haken.png" alt="Neue Anpassung am Handy mit dem Haken Zählt auch für die Teamwertung und Hinweis" width="220"></td>
  </tr>
  </table>

- **Saison abgebrochen:** Saison bearbeiten → Status **Abgebrochen**, dazu **Abgebrochen am** (leer: heute) und der
  **Grund**. Die gefahrenen Ergebnisse bleiben sichtbar, es gibt keinen Meister und keine Platzierung; die Serienseite
  sagt es oben. **Nachfolger** verweist auf die neue Saison der Spur, etwa den Neustart mit anderem Auto – die
  Serienseite verlinkt sie. Im Liga-Weg und im Saison-Umschalter steht **abgebrochen** (kein abgeleiteter Auf- oder
  Abstieg), in der Chronik die Marke **abgebrochen**.
- **Regeländerung ab Runde X:** Ändert sich der Ablauf mitten in der Saison, bekommt das neue Format unter **Ablauf je
  Runde** einen **Hinweis zur Regeländerung** („Ab R5 kein Qualifying, Start in umgekehrter WM-Reihenfolge“). Die
  Serienseite zeigt unter **Regeländerungen** den Hinweis mit dem Tag der ersten Runde dieses Formats, dazu jede
  Regel-Version mit **Hinweis zur Regeländerung**.
- **Umgekehrte Startaufstellung:** **Umgekehrtes Qualifying** – der Lauf startet in umgekehrter Reihenfolge des
  Qualifyings derselben Runde; **Umgekehrtes Ergebnis des Laufs davor** – etwa der Sprint aus dem umgekehrten
  Hauptrennen. **Nur die ersten … umdrehen** (etwa 8): Quali-P8 startet von 1 … P1 von 8, ab P9 wie im Qualifying; leer
  heißt alle. Wer im Qualifying keinen gültigen Platz hat (DNS, DSQ), startet hinten; ein eingetragener Startplatz
  bleibt. Die **Pole** bleibt beim Schnellsten im Qualifying: Ein umgekehrter Lauf hat keine Pole (wer vorn steht, hat
  Startplatz 1; eine Pole-Marke im Blatt fällt mit Hinweis weg). Der Pole-Bonus zählt am ersten Rennen mit Startplatz
  aus dem Qualifying, gibt es keins, am Qualifying selbst. Die Serienseite nennt es unter **Startaufstellung**
  („Sprint: Start in umgekehrter Quali-Reihenfolge (Top 8)“), die Ergebnisseite der Runde über der Tabelle des Laufs.
  Zusammenfassung und Statistik zählen die Pole nur aus dem Qualifying (eine Pole-Marke im Rennen nur, wenn die Runde
  kein Quali-Ergebnis hat – nie in einem umgekehrten Lauf).
- **Termin ohne Wertung:** Im Termin **Ohne Wertung – Grund**: **Zu wenig Fahrer**, **Serverausfall bzw. Nachholung**,
  **Neustart** oder **Anderer Grund**, dazu ein kurzer Text. Der Termin zählt dann nicht und zeigt öffentlich
  „Ohne Wertung · Zu wenig Fahrer – …“ – anders als **Abgesagt**, das nicht stattgefunden hat. Die Ergebnisseite der
  Runde zeigt den Lauf mit Grund und ohne Punkte, die Statistik der Saison zählt ihn nicht. **Mindestens am Start**
  (Regeln der Saison, Abschnitt „Was zählt“) lässt beim Eintragen einen Hinweis erscheinen, wenn weniger am Start sind.
- **Team im Ergebnis – was im Feld steht, zählt:** Eine neue Zeile bekommt das Standard-Team des Teilnehmers sichtbar
  ins Feld – beim Eintragen eines bekannten Namens und beim Einfügen einer Liste ohne Team-Spalte. Wer wirklich ohne
  Team fährt: Team löschen, dann zählt die Fahrt für kein Team (die Fahrerwertung bleibt). Die Zeile sagt dann
  „zählt für kein Team“, mit dem Knopf **Stammteam … eintragen**, falls das Löschen ein Versehen war. Eine Liste mit
  Team-Spalte und die Bild-Erkennung übernehmen, was dasteht; eine leere Team-Zelle aus dem Bild bleibt leer und orange
  (oft steht dort ein farbiges Schild, das beim Lesen wegfällt). Ein neues Standard-Team am Teilnehmer ändert gefahrene
  Rennen nicht. Ältere Ergebnisse ohne Team haben beim Update einmal ihr damaliges Standard-Team bekommen, damit
  keine Saison Punkte verliert.
- **Ersatzfahrer:** Steht im Ergebnis als Team **Ersatzfahrer** (oder ein anderer Eintrag aus **Kein Team (Ersatz)** in
  den Regeln der Saison), zählt die Fahrt für kein Team – auch nicht fürs Standard-Team des Fahrers – und die
  Teamwertung hat keine Zeile „Ersatzfahrer“. Die Fahrerwertung bleibt, wie sie ist; die Zeile im Ergebnisblatt sagt
  „zählt für kein Team (Ersatz)“. Die Bild-Erkennung lässt „Ersatzfahrer“ stehen. Ein Team, das es in der Saison noch
  nicht gibt, bekommt beim Prüfen einen Hinweis („Team „Team 2“ gibt es in dieser Saison noch nicht – meintest du …?“).
- **Teamwertung bei Wechseln:** **Je Rennen für das gefahrene Team** (Vorgabe) oder **Aktuelle Besetzung: alle
  Saisonpunkte der Fahrer, die jetzt im Team sind** – wie beim Veranstalter: Die Zellen je Rennen zeigen das Team, für
  das gefahren wurde (Ersatzfahrten für keines, „–“ ohne Fahrt). **Gesamt und Platz** sind die Saisonpunkte aller
  Fahrer, deren aktuelles Team es ist – samt ihrer Ersatzfahrten und der Abzüge, die auch fürs Team zählen, plus
  Team-Anpassungen. Aktuelles Team ist
  das Team der letzten Fahrt, die kein Ersatz war; wer nie für ein Team gefahren ist, zählt fürs Standard-Team. Wer
  ohne Fahrt umgesetzt wurde oder die Liga verlassen hat, bekommt am Teilnehmer **Aktuelles Team (von Hand)**
  („Ersatzfahrer“ heißt: in keinem Team). Abweichungen zwischen Zellensumme und Gesamt sind dann gewollt, die Tabelle
  sagt es. Das Fahrer-Detail nennt nach einem Wechsel **im Team seit R12**.
- **Teamwertung laut Veranstalter:** Im Ergebnisblatt eines Rennens (Rennliga mit Teamwertung) steht **Teamwertung laut
  Veranstalter** – Teams mit Punkten eintragen oder mit **Einfügen** aus der Tabelle des Veranstalters übernehmen
  („1. Team A 123“). Ist sie da, gilt sie für Platz und Punkte der Teamwertung; die eigene Rechnung steht nur noch als
  Prüfhinweis darunter („Eigene Rechnung weicht bei einem Team ab“). Sie gilt für den Stand nach dieser Runde – nach der
  nächsten Runde wieder einfügen, sonst rechnet die Seite selbst. Weichen nur einzelne Teams ab, genügt eine
  **Anpassung** für das Team. Die Teamwertung nennt **Quelle** („laut Veranstalter (nach R12)“ bzw. „berechnet“) und
  **Modus**.
- **Ohne Teamwertung** (Regeln: „Teamwertung führen“ aus, etwa eine F2 ohne Konstrukteurs-WM) fehlt der Bereich ganz.

<table>
<tr>
<td><img src="../assets/serien/serien-sonderregeln-fahrerwertung.png" alt="Fahrerwertung mit Startaufstellung, Regeländerung ab R5 und der Marke −5 an den Punkten zweier Fahrer" width="560"></td>
<td><img src="../assets/serien/serien-sonderregeln-fahrer-detail.png" alt="Fahrer-Detail am Handy: im Team seit R4 und die Anpassung −5 mit Grund" width="220"></td>
</tr>
<tr>
<td><img src="../assets/serien/serien-sonderregeln-teamwertung.png" alt="Teamwertung mit Quelle laut Veranstalter, Modus aktuelle Besetzung und Prüfhinweis zur eigenen Rechnung" width="560"></td>
<td><img src="../assets/serien/serien-sonderregeln-anpassungen.png" alt="Verwaltung am Handy: Liste der Anpassungen mit −5 für zwei Fahrer und +4 für ein Team" width="220"></td>
</tr>
</table>

<img src="../assets/serien/serien-sonderregeln-teamwertung-einfuegen.png" alt="Ergebnisblatt am Handy: Teamwertung laut Veranstalter mit drei Teams, Einfügen und Leeren" width="220">

<table>
<tr>
<td><img src="../assets/serien/serien-seite-rennliga-garage.png" alt="Vereins-Garage einer Rennliga mit zwei Vereinsteams, Teamduell und dem Detail einer Fahrerin mit Punkten je Rennen" width="560"></td>
<td rowspan="2"><img src="../assets/serien/serien-seite-rennliga-handy.png" alt="Dieselbe Seite am Handy mit Umschalter, Garage und Karten statt Tabelle" width="220"></td>
</tr>
<tr>
<td><img src="../assets/serien/serien-seite-rennliga.png" alt="Fahrerwertung als Rennraster mit Podium-Ringen, schnellster Runde, Ausfällen, Abstand und Abweichung zum offiziellen Wert" width="560"></td>
</tr>
</table>

<img src="../assets/serien/serien-seite-rennliga-teams.png" alt="Teamwertung mit Balken, Punkten je Rennen, Vereinsteams und einem Gast" width="560">

<table>
<tr>
<td><img src="../assets/serien/serien-rennraster-flaggen.png" alt="Rennraster mit Flaggen über den Rennen, Sternen für den Fahrer des Tages und Stoppuhren für die schnellste Runde" width="420"></td>
<td><img src="../assets/serien/serien-garage-plaetze.png" alt="Garage mit drei eigenen Teams und Fahrer-Detail mit gutgemachten Plätzen und Flaggen je Rennen" width="420"></td>
</tr>
</table>

**Ergebnis je Runde:** Jede Runde einer Rennliga hat eine eigene Seite zum Teilen, etwa
`/references/series/<spur>/<saison>/runde/3`. Hin kommt man über die **Kalenderzeile**, einen **Lauf-Chip** oder die
**Flagge bzw. das Kürzel** über einer Spalte im Rennraster (das Kürzel eines Laufs, etwa S, öffnet gleich dessen Reiter).

- **Kopf:** Flagge, Land, Strecke, „Runde 3 von 24“ mit Tag und Pfeile zur vorigen und nächsten Runde.
- **Zusammenfassung:** Sieger (mit Startplatz), Pole und schnellste Runde mit Zeit, Fahrer des Tages und – je Reiter – der
  beste Vereinsfahrer mit Platz und Punkten. Mit Namen stehen dort nur Vereinsmitglieder mit sichtbarem Profil; bei allen
  anderen steht das Team (wie im Rennkalender – fremde Namen nur in der Tabelle).
- **Reiter je Lauf** („Qualifying · Sprint · Rennen“): Ohne Angabe öffnet das Hauptrennen, der gewählte Reiter steht in der
  Adresse (`?lauf=qualifying`), so lässt er sich teilen.
- **Tabelle wie beim Veranstalter:** Platz 1 bis 3 in Gold, Silber und Bronze, Startnummer und Team in der **Teamfarbe**,
  Name, Start → Ziel mit Pfeil, Zeit, Abstand, Strafe und Punkte. Abzeichen an der Zeile: **Pole**, **Schnellste
  Runde**, **Fahrer des Tages**, **Ausfall** und Strafsekunden. Vereinsfahrer und eigene Teams haben einen Cyan-Grund.
  Fehlen Zeiten, bleiben nur Pos, Name, Team und Punkte – leere Spalten fallen weg.
- **Am Handy** eine Liste: rechts groß die gefahrene Zeit, darunter klein Abstand und Punkte; die Abzeichen ausgeschrieben.
- Beim Öffnen und bei jedem Reiterwechsel **zählen die Zeiten kurz hoch**, am Ende leuchten Pole und schnellste Runde
  einmal auf. Wer „Bewegung reduzieren“ eingestellt hat, sieht sie sofort.
- **Startplatz** kommt aus dem Blatt, sonst aus dem Qualifying derselben Runde (bzw. der umgekehrten Wertung), so wie
  gerechnet wird. **Strafsekunden** trägt ihr im Ergebnisblatt unter **Mehr** ein (nur Anzeige, sie ändern keine Punkte).

<table>
<tr>
<td><img src="../assets/serien/serien-runde-ergebnis.png" alt="Ergebnisseite einer Runde: Flagge, Zusammenfassung mit Sieger, Pole, schnellster Runde und Fahrer des Tages, Reiter Qualifying und Rennen und die Tabelle mit Teamfarben" width="560"></td>
<td rowspan="2"><img src="../assets/serien/serien-runde-handy.png" alt="Dieselbe Runde am Handy: Liste mit der Zeit rechts, darunter Abstand und Punkte" width="220"></td>
</tr>
<tr>
<td><img src="../assets/serien/serien-runde-kalender.png" alt="Rennkalender: Kalenderzeile und Lauf-Chips führen zur Ergebnisseite der Runde" width="560"></td>
</tr>
</table>

**Original ansehen:** Hat ein Termin öffentliche Original-Bilder des Veranstalters (Ergebnisblatt → **Original-Bilder**),
steht ein kleiner Knopf **Original ansehen** (mit Anzahl) im Rennkalender je Runde (alle Läufe zusammen, der Lauf steht
vor der Art), im Kalender einer Turnierserie und auf der Ergebnisseite der Runde
je Reiter. Er öffnet das **Vollbild**: wischen, die Pfeiltasten oder die Pfeile blättern, die Leiste unten zeigt alle
Bilder, **Escape** oder **×** schließt. Ist eine Quelle eingetragen, führt **Quelle beim Veranstalter** dorthin.
Öffentlich sind nur Bilder, die auf „Öffentlich“ stehen und freigegeben sind – und erst, wenn das Ergebnis des Termins
veröffentlicht und die Saison sichtbar ist.

<table>
<tr>
<td><img src="../assets/serien/serien-originale-vollbild.png" alt="Vollbild eines Original-Bilds: Qualifying der Runde 1 mit Zähler 1 von 4, Pfeilen und der Vorschauleiste" width="560"></td>
<td rowspan="2"><img src="../assets/serien/serien-originale-vollbild-handy.png" alt="Vollbild am Handy mit der Tabelle des Veranstalters, Zähler 4 von 4 und Vorschauleiste" width="220"></td>
</tr>
<tr>
<td><img src="../assets/serien/serien-originale-kalender.png" alt="Rennkalender: unter den Lauf-Chips der Runde der Knopf Original ansehen mit 4 Bildern" width="560"></td>
</tr>
</table>

**Teamfarben:** In der Saison (Verwaltung → Saison, nur Rennliga, nur Vorstand) steht der Kasten **Teamfarben** mit allen
Teams der Saison. Je Team eine Farbe wählen oder als `#rrggbb` eintragen, leer heißt neutral, dann **Teamfarben
speichern**. Liest jemand ein Ergebnis-Bild aus, merkt sich die Saison die Schriftfarben als **Vorschlag** – ein Klick auf
das Farbfeld daneben bzw. **Vorschläge aus dem Bild** übernimmt sie; gespeichert wird erst mit dem Knopf.

<img src="../assets/serien/serien-teamfarben.png" alt="Kasten Teamfarben mit Farbe je Team, Vorschlägen aus dem Bild und Vereins-Marke" width="560">

**Statistik:** Die Seite einer Rennliga hat oben die Reiter **Saison · Statistik** (`?ansicht=statistik`). Die Statistik
zeigt je Fahrer bzw. Team Siege, Podien, Poles, schnellste Runden, Fahrer des Tages, Ausfälle, Ø Startplatz, Ø Zielplatz
und gutgemachte Plätze – nur Kennzahlen, die in der Saison vorkommen. Oben je Kennzahl die Spitze („Meiste Poles“), ein
Klick darauf oder auf den Spaltenkopf sortiert die Tabelle danach; Vereinsfahrer und eigene Teams sind hervorgehoben.
Gezählt werden die gewerteten Läufe (Rennen und Sprint), die Pole je Runde einmal aus dem Haupt-Qualifying.

<img src="../assets/serien/serien-statistik.png" alt="Reiter Statistik: Karten mit der Spitze je Kennzahl und die Tabelle je Fahrer" width="560">

**Läuft gerade:** Sobald eine Saison den Status **Läuft** hat (und sichtbar, nicht archiviert ist), erscheint sie oben
auf der Seite **Erfolge & Referenzen** (`/references`), noch vor der Vitrine. Jede Karte zeigt den Fortschritt in
Segmenten („6 von 10 Rennen gewertet“, „2 von 5 Turniertagen gewertet“), den **nächsten
Termin** mit Flagge und unseren Platz als große Zahl – den besten Platz eines Vereinsmitglieds („Noch offen“ bis zur ersten Wertung). Ein Klick führt zur Seite der Saison. Steht
**heute** (Wiener Tag) ein Termin an, kommt die Saison zuerst und trägt den goldenen Chip **Heute** mit einem leisen Puls
(bei „Bewegung reduzieren“ ohne Puls). Am Handy wischt man waagrecht von Karte zu Karte. Fremde Namen erscheinen dort
nie. Läuft nichts, fehlt der Bereich ganz. Zum Ändern genügt der Status der Saison.

<img src="../assets/serien/serien-laeuft-gerade.png" alt="Bereich Läuft gerade: Karten mit Chip Heute, Fortschritt in Segmenten, nächstem Termin und unserem Platz" width="560">

**Serien & Ligen:** Darunter steht je Spur eine Karte mit ihrem **Liga-Weg** – jede sichtbare Saison mit Stufe, unserem
Platz und einem Vermerk: **läuft** für die laufende Saison (hervorgehoben), **Aufstieg** oder **Abstieg**, wenn die
nächste Saison eine höhere oder tiefere Stufe hat. Verglichen wird die Zahl direkt nach **Liga**, **Division**, **Div**,
**Stufe**, **Tier** oder **League** („Division 3“ → „Division 2“ ist ein Aufstieg, auch als „4v4 Division 3“; „1. Liga“
geht ebenso). Spielformate wie 4v4 und Jahreszahlen zählen nicht – ohne solche Zahl bleibt der Vermerk leer. Eine
abgebrochene Saison heißt **abgebrochen**. Die Karte führt zur laufenden, sonst zur neuesten Saison.

<img src="../assets/referenzen/referenzen-serien-breit.png" alt="Serien und Ligen: je Spur der Liga-Weg mit Saison, Stufe, Platz, Aufstieg und laufender Saison" width="560">

**Captains:** Auf der Seite der Saison steht unten **Captains**. Dort tragt ihr Mitglieder ein, die für genau diese
Saison Ergebnisse hochladen dürfen – nur aktive Vereinsmitglieder, die Suche findet nur sie. Namen tippen, **Gilt bis** wählen (Pflicht, meist das Saisonende) und – wenn der
Captain ohne Freigabe veröffentlichen darf – **Darf veröffentlichen** anhaken; dann **Captain hinzufügen**. In der Liste
lassen sich der Ablauf verlängern (**Ablauf speichern**), das Recht umschalten und der Captain entfernen. Abgelaufene
Captains stehen blass am Ende. Fehlt einem Captain noch die Zwei-Faktor-Anmeldung oder ist er kein aktives Mitglied mehr,
steht es dabei – so lange kommt er nicht in die Saison. Steht die Saison unter **Einträge eines Captains** auf „Captain veröffentlicht direkt“, gilt das für
alle ihre Captains.

<img src="../assets/serien/serien-captains.png" alt="Abschnitt Captains einer Saison mit einem Captain, Ablauf, Recht zum Veröffentlichen und dem Formular zum Hinzufügen" width="560">

Ein Captain findet seine Saisons unter **Mein Dienst → Meine Serien** (im Benutzermenü, oder `/admin`). **Saison
öffnen** zeigt die Seite der Saison ohne die Knöpfe des Vorstands; oben steht, bis wann sein Recht gilt und ob seine
Einträge Entwürfe sind. Nach dem letzten Tag verschwindet die Saison aus der Liste.

<img src="../assets/serien/serien-meine-serien.png" alt="Mein Dienst eines Captains mit der Liste Meine Serien" width="560">

**Teilnehmer und unbekannte Namen:** Auf der Seite der Saison stehen unter **Teilnehmer** alle Namen so, wie der
Veranstalter sie führt – je als **Mitglied** (mit Profil), **Gast**, **Extern** oder **offen**. **Namen** fügt mehrere auf
einmal hinzu (einer je Zeile); schon vorhandene werden übersprungen, bekannte gleich zugeordnet.
**Unbekannte Namen** öffnet die offenen Namen mit Vorschlägen samt Begründung:

- **Spiel-ID passt** – die Kennung im Konto des Mitglieds (Reiter „Gaming“: je Spiel, EA-ID, PSN, Xbox …) ist gleich.
  Der Vorschlag ist vorausgewählt.
- **Alias bestätigt am …** – der Name wurde schon einmal zugeordnet.
- **Name im Profil passt** und **Gleiche Startnummer wie in …** sind nur Hinweise und werden nicht vorausgewählt.

Verglichen wird ohne Groß/Klein, Leerzeichen, Sonderzeichen und Akzente; Clan-Tags wie „[TLS]“ sind optional (der
Vorschlag sagt dann „ohne Clan-Tag“). Bloß ähnliche Namen („Name2“) werden nie vorgeschlagen. Je Zeile entscheidet ihr
einmal: **Bestätigen** (Mitglied), **Gast** oder **Extern**. Mitglied und Gast merkt sich die Website als **Alias** und
erkennt den Namen danach in jeder Serie selbst; für Externe wird nichts gespeichert, und ein falscher Alias wird damit
zurückgenommen. **Gäste** zählen fürs Team, aber nicht in der Vereinsstatistik und nicht im Profil. Aliase und
Verknüpfungen sieht nur die Verwaltung (Bereich Redaktion).

<table>
<tr>
<td><img src="../assets/serien/serien-zuordnung-unbekannte-namen.png" alt="Dialog Unbekannte Namen mit Vorschlag über die Spiel-ID, Bestätigen, Gast und Extern" width="420"></td>
<td><img src="../assets/serien/serien-zuordnung-liste.png" alt="Teilnehmer einer Saison als Mitglied, Gast, Extern oder offen" width="420"></td>
</tr>
</table>

**Teilnehmer nachträglich bearbeiten:** Kurz zur Zuordnung – **Mitglied** zählt für Verein und Profil, **Gast** fährt
für ein Vereinsteam, ist aber kein Mitglied, **Extern** sind alle anderen. Über der Liste filtert ihr nach **Alle**,
**Mitglieder**, **Gäste**, **Extern** oder **Offen** und sucht nach Name, Startnummer, Team oder Profil.

- **Bearbeiten** (Stift am Ende der Zeile): Name wie beim Veranstalter, Startnummer, Standard-Team (Vorschlag für neue
  Ergebniszeilen) und die Zuordnung (Mitglied mit Profil, Gast oder Extern). Wird ein Mitglied oder Gast extern, fragt die Seite nach – jeder Alias des
  Teilnehmers wird dann in allen Saisons zurückgenommen. Gibt es den neuen Namen in der Saison schon, sagt die Seite
  das: dann zusammenführen. Unter der Zuordnung steht **Aus Bildern gelernt**: so wurde der Name in Ergebnis-Bildern
  gelesen, bevor ihr ihn im Blatt korrigiert habt – die Bild-Erkennung erkennt ihn daran wieder. Das **×** entfernt
  eine Schreibweise (gilt beim Speichern).
- **Mehrere auf einmal:** Haken setzen – **Alle auswählen** nimmt nur, was Filter und Suche gerade zeigen – und
  **Als Gast** oder **Als Extern**. Geht dabei eine Zuordnung verloren, fragt die Seite einmal für alle nach. Die
  Saison wird danach einmal neu gerechnet, andere Saisons mit demselben Alias ziehen mit. Beispiel: alle Fremden
  versehentlich als Gast angelegt – Filter **Gäste**, **Alle auswählen**, die echten Gäste wieder abwählen,
  **Als Extern**, bestätigen.
- **Zusammenführen:** Genau zwei auswählen (dieselbe Person unter zwei Schreibweisen) und festlegen, welcher Eintrag
  bleibt. Die Ergebnisse des anderen wandern mit, auch Entwürfe, danach wird neu gerechnet; jedes geänderte Ergebnis
  behält seinen alten Stand als Revision. Die Zuordnung des behaltenen gilt danach auch für die andere Schreibweise, in
  allen Saisons. Stehen beide im selben Ergebnis, geht es nicht – dort erst eine der beiden Zeilen entfernen.
- **Entfernen** steht im Blatt „Teilnehmer bearbeiten“ nur bei Namen ohne Ergebnis; sonst führt der Weg übers
  Zusammenführen.

Jede Änderung steht im Protokoll. Bearbeiten und zuordnen darf nur der Vorstand, ein Captain nicht.

<img src="../assets/serien/serien-teilnehmer-auswahl.png" alt="Teilnehmer mit Filter Gäste, 17 von 20 ausgewählt, darüber Als Gast und Als Extern" width="560">

<table>
<tr>
<td><img src="../assets/serien/serien-teilnehmer-bearbeiten.png" alt="Blatt Teilnehmer bearbeiten am Handy mit Name, Startnummer, Standard-Team und Zuordnung" width="200"></td>
<td><img src="../assets/serien/serien-teilnehmer-zusammenfuehren.png" alt="Blatt Zusammenführen am Handy: welcher Eintrag bleibt" width="200"></td>
</tr>
</table>

#### Ergebnisse eintragen

Auf der Seite der Saison steht unter **Ergebnisse** jeder Termin (außer abgesagten) mit **Ergebnis eintragen** – bei
einem gewerteten Termin **Ergebnis ändern**. Das öffnet das Blatt des Termins. Vorstand und Captains der Saison sehen es.

- **Ergebnisliste:** je Zeile ein Teilnehmer. **+ Teilnehmer** fügt eine Zeile an, das **×** nimmt sie wieder weg.
  Der **Platz** ergibt sich aus der Reihenfolge (grau vorgeschlagen) und lässt sich überschreiben; ein Nichtstart (DNS)
  bekommt keinen Platz. Der **Name** schlägt die Teilnehmer der Saison vor – ein bekannter Name bringt sein Team mit.
  **Team** gilt für dieses Rennen. **Punkte** leer heißt: nach dem Schlüssel der Saison. Eingetragene Punkte gelten als
  **laut Veranstalter** und werden gegen den Schlüssel geprüft; bei einer Saison „Punkte laut Veranstalter“ zählen sie
  direkt.
- **Mehr** (Regler-Symbol) zeigt die Marken **DNF**, **DNS**, **DSQ**, **Schnellste Runde** und **Pole**, dazu
  **Strafpunkte**, **Startnummer**, **Startplatz**, **Zeit**, **Abstand**, **Strafsekunden** (nur Anzeige in der
  Ergebnistabelle der Runde), den **Gesamtstand laut Veranstalter** (wird mit
  der eigenen Rechnung verglichen) und **Punkte zählen statt Schlüssel**, wenn ein Wert bewusst vom Schlüssel abweicht.
  Zugeklappt stehen Startnummer, Startplatz, Zeit und Abstand kurz unter der Zeile. **Zeiten** stehen überall wie beim
  Veranstalter mit Komma (`1:20,361`, Abstand `+0,046` bzw. `+1:34,878`); eingeben darf man Punkt oder Komma.
- **Rennliga:** unter der Liste je Rennen die **Schnellste Runde** (Name aus der Liste und Rundenzeit) und der **Fahrer
  des Tages**. Beide müssen in der Liste stehen; die schnellste Runde setzt die Marke an ihrer Zeile, so zählt ein Bonus.
  Alles ist freiwillig – die Punkte kommen weiter aus dem Schlüssel.
- **Liste einfügen:** die Ergebnisliste von der Seite des Veranstalters kopieren und einfügen – etwa `1. Name 25 Pkt`,
  `3 Name DNF`, nur Namen in Reihenfolge, `Name;Platz` oder eine Tabelle aus Excel oder einer Website (Tab, `|` oder
  `;`, gern mit Kopfzeile wie „Pos | Fahrer | Team | Punkte“). **Liste übernehmen** ersetzt die Zeilen und prüft gleich.
  Was sich nicht lesen lässt, steht mit Zeilennummer darunter. Eine Zahl, die nur mit einem Leerzeichen am Namen hängt
  („Max Muster 33“), bleibt beim Namen; die Zeile fragt dann **Letzte Zahl = Punkte** oder **Gehört zum Namen** (bei
  mehreren Zeilen auch **Bei allen: letzte Zahl = Punkte**). Klar sind Punkte mit zwei Leerzeichen davor, mit „Pkt“
  dahinter oder in einer eigenen Spalte. Tabellen mit den Spalten **Nr**, **Start** (oder Startplatz, Grid), **Zeit**,
  **Abstand** (Gap, Rückstand) und **Beste Runde** werden mitgelesen – die schnellste beste Runde wird die schnellste
  Runde des Rennens. Ohne Kopfzeile gilt eine Zelle mit „:“ als Zeit und eine mit „+“ als Abstand. Zeilen wie
  `Schnellste Runde: Name 1:31.456` und `Fahrer des Tages: Name` füllen die Felder des Rennens.
- **Bild auslesen** (Rennligen): den Ergebnis-Screenshot des Veranstalters mit **Strg+V** ins Blatt einfügen oder über
  **Bild auslesen** wählen – am Handy geht auch die Kamera. Der eigene Server liest das Bild (kein fremder Dienst; beim
  Lesen wird nichts gespeichert – erst beim Übernehmen hängt das Bild als **Original-Bild** am Termin, siehe unten) und
  füllt die Liste: Platz, Startnummer, Name, Team, Punkte (falls im Bild), Startplatz,
  Zeit, Abstand, DNF bzw. OUT und die Pole als Marke; dazu die **Schnellste Runde** und den **Fahrer des Tages** des
  Rennens. Die Vorschau prüft gleich. Darüber steht **Aus dem Bild gelesen** mit dem Bild zum Vergleichen (antippen
  vergrößert), Strecke, Art (Rennen oder Qualifying – nur als Hinweis), schnellster Rennrunde, Pole und Fahrer des
  Tages. Passt die Strecke zu einem anderen Termin der Saison, sagt ein Hinweis, zu welchem. **Orange Felder** sind
  unsicher, darunter steht, was im Bild stand; ist Startplatz, Zeit oder Abstand orange, steht **Mehr** gleich offen.
  **Zwei Leser:** Namen, Teams, den Kopf und die Zahlen liest der Server zweimal mit verschiedenen Verfahren. Lesen
  beide einen Namen oder ein Team Zeichen für Zeichen gleich, ist er grün – auch wenn die Saison ihn noch nicht kennt.
  Widersprechen sie sich, ist das Feld orange, vorbelegt mit der besseren Lesung, darunter stehen beide. Stehen im Namen
  leicht verwechselte Zeichen (l/1/I, 0/O, 2/Z, „__“/„_“), ist er nur grün, wenn er genau zu einem Teilnehmer bzw. Team
  der Saison passt. Ein Teilnehmer der Saison ist grün, wenn ein Leser ihn genau so liest (Groß/klein und Satzzeichen
  egal) und der andere nicht widerspricht; nur über eine Verwechslung erkannt ist er vorgeschlagen, aber orange – außer
  die Startnummer bestätigt ihn. Passt die Startnummer zu einem, der Name aber genauso gut zu einem anderen, bleibt es
  orange mit **Name passt auch zu …**. Die **Strecke** wird mit dem Kalender der Saison abgeglichen und so geschrieben wie
  dort. Fehlt der zweite Leser auf dem Server, sagt das ein Hinweis – dann sind unbekannte Namen und Teams orange.
  **Alle Namen bestätigen:** Stehen vorbelegte Namen oder Teams orange da (etwa **wie in Saison …**), bestätigt der Knopf
  über der Liste sie alle auf einmal – andere orange Felder bleiben orange. Danach steht da, wie viele bestätigt sind, mit
  **Rückgängig**.
  <img src="../assets/serien/serien-ergebnis-namen-bestaetigen.png" alt="Ergebnisblatt nach Bild auslesen: Leiste „3 Namen bzw. Teams aus dem Bild vorbelegt, aber orange“ mit dem Knopf „Alle Namen bestätigen (3)“, darunter orange markierte Namen und Teams" width="560"> Kennt eine andere Saison derselben Spur den Namen oder das Team,
  steht es so vorbelegt da – orange, mit **wie in Saison …**; beim Übernehmen entsteht der Teilnehmer in dieser Saison
  (ein bestätigter Alias ordnet ihn gleich derselben Person zu). Steht im Bild eine andere Startnummer als beim
  Teilnehmer, zeigt die Zeile die aus dem Bild (orange, **bisher …**). **Korrekturen lernen:** Ändert der Vorstand einen
  gelesenen Namen auf einen Teilnehmer der Saison oder ein gelesenes Team, merkt sich die Saison beim Übernehmen die
  gelesene Schreibweise (nur eindeutige, im Protokoll) und erkennt sie beim nächsten Bild – zu sehen und zu entfernen
  unter **Aus Bildern gelernt** in „Teilnehmer bearbeiten“ bzw. „Saison bearbeiten“. Ordnet der Vorstand eine schon
  gelernte Schreibweise später jemand anderem zu, vergisst die Saison die alte Zuordnung.
  Ändern nimmt die Markierung weg, **Passt so** bestätigt die ganze Zeile (beim Rennen: schnellste Runde und Fahrer des
  Tages). Übernehmen geht erst, wenn nichts mehr orange ist – bis dahin heißt der Knopf **Orange Zeilen prüfen** und
  springt zur ersten. Platz 1 im farbigen Kasten und der fehlende Abstand beim Ersten sind kein Fall für Orange; ein Lauf
  ohne Punkte (etwa das Qualifying) übernimmt keine Punkte aus dem Bild. Wie das Bild
  aufgebaut ist, sagt die **Vorlage für Ergebnis-Bilder** an der Spur (eine Saison kann abweichen): Standard für
  Rennligen ist „Rennliga-Ergebnis (dunkel)“, **Aus** schaltet das Auslesen ab.
- **Original-Bilder:** Unten im Blatt belegen Screenshots oder Fotos des Veranstalters das Ergebnis. **Bild
  hinzufügen** (am Handy Kamera oder Galerie, mehrere auf einmal), ein Bild in den Kasten **ziehen** oder mit **Strg+V**
  einfügen, solange der Kasten den Fokus hat (ohne Bild auslesen nimmt der Kasten Strg+V im ganzen Blatt). Je Bild:
  **Art** (Qualifying, Sprint, Rennen, Scoreboard mit **Map**-Nummer, Tabelle, Sonstiges), optional die **Quelle beim
  Veranstalter** (nur `https://…`) und **Öffentlich / Nur Verwaltung** (Vorgabe öffentlich). Darunter steht, ob das
  Bild öffentlich zu sehen ist – oder warum nicht: nur Verwaltung, Entwurf, Ergebnis noch nicht veröffentlicht, Termin
  archiviert oder ein **ausgeblendeter Name** (das Bild zeigte ihn sonst doch): beim Ergebnis eines Laufs zählt sein
  Blatt, bei **Tabelle**, **Scoreboard** und **Sonstiges** die ganze Saison – sie bleiben intern, sobald in der Saison ein
  Name ausgeblendet ist. Gespeichert wird ohne
  Ortsangaben und Kameradaten. Ein Bild aus **Bild auslesen** steht oben mit „wird beim Übernehmen … angehängt“: erst
  beim Speichern des Ergebnisses kommt es dazu (Art nach dem Lauf, änderbar); **Nicht anhängen** lässt es weg.
  **Captains** dürfen Bilder beitragen – sie sind Entwürfe und gehen mit dem Ergebnis hinaus, wenn es veröffentlicht oder
  freigegeben wird; ein Captain ändert nur eigene Entwürfe. Der **Vorstand** gibt einen Entwurf auch einzeln frei
  (**Freigeben**) und **löscht** nach Rückfrage (steht im Adminprotokoll). Ein verschobener Termin behält seine Bilder,
  Archivieren löscht keines. Die **Mediathek** zählt die Bilder unter den Kennzahlen mit.

<table>
<tr>
<td><img src="../assets/serien/serien-originale-ergebnisblatt.png" alt="Ergebnisblatt: Kasten Original-Bilder mit einem gelesenen Bild, das beim Übernehmen angehängt wird, und drei Bildern mit Art, Map, Quelle und Öffentlich oder Nur Verwaltung" width="460"></td>
<td><img src="../assets/serien/serien-originale-ergebnisblatt-handy.png" alt="Dasselbe am Handy" width="220"></td>
</tr>
</table>

<table>
<tr>
<td><img src="../assets/serien/serien-ergebnis-bild.png" alt="Ergebnis-Blatt nach Bild auslesen: Übersicht Aus dem Bild gelesen mit Strecke, schnellster Rennrunde und Fahrer des Tages, darunter orange markierte Felder mit dem Gelesenen und Passt so" width="420"></td>
<td><img src="../assets/serien/serien-ergebnis-bild-handy.png" alt="Dasselbe am Handy mit vergrößertem Bild zum Vergleichen" width="200"></td>
<td><img src="../assets/serien/serien-spur-vorlage-bild.png" alt="Spur bearbeiten mit dem Feld Vorlage für Ergebnis-Bilder" width="200"></td>
</tr>
<tr>
<td><img src="../assets/serien/serien-bild-wie-in-saison.png" alt="Orange markierte Zeilen aus dem Bild: Name und Team mit dem Hinweis wie in Saison 1/2025, eine Startnummer mit bisher 15" width="200"></td>
<td><img src="../assets/serien/serien-bild-gelernt.png" alt="Teilnehmer bearbeiten am Handy: unter der Zuordnung Aus Bildern gelernt mit zwei Schreibweisen zum Entfernen" width="200"></td>
<td></td>
</tr>
</table>

**Vorschau** lässt den Server prüfen und rechnen, gespeichert wird dabei nichts. Fehler und Hinweise (orange, Fehler kräftiger)
stehen direkt an der Zeile, dazu die Punkte je Zeile, die erkannten **Vereinsleute**, **unbekannte Namen** und der
**Stand nach diesem Termin** mit Bewegung (Pfeile) und der Linie der **Finalgrenze**; wer neu im Finale ist oder
herausfällt, steht darunter. Fehler halten das Übernehmen auf, Hinweise nicht. Sobald ihr etwas ändert, muss die
Vorschau neu prüfen.

<table>
<tr>
<td><img src="../assets/serien/serien-ergebnis-eintragen.png" alt="Blatt Ergebnis eintragen mit drei Zeilen, Marken, einem Hinweis an der Zeile und unbekanntem Namen" width="420"></td>
<td><img src="../assets/serien/serien-ergebnis-vorschau.png" alt="Vorschau mit dem Stand nach dem Termin und der Linie der Finalgrenze" width="420"></td>
</tr>
<tr>
<td><img src="../assets/serien/serien-ergebnis-rennergebnis.png" alt="Ergebnisblatt am Handy: eingefügte Liste mit Startnummer, Startplatz, Zeit und Abstand" width="200"></td>
<td><img src="../assets/serien/serien-ergebnis-schnellste-runde.png" alt="Felder Schnellste Runde mit Rundenzeit und Fahrer des Tages unter der Liste" width="420"></td>
</tr>
</table>

**Übernehmen:** Der Vorstand (und ein Captain mit Recht zum Veröffentlichen) sieht **Veröffentlichen** und **Nur als
Entwurf**; sonst heißt der Knopf **Als Entwurf speichern**. Ist das Ergebnis schon veröffentlicht und darf der Captain
nicht veröffentlichen, wird seine Änderung ein **Entwurf daneben** – das veröffentlichte Ergebnis bleibt sichtbar. Der
Vorstand sieht ihn oben im Blatt und kann ihn **Freigeben** oder **Verwerfen**; einen gespeicherten Entwurf
veröffentlicht er mit **Gespeicherten Entwurf veröffentlichen**. Unbekannte Namen werden beim Übernehmen als offene
Teilnehmer angelegt; beim Vorstand öffnet sich danach gleich **Unbekannte Namen** zum Zuordnen (Vorschläge sieht nur
er, Captains sehen nur „neu“). Hat inzwischen jemand anderes gespeichert, sagt das Blatt es: **Neu laden** holt den
aktuellen Stand, eure Eingaben bleiben stehen, und die Vorschau prüft neu. Jede Änderung steht im Adminprotokoll.

### 3.10 Navigation (Menü der Website)

**Admin → Content → Navigation** (`/admin/nav`). Je Menüpunkt: **Name**, **Sichtbar/Versteckt** und die Pfeile für die
Reihenfolge; ein Menü mit Unterpunkten klappt ihr auf und ordnet die Unterpunkte genauso. **Speichern** übernimmt alles,
**Verwerfen** holt den gespeicherten Stand, **Zurücksetzen** (mit Rückfrage) stellt das Menü wie in der Vorgabe her.

- Jeder Menüpunkt braucht einen **Namen** – mit einem leeren Feld lässt sich nicht speichern.
- **Liga** steht unter eSports: umbenennen, verschieben und ausblenden wie jeder Unterpunkt. Auf der Website erscheint sie nur,
  solange eine Season sichtbar ist.
- **Community** darf anders heißen – die Zahl der ungelesenen Chats bleibt daran. Eine „Übersicht“ gibt es darunter nicht
  mehr (#1270): Chats, Teams, Spieler, Jahreswertung, Erfolge und Server tragen oben dieselbe Reiterleiste wie der Tab in der
  App. `/community` öffnet den ersten Reiter – angemeldet die Chats, als Gast die Teams. Ein gespeichertes Menü verliert die
  „Übersicht“ von selbst.
- Der erste Punkt heißt **Start** (früher „Home“) – ebenso in der Leiste unten am Handy und in den Brotkrumen. In der App
  heißt der Tab weiter „Home“.
- Versteckt heißt: nicht im Menü. Die Seiten selbst bleiben erreichbar. Eigene Menüpunkte gibt es bewusst nicht; jede Seite hat
  ihren festen Platz.

---

## 4. Wenn etwas nicht klappt

| Fehlerbild | Ursache | Lösung |
| --- | --- | --- |
| Beitrag ist gespeichert, aber nicht zu sehen | Noch **Entwurf**, **Geplant** mit Termin in der Zukunft, zurückgezogen oder Sichtbarkeit zu eng | Unter **Wann erscheint der Beitrag?** und Sichtbarkeit prüfen; **Vorschau ansehen** zeigt das Band „Noch nicht öffentlich“ |
| Ich sehe meinen Entwurf nicht in der News-Liste der Website | Gewollt: öffentliche Listen zeigen allen dasselbe | **Vorschau** in Admin → Content → News |
| „Der Termin liegt in der Vergangenheit“ | Bei **Geplant** ist der Termin schon vorbei | **Jetzt veröffentlichen** wählen oder einen späteren Termin |
| Newsletter ging nicht hinaus | Entwurf oder **Nur intern**, oder keine Abonnenten | Veröffentlichen, Kasten **Verteilen** ansehen |
| „Newsletter ein zweites Mal senden?“ erscheint nicht für dich | Das dürfen nur Redaktion und System | Dort fragen |
| Löschen gibt es nicht, nur **Zurückziehen** | Der Beitrag war schon öffentlich; Links aus Newsletter und Discord zeigen auf ihn | **Zurückziehen** – Besucher sehen einen Hinweis |
| Kein Bild beim Teilen | Kein Bild gesetzt | **Bild** wählen |
| Video-Player zeigt nichts | Besucher haben externen Medien nicht zugestimmt | Gewollt |
| Admin → Galerie zeigt nur Einsendungen | Du hast nur die Vereinsverwaltung | Gewollt, Alben pflegt die Redaktion |
| **Freigeben** ist grau | Die Bildprüfung läuft noch | Warten |
| Mitglied sieht „Fotos einsenden“ nicht | Außerhalb des Zeitfensters (bis sieben Tage nach dem Event), kein Mitglied, oder Album nicht an ein Event gehängt | Verknüpftes Event und Datum prüfen |
| „Fotos sind da“ kam nicht | Album nicht veröffentlicht, oder noch Fotos in den letzten zehn Minuten dazugekommen | Veröffentlichen und kurz warten |
| Bild ist plötzlich weg („Verweise ins Leere“) | Die Datei wurde gelöscht | Medien → Medien-Prüfung, neues Bild wählen |
| „Die Datei ist zu groß“ beim Hochladen | Über der Grenze, die das Bildfeld anzeigt | Kleinere Datei wählen; die Grenze stellt der Betreiber ein ([Betrieb](../BETRIEB.md)) |
| Eine Datei fehlt in „Ungenutzte löschen“ | Sie ist jünger als 24 Stunden, von einem Mitglied, ohne Upload-Eintrag oder ein Kamera-Original | Einzeln im Blatt der Datei löschen |
| Upload scheitert („zu groß oder Reverse Proxy blockiert“) | Datei über dem Limit | Verkleinern; Limit steht an der Auswahl |
| Sponsor ist angelegt, aber nicht zu sehen | Status nicht aktiv, Laufzeit abgelaufen oder keine Platzierung | Vorschau „Ausspielung“ am Sponsor |
| Sponsor-Felder lassen sich nicht ändern | Dolibarr führt sie | In Dolibarr ändern |
| Partner zeigt „x online“ nicht | Das Widget ist im Discord des Partners aus | Partner bitten, es einzuschalten |
| Seite „Über uns“ zeigt keine Zahl | Zähler mit null bleiben weg | Gewollt |
| `/references/series/…` zeigt „Hier ist kein Rudel“ | Saison oder Spur archiviert, Adresse falsch, oder die Sichtbarkeit ist enger (etwa „Nur Mitglieder“) | Sichtbarkeit und Status prüfen |
| Termin steht auf **Ergebnis fehlt**, fand aber nie statt | Nicht abgesagt | **Absagen** – dann fehlt er nicht mehr |
| Termin wurde gefahren, zählt aber laut Veranstalter nicht | Kein Grund „ohne Wertung“ gesetzt | Termin → **Ohne Wertung – Grund** (etwa zu wenig Fahrer) |
| Fahrer liegt genau 5 Punkte über der offiziellen Tabelle (orange Abweichung) | Abzug des Veranstalters ohne Rennergebnis | Seite der Saison → **Anpassungen** → −5 mit Grund |
| Teamwertung weicht von der offiziellen ab, obwohl die Fahrer stimmen | Andere Zählweise bei Teamwechseln | Regeln → **Teamwertung bei Wechseln**, oder im Ergebnisblatt **Teamwertung laut Veranstalter** einfügen |
| Ergebnis-Blatt meldet „inzwischen geändert“ | Jemand anderes hat das Ergebnis gespeichert | **Neu laden**, Vorschau prüfen, dann übernehmen |
| Captain-Änderung ist nicht öffentlich | Das Ergebnis war veröffentlicht – die Änderung ist ein Entwurf daneben | Vorstand: im Blatt **Freigeben** |
| Rennliga ohne Vereins-Garage | Kein Teilnehmer ist als Mitglied zugeordnet, und die Saison hat kein eigenes Team | **Unbekannte Namen** → **Bestätigen**, oder das eigene Team der Saison eintragen |
| Rennliga ohne Teamwertung | Teamwertung in den Regeln der Saison aus | Saison bearbeiten → Teamwertung einschalten |
| Kein Knopf **Bild auslesen** | Für die Art gibt es keine Vorlage (Turnierserie) oder sie steht auf **Aus** | Spur oder Saison bearbeiten → **Vorlage für Ergebnis-Bilder** |
| „Texterkennung gerade nicht verfügbar“ | Dem Server fehlt Tesseract (altes Image) | Server mit `update.sh` aktualisieren; bis dahin **Liste einfügen** |
| Viele Zeilen orange | Bild unscharf, klein oder abfotografiert | Screenshot statt Foto, ganzes Ergebnis ohne Zoom; sonst orange Felder nach dem Bild korrigieren |
| „Das Bild sieht nicht nach einem Rennergebnis aus“ | Eingefügt wurde die Saisontabelle oder der Kalender (keine Zeiten) | Das Ergebnis dieses Termins einfügen |
| Original-Bild öffentlich nicht zu sehen | Nur Verwaltung, Entwurf, Ergebnis nicht veröffentlicht oder ein Name im Ergebnis ausgeblendet | Im Ergebnisblatt unter **Original-Bilder** steht der Grund – umstellen, **Freigeben** oder Ergebnis veröffentlichen |
| Captain-Bild bleibt Entwurf | Das Ergebnis war schon veröffentlicht, das Bild kam danach | Vorstand: im Blatt beim Bild **Freigeben** |
| Gelesenes Bild fehlt bei den Originalen | **Nicht anhängen** gewählt oder das Anhängen scheiterte (Meldung nach dem Speichern) | Unter **Original-Bilder** neu hinzufügen |

---

## 5. Häufige Fragen

**Kann die Turnierleitung News schreiben?**
Nein, das ist die Redaktion.

**Kann ich eine Serie löschen?**
Nein – Spur und Saison werden archiviert und lassen sich zurückholen. So gehen Termine, Ergebnisse und Tabellen nie verloren.

**Wo stelle ich ein, dass eine News nur Mitglieder sehen?**
Im Beitrag unter **Sichtbarkeit**: **Nur Vereinsmitglieder**.

**Wie verschicke ich eine News als Newsletter?**
Beim Veröffentlichen geht er von selbst hinaus; sonst im Kasten **Verteilen** mit **Jetzt senden**.

**Kann ich ein Foto nachträglich entfernen?**
Im Album das Medium löschen: Es verschwindet aus dem Album, die Datei bleibt. In den Medien gibt es **Löschen** für die Datei selbst.

**Wo steht das Vereinsfoto?**
Admin → Verein → Über uns, Abschnitt Vereinsfoto.

**Wie viele Fotos darf ein Mitglied einsenden?**
20 je Album.

**Was ist die „Mediathek“?**
Die Seite **Admin → Content → Medien**.
