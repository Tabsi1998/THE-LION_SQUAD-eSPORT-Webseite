# Mediadaten-Blatt für Sponsoren-Gespräche (#1956)

Vorgabe vom Design für ein Blatt mit den Zahlen des Vereins, das sich selbst aktuell hält: als Seite in der
Verwaltung mit Vorschau und als PDF im gemeinsamen PDF-Stil ([PDF-Stil](pdf-stil.md), Muster **Bericht**). Die
Musterseiten zeichnet `scripts/make_mediadaten_samples.py`, alle Zahlen darin sind erfunden.

**Umsetzung:** Zahlen und Regeln in `backend/services/mediadaten.py`, das PDF in `pdf_service.pdf_mediadaten`, die API in
`backend/routes/mediadaten_routes.py` (`/api/admin/mediadaten`, Bereich Vereinsverwaltung oder Redaktion), die Seite
`/admin/mediadaten`. Bedienung: [Handbuch Verwaltung 3.12](../handbuch/admin.md#312-mediadaten-ein-blatt-für-gespräche-mit-neuen-sponsoren).
Stand der Umsetzung:

- Im PDF ist die Schrift die Bildschirm-Schrift des Stils (Helvetica). Rajdhani und Asap gibt es nur für Druck-PDFs.
- **Website-Aufrufe** fehlen, bis die Statistik sie sammelt (Teil 2 von #3090). Die Zeile kommt dann in `document()` dazu.
- **Öffentlicher Link mit Ablaufdatum:** `backend/services/mediadaten_link.py`. Höchstens ein Link, 1 bis 90 Tage gültig
  (Vorgabe 30), ein neuer ersetzt den alten, „Zurückziehen“ beendet ihn. Gespeichert wird nur der SHA-256-Hash des
  Schlüssels und der gewählte Zeitraum als feste Tage, auch bei „Dieses Jahr“ (`settings`, `id = "mediadaten_link"`) – der
  Link springt zum Jahreswechsel nicht auf ein neues, fast leeres Jahr. Die Zahlen darin rechnet das Blatt beim Öffnen
  neu. Adresse `/api/mediadaten/blatt.pdf?key=…`: nur das PDF, ohne Anmeldung, ohne Cookies, `no-store`, `no-referrer`
  (auch in der Map `$tls_referrer_policy` von nginx), `noindex`; unbekannt, abgelaufen und zurückgezogen sehen gleich aus
  (404). Den Schlüssel `key` schreibt nginx in kein Zugriffsprotokoll, `log_safe` kürzt ihn auf `***`.
- **Teilnehmer vor Ort** zählt Check-ins bei Events samt Begleitpersonen; **Erfolge** zählen Platzierungen der öffentlichen
  Referenzen (Ehrentafel) im Zeitraum.

```bash
python scripts/make_mediadaten_samples.py   # schreibt die PNGs nach docs/assets/mediadaten/
```

**Nur Auskunft.** Vorgabe von Fabian: keine Pakete, keine Preise, kein Geld, kein Angebot. Damit entfallen aus dem
Issue die Punkte „Sponsoren-Pakete aus ‚Sponsor werden‘“ und der Schalter mit dem Link auf „Sponsor werden“. Das
Blatt zeigt, was der Verein ist und wie viele Menschen er erreicht – das Gespräch über Leistungen und Geld führt der
Vorstand, nicht das Blatt.

## Musterseiten

| Volle Fassung | Wenige Daten |
|---|---|
| ![Mediadaten voll](../assets/mediadaten/mediadaten-voll.png) | ![Mediadaten mit wenigen Daten](../assets/mediadaten/mediadaten-wenig.png) |

Die rechte Seite zeigt die Regel „leere Werte erscheinen nicht“: ohne Discord, ohne Social, nur ein Jahr (kein
Diagramm), keine Erfolge. Das Blatt wird kürzer, nicht löchrig.

## Aufbau (A4 hoch, eine Seite)

Kopf, Fuß und Farben wie in [PDF-Stil](pdf-stil.md). Dokumentart im Kopf: `MEDIADATEN`.
**Kein Sponsorenband** – das Blatt geht an neue Partner, bestehende Sponsoren stehen nicht ungefragt darauf.

| Nr. | Block | Ausführung | Fällt weg, wenn |
|---|---|---|---|
| 1 | Titelblock | Kicker `MEDIADATEN · STAND <Datum>`, Titel `THE LION SQUAD - eSPORTS in Zahlen`, Meta `Zeitraum … · nur Summen, gerundet, keine Personen` | nie |
| 2 | Kurztext | Asap 10 pt, höchstens 3 Zeilen, aus den Einstellungen (Feld „Kurzbeschreibung für Mediadaten“) | Feld leer |
| 3 | Kennzahlen | 3 oder 4 Kacheln je Reihe (Bericht-Kachel, 27 mm hoch), Zeile darunter mit Stichtag oder Zeitraum. Reihenfolge: Mitglieder, Discord-Community, Events und Turniere, Teilnehmer vor Ort | Wert fehlt oder ist 0 – die Kachel fehlt; die übrigen werden breiter |
| 4 | Reichweite | Tabelle `KANAL · WAS GEZÄHLT WIRD · WERT`, Zeilen 6,6 mm (etwas enger als Listen), Wert als Text „über 48.000“ | Zeile ohne Wert fehlt; ohne jede Zeile fällt der ganze Abschnitt weg |
| 5 | Events und Turniere je Jahr | linke Spalte, Balken Türkis, Zahl darüber, darunter Jahr und Teilnehmer (`1.000+ Teiln.`), höchstens die letzten 5 Jahre | weniger als 2 Jahre mit Werten |
| 6 | Gespielt wird | rechte Spalte, Spiele als Wort-Marken (Linie, kein Spiel-Logo), höchstens 10 | keine Spiele |
| 7 | Erfolge | rechte Spalte unter den Spielen, höchstens 3 Zeilen, nur Summen („12 Podestplätze bei externen Turnieren“) | keine Einträge |
| 8 | So entstehen die Zahlen | Hinweis-Kasten, fester Text (siehe Muster) | nie |
| 9 | Kontakt | Funktion (nicht Name), Mail aus den Einstellungen, `lionsquad.at`, optional QR auf die Startseite (22 mm) | Mail fehlt: nur `lionsquad.at` |

Gibt es keinen Diagramm-Block, rücken Spiele nach links und Erfolge nach rechts. Blöcke 8 und 9 stehen fest über dem
Fuß (Oberkante 44 mm).

**Eine Seite, nie abgeschnitten.** Reicht der Platz nicht, fallen Blöcke in dieser Reihenfolge weg: erst Erfolge,
dann das Diagramm, dann Spiele über die erste Zeile hinaus. Kennzahlen, Reichweite und Kontakt bleiben immer. Das
Musterskript prüft den Abstand zum Hinweis-Kasten mit einem `assert`; die Umsetzung braucht denselben Test.

## Zahlen und Quellen

Nur, was die Website schon misst. Neue Messungen gehören nicht in dieses Issue.

| Wert | Quelle (Stand Dezember 2026) | Art |
|---|---|---|
| Mitglieder | eigene Zahlen der Statistik (#3118): aktive und Ehrenmitglieder | Stichtag |
| Discord-Community | Mitgliederzahl vom Bot | Stichtag |
| Events und Turniere | öffentliche Turniere und Events ohne Liga-Staffeln, wie im Sponsoring-Bericht (#3125) | Zeitraum, je Jahr |
| Teilnehmer vor Ort | Check-ins bei Events | Zeitraum, je Jahr |
| Website | Seitenaufrufe ohne Cookies – erst, wenn die Statistik sie sammelt (Teil 2 von #3090) | Zeitraum |
| Google-Suche | Einblendungen aus der Search Console, `stats_daily` (#3118) | Zeitraum, „erfasst seit …“ wenn die Messung im Zeitraum beginnt |
| Sponsorenflächen | Summe aller Logo-Einblendungen auf Website und TV aus den Tageszählern von #1955 – **über alle Sponsoren, keine einzelnen** | Zeitraum |
| TV bei Events | Sichtminuten auf den Vereins-Bildschirmen (#1955) | Zeitraum |
| LionsAPP | Geräte mit Benachrichtigungen (#3118) | Stichtag (frühere Zeiträume gibt es nicht) |
| Stream, Social | von Hand gepflegt: Kanalname, Follower, Datum der Eingabe | Stichtag der Eingabe |
| Spiele | Spiele der Turniere im Zeitraum | Zeitraum |
| Erfolge | Ehrentafel, nur gezählt (Podestplätze, Titel), ohne Namen | Zeitraum |

Kanäle stehen nur als Wort da, **keine fremden Logos** (Plattformen, Spiele). Social-Werte, die älter als 90 Tage
sind, erscheinen nicht – eine alte Zahl wirkt wie eine falsche.

## Runden

Das Blatt zeigt keine scheinbar genauen Zahlen. Es wird immer **abgerundet**, nie aufgerundet:

| Wert | Schritt | Kachel | Text |
|---|---|---|---|
| unter 100 | genau | `37` | `37` |
| 100 bis 999 | 50 | `100+` (bei 138) | `über 100` |
| 1.000 bis 9.999 | 500 | `1.000+` (bei 1.284) | `über 1.000` |
| 10.000 bis 99.999 | 1.000 | `48.000+` | `über 48.000` |
| ab 100.000 | 10.000 | `210.000+` | `über 210.000` |

Trifft der Wert den Schritt genau (1.000), steht er ohne „+“ und ohne „über“. Vorlage: `rounded()` im Musterskript.
Tausender mit Punkt, Zahlen in Rajdhani.

## Seite in der Verwaltung

Gleiche Bausteine wie der Sponsoring-Bericht, kein eigenes Layout:

- **Zeitraum:** dieses Jahr (Vorgabe), letztes Jahr, letzte 12 Monate oder frei.
- **Schalter je Wert** (Kennzahl, Reichweite-Zeile, Diagramm, Spiele, Erfolge, QR). Gespeichert wird nur die Auswahl,
  keine Zahl – das Blatt rechnet bei jedem Abruf neu.
- **Social von Hand:** Liste mit Kanal (freier Text), Follower, Datum. Kein Abruf bei fremden Diensten.
- **Vorschau** rechts (Desktop) bzw. unter den Schaltern (Handy) als gerenderte erste Seite, daneben „PDF laden“.
  Abnahme bei 1440 und 390 px ohne seitliches Scrollen.
- **Öffentlicher Link (optional):** Link mit Ablaufdatum (Vorgabe 30 Tage), zeigt nur das PDF, ohne Anmeldung,
  ohne Cookies. Kann jederzeit zurückgezogen werden.

## Grundsätze

- Nur Summen, keine Personen, keine einzelnen Sponsoren.
- Keine Cookies, keine Kennung, kein fremder Dienst beim Abruf.
- Keine Pakete, Preise, Beträge oder Angebote – auch nicht als Link.
- Testdaten nur mit erfundenen Werten und Namen (Repository ist öffentlich).

## Abnahme

- PDF auf A4, eine Seite, nichts abgeschnitten – auch mit allen Werten und langen Kanal- oder Spielnamen.
- Werte ohne Daten oder mit 0 erscheinen nicht, auch nicht als „0“ oder „–“.
- PDF-Text enthält kein `€`, kein „Paket“, kein „Preis“ (Test wie bei „Nur Auskunft“ in #3125).
- Vorschau in der Verwaltung bei 1440 und 390 px.
