# Serien: Ergebnisse eintragen – API (#1744)

Vertrag zwischen Server (P5a) und Oberfläche (P5b) zum Eintragen eines Ergebnisblatts einer externen Serie. Die
vollständige Beschreibung mit allen Feldern steht im Docstring von `backend/routes/reference_result_routes.py`, die
Zuordnung und Plausibilität in `backend/services/series_results.py`. Der Text-Parser zum Einfügen einer Liste
(„1. Name“, „Name;Platz“ …) gehört ins Web (`lib/resultPaste.js`) – der Server nimmt nur strukturierte Zeilen.

Pfad: `/api/reference-series/admin/series/{series_id}/rounds/{round_id}/results`. Rechte: Vorstand (Bereich
Redaktion) und gültige Captains dieser Saison ([Rollen](../ROLLEN.md)); ein Termin einer anderen Saison antwortet 404.

| Aufruf | Zweck | Antwort |
| --- | --- | --- |
| `GET …/results` | Ausgangsstand: Termin, Serie (Art, eigenes Team, Regeln), `access`, `version`, Blatt samt `pending_draft`, `target`, Teilnehmer zur Auswahl | 200 |
| `POST …/results/preview` | Prüfen und rechnen, **ändert nichts** | Fehler, Warnungen, Zeilen mit Punkten, unbekannte Namen, erkannte Vereinsmitglieder, Zwischenstand mit Bewegung, Finalgrenze |
| `PUT …/results` | Übernehmen mit `status` und `expected_version` | 200; 409 bei veraltetem Stand; 422 mit Fehlern; 403 beim Veröffentlichen ohne Recht |
| `POST …/results/approve` | Vorstand: Entwurf daneben (oder Blatt im Entwurf) veröffentlichen | 200; 409 ohne Entwurf oder bei veraltetem Stand |
| `POST …/results/discard` | Vorstand: Entwurf daneben verwerfen | 200; 409 ohne Entwurf oder bei veraltetem Stand |
| `GET …/results/image` | Ob ein Ergebnis-Bild gelesen werden kann und mit welcher Vorlage (#1756) | `{template, available, max_mb, formats}` |
| `POST …/results/image` | Ergebnis-Bild lesen (Body = das Bild), **speichert nichts** | Zeilen mit unsicheren Feldern, Kopf des Bilds; 409 ohne Vorlage, 413/400 bei Größe oder Format, 422 ohne Tabelle oder ohne Zeiten (Saisontabelle, Kalender) und bei mehr als 500 Zeilen, 429 Rate-Limit, 503 ohne Tesseract |

**Captains** sehen nur, wer in der Saison bekannt ist und wer neu (`rows[].match`, `is_new`) – keine Zuordnung, keinen
Alias, keine Vereinsmitgliedschaft. Diese Felder bekommt nur der Vorstand: `participants[].is_club_member` und
`.link_status` (GET), `rows[].is_club_member`, `unknown_names[].auto_assigned`, `.alias`, `.suggestions`,
`club_members` und `is_club_member` in den Ständen (Vorschau), `created_participants[].link` und `.link_status` (PUT).

## Zeilen

Eine Zeile nennt den Teilnehmer über `participant_id`, `name` (wie beim Veranstalter) oder `start_number`; dazu
`place`, `team` (Team in diesem Rennen), `points` mit `points_source` (`scheme`, `organizer`, `manual`), `marks`
(`dnf`, `dns`, `dsq`, `fastest_lap`, `pole`), `penalty_points` und optional `official_total` (offizieller Gesamtstand
nach der Runde), dazu `official_team_totals`. Die Felder der Team-Liga (`matches`, `official_table`) nimmt der Server seit
#2025 (Teil 3) nicht mehr an; gespeicherte Blätter alter Team-Ligen behalten sie.

**Rennergebnis (#1927)** – alles optional, genau die Felder der Texterkennung (#1756): je Zeile `start_number`, `grid`
(Startplatz), `time` (Rennzeit) und `gap` (Abstand, Text wie „+5.204“ oder „+1 Runde“) sowie `dnf: true` (wird zur
Marke `dnf`); je Rennen `fastest_lap: {name | participant_id | start_number, time}` und `driver_of_the_day` (Name als
Text oder wie eine Zeile). Schnellste Runde und Fahrer des Tages müssen in der Liste stehen (sonst die Fehler
`fastest_lap_not_in_list`, `driver_of_the_day_not_in_list`); die schnellste Runde setzt die Marke an ihrer Zeile (ein
Bonus zählt), eine Zeit ohne Namen gehört zur markierten Zeile, zwei Markierungen ergeben die Warnung
`fastest_lap_twice`. Gespeichert wird im Blatt `fastest_lap: {participant_id, time}` und `driver_of_the_day`
(Kennung); in den Ständen tragen die Ergebnisse je Rennen `start_number`, `grid`, `time`, `gap`, `fastest_lap_time`
und `driver_of_the_day` – nur, wo angegeben. Dazu je Zeile `penalty_seconds` (Zeitstrafe 0–3600 s, #1950) – nur zur
Anzeige in der Ergebnistabelle der Runde, es ändert keine Punkte.

**Ergebnistabelle je Runde (#1950):** `GET /api/reference-series/public/<spur>/<saison>/rounds/<nr>` (nur Rennliga,
Sichtbarkeit wie die Serienseite, `routes/reference_round_page_routes.py`, Aufbau in `services/round_page.py`) liefert
`round` (Nummer, Gesamtzahl, Kürzel, Ort, Land, Tag), `previous`/`next`, `sessions` (je Lauf `key` für `?lauf=`,
`label`, `kind`, `state`, `columns` – nur Spalten mit Werten –, `rows`, `pole`, `best_club`, `originals` – die
öffentlichen Original-Bilder des Laufs, #1933), `main` (Hauptrennen), `summary` (`winner`, `pole`, `fastest_lap`, `driver_of_the_day` als Kennung) und
`club_drivers` (wer außerhalb der Tabelle mit Namen stehen darf). Eine Zeile: `key`, `place`, `status`
(`finished`/`dnf`/`dns`/`dsq`), Name nach den Regeln der Serienseite (ausgeblendet ohne Startnummer), `team`,
`team_color`, `own`, `grid` (aus dem Blatt, sonst wie gerechnet aus Qualifying bzw. umgekehrter Wertung), `gained`,
`time`, `gap`, `penalty_seconds`, `points` (aus dem Stand, nur bei zählenden Läufen), `marks`, `fastest_lap(_time)`,
`driver_of_the_day`. `GET …/statistics` zählt je Fahrer und Team Siege, Podien, Poles (je Runde einmal), schnellste
Runden, Fahrer des Tages, Ausfälle, Ø Start, Ø Ziel und gutgemachte Plätze (`services/season_statistics.py`);
`metrics` nennt nur Kennzahlen, die vorkommen. **Teamfarben:** `GET/PUT /api/reference-series/admin/series/<id>/team-colors`
(Vorstand; `{colors: {Team: "#rrggbb" | null}}`, gespeichert als `reference_series.team_colors`) und
`POST …/team-colors/suggestions` (Vorstand und Captains; der Vorschlag aus dem Ergebnis-Bild,
`team_color_suggestions`).

**Team-Liga (#1931)** – wird ausgebaut (#2025). Teil 1: keine neue Team-Liga mehr - weder als Spur, als Wechsel der
Art, als Saison einer bestehenden Team-Liga noch über die Bündelung (422, `series_kinds.check_new_kind`); bestehende
blieben bis Teil 3 lesbar und bearbeitbar. Vor jedem weiteren Schritt liegt alles unverändert in `team_league_backups`
(Startmigration 26, `services/team_league_backup.py`: Spuren, Saisons, Termine, Blätter samt Revisionen, Originale,
Teilnehmer, Stände, Saison-Team, zugehörige Referenzen und Bündelungen; Protokoll `team_league.backup`). Tests, die
eine alte Team-Liga brauchen, legen sie direkt in der Datenbank an (seit Teil 3 gibt es keinen Marker mehr).
Gesichert werden Dokumente samt Map-Pools der Saisons, keine Dateien: wer später Originale entfernt, behält ihre Logos
und Ergebnis-Bilder.
Teil 2: Startmigration 27 (`services/team_league_convert.py`) sichert noch einmal (jetzt auch die Namens-Zuordnungen
der Teilnehmer) und macht aus jeder Team-Liga-Saison genau eine Referenz: eine vorhandene Saison-Referenz bleibt, eine
abgeschlossene bzw. abgebrochene Saison mit Tabelle wird wie beim Saisonabschluss geschlossen, eine Referenz der Saison
wird übernommen, sonst entsteht eine neue (laufende bzw. geplante Saison: Status wie die Saison, ohne Platz). Die Saison
merkt sich die Referenz (`converted_reference_id`), die Spur wird archiviert, gelöscht wird nichts (Protokoll
`team_league.converted`). Alte Adressen - Serienseite, alte Slugs, Rundenseite, Kalender, Teilen-Vorschau - antworten
mit 410 und `detail.moved_to` (`reference_round_routes.SeriesMoved`); das Web leitet weiter (`movedTarget`), nur wer
die Referenz sehen darf, sonst 404.

#### Team-Liga: was bleibt (Teil 6)

Der Ausbau ist mit Teil 6 abgeschlossen; ungenutzt entfernt sind `scoring_rules.league_table`/`match_points` und
`parseTablePaste` (Web). Bewusst **bleiben**: das Profil `team_league` in `series_kinds` (archivierte Spuren tragen die
Art, neu anlegen sperrt `RETIRED_KINDS`), die Team-Liga-Zweige in `season_close` (Migration 27 schließt auf einem Server,
der von einem älteren Stand aktualisiert, damit noch ab) und in `series_appearances` (Einsätze im Mitgliederprofil),
`team_league_backup`/`team_league_convert` samt Migration 26 und 27 sowie `ReferenceSeriesKind = "team_league"` im
Modell. Erst wenn kein Server mehr vor Migration 27 steht, können sie weg.

#### Team-Liga: Rückweg

Die Sicherung überschreibt nie (`team_league_backup.backup_team_league`): `doc` ist der erste Stand (Teil 1),
`before_conversion` der Stand unmittelbar vor der Umwandlung, einmal gesetzt - auch ein zweiter Lauf nach einem
Teilfehler ändert ihn nicht. Eine Saison gilt erst als umgewandelt, wenn ihre Referenz verknüpft, verschärft und
protokolliert ist (`converted_reference_id` als Letztes). Rückweg je Eintrag: `team_league_backup.restore_point(entry)`
- der Stand vor der Umwandlung, `None` für eine Referenz, die erst die Umwandlung angelegt hat
(`team_league_converted_from` an der Referenz; diese löschen). Dienst stoppen, je Eintrag in `team_league_backups` das
Dokument der Sammlung `collection` mit der Kennung `source_id` durch `restore_point` ersetzen, Referenzen mit
`team_league_converted_from` löschen. Nur zusammen mit dem Code-Rollback auf einen Stand vor Migration 27 - erst dann
den Eintrag `27` aus `schema_migrations` nehmen, sonst wandelt der nächste Start sofort wieder um. Ohne Eile oder bei Zweifel: den
Restore der Datenbank-Sicherung von `update.sh` (`PRE_UPDATE_BACKUP=true`, [BACKUP_RESTORE.md](../../BACKUP_RESTORE.md)).
Einsätze im Mitgliederprofil zählen auch nach der Umwandlung (die Spur ist archiviert, aber `converted_at` gesetzt);
war die Spur schon vorher von Hand archiviert (`converted_from_archived`), bleiben sie verborgen.

Teil 3 (Backend ausgebaut): Spiele, Maps samt Veto und Map-Auswahl, Aufstellung, „Tabelle laut Veranstalter“, Gegner,
Heim/Auswärts und Spieltag-Zeitraum im Kalender, der Block `team_league` der Serienseite (Tabelle, Spielplan, Bilanz,
Kader, Liga-Weg) und die Rechnung der Tabelle (`table`) sind weg - samt `team_league_page/maps/sheet/calendar.py`,
`team_names.py` und der Vorlage `team_league_3_1_0` (eine schon gespeicherte Vorlage bleibt in den Einstellungen).
Ein Zeitraum in der Terminliste („13.–15.06.“) wird zu seinem ersten Tag; ein gespeichertes `club_day_end` alter
Termine gilt weiter („heute“ bis zum letzten Tag, auch in „Läuft gerade“).
**Eingefroren:** Eine Saison, deren Spur noch die Art `team_league` hat oder die umgewandelt ist
(`reference_series.is_frozen_team_league`), ändert niemand mehr: `series_write` bzw. `series_locked` antworten mit 409
(`detail.message`, `detail.moved_to` = die Referenz), ebenso Original-Bilder (`refuse_frozen`). Erlaubt bleiben
Stammdaten, Archivieren, Abschluss, Sichtbarkeit, Bündeln und Nachträge aus Zuordnungen (`frozen_ok=True`).
Ältere Formulare und die heutige App schicken die Felder noch mit; der Server übergeht sie still. Daten bleiben:
`reference_series.recompute_standings` rechnet eine Saison mit gespeicherter Tabelle oder `converted_reference_id` nicht
mehr neu (`is_frozen_team_league`), damit ihr Endstand stehen bleibt. Weiter gelesen werden gespeicherte Blätter nur, wo
es Daten schützt oder Zahlen erhält: Einsätze im Mitgliederprofil (`series_appearances`), Teilnehmer in alten
Aufstellungen werden nicht als unbenutzt entfernt (`series_participants`), Map-Bilder alter Blätter zählen als verwendet
(`game_usage`), Saisonabschluss und Umwandlung lesen Tabelle und Aufstellungen (`season_close`, Migration 27). Sicherung,
Umwandlung, Weiterleitung und das Profil `team_league` (nur Name und Begriffe der archivierten Spuren) bleiben.

Teil 4 (Web ausgebaut): Die Serienseite zeigt keinen Team-Liga-Block mehr (`components/tls/series/TeamLeague.jsx` ist
weg, ihre Adressen leiten seit Teil 2 weiter). Im Ergebnisblatt fehlen Spiele, Maps, Aufstellung und „Tabelle laut
Veranstalter“ (`TeamLeagueEntry.jsx`, `lib/teamLeagueEntry.js`, `lib/teamLeagueMaps.js`, `lib/matchdayPaste.js`), im
Termin und in der Terminliste Gegner, Heim/Auswärts und Spieltag-Ende; `formToPayload` und `roundPayload` schicken diese
Felder nicht mehr. Der Kader (`SeriesRosterSection`) ist weg, die Regel-Felder einer Team-Liga zeigen nur einen Hinweis.
Die Verwaltungsseite einer eingefrorenen Saison (`isFrozenTeamLeague` in `lib/referenceSeries.js`, wie der Server)
zeigt einen Hinweis mit dem Weg zur Referenz statt Kalender, Teilnehmern, Ergebnissen, Saisontabelle und Anpassungen;
Stammdaten, Abschluss, Archiv, Captains und Map-Pool (mit Spiel der Spur) bleiben. „Team-Liga“ bleibt als Name der
Art für archivierte Spuren (`KIND_LABELS`, `RETIRED_KINDS`). `parseTablePaste` in `lib/resultPaste.js` und
`scoring_rules.league_table` im Server sind ungenutzt und gehen beim Aufräumen in Teil 6.

**Eigene Teams (#1926):** Die Serie hat `own_teams` (`[{name, aliases}]`, `team_name` = das erste). Ein Team aus der
Liste oder aus den Zeilen zählt als eigenes, wenn Name oder Alias ohne Groß/klein, Leer- und Satzzeichen
passt; die Stände führen es unter seinem Namen.

- **Punkte:** In einer Serie mit Punkteschlüssel zählt der Schlüssel. Nur `points_source: "manual"` (Haken „Punkte
  zählen statt Schlüssel“) überschreibt ihn mit dem eingetragenen Wert. `organizer` speichert den Wert des
  Veranstalters und vergleicht ihn nur – weicht er ab, kommt die Warnung `points_differ`, gezählt wird weiter der
  Schlüssel. In einer Serie „Punkte laut Veranstalter“ zählt der eingetragene Wert.

- **Zuordnen:** Name vor Startnummer – erst der volle Name, dann ohne Clan-Tag; bei mehreren Treffern entscheidet die
  Startnummer. Unbekannte Namen heißen in der Vorschau `neu:<Schlüssel>` und werden beim Übernehmen als offene
  Teilnehmer angelegt (Dialog „Unbekannte Namen“); ein bestätigter Alias ordnet sie sofort zu. Verwirft der Vorstand
  einen Entwurf daneben, gehen die Teilnehmer wieder, die nur dieser Entwurf angelegt hat – solange sie offen sind
  (keine Zuordnung, kein Alias) und in keinem anderen Blatt der Saison stehen. Beim Freigeben gilt dieselbe Regel für
  Teilnehmer, die nur ein ersetzter Entwurf angelegt hat. Gelöscht wird unter der Sperre der Saison (siehe unten);
  „offen und ohne Alias“ steht im Löschfilter selbst, weil die Zuordnung (#1743) ohne diese Sperre läuft.
- **Fehler** (halten das Übernehmen auf): Teilnehmer doppelt, unbekannte Kennung oder Startnummer, Name fehlt,
  unbrauchbar oder mehrdeutig, leeres Blatt, abgesagter oder archivierter Termin, schnellste Runde oder Fahrer des
  Tages nicht in der Liste.
- **Warnungen:** Platz doppelt, Lücke oder fehlend, Nichtstart mit Platz, Punkte passen nicht zum Schlüssel oder
  fehlen bei „laut Veranstalter“, Abweichung zum offiziellen Wert, Maps passen nicht zum Ergebnis, kein eigenes Team
  im Spiel, Team doppelt in der Tabelle, schnellste Runde mehrfach markiert, Termin in der Zukunft oder ohne Wertung.

## Runde mit Läufen (#1930)

Logik ohne Datenbank in `backend/services/race_weekend.py`, das Einfügen in `race_weekend_paste.py`, die Regel „ab
Runde X“ allgemein in `round_phases.py` (wiederverwendbar, etwa für Regeländerungen je Runde, #1960).

- **Termin:** `session` (Lauf, freier Text bis 30 Zeichen, leer = Rennen). Die Art (`session_kind`: `qualifying`,
  `sprint`, `race`) kommt aus dem Namen. Termine mit gleichem Kürzel (ohne Leerraum, Groß/klein egal) sind eine Runde –
  aber nur, wenn ein Termin einen Lauf hat oder die Serie einen Ablauf je Runde (`race_weekend.by_code`); sonst ist jeder
  Termin seine eigene Runde (alte Saisons mit zweimal „R1“ bleiben, wie sie sind; im Web `groupWeekends`).
  Der Kalender liefert je Termin `weekend` (Nummer der Runde in Kalender-Reihenfolge, abgesagte zählen mit, archivierte
  nicht), `session` und `session_kind` – Verwaltung, Serienseite und `/public/running` (`next.session`,
  `next.sessions`). „Shootout“ (Sprint-Qualifying) ist ein Qualifying ohne Pole (`race_weekend.is_main_qualifying`).
- **Wertung je Termin:** `counts` folgt der Vorgabe seines Laufs (`race_weekend.planned_config`, ein Qualifying ohne
  Punkte zählt nicht), solange `counts_manual` `false` ist – neue Termine ohne `counts` und die eingefügte Liste.
  `recompute_standings` gleicht sie nach jeder Änderung des Ablaufs an (`race_weekend.counts_updates`, erhöht
  `calendar_version`). `counts` am Termin (POST oder PATCH) setzt `counts_manual: true`, `PATCH {counts: null}` gibt die
  Wertung an die Vorgabe zurück. Termine ohne das Feld (vor #1930) bleiben unverändert.
- **Ablauf je Runde:** Serie `weekend = {formats: [{from_round, sessions: [{label, offset, counts, points, dnf,
  fastest_lap, grid}]}]}`. `points`: `series` (Schema der Saison = wie das Rennen), `none` oder Liste je Platz – ein
  Qualifying mit Liste zählt ohne Angabe von `counts`; `dnf`: `series`, `place` (Punkte nach Platz trotz DNF) oder `none`
  (0); `fastest_lap`: `null` (wie die Saison) oder Bonuspunkte; `grid`: `manual`, `qualifying`,
  `reverse_standings_before_round` (Fahrerwertung vor dem ersten Lauf der Runde; der alte Wert `reverse_standings` ist
  ein Alias dafür) oder `reverse_standings_after_previous_session` (Fahrerwertung nach dem Lauf davor, also samt Sprint
  derselben Runde). Eine Änderung rechnet neu und steht im Protokoll (`reference_series.weekend_change`). Die
  eingefügte Terminliste legt je Zeile ohne Lauf alle Läufe des gültigen Abschnitts an (`offset` in Minuten ab der
  Uhrzeit der Zeile, ohne Uhrzeit nur ganze Tage, ein negativer Versatz bleibt am Tag); `R1S`, `R1 Sprint`, `R1 Q` …
  nur diesen Lauf. Ein Lauf-Wort zählt nur vor einem Trenner, Tab, entferntem Datum (`race_weekend.GAP`) oder dem
  Zeilenende (`R1 Race of Champions` ist ein Titel). Eine Zeile ohne Kürzel mit mehreren Läufen bekommt ein freies
  (`R{n}`, sonst `Runde {n}`, `R{n}a` …). Doppelte Läufe einer Runde sind ein Fehler der Zeile. Die Antwort der
  Vorschau hat je Zeile `sessions` und `count` (Termine gesamt).
- **Rechnen** (`race_weekend.standings` statt `compute_standings`, gleiche Ausgabe): Punkte je Lauf über `round_rules`
  in `compute_standings`. Mit `units` (Termin → Runde, nur bei `by_code`) zählen Streichergebnisse, „beste N“,
  Aktivitätspunkte und `rounds_played` je Runde: gestrichen wird eine ganze Runde (Summe ihrer Läufe), `counted` und
  `dropped` nennen weiter Termine. Ein leerer Startplatz kommt aus dem Hauptqualifying derselben Runde (der Sprint aus
  dem Shootout, wenn es einen gibt) bzw. aus der umgekehrten Fahrerwertung nach `grid` (wer dort fehlt, bekommt
  keinen). Die Pole (`race_weekend.pole_holder`: der erste gültige Platz des Hauptqualifyings ohne DSQ/DNS – eine
  Marke `pole` auf einer anderen Zeile zählt nicht) zählt am ersten Rennen der Runde, das seinen Startplatz aus dem
  Hauptqualifying nimmt (sonst am Sprint) – nur, wenn das Qualifying nicht selbst zählt. In jedem Lauf mit Startplatz
  aus dem Hauptqualifying fällt eine Pole-Marke auf einer anderen Zeile weg, ohne gültigen Platz im Qualifying jede.
  Gespeichert wird davon nichts im Blatt; es
  steht nur im gerechneten Stand. Ein Rennen ohne Qualifying behält seine Marke von Hand (Bestand #1927).
- **Blatt eines Qualifyings:** `round.session_kind` im Ausgangsstand; beim Prüfen setzt `race_weekend.mark_pole` die
  Marke `pole` nach derselben Regel, eine Marke auf einer anderen Zeile fällt weg – mit der Warnung `pole_moved` an
  dieser Zeile („Pole hat Platz 1 – Marke entfernt“, ohne gültigen Platz `race_weekend.NO_POLE`: „Kein gültiger
  Platz im Qualifying – Pole-Marke entfernt“); die Warnung `round_not_counted` entfällt. Der Ausgangsstand
  liefert die Regeln des Laufs (`series.rules` mit seinem Punkteschema).
- **Blatt eines Rennens:** Nimmt es Startplatz und Pole aus einem veröffentlichten Hauptqualifying derselben Runde
  (`race_weekend.quali_pole`; `(None, None)`, wenn darin kein Platz gültig ist), fällt beim Prüfen eine Pole-Marke
  auf einem anderen Fahrer weg, ohne gültigen Platz jede (`clear_race_pole`,
  Warnung `pole_moved`: „Pole hat Platz 1 im Qualifying – Marke entfernt“).
- **Serienseite (Rennliga):** `progress` zählt Runden (gewertet, wenn alle zählenden Läufe gewertet sind),
  `series.weekend` für „Punkte je Lauf“, `racing.qualifying` = je veröffentlichtem Qualifying fürs Rennen die Plätze der
  Fahrer der Fahrerwertung (nur Kennungen) und `pole` (`pole_holder`) für Poles und Quali-Duell; „Ø Start“ nur in
  Saisons mit Läufen. Die Tabellen je Lauf („Gesamt · Rennen · Sprint ·
  Quali“) zählt das Web aus den Punkten je Lauf im gespeicherten Stand (`lib/raceWeekend.js`, `sessionTables`). Zwei
  Ligen als gemeinsame Fälle für Server und Web: `frontend/src/lib/raceWeekendLeagues.json`.

## Turniertage (#1961)

Mehrere Runden an einem Termin (etwa TFT-Lobbys R1–R5), gerechnet in `services/tournament_days.py`:

- **Regeln:** `day_rounds: {count, points_by_place}` (Spalten R1…Rn als Vorgabe, `0` = aus; Rundenpunkte je Platz in
  der Lobby, Vorgabe 8…1), `custom_bonuses: [{key, label, points}]` (Name frei, Kennung aus dem Namen, bleibt beim
  Umbenennen) und `tiebreak_top_n` für den Vorrang `top_n` („mehr Plätze unter den besten N“, Plätze = Tagesplätze).
  Grenzen (sonst 422): `count` 0–20, Bonus-Name höchstens 40 Zeichen (nie still gekürzt), höchstens 10 Boni, N 1–64.
  Saison-Feld `hide_name_tags`: die Serienseite zeigt „Name#TLS“ als „Name“.
- **Zeile:** `day_rounds: [{place?, points?, lobby?} | null]` – Punkte gelten wie gelesen (Bots verschieben sie), sonst
  aus dem Platz samt Bots; `null` = nicht gespielt (0, etwa nach Marke `left` „Ausgestiegen“). `day_points` = GES P des
  Veranstalters (gilt vor der Summe, Warnung `day_points_differ`). `partner: {participant_id | name}` (Double Up, muss
  in der Liste stehen; Fehler `partner_not_in_list`, `partner_self`, `partner_conflict`; die Gegenseite bekommt ihn
  mit). `bonus_keys` (unbekannte fallen weg: `bonus_unknown`). Am Blatt `double_up: true` (Warnungen
  `partner_missing`, `partner_place_differs`). Mehr Runden als `day_rounds.count` (bei 0 jede) sind ein Fehler
  `day_rounds_too_many` - Übernehmen antwortet 422.
- **Platz:** Ohne Platz bestimmt die Tagessumme ihn – Wettbewerbsrang (4, 4, 6), ein Paar ist eine Einheit (1, 1, 2, 2).
  Zweimal „4.“ mit gleicher Tagessumme oder mit „6.“ danach und Paare im Double Up geben keine Warnung `place_twice`,
  der übersprungene Platz keine `place_gap`. Die Saisonpunkte kommen wie bisher aus dem Platz (oder laut Veranstalter).
- **Double-Up-Punkte (#2015):** Regel `double_up_points` – `best_player_place` (Vorgabe, wie PineApps: eine Zeile mit
  `partner_id` auf Team-Platz k zählt wie Einzelplatz 2k−1, `scoring_rules.points_place`) oder `team_place` (Platz k).
  Der gespeicherte Platz bleibt der Team-Platz (Siege, Vorrang). Migration 11 setzt `team_place` in Saisons, die vor
  #2015 schon ein Double-Up-Blatt hatten. Der PineApps-Import teilt den Team-Platz bei gleicher Team-GES-P.
- **Geplante Termine (#2015):** Saison-Feld `planned_rounds` – `compute_standings(planned_rounds=…)` zählt für
  `drop_n` mindestens so viele Runden, der Fortschritt (`progress.total`) ebenso. Terminliste: `offen`/`?`/`tbd` statt
  Datum → Zeile `open: true`, Termin ohne `club_day`/`starts_at` mit `open_time`. `POST …/rounds/fill-planned`
  (`apply`, `expected_version`) legt bis `planned_rounds` offene Termine an (`reference_calendar.missing_codes`); der
  Kalender trägt `planned: {planned, count, missing}`.
- **Stand:** Ergebnisse tragen `day_rounds` (mit den Punkten, die zählen), `day_points`, `partner_id`, `bonus`,
  `bonus_keys`; die Zeile `bonus_points`. Sonderboni zählen wie Aktivitätspunkte getrennt und nie gestrichen.
- **Vorschau:** je Zeile `day_rounds`, `day_points` (Tagessumme), `bonus`, `partner_id`, `bonus_keys`.
- **Serienseite:** `rules` mit `day_rounds`, `custom_bonuses`, `tiebreak_top_n`; Ergebnisse mit `day_rounds`,
  `day_points`, `bonus`, `bonus_keys` und `partner` (Person wie in der Tabelle, ohne Kennung).
- **Einfügen** (`lib/resultPaste.js`): mit Kopfzeile Spalten „R 1“ … „R n“, „GES P“ und je Sonderbonus seine Spalte.
- **Spielkennung mit Tag:** `series_identity.without_game_tag` – „Name#TAG“ (3–5 Buchstaben oder Ziffern direkt am
  Namen): gleich sind nur gleicher Tag und Tag ↔ ohne Tag (Treffer `name_untagged`, passt der Name ohne Tag auf
  mehrere: `ambiguous_name`). Zwei verschiedene Tags („Name#AAA“, „Name#BBB“) sind verschiedene Personen
  (`tags_conflict`) - nie von selbst zugeordnet, auch nicht in der Bild-Erkennung. Ein bestätigter Alias für „Name“ ordnet
  „Name#TAG“ von selbst zu, einer für „Name#AAA“ nie „Name#BBB“ (verglichen mit dem gespeicherten `name` des Alias).
  Eine Startnummer mit Leerzeichen davor („Max Muster #123“) bleibt Teil des Namens. Mit `hide_name_tags` zeigen
  Serienseite, Rundenseite und Statistik (#1950) die Namen ohne Tag; das Mitgliederprofil zeigt nur Profilnamen.

## Sonderregeln einer Rennliga (#1960)

- **Anpassungen** (`services/series_adjustments.py`, Routen `routes/reference_adjustment_routes.py`): in der Saison
  `adjustments = [{id, kind: participant|team, participant_id, team, points, reason, day, round_id}]`, nur Vorstand,
  `POST/PATCH/DELETE …/admin/series/<id>/adjustments[/<kennung>]` unter der Sperre der Saison, Protokoll
  `reference_series.adjustment_create|update|delete`, danach Neurechnen. Der Rechenkern zählt je Stand die Anpassungen,
  die schon gelten (mit Termin ab dessen Stand, sonst ab dem letzten gewerteten Termin an oder vor ihrem Tag), in
  `computed_points`; die Zeile trägt `adjustment_points` und `adjustments` (öffentlich Punkte, Grund, Tag, Termin).
  Team-Anpassungen ändern die Fahrerwertung nie; wer nur eine Anpassung hat, steht in der Tabelle. Sonderboni
  (#1961, `bonus_points`) und Anpassungen zählen je genau einmal und stehen getrennt an der Zeile.
- **Fahrer-Anpassung in der Teamwertung (#2000):** Haken `counts_for_team` an jeder Fahrer-Anpassung (`null` bei
  Team-Anpassungen); beim Anlegen ohne Angabe die Vorgabe `team_scoring.adjustments_count_for_team` (Vorgabe `false`),
  beim Ändern ohne Angabe der bisherige Wert. Gelesen wird er mit `series_adjustments.counts_for_team`: ohne Teamwertung
  nie; **Altdaten ohne Haken** im Modus `current_lineup` ja, in `per_race` nein - genau so rechneten beide Modi vorher,
  bestehende Tabellen ändern sich nicht. `per_race`: `series_standings._credit_team` - mit Termin und Fahrt dort das
  Team dieser Fahrt (`_ride_team`; Ersatz `team_note = substitute`, leer `no_team`), sonst die letzte Fahrt mit Team
  bis zum Termin (Kalender-Reihenfolge) bzw. ohne Termin bis zum Tag (`club_day`), keine: `no_ride`; ein Gast ohne
  `guests_count`: `guest`. Spätere Fahrten ändern nichts. Das Team bekommt die Punkte zu `computed_points`.
  `current_lineup`: die Anpassung steckt in den Saisonpunkten (`driver_points`); ohne Haken wird sie für die Teamsumme
  abgezogen, mit Haken bleibt sie drin und gehört zum aktuellen Team des Fahrers - nie doppelt. **Achtung:** neue
  Anpassungen ohne Haken (Vorgabe aus) rechnen hier anders als vor #2000 (herausgerechnet statt in der Teamsumme);
  ist `official_totals` des Fahrers gesetzt, wird vom offiziellen Wert abgezogen. Die Teamzeile trägt getrennt von den
  Team-Anpassungen `driver_adjustment_points` und `driver_adjustments` (`public` + `credited_team` + `participant_id`),
  die Fahrerzeile an jeder Anpassung mit Haken `counts_for_team`, `credited_team` bzw. `team_note`
  (`series_adjustments.TEAM_FIELDS`, nur wo gesetzt; `_mark_credit`). `official_team_totals` geht weiter vor;
  `deviation` vergleicht mit `computed_points` samt Anpassung. Öffentlich (`series_racing.adjustment_view`): die
  Anpassungen der Fahrer- und Teamzeile mit diesen Feldern, die Teamzeile `driver_adjustment_points` und
  `driver_adjustments` mit `driver` (Kennung wie `drivers`; den Namen nimmt die Seite aus der Fahrerwertung, ausgeblendet
  bleibt ausgeblendet). Für die Verwaltung schreibt `reference_series.recompute_standings` `series.adjustment_teams =
  {kennung: {team, note}}` aus dem letzten Fahrerstand (nur bei Änderung). Rundenseite und Statistik bleiben ohne
  Anpassungen (nur Gesamtwertung).
- **Team der Zeile - was im Feld steht, zählt:** Eine Fahrt zählt für das Team der Zeile; leer (auch nur Leerraum)
  heißt kein Team, ohne Rückfall auf `default_team` (`series_standings._ride_team`, ebenso `round_page`,
  `season_statistics` und `series_racing.driver_teams` je Rennen). Das Web belegt neue Zeilen sichtbar vor: bekannter
  Name (`ResultEntrySheet` `updateRow`, `hintToPoints`) und eingefügte Liste ohne Team-Spalte (`parseResultPaste`
  `team_column`, `pastedToRows(…, {prefillTeam})`); Bild und Liste mit Team-Spalte bleiben, wie gelesen. Ohne Team
  zeigt die Zeile „zählt für kein Team“ mit Knopf „Stammteam … eintragen“ (`seriesSpecialRules.teamCountHint`). Der
  Server füllt nie selbst nach. Migration 10 `reference_result_row_teams` (`migrations.migrate_result_row_teams`)
  füllt Altdaten einmal: in allen Saisons (auch ohne Teamwertung) Zeilen mit Teilnehmer und leerem Team (Blatt und
  `pending_draft`) mit dessen `default_team`, nie ein `no_team_names`-Eintrag. Je Saison unter `series_write`, je Blatt
  mit Versionsfilter; `team_backfill_pending` (vor dem ersten Schreiben) und `team_backfill_at` (nach Neurechnen und
  Protokoll `reference_series.team_backfill` mit `rows`, `round_ids`) an der Saison - neu gerechnet nur, wo sich etwas
  geändert hat. Eine Saison mit Fehler hält die anderen nicht auf; die Migration wirft dann `MigrationIncomplete`,
  bleibt offen und macht beim nächsten Start weiter (der Start läuft weiter). Die Sperre des Laufs wird je Saison
  verlängert (`migrations.extend_migration_lease`).
- **Teamwertung:** Ein Name aus `team_scoring.no_team_names` (Vorgabe `["Ersatzfahrer"]`, je Saison
  einstellbar, Vergleich ohne Groß/klein und Leerraum, `scoring_rules.is_no_team`) zählt für kein Team und bekommt keine
  Zeile. `team_scoring.mode` `per_race` (Vorgabe: Gesamt = Summe der Zellen) oder `current_lineup` (wie beim
  Veranstalter: Zellen je Rennen weiter nach Team der Zeile; Gesamt = Saisonpunkte der Fahrerwertung aller Fahrer, deren
  aktuelles Team es ist, plus Team-Anpassungen; `_current_teams`: Team der letzten Fahrt mit Team, die kein Ersatz war,
  sonst `default_team`; `participant.current_team` von Hand geht vor, ein `no_team_names`-Eintrag dort heißt „kein
  Team“).
  `official_team_totals` des letzten Blatts gilt für Platz und Punkte, auch für Teams, die nur dort stehen (Vergleich
  ohne Groß/klein), nur der Vorstand schreibt es. Öffentlich `racing.teams.source` (`official`/`computed`) und je Fahrer
  `team_since` (erstes Rennen der letzten Folge im aktuellen Team, nur nach einem Wechsel). Beim Prüfen eines Blatts
  meldet `team_unknown` ein Team, das es in der Saison noch nicht gibt (eigene Teams, Standard-Teams, andere Blätter),
  mit Vorschlag „meintest du …?“ bei ähnlichem Namen; still, solange die Saison noch kein Team kennt.
- **Saison abgebrochen:** Status `cancelled` mit `cancelled_on` (leer = heute) und `cancel_reason`; ein anderer Status
  nimmt beides zurück. `successor_id` (andere, vorhandene Saison). Öffentlich `series.cancelled_on`, `.cancel_reason` und
  `successor` (nur sichtbar und nicht archiviert, mit Adressen); `season_link.cancelled` an Referenzen. Saison
  abschließen lässt den Status und gibt keinen Platz (`season_close.NO_PLACEMENT_STATUSES`).
- **Termin ohne Wertung:** `no_score_reason` (`too_few`, `outage`, `restart`, `other`) und `no_score_note` (öffentlich in
  `PUBLIC_FIELDS`); ein Grund setzt `counts: false` von Hand, `counts` true oder `null` nimmt ihn zurück.
  `rules.min_participants`: Warnung `too_few_participants` beim Prüfen.
- **Regeländerungen** (`services/series_rule_changes.py`): öffentlich `rule_changes` - je Format ab Runde 2 `{kind:
  format, from_round, to_round, day, note, sessions}` (`weekend.formats[].note`, Tag des ersten Termins der Runde) und je
  Regel-Version ab 2 mit Hinweis `{kind: rules, version, day, note}`.
- **Umgekehrte Startaufstellung** (`race_weekend.with_session_reverse`): `grid` `reverse_qualifying` (Haupt-Qualifying
  derselben Runde) oder `reverse_previous_session` (letzter Lauf davor mit Ergebnis), optional `reverse_top` (1-100,
  fehlt sonst ganz). Gültige Plätze umgedreht (nur die ersten N), ohne gültigen Platz dahinter, ein eingetragener
  Startplatz bleibt; Pole-Marken fallen weg (beim Prüfen Warnung `pole_moved`, `race_weekend.clear_reverse_pole`).
  Übernimmt kein Lauf der Runde den Startplatz aus dem Qualifying, zählt der Pole-Bonus der Saison am Qualifying
  (`pole_at_qualifying`: ein Blatt nur mit der Pole-Zeile ohne Platz, nur beim Rechnen).
- **Rundenseite und Statistik (#1950):** je Lauf `grid_source`, `reverse_top`, `no_score_reason` und `no_score_note`
  (`round_page.session_view`); ein umgekehrter Lauf hat keine Pole-Marke. Die Zusammenfassung und
  `season_statistics.tally` nehmen die Pole aus dem Haupt-Qualifying - die Marke eines Rennens nur ohne Quali-Ergebnis
  und nie aus einem umgekehrten Lauf. Ein Lauf ohne Wertung zählt in der Statistik nicht; die Punkte je Lauf kommen ohne
  Anpassungen. Der Kopf beider Seiten trägt `series.cancelled_on` und `.cancel_reason`.

## Partner-Plattform (#1964)

Eine Turnierserie kann ihre Turniertage von der Plattform eines Partners holen (TFT-Dashboard, öffentliches JSON, mit
dem Partner abgesprochen, nur lesend). Route `routes/reference_partner_routes.py` (nur Vorstand), Adapter
`services/tft_dashboard.py`, Abruf und Positivliste `services/partner_platforms.py`, Zuordnen und Abweichungen
`services/partner_import.py`, Web `pages/admin/referenceSeries/SeriesPartnerSourceSection.jsx`.

- **Quelle je Saison** (`reference_series.partner_source`): `platform`, `base_url` (nur aus `PLATFORMS`, `https` ohne
  Port, Pfad oder Zugangsdaten), `series_ref` (nur Ziffern), `series_name`, `partner_id` (ein Partner der Saison, #1934,
  für „Daten von …“ auf der Serienseite - `data_source` in der öffentlichen Antwort). Pfade: `GET`/`PUT
  …/partner-source`, `GET …/partner-source/series`, `POST …/partner-source/preview`, `POST …/partner-source/apply`.
- **Abbilden:** je Spieler eine Zeile wie beim Eintragen - `name` als Riot-ID `Name#TAG` (Gäste ohne Tag), `place` aus
  der Reihenfolge des Veranstalters (im Double Up der Platz des Teams für beide, `partner`), `day_rounds` mit `place`,
  `points` wie geliefert und `lobby`, `day_points` (GES P), Marke `left` bei „ausgestiegen“. Bots sind nie eine Zeile,
  verschieben aber die Punkte. Nur fertige Turniere (`completed`) bringen ein Blatt, offene nur den Termin.
- **Termin:** verknüpft (`reference_rounds.partner_ref = {platform, ref}`), sonst einer am selben Wiener Tag ohne
  Verknüpfung, sonst neu (`source: "partner"`, Titel wie beim Partner). Ein zweiter Abruf legt nichts doppelt an.
- **Nie still überschreiben:** Die Vorschau schreibt nichts und nennt je Turnier `state` (`new`, `changed`, `same`,
  `new_round`, `link`, `waiting`, `error`), die Abweichungen und unbekannte Namen. Übernehmen verlangt `fingerprint`,
  `round_id` und `expected_version` aus der Vorschau (sonst `conflict`, nichts geschrieben). Ein neues Blatt ist ein
  Entwurf, ein vorhandener Entwurf wird mit Revision ersetzt, neben einem veröffentlichten Blatt entsteht ein Entwurf
  daneben (Freigabe wie gewohnt). Sonderboni, Notizen, Strafpunkte, Punkte von Hand, Marken außer `left` (DSQ, DNS …)
  und der offizielle Gesamtstand bleiben; `left` meldet die Quelle selbst. Unbrauchbare Zahlen (außerhalb der Grenzen)
  oder zu tief verschachteltes JSON sind „unerwartete Form“ (502 bzw. Fehlerzeile), nie ein 500.
- **Grenzen:** Zeitlimit je Schritt und gesamt, Größenlimit, keine Weiterleitung, Zwischenspeicher zehn Minuten nur
  für das eingedampfte Ergebnis, höchstens 30 Abrufe je Konto in zehn Minuten. Fehler: 502 mit fester Meldung (steht
  im Betriebsprotokoll); ein kaputtes Turnier nur in seiner Zeile. Zeitgesteuert holt die Website (noch) nicht.

## Saisontabelle einlesen (#1928)

Wer eine laufende Saison später anlegt, liest die Gesamttabelle des Veranstalters ein (Fahrer, Team, Punkte je Runde,
Gesamt) - je Runde entsteht ein Entwurf, nie veröffentlicht. Nur Vorstand, nicht Team-Liga (409). Route
`routes/reference_season_table_routes.py`, Logik ohne Datenbank `services/season_table.py`, Text lesen
`parseSeasonTablePaste` in `lib/resultPaste.js`, Web `lib/seasonTable.js` und
`pages/admin/referenceSeries/SeasonTableSection.jsx`. Pfade `POST …/season-table/preview` und `…/apply`.

- **Eingabe:** `columns` (je Runden-Spalte `label` und `round_id`: Kennung, `""` = nicht übernehmen, fehlt =
  selbst zuordnen), `rows` (`name`, `team`, `cells` als Text, `total`, `rank`), `team_column` (ohne Team-Spalte das
  Stammteam, `series_results.default_teams`), `points` (`scheme` = Platz zurückrechnen, `organizer` = Punkte laut
  Veranstalter) und `decisions` je gelber Zelle (`column`, `row`, `choice` `place` mit `place`, `bonus_keys`, `marks`
  oder `organizer`).
- **Zellen** (`read_cell`): Zahl, `OUT`/`DNF`/`RET` = Marke `dnf`, `DSQ`/`DQ`, `DNS`; `--`, `-`, leer = nicht angetreten
  (keine Zeile). Anderes ist ein Fehler der Spalte (`unreadable_cell`), die übrigen Runden bleiben übernehmbar.
- **Spalte → Termin** (`match_columns`): gewählt, dann Kürzel (`race_weekend.take_code`, „R1 Sprint“ nimmt den Lauf,
  sonst das letzte Rennen der Runde), Strecke bzw. Titel, Flagge oder Land (`header_country`, Regionalbuchstaben und
  `round_countries`), zuletzt die Reihenfolge der Runden. Abgesagte und archivierte Termine nie; jeder Termin einmal.
- **Platz aus Punkten** (`place_candidates`, `build_column`): Schema des Termins je Lauf (`race_weekend.rules_for_round`)
  samt Bonus für schnellste Runde und Pole (mit `max_place`) und Sonderboni (`custom_bonuses`), bis drei Boni je Wert.
  Mehrere Möglichkeiten werden über die sicheren Plätze derselben Runde eingegrenzt (`_narrow`). Gelb (`unclear`):
  `ambiguous`, `bonus` (ein Bonus steckt im Wert - auch eindeutig nur als Vorschlag), `outside`, `shared` (zwei Zellen
  auf einem Platz). Bis zur Klärung zählt der Wert ohne Platz (`points_source: manual`); eine Spalte mit offenen gelben
  Zellen ist `unclear` und wird beim Übernehmen nicht geschrieben. 0 Punkte: ohne Platz, ohne Meldung. Aus Platz
  entsteht `points_source: organizer` mit dem Wert ohne Sonderboni (Vergleich mit dem Schlüssel wie beim Eintragen).
  Eine Klärung gilt nur, wenn ihr Platz samt Boni zu den Vorschlägen nach dem Schema des Termins passt
  (`decision_fits`); wechselt die Spalte den Termin, verwirft die Oberfläche ihre Klärungen.
- **Vorhandenes:** verglichen wird mit dem Entwurf daneben bzw. dem Blatt (`draft_base`) in Platz, Punkten wie sie
  zählen (`with_totals`), Marken, Sonderboni und Team (`partner_import.sheet_diff` mit `SEASON_COMPARED`). Was die
  Tabelle nicht kennt (Notiz, Startnummer, Zeiten, Startplatz, Runden eines Turniertags, Partner), bleibt
  (`carry_over` mit `SEASON_KEPT`, ohne Marken von Hand). Schreiben über `reference_result_routes.write_draft` wie bei
  der Partner-Plattform: Version aus der Vorschau, Revision, Entwurf daneben, Protokoll mit `source: "season_table"`,
  dazu `reference_season_table.import` je Einlesen. Runden nacheinander unter der Sperre - ein neuer Name der ersten
  Runde ist in der nächsten schon Teilnehmer.
- **Abgleich mit „Gesamt“** (`total_parts`, `explain_total`): Stand nach allen Runden, als wären die Entwürfe
  veröffentlicht (`race_weekend.standings`), gegen „Gesamt“ und Platz laut Tabelle. Gründe mit Vorzeichen, so dass
  `Summe der Zellen + Gründe = gerechnet`: `ignored` (nicht übernommene Spalten), `sheet` (Blatt anders als die Zelle),
  `dropped`, `activity`, `adjustment`, `other` (Runden ohne Spalte). `explained`, wenn genau einige Gründe die
  Abweichung ergeben. Ohne Spalte „Platz“ heißt gleiche Summe gleich gut (`rank_differs`).
- **Gewollt still:** `place_missing` bei Zeilen ohne Platz mit Absicht, `points_manual` und `team_unknown` (die Teams
  kommen aus der Tabelle).

## Version, Entwurf daneben und Protokoll

- **Nacheinander je Saison:** Ergebnis speichern, freigeben, verwerfen und zurücknehmen sowie alle Kalender-Änderungen
  (anlegen, ändern, verschieben, absagen, wieder ansetzen, archivieren, zurückholen, ordnen, einfügen) laufen unter der
  Sperre `series:<id>` (`services/mutation_lock.py`, `reference_series.series_write`, Wartezeit wie bei Turnieren).
  Darin: Versionsprüfung, Schreiben, Termin-Status, Teilnehmer aufräumen und einmal Neurechnen. Ist die Sperre zu
  lange besetzt: 409 „In dieser Saison wird gerade schon etwas gespeichert …“. Ebenso unter der Sperre: Teilnehmer
  anlegen, bearbeiten und zuordnen (#1743), Regeln der Saison ändern und die Saison archivieren oder zurückholen -
  alles, was Stände rechnet oder die Saison schließt, läuft also nacheinander.
- **Zuordnung in anderen Saisons:** Zieht ein Alias andere Saisons mit, ändert die Zuordnung dort erst nach Freigabe
  der eigenen Sperre etwas – je Saison unter deren Sperre, Teilnehmer folgen und Neurechnen zusammen
  (`reference_series.follow_aliases_elsewhere`), nie zwei Sperren ineinander. Ist eine Saison gerade besetzt, bleibt die
  eigene Zuordnung gültig, die andere Saison bleibt ganz unverändert und merkt sich den Nachtrag (`alias_followups`);
  der nächste Vorgang unter ihrer Sperre zieht ihn nach. Die Antwort nennt das (`other_series: {updated, pending}`,
  `notice`), das Protokoll ebenso (`also_assigned_in`, `pending_series`).
- **Teilnehmer nachträglich bearbeiten (#1929, nur Vorstand):** `PATCH …/participants/{id}` (Name, Startnummer, Team,
  `current_team` von Hand, #1960)
  schreibt `reference_series.participant_update` mit altem und neuem Wert und rechnet neu; ein Name, den es in der
  Saison schon gibt, bekommt 409 (zusammenführen). `POST …/participants/bulk-assign` (`participant_ids`, `link` „guest“
  oder „external“) ordnet alle unter einer Sperre zu und rechnet einmal neu; andere Saisons ziehen danach je einmal
  nach (`reference_series.follow_aliases_elsewhere`). `POST …/participants/{id}/merge` (`duplicate_id`) schreibt die
  Kennung in Blättern, Entwürfen daneben und offiziellen Werten um (je Blatt eine Revision mit Grund `merge` und
  Version +1) und rechnet neu – nennt ein Inhalt beide, 409 und nichts geändert. Die Aliase der anderen Schreibweise
  ziehen zum behaltenen um (`extra_alias_ids`) und folgen seiner Zuordnung, auch in anderen Saisons. Startnummer,
  `default_team` und `current_team` behält der behaltene; fehlen sie dort, kommen sie vom anderen (`MERGE_TAKES`).
  `DELETE …/participants/{id}` nur ohne Ergebnis (sonst 409). Protokoll: `.participant_bulk_assign`,
  `.participant_merge`, `.participant_delete`.
- **Alle Aliase eines Teilnehmers:** der seiner Zuordnung (`alias_id`), der seines Namens und weitere aus
  Zusammenführen oder einem früheren Namen (`extra_alias_ids`). Zuordnen gleicht alle an: „Extern“ nimmt alle zurück,
  Mitglied und Gast lassen alle auf dieselbe Person zeigen – je Saison unter ihrer Sperre.
- `expected_version` ist Pflicht (0 ohne Blatt); ein veralteter Stand der Seite bekommt 409. Zwei gleichzeitige
  Übernahmen auf denselben Stand: eine gewinnt, die andere bekommt 409.
- Ist das Blatt veröffentlicht und die Person darf nicht veröffentlichen (`target: "pending_draft"`), landet die
  Änderung als `pending_draft` neben dem Blatt; das veröffentlichte bleibt sichtbar, bis der Vorstand freigibt.
- Jede Änderung legt den alten Stand in `reference_round_result_revisions` ab und steht im Adminprotokoll
  (`reference_result.save`, `.pending_draft`, `.approve`, `.discard`). Veröffentlichen oder Zurücknehmen rechnet die
  Stände der Serie neu und setzt den Termin auf „gewertet“ bzw. zurück.

## Ergebnis-Bild auslesen (#1756)

Ein Screenshot des Veranstalters wird **auf dem eigenen Server** gelesen (Tesseract im Backend-Image, kein externer
Dienst) und landet als Zeilen im Blatt – gespeichert wird beim Lesen nichts, auch das Bild nicht. Route:
`backend/routes/reference_result_image_routes.py`, Lesen: `services/result_image_ocr.py`, Werte aus Text:
`services/result_image_values.py`, Entscheiden und Abgleich: `services/result_image_match.py`, Vorlagen: `services/result_image_templates.py`, Web: `lib/resultImage.js` und
`pages/admin/referenceSeries/ResultImageImport.jsx`.

- **Vorlage je Veranstalter-Layout:** Spalten (Überschriften, Ausrichtung, ungefähre Lage) und Kopf des Bilds sind
  einmal festgelegt. Der Vorstand wählt sie je Spur und – abweichend – je Saison (`result_image_template`); ohne Wahl
  gilt die Standard-Vorlage der Art („Rennliga-Ergebnis (dunkel)“ für Rennligen), `none` schaltet ab.
- **Lesen:** hellster Farbkanal (farbige Schrift bleibt kräftig), bei dunklem Grund umgekehrt, Trennlinien und
  farbige Kästen entfernt, auf etwa 40 Pixel Schrifthöhe vergrößert (die Höhe wird vorab mit einer groben Lesung
  geschätzt). Einmal die ganze Seite, dann jede Spalte als Streifen – Zahlen mit Zeichen-Whitelist. Ziffern-Spalten
  (Platz, Startnummer, Startplatz, Zeit, Abstand) ein drittes Mal: größer und schwarz-weiß nach eigener Schwelle
  (`RowReading.alts`, #1981) - widerspricht diese Lesung (3/5), ist die Zelle gelb. Eine Gegenprobe (Reihenfolge der
  Plätze, Zeit = Zeit P1 + Abstand, Zeit des Siegers) bestätigt nur, wenn sie genau eine der Lesungen stützt - die
  gilt dann (`Decision.options`, `_settle`); stützt sie keine oder mehrere, bleibt die Zelle gelb.
- **Platz 1 im farbigen Kasten** (#1981): ohne brauchbare Lesung wird die Zelle allein aus dem Originalbild gelesen
  (`_box_read`: nur das Innere, Kontrast gestreckt, als einzelnes Zeichen). Hilfsweise ergibt er sich aus der
  Reihenfolge: passt nur die erste Zeile nicht und laufen alle anderen lückenlos 2…n, ist sie Platz 1 - grün. Jede
  andere Ableitung (ein doppelter Platz - in Turnierserien auch ein geteilter, #1961 - oder ein fehlender mitten in
  der Liste) wird nur vorbelegt und bleibt gelb.
- **Spalten aus den Daten:** `result_image_ocr.plan_columns` sucht die Spalten des Bilds an den gelesenen Zeilen und
  ordnet sie den Spalten der Vorlage nach Inhalt (Platz, Zahl, Text, Zeit, Abstand) und Reihenfolge zu; Überschriften
  geben nur einen Bonus. Fehlt eine Spalte im Bild (etwa Grid im Qualifying, Punkte), bleibt sie leer. Erst wenn das
  nicht aufgeht, gelten `align`/`at` der Vorlage. Zeiten erkennt die Zuordnung nach der Form der Vorlage
  (`time_format`): eine ohne gelesenen Doppelpunkt („132,709“) ist eine Zeit, eine Spalte nur aus Ziffern nie (#2885).
  Punkte gelten nur, wenn ihre Überschrift im Bild steht
  (`needs_label`, `Reading.labelled`); ein Strich (Rand der Tabelle) ist nie eine Ziffer.
- **Werte:** OUT/DNF/DNS/DSQ statt Platz oder Zeit sind ein Ausfall; Platzhalter wie `--:--.---` heißen „keine Zeit“,
  beim Ersten (Platz 1) ist alles ohne gültigen Abstand „kein Abstand“ (auch ein verlesener Platzhalter).
  Überrundete („+1 Runde“) stehen in Zeit oder Abstand. **Zeiten aus der Form** (`time_format`, `parse_clock`, #1981):
  es zählen die Ziffern, die Trennzeichen setzt die Form (Rennzeit `m:ss,mmm`, Abstand `+s,mmm` bzw. `+m:ss,mmm`) - ein
  fehlender oder als Punkt gelesener Doppelpunkt ändert nichts; passen gelesene Trennzeichen nicht zur Form (eine
  Ziffer fehlt), ist die Zelle gelb. Geliefert und gespeichert wird mit Punkt (`1:28.783`), angezeigt im Web mit Komma
  (`lib/raceTime.js`).
- **Unsicher (gelb)** ist eine Zelle, wenn die beiden Lesungen sich widersprechen oder die Sicherheit unter der Schwelle
  der Vorlage liegt – außer eine Gegenprobe bestätigt sie: Plätze und Zeit des Ersten nach der Mehrheit der Zeilen
  (ein verlesener erster Platz zieht die Spalte nicht mit), Zeit = Zeit des Ersten + Abstand, Grid einmalig,
  **Startnummer als Anker** (Nummer und Name zeigen auf denselben Teilnehmer). Namen und Teams sind nur sicher, wenn
  beide Lesungen Zeichen für Zeichen gleich und je für sich sicher sind - oder der Abgleich sie sicher einem
  Teilnehmer bzw. bekannten Team zuordnet und beide Lesungen dorthin zeigen (sonst gelb, `read` nennt beide).
  Abgeglichen wird unscharf mit den Teilnehmern der Saison (für den Vorstand auch über deren Aliase), Teams mit den
  Standard-Teams; jeder Teilnehmer höchstens einmal - die Zeile, die ihn an eine andere verliert, ist gelb. Ein Eintrag
  aus `team_scoring.no_team_names` („Ersatzfahrer“) bleibt stehen und wird nie auf ein ähnliches Team gezogen. Leere
  Zellen in sonst gefüllten Spalten werden allein aus dem Originalbild nachgelesen (Kontrast nur der Zelle gestreckt,
  zwei Größen - etwa dunkelgraue Schrift, #2012, `_retry_empty_cells`); bleiben sie leer, sind sie gelb, ein nie
  gelesener Platz ebenso; eine leere Team-Zelle bleibt leer (kein Vorschlag mit dem Standard-Team - oft war dort ein
  farbiges Schild, das die Vorbereitung entfernt). Startplätze sind eine Permutation 1…N (`_settle_grid`) - ergänzt
  wird nur, wenn das Bild nachweislich das ganze Feld zeigt (`_whole_field`: so viele Zeilen wie Teilnehmer der Saison,
  Plätze sicher 1…N, keine Lesung über N). Ein ungelesener Startplatz ist nie grün (`_check_unread_grid`): hat die
  Spalte Lesungen, ist jede leere Zelle gelb; hat sie keine, ist sie gelb, wenn „Grid“ in der Kopfzeile steht oder die
  Kopfzeile nicht ganz gelesen ist (Zeit oder Abstand ohne Überschrift, etwa ein abgeschnittenes Bild) - nur im
  Qualifying (Kopfzeile ganz da, ohne „Grid“) bleibt sie leer. Ein Abstand „47,441“ kann ein als 4 gelesenes Plus sein
  (die Probe Zeit = Erster + Abstand entscheidet).
- **Nie grün geraten (#2012):** Ein Name ist nur grün, wenn er eindeutig zu einem Teilnehmer passt: **genau so
  gelesen** (gleicher Schlüssel aus Name, Alias oder gelernter Schreibweise, `EXACT_SCORE`) und Abstand `name_margin`
  zum Zweitbesten - oder ab `name_match` mit **bestätigender Startnummer** (Seite und Streifen lesen dieselbe, und kein
  anderer Teilnehmer passt beim Namen gleich gut oder besser; sonst `hint` „Name passt auch zu …“). Verwechslungen der
  Schrift (l/1/I, 0/O, 2/Z, rn/m, ii/ü) gelten als gleich, aber nur mit 0,98: der Teilnehmer wird vorgeschlagen, bleibt
  ohne Bestätigung aber gelb („Amie“ ist nicht „Arnie“) - ebenso im Kopf, bei Teams und in Tabellen-Bildern. Unbekannte
  Namen und Teams sind immer gelb. **Kader der Spur:** die Teilnehmer anderer Saisons derselben Spur und deren Teams
  (nur Vorstand, ohne ausgeblendete) werden vorgeschlagen - ohne Kennung, gelb, `hint` „wie in Saison X“. **Gelernte
  Schreibweisen** (`services/read_spellings.py`): das Blatt schickt bei geänderten Zeilen aus dem Bild
  `read_name`/`read_team` mit; beim Übernehmen speichert der Server (nur Vorstand, nur eindeutig, Protokoll `learned`)
  `read_aliases` am Teilnehmer bzw. `read_team_aliases` an der Saison. Widerspricht die Korrektur einer gelernten
  Schreibweise (dieselbe Lesung bei einem anderen Teilnehmer bzw. Team), wird diese vergessen (`forgotten_names`,
  `forgotten_teams`); eine Team-Schreibweise zeigt im Abgleich auf höchstens ein Team (die eigene Saison zuerst).
  Entfernen per `PATCH` (Liste der bleibenden).
- **Zweiter Leser (#2018, `services/result_image_second.py`):** RapidOCR 3.10.0 mit PP-OCRv6 small (ONNX, Modell fest im
  Image, nie zur Laufzeit geladen) erkennt jede Zelle von Startnummer, Name, Team, Startplatz, Zeit und Abstand sowie
  den Kopf noch einmal - ausgeschnitten aus dem Originalbild, wo Tesseract die Zelle fand (`_second_reads`,
  `read_second`; Lesungen in `RowReading.second`, `Reading.header_second`, Status in `Reading.second`). Im Zeitbudget
  des Bilds, je Zelle ein Aufruf, ein Bild zur Zeit je Prozess. Regeln (`result_image_match`): **Übereinstimmung**
  (`agreed`: der zweite Leser liest Zeichen für Zeichen, was Seite oder Streifen lesen, Sicherheit ab
  `SECOND_MIN_CONF`) ist sicher - auch ein unbekannter Name, ein unbekanntes Team, einer „wie in Saison X“ und ein Name
  im Kopf. Ausnahmen nur mit Kader grün: leicht verwechselte Zeichen im Text (`confusable`: l/I/1, auch ein „l“ am
  Wortanfang vor einem Kleinbuchstaben wie in „lan“ für „Ian“, 0/O, 2/Z, Z/S/B/G/O zwischen Großbuchstaben) und eine Tesseract-Lesung, die dasselbe nur über eine Verwechslung, mit anderem Tag oder
  anders vielen „_“ liest (`_contradicts`; Groß/klein, Leerzeichen und andere Fehler stören nicht). **Widerspruch** ist
  gelb, vorbelegt mit der Lesung des zweiten Lesers (bei Namen der stärkere), `read` nennt beide. Im Kader zählt seine
  Lesung wie eine weitere: liest er einen Teilnehmer genau, ist auch ein Verwechslungs-Treffer von Tesseract grün; zeigt
  er auf jemand anderen, ist es gelb. **Ziffern:** eine weitere Lesung in `decide` - liest er denselben Wert wie
  mindestens zwei Lesungen von Tesseract (höchstens eine widerspricht) bzw. wie alle übrigen, gilt der Wert; sonst
  widerspricht er (gelb). **Strecke** im Kopf: gegen die Strecken des Kalenders (`venues`, Ort und Titel der Termine) -
  genau eine ist grün und steht wie im Kalender da, eine ähnliche wird vorgeschlagen, sonst gelb (nur ein Hinweis).
  **Ausfall** (Modell fehlt, Fehler, Zeitbudget): es gelten die Regeln ohne ihn, Warnung `second_reader` bzw.
  `out_of_time`; `RESULT_IMAGE_SECOND_READER=off` schaltet ab (keine Warnung). Tabellen-Bilder (#1999): der zweite Leser
  liest die Namens- bzw. Teamspalte (`result_image_table._second_reads`, `match_names`); die Zahlen prüfen dort schon
  Streifen, dritte Lesung, Schriftbild und Summen. Betrieb: Check `image_reading` (`ops_checks`, ohne das Modell zu
  laden, `result_image_second.presence`).
- **„Alle Namen bestätigen“ (#2018):** im Ergebnisblatt (`ConfirmNamesBar`, `confirmNames`/`undoConfirmNames` in
  `lib/resultImage.js`: gelbe, vorbelegte Namen und Teams der Zeilen, dazu schnellste Runde und Fahrer des Tages), in
  der Fahrer-Tabelle der Saisontabelle (`confirmTableNames`/`undoTableNames` in `lib/seasonTable.js`, nur die
  Namensspalte) und in der Teamwertung laut Veranstalter (`OfficialTeamTotals`, nur das Team; `imageTeamRows` liefert
  `ocr.fields`). Andere gelbe Felder bleiben gelb; „Rückgängig“ holt die Markierungen zurück, wo seitdem niemand den
  Wert geändert hat. Sichtbar für alle, die das Blatt bearbeiten (Vorstand, Captains der Saison).
- **Kopf:** `track` (oberste Zeile ohne Beschriftung), `session {name, kind}` (Rennen, Sprint, Qualifying - nur ein
  Hinweis, bis es Läufe je Termin gibt, #1930), `pole` und `fastest_lap {name, time}`, `driver_of_the_day`; der Wert
  darf hinter oder unter der Beschriftung stehen. Passt die Strecke zu einem anderen Termin der Saison, nennt die
  Warnung `other_track` ihn (`suggested_round`). Passt die Art im Bild nicht zur Art des Termins
  (`race_weekend.session_kind`, etwa ein Qualifying-Bild beim Rennen), warnt `other_session` (#2885). Ein Qualifying
  ohne lesbare Zeiten lehnt die Route mit eigener Meldung ab (`QUALI_NO_TIMES`) statt „Saisontabelle oder Kalender?“.
- **Antwort:** `rows` mit `place`, `dnf`, `marks`, `start_number`, `name`, `participant_id`, `team`, `grid`, `time`,
  `gap`, `points`, `color` (Schriftfarbe von Startnummer oder Team), `uncertain` (Felder), `read` (was im Bild
  stand, wenn es abweicht), `hint` (Hinweis je Feld, etwa „wie in Saison 1/2025“, „bisher 15“) und `image` (Name und
  Team, wie im Bild gelesen - zum Lernen); dazu der Kopf, `team_colors {Team: "#rrggbb"}` (Vorschlag für Teamfarben, #1950 - das
  Blatt schickt ihn nach dem Lesen an `…/team-colors/suggestions`, übernommen wird er in der Verwaltung),
  `uncertain_rows` und `warnings`.
- **Im Blatt:** die Zeilen ersetzen die Liste, die Vorschau prüft gleich. Startnummer, Startplatz, Zeit und Abstand
  gehen in die Zeile (#1927; „Mehr“ steht offen, wenn eines davon gelb ist), die Pole wird Marke; schnellste Runde
  (Fahrer, Zeit) und Fahrer des Tages füllen die Felder des Rennens (`imageFormFields`, gelbe davon in `raceOcr`).
  Gelbe Felder verlieren die Markierung, wenn jemand sie ändert oder die Zeile bzw. das Rennen mit „Passt so“
  bestätigt; übernommen wird erst, wenn nichts mehr gelb ist (`openImageItems`). Welche Felder gelb werden können,
  steht in `SHOWN_FIELDS` und `RACE_FIELDS` (`lib/resultImage.js`).
- **Sicherheit:** Rechte wie beim Eintragen; Größe am Kopf der Anfrage, Pixel am Kopf der Bilddatei; jeder
  Dekodierfehler (Pillow wirft auch `SyntaxError`) ist 400 mit fester Meldung; das Bild kommt als Body (keine
  Zwischendatei) und geht über stdin an Tesseract (ohne Shell, leere Umgebung, Zeitlimit je Aufruf und Zeitbudget je
  Bild - danach bleibt der Rest ungeprüft und gelb, `Reading.unchecked`); Rate-Limit je Konto, je Konto ein Bild zur
  Zeit, dekodiert wird erst mit freiem Platz (`_gate`); Meldungen sind feste Texte. Einstellungen in [Betrieb](../BETRIEB.md). Für das Original am Termin (#1933)
  liefert `result_image_ocr.encode_original(opened)` das neu kodierte Bild (gedreht, WebP, ohne EXIF) - gespeichert
  wird es erst dort (`services/reference_originals.py`).
- **Tests:** synthetische Screenshots mit erfundenen Namen (`backend/tests/result_image_fixture.py`). Ohne Tesseract
  werden die Lese-Tests übersprungen; die CI installiert es und setzt `REQUIRE_TESSERACT=1`.

## Original-Bilder je Termin (#1933)

Screenshots oder Fotos des Veranstalters als Beleg, je Termin bzw. Lauf mehrere (`reference_round_originals`, Regeln
in `services/reference_originals.py`, Routen in `routes/reference_original_routes.py`).

- **Verwaltung** unter `/api/reference-series/admin/series/<id>/rounds/<termin>/originals` (Vorstand und Captains der
  Saison, wie das Blatt): `GET` – `items` mit `kind` (`qualifying`, `sprint`, `race`, `scoreboard` mit `map` 1–15,
  `table`, `other`), `source_url` (nur `https`), `public` (Vorgabe wahr), `state` (`draft`/`released`), `origin`
  (`upload`/`reading`), `shown` und `hidden_reason` (`admin_only`, `draft`, `archived`, `not_published`,
  `hidden_name`), dazu `max_mb`, `max_per_round`, `default_kind`, `can_delete`. `POST ?kind=&map=&origin=` – Body ist
  das Bild selbst; geprüft wird der Inhalt (wie beim Lesen, `result_image_ocr.open_image`), gespeichert als WebP ohne
  EXIF mit Vorschaubildern (`image_variants`). `PATCH …/<bild>` – `{kind?, map?, source_url?, public?, release?}`;
  ein Captain nur eigene Entwürfe, freigeben nur der Vorstand. `DELETE …/<bild>` – nur der Vorstand, Protokoll
  `reference_original.delete`. `GET …/<bild>/file?w=` – das Bild bzw. ein Vorschaubild, nie zwischengespeichert.
- **Freigabe:** Vorstand und Captains mit Recht zum Veröffentlichen laden freigegeben hoch, andere Captains als
  Entwurf. Veröffentlichen bzw. Freigeben des Blatts gibt die Entwürfe des Termins mit frei (`release_round`,
  `released_originals` im Protokoll).
- **Öffentlich:** Die Serienseite trägt `originals` (Termin → Bilder mit `id`, `kind`, `map`, `source_url`, `width`,
  `height`, `url`), die Rundenseite je Lauf `originals`. Ein Bild ist öffentlich, wenn es öffentlich und freigegeben
  ist, sein Termin im Kalender steht (nicht archiviert), sein Blatt veröffentlicht ist und kein ausgeblendeter Name
  darauf stehen kann – bei `qualifying`, `sprint` und `race` zählt das Blatt des Termins, bei `table`, `scoreboard` und
  `other` (`SEASON_WIDE_KINDS`) die ganze Saison; `GET /api/reference-series/public/<spur>/<saison>/originals/<bild>?w=`
  liefert es nur dann (sonst 404), mit `Cache-Control: private, max-age=300`.
- **Bild-Erkennung:** Lesen speichert nichts. Das Ergebnisblatt merkt sich die gelesene Datei und lädt sie nach dem
  Übernehmen (`PUT …/results`) mit `origin=reading` hoch – „Nicht anhängen“ lässt sie weg.
- **Bleibt:** Die Bilder hängen an der Kennung des Termins (Verschieben nimmt sie mit), Archivieren löscht nichts.
- **Zählen:** `GET /api/admin/media/audit` → `reference_originals: {count, bytes}` aus der Datenbank; das
  Upload-Inventar zeigt den Ordner `reference-originals` als eigenen Bereich.

## Saison- und Teamtabelle per Bild (#1999)

Die Gesamttabelle des Veranstalters als Bild (etwa PRL: Pos · Team bzw. Fahrer · Flagge je Rennen · Punkte · Dif.).
Lesen: `services/result_image_table.py` (Bausteine aus `result_image_ocr`), Route `GET`/`POST
…/season-table/image?table=drivers|teams` in `routes/reference_result_image_routes.py` (nur Vorstand, nicht Team-Liga;
dieselben Grenzen, dasselbe Rate-Limit `result_image` und dieselbe Warteschlange wie Ergebnis-Bilder). `NOT_A_RESULT`
gilt hier nicht. Web: `SeasonTableSection.jsx`, `OfficialTeamTotals.jsx` (`imageBase`), `lib/seasonTable.js`
(`imageTable`, `imageTeamRows`).

- **Spalten aus den Daten:** `column_groups` über die Datenzeilen; die Überschriften (`TEMPLATE.labels`: Pos, Team bzw.
  Fahrer, Punkte, Dif.) geben die Art, sonst Inhalt und Lage (Text = Name, Zahlen davor = Platz, negative Zahlen =
  Abstand, letzte Zahlenspalte = Punkte, dazwischen Runden „Runde 1“ …). `detected`: `teams`, wenn die Namensspalte
  „Team“ heißt, `drivers` bei „Fahrer“/„Name“.
- **Zellen:** Seitenlesung, Streifen mit Whitelist `points` (`0123456789-`) und dritte Lesung; „--“ (auch als „=“
  gelesen) heißt nicht angetreten und ist sicher, sobald keine Lesung eine Zahl sieht. Widerspruch oder zu wenig
  Sicherheit: gelb (`uncertain` je Zeile, `read` das andere Gelesene).
- **Gegenproben** (`_check`): `Dif. = Punkte - Punkte des Ersten` bestätigt beide (ein verlorenes Minus wird gesetzt)
  oder macht beide gelb. Plätze laufen mit den Punkten; Platz 1 im Kasten ergibt sich aus 2 … n.
- **Schriftbild** (`_glyph_check`): dieselbe Zahl sieht in derselben Tabelle gleich aus. Gleicht die Tinte einer Zelle
  (freigestellt, auf feste Größe gebracht) einer Zelle mit anderem Wert (`GLYPH_CLOSE`), ist eine verlesen - etwa „23“,
  die alle Lesungen als „25“ nahmen: beide gelb, mit dem anderen Wert als Lesung. Verglichen wird nur mit wenigen
  Zellen (`GLYPH_REPRESENTATIVES`) der Werte, die genau eine Ziffer anders haben, in C (`ImageChops`) und im Zeitbudget
  des Bilds; reicht es nicht, bleibt der Rest gelb (`out_of_time`).
- **Summe** (`check_sums`, in der Route nach dem Abgleich der Namen): `Summe der Runden = Punkte` bestätigt die Zeile -
  nur Zellen mit eigener Lesung, eine ungelesene leere Zelle bleibt gelb.
  Sonst ein Hinweis an der Summe (`notes`). Nur die Fahrertabelle (`table=drivers`) macht dann die Zahlenzellen gelb -
  außer die Abweichung ist erklärt (`_sum_explainer` mit `season_table.explain_total`: Streichresultate nach den Regeln,
  Aktivitätspunkte, Anpassungen des Fahrers). Die Teamtabelle (`table=teams`, auch erkannt an der Spalte „Team“)
  rechnet „Punkte“ oft als aktuelle Besetzung (#1960): nur der Hinweis.
- **Namen** (`match_names`): unscharf (`result_image_match.similarity`) gegen die Teilnehmer samt Aliase und gelernter
  Schreibweisen (Fahrer) bzw. die Teams der Saison samt gelernter Team-Schreibweisen (`known_teams`: eigene,
  Standard-Teams, Teams der Blätter und der Teamwertung). Wie bei Ergebnis-Bildern (#2012) grün nur eindeutig
  (`name_sure` und `name_margin`), ein unbekannter Name immer gelb - auch ohne bekannte Namen.
- **Teamwertung laut Veranstalter** (`routes/reference_season_table_routes.py`): `POST …/team-totals/preview`
  (`{round_id?, totals, mode}`; ohne Runde die letzte gewertete mit Ergebnis) rechnet die Teamwertung nach der Runde mit
  den Werten danach und nennt je Team bisher, laut Bild, danach und `state` (`new`, `changed`, `same`, `kept`,
  `removed`, `team_changes`) sowie neue Teams. `mode`: `merge` (Vorgabe) ergänzt bzw. aktualisiert - Teams, die im Bild
  fehlen, bleiben; `replace` ersetzt (`merged_totals`). `PUT …/team-totals` (`{round_id, totals, mode,
  expected_version}`) rechnet dasselbe vom Stand mit der geprüften Version (sonst 409) und schreibt
  `official_team_totals` ins Blatt (Entwurf daneben bekommt dieselben Werte), Revision `team_totals`, Protokoll
  `reference_result.team_totals`, bei veröffentlichtem Blatt neu rechnen.
- **Original** (#1933): Lesen speichert nichts. Die Saisontabelle merkt sich die Datei und hängt sie nach dem
  Übernehmen mit `kind=table`, `origin=reading` an (`…/rounds/<termin>/originals`): bei der Fahrertabelle an die letzte
  Runde der Tabelle (`lastTableRound`, nur wenn etwas übernommen wurde), bei der Teamtabelle an die gewählte Runde, im
  Ergebnisblatt über `OfficialTeamTotals` → `onImage` an den Termin des Blatts. „Nicht anhängen“ lässt es weg.
- **Tests:** `backend/tests/season_table_image_fixture.py` zeichnet die Tabelle im PRL-Layout mit erfundenen Teams (12 ×
  17 Runden, eine Strafe); `test_result_image_table.py` prüft „stimmt oder gelb“ für jede Zelle.

## Art-Profil (#2024)

Jede Spur-Art hat ein Profil an einer Stelle: `backend/services/series_kinds.py` (`PROFILES`). Web, Verwaltung und
Server lesen es statt eigener Weichen je Art.

- **Teile:** `fields` (Ort `venue`, Land `country`, Läufe `session`, Rennergebnis `race_details`,
  schnellste Runde und Fahrer des Tages `race_extras`, F1-Boni `race_bonuses`, `team_scoring`, `start_number`,
  Turniertag `day_rounds`, `double_up`, Namen ohne Tag `name_tags`, Marken `marks`, `result_needs_day`,
  `original_kinds`), `vocab` (Termin `round_one`/`round_many`/`round_dative`, `progress_verb`, `next_round`,
  `code_prefix`, Person `person_one`/`person_many`/`club_people`, `place_title`, `standings_label`, `team_scoring`,
  `venue_label`, `no_round` „Noch kein Termin“, `open_round` „Termin folgt“), `default_rules` (vollständig über
  `normalize_rules`), `templates` (passende Punkteschema-Vorlagen), `placeholders` und `examples` für die Formulare.
- **Ausgeliefert:** `GET …/admin` → `kind_profiles` (alle Arten), `GET …/admin/series/<id>` → `profile` (auch für
  Captains), `GET …/results` → `series.profile`, Serienseite → `profile` und „Läuft gerade“ je Eintrag `profile` (beides
  `public_profile`: Art, Name, Felder, Begriffe). Profil im Mitgliederprofil: `appearances.unit_words`. Nur ergänzt -
  `unit`, `default_rules` und alle bisherigen Felder bleiben für die heutige App.
- **Rückfall im Web:** `frontend/src/lib/seriesKinds.js` (`kindWord`, `kindShows`, `kindList`) - fehlt das Profil
  (ältere Antwort), gibt jede Stelle ihren bisherigen Wert mit.
- **Turnierserie (TFT):** kein Ort, kein Land, kein Lauf. Der Server nimmt sie beim Anlegen und Ändern
  eines Termins nicht an (still übergangen, damit ältere Formulare keinen Fehler sehen), die Terminliste liest sie
  nicht, und öffentlich (Serienseite, Kalender, „Läuft gerade“) gehen sie leer hinaus (`reference_round_routes.public_round`).
  Eine Zeile ohne Datum ist ein offener Termin (Rennliga: nächster Wochentag). Neue Saison ohne Vorlage: TFT-Regeln
  (`TFT_RULES`: 5 Runden 8…1, Saisonpunkte 35-30-26 …, Vorrang Siege/Top 4/Countback, `double_up` aus). Vorlage `tft`;
  `formula_1` nur noch für die Rennliga (Migration 12, nur wenn die Vorlage unverändert ist).
- **Double Up als Schalter:** Regel `double_up` (Vorgabe aus) belegt den Haken „Double Up“ eines neuen Blatts vor.
- **Gewertet nur mit Datum:** `PUT …/results` mit `status: "published"` und `POST …/results/approve` für einen Termin
  ohne Datum brauchen `round_day` (JJJJ-MM-TT), sonst 422 mit `errors[0].code = "round_without_day"`, bevor etwas
  geschrieben ist. Der Tag kommt mit der gemerkten Uhrzeit an den Termin, er rückt vor die offenen Termine
  (Protokoll `reference_round.day_from_result`). Gilt, wo das Profil `result_needs_day` hat (nicht Team-Liga).
- **Datum nachtragen:** `POST …/rounds/dates` (`{items: [{id, day, time?}], expected_version}`) gibt mehreren Terminen
  ohne Datum ihren Tag in einem Vorgang (ohne Uhrzeit die gemerkte), sortiert sie ein und rechnet einmal neu
  (Protokoll `reference_round.dates`). Ein Termin mit Datum → 422 („Verschieben“).
- **„Läuft gerade“:** Sortiert wird heute → nächster Termin mit Datum → nächster Termin ohne Datum → kein Termin. Eine
  laufende Saison, die nur offene Termine hat, steht damit nicht hinter Saisons ohne kommenden Termin.

### So kommt ein neues Spiel dazu

1. **Passt es zu einer Art?** Rennen mit Plätzen und Zeiten → `racing`; Turniertage mit Runden und Lobbys → `series`.
   Die Team-Liga (`team_league`) ist ausgebaut (#2025): neu anlegen geht nicht mehr (`series_kinds.RETIRED_KINDS`) -
   Team-Ligen wie CoD kommen als Referenz mit Platz bzw. Ergebnis. Dann reicht im Admin eine neue Spur dieser Art, dazu eine
   Punkteschema-Vorlage in den Einstellungen (`settings.points_schemes`, Feld `kinds`), falls die Standardregeln nicht
   passen. Programmiert wird nichts.
2. **Andere Begriffe oder Felder?** Ein neuer Eintrag in `PROFILES` (und in `reference_series.SERIES_KINDS`, im Modell
   `ReferenceSeriesKind` und in `KIND_OPTIONS` im Web): Felder als Schalter, Begriffe, Standardregeln, Vorlagen,
   Platzhalter. Die Tests in `test_series_kinds_unit.py` prüfen, dass jedes Profil vollständig ist.
3. **Neues Feld oder neue Rechnung?** Erst dann wird programmiert: Feld im Ergebnisblatt bzw. Termin, Schalter in
   `FIELD_KEYS`, Rechnung in `scoring_rules`/`series_standings`. Die App liest das Profil mit dem App-Nachzug.
