# Liga

Abschnitte 1 bis 11 beschreiben die gebaute **Stufe 1**. Abschnitt 12 ist der Vertrag für den **Ausbau** (Epic #2211),
Abschnitt 13 die Feature-Matrix auf dem Stand nach Phase G.
Beispielwerte in Stufe 1 (Start 10.11., zehn Wochen, Best of 3, acht Teams, 3/1/0) sind Vorgaben von damals, keine festen
Regeln: Jede Season stellt sie selbst ein.

Stand Stufe 1: 28.10.2026, verbindlicher Vertrag für die Pakete P1–P6 des Epics #1621 (Entscheidungen 15.10. und 27.10.).
Zwei Worker bauen parallel darauf: **A** = P1 Liga-Rahmen und Admin, P2 Spielplan und Wertung, P5 Ligaseite;
**B** = P3 Co-Team als Teilnehmer, P4 Ergebnis je Map mit Aufstellung. Wer den Vertrag ändern will, ändert zuerst
dieses Papier (eigener Commit, der andere Worker zieht nach).

## 1. Grundidee

- **Eine Staffel ist ein Turnier** (`tournaments`, `format="league"`, Phase `stage_type="league"`). Spielwochen,
  Terminabstimmung, Melden/Bestätigen, 48-h-Automatik, Einspruch, kampflos und Tabelle kommen unverändert aus dem
  Turnierkern.
- Darüber liegt eine **dünne Liga-Schicht**: Liga (je Spiel) → Season → Liga N (Division) → Staffel A/B (Turnier).
- **Nur ergänzen, nichts umbauen.** Jedes neue Feld ist optional; fehlt es, verhält sich alles wie heute.
- Die Season ist **Vorlage**, das Staffel-Turnier trägt die geltenden Werte selbst (Kopie beim Anlegen). Der
  Turnierkern liest nur das Turnier, nie die Season.
- Namensgrenze: `seasons`, `season_service.py`, `season_routes.py` sind die **Jahreswertung**, `services/seasons.py`
  sind die **Jahreszeiten**. Alles Neue heißt `league_*` (Sammlungen, Services, Routen, Komponenten).

## 2. Datenmodell

Kennungen sind `id` (String, `new_id()`), Zeiten ISO in UTC, Kalendertage als `YYYY-MM-DD` (Wiener Kalender).
Jede Sammlung hat dazu `created_at`, `created_by`, `updated_at`.

### `leagues` (neu, Worker A)

| Feld | Typ | Pflicht | Vorgabe / Bedeutung |
| --- | --- | --- | --- |
| `slug` | str | ja | Teil der URL `/liga/<slug>/…`; Vorgabe der Slug des Spiels |
| `name` | str | ja | z. B. „CoD-Liga“ |
| `game_id` | str | ja | Spiel aus `games` |
| `participant_kind` | `"team"` \| `"solo"` | ja | `team` (Vorgabe, Co-Teams) oder `solo` (Spieler, 1 gegen 1; #1629, Abschnitt 12 „S.1 Solo-Liga“). Steht ab dem Anlegen fest; fehlt das Feld, gilt `team` |
| `description` | str | nein | |
| `status` | `"active"` \| `"archived"` | ja | `active` |
| `published_at` | ISO | nein | erste Sichtbarkeit einer Season (#2106); ab dann bleibt `slug` |
| `emblem_url`, `banner_url`, `banner_focus`, `accent_color` | str / dict / str | nein | Gestaltung (#2107, Abschnitt 11) |

Indizes: `id` eindeutig, `slug` eindeutig, `game_id`.

### `league_seasons` (neu, Worker A)

| Feld | Typ | Pflicht | Vorgabe / Bedeutung |
| --- | --- | --- | --- |
| `league_id` | str | ja | |
| `number` | int ≥ 1 | ja | 1 |
| `name` / `slug` | str | ja | „Season 1“ / `season-1` |
| `start_date` | datetime | ja | Beginn Spielwoche 1 (Di 10.11.2026 00:00 Wien) |
| `weeks_total` | int 1–52 | ja | **10** – Kalenderwochen inklusive Sperrwochen |
| `blocked_periods` | `[{start_date, end_date, label}]` | nein | `[]`; Season 1: 21.12.–3.1. „Weihnachtspause“ |
| `matchday_days` | int | ja | 7 (Spielwoche Di–Mo) |
| `default_match_weekday` / `default_match_time` | int 0–6 / „HH:MM“ | ja | 6 / „20:00“ (So 20:00 Wien) |
| `round_robin_legs` | 1 \| 2 | ja | **1** (nur Hinrunde) |
| `max_staffel_size` | int 2–20 | ja | 8 |
| `best_of` | 1, 3, 5, 7 | ja | 3 (Fabian legt fest) |
| `team_size` | int ≥ 1 | ja | 4 (Spieler je Map) |
| `min_squad_size` | int ≥ `team_size` | ja | = `team_size` |
| `game_mode_order` | `[str]` | nein | `[]` = Modus je Map frei; sonst Modus je Position (zyklisch) |
| `map_repeat` | `"never"` \| `"other_mode"` \| `"always"` | ja | `"other_mode"`: dieselbe Map in einer Serie nur in einem anderen Modus (#2096); `"never"` jede Map einmal, `"always"` frei |
| `pool_min_maps` | `[{mode, min_maps}]` | nein | fehlt = abgeleitet aus Reihenfolge, Best of und `map_repeat` (C.2, Abschnitt 12) |
| `scoring_rules` | dict | ja | neue Seasons `league_default_rules()` aus `services/scoring_rules.py`; gelesen werden `match_points` und `table_tiebreakers`, seit E.1 auch `head_to_head_criteria`, `allow_draws`, `forfeit_score`, `exit_rule` (Abschnitt 12) |
| `result_confirm_hours` | int 1–336 | ja | 48 |
| `lineup_amend_hours` | int 1–336 | ja | 48 – Nachtragsfrist der eigenen Aufstellung nach dem Ergebnis |
| `match_schedule_response_hours` | int 1–720 | nein | 72 – Antwortfrist auf Terminvorschläge (#2106, F3); fehlt (Seasons von vorher) = jede Staffel behält ihre |
| `rules_text` | str (Markdown) | nein | Regeltext der Season - Altbestand; seit #2267 ohne Eingabefeld, die Season-Seite zeigt ihn nur noch zum Lesen, solange es kein Regelwerk gibt |
| `registration_deadline` | Kalendertag | nein | Meldeschluss, nur Anzeige (Season 1: 6.11.) |
| `visibility` | `"off"` \| `"admins"` \| `"members"` \| `"public"` | ja | **`off`** |
| `status` | `"draft"` \| `"active"` \| `"completed"` \| `"archived"` \| `"cancelled"` | ja | `draft`. `cancelled` (#2607) setzt nur „Season absagen“, zurück nur „Absage zurücknehmen“ (#2745), siehe Abschnitt 12 |
| `cancel_reason`, `cancelled_at`, `cancelled_by`, `status_before_cancel` | str, ISO, str, str | nein | Absage (#2607): Grund und Zeit stehen öffentlich da, wer abgesagt hat nicht. Fehlt = nicht abgesagt (nie oder zurückgenommen) |
| `cancelled_predecessor_id` | str | nein | Absage einer Folge-Season (#2607): die frühere `predecessor_id`, damit der Vorgänger wieder eine Folge-Season bekommen kann (`predecessor` bleibt zur Anzeige) |
| `cancel_history` | Liste | nein | Zurückgenommene Absagen (#2745): je Eintrag `cancel_reason`, `cancelled_at`, `cancelled_by`, `status_before_cancel`, `restored_at`, `restored_by`, `restore_reason`, `predecessor_id`, `predecessor_restored`, `predecessor_taken_by`. Nie öffentlich, geht nicht in eine Folge-Season |
| `emblem_url`, `banner_url`, `banner_focus` | str / dict | nein | überschreiben die der Liga (#2107, Abschnitt 11) |
| `prizes` | `[{place, text, image_url}]` | nein | Gewinne der Season (#2107) - reine Anzeige |

Map-Pool der Season: in `map_pools` mit neuem Scope **`league_season`** (`scope_id` = Season-ID), gleiche Versionen
und Prüfungen wie heute (`services/map_pools.py`, `SCOPES` um `league_season` ergänzen).
Indizes: `id` eindeutig, (`league_id`, `number`) eindeutig, (`league_id`, `slug`) eindeutig, `status`.

### `league_divisions` (neu, Worker A)

| Feld | Typ | Pflicht | Vorgabe / Bedeutung |
| --- | --- | --- | --- |
| `league_id`, `season_id` | str | ja | |
| `level` | int ≥ 1 | ja | „Liga N“; (`league_id`, `level`) ist die dauerhafte Stufe über Seasons |
| `nickname` | str ≤ 40 | nein | Beiname: Anzeige „Liga 1 · Elite“ |
| `display_name` | str ≤ 40 | nein | Freier Name statt „Liga N“ (#2405), z. B. „Premier Division“ → „Premier Division · Elite“. Leer heißt „Liga N“. Alle Flächen (Ligaseite, TV, PDF, Profile, Abzeichen, App) lesen den Namen aus `services/league_division_name.py`; die Stufe bleibt `level`. Ein Staffel-Titel nimmt den Namen beim Anlegen |
| `overrides` | dict | nein | Abweichung von der Season nur für `best_of`, `team_size`, `min_squad_size`, `max_staffel_size`, `scoring_rules`, `match_schedule_response_hours`, dazu die Plattform `allowed_platforms`, `crossplay`, `input_device` (#2270, B.3) |
| `status` | `"active"` \| `"archived"` | ja | `active` |
| `prizes` | `[{place, text, image_url}]` | nein | eigene Gewinne (#2107); fehlt = die der Season |
| `zones` | dict | nein | Auf- und Abstieg (F.2): `promote`, `relegate`, `playoff_promote`, `playoff_relegate` je Staffel, dazu optional `promote_best`, `relegate_worst` über alle Staffeln (#1627). Fehlt = 1/1 |
| `zone_decisions` | dict | nein | Entscheide der Leitung bei Gleichstand über Staffeln hinweg (#1627, F.2), je `kind` einer. Geht nicht in die Folge-Season |
| `draw` | dict | nein | Los auf mehrere Staffeln (#1623, B.4): Entwurf oder übernommenes Los dieser Liga N mit Seed, Eingabe, Ergebnis, Tauschen und Verlauf. Fehlt = nie gelost. Geht nicht in die Folge-Season und steht nicht in `GET …/seasons/{id}` |

Indizes: `id` eindeutig, (`season_id`, `level`) eindeutig.

### Staffel-Turnier: neue Felder an `tournaments` (Worker A)

| Feld | Typ | Pflicht | Bedeutung, Verhalten ohne Feld |
| --- | --- | --- | --- |
| `league_context` | `{league_id, season_id, division_id, staffel}` | nein | `staffel` = „A“, „B“ …; **fehlt bei allen anderen Turnieren** (nie `null` schreiben). Nur der Liga-Service setzt es, `TournamentUpdate` nimmt es nicht an |
| `round_robin_legs` | 1 \| 2 | nein | fehlt = 2 (Hin- und Rückrunde wie heute) |
| `matchday_blocked_weeks` | `[int]` | nein | gesperrte Kalenderwochen ab `start_date` (1-basiert); fehlt = `[]`. Gesperrt ist eine Woche, wenn mehr als die Hälfte ihrer Tage in einer Sperrzeit liegt (Season 1: Wochen 7 und 8; der Montag 21.12. allein sperrt Woche 6 nicht) |
| `blocked_periods` | `[{start_date, end_date, label}]` | nein | Kopie der Sperrzeiten der Season (Wiener Kalendertage); für `blocked_period_at` und Fristen; fehlt = keine |
| `matchday_weeks_total` | int | nein | Wochenbudget für „Runden ≤ aktive Wochen“; fehlt = keine Prüfung |
| `scoring_rules` | dict | nein | normalisiert; fehlt = heute fest 3/1/0 mit Reihenfolge Punkte, Siege, Differenz |
| `game_mode_order` | `[str]` | nein | fehlt = frei |
| `map_repeat` | str | nein | fehlt = `"other_mode"` |
| `lineup_amend_hours` | int | nein | fehlt = 48 |
| `min_squad_size` | int | nein | Mindestkader fürs Zuteilen (B); fehlt = `team_size` |

Beim Anlegen kopiert A aus Season (und `overrides`) in vorhandene Felder: `game_id`, `format="league"`,
`team_mode="team"`, `team_size`, `min_squad_size`, `best_of`, `max_participants=max_staffel_size`, `min_participants=2`,
`start_date`, `end_date` (Ende der letzten Woche), `matchday_days`, `default_match_weekday`, `default_match_time`,
`result_confirm_hours_league`, `rules`, `result_entry_mode="player_confirmed"`, `registration_enabled=false`,
`discord_registration=false`, `discord_skip=true`, `season_weight=0`, Sichtbarkeit (Abschnitt 10). Den Pool speichert
A als Version im Scope `tournament` (gleiche Maps wie die Season) – `effective_pool` bleibt unverändert.
Titel „CoD-Liga Season 1 · Liga 1 · Staffel A“, Slug `<liga>-<season>-liga-1-a`.
Indizes: `league_context.season_id` (partiell, nur mit Feld); (`league_context.division_id`, `league_context.staffel`)
eindeutig, partiell.

### Co-Team und Anmeldung (Worker B)

| Sammlung.Feld | Typ | Pflicht | Bedeutung |
| --- | --- | --- | --- |
| `team_squads.captain_id` | str | nein | Mitglied des Co-Teams (`member_ids`) |
| `team_squads.vice_captain_id` | str | nein | Mitglied, ≠ `captain_id` |
| `tournament_registrations.squad_id` | str | nein | Co-Team; fehlt = Anmeldung wie heute |
| `tournament_registrations.squad_name` | str | nein | Schnappschuss des Co-Team-Namens |
| `tournament_registrations.league_squad_key` | str | nein | `<season_id>:<squad_id>`, eindeutig (sparse) – ein Co-Team je Season nur in einer Staffel; nur mit `league_context`; folgt jedem Statuswechsel: nicht aktiv (abgelehnt, nicht erschienen, Austritt, Disqualifikation) = weg, wieder aktiv = neu gesetzt, sonst 409 |

Eine Co-Team-Anmeldung: `team_id` = Hauptteam, `squad_id`, `display_name` = „Lions · Lions B“,
`registration_type="team"`, `registered_via="league_assign"`, `user_id=None`, `status="approved"`,
`identity_key = "<tid>:team:<team_id>"` (unverändert – damit erzwingt der vorhandene eindeutige Index „zwei Co-Teams
desselben Hauptteams nie in derselben Staffel“). `lineup`/`substitutes` (Team am Spieltag, #1192) bleiben leer;
„Team am Spieltag“ (`/api/team-day`) gilt für Co-Team-Anmeldungen nicht.
Indizes: `tournament_registrations.squad_id` (partiell), `team_squads.captain_id` und `.vice_captain_id` (sparse).

### Liga-Kader: Spiel-ID je Season (`league_rosters`, #2108)

Liga-Spieler brauchen die Pflicht-IDs des Spiels aus dem Profil (z. B. Activision-ID inklusive `#`). Wie im Profil
und bei der Turnieranmeldung gilt die ID des Hauptspiels für seine Versionen (`tournament_common._enrich_game_identity`,
`_required_game_fields`, `_profile_player_ids`). Spiele ohne Pflicht-ID berühren nichts davon.

| Feld | Typ | Bedeutung |
| --- | --- | --- |
| `season_id`, `user_id` | str | ein Eintrag je Person und Season (eindeutig); Index `user_id` |
| `league_id`, `game_id` | str | zur Einordnung |
| `player_ids` | `{key: Wert}` | nur die Pflicht-IDs, die in der Season gelten; leer = noch keine festgehalten |
| `id_text` | str | Anzeige, z. B. „Testloewe#1234567“ |
| `locked_at`, `locked_via`, `locked_by` | | wann und wodurch festgehalten: `assign`, `squad_join`, `lineup`, `approval`, `backfill` |
| `added_at`, `added_via`, `added_by` | | wann die Person in den Kader kam |
| `squad_ids` | `[str]` | Co-Teams, mit denen die Person in der Season im Kader stand |
| `late_squad_ids` | `[str]` | Co-Teams, in die sie nach dem Stichtag kam – dort wartet sie auf Freigabe |
| `approvals` | `[{at, by, reason, old_text, new_text, was}]` | Protokoll der Freigaben durch die Liga-Leitung |

Season-Feld `league_seasons.roster_deadline` (Wiener Kalendertag, optional, Vorgabe: keiner): Stichtag für neue
Spieler. Gesetzt in der Kaderübersicht der Season (`PUT /api/admin/leagues/seasons/{id}/roster-settings`), nicht im
Season-Formular; der Turnierkern liest es nicht.

Ablauf (`services/league_roster.py`):

- **Zuteilen** eines Co-Teams: jedes Mitglied bekommt einen Eintrag; mit vollständiger ID im Profil wird sie
  festgehalten. Fehlt sie, steht der Eintrag leer, Spieler und Verantwortliche des Co-Teams bekommen eine Nachricht
  (Art `tournament_registration`); der Dialog warnt vorab mit Namen. Zuteilen geht trotzdem.
- **Aufnahme** in ein zugeteiltes Co-Team einer laufenden Staffel (`PATCH /api/teams/{id}/squads/{id}`): ebenso, auch
  die Nachricht an Spieler und Verantwortliche – je Person einmal, ebenso für „wartet auf Freigabe“ (#2202).
  Der **Stichtag gilt je Co-Team**: wer danach in ein Co-Team kommt, in dem er in der Season noch nicht stand, wartet
  dort auf Freigabe (`late_squad_ids`) – auch mit schon festgehaltener ID aus einem anderen Co-Team; die ID bleibt
  dieselbe, im bisherigen Co-Team spielt er weiter. Der Wiedereintritt ins selbe Co-Team ist nicht „spät“; das
  Zuteilen eines Co-Teams durch die Leitung hebt es für dieses Co-Team auf.
- **Erstes Aufstellen**: wer die ID erst später eingetragen hat, bekommt sie festgehalten, sobald die Aufstellung
  gespeichert ist (Meldung, gehaltenes oder geschriebenes Ergebnis der Turnierleitung, Nachtrag) – nur, solange noch
  keine festgehalten ist (`locked_at: null`); zwei gleichzeitige Meldungen überschreiben sich nicht.
- **Nachzug** (Migration 17 `league_roster_backfill`, idempotent): Co-Teams, die vor dem Kader zugeteilt wurden,
  bekommen ihre Einträge mit Co-Team (und festgehaltener ID, wo sie im Profil steht).
- **Altbestand bei Korrekturen:** Wer auf einer Map schon in der gespeicherten Aufstellung der Seite steht (Maps des
  Spiels, letzte Meldung je Seite, gehaltenes Ergebnis), bleibt aufstellbar – Korrektur und Nachtrag scheitern nicht
  an ihm. Neu aufstellen lässt sich auf dieser Map nur, wer eine gültige ID hat.
- Danach gilt die festgehaltene ID die ganze Season – Matchseite, Ergebnis-Fenster, Lobby. Eine **neue ID** gilt erst
  nach der Freigabe der Liga-Leitung (`POST /api/admin/leagues/seasons/{id}/roster/{user_id}/approve` mit Grund ≥ 5
  Zeichen; übernimmt die aktuelle ID aus dem Profil; Protokoll in `approvals` und `audit_logs`).
- Stand je Person (`league_roster.status`): `locked` (festgehalten), `pending` (im Profil, wird beim ersten Aufstellen
  festgehalten), `missing` (fehlt), `late` (wartet im Co-Team der Seite auf Freigabe), `banned` (Konto gesperrt, geht
  jedem anderen Stand vor, auch bei Spielen ohne Pflicht-ID; #2202), `free` (Spiel ohne Pflicht-ID). Aufstellbar sind
  `locked`, `pending` und `free`. Die Freigabe hebt jedes „spät“ auf, nie die Sperre.
- **Sichtbarkeit:** die IDs der Spieler stehen im Block `league` der Matchseite (`roster[].game_id_text`,
  `lobby_ids`) nur für Beteiligte des Spiels und die Turnierleitung – wie Aufstellungen. Die eigene ID je laufender
  Season steht unter `GET /api/me/league-ids` (Hinweis im Profil). Die Kaderübersicht
  (`GET /api/admin/leagues/seasons/{id}/roster`) sieht nur, wer das Liga-Recht „Kader prüfen“ hat.
- **Datenschutz:** Die Auskunft enthält `league_rosters`; das Löschen des Kontos löscht die Einträge
  (`account_erasure.PURGED`) – Aufstellungen und Ergebnisse bleiben ohne sie.

### Ergebnis je Map am Spiel (`matches_v2`, Worker B)

| Feld | Typ | Bedeutung |
| --- | --- | --- |
| `games` | `[MatchGame]` | geltende Maps des Spiels, geschrieben beim Bestätigen (Konsens, 48-h-Automatik) oder von der Turnierleitung |
| `reports[].games` | `[MatchGame]` | Sicht der jeweiligen Meldung, bis zur Bestätigung |
| `lineup_user_ids` | `[str]` | Vereinigung aller Aufstellungen aus `games` und offenen `reports[].games` – für die Doppel-Einsatz-Prüfung |
| `lineups_missing` | `[registration_id]` | Seiten ohne Aufstellung (App-Bestätigung, Automatik) |
| `map_pool_id` | str | vorhanden (#1616); B setzt es beim ersten Melden mit Maps, wenn leer |

`MatchGame`:

| Feld | Typ | Pflicht | Regel |
| --- | --- | --- | --- |
| `position` | int 1…`best_of` | ja | lückenlos ab 1 |
| `mode` | str | wenn der Pool Modi hat | Modus des Spiels; bei `game_mode_order` genau der Modus dieser Position |
| `map_id` | str | ja | aus dem geltenden Pool (`map_pools.effective_pool` + `map_pools.allowed(pool, mode, map_id)`) |
| `map_name`, `map_image_url`, `mode_label` | str | – | Schnappschuss, setzt der Server aus dem Pool, nie aus der Eingabe |
| `winner_registration_id` | str | ja | eine der beiden Anmeldungen des Spiels |
| `scores` | `{registration_id: Zahl ≥ 0}` | nein | Punkte der Map (z. B. Hardpoint 250:180) |
| `lineups` | `{registration_id: [user_id]}` | je Seite | genau `team_size` verschiedene Mitglieder des Co-Teams der Seite (Kader laut `match_audience.roster_ids`, nur wer noch im Hauptteam ist) |

Meldung (`models.py`, Abschnitt Matches): `MatchScoreReport.games: Optional[List[MatchGameReport]]` mit
`{position, mode, map_id, winner_registration_id, scores, lineup}` – `lineup` ist die **eigene** Seite.
Admin: `MatchV2ResultSubmit.games` (optional, mit `lineups` beider Seiten, je Seite freiwillig – fehlende Seiten landen
in `lineups_missing`). Ohne `games` bleiben die Maps des Spiels; passt ein korrigierter Stand nicht mehr zu ihnen,
fallen sie weg. Nachtrag: `PUT /api/matches/{id}/lineups` mit `{games: [{position, lineup}]}` für jede Map der eigenen
Seite; die Turnierleitung nennt zusätzlich `registration_id` und `reason`. Index: `matches_v2.lineup_user_ids`
(sparse, Mehrfachwert). Die Matchseite liefert dazu den Block `league` (Pool, Kader der eigenen Seite, Maps mit
Namen der Aufgestellten, Meldungen beider Seiten, `can_amend_lineup`, `amend_until`).

### Protokoll (`audit_logs.action`)

`league.create|update`, `league.season.create|update`, `league.season.map_pool.save|clear`,
`league.division.create|update`, `league.staffel.create`, `league.staffel.sync` (A) · `team.squad.roles`, `league.squad.assign|remove` (B) ·
`league.player.assign|remove` (Person in einer Solo-Staffel, #1629: Anmeldung, Konto, Anzeigename) · `match.games.report`,
`match.lineup.amend`, `match.games.correct` (B) · `league.delete`, `league.season.delete`, `league.division.delete`,
`league.staffel.delete` (#2106, mit `reason` und den Kennungen dessen, was mitging) · `league.roster.approve` (neue
Spiel-ID freigegeben, mit Grund, ohne die ID selbst), `league.season.roster_deadline` (#2108) · `league.season.status`
(Season folgt dem Start der ersten Staffel), `match.plan.change` (Termin, Best of je Spiel mit `from`/`to`),
`match.no_show.cleared` (alter Vorschlag abgeräumt) (#2201) · `match.lineup.both_sides_kept` (Korrektur oder Nachtrag ließ
Altbestand auf beiden Seiten durch, nur mit `match_id` und Anzahl, ohne Personen; #2202) · `league.season.late_extension` (Nachmeldefrist
verlängert, mit Grund), `league.staffel.late_entry` (Spiele einer Nachmeldung angelegt; #2422) · `league.draw.create|redraw|swap|discard|apply`
(Los auf mehrere Staffeln einer Liga N, #1623: Seed, Zählung, Grund; `apply` mit der ganzen Verteilung) ·
`league.zone.decision`, `league.zone.decision.clear` (Gleichstand über Staffeln hinweg entschieden bzw. zurückgenommen, #1627: Art, Grund, wer gewählt ist) ·
`league.season.start_rights`, `league.start_right.accept|expire|fill|pass|announce` (Startrechte für die nächste Season, #1627, F.2a) ·
`league.season.cancel` (Season abgesagt, #2607: Grund, Anträge, Staffeln, Zahl der Nachrichten, Stand davor; dazu je Antrag
`league.application.reject` und je Staffel `tournament.status.change` mit `via: "season_cancel"`) · `league.season.restore` (Absage
zurückgenommen, #2745: Grund, Stand, Grund der Absage, zurückgeholte Anträge und Staffeln, Zahl der Nachrichten, Vorgänger, Hinweise; dazu je
Antrag `league.application.restore` und je Staffel `tournament.status.change` mit `via: "season_restore"`) · `league.staffel.restore`
(Absage einer einzelnen Staffel zurückgenommen, #2766: Grund, Stand, Grund der Absage, geraten ja/nein, Zahl der Anmeldungen und
Nachrichten, fortgesetzt; dazu `tournament.status.change` mit `via: "staffel_restore"`).

## 3. Einstellbar statt fest

| Wert | Ebene | Vorgabe |
| --- | --- | --- |
| Wochen gesamt, Sperrzeiten, Spielwoche, Standardtag/-zeit | Season | 10 · keine · 7 Tage · So 20:00 |
| Runden (1 = Hinrunde, 2 = Hin/Rück) | Season | 1 |
| Staffelgröße max., Best of, Teamgröße, Mindestkader | Season, Liga N überschreibt | 8 · 3 · 4 · 4 |
| Punkte Sieg/Remis/Niederlage, Gleichstand, Remis, Default-Win, Ausscheiden (E.1) | Season (`scoring_rules`), Liga N überschreibt | neue Seasons 3/0/0 · direkter Vergleich, Differenz, Maps, Leitung · kein Remis · Best of · alle Spiele für die Gegner (ältere: 3/1/0 · `score_diff`, `score_for`) |
| Punkteart: Sieg/Remis/Niederlage oder gewonnene Maps (E.1, #2312) | Season (`scoring_rules.match_points_mode`) | Sieg/Remis/Niederlage (`result`) |
| Modus je Position | Season | frei |
| Bestätigungsfrist, Aufstellungs-Nachtrag | Season | 48 h · 48 h |
| Antwortfrist auf Terminvorschläge (#2106) | Season, Liga N überschreibt | 72 h |
| Map-Pool | Season (`league_season`) | keiner = keine Liga-Meldung möglich |
| Ergebnisregel je Modus, Punkte je Map Pflicht (C.3) | Season (`result_rules`, `scores_required`) | Kopie der Modi · an (nur neue Seasons) |
| Regeltext, Meldeschluss, Sichtbarkeit | Season | leer · leer · aus |
| Selbstanmeldung: Fenster, Startplätze, Warteliste, Zulassung, zwei Co-Teams, Datenschutz-Hinweis (#2205, Abschnitt 12) | Season | keine · keine · an · alle Konten · nein · Platzhalter |
| Nachmeldefrist nach dem Season-Start, Verlängerung mit Grund (#2422, B.4) | Season (`late_registration_days`, `application_late_extension`) | 14 Tage · keine |
| Plattform: Feld, erlaubte Plattformen, Crossplay, Eingabegerät (#2270, B.3) | Season (Feld), Liga N überschreibt den Rest | keines · alle · keine Angabe · keine Angabe |
| Veto: an/aus, Team A (Heim oder Los), Zeit je Schritt, Schrittfolge (D.3, #1618) | Season (`veto_rules`) | an · Heim · 60 s · Vorschlag aus Modusfolge und Best of, zieht mit dem Pool nach, bis einmal von Hand gespeichert (ältere Seasons ohne Feld: aus) |
| Veto: Vorgabe der Woche – je Spielwoche und Modus eine Map aus dem Pool (D.3, #2326) | Season (`veto_presets`), gilt ohne Übertragen für alle Staffeln | keine – solange sie für eine Woche fehlt, beginnt das Veto dort nicht |

Season-Änderungen wirken erst über „Vorgaben auf Staffeln übertragen“ (`league.staffel.sync`, A): Termine und
Kalender nur vor dem Start, Best of/Teamgröße/Punkte nur vor dem ersten Ergebnis, Sichtbarkeit und Regeltext immer.
Ausnahme: die **Sichtbarkeit** (`visibility`, `is_public`) schreibt schon das Speichern der Season auf alle ihre
Staffeln, auch gesperrte („aus“ heißt sofort aus).
Genau (`services/league_service.SYNC_GROUPS`): **immer** (auch gesperrte Staffeln) `visibility`, `is_public`, `rules`
und der Map-Pool (neue Version im Scope `tournament`, nur wenn er sich unterscheidet – Spiele mit festgehaltenem Pool
behalten ihren; hat die Season keinen Pool mehr, wird die Kopie nur vor dem ersten Ergebnis entfernt);
**laufend** (auch nach Start und Ergebnis, nicht bei gesperrten Staffeln) `match_schedule_response_hours` – sie gilt nur
für neue Terminvorschläge; trägt weder Season noch Liga N den Wert (Seasons von vor #2106), bleibt der der Staffel;
**Punkteart** (Gruppe `table_points`, #2312, E.1): nach dem ersten Ergebnis nur, wenn sich `match_points_mode` von der
Staffel unterscheidet, dann mit `table_tiebreakers` und `forfeit_score` – nicht bei gesperrten oder beendeten Staffeln;
**vor dem Start** (Status `draft` bis `check_in`) `start_date`, `end_date`, `matchday_days`, `default_match_weekday`,
`default_match_time`, `round_robin_legs`, `matchday_blocked_weeks`, `matchday_weeks_total`, `max_participants` – nur
wenn die Prüfung „Runden ≤ aktive Wochen“ passt und nicht schon mehr Teams angemeldet sind; **vor dem ersten Ergebnis**
`best_of`, `team_size`, `min_squad_size` (immer gemeinsam mit `team_size`), `scoring_rules`, `game_mode_order`, `map_repeat`,
`result_confirm_hours_league`, `lineup_amend_hours`. `min_squad_size` steht damit am Turnier (Season bzw. Liga N, mindestens `team_size`); B liest es
beim Zuteilen dort.

**In der Staffel nur lesend (#2109):** Die Staffel-Seite (#2262, **Einstellungen → Aus der Season**) zeigt die Season-Werte (Spiel, Start/Ende,
Spielwoche und Standardtermin, Teamgröße, Staffelgröße, Best of, Bestätigungsfrist, Sichtbarkeit, Regeltext, Map-Pool)
nur zum Lesen mit „kommt aus der Season“ und einem Link zur Season; was es in der Liga nicht gibt (Anmeldung, Check-in,
Discord, Preise, Jahreswertung, Seeding, Weiterkommen, Vor Ort), fehlt. `update_tournament` lehnt Änderungen daran ab
(`services/staffel_guard.STAFFEL_LOCKED_FIELDS`, Meldung „Kommt aus der Season – dort ändern und übertragen.“ bzw.
„Gibt es in einer Liga-Staffel nicht.“/„Steht bei einer Liga-Staffel fest.“; derselbe Wert stört nicht). Das
Übertragen (`sync_staffel`, `apply_visibility`) schreibt direkt und bleibt davon unberührt. Seit #2106 kommt auch die
**Antwortfrist auf Terminvorschläge** (`match_schedule_response_hours`) aus der Season und ist in der Staffel gesperrt. Dazu:
`POST /status` kennt für Staffeln nur Entwurf, Live, Pausiert, Beendet, Ergebnisse veröffentlicht, Archiviert und
Abgesagt; `POST /registrations` (Turnierleitung) nimmt keine Teilnehmer an - nur „Co-Team zuteilen“; Löschen geht nur
vor dem Start ohne festen Spielplan, danach „Abgesagt“ oder „Archiviert“. Für alle Turniere gilt: `status` per PATCH
nur, wenn er sich nicht ändert - der Status wechselt über `POST /status` (Ablauf mit Prüfungen und Protokoll).

**Korrigieren, archivieren, löschen (#2106):** Eine Liga ändert Name, Beschreibung und Stand jederzeit; das Spiel nur,
solange keine Season eine Staffel hat (beim Wechsel leert der Server `game_mode_order` der Seasons, der Map-Pool gilt
danach als „anderes Spiel“); die Adresse (`slug`) nur vor der ersten Veröffentlichung (`published_at` oder eine Season
mit Sichtbarkeit ≠ `off`). Liga, Season und Liga N lassen sich löschen, wenn jede Staffel darunter eine **leere
Entwurfs-Staffel** ist (`staffel_guard.staffel_cascade_problem`: die Löschsperre `staffel_delete_problem` und kein
zugeteiltes Co-Team) und jede betroffene Season noch `draft` ist; die leeren Staffeln (samt Phasen, Vorschau-Spielen,
Map-Pool-Kopien) gehen mit, ebenso der Map-Pool der Season. Sonst antwortet der Server 409 „Löschen geht nicht: … Archivieren
statt löschen“; `GET …/delete-plan` liefert vorher Auflistung und Gründe. Eine Staffel allein löscht die Season-Seite mit
derselben Sperre wie die Turnierverwaltung (`staffel_delete_problem`). Löschen verlangt einen Grund (mindestens fünf
Zeichen), der im Protokoll steht. `delete_tree` arbeitet alles oder nichts: erst die Schreibsperren aller Staffeln
(ist eine belegt: 409, nichts gelöscht), dann unter allen Sperren neu prüfen, dann löschen; jede Staffel steht einzeln
als `league.staffel.delete` (mit `with`/`with_id`) im Protokoll. Kommt beim Löschen der Staffeln gleichzeitig eine
Staffel, Liga N oder Season dazu, bricht es danach mit 409 ab und lässt alles darüber stehen. Migration 16
(`league_published_at`) trägt `published_at` für Ligen nach, deren Season sichtbar ist oder nicht mehr Entwurf.

## 4. Rechte

Angelehnt an `services/match_audience.py` (Verantwortliche/Spieler) und `services/league_permissions.py` (Bereich Ligen und
Zuständige, seit #2203, Rechte-Matrix in Abschnitt 12). Die Spalte „Liga-Recht“ heißt: Bereich `leagues` oder die passende
Zuständigkeit dieser Liga, beides mit Zwei-Faktor. Der Bereich `tournaments` gibt in Staffeln nichts mehr.

| Aktion | Liga-Recht | Hauptteam-Leitung (Leitung, Co-Leitung) | Captain | Vertreter | Mitglied Co-Team |
| --- | --- | --- | --- | --- | --- |
| Liga, Season, Liga N, Staffel anlegen/ändern, Spielplan, Start | ja | – | – | – | – |
| Co-Team zuteilen/entfernen | ja | – | – | – | – |
| Spiel-ID freigeben, Stichtag für neue Spieler (#2108) | ja | – | – | – | – |
| Co-Team-Kader, Captain/Vertreter, Status, Löschen, solange es in einer nicht beendeten Staffel spielt (mit Protokoll) | `roster` | ja | – | – | – |
| Eigene Rolle abgeben (`PUT …/roles` nur mit dem eigenen Feld auf `null`, #2110) | – | – | ja | ja | – |
| Termin vorschlagen/annehmen | ja | nur Fallback¹ | ja | ja | – |
| Ergebnis melden, bestätigen, Einspruch | ja | nur Fallback¹ | ja | ja | – |
| Eigene Aufstellung nachtragen (bis `lineup_amend_hours`) | jederzeit, mit Grund | nur Fallback¹ | ja | ja | – |
| Ergebnis/Maps korrigieren (`force` + Grund) | ja | – | – | – | – |
| Matchchat, Spiel-Hinweise | ja | ja | ja | ja | ja |
| Ligaseite lesen | immer | nach Sichtbarkeit | nach Sichtbarkeit | nach Sichtbarkeit | nach Sichtbarkeit |

¹ Hat ein Co-Team weder Captain noch Vertreter, handelt die Hauptteam-Leitung (niemand sperrt sich aus). Ein gesperrtes
Konto zählt nicht als Captain oder Vertreter (#2202).
Umsetzung B: Für Anmeldungen mit `squad_id` gilt in `match_audience` – Verantwortliche = `captain_id`,
`vice_captain_id` (sonst Leitung und Co-Leitung des Hauptteams); Spieler = `member_ids` des Co-Teams plus
Verantwortliche plus Leitung und Co-Leitung des Hauptteams (Zeile „Matchchat, Spiel-Hinweise“), nicht die übrigen
Mitglieder des Hauptteams; im Matchchat schreibt der ganze Kader des Co-Teams; `responsible_registration` findet
Anmeldungen auch über Co-Teams, deren Captain/Vertreter man ist. Aufrufer mit eigener Projektion der Anmeldung lesen
`squad_id` mit. Anmeldungen ohne `squad_id` behalten exakt das heutige Verhalten (Regressionstests Pflicht).

## 5. Regeln und Prüfungen (Server, mit deutscher Meldung)

| Regel | Wann | Wer |
| --- | --- | --- |
| Co-Team gehört zum Hauptteam (`team_squads.team_id`), ist `active`, `game_id` gehört zum Spiel der Liga: Hauptspiel und Versionen zählen zusammen (ohne `game_id` am Co-Team: passt; `game_id` prüft der Server gegen `games`, in laufender Staffel nur innerhalb des Hauptspiels änderbar, #2128) | Zuteilen | B |
| Kader ≥ `min_squad_size` der Staffel (fehlt = `team_size`; nie kleiner als `team_size`), alle Mitglieder im Hauptteam | Zuteilen | B |
| Zwei Co-Teams desselben Hauptteams nie in derselben Staffel | Zuteilen (Index `identity_key`) | B |
| Ein Co-Team je Season nur in einer Staffel (`league_context.season_id`) | Zuteilen | B |
| Staffel nicht voller als `max_participants` | Zuteilen | B |
| Captain und Vertreter sind Mitglieder, verschieden; Entfernen aus Kader und Hauptteam erst nach Neuvergabe | Rollen, Kader, Team | B |
| Co-Team mit Anmeldung (jeder Status) in einer nicht beendeten Staffel nicht löschbar, sein Hauptteam nicht auflösbar | Löschen, Auflösen | B |
| Runden ≤ aktive Wochen: `(n−1 bei gerader, n bei ungerader Zahl) × round_robin_legs ≤ weeks_total − Sperrwochen` | Staffel anlegen, Spielplan | A |
| Heimrecht fair: Differenz Heim/Auswärts je Team ≤ 1 bei `round_robin_legs=1`; bei 2 Ausgabe unverändert | Spielplan | A |
| Terminvorschlag nicht in einer Sperrzeit | Vorschlagen | B ruft A-Helfer |
| Liga-Spiel: Erstmeldung nur mit `games` und eigener Aufstellung, sonst 422 „Bitte im Web mit Maps und Aufstellung melden“ | Melden | B |
| Best of: Sieger erreicht ⌊N/2⌋+1, keine Map nach Entscheidung, `results.score` = gewonnene Maps je Seite | Melden, Korrektur | B |
| Map im Pool und für den Modus freigegeben, Modus passt zu `game_mode_order` | Melden, Korrektur | B |
| Map-Wiederholung nach `map_repeat` (Vorgabe: dieselbe Map im selben Modus nur einmal je Serie) | Melden, Korrektur | P6 |
| Aufstellung: genau `team_size` verschiedene Mitglieder des eigenen Co-Teams je Map | Melden, Nachtrag | B |
| Aufstellung: nur mit gültiger Spiel-ID der Season (festgehalten oder im Profil; nicht „wartet auf Freigabe“), sonst 422 „… kann nicht aufgestellt werden – …“ – auch für die Turnierleitung (#2108) | Melden, Nachtrag, Ergebnis | B |
| Aufstellung: kein gesperrtes Konto, sonst 422 „… kann nicht aufgestellt werden – Das Konto ist gesperrt.“ – auch für die Turnierleitung, Altbestand wie bei der Spiel-ID (#2202) | Melden, Nachtrag, Ergebnis | A.4 |
| Dieselbe Person nie auf beiden Seiten desselben Spiels, über alle Maps, sonst 422; wer am Spiel schon auf beiden Seiten steht, hält keine Korrektur auf (#2202) | Melden, Bestätigen, Nachtrag, Ergebnis | A.4 |
| Kein Doppel-Einsatz: dieselbe Person nicht in Aufstellungen zweier Anmeldungen am selben Spieltag (`matchday_number_of`) in Staffeln derselben `league_context.season_id` | Melden, Nachtrag | B |
| Bestätigung mit anderen Maps/Modi/Siegern als die Erstmeldung → 409 mit Hinweis auf Einspruch | Bestätigen | B |

## 6. Abläufe

| Schritt | Wer | Was technisch passiert |
| --- | --- | --- |
| 1 Liga, Season, Liga N anlegen | Leitung | `leagues`, `league_seasons`, `league_divisions`; Pool im Scope `league_season` |
| 2 Staffel anlegen | Leitung | Turnier mit `league_context` und Vorgaben, Status `draft`, Prüfung Runden ≤ Wochen |
| 3 Co-Teams zuteilen (bis Meldeschluss) | Leitung | Anmeldung mit `squad_id` je Co-Team (Admin-Dialog „Co-Team zuteilen“) |
| 4 Spielplan und Start (9./10.11.) | Leitung | vorhandenes Erzeugen der Phase (`_auto_league_schema` mit `round_robin_legs`), Status `live` |
| 5 Termin | Captain/Vertreter | vorhandene Terminvorschläge; ohne Einigung Standardtermin der Woche (Sperrwochen übersprungen). Jede Aktion (vorschlagen, Gegenvorschlag, annehmen, ablehnen, zurückziehen – `action: "withdraw"` nur für die eigene Seite) erreicht die Verantwortlichen der anderen Seite (`match_notifications.notify_schedule_event`, Art `match_schedule`); offene Vorschläge der Gegenseite stehen als Aufgabe „Terminvorschlag beantworten“ auf der Startseite (#2110) |
| 6 Melden | Captain/Vertreter Seite 1, **Web** | `POST /matches/{id}/report` mit `results` + `games` (Maps, Sieger, eigene Aufstellung) |
| 7 Bestätigen + ergänzen | Captain/Vertreter Seite 2 | Web: gleiche `results`, eigene Aufstellung je Map → Konsens, `games` am Spiel. **App** (ohne neuen Build): gleiche `results` ohne `games` → Konsens zählt, Seite 2 landet in `lineups_missing` und bekommt die Nachricht „Bitte Aufstellung im Web nachtragen“ |
| 8 48 h ohne Antwort | Fristen-Job | `match_deadline_sweep._auto_confirm` trägt Ergebnis und `games` der Erstmeldung ein; Gegenseite in `lineups_missing`. In einer Sperrzeit läuft keine Frist: `match_deadlines.auto_confirm_due` rechnet die 48 h und die 24 h Mindestzeit mit `response_deadline` (Pause zählt nicht) – ohne Sperrzeiten exakt wie bisher. Ebenso Antwortfrist und Eskalation offener Terminvorschläge |
| 9 Aufstellung nachtragen | Captain/Vertreter | `PUT /matches/{id}/lineups`, bis `lineup_amend_hours` nach dem Ergebnis; danach nur Leitung. Bis zur Frist Aufgabe „Aufstellung nachtragen“ auf der Startseite (`match_overview.own_match_tasks`, Art `match_lineup`), danach auf der Matchseite der Hinweis auf @leitung im Matchchat (#2110) |
| 10 Einspruch / Korrektur | Captain, Vertreter / Leitung | vorhandener `/dispute`; Korrektur über `/result` mit `force`, Grund und optional `games` |
| 11 Tabelle | – | `round_robin_standings(matches, registrations, rules=tournament["scoring_rules"])` |

Die App meldet heute ohne `games`: Erstmeldung → abgelehnt mit dem Satz oben; Bestätigung einer vorhandenen
Meldung mit gleichem Stand → angenommen; abweichender Stand ohne `games` → ebenfalls abgelehnt mit demselben Satz
(Einspruch über die App bleibt möglich). Aufstellungen spielen für die Tabelle keine Rolle.

### Spielbetrieb (#2201, Paket A.3)

| Thema | Vertrag | Stelle |
| --- | --- | --- |
| „Nicht erschienen?“ | Staffeln ohne Check-in haben keine Frist und keinen Vorschlag, alte offene Vorschläge räumt der Fristen-Job ab, entschiedene bleiben. „Ergebnis fehlt“ bleibt. `POST /lead/no-show/{match}` mit `confirm` gilt in Staffeln ohne Check-in auch ohne Vorschlag, solange `no_show_open` (keine Meldung, nicht begonnen); mit Check-in (#1652, D.2) nur mit dem Vorschlag zum abgelaufenen Fenster und nur für die Seite ohne Check-in | `match_deadlines.no_show_deadline`, `match_deadline_sweep`, `tournament_lead_routes` |
| Karte | Mit einer Meldung gibt es in keinem Format mehr die Karte „Nicht erschienen?“ | `match_attention.attention_items` |
| Kampflos in den Strafen | Teamstrafe des Co-Teams: Captain, Vertreter, Leitung und Co-Leitung des Hauptteams (`match_audience.team_penalty_ids`), nicht der Kader. Admin-Liste einmal je Wertung mit `team_name`. Kein persönlicher Negativ-Eintrag | `penalty_routes` |
| Maps bei Wertung | `apply_forfeit` setzt `games` und `lineups_missing` leer, wenn das Spiel Maps hat; `match_reports_v2.previous_games` hält sie fest | `match_forfeit` |
| Einspruchsfenster | Spielwoche mit Sperrwochen und Sperrzeiten, Turnier vollständig gelesen | `match_disputes.dispute_window` |
| Antwortfrist | Vorschlag und Gegenvorschlag rechnen immer neu (`settings.schedule_deadline_at` in der Zukunft geht vor), Annahme löscht Frist und `schedule_escalated_at`, je abgelaufener Frist eine Nachricht | `match_routes._schedule_deadline` |
| Ablehnung | Nur in Spielwochen: offener anderer Vorschlag → `proposed`; angenommener → `accepted`; sonst ohne Stand und Frist, solange ein Termin gilt; ohne Termin `declined` mit Frist. Altbestand räumt `_settle_declined` im Spieltag-Lauf ab | `match_routes._status_after_decline`, `matchday_schedule` |
| Änderung durch die Leitung | `PATCH /matches/{id}`: `scheduled_at` und `best_of` immer im Protokoll; Nachricht (`match_schedule`, Grund `schedule_lead_changed`) nur in Spielwochen an die Verantwortlichen beider Seiten | `match_routes._record_plan_change`, `match_notifications.notify_lead_plan_change` |
| Spielplan | `DELETE /stages/{id}` und `POST /stages/{id}/generate` fallen nach dem Start unter `staffel_rebuild_problem`, auch mit `force` | `tournament_stage_routes` |
| Season-Stand | Start der ersten Staffel: `draft` → `active`, nur aus dem Entwurf und nur, wenn keine andere Staffel gestartet ist | `league_service.season_follows_first_staffel` |
| Staffelgröße | Schätzung für Format `league` mit `round_robin_legs`: n·(n−1)/2·Runden statt Zweierpotenz | `tournament_common._estimated_match_count` |
| Standardtermin | Nie in einer Sperrzeit: nächster freier Tag der Woche zur selben Uhrzeit, sonst der letzte davor, sonst kein Termin und `schedule_hint` im Plan | `matchday_schedule.default_time_for` |
| Anmeldung, Spiel-Antworten | Eine Staffel hat auf keinem Weg eine Selbstanmeldung (die läuft seit B.4 über die Season); `schedule_proposals` an Unbeteiligte nur mit `scheduled_at`, `status`, `actor_registration_id`; Notizen höchstens 500, Einspruch höchstens 1000 Zeichen | `self_register`, `access_link_routes`, `_match_page_payload`, `models.py` |

### Kader und Aufstellung (#2202, Paket A.4)

| Thema | Vertrag | Stelle |
| --- | --- | --- |
| Kontosperre | Stand `banned` in `league_roster.status`, eine Stelle für alle Prüfungen (Paket B.3 baut darauf auf). Festhalten und Freigabe hängen an der ID, nicht an der Sperre (`_id_status`). Die Gegenseite sieht in `lobby_ids` niemanden mit Sperre, kein Grund | `league_roster`, `league_games._lobby_ids` |
| Gesperrte Verantwortliche | Ein gesperrtes Konto zählt nicht als Captain oder Vertreter: Es handelt der andere, ohne beide die Hauptteam-Leitung. Anmeldungen ohne Co-Team bleiben unverändert | `match_audience._squad_roles` |
| Kader zu klein | Abgänge bleiben möglich (Entscheidung des Obmanns). Fällt der Kader eines aktiven Co-Teams (`team_squads.status`) mit aktiver Anmeldung in einer nicht beendeten Staffel unter `min_squad_size`: Warnung (Art `tournament_registration`, `meta.reason` `league_squad_short` und `league_squad_short_lead`, einmal je Größe und Wiener Tag) an Captain, Vertreter, Hauptteam-Leitung und Turnierleitung. Nie gespeichert, jedes Mal frisch berechnet | `squad_shortage`, `team_routes` |
| Aufgabe „Kader auffüllen“ | `me.actions[]` mit `type: "squad_short"`, `target_type: "team"`, `team_id`, ohne `target_id`: Apps ohne neuen Build zeigen die Zeile ohne Pfeil und öffnen nichts. Für Captain, Vertreter und Hauptteam-Leitung, bis der Kader reicht | `match_overview.own_squad_tasks`, `mobile_routes` |
| Hinweise vorab | `GET /api/teams/{id}/squads` trägt `league_requirement: {min_size, title}` bei Co-Teams in einer nicht beendeten Staffel (strengste Vorgabe). `GET …/seasons/{id}/roster`: je Co-Team `member_count`, `min_squad_size`, `short`; `counts.short`, `counts.banned` | `squad_shortage.requirements`, `league_roster.season_overview` |
| Beide Seiten | `check_both_sides` vergleicht die neuen Aufstellungen mit denen der anderen Seite am Spiel (`_lineup_sources`), über alle Maps. Die Korrektur der Leitung ersetzt beide Seiten: Dort zählt nur, was sie schickt. Lässt eine Korrektur oder ein Nachtrag Altbestand durch: Protokoll `match.lineup.both_sides_kept` | `league_games` |
| Freigabe „Turnierleitung“ in Teams | Zählt nur bei der Pflege öffentlicher Teams (Team bearbeiten, Co-Teams, Logo), Schalter `can_edit_team`. Banner, Chat, private Teams, Beitrittscode und Einladungen bleiben bei der Rolle (`can_manage`). Vertrag in [ROLLEN.md](ROLLEN.md) | `team_routes._can_edit_team` |
| Spätere Aufnahme | Fehlende ID und „wartet auf Freigabe“: `meta.reason` `league_id_missing`, `league_id_missing_team`, `league_late`, `league_late_team`, je Person einmal. Gleichzeitige Aufnahmen in zwei Co-Teams ergänzen denselben Eintrag per `$addToSet`. Gesperrte und archivierte Co-Teams bekommen nichts. Eine klemmende Nachricht hält die Änderung nicht auf | `league_roster.on_squad_members_added` |

## 7. Nebenwirkungen „Staffel = Turnier“ (Worker A, P1)

Gemeinsamer Baustein `services/league_scope.py`: `NOT_LEAGUE = {"league_context": None}` (Mongo, trifft „fehlt“),
`is_league_staffel(t)`, `league_label(t)`. **ausnehmen** = Filter, **kennzeichnen** = bleibt mit Hinweis „Liga · Staffel A“.

| Stelle | Datei (Funktion) | Tun |
| --- | --- | --- |
| Jahreswertung: Punkte schreiben | `routes/tournament_lifecycle_routes.py` (Hook `results_published`) | ausnehmen (nicht auf `season_weight` verlassen, s. offene Punkte) |
| Jahreswertung: Quellen, Stand, Rückfall | `routes/season_routes.py` (`_resolve_season_sources`) | ausnehmen |
| Turnierliste Web | `routes/tournament_crud_routes.py` (`list_tournaments`): neuer Parameter `league=include\|exclude\|only`, Vorgabe `include` (die App ohne Build sieht die Staffel); `TournamentsPage.jsx`, `EsportsOverviewPage.jsx`, `EventsPage.jsx` fragen `exclude`; kompakte Projektion um `league_context` | ausnehmen (Web), Karte kennzeichnen |
| Turnier-Erfolge (Pokale) | `services/awards.py` (`record_tournament_awards`, `rebuild_all_awards`, `needs_backfill`) | ausnehmen (Liga-Titel #1638 ff.) |
| Erfolge, Zähler | `services/achievement_counters.py` (`Context.tournaments`), `achievement_progress.py` | Turnierzähler ausnehmen; gespielte/gewonnene Spiele zählen weiter |
| Löwen-Rang/XP | `badges.py` (`on_tournament_completed`, `on_tournament_registered`, `on_checked_in`), `services/xp.py` | ausnehmen (Teilnahme, Podest); Spiele zählen weiter |
| Team-Stufe | `services/team_levels.py` (`compute_all_team_levels`) | ausnehmen |
| Discord | `discord_skip=true` beim Anlegen (wirkt in `discord_threads`, `discord_bracket`, `discord_scheduled`, `discord_commands`); `/turniere` sieht keine offene Anmeldung | über vorhandenen Schalter aus |
| Discord-Anmeldung, `/turniere` | `services/discord_registration.py` (`_open_tournaments`), `discord_commands.py` (`answer_turniere`) | zusätzlich ausnehmen (falls jemand eine Staffel auf „Anmeldung offen“ stellt) |
| Stream-Meldung | `services/tournament_streams.py` (`sync`) | ausnehmen |
| Startseite | `routes/home_routes.py` (`home_state` live/heute/bald/demnächst, `_club_numbers`, `_about_games`) | ausnehmen |
| Kalender öffentlich + Discord-Termine | `services/calendar_items.py` (`collect`) | ausnehmen; persönlicher Kalender (`personal_calendar.py`) behalten |
| App-Startseite | `routes/mobile_routes.py` (`_public_upcoming`) | ausnehmen |
| Profil Person | `routes/user_routes.py` (`get_public_profile`): Liste kennzeichnen, Zahlen Turniere/Siege/Top 3 ausnehmen; `services/profile_references.py` | kennzeichnen |
| Teamseite | `services/team_page.py` (`team_overview`), `routes/team_routes.py` (`get_team` Pokale) | kennzeichnen; P5 zeigt Co-Team mit Staffel |
| Jahresrückblick | `services/year_review.py` | ausnehmen |
| Sponsoring-Zahlen | `routes/sponsoring_routes.py` | ausnehmen |
| Suche, SEO-Titel | `routes/search_routes.py`, `routes/seo_render_routes.py` | kennzeichnen |
| Unverändert | `sitemap`, `prize_service`, `registration_notifications`, `tournament_reminders`, TV, Admin-Zahlen, `dolibarr_participations` (offen) | – |

## 8. Dateigrenzen

| Datei / Bereich | A | B |
| --- | --- | --- |
| neu `services/league_service.py`, `services/league_scope.py`, `routes/league_routes.py` (Admin + öffentliche Lese-API), Eintrag in `server.py` | ✔ | |
| `services/custom_bracket.py`, `advancement_draw.py`, `matchday_schedule.py` (inkl. Helfer `blocked_period_at`), `match_deadlines.py`, `match_disputes.py`, `match_scheduler.py`, `competition_standings.py`, `scoring_rules.py`, `map_pools.py` | ✔ | |
| alle Dateien aus Abschnitt 7, `tournament_crud_routes.py`, `tournament_lifecycle_routes.py`, `personal_data.py`, `PUBLIC_ROUTE_INVENTORY.md` | ✔ | |
| Frontend: `App.jsx`, Navigation, `pages/public/League*`, `pages/admin/league/*`, Listen-Seiten, `TournamentCard.jsx`, `StandingsTable.jsx`, `TournamentStandingsPage.jsx`, `TournamentSchedulePage.jsx`, öffentliche Teamseite (`TeamsPage.jsx`, `pages/public/team/*`, `lib/teamPage.js`) | ✔ | |
| `services/match_audience.py`, `team_lineup.py`, `v2_match_flows.py`, `v2_result_submission.py`, `match_v2_results.py`, `match_deadline_sweep.py`, neu `services/league_games.py`, `services/squad_registration.py` | | ✔ |
| `routes/team_routes.py` (Co-Team-Modelle, Rollen), `team_day_routes.py`, `tournament_registration_routes.py` (Zuteilen: `POST /api/tournaments/{tid}/squad-registrations`), `match_routes.py` (Melden, Nachtrag, Sperrzeit-Aufruf) | | ✔ |
| Frontend: `MatchReportForm.jsx`, `MatchPage.jsx`, neu `components/tls/league/*` (Maps/Aufstellung), `pages/user/profile/TeamsPanel.jsx` (Captain/Vertreter), `AdminTournamentEditPage.jsx` (Dialog „Co-Team zuteilen“), `docs/ROLLEN.md` | | ✔ |
| `backend/models.py` | Abschnitt Tournaments (`TournamentCreate`/`Update`) + neuer Block am Dateiende `# ---------- Liga (docs/LIGA.md) ----------` | nur Abschnitt Matches (`MatchGameReport`, `MatchScoreReport.games`, `MatchV2ResultSubmit.games`, `MatchLineupAmend`) |
| `backend/database.py` (`init_indexes`) | Block `# Liga Stufe 1 – Rahmen (A)` am Ende von `init_indexes` | Block `# Liga Stufe 1 – Co-Teams und Spiele (B)` direkt nach `# Registrations` |
| Tests | neue `tests/test_league_*.py`; bestehende Tests der eigenen Dateien | neue `tests/test_squad_*.py`, `test_league_games*.py`; Regressionstests Team-Turniere |
| `docs/LIGA.md` | Eigentümer | Änderungswunsch als eigener Commit, A zieht nach |
| `mobile/` | – | – (kein neuer Build) |

Abhängigkeit: Der Sperrzeit-Aufruf in `match_routes.py` (B) nutzt `matchday_schedule.blocked_period_at(tournament,
moment)` (A, P2; liefert `{start_date, end_date, label}` oder `None` – Sperrzeit oder Tag einer Sperrwoche). Bis P2 auf
`main` ist, bleibt der Aufruf aus. Ebenso für B: `matchday_schedule.response_deadline(tournament, start, hours, rests=True)` statt
`start + hours` in `match_routes._schedule_deadline` (Zeit in einer Sperrzeit zählt nicht). Fenster eines Spieltags
mit Sperrwochen: `matchday_schedule.tournament_matchday_window(tournament, number)`. In `match_v2_results` (B) ruft
`build_league_redraw_application` seit P2 `advancement_draw.league_home_swaps` – bei nur Hinrunde tauschen alle Seiten
gemeinsam, damit das Heimrecht fair bleibt.

## 9. Nicht in Stufe 1

| Thema | Issue / Folgepaket |
| --- | --- |
| Erinnerungen 24 h/1 h, Termin offen, Ergebnis fehlt | #1647 – umgesetzt, siehe 12 „E.5 Benachrichtigungen und Erinnerungen“ |
| Auf-/Abstieg, Saisonabschluss, Meister, Zonen, Final-Snapshots | #1627, #1645, Rest von #1625 – bis ca. Woche 8 |
| Map-Veto live, Ready-Check | #1618, #1651, #1652 |
| Los mit Vorschau, Planhash/Preview-Apply | #1623 (voll), #1622 |
| Zusammenlegen unterbesetzter Ligen | #1628 |
| Abzeichen, Momente, Rückblick, „spielte in“ im Profil | #1630, #1638 ff. (Daten liegen ab Stufe 1 in `games[].lineups`) |
| Versioniertes Regelwerk | #1646 (Stufe 1: `rules_text`) |
| Gastteams anderer Vereine | #1665: Konten ohne Mitgliedschaft melden sich seit B.4 an (`entry_policy`); Kennzeichen und Plakette seit B.4 „Gastteams“. Eigene Einladung nur bei Bedarf |
| Solo-Ligen (`participant_kind="solo"`) | #1629: Grundlage (anlegen, Staffel mit Personen, Zuteilen) seit P1, Anmeldung als Spieler seit P2, Kader und Berechtigung je Person samt Vorgaben für 1 gegen 1 seit P3, Folge-Season seit P4, Spielbetrieb bis zum Abschluss seit #2815, siehe 12 „S.1“ bis „S.5“; Los auf mehrere Staffeln folgt |
| Discord-Meldungen der Liga (Spieltag, Saisonende) | #1642 (F.7) |
| Map-Pool je Liga N, Statistik je Map/Spieler | später |

## 10. Sichtbarkeit, Schalter, Migration

- **Schalter ist die Season-Sichtbarkeit** (Vorgabe `off`), kein globaler Schalter. Die Navigation zeigt „Liga“ nur,
  wenn die öffentliche Lese-API für die Person mindestens eine Season liefert.
- **APIs (P1):** Verwaltung `/api/admin/leagues` (Bereich `leagues` oder Zuständigkeit, Abschnitt 12): `GET ""` (Ligen mit Seasons, Spiele,
  Vorgaben), `POST ""`, `PATCH /{league_id}`, `POST /{league_id}/seasons`, `GET|PATCH /seasons/{id}` (mit Kalender,
  Map-Pool, Liga N samt Staffeln), `PUT|DELETE /seasons/{id}/map-pool`, `POST /seasons/{id}/sync`,
  `POST /seasons/{id}/divisions`, `PATCH /divisions/{id}`, `POST /divisions/{id}/staffeln`; seit #2106
  `GET …/delete-plan` und `DELETE` (Body `{reason}`) für `/{league_id}`, `/seasons/{id}`, `/divisions/{id}` sowie
  `DELETE /staffeln/{tournament_id}`. Öffentlich `GET /api/leagues`
  und `GET /api/leagues/{liga}/{season}` – auch die Turnierleitung bekommt dort bei `off` ein 404 (sie sieht die Season
  in der Verwaltung). Gelesene Turniere tragen bei Staffeln `league_label` („Liga · Staffel A“, Turnierliste, Profil,
  Teamseite).
- **Liga-Stand in der Verwaltung (#2453):** Eine Staffel steht bis „Liga starten“ im Turnier-Status `draft` – auch während die
  Season zur Anmeldung offen ist. Das blockiert nichts (Anmeldung, Zuteilung, Kader, Start; `test_league_staffel_stand_flow.py`).
  Die Verwaltungsliste (`GET /api/tournaments?managed=true`) und `GET /api/tournaments/{id}` tragen darum je Staffel – nur mit dem
  Liga-Recht dieser Staffel, nicht für Helfer oder die Turnierleitung ohne Bereich Ligen – `league_season` (`id`, `status`,
  `visibility`, `application_opens_at`, `application_closes_at`, `start_date`, `application_effective_closes_at` = wirksames Ende mit
  Nachmeldefrist #2422) und `league_plan: {fixed_matches}` (`staffel_guard.attach_season_stand`). Ablaufleiste und Stand rechnen mit
  dem wirksamen Ende (`applicationEnd`). Läuft die Season, diese Staffel aber noch nicht: „Einteilung · Start fehlt“. Offen, aber
  Season nicht veröffentlicht: „… · Season verborgen“ mit dem Punkt „Sichtbarkeit einschalten“. Beendete oder archivierte Season und
  die Zeit vor dem Fensterbeginn melden kein „Teams zuteilen“. Den Stand leitet das Web an einer Stelle
  ab: `lib/seasonTabs.js` `staffelStand` ruft die Ablaufleiste `seasonPhases` mit dieser einen Staffel auf („Vorbereitung“,
  „Anmeldung offen bis …“, „Einteilung“, „Spielbetrieb“, „Abgeschlossen“; abgesagt und archiviert bleiben Status). `staffelNeeds`
  nennt, was fehlt („Teams zuteilen“ → Eingang `#anmeldungen` bzw. ohne Fenster die Teilnehmerliste, „Spielplan noch nicht erzeugt –
  Liga starten“ nach der Anmeldung, „Spielplan noch nicht erzeugt“ gestartet ohne feste Spiele); ohne `manageUrl` führen die Ziele auf
  die Staffel-Seite (`staffelNeedsUrl`, #2262 Paket D). Die Turnierliste zeigt seit Paket D keine Staffeln (`league=exclude`), ihr
  Liga-Filter `league:<phase>` und `statusFilterKeys` sind entfallen. Staffel-Seite und Reiter „Ligen und Staffeln“ zeigen den Stand;
  öffentlich erscheint eine Staffel im Entwurf ohnehin nicht, die App zeigt Turnierleitungen weiter den rohen Status.

| `league_seasons.visibility` | Ligaseite | Staffel-Turniere (`visibility`, `is_public`) |
| --- | --- | --- |
| `off` | 404 | `internal`, `false`, Status bleibt `draft` |
| `admins` | nur Bereich Ligen und Zuständige dieser Liga | `internal`, `false` |
| `members` | wie Turnier-Sichtbarkeit `members` | `members`, `true` |
| `public` | alle | `public`, `true` |

- **Migration:** keine. Nur neue Sammlungen und optionale Felder, Indizes in `init_indexes`. Ohne die Felder
  verhalten sich Turniere, Anmeldungen, Co-Teams, Spiele und Tabellen genau wie vorher (Regressionstests:
  Liga-Turnier mit Hin/Rück, Gruppen, Team-Turnier mit Aufstellung #1192, App-Meldung ohne `games`). Ausnahmen:
  Migration 16 (#2106, `published_at`) und Migration 17 (#2108, Liga-Kader für schon zugeteilte Co-Teams nachziehen).
- **Rückweg:** Season auf `off` stellt alles unsichtbar; die Felder bleiben ungenutzt liegen.
- **Teilnehmende sehen ihre Staffel auch bei `off` und `admins`** – die allgemeine Turnierregel
  (`tournament_hidden_reason`: wer angemeldet ist, sieht sein Turnier; Entwurf bleibt 404). Bewusst so belassen: Die
  Co-Teams müssen während der Season Spiele melden, Termine abstimmen und den Matchchat lesen können, auch wenn die
  Leitung die Liga nach außen kurz ausblendet. Für Teilnehmende zu verbergen hieße, die gemeinsame Sichtbarkeitsregel
  aller Turnier-, Spiel- und Chat-Routen um einen Liga-Sonderfall zu erweitern – viel Fläche für wenig Nutzen. Die
  Ligaseite und die Lese-API bleiben bei `off` für alle 404.

## 11. Gestaltung (#2107)

Logik in `services/league_look.py`, alles optional – ohne Felder sieht die Ligaseite aus wie vorher.

| Feld | Ebene | Regel |
| --- | --- | --- |
| `emblem_url` | Liga, Season überschreibt | eigene Upload-Adresse (wie `series_logo.clean`, auch SVG über `/api/uploads/logo`), Datei muss in `media_uploads` stehen |
| `banner_url` | Liga, Season überschreibt | eigene Upload-Adresse ohne SVG (`/api/uploads/image`), in `media_uploads` |
| `banner_focus` | mit dem Banner | `{x, y, mobile_x, mobile_y}` in Prozent, Vorgabe 50; Ligaseite: Desktop 3 : 1 mit `x/y`, Handy 4 : 3 mit `mobile_*` |
| `accent_color` | nur Liga | `#RRGGBB`, Kontrast ≥ 4,5 : 1 zu `#0A0A0A`, sonst 422; fehlt = Vereinsfarbe (`--tls-brand`) |
| `prizes` | Season, Liga N überschreibt | `[{place 1–64, text ≤ 160, image_url?}]`, höchstens 20, jeder Platz einmal; Bild wie Banner |

- **Rückfälle** (`league_look.effective`): Emblem und Banner Season → Liga → `None`; Gewinne Liga N → Season.
- **Öffentlich:** `GET /api/leagues` trägt je Liga `emblem_url`, `accent_color` und je Season `emblem_url`, `banner`
  (geltend); `GET /api/leagues/{liga}/{season}` trägt `look` (`emblem_url`, `banner`, `accent_color`), `prizes` und je
  Liga N `prizes` (eigene oder `null`). Teamseite: `league[].emblem_url`. Link-Vorschau (`seo_render_routes`): Bild =
  geltendes Banner der öffentlichen Season.
- **Staffeln:** `create_staffel` und jede Änderung am Banner (Liga oder Season, `apply_banner`) setzen `banner_url` der
  Staffeln auf das geltende Banner und merken es in `league_banner_url` – die App zeigt eine Staffel als Turnier mit
  ihrem Banner. Ein eigenes Turnierbanner (≠ `league_banner_url`) bleibt stehen. Kein „Übertragen“ nötig.
- **Gewinne** sind reine Anzeige: kein Feld am Turnier, keine XP, Pokale oder Jahreswertung (`NOT_LEAGUE` bleibt).
- **Mediathek:** `media_audit` kennt `leagues`/`league_seasons` (`emblem_url`, `banner_url`) und `prizes.image_url`
  an Season und Liga N – die Dateien gelten als verwendet.
- Audit: Änderungen laufen über `league.update`, `league.season.update`, `league.division.update` (Feldnamen).

## 12. Ausbau zur Wettbewerbsplattform (Epic #2211)

Stand: 02.11.2026. Dieser Abschnitt legt Richtung und Grenzen fest. Die genauen Felder trägt jedes Paket hier nach, bevor
es gebaut wird. Fachregeln stehen nicht hier, sondern werden je Season eingestellt.

### Grundsätze

- **Kein zweites System.** `Spiel → Liga → Season → Liga N → Staffel → Spiele` bleibt. Kein paralleles Match-, Modus- oder
  Map-System.
- **Jedes neue Feld ist optional.** Ohne Feld verhält sich alles wie vorher. Andere Turnierformate und die App ohne neuen
  Build bleiben unverändert.
- **Keine Werte eines Titels im Code.** Modi, Ergebnisgrenzen, Reihenfolgen und Veto-Abläufe stehen am Spiel oder an der
  Season.
- **Nichts Fachliches wird still entschieden.** Offene Regeln bekommen eine Einstellung, ihre Vorgabe gibt der Betreiber frei.
- **Season bleibt Vorlage, die Staffel trägt die geltenden Werte** (Abschnitt 1). Neue Werte laufen über `SYNC_GROUPS`.

### Datenfluss

```
games.match_modes[] ── Modus mit Status und Ergebnisregel
game_maps ──────────── Bibliothek, Map ↔ Modus (M:N)
map_pools ──────────── unveränderliche Versionen: league_season → Kopie je Staffel (tournament)
league_seasons ─────── Vorlage: Anmeldung, Kader, Best of, Modusfolge, Veto, Wertung, Fristen
league_rules ───────── Regelwerk in Versionen, Zustimmung

league_applications ── Antrag je Season (Kapitän) ──Genehmigung──▶ tournament_registrations (Staffel)
                                                                        │
matches_v2 ── flow (Check-in, Start) ── veto + planned_games[] ── games[] (Ergebnis) ── incidents[] ── disputes
                                                                        │
competition_sanctions ──▶ league_eligibility (Aufstellung, Check-in, Anmeldung)
                     └─▶ Tabelle (standings_for_structure) ──▶ league_final_tables (Endstand)
```

### Neue Bausteine

| Baustein | Paket | Kern | Baut auf |
| --- | --- | --- | --- |
| Echte Tests | A.2 | `flow_harness.py` wahlweise gegen MongoDB, schreibende Abnahme-Spec | CI, `docker-compose.abnahme.yml` |
| Bereich `leagues`, `league_staff` | B.1 | Zuständigkeiten je Liga, Befangenheit | `permissions.py`, `tournament_permissions.py` |
| `league_rules` | B.2 | Versionen, Zustimmung, Spiel merkt sich die Version | `rules` der Staffel, `rules_text` als Rückfall |
| `league_eligibility.py` | B.3 | Eine Prüfung für Anmeldung, Kaderaufnahme, Teilnehmerliste, Check-in | `league_roster.py`, `league_games._lineup` |
| `league_applications` | B.4 | Antrag je Season, die Staffel steht erst nach Genehmigung fest | `squad_problems`, `build_registration` |
| Modus-Felder | C.1 | Status, Ergebnisregel | `games.match_modes[]`, Dauerplanung bleibt |
| `season_readiness` | C.2 | Vorab-Prüfung vor der Veröffentlichung | `map_pools`, `game_mode_order` |
| Ergebnisregeln | C.3 | Prüfung in `normalize_games`, nur mit gesetzter Regel | `games[]` |
| `game_equipment`, `loadout_bans` | C.4 | Bibliothek je Spiel, Sperrliste in Versionen, Baustein `loadout_bans` | `game_maps`, `map_pools`, `league_rule_blocks` |
| `matches_v2.flow`, `match_flow.py` | D.2 | Stand abgeleitet, kein neuer globaler `status`; setzt `started_at` | `no_show_deadline`, `call_view` |
| `matches_v2.veto`, `planned_games[]` | D.3 | Zustandsautomat auf dem Server, gleiche Schlüssel wie `games[]` | `map_pools.allowed`, `map_pool_id` |
| `matches_v2.incidents[]` | D.5 | Abbruch, Pause, Rehost, Wiederholung, Entscheidung | `games[]` |
| Tabellen-Regeln | E.1 | Direkter Vergleich, Mini-Tabelle, Default-Win, Punktabzug | `scoring_rules`, `standings_for_structure` |
| `competition_sanctions` | E.3 | Strafen mit Wirkung, Moderation bleibt getrennt | `penalty_routes.py` |
| `league_final_tables` | F.1 | Dauerhafter Endstand, Meister | Muster `record_tournament_awards` |
| Belohnungen (`league_rewards`) | F.4 | Banner, Emblem, Medaille, Titel je Platz, Vergabe aus dem Endstand | `tournament_awards`, `AwardBanner`, `prize_service` |
| Playoff- und Relegations-Staffel (`league_context.kind`), Setzliste aus dem Endstand | F.6 | eigene Staffel-Turniere je Liga N, K.-o.-Baum, Meister aus Playoffs, Relegation mit Wirkung | `custom_bracket`, `league_final_tables`, `league_zones`, `league_successor` |

### F.3 Erweiterbarkeit (Prüfung, kein Bau)

Wie gut das System für neue CoD-Titel, mehr Stufen und Solo, Playoffs und Relegation, andere Spiele und die App vorbereitet ist,
steht mit Fundstellen, Aufwand und Rangliste in [liga/erweiterbarkeit.md](liga/erweiterbarkeit.md) (Stand 13.11.2026, A bis
F.2). Die wichtigsten Hürden:

- das Spiel hängt an der Liga statt an der Season (Titelwechsel nur mit neuer Liga);
- `participant_kind` nur `"team"`, Anmeldung und Kader setzen ein Co-Team voraus (seit #1629 P1: `solo` anlegen und Personen zuteilen,
  P2 Anmeldung als Spieler, P3 Kader und Berechtigung je Person, P4 Folge-Season, seit #2815 der Spielbetrieb; offen bleibt das Los auf
  mehrere Staffeln - Abschnitte „S.1“ bis „S.5 Solo-Liga“);
- kein Übergang von der Tabelle in eine K.-o.-Phase, Relegation ohne Wirkung;
- Map-Pflicht und kein Remis je Partie (EA FC).

### B.1 Bereich „Ligen“, Zuständige, Befangenheit (#2203)

**Bereich `leagues`** (Zwei-Faktor Pflicht, vergibt der Superadmin unter Alle Benutzer): darf alle Ligen und alle Zuständigkeiten.
Superadmin und Club-Admin haben ihn über `frozenset(AREAS)`. Die Rolle `tournament_admin` hat ihn **nicht**. Der Bereich
`tournaments` gibt in einer Staffel nichts mehr außer dem, was jede Person lesen darf. Keine Migration vergibt Rechte: Nach dem
Release vergibt der Superadmin den Bereich einmalig.

**Zuständige je Liga** (`league_staff`, eine Zeile je Person und Liga):

| Feld | Inhalt |
| --- | --- |
| `id` | Kennung |
| `league_id`, `user_id` | Liga und Person, eindeutig zusammen |
| `capabilities[]` | Zuständigkeiten, mindestens eine, nur aus der Liste unten |
| `created_at`, `created_by`, `updated_at`, `updated_by` | Wer es wann vergeben oder geändert hat |

Eigene Sammlung statt Feld an `leagues`: Das Liga-Dokument geht an die Verwaltung und in Teilen an die Öffentlichkeit, „meine Ligen“
je Person läuft über den Index `user_id`, Löschen des Kontos und Auskunft (`personal_data.py`) brauchen je Person eine Zeile.

| Zuständigkeit | Schlüssel | Was dazugehört |
| --- | --- | --- |
| Liga verwalten | `manage` | Liga bearbeiten, Season anlegen, löschen und absagen (#2607), Status und Sperre einer Staffel, Staffel-Einstellungen, Helfer der Staffel |
| Season konfigurieren | `season` | Season ändern, Map-Pool, Liga N, Staffel anlegen und löschen, Übertragen, Spielplan und Phasen |
| Teams freigeben | `applications` | Co-Team zuteilen und herausnehmen, Teilnehmerliste, Austritt |
| Kader prüfen | `roster` | Kaderübersicht mit Spiel-IDs, neue ID freigeben, Stichtag |
| Spiele betreuen | `matches` | Termine, Terminvorschläge entscheiden, Spielplan freigeben, Aufstellungen lesen, Check-in |
| Ergebnisse korrigieren | `results` | Ergebnis eintragen und korrigieren, Rückgängig, kampflos, nicht erschienen, Aufstellung nachtragen als Leitung |
| Proteste | `disputes` | Streitfälle entscheiden (zusammen mit `results` auch über eine Korrektur) |
| Strafen | `sanctions` | Strafen verhängen, vorläufige Sperren bestätigen, widerrufen, über Einsprüche entscheiden (E.3, Abschnitt „E.3 Strafen“) |
| Regeln veröffentlichen | `rules` | Regeltext der Season, Regelwerk der Liga und der Season: Entwurf, Vorschau, Veröffentlichen, Stand der Zustimmungen, Hinweis „Daten geändert“ (B.2) |

Regeln: Wer den Bereich hat, darf alle Ligen. Zuständige haben nur ihre Liga und nur ihre Zuständigkeiten. Liga anlegen und löschen
und die Vergabe der Zuständigen brauchen den Bereich. Vergabe mit Protokoll (`league.staff.grant`, `league.staff.update`,
`league.staff.revoke`) und Meldung an die Person (`rights_change`). Ohne bestätigte Zwei-Faktor-Anmeldung gilt weder Bereich noch
Zuständigkeit. Ein Zuständiger braucht keinen Bereich; `/admin` führt ihn über „Mein Dienst“ zu seinen Ligen. Die Turnierliste der
Verwaltung zeigt seit #2262 (Paket D, Nr. 192) keine Staffeln: Das Web fragt `GET /api/tournaments?managed=true&league=exclude`, die reine
Liga-Leitung (Bereich oder Zuständigkeit, ohne Bereich Turniere und ohne Helfer-Einsatz) sieht den Menüpunkt „Turniere“ nicht, und
`/admin/tournaments` leitet sie nach `/admin/leagues` (die nachgeladene Turnierliste selbst, damit das Start-Bündel gleich bleibt). Ohne `league` bleibt die Vorgabe `include` (die App
ohne neuen Build); der Server gibt der Liga-Leitung dort weiter nur die Staffeln, die sie leitet (`StaffelAccess.covers`).
`/admin/tournaments/<id>` behält den Zugang: Eine Staffel leitet dort nach dem ersten Abruf auf `/admin/leagues/staffeln/<id>` weiter
(`?tab=` über `legacyTabAnchor`) und lädt sonst nichts.

**Befangenheit** (`league_permissions.conflict_of_interest(db, user, match, decided_by=None)`): Befangen ist, wer zu einer Seite des
Spiels gehört: Kader des Co-Teams, Captain, Vertreter, Hauptteam-Leitung, Person der Anmeldung, oder wer in einer Aufstellung des
Spiels steht. Dann gibt es dort keine Ergebnis-Korrektur, keine Protest-Entscheidung und keine Strafe zum Spiel. Es entscheidet eine
zweite berechtigte Person. Dasselbe gilt für den direkt gesetzten Termin: `matches` setzt im eigenen Spiel keinen Termin, als Captain oder
Vertreter gilt Vorschlag und Zustimmung wie für jede Seite. Notausnahme nur für den Superadmin, mit Pflichtgrund (mindestens fünf Zeichen, Feld
`conflict_reason`) und Protokoll `league.conflict.override`. Ein gehaltenes Ergebnis prüft Konto, Zwei-Faktor, Liga-Recht und Befangenheit beim
Veröffentlichen noch einmal; passt es nicht mehr, fällt es weg (`match.result.hold_failed`, Nachricht an die Person). Die Notausnahme gilt dabei, wenn sie
beim Ablegen gesetzt war. `decided_by` ist für E.3: Einen Einspruch entscheidet nie die Person, die die Ausgangsentscheidung
traf, auch nicht der Superadmin. Die eigene Seite handelt weiter als Captain oder Vertreter (melden, bestätigen, Termin).

**Befangenheit bei der Anmeldung** (#2245, Entscheidung Nr. 73; `league_permissions.side_conflict(db, user, side)`): Dieselbe Regel für die
Seite eines Antrags (B.4): Kader des Co-Teams, Captain, Vertreter, Leitung und Co-Leitung des Hauptteams und wer den Antrag eingereicht hat.
Über die Anmeldung des eigenen Teams entscheidet eine zweite Person: Prüfen, Annehmen, Ablehnen, Warteliste und Zuteilen antworten sonst 403.
Notausnahme wie oben (Superadmin, `conflict_reason`, mindestens fünf Zeichen). 403 und Notausnahme teilen sich beide Prüfungen in
`override_reason`, das Protokoll `league.conflict.override` schreibt `record_override`. Das bloße Zuteilen eines Co-Teams ohne Antrag kennt keine
Befangenheit. Nimmt es einen offenen Antrag an (Sonderweg), gilt die Regel auch dort.

**Helfer an Staffeln:** `organizer`, `referee`, `scorekeeper`, `station_manager` und `stream_operator` lesen in Staffeln wie bisher
(`READ_STAFF_ROLES`), ändern dort aber nichts. Andere Turniere bleiben unverändert.

**Rechte-Matrix.** „Staffel“ meint `/api/tournaments/{tid}/…` und `/api/matches/{id}/…` eines Turniers mit `league_context`. Das
Recht in der Spalte gilt zusätzlich zum Bereich `leagues`, der alles darf. Bereich `tournaments` allein, Helfer und Moderation: kein
Zugriff, außer „lesen“ steht in der Zeile. Prüfung: `backend/tests/test_league_rights_matrix_flow.py`.

| Route | Liga-Recht | Befangenheit | Helfer |
| --- | --- | --- | --- |
| `POST /api/admin/leagues`, `DELETE /api/admin/leagues/{id}`, `GET …/{id}/delete-plan` | nur Bereich | – | – |
| `GET /api/admin/leagues` | jede Zuständigkeit, nur die eigenen Ligen | – | – |
| `GET /api/admin/leagues/seasons/{id}` | jede Zuständigkeit der Liga | – | – |
| `PATCH /api/admin/leagues/{id}`, `POST …/{id}/seasons` | `manage` | – | – |
| `DELETE …/seasons/{id}`, `GET …/seasons/{id}/delete-plan` | `manage` | – | – |
| `POST …/seasons/{id}/cancel`, `GET …/seasons/{id}/cancel-plan` (Season absagen, #2607) | `manage` | – | – |
| `POST …/seasons/{id}/restore`, `GET …/seasons/{id}/restore-plan` (Absage zurücknehmen, #2745) | `manage` | – | – |
| `POST …/staffeln/{id}/restore`, `GET …/staffeln/{id}/restore-plan` (Absage einer Staffel zurücknehmen, #2766) | `manage` | – | – |
| `PATCH …/seasons/{id}` | `season`; `rules_text` braucht `rules` | – | – |
| `PUT`, `DELETE …/seasons/{id}/map-pool`, `POST …/seasons/{id}/sync` | `season` | – | – |
| `GET …/seasons/{id}/result-rules` (C.3) | jede Zuständigkeit der Liga | – | – |
| `PUT …/seasons/{id}/result-rules` (C.3) | `season` | – | – |
| `POST …/seasons/{id}/map-pool/remove-map` (#2207) | `season` | – | – |
| `GET …/seasons/{id}/map-pool/versions`, `…/map-pool/compare`, `…/readiness` (#2207) | jede Zuständigkeit der Liga | – | – |
| `PUT`, `DELETE …/seasons/{id}/loadout-bans` (#2218) | `season` | – | – |
| `GET …/seasons/{id}/loadout-bans`, `…/loadout-bans/compare` (#2218) | jede Zuständigkeit der Liga | – | – |
| `POST …/seasons/{id}/divisions`, `PATCH`, `DELETE …/divisions/{id}`, `GET …/delete-plan` | `season` | – | – |
| `POST …/divisions/{id}/staffeln`, `DELETE …/staffeln/{tid}` | `season` | – | – |
| `GET …/seasons/{id}/roster`, `POST …/roster/{uid}/approve`, `PUT …/roster-settings` | `roster` | – | – |
| `GET`, `PUT …/seasons/{id}/schedule-rules` (Terminregeln, #2194) | `season` | – | – |
| `GET …/{id}/staff` | `manage` | – | – |
| `GET`, `PUT …/draft`, `DELETE …/draft`, `POST …/draft/from-version`, `…/preview`, `…/publish` unter `/api/admin/league-rules/{league\|league_season}/{id}` | `rules`; die Liga kommt aus der Adresse, bei einer Season aus der gespeicherten Season | – | – |
| `PATCH`, `PUT …/roles`, `DELETE /api/teams/{id}/squads/{sid}` eines Co-Teams in nicht beendeter Staffel | `roster` oder eigenes Team | – | – |
| `PUT`, `DELETE …/{id}/staff/{uid}` | nur Bereich | – | – |
| Staffel: `PATCH`, `POST /lock`, `/unlock`, `/status`, `PUT /pause`, `/round-sponsors`, `/onsite-access` | `manage` | – | – |
| Staffel: `DELETE`, `bracket/*`, `reset-bracket`, `stages*`, `swiss/*`, `groups/generate`, `groups/knockout`, `groups/advancement`, `groups/{id}/tie-decision`, `groups/best-of`, `heat-rebuild/*`, Map-Pool | `season` | – | – |
| Staffel: `POST`, `PUT`, `DELETE /staff` | `manage` | – | – |
| Staffel: `GET /staff`, `/lead`, `/planning-check`, `/match-plan.csv`, `/bracket/display`, `/schedule/deadlines`, Chat, Teilnehmer intern | jede Zuständigkeit | – | lesen |
| Staffel: `squad-candidates`, `squad-registrations`, `registrations` schreiben, `removal*`, `assignable-users` | `applications` | `POST squad-registrations` nur, wenn das Co-Team einen offenen Antrag hat | – |
| `GET …/seasons/{id}/applications` | `applications` | – | – |
| `PUT /api/admin/leagues/teams/{team_id}/guest-team` (Gastteam, #1665) | `applications` in einer Liga, in der das Team gerade angemeldet oder zugeteilt ist | ja, eigenes Team | – |
| `PUT …/seasons/{id}/privacy-release` (Datenschutzhinweis für Gäste, #1665) | nur Superadmin | – | – |
| `POST …/applications/{aid}/review`, `/accept`, `/reject`, `/waitlist`, `/assign` | `applications` | ja, eigenes Team | – |
| `GET …/seasons/{id}/late-entries`, `GET …/staffeln/{tid}/late-entries/{rid}` (Nachmeldung, #2422) | `applications` | – | – |
| `POST …/staffeln/{tid}/late-entries/{rid}` (Spiele einer Nachmeldung anlegen, #2422) | `applications` | ja, eigenes Team (Nr. 187) | – |
| `GET …/seasons/{id}/draws` (Los auf mehrere Staffeln, #1623) | `applications` | – | – |
| `POST …/seasons/{id}/draws/{division_id}`, `/redraw`, `/swap`, `/discard`, `/apply` (#1623) | `applications` | ja, ein eigenes Team im Los | – |
| `POST …/seasons/{id}/application-extension` (Nachmeldefrist verlängern, #2422) | `season` | – | – |
| Staffel: `registrations/{id}/checkin`, `print/checkin`, `schedule/plan`, `/apply`, `/release`, `live-queue/*`, Team-Tag `lineups` | `matches` | – | – |
| Spiel: `PATCH` (Termin und Betreuung), `schedule/apply` und `/release` mit eigenem Spiel | `matches` | ja, im Sammellauf ohne Notausnahme | – |
| Spiel: Terminvorschläge entscheiden und zurückziehen | `matches`; Beteiligte nur als Captain oder Vertreter wie jede Seite | ja | – |
| Spiel: `POST /reschedule`, `POST /reschedule/{rid}/decision` (Verschiebung, #2194) | keins – nur Captain oder Vertreter einer Seite (Seitenrecht wie beim Melden); die Leitung legt den Termin über `PATCH` fest (`matches`) | `PATCH`: ja (Notausnahme `conflict_reason`) | – |
| Spiel: `POST /result`, `/result/undo`, `/forfeit`, `PUT /lineups` als Leitung, `POST …/lead/no-show/{id}` | `results` | ja | – |
| Spiel: `POST /dispute/decision` | `disputes` | ja | – |
| Spiel: `POST /result` bei offenem Streitfall | `results` und `disputes` | ja | – |
| Spiel: `POST /dispute` (ohne eigene Seite) | `disputes` | nein | – |
| Spiel: `POST /proof-photos` als Leitung, `matches-v2/recalculate-advancement` | `results` | nein | – |
| Spiel: `GET` und `POST /proofs` als Leitung (#2360) | `results` oder `disputes` | ja, ohne Notausnahme: Befangene sind hier nie Leitung, sie sehen und handeln wie ein Mitglied ihrer Seite (Seitenregeln und Fristen gelten, MOSS der Gegenseite bleibt verborgen) | – |
| `GET /api/admin/leagues/staffeln/{tid}/table` (E.1) | jede Zuständigkeit | – | – |
| `PUT …/staffeln/{tid}/table-decision`, `DELETE …/table-decision/{id}` (E.1) | `results` | ja, eigenes Team | – |
| `PUT …/divisions/{id}/zone-decision`, `DELETE …/zone-decision/{kind}` (Gleichstand über Staffeln hinweg, #1627) | `results` | ja, eigenes Team im Gleichstand | – |
| `GET …/seasons/{id}/start-rights` (Startrechte, F.2a #1627) | jede Zuständigkeit | – | – |
| `PUT …/seasons/{id}/start-rights` (Einstellung) | `season` | – | – |
| `POST …/seasons/{id}/start-rights/{application_id}/accept`, `/fill` (Zusage eintragen, Nachrücken auslösen) | `applications` | ja, eigenes Team | – |
| `POST`, `DELETE …/staffeln/{tid}/matches/{mid}/double-no-show` (E.1) | `results` | ja | – |
| `GET /api/admin/leagues/seasons/{id}/closing`, `GET …/staffeln/{tid}/final-tables/{version}` (F.1) | jede Zuständigkeit | – | – |
| `POST …/staffeln/{tid}/close`, `POST …/staffeln/{tid}/reopen` (F.1) | `season` | ja, eigenes Team in der Staffel | – |
| `GET /api/admin/leagues/seasons/{id}/rewards` (F.4) | jede Zuständigkeit | – | – |
| `PUT …/seasons/{id}/rewards` (F.4) | `season` | – | – |
| PDF-Exporte und Ergebnis-Vorabzug einer Staffel | jede Zuständigkeit | – | – |
| Zugangslinks einer Staffel (`/api/access-links` mit Ziel Staffel, Personensuche `access_links` mit `context_id`, #2262) | `manage` – der Bereich `tournaments` gibt dort nichts und wird nicht gebraucht | – | – |
| Auswertung der Rückmeldungen einer Staffel (`GET /api/admin/feedback/tournament/{tid}`, #2262) | `manage` | – | – |
| `GET …/seasons/{id}/desk/log?staffel={tid}` (Protokoll der Staffel, #2262) | jede Zuständigkeit; Strafen und Wiederaufnahmen nur `sanctions`, Notausnahmen nur `manage` | – | – |
| TV-Ansicht einer Staffel ohne Schlüssel (`/display/bracket/{tid}`) | jede Zuständigkeit | – | lesen |
| TV-Schlüssel, Stationen, Gewinne an einer Staffel | zusätzlich zum Bereich `tournaments`: `manage` | – | – |
| Öffentliche Ligaseite, Staffel, Spielplan, Tabelle, Matchseite | nach Sichtbarkeit; Sichtbarkeit `admins` nur mit Liga-Recht | – | lesen |

**Co-Teams in nicht beendeten Staffeln** (`PATCH`, `PUT …/roles`, `DELETE /api/teams/{id}/squads/{sid}`): Kader, Captain, Vertreter, Status und
Löschen ändern nur die Leitung und Co-Leitung des eigenen Teams und die Liga-Leitung mit `roster`, bei mehreren Ligen in jeder. Die Rolle
`tournament_admin` und die Freigabe `tournaments` nicht mehr. `GET …/squads` sagt je Co-Team `can_edit`; wer nur `roster` hat, liest nur die Co-Teams
seiner Liga. Die Liga-Leitung bearbeitet aus der Kaderübersicht der Season („Kader bearbeiten“), Protokoll `league.squad.edit`. Die eigene Rolle
abgeben geht weiter. Alle anderen Teams und Co-Teams, auch nach dem Ende der Staffel, bleiben wie bisher.

**Bewusst unverändert:** Die übrige Team-Verwaltung (`team_routes.py`, Team-Admin-Rollen) bleibt ein eigener Rechtebereich.
Jahreswertung, Spiele, Map-Bibliothek und Ausrüstungs-Bibliothek (#2218) bleiben beim Bereich `tournaments`. Die Moderation bleibt getrennt.

**Antworten an das Web:** `GET /api/tournaments/{tid}` schickt bei Staffeln `league_capabilities[]` und `can_edit_staffel`; die
Matchseite `conflict` (`{"kind": "involved", "override": bool}` oder `null`); `matches-v2` einer Staffel für die Leitung `viewer_involved` und `viewer_override`; die Verwaltung je Liga `capabilities[]`. `GET /api/auth/me`
schickt `has_league_staff`.

### Regelwerk (Paket B.2, #1646)

Logik in `services/league_rules.py` (Daten, Rechte, Ablauf), `services/league_rules_text.py` (Abschnitte, Anker, Vergleich, ohne
Datenbank), `services/league_rule_blocks.py` (Bausteine), `services/league_rules_store.py` (was `league_service` braucht, ohne
Import-Kreis), `pdf_service.pdf_league_rules`. Routen in `routes/league_rules_routes.py`.

**`league_rules`** – eine Zeile je Fassung, Muster `map_pools`:

| Feld | Typ | Bedeutung |
| --- | --- | --- |
| `scope`, `scope_id` | `"league"` \| `"league_season"`, str | liga-weit oder je Season; die Season erbt die Liga, solange sie keine eigene gültige Fassung hat |
| `league_id`, `season_id` | str, str \| `null` | zur Einordnung |
| `status` | `"draft"` \| `"published"` | je `scope` höchstens ein Entwurf |
| `version` | int \| `null` | Nummer ab 1, erst beim Veröffentlichen, je `scope` eigene Zählung |
| `revision` | int | nur im Entwurf: schützt vor gleichzeitigem Überschreiben |
| `title` | str ≤ 160 | Titel des Regelwerks |
| `body_md` | str ≤ 200 000 | Markdown mit Bausteinen |
| `annexes` | `[{key, title, body_md}]`, höchstens 26 | Anlagen; `key` = „A“, „B“ … aus der Reihenfolge |
| `frozen` | `{season_id: {block: {label, markdown, source}}}` | eingefrorene Bausteine; je Season, bei `scope: league` für jede Season, die nicht archiviert ist |
| `blocks_used` | `[str]` | im Text verwendete Bausteine |
| `frozen_vars`, `vars_used` | `{season_id: {name: {label, value}}}`, `[str]` | eingefrorene Variablen (#2269, siehe unten); bei `scope: league` zusätzlich der Schlüssel `""` für Werte ohne Season. Fassungen ohne `vars_used` (von vor #2269) bekommen beim Lesen keine Ersetzung: Ihr Text bleibt Wort für Wort, auch ein zufälliges `{{…}}` |
| `frozen_names` | `{league, game, seasons: {season_id: name}}` | Namen von Liga, Spiel und Seasons beim Veröffentlichen (#2269): Seite (`version.names`), PDF-Kopf und PDF-Schlüssel lesen sie, eine Umbenennung ändert alte Fassungen nicht. Fassungen ohne das Feld nehmen die heutigen Namen |
| `valid_from` | `YYYY-MM-DD` | Wiener Kalendertag; nie vor heute und nie vor dem der Vorgänger-Fassung |
| `change_reason` | str 5–500 | Änderungsgrund |
| `requires_consent` | bool | muss der Fassung neu zugestimmt werden |
| `created_at`, `created_by`, `updated_at`, `updated_by`, `published_at`, `published_by` | | Autor und Zeiten; öffentlich nur `published_at` |

Indizes: `id` eindeutig; (`scope`, `scope_id`, `version`) eindeutig, nur für `published`; (`scope`, `scope_id`) eindeutig, nur für
`draft`. Eine veröffentlichte Fassung ändert niemand mehr: jedes Schreiben filtert auf `status: "draft"`, und das Veröffentlichen
setzt Stand und Nummer in einem Schritt.

**Gültig** ist je `scope` die höchste Nummer mit `valid_from` ≤ heute (Wien). Für eine Season zuerst die eigene, sonst die der Liga,
sonst `rules_text` als Rückfall (`source: "fallback"`). Eine Fassung mit späterem `valid_from` heißt `upcoming`, und bis dahin gilt die davor.

**Abschnitte und Anker:** Jede Überschrift (`#` bis `###`) beginnt einen Abschnitt. Der Anker ist der Slug der Überschrift, stabil,
solange sie gleich bleibt; doppelte zählen weiter (`-2`). Text vor der ersten Überschrift: `einleitung`. Eine Anlage ist ein Abschnitt
`anlage-a`, ihre Überschriften `anlage-a-<slug>`. Die Abschnitte kommen vom Server, Web und PDF zeigen dieselben.

**Bausteine:** `[[baustein:map_pool]]` (Tabelle Modus und Maps aus dem Pool `league_season`), `[[baustein:mode_order]]` (Liste aus
`game_mode_order` mit den Namen der Modi), `[[baustein:loadout_bans]]` („Erlaubte Ausrüstung“ aus der Sperrliste, C.4), `[[baustein:mode_settings]]` (#2271: je Modus
fett der Name, darunter Zeitlimit je Map und Zeit je Runde aus `result_rules`, die Einstellungen aus `mode_settings` als Tabelle
Gruppe · Einstellung · Wert und der Regeltext als Zitat; ältere Seasons ohne Kopie lesen die des Spiels, Modi ohne Angaben fehlen). Wie
jeder Baustein liefert er Daten im Klartext (`league_rule_blocks.mode_settings_data`, eingefroren als `data`); erst die Darstellung
(`render_mode_settings`) setzt jeden Wert aus der Verwaltung über `markdown_text.text_cell` (kein Link, keine Auszeichnung, keine
Tabellenspalte). `map_pool`, `mode_order` und `mode_settings` tragen das Symbol des Modus in `data` (nur wenn gesetzt) und zeigen es im
Web (`markdown`), die Fassung ohne Bilder (`text`, PDF und Vergleich) nicht (siehe C.1); `images` meldet es für `frozen_images`.
Unbekannte lehnt das Veröffentlichen mit 422 ab. Neue Bausteine stehen in `league_rule_blocks.BLOCKS`; `modes`, `format`, `table`,
`schedule`, `eligibility` und die Variablen `{{…}}` beschreibt „Regelwerk aus den Einstellungen“ unten (#2269). Beim Veröffentlichen werden die
Daten des Bausteins eingefroren; alte Fassungen zeigen ihren Stand von damals. Ohne Season (Seite der Liga) oder bei einer Season, die erst nach dem Veröffentlichen dazukam,
steht dort ein Hinweis statt einer Liste.

**Reihenfolge:** Fassungen folgen ihrer Geltung (`valid_from`, am selben Tag die zuletzt veröffentlichte), nicht dem Tag der Veröffentlichung. Eine Season erbt die Liga-Fassungen, die
vor ihrer ersten eigenen gelten, auch wenn die eigene früher veröffentlicht wurde; spätere Liga-Fassungen gehören nicht zu ihrer Kette.

**Vergleich:** Abschnitte gleichen Ankers werden ohne Rücksicht auf Leerraum verglichen; übrige paaren sich bei ähnlichem Text (Überschrift
umbenannt = geändert). Ergebnis `{new, changed, removed}` gegen die Vorgänger-Fassung, auf der Season in der Reihe aus Liga und Season.
Der Wort-für-Wort-Vergleich (`ops: [{op: "eq"|"ins"|"del", text}]`) geht mit jeder alten Fassung und zeigt auch entfernten Text.

**Datenänderung:** Die Verwaltung vergleicht die Bausteine der letzten Fassung mit dem heutigen Stand der Quellen (`data_changes`). Nur
ein Vorschlag: „Neue Version vorbereiten“ legt einen Entwurf an, nichts veröffentlicht sich selbst.

**`league_rule_consents`:** `id`, `rule_version_id`, `version`, `league_id`, `season_id`, `squad_id`, `team_id`, `user_id`,
`created_at`. Eindeutig: (`rule_version_id`, `season_id`, `squad_id`, `user_id`); dazu Index `user_id` und (`season_id`, `squad_id`).
Zustimmen darf, wer für das Co-Team verantwortlich ist (`match_audience.responsible_ids`), und zwar nur der gültigen Fassung. Offen ist
sie für ein Co-Team mit aktiver Anmeldung, wenn es der letzten gültigen Fassung mit `requires_consent` (oder einer neueren) nicht zugestimmt
hat. Dann gibt es die Aufgabe `me.actions[]` `type: "rules_consent"` (`target_type: "league_rules"`, `rules_url`, kein `target_id`:
Apps ohne neuen Build zeigen die Zeile ohne Pfeil) und den Hinweis auf der Regelseite. **Nichts blockiert:** Melden, Aufstellen und
Spielen laufen weiter. Kontolöschung: gelöscht (`account_erasure.PURGED`), Auskunft: ja.

**Startseite:** `own_consent_tasks` lädt Seasons, Ligen, Fassungen (ohne Text), Teams und Zustimmungen gesammelt, die Zahl der Abfragen hängt nicht an der Zahl der Seasons.

**Am Spiel:** `matches_v2.rule_version_id` (optional) setzt `submit_v2_result` beim ersten Festschreiben eines Ergebnisses einer Staffel;
eine Korrektur lässt es stehen, das Zurücknehmen entfernt es. Andere Formate schreiben das Feld nie.

**`accepted_rules`, `accepted_privacy`:** Beim Zuteilen eines Co-Teams schreibt der Server beide `false`, die Zustimmung zu den Regeln steht allein in
`league_rule_consents`. Nur eine Anmeldung aus einem Antrag (B.4) trägt beide `true`, die Zustimmung steht dann im Antrag und in `league_rule_consents`. An Anmeldungen liest beide Felder kein Code; alte Zeilen bleiben unberührt, andere Anmeldewege auch.

**Unveränderlich auch von außen:** Die Mediathek schreibt veröffentlichte Fassungen nicht um (`media_audit.is_frozen`) und lässt die Bild-Migration dort aus.
Eine Datei, die eine veröffentlichte Fassung zeigt, lässt sich nicht drehen und nicht löschen, auch nicht mit Bestätigung (409); beim Duplikat ersetzen bleibt die
Kopie stehen. Entwürfe ändern sich mit. Eine Season oder Liga mit veröffentlichter Fassung oder mit Zustimmungen lässt sich nicht löschen (409, Grund im `delete-plan`,
Hinweis auf Archivieren), nur Entwürfe gehen mit.

**Sperren:** Veröffentlichen und Zustimmen halten die Sperre ihrer Season (`mutation_lock.league_season_resource`, dieselbe wie beim Zuteilen), das liga-weite
Regelwerk die der Liga (`league_resource`). Das Löschen hält nach den Staffeln die der Liga und aller Seasons bis zum letzten Schritt. Ist eine besetzt: 409,
bitte noch einmal. Die Mediathek schreibt nur mit der Bedingung `status: "draft"` (`media_audit.write_guard`, auch die Bild-Migration); Drehen und Löschen einer Datei
halten die Sperren der Entwürfe, die sie zeigen (`rule_draft_locks`). Bekannte Grenze: Speichert jemand genau in diesem Moment einen Entwurf neu mit dieser Datei und
veröffentlicht ihn noch während des Drehens, schützt die Sperre nicht, weil sie den Entwurf noch nicht kannte. Das Fenster sind Sekundenbruchteile, und der Vorgang
braucht zwei Schritte von Hand.

**Bilder:** Im Regelwerk nur eigene Uploads (`game_maps.IMAGE_URL`), mit Eintrag in der Mediathek (`media_uploads`). Der Server lehnt alles andere beim Speichern und
Veröffentlichen mit 422 ab, die Vorschau nennt es (`foreign_images`), das Web lädt es nicht (`markdownLite`, Option `imageAllowed`; andere Nutzer ohne Option bleiben unverändert) und zeigt einen Link. Die CSP bleibt.
Im PDF steht ein eigener Upload auf eigener Zeile als Bild, alles andere als `[Bild: …]`. Die PDF-Schrift kann nur Westeuropäisches: Zeichen wie → werden umschrieben,
Emoji fallen weg.

**Rechenlast:** Je Fassung höchstens 400 000 Zeichen und 400 Abschnitte mit allen Anlagen (`TEXT_TOTAL_MAX`, `SECTIONS_MAX`, 422). Über 60 000 Wörtern in geänderten
Abschnitten fällt der Vergleich auf ganze Abschnitte zurück (`coarse`, alt und neu), die Suche nach umbenannten Abschnitten prüft höchstens 900 Paare. PDF, Vergleich und Seite
werden je unveränderlicher Fassung einmal gerechnet (`league_rules_cache`, 64 MB je Prozess, gleichzeitige Abrufe warten auf eine Rechnung); die Sichtbarkeit prüft die Route
jedes Mal vorher, die Vorschau bleibt ohne Speicher. PDF und Vergleich: 60 Abrufe je Minute und Besucher im Server (`enforce_rate_limit`), in nginx Zone `tls_rules_heavy`
gegen Bursts.

**Staffel:** Gibt es für eine Season ein Regelwerk (eigenes oder der Liga), steht in `tournaments.rules` statt `rules_text` nur der
Hinweis auf die Regelseite. Das schreibt das Veröffentlichen sofort und das Übertragen (`SYNC_GROUPS.always`).

**Routen**

| Route | Wer | Zweck |
| --- | --- | --- |
| `GET /api/league-rules/leagues/{liga}` und `/seasons/{liga}/{season}` (`?version=<id>`) | wie Season-Sichtbarkeit | Regelseite: `source`, `version`, `sections`, `changes`, `versions`, `upcoming`, `fallback_text`, `consent` |
| `GET …/compare?base=<id>&target=<id>` | ebenso | Wort-für-Wort-Vergleich zweier Fassungen dieser Seite |
| `GET …/versions/{id}/pdf` (`?marks=0`) | ebenso | PDF der Fassung, mit Version und Datum auf jeder Seite, ohne `marks=0` mit Markierung |
| `POST /api/league-rules/consents` | angemeldet, verantwortlich | Zustimmung `{version_id, season_id, squad_id}`; mehrfach folgenlos |
| `GET /api/admin/league-rules/{scope}/{id}` | Zuständigkeit `rules` oder Bereich `leagues` | Entwurf, Fassungen, Geerbtes, Bausteine, `data_changes`, Stand der Zustimmungen |
| `PUT …/draft`, `POST …/draft/from-version`, `DELETE …/draft` | ebenso | Entwurf speichern, aus einer Fassung vorbereiten, verwerfen |
| `POST …/preview` | ebenso | Vorschau mit heutigen Bausteinen und Änderungen zur letzten Fassung |
| `POST …/publish` | ebenso | `{revision, valid_from, change_reason, requires_consent, confirm_empty}`; 409 bei gleichzeitigem Veröffentlichen; 422 `{code: "empty_vars", names, message}` bei leeren Variablen ohne `confirm_empty` |
| `POST …/proposal/publish` (#2269) | ebenso | `{base_version_id, fingerprint, valid_from, change_reason, requires_consent, confirm_empty}`: den Vorschlag „Daten geändert“ in einem Schritt freigeben; 409 mit Entwurf, veralteter Grundlage oder wenn die Datenbasis nicht mehr dem `fingerprint` des Vorschlags entspricht |

`GET /api/leagues/{liga}/{season}` trägt zusätzlich `rules`: `{source, version, valid_from, url, pdf_url, consent_open}` oder `null`.
`require_rules_editor` prüft das über `require_league`: Die Liga steht nie im Inhalt, eine Fassung aus einer anderen Liga ist im Geltungsbereich nicht zu finden (404). Die
Web-Route öffnet wie die anderen Liga-Seiten mit `allowLeagueStaff`, der Server bleibt maßgeblich. Eine Befangenheit gibt es beim Veröffentlichen nicht, das Regelwerk ist kein eigenes
Spiel. Bilder: Die Admin-Medien gehen über die Rolle, Zuständige ohne sie laden im Editor eigene Bilder hoch und sehen nur diese (`rulesMediaProps`).

**Seiten:** `/liga/<liga>/regeln` und `/liga/<liga>/<season>/regeln` (Season-Slug `regeln` ist reserviert), Pflege unter
`/admin/leagues/rules/{scope}/{id}`. Protokoll: `league.rules.draft`, `.draft_discard`, `.publish`, `.consent`, ohne Volltext.

#### Regelwerk aus den Einstellungen: Bausteine und Variablen (#2269)

Kein Wert einer Season steht fest im Regeltext. Was die Verwaltung einstellt (Modi, Ziele, Zeiten, Best of, Punkte, Fristen, Kader),
kommt als **Baustein** (ein ganzer Absatz, Tabelle oder Liste) oder als **Variable** (ein Wert mitten im Satz) in den Text. Beides wird
beim Veröffentlichen strukturiert eingefroren; ändert sich danach eine Einstellung, ändert sich die veröffentlichte Fassung **nie still**.
Logik: `services/league_rule_facts.py` (die Daten und ihre Darstellung je Baustein), `services/league_rule_vars.py` (Variablen),
Register weiter in `league_rule_blocks.BLOCKS`. Alles liest den heutigen Stand der Season; der Staffel-Stand (übertragen) ist bewusst
nicht die Quelle, weil das Regelwerk je Season gilt.

**Bausteine** (zusätzlich zu `map_pool`, `mode_order`, `loadout_bans`, `mode_settings`), je `{label, source, data}` eingefroren,
Darstellung erst beim Lesen, jeder Wert über `markdown_text.text_cell`:

| Baustein | Quelle | `data` | Darstellung |
| --- | --- | --- | --- |
| `[[baustein:checkin]]` „Check-in“ (D.2, #1652) | `checkin_rules` der Season (`checkin_rules.normalize`, nur Schlüssel aus `checkin_rules.DEFAULTS`); ohne gespeicherten Kasten `None` | `{rules: {…checkin_rules.DEFAULTS} \| null}` | Liste: Fenster (Minuten vor und nach dem Termin), Mindestzahl anwesender spielberechtigter Spieler je Team, Start sobald beide eingecheckt, Entscheidung der Leitung bei Fehlen; ohne Check-in der Satz „In dieser Season gibt es keinen Check-in.“ |
| `[[baustein:veto]]` „Veto“ (D.3, #1618) | `veto_rules` der Season (`league_veto_rules.normalize`, `facts.veto_rules_of`: nur mit `enabled` und Schritten), Namen der Modi vom Spiel | `{enabled: false}` oder `{enabled: true, team_a, step_seconds, steps: [{kind, mode, mode_label, team, position}], divisions: [{label, best_of}]}` (`divisions`: Ligen N mit eigenem Best of ohne Veto, Nr. 106, #2426; ältere Fassungen ohne das Feld) | Anlage B (#2426, Nr. 100): Liste Team A und B, Start, Zeit je Schritt, Zeitüberschreitung, Seitenwahl (keine, Nr. 92), Eingriffe der Leitung (Nr. 107), mit Vorgabe der Woche Regel und Bereit-Start; dann Tabelle Schritt · Modus · Aktion · Am Zug · Wirkung · Zeit und je Liga N „kein Veto“; aus heißt „In dieser Season gibt es kein Veto – die Maps werden beim Ergebnis eingetragen.“ `Block.is_empty`: Steht der Baustein ohne Vorlage allein in einer Anlage, entfällt sie (`league_rules_text.sections_of(empty_block=…)`, Seite, PDF und Vergleich) |
| `[[baustein:modes]]` „Modi der Season“ | Modi des geltenden Pools und der Modusfolge (ohne beides: alle nicht archivierten Modi des Spiels); Regel aus `result_rules` der Season, sonst des Spiels; Symbol, `players_per_side` und Beschreibung vom Spiel | `{rows: [{mode, label, icon_url?, players_per_side, description, rule: {kind, target, round_limit, time_limit_seconds, round_time_seconds, overtime, draw_allowed} \| null}]}` | Tabelle Modus · Ergebnisregel (Klartext: „Punkte bis zum Ziel 250 · Verlängerung bei Gleichstand · kein Remis“) · Zeit („10 Min. je Map · 1:30 Min. je Runde“) · Spieler je Seite; Symbol nur in `markdown` |
| `[[baustein:format]]` „Spielformat“ | `best_of`, `team_size`, `min_squad_size`, `max_squad_size`, `map_repeat`, `lineup_mode`, `lineup_min_players` der Season (`effective_settings`), dazu je Liga N die Abweichungen (`overrides`) | `{best_of, maps_to_win, team_size, min_squad_size, max_squad_size, map_repeat, lineup_mode, lineup_min_players, divisions: [{label, best_of, team_size, min_squad_size}]}` | Liste: Serie, Teamgröße, Kader, Map-Wiederholung, Teilnehmerliste; danach „Abweichend in Liga N: …“ |
| `[[baustein:table]]` „Tabelle und Wertung“ | `scoring_rules` der Season (`normalize_rules`, Altbestand mit seinen Vorgaben), dazu Liga N mit eigenen `scoring_rules` | `{points: {win, draw, loss}, points_mode, allow_draws, tiebreakers, head_to_head, forfeit_score, exit_rule, best_of, divisions: [{label, …dieselben Felder}]}` (`points_mode` `result` oder `maps`, #2312; eingefrorene Fassungen ohne das Feld gelten als `result`; `best_of` seit #2424, Liga N mit eigenem Best of steht bei `maps` als Abweichung) | Liste: Punkte (mit `maps`: „je gewonnene Map ein Punkt“ mit Beispiel aus dem Best of, `facts.map_points_example`: BO3 „2:1 ergibt 2 und 1“, BO5 „3:2 ergibt 3 und 2“, BO7 „4:3 ergibt 4 und 3“; ohne `best_of` ohne Zahlen), Remis, Reihenfolge bei Punktgleichheit, Kampflos, Beide nicht erschienen, Ausscheiden (E.1) |
| `[[baustein:schedule]]` „Termine“ | Kalender der Season (`start_date`, `weeks_total`, `matchday_days`, Standardtermin, `blocked_periods`), `match_schedule_response_hours`, `schedule_rules` (D.1) | `{weeks_total, start_day, end_day, matchday_days, weekday_from, weekday_to, default_weekday, default_time, blocked_periods: [{label, start_date, end_date}], response_hours, rules: {…D.1} \| null}` | Liste: Season und Spielwochen, Standardtermin, Sperrzeiten, Antwortfrist, 72-h-Regel, Verschiebungen, Erinnerung und überfällig; ohne `schedule_rules` ein Satz, dass Verschiebungen die Leitung entscheidet |
| `[[baustein:lead_rulings]]` „Wertung durch die Leitung“ (#2424, A7/A8) | `incident_answer_minutes`, `moss_upload_hours` der Season, ohne Feld die Vorgabe (`league_presets.PRESETS`) | `{incident_answer_minutes, moss_upload_hours}` | Zwei Punkte: frühe Phase eines Abbruchs prüft das System nicht, Einigung der Teams, sonst wertet die Leitung von Hand (Nr. 103, 24); fehlende MOSS-Datei nur ein Hinweis an die Leitung, gewertet wird von Hand (Nr. 109, 32) |
| `[[baustein:eligibility]]` „Spielberechtigung“ | B.3-Felder der Season (`league_eligibility.rules_view`), `entry_policy`, `unique_game_ids`, die Spiel-ID-Felder des Spiels (`player_id_fields[].label`), die Plattform je Season (#2270, `league_platform.season_block` → `values`) | `{min_age, one_team_per_season, new_player_wait_days, roster_deadline, transfer_windows: [{label, start_date, end_date}], entry_policy, auto_accept: bool | null, late_days: int | null, unique_game_ids, id_fields: [label], platform: {field, platforms, crossplay, input_device, divisions: [{label, platforms, crossplay, input_device}]} \| null}` | Liste: Zulassung, Annahme (#2348: nur mit Anmeldefenster, ältere Fassungen ohne `auto_accept` ohne Zeile), Nachmeldung (#2422: Frist und „nur die noch offenen Spielwochen, ohne Nachholspiele“, nur wenn das Fenster über den Start geht, sonst und in älteren Fassungen ohne Zeile), Mindestalter, Spiel-IDs, Plattform (Feld, erlaubte Plattformen, Crossplay, Eingabegerät, Abweichungen je Liga N), ein Co-Team je Season, Wartezeit, Stichtag, Transferfenster |

**Variablen** stehen als `{{name}}` im Fließtext (Groß und klein egal, Leerraum in den Klammern erlaubt). Der Wert wird wie ein
Bausteinwert eingesetzt (`text_cell`: nie Link, nie fett, nie Tabellenspalte) und beim Veröffentlichen je Season in
`league_rules.frozen_vars` (`{season_id: {name: {label, value}}}`) als Klartext eingefroren, dazu `vars_used`. Eine Fassung der Liga friert
zusätzlich unter dem Schlüssel `""` die Werte ein, die ohne Season gelten (`league.name`, `game.name`); auf der Seite der Liga steht
für alles andere „(je Season)“, für eine Season, die erst nach dem Veröffentlichen dazukam, „(noch nicht festgehalten)“. Ein bekannter
Name **ohne Wert** (die Season trägt das Feld nicht) wird nie still leer: Es steht „(nicht festgelegt)“ da, Vorschau und Vorschlag nennen
ihn unter `empty_vars` - aus demselben Schnappschuss, den das Veröffentlichen prüft, bei einer Fassung der Liga also aus allen Seasons,
die sie einfriert, auch wenn die Seite der Liga „(je Season)“ zeigt -, und das Veröffentlichen (normal wie über die Freigabe) verlangt
die ausdrückliche Bestätigung `confirm_empty` - sonst 422 mit `{code: "empty_vars", names, message}` (Entscheidung Fabian; `message`
sagt bei der Liga „in einer Season dieser Liga“). Das Web zeigt Liste und Haken auch dann, wenn erst diese Absage sie bringt. Ein
**unbekannter** Name (`unknown_vars`, auch `mode:<kennung>` eines Modus, den das Spiel nicht hat): deutlicher
Hinweis in der Vorschau, das Veröffentlichen antwortet 422 „Unbekannte Variable im Text: {{…}}“ mit der ganzen Liste.

| Variable | Wert (Klartext) |
| --- | --- |
| `league.name`, `game.name` | Name der Liga und des Spiels |
| `season.name`, `season.number`, `season.start`, `season.end`, `season.weeks` | Name, Nummer, erster und letzter Tag (Wiener Kalendertag, `TT.MM.JJJJ`), Zahl der Spielwochen |
| `best_of`, `maps_to_win`, `team_size`, `min_squad_size`, `max_squad_size` | Serie, Maps zum Sieg (⌊N/2⌋+1), Spieler je Map, Kadergrenzen |
| `map_repeat` | „nur in einem anderen Modus“ / „jede Map nur einmal“ / „frei“ |
| `lineup_mode`, `lineup_min_players` | „Teilnehmerliste je Spiel“ / „Aufstellung je Map“, Mindestzahl |
| `result_confirm_hours`, `lineup_amend_hours` | Bestätigungsfrist, Nachtragsfrist (Stunden) |
| `veto.step_seconds`, `veto.team_a` | Veto (D.3, #1618): „60 Sekunden“ je Schritt, „das Heimteam laut Spielplan“ / „per Los je Spiel“; ohne Veto in der Season „(nicht festgelegt)“ |
| `veto.presets` | Vorgabe der Woche (D.3, #2326): „Spielwoche 1: Hafen (Kontrolle); Spielwoche 2: Kai (Kontrolle)“ – nur Wochen mit Eintrag, nur Maps aus dem Pool; „noch keine eingetragen“ ohne Einträge, „(nicht festgelegt)“ ohne Schritt „Vorgabe der Woche“ in der Vorlage |
| `schedule.matchday_days`, `schedule.default_weekday`, `schedule.default_time`, `schedule.default_slot` | Tage je Spielwoche, Standardtag, Uhrzeit, „Sonntag, 20:00 Uhr“ |
| `schedule.response_hours`, `schedule.blocked_periods` | Antwortfrist auf Terminvorschläge, Sperrzeiten („Weihnachtspause 21.12.2026–03.01.2027“) |
| `schedule.home_rule_hours`, `schedule.reschedule_max`, `schedule.reschedule_notice_hours`, `schedule.result_reminder_hours`, `schedule.result_overdue_hours` | D.1-Regeln; ohne `schedule_rules` an der Season „(nicht festgelegt)“ |
| `table.points_win`, `table.points_draw`, `table.points_loss`, `table.draws` | Punkte, „möglich“ / „nicht möglich“ |
| `table.points` (#2312) | Punktevergabe in Worten: „Sieg 3, Niederlage 0 Punkte“ bzw. „je gewonnene Map ein Punkt (3:2 ergibt 3 und 2 Punkte, 3:0 ergibt 3 und 0)“ – das Beispiel aus dem Best of der Season (#2424) |
| `table.tiebreakers`, `table.head_to_head`, `table.forfeit_score`, `table.exit_rule` | Reihenfolge bei Punktgleichheit in Worten, Kriterien des direkten Vergleichs, Wertung kampflos, Regel beim Ausscheiden |
| `eligibility.min_age`, `eligibility.wait_days`, `eligibility.roster_deadline`, `eligibility.transfer_windows`, `eligibility.entry_policy`, `eligibility.id_fields` | B.3-Werte in Worten |
| `eligibility.platform`, `eligibility.crossplay`, `eligibility.input_device` | Plattform je Season (#2270): „PC und PlayStation“ / „alle Plattformen“, „an“ / „aus“, Eingabegerät in Worten; ohne Plattform-Feld „(nicht festgelegt)“ |
| `application.opens`, `application.closes`, `application.slots` | Anmeldefenster (Wiener Zeit) und Startplätze (B.4); `application.closes` ist das wirksame Ende mit Nachmeldefrist (#2422) |
| `application.late_days` | Nachmeldefrist in Tagen nach dem Season-Start (B.4, #2422) |
| `application.acceptance` (#2348) | Ganzer Satz ohne Punkt: „Anmeldungen werden automatisch angenommen, solange ein Startplatz frei ist; sind alle vergeben oder wartet schon jemand, kommen sie auf die Warteliste; die Liga-Leitung kann nachträglich mit Grund ablehnen oder auf die Warteliste zurückstufen“ oder „Die Liga-Leitung prüft jede Anmeldung“; ohne Anmeldefenster „(nicht festgelegt)“ |
| `protest.hours`, `appeal.hours`, `evidence.keep_days` | **Vorab angelegt:** Season-Felder `protest_hours` (Vorgabe 48), `appeal_hours` (48), `evidence_keep_days` (30). Ohne Feld gilt die Vorgabe (`league_rule_vars.PRESETS`). Die Einstellung kommt mit E.2 (Proteste) bzw. E.3 (Strafen) und schreibt **genau diese Felder**, Texte passen sich dann über den Vorschlag an |
| `match.break_after_map`, `match.break_minutes`, `incident.answer_minutes` | Season-Felder `map_break_after` (Vorgabe 2), `map_break_minutes` (5), `incident_answer_minutes` (10); ohne Feld gilt die Vorgabe. Einstellbar seit D.5 (#1619) im Reiter Spielbetrieb, Abschnitt „Vorfälle und Pausen“. Alle Felder für Vorfälle und Proteste stehen im Abschnitt „D.5/E.2-Vertrag“ (#2360) |
| `mode:<kennung>.name`, `.rule`, `.target`, `.round_limit`, `.time_limit`, `.round_time`, `.players`, `.overtime`, `.draw` | je Modus des Spiels: Name, Ergebnisregel in Klartext, Ziel, Rundenlimit, Zeitlimit („10 Min.“), Zeit je Runde, Spieler je Seite, „ja“/„nein“ |

**Ablauf bei Änderungen** (Obmann 03.11.): Ändert sich eine Einstellung, vergleicht die Verwaltung wie bisher die letzte Fassung mit
dem heutigen Stand (`data_changes`, jetzt mit `kind: "block" | "variable"` je Zeile). Dann zeigt sie **„Regelwerk muss freigegeben
werden“** an drei Stellen: im Season-Überblick (#2267), in „Mein Dienst“ (`GET /api/users/me/duty` → `rules_pending[]` je Season mit
`league_name`, `season_name`, `kind` `changed` | `draft`, `count`, `label`, `admin_url`; für wer in der Liga „Regeln veröffentlichen“
darf) und auf der Regelwerk-Seite. Dort entsteht der **Vorschlag** von selbst: `admin_view.proposal` = der Text der letzten Fassung mit
den Daten von heute (`sections` mit Markierung, `changes` gegen die Fassung) - ohne Entwurf, ohne Schreiben, solange kein Entwurf
liegt. Der Vorschlag trägt den **Fingerabdruck** seines Schnappschusses (`fingerprint`: Bausteine und Variablenwerte aller betroffenen
Seasons und die Namen von Liga, Spiel und Seasons - alles, was eingefroren wird, `league_rules.Snapshot`, stabil sortiert,
`league_rules.data_fingerprint`). Die Leitung prüft, gibt mit `POST /api/admin/league-rules/{scope}/{id}/proposal/publish`
`{base_version_id, fingerprint, valid_from, change_reason, requires_consent, confirm_empty}` frei (Recht `rules`) und wählt dabei, ob die
Teams neu zustimmen müssen. Unter der Sperre liest der Server den Schnappschuss neu: Weicht er vom `fingerprint` ab (eine Season-Einstellung
oder eine Umbenennung hält diese Sperre nicht), antwortet er 409 „Die Einstellungen haben sich inzwischen geändert - bitte den Vorschlag neu
prüfen“, und das Web lädt den Vorschlag neu; ebenso 409, wenn inzwischen ein Entwurf liegt oder die Grundlage nicht mehr die letzte Fassung
ist. Beide Prüfungen laufen vor dem Entwurf, es bleibt nichts liegen. Dann legt der Server den Entwurf aus der Fassung an und veröffentlicht
genau den geprüften Schnappschuss in einem Schritt, auch die Namen; Protokoll `league.rules.publish` mit `proposal: true`. „Neue Version
vorbereiten“ (Text vorher anpassen) bleibt der zweite Weg. Bis zur Freigabe gilt und zeigt die alte Fassung. Mit `requires_consent`
sehen die Verantwortlichen „Neue Fassung, bitte zustimmen“ (Aufgabe, Regelseite, Season-Seite, Team-Seite, Matchseite).

**Auffindbar:** `GET /api/leagues` trägt je Season `rules_url` (nur mit gültiger Fassung); die Liga-Übersicht zeigt den Link. Die
Team-Seite (`GET /api/teams/{tid}/squads/{sid}/eligibility`, je Season `rules_doc`) und die Matchseite (Block `league.rules`) tragen
`league_rules.rules_info`: `{url, pdf_url, label, version, valid_from, consent: {required, agreed, agreed_at} | null}` - der Stand der
Zustimmung des eigenen Co-Teams, nie der eines anderen.

**Editor:** `admin_view.variables[]` (`{name, label, hint, token, value, group}`, aufgelöst für die Season; `mode:…` je Modus des
Spiels) und `blocks[]` zum Einfügen an der Schreibmarke, dazu die Hilfe-Liste. Die Vorschau zeigt aufgelöste Werte, `unknown_vars`
und `empty_vars`.

### B.3 Spielberechtigung (#2204)

`services/league_eligibility.py` ist **die eine Prüfung** für Anmeldung, Kaderaufnahme, Teilnehmerliste und später den Check-in
(D.2 ruft `league_eligibility.check_participants` auf). Der Stand der Spiel-ID bleibt in `league_roster.status`, die Eignung legt
sich darüber. Kein Wert eines Titels steht im Code. **Ohne Feld verhält sich alles wie vorher:** Seasons von vor B.3 tragen die
neuen Felder nicht und prüfen nichts Neues.

**Einstellungen an `league_seasons`** (Bereich `leagues` oder Zuständigkeit `season`; Vorgabe nur beim Anlegen einer neuen Season):

| Feld | Typ | Vorgabe neu | Fehlt | Bedeutung |
| --- | --- | --- | --- | --- |
| `min_squad_size` | int | 3 | `team_size` | Mindestkader. Bei `lineup_mode: series` darf er unter `team_size` liegen, nie unter `lineup_min_players` |
| `max_squad_size` | int 1–200 | 50 | keine Grenze | Höchstkader. Gilt bei Zuteilen, Aufnahme, Transfer |
| `one_team_per_season` | bool | `true` | `false` | Eine Person steht in einer Season nur in einem Co-Team. In anderen Seasons und Ligen frei |
| `new_player_wait_days` | int 0–60 | 7 | keine Wartezeit | Wartezeit nach dem Ende von Spieltag 1, 0 = aus |
| `roster_deadline` | Kalendertag | keiner | keiner | Wie bisher: Neue warten auf Freigabe, Abgänge frei (`roster-settings`, `roster`) |
| `transfer_windows` | `[{start_date, end_date, label?}]` | `[]` | `[]` | Wiener Kalendertage, höchstens 10. Leer: Es gibt keine Transfers |
| `min_age` | int 0–99 | 18 | keine Prüfung | Mindestalter am Prüftag, 0 = aus. Selbstauskunft über `users.birth_date` |
| `unique_game_ids` | bool | `true` | `false` | Jede Spiel-ID nur einmal je Season |
| `lineup_mode` | `series` \| `per_map` | `series` | `per_map` | Teilnehmerliste einmal je Spiel oder Aufstellung je Map wie bisher |
| `lineup_min_players` | int 1–20 | 3 | – | Mindestzahl der Teilnehmerliste, nur bei `series`. Nach oben offen |

`lineup_mode` und `lineup_min_players` trägt auch die Staffel (`staffel_fields`, Gruppe `before_result`), Staffeln ohne Feld bleiben `per_map`.
`TournamentUpdate` nimmt beide nicht an. Die anderen Felder liest `league_eligibility` wie den Stichtag direkt an der Season.

**Felder am Spiel** (`games.player_id_fields[]`, alle optional, ohne sie wie bisher):

| Feld | Typ | Bedeutung |
| --- | --- | --- |
| `key` | str | Pflicht, je Spiel eindeutig (#2249): Unter ihm stehen die IDs der Spieler (`users.game_ids.<spiel>.<key>`). Doppelt oder leer: 422; was schon doppelt oder leer gespeichert ist (Altbestand), hält ein anderes Speichern nicht auf. Die Verwaltung ändert einen gespeicherten Schlüssel nie, auch keinen nicht kanonischen („PSN-ID“) oder leeren, und schickt fremde Angaben am Feld unverändert zurück. **Speicherort:** Das Profil speichert alle Felder, die für ein Spiel gelten, unter dem Slug seiner **effektiven ID-Quelle** (`identity_source_game_id`, sonst bei `inherit_player_ids` das Hauptspiel, sonst das Spiel selbst), der Kader in `league_rosters.player_ids`. **Wegfallen** darf ein Schlüssel, unter dem schon IDs stehen, nur mit `confirm_removed_keys: [key]` im `PATCH` - verglichen werden die effektiven Felder und die effektive Quelle vor und nach dem Speichern, also auch bei anderer ID-Quelle, anderem Hauptspiel, ausgeschaltetem Erben oder einem ausdrücklich geänderten Slug (ein neuer Name ändert den Slug eines bestehenden Spiels nicht); gezählt wird nur, wer den Wert danach unter keinem lesbaren Pfad mehr hat. Sonst 409 mit `detail: {code: "id_keys_in_use", keys: {key: Personen}, message}`. Gezählt wird je Person einmal (ohne anonymisierte Konten) mit `distinct` auf genau dem Pfad. Bestätigt schreibt der Server `game.player_id_fields.remove` mit `{keys: {key: Personen}}` ins Protokoll; `GET /api/games/{id}/usage` trägt die Zahlen als `id_fields`, und `counts.profiles` zählt fürs Löschen auch IDs unter der ID-Quelle und Kader-Einträge des Spiels (Index `league_rosters.game_id`). Ohne gespeicherte IDs fällt ein Feld einfach weg |
| `pattern` | str ≤ 200 | Regulärer Ausdruck für den ganzen Wert. Der Server prüft beim Speichern, ob er gültig ist |
| `format_hint` | str ≤ 120 | Beispiel oder Beschreibung, steht im Profil und in jeder Meldung zum Format |
| `options` | `[str]`, höchstens 30 | Auswahl statt Freitext. So wird die **Plattform** zum Feld: Pflicht über `required`, einmal je Season festgehalten wie jede ID |
| `unique_in_season` | bool | `false` nimmt das Feld aus der Eindeutigkeit aus (Vorgabe: Felder mit `options` sind ausgenommen, alle anderen dabei) |
| `platform` | bool | `true` kennzeichnet das Feld als **Plattform** (#2281). Höchstens ein Feld je Spiel, nur mit `options` (sonst 422); geerbt über die ID-Quelle - trägt sie schon eines, darf das Spiel kein zweites kennzeichnen (422). Die Season schlägt es vor (`suggested_field` in `GET …/platform`), gewählt wird weiter `platform_field` an der Season |

Das Profil lehnt beim Speichern nur Werte ab, die neu sind und nicht zu `pattern` oder `options` passen. Fehlen beide, gibt es keine Prüfung.

**Plattform je Season (#2270).** Die Season wählt das Feld; seit #2281 schlägt sie das am Spiel mit `platform` gekennzeichnete vor (ohne Kennzeichnung wie bisher). Einstellungen an `league_seasons`,
gepflegt im Abschnitt „Plattform und Eingabegerät“ des Reiters „Anmeldung und Kader“ (`#plattform`). Gespeichert wird mit dem Reiter über
`PATCH /api/admin/leagues/seasons/{id}` (Zuständigkeit `season`; trägt die Anfrage die vier Felder unverändert, prüft sie nichts, damit ein am Spiel
verschwundenes Feld das Speichern des Reiters nicht aufhält; Protokoll zusätzlich `league.season.platform` mit vorher und nachher). Wählbare Felder,
Optionen und was je Liga N gilt liefert `GET /api/admin/leagues/seasons/{id}/platform` (jede Zuständigkeit). Die Felder wirken sofort, ohne Übertragen;
Logik in `services/league_platform.py`:

| Feld | Typ | Vorgabe neu | Fehlt | Bedeutung |
| --- | --- | --- | --- | --- |
| `platform_field` | str | keiner | keine Prüfung | `key` des ID-Felds mit `options` (auch vom Hauptspiel geerbt), in dem die Plattform steht |
| `allowed_platforms` | `[str]`, höchstens 30 | `[]` | `[]` | Erlaubte Plattformen aus den `options` des Felds. Leer: alle, keine Prüfung. Alle angehakt: jede erlaubt, die Angabe ist aber Pflicht |
| `crossplay` | bool \| `null` | `null` | keine Angabe | Plattformübergreifend an oder aus. Nur Angabe für Regelwerk und Ligaseite, nicht geprüft |
| `input_device` | `controller` \| `mouse_keyboard` \| `both` \| `null` | `null` | keine Angabe | Eingabegerät Controller, Maus und Tastatur oder beides. Nur Angabe, nicht prüfbar |

Liga N weicht über `overrides` ab: `allowed_platforms`, `crossplay`, `input_device` (das Feld gilt für die ganze Season). Fehlt der Schlüssel, gilt die Season;
`allowed_platforms: []` heißt in Liga N „alle erlaubt“, auch wenn die Season eingrenzt. Gepflegt im Liga-N-Blatt.

Beim Speichern (422 mit Satz): Das Feld muss am Spiel ein Feld mit Auswahl sein. Erlaubt sind nur Werte aus seinen `options`; was die Season oder Liga N schon
gespeichert hat, bleibt wählbar, auch wenn das Spiel den Wert nicht mehr anbietet. Erlaubte Plattformen (Season oder Liga N) brauchen das Feld. Die Season lässt
das Feld nicht leeren oder wechseln, solange eine Liga N eigene Plattformen trägt, die zum neuen Feld nicht passen. Gibt es das gewählte Feld am Spiel nicht mehr,
prüft die Season nichts, und der Kasten sagt das.

**Die Plattform einer Person** ist der festgehaltene Wert in `league_rosters.player_ids` (nur, wenn das Feld Pflicht ist, wird er mit der ID festgehalten und
gilt die ganze Season), sonst der Wert im Profil. Damit die Plattform je Season festgehalten wird, das Plattform-Feld am Spiel als Pflicht führen. Stand in `league_eligibility.status`, nach `age_not_met` und vor `waiting`, aber nur, wenn der ID-Stand passt:
Ein fehlerhafter ID-Stand (`late`, `missing`, `format`, `taken`) bleibt stehen und zählt beim Zuteilen als Hinweis, nicht als andere Plattform.

| Stand | Wann | Meldung |
| --- | --- | --- |
| `platform_not_allowed` | Wert steht nicht unter den erlaubten, die Spiel-ID passt | „Diese Season ist nur für PC – angegeben ist PlayStation.“ Grenzt Liga N selbst ein: „Liga 2 ist nur für …“ |
| `platform_missing` | kein Wert, die Spiel-ID passt (ist das Feld Pflicht, sagt es schon `missing`) | „Plattform fehlt im Profil.“ (Name des Felds) |

**Welche Regel gilt:** In einer Staffel Season plus ihre Liga N. Wo die Liga noch nicht feststeht (Prüfung der Selbstanmeldung, B.4), die weiteste aller aktiven
Liga N: die Vereinigung ihrer erlaubten Plattformen, eine Liga N ohne Grenze hebt die Prüfung auf (wie beim Mindestkader). Die Kaderübersicht prüft je Co-Team mit der Liga N seiner Staffel.

**Wirkung:** Selbstanmeldung (B.4): Wer auf einer nicht erlaubten Plattform spielt oder keine angibt, zählt nicht als spielberechtigt und steht als Hinweis da.
Zuteilen (auch aus einem Antrag): Hinweis im Dialog (`squad-candidates`: `notes` je Co-Team, dazu `shortfall`, wenn weniger spielberechtigt sind als
die Check-in-Mindestzahl der Staffel, `league_eligibility.ready_minimum`, #2322) – das hält seit #2313 weder Anmeldung noch Zuteilen auf (siehe
„Fehlende Angaben“ unten). Teilnehmerliste, Aufstellung je Map und der
Check-in lesen `status`. Die Aufnahme in einen Kader prüft die Plattform nicht. Normale Turniere kennen die Einstellung nicht.

**Antworten:** `GET /api/leagues/{liga}/{season}` trägt `platform` (`null` ohne jede Angabe): `{field_label, allowed, crossplay, input_device, input_device_label,
values, divisions: [{id, label, …, differs}]}`. `values` sind die Texte für das Regelwerk (#2269): `platforms` („PC“, „PC und PlayStation“, „alle Plattformen“),
`crossplay` („an“, „aus“ oder `null`), `input_device` (Wort oder `null`). Dasselbe steht in `GET …/application`; ohne `divisions` und für die Liga N der Staffel
unter `rules.platform` der Team-Seite, für die Season unter `rules.platform` der Kaderübersicht. **Seasons ohne die Felder prüfen nichts Neues.**

**Felder an `league_rosters`:**

| Feld | Bedeutung |
| --- | --- |
| `squad_joined_at` | `{squad_id: ISO}`: erste Aufnahme je Co-Team, wird nie überschrieben |
| `wait_from` | `{squad_id: ISO}`: Beginn der Wartezeit in diesem Co-Team. Gesetzt bei Aufnahme nach dem Ende von Spieltag 1 und bei jedem genehmigten Transfer (dort immer neu), nie beim Zuteilen durch die Leitung |
| `wait_waivers` | `[{squad_id, at, by, reason}]`: Aufhebungen der Leitung. Eine gilt nur für die Wartezeit, die zu ihr lief |
| `id_keys` | `[str]`: normalisierte IDs für den eindeutigen Teilindex (`season_id`, `id_keys`), nur in Seasons mit `unique_game_ids`. Fehlt das Feld, greift der Index nicht |

**Neue Sammlung `league_transfers`:** `id`, `season_id`, `league_id`, `user_id`, `from_squad_id`, `to_squad_id`, `to_team_id`, `status`
(`pending`, `approved`, `rejected`, `withdrawn`), `requested_by`, `requested_at`, `decided_by`, `decided_at`, `reason`. Ein offener Antrag je Person und Season
(eindeutiger Teilindex). Löschen des Kontos löscht die Zeilen, die Auskunft enthält sie.

**Stand einer Person** (`league_eligibility.status`, Vorrang in dieser Reihenfolge): `banned`, `other_team`, `age_missing`, `age_not_met`,
`platform_not_allowed`, `platform_missing` (#2270, beide nur bei passendem ID-Stand), `waiting`, dann der ID-Stand `late`, `missing`, `format`, `taken`, `pending`, `locked`, `free`. `ok`: spielberechtigt. Dazu `until` bei `waiting` und
`age`: `null` (keine Regel), `met` oder `missing`. Für das Unterschreiten gibt es außerhalb der Person selbst nur den Stand `age_not_met` ohne Zahl.

**Regeln je Einstellung:**

| Regel | Wann | Meldung sagt |
| --- | --- | --- |
| `max_squad_size` | Zuteilen, Aufnahme, Transfer (422) | wie viele erlaubt sind |
| `min_squad_size` | Zuteilen (wie bisher). Abgang bleibt möglich, Warnung und Aufgabe aus #2202 | wie viele fehlen |
| `one_team_per_season` | Zuteilen, Aufnahme (409): schon in einem anderen Co-Team oder dort gestanden, solange dieses in der Season angemeldet ist. Teilnehmerliste: aktuell in zwei Co-Teams | dass ein Transfer nötig ist |
| `min_age` | Teilnehmerliste, Aufstellung, Check-in. Anmeldung, Zuteilen, Aufnahme und Transfer nur Hinweis (#2313) | „Geburtsdatum fehlt“ mit Weg ins Profil, sonst „erfüllt die Altersvorgabe nicht“. Nie ein Datum |
| `new_player_wait_days` | Teilnehmerliste, Check-in. Aufnahme bleibt möglich, Hinweis an Person und Verantwortliche. Neuzugang erst nach dem Ende von Spieltag 1, Transfer immer | bis wann gewartet wird |
| Spiel-ID, Format, Eindeutigkeit | Festhalten, Freigabe, Teilnehmerliste. Eine schon festgehaltene ID bleibt gültig. Meldung nennt nie, wem die ID gehört | was zu tun ist |
| Transferfenster | Antrag (409 außerhalb). Entscheidung auch nach dem Fenster | wann es offen ist |

**Spieltag 1** endet mit `matchday_schedule.tournament_matchday_window(staffel, 1).end`. Wartezeit ist `wait_from + new_player_wait_days` in Wiener Zeit.
Ein gewöhnlicher Neuzugang spielt bis zum Ende von Spieltag 1 sofort, danach wartet er ab der Aufnahme. Der Wiedereintritt ins selbe Co-Team startet keine neue Wartezeit. Ein genehmigter **Transfer wartet immer** ab der Kaderaufnahme (Entscheidung Nr. 71, Regelwerk § 4.6): auch vor dem Ende von Spieltag 1, auch wenn die Person das alte Co-Team schon verlassen hat, auch im Co-Team, in dem sie früher stand. Das Zuteilen eines Co-Teams durch die Leitung startet keine Wartezeit. Aufhebung: `POST /api/admin/leagues/seasons/{id}/roster/{uid}/waive-wait` mit
`squad_id` und `reason` (mindestens fünf Zeichen), Recht `roster`, Protokoll `league.roster.wait_waive`.

**Transfers:** `POST /api/teams/{tid}/squads/{sid}/transfers` mit `user_id` (Recht wie Kader ändern, 409 außerhalb des Fensters, Person muss im Hauptteam
stehen), `GET` dasselbe, `DELETE …/transfers/{id}` zieht zurück. Leitung: `GET /api/admin/leagues/seasons/{id}/transfers`,
`POST …/transfers/{id}/approve`, `…/reject` mit `reason`, Recht `roster`. Genehmigen läuft unter der Season-Sperre `league_season:{id}:squads`:
prüft Höchstkader und Rolle im alten Co-Team (das Alter seit #2313 nicht mehr: ohne passendes Geburtsdatum geht der Wechsel, die Person spielt nur nicht), nimmt aus dem alten und setzt ins neue Co-Team, startet die Wartezeit, benachrichtigt Person und beide Teamleitungen samt dem Tag, ab dem sie spielen darf, warnt bei zu kleinem Kader. Protokoll `league.transfer.request`, `.approve`,
`.reject`, `.withdraw`. Ein Transfer ist nur nötig, wenn `one_team_per_season` gilt.

**Teilnehmerliste** (`lineup_mode: series`):

| Feld | Inhalt |
| --- | --- |
| `matches_v2.lineups` | `{registration_id: [user_id]}`: wer gespielt hat, geltend ab der Bestätigung. Nur für Beteiligte und Liga-Leitung sichtbar, `INTERNAL_KEYS` |
| `reports[].lineup` | die Liste der eigenen Seite in dieser Meldung |
| `lineups_missing` | Seiten ohne Liste, wie bisher |
| `lineup_user_ids` | Vereinigung aus `games[].lineups`, `lineups` und offenen Meldungen. Die Doppel-Einsatz-Prüfung liest weiter hier |
| `lineup_overdue_at` | Frist abgelaufen, Fall bei der Leitung (Art `match_attention`, `meta.reason` `lineup_overdue`, Recht `matches` oder `results`), intern |

Melden und Bestätigen im Web: `games` wie bisher ohne Aufstellung, dazu `lineup: [user_id]` der eigenen Seite. Mindestens `lineup_min_players`, nach oben offen, nur spielberechtigte
Kaderspieler (Altbestand der Seite bleibt), nie auf beiden Seiten. Die App bestätigt ohne `games` und ohne Liste: Das Ergebnis gilt, die Seite landet in `lineups_missing`. Die
Automatik nach 48 h übernimmt die Liste der Meldung. Nachtrag: `PUT /api/matches/{id}/lineups` mit `{lineup: [user_id]}`, Captain oder Vertreter, nur die eigene Seite, bis `lineup_amend_hours`
ab `completed_at`; danach geht der Fall im Fristen-Job an die Leitung (`match_deadline_sweep.sweep_overdue_lineups`), die mit Grund nachträgt. Das Ergebnis bleibt immer gültig. Leitung:
`POST /result` mit `lineups: {registration_id: [user_id]}`, je Seite freiwillig. Wer nicht auf der Liste steht, zählt nicht als Einsatz (`league_games.participants`, liest #2214). `games[].lineups` in Staffeln mit `per_map`
bleiben gültig und lesbar. Eine Wertung (kampflos) nimmt auch die Liste weg.

**Kaderänderungen im Protokoll:** Jede Änderung am Kader eines Co-Teams in einer nicht beendeten Staffel schreibt `league.squad.roster` mit `squad_id`, `added`, `removed`. Austritt und Rauswurf aus dem Hauptteam ebenso.
**Griff von außen:** Ändert die Liga-Leitung einen Co-Team-Kader oder dessen Rollen (Löschen geht in einer laufenden Staffel nicht), bekommen Leitung und Co-Leitung des Hauptteams eine Nachricht mit wer, was, wann (Art `team_role_changed`, `meta.reason` `league_squad_edit`, Schlüssel `league-squad-edit:<squad>:<Zeitpunkt>:<user>`).

**Mail:** Vorlage `league_notice` (Einstellung wie Spiel-Hinweise): Teilnehmerliste fehlt, Griff von außen, Transfer entschieden, Wartezeit der eigenen Person. Sonst bleibt es bei Postfach, Push und Discord.

**Antworten an das Web:** `GET /api/me/league-eligibility` (eigener Stand je Season, ohne Datum). `GET /api/teams/{tid}/squads/{sid}/eligibility`: Stand je Kaderspieler und je möglichem Neuzugang, offene Transfers, Fenster; für Teamleitung, Captain, Vertreter und Liga-Recht `roster`.
`league_requirement` an `GET /api/teams/{id}/squads` trägt zusätzlich `max_size`, `min_age`, `transfers_open`. `GET …/seasons/{id}/roster`: `eligibility` je Spieler (`state`, `ok`, `reason`, `until`, `age`) und `counts.waiting`, `counts.age`.
Der Block `league` der Matchseite trägt `lineup_mode`, `lineup_min_players`, `participants`, `own_lineup`, `lineup_overdue`.

**Datenschutz:** Die Liga-Prüfung und ihre Antworten nennen nie ein Datum oder Alter der Person, weder Stand, Team-Seite, Kaderübersicht, Fehlertext, Nachricht, Mail noch Protokoll. Gelesen wird `users.birth_date` dafür an einer Stelle (`league_eligibility._ages`), heraus kommen nur `met`, `missing` oder der Stand `age_not_met` (Wächter: `test_league_birth_date_guard_unit.py`). Das öffentliche Profil kann das Feld nach der freiwilligen Sichtbarkeits-Einstellung der Person selbst zeigen (`user_routes._visible_field`); das ist kein Liga-Weg und von dieser Regel nicht berührt. Die Gegenseite sieht keinen Eignungsgrund. Eine Meldung zu einer doppelten Spiel-ID nennt keinen Inhaber. Die Auskunft enthält `league_rosters`, `league_transfers` und `league_appearances` (Spiele, in denen die Person auf einer Teilnehmerliste, in `games[].lineups` oder einer offenen Meldung steht, auch ohne `lineup_user_ids`, nur die eigene Seite). Das Löschen des Kontos löscht Kadereinträge und Anträge; `matches_v2` bleibt als Sportdaten, das Konto heißt dort „Gelöschter User“.

**Audit-Aktionen neu:** `league.squad.roster`, `league.roster.wait_waive`, `league.transfer.request|approve|reject|withdraw`, `match.lineup.overdue`,
`league.season.platform` (#2270).

**Fehlende Angaben sperren erst beim Spielen (#2313, ersetzt Entscheidung Nr. 74).** Eine fehlende oder unpassende Angabe im Profil hält weder die
Selbstanmeldung (B.4) noch das Annehmen und Zuteilen durch die Leitung auf. Gemeint sind die Stände `age_missing`, `age_not_met` (Geburtsdatum da, Alter
darunter: wie „fehlt“), `platform_missing`, `platform_not_allowed` und die ID-Stände `missing`, `format`, `taken`, `late`, dazu „weniger spielberechtigte Spieler
als der Mindestkader“. Gesperrt wird erst, wo gespielt wird: Wer nicht `ok` ist, kann nicht eingecheckt (D.2) und nicht aufgestellt werden (Teilnehmerliste,
Aufstellung je Map, `check_participants`). Ein Team mit weniger spielberechtigten Spielern als `min_present` kann nicht einchecken; nach dem Fenster gibt es wie
bisher nur den Vorschlag „nicht erschienen“ an die Leitung, nie eine Wertung. Inhaltliche Gründe bleiben Sperren: Fenster, Startplätze, offener Antrag,
Kadergröße (Mitglieder, nicht Eignung), Höchstkader, ein Co-Team je Season, Spiel des Co-Teams, `entry_policy`, gültiges Regelwerk und die Zustimmung.
Auch die **Aufnahme in einen Kader** einer laufenden Season und die **Genehmigung eines Transfers** gehen ohne oder mit zu jungem Geburtsdatum durch
(Fabian 09.11., `roster_addition_problem`): Die Person steht dann im Kader, ist aber nicht spielberechtigt. Die Team-Seite führt sie bei den möglichen
Neuzugängen als „aufnehmbar, spielen erst mit der fehlenden Angabe“ (`can_add: true` mit `reason`). Höchstkader, ein Co-Team je Season und das Transferfenster
bleiben Sperren.

`league_eligibility.open_points(ctx, squad, minimum=…)` liefert die offenen Punkte eines Co-Teams: `players` (je nicht spielberechtigter Person `id`, `name`,
`state`, `reason`, `fixable`: selbst im Profil behebbar) und `shortfall` (Satz oder `null`, wenn weniger als `minimum` spielberechtigt sind). Selbst behebbar
(`FIXABLE_STATES`): `age_missing`, `platform_missing`, `platform_not_allowed`, `missing`, `format`, `taken`.

**Erinnerungen** (`services/league_open_points.py`, Art `tournament_registration`, `meta.reason` `league_open_points`, nur Postfach und Push): an jede
betroffene Person mit behebbarem Stand („Für <Season> fehlt bei dir noch: <Grund>“, Link ins eigene Profil: Geburtsdatum `/profile?tab=basic`, sonst
`/profile?tab=gaming` - leiten seit #2059 nach Mein Bereich → Profil) und an Captain und Vertreter (ohne beide die Hauptteam-Leitung) eine Übersicht mit Namen, Ständen und `shortfall`, Link zur Ligaseite.
Zweimal je Co-Team: beim Einreichen (Schlüssel `league-open-points:<antrag>:submit:player|team:<user>`) und vor dem ersten Spiel der Staffel
(`league-open-points:<anmeldung>:first-match:player|team:<user>`). `player` ist die eigene Angabe, `team` die Übersicht - getrennt, damit ein Captain mit eigenem
offenem Punkt beides bekommt. Das zweite läuft im Job `match_reminders` (alle fünf Minuten): Staffeln mit einem offenen Spiel der Seite
innerhalb von `checkin_rules.open_points_remind_hours` (Vorgabe 48, 0 = aus; ohne Check-in-Regeln 48), nur für Anmeldungen mit aktivem Status
(`pending`, `approved`, `checked_in`, `waitlist`; nicht zurückgezogen oder disqualifiziert) und nur solange die Anmeldung noch kein begonnenes oder
entschiedenes Spiel hat. Scheitert die Erinnerung beim Einreichen, bleibt der Antrag gespeichert (Fehler nur im Log). Ein zweiter Lauf findet den Schlüssel und schickt nichts. Nie ein Datum oder Alter in Texten.

**Strafen (E.3):** Eine laufende Sperre setzt den Stand `sanctioned` (`league_sanction_bans.bans`, Abschnitt „E.3 Strafen“). Er geht jedem Stand außer `banned` vor, sperrt Check-in, Aufstellung und Anmeldung und ist keine „fehlende Angabe“.

### B.4 Selbstanmeldung (#2205, #1623, #1665)

Captain oder Vertreter melden ein vorhandenes Co-Team auf der Ligaseite für eine Season an. Die Leitung nimmt an, lehnt ab oder setzt auf die Warteliste und
teilt Liga N und Staffel zu. Erst dann entsteht die `tournament_registrations`-Zeile. Logik in `services/league_applications.py`, Routen in `routes/league_application_routes.py`.
**Ohne Anmeldefenster an der Season gibt es keine Selbstanmeldung**, und alles bleibt wie vorher. Das Zuteilen auf der Staffel-Seite („Co-Team zuteilen“) bleibt als Sonderweg.
Mit `application_auto_accept` (#2348, Entscheidung Nr. 126) entscheidet die Season beim Einreichen selbst, siehe **Automatisch annehmen** unten.

**Einstellungen an `league_seasons`** (Zuständigkeit `season`, alle optional; wirken sofort, kein Übertragen):

| Feld | Typ | Vorgabe neu | Fehlt | Bedeutung |
| --- | --- | --- | --- | --- |
| `application_opens_at`, `application_closes_at` | ISO (UTC), nur zusammen, Ende nach Beginn | keine | keine Selbstanmeldung | Anmeldefenster, in der Verwaltung als Wiener Zeit eingegeben. Beginn zählt, Ende nicht mehr |
| `application_slots` | int 1–500 | keine | keine Grenze | Startplätze der Season. Belegt: aktive Co-Team-Anmeldungen (`pending`, `approved`, `checked_in`) der Staffeln plus angenommene Anträge ohne Zuteilung |
| `application_waitlist` | bool | `true` | `false` | Warteliste möglich. Ohne sie nimmt die Season bei vollen Plätzen keine Anmeldung mehr an |
| `application_waitlist_limit` | int 1–500 | keine | keine Grenze | Höchstzahl auf der Warteliste |
| `application_waitlist_note` | str ≤ 500 | leer | kein Text | Eigener Satz zur Warteliste, steht öffentlich auf der Ligaseite |
| `entry_policy` | `all` \| `members` | `all` | `all` | Zulassung. `members`: Jeder im Kader muss Mitglied sein (dieselbe Regel wie Sichtbarkeit „Nur Mitglieder“) |
| `sibling_squads_in_staffel` | bool | `false` | `false` | Zwei Co-Teams eines Hauptteams in derselben Staffel. Ein Co-Team bleibt je Season in einer Staffel. Gilt auch fürs Zuteilen. Mit `true` lautet `identity_key` `<tid>:team:<team_id>:squad:<squad_id>` |
| `new_squads_lowest_division` (#1623) | bool | `true` | `false` | Neue Co-Teams starten in der untersten aktiven Liga N (Entscheidung 15.10.). Annehmen mit Staffel und Zuteilen in eine andere Liga N antworten 422 („Neue Co-Teams starten in der untersten Liga (Liga N). …“), außer mit `deviation_reason` (mindestens fünf Zeichen; steht als `assignment.deviation_reason` und im Protokoll). Übernommene Co-Teams (F.2) folgen weiter ihrer `carry_over.division_id`. Mit nur einer Liga N ändert sich nichts. Der Sonderweg „Co-Team zuteilen“ der Staffel-Seite prüft das nicht (wie bei Übernommenen) |
| `application_privacy_text` | str ≤ 2000 | leer | Platzhalter-Satz | Hinweis zum Datenschutz bei der Anmeldung. Den Wortlaut pflegt die Leitung, der Text steht mit im Antrag. Konten ohne Mitgliedschaft sehen ihn erst nach der Freigabe (#1665, unten „Gastteams“) |
| `application_privacy_release` (#1665) | `{text, at, by}` | – | Gäste sehen den Platzhalter | Freigabe des Superadmins für Gäste, gilt nur für genau diesen Wortlaut (`PUT …/seasons/{id}/privacy-release`). Nicht über `PATCH` |
| `application_auto_accept` (#2348) | bool | `false` | `false` | Anmeldungen automatisch annehmen. `null` lässt den Wert stehen. Kein Staffel-Feld, darum nicht in `SYNC_GROUPS`; Protokoll wie die übrigen Felder über `league.season.update` (`data.fields`), beim Umschalten dazu `league.season.auto_accept` mit `before` und `after` |

**`league_applications`** (eine Zeile je Antrag, ein neuer Antrag nach Ablehnung oder Rückzug ist eine neue Zeile):

| Feld | Typ | Bedeutung |
| --- | --- | --- |
| `id`, `league_id`, `season_id`, `team_id`, `squad_id` | str | Einordnung |
| `team_name`, `squad_name`, `display_name` | str | Schnappschuss |
| `status` | `submitted` \| `in_review` \| `accepted` \| `rejected` \| `waitlist` \| `withdrawn` | Stand |
| `active_key` | str | `<season_id>:<squad_id>`, nur an offenen Anträgen (alles außer `rejected`, `withdrawn`). Eindeutig, sparse |
| `applied_by`, `submitted_at` | str, ISO | Wer wann eingereicht hat |
| `rule_consent` | `{consent_id, rule_version_id, version, user_id, at}` | Die Fassung, der zugestimmt wurde. Dieselbe Zustimmung steht in `league_rule_consents` |
| `privacy_consent` | `{text, user_id, at}` | Der Wortlaut, dem zugestimmt wurde |
| `decided_by`, `decided_at`, `decision_reason` | str, ISO, str | Letzte Entscheidung der Leitung. Der Grund ist beim Ablehnen Pflicht, beim Zurückstufen einer angenommenen Anmeldung auch (#2348, automatisch oder von Hand angenommen). Entscheidet die Season (#2348), ist `decided_by` `null` |
| `auto_accepted` (#2348) | `true` | Nur solange die Annahme automatisch war. Jede Entscheidung einer Person (auch Zuteilen) nimmt das Feld weg |
| `auto_problem` (#2348) | str | Warum die Season nicht zuteilen (bei `accepted`) bzw. nicht annehmen (bei `submitted`) konnte. Bis eine Person entscheidet |
| `withdrawn_by`, `withdrawn_at` | str, ISO | Rückzug |
| `assignment` | `{division_id, tournament_id, staffel, label, registration_id, assigned_by, assigned_at, auto?}` | Zuteilung, fehlt bis dahin. Tritt das Co-Team aus der Staffel aus, bleibt sie stehen, die Antworten sagen `staffel_left` bzw. `assignment.left`, der Platz ist frei. `auto: true` (#2348): beim Einreichen automatisch zugeteilt, `assigned_by` `null` |
| `history` | `[{status, by, at, reason?, conflict_reason?, auto?}]` | Jeder Schritt. `conflict_reason`: Grund einer Notausnahme des Superadmins (#2245). `auto: true`: Die Season hat entschieden (#2348), `by` `null`; der Eingang zeigt „automatisch“ |
| `created_at`, `updated_at` | ISO | |

Indizes: `id` eindeutig, `active_key` eindeutig (sparse), (`season_id`, `status`), `squad_id`, `applied_by`.

**Zustände:** Dazu kommen zwei, die nur die Antwort kennt, weil es keinen Antrag gibt: `none` (nicht angemeldet) und `open` (Anmeldung offen). Hat ein Co-Team einen abgelehnten oder
zurückgezogenen Antrag und ist das Fenster offen, darf es neu einreichen.

| Von | Nach | Wer |
| --- | --- | --- |
| – | `submitted` | Captain oder Vertreter, Fenster offen, Prüfung leer, beide Zustimmungen |
| `submitted` | `in_review` | Leitung |
| `submitted`, `in_review`, `waitlist` | `accepted` | Leitung, nur mit freiem Platz. Prüfung wird wiederholt. Mit `tournament_id` gleich zugeteilt |
| `submitted`, `in_review` | `waitlist` | Leitung, nur wenn die Season eine Warteliste hat und sie nicht voll ist |
| `accepted` ohne Zuteilung | `waitlist` | Leitung, gibt den Platz frei. Nur mit Grund (mindestens fünf Zeichen, sonst 422; #2348), das Team liest ihn in der Nachricht |
| `submitted`, `in_review`, `waitlist`, `accepted` ohne Zuteilung | `rejected` | Leitung, Grund mindestens fünf Zeichen |
| `submitted`, `in_review`, `waitlist`, `accepted` ohne Zuteilung | `withdrawn` | Captain oder Vertreter |
| `accepted` ohne Zuteilung | `accepted` mit `assignment` | Leitung, die Prüfung wird wiederholt (`check_squad`), dazu die der Staffel (`build_registration`) |
| – (beim Einreichen) | `accepted`, mit nur einer Staffel samt `assignment.auto` | Season mit `application_auto_accept`: nach allen offenen Anträgen noch ein Platz frei und niemand auf der Warteliste (#2348) |
| – (beim Einreichen) | `waitlist` | Season mit `application_auto_accept`: alle Plätze belegt oder von offenen Anträgen gehalten, oder schon jemand auf der Warteliste, und sie hat Platz. Sonst bleibt `submitted` |
| `accepted` mit `assignment.auto` | `withdrawn` | Captain oder Vertreter, solange kein fester Spielplan steht, die Anmeldung nicht eingecheckt ist und die Staffel vor Check-in und Start steht (`draft` bis `registration_closed`, wie die Turnier-Abmeldung; sonst 409, Austritt über die Leitung). Die Anmeldung der Staffel fällt weg, die Warteliste bleibt unberührt; `can_withdraw` in den Antworten sagt es vorab (`_auto_withdrawable`) |
| `accepted` mit `assignment.auto` | `rejected`, `waitlist` | Leitung, Grund Pflicht. Die Anmeldung der Staffel fällt weg wie bei „Zuteilung zurücknehmen“; mit festem Spielplan 409 („Austritt eintragen“), gesperrte Staffel 423 |

Nichts rückt von selbst nach: Wird ein Platz frei, entscheidet die Leitung. Zugeteilt zieht niemand per Antrag zurück, das läuft über Austritt in der Teilnehmerliste - außer einer automatischen Zuteilung ohne festen Spielplan (#2348).

**Automatisch annehmen** (#2348, Entscheidung Nr. 126, `application_auto_accept`): Nach derselben Prüfung wie sonst (Fenster, Regelwerk, `entry_policy`, ein Co-Team je Season, Co-Team-Regeln) entscheidet
`_auto_decide` unter der Season-Sperre. **Wer zuerst kommt, wird zuerst bedient:** Offene Anträge (`submitted`, `in_review`) halten ihren Platz und zählen hier wie belegte
(`taken` + offene ohne den eigenen). Ist danach ein Platz frei und die Warteliste leer: `accepted`, belegt den Platz wie eine Annahme der Leitung. Sonst `waitlist`, wenn die Warteliste Platz hat:
Ein frei gewordener Platz geht nach den Regeln der Warteliste durch die Leitung, nicht an den nächsten Neuen. Gleichzeitig auf den letzten Platz: Die Season-Sperre lässt
einen nach dem anderen durch, genau einer wird angenommen. Fehlende Angaben (Nr. 118) halten nichts auf.
**Zuteilung:** Gibt es genau eine Staffel in den aktiven Liga N, vor ihrem Start (`PRE_START_STATUSES`) und ohne feste Spiele, sperrt das Einreichen sie vorher (Turnier-Sperre vor
Season-Sperre, Wartezeit wie die Season-Sperre) und teilt zu: `build_registration`, Vorschau, Kader der Season wie beim Zuteilen, `created_by` `null`, `registered_by` wer
eingereicht hat. Lehnt die Staffel ab (gesperrt, voll, Mindestkader der Staffel) oder hat die einzige Staffel schon begonnen bzw. steht ihr Spielplan, bleibt es bei `accepted`
ohne Zuteilung, und der Grund steht als `auto_problem` am Antrag, im Eingang („Nicht automatisch zugeteilt: …“) und im Hinweis an die Leitung. Steht schon ein
Geschwister-Co-Team (anderes Co-Team desselben Hauptteams) in der einzigen Staffel und erlaubt die Season das nicht (`sibling_squads_in_staffel`), nimmt die Season
**nicht** an: Der Antrag bleibt `submitted` mit `auto_problem` („Nicht automatisch angenommen: …“), die Leitung hört den Grund. Mehrere Staffeln: Die Leitung teilt zu,
das Team sieht „Angemeldet – Zuteilung folgt“. Was gar nicht geht, bleibt `submitted`. Jede Entscheidung einer Person nimmt `auto_problem` wieder weg.
**Unerwartete Fehler** nach dem Schreiben des Antrags (`_auto_decide_safely`): Der Antrag bleibt `submitted` und stimmig (`_place` nimmt eine neue Anmeldung wieder weg),
Protokoll `submit` und Nachricht gehen wie ohne Einstellung, der Fehler steht im Log statt einer 500, die Leitung liest „Es gab einen technischen Fehler, bitte selbst prüfen.“
Ein Fehler nach der Zuteilung (Vorschau, Kader) lässt Annahme und Zuteilung stehen.
**Befangenheit:** Keine Entscheidung einer Person, darum auch beim eigenen Team der Leitung. Ablehnen und Zurückstufen danach prüfen Nr. 73 wie immer. Gehört eine Person der
Liga-Leitung (`staff_user_ids` mit allen Zuständigkeiten) nach `belongs_to_side` zum Team, meldet der Eingang `lead_team_auto`, die anderen Zuständigen lesen „Team der Leitung – automatisch angenommen“.
**Später einschalten:** Offene `submitted`/`in_review`-Anträge bleiben, wie sie sind. `GET /api/admin/leagues/seasons/{id}` liefert `applications_waiting` (nur die Zahl), die
Verwaltung zeigt beim eingeschalteten Schalter „X Anmeldungen warten auf Prüfung und halten ihren Platz frei. Entscheide sie im Eingang.“

**Prüfung** (`league_applications.check_squad`, derselbe Text für Captain und Leitung): Fenster offen, Season weder beendet noch archiviert, gültige Fassung des Regelwerks, Platz oder Warteliste frei,
kein offener Antrag und keine Anmeldung dieses Co-Teams in der Season, `squad_problems`, `registration_problems`, `entry_policy`. Das sind die `problems`.
**Fehlende Angaben halten nichts auf (#2313, ersetzt Nr. 74):** Wer nicht spielberechtigt ist (Geburtsdatum, Alter, Spiel-ID, Plattform, Wartezeit), steht in
`warnings` („Name: Grund“); sind weniger spielberechtigt als zum Einchecken nötig, sagt es `shortfall` („Nur 2 von 5 Spielern sind spielberechtigt, für ein Spiel
braucht ein Team mindestens 3. …“). Beides zeigt die Strecke als Hinweis, der Eingang der Leitung als offene Punkte; Einreichen, Annehmen und Zuteilen gehen trotzdem.
Maßstab für `shortfall` ist die Mindestzahl Anwesender aus den Check-in-Regeln der Season (`checkin_rules.min_present`, bei 4 gegen 4 also 3), nicht der
Mindestkader (#2322): Mit 3 Spielberechtigten kann ein Team antreten, auch wenn sein Kader mindestens 4 Personen haben muss. Ohne Check-in-Regeln gilt der
kleinste Mindestkader aller aktiven Liga N. Der Mindestkader selbst (Personen im Kader) bleibt eine Sperre der Anmeldung. Nach dem Einreichen gehen die
Erinnerungen aus B.3; vor dem ersten Spiel zählt dort die Mindestzahl der Staffel.

**Zustimmung:** Beim Einreichen schickt das Web `rule_version_id` (die Fassung, die es zeigt), `accept_rules` und `accept_privacy`. Passt die Fassung nicht mehr: 409. `rules_text` gilt hier nicht als Regelwerk, weil dazu keine Version existiert: Ohne gültige Fassung geht keine Anmeldung, die Prüfung nennt es.
Beim Zuteilen aus einem Antrag schreibt `build_registration` `accepted_rules` und `accepted_privacy` auf `true`, `registered_via: "league_application"`, `source: "league_application"`, `application_id`. Das Zuteilen ohne Antrag schreibt weiter `false`.

**Sonderweg:** Teilt die Leitung ein Co-Team mit offenem Antrag direkt zu, gilt der Antrag als angenommen und zeigt die Zuteilung (Protokoll `league.application.accept` mit `via: "squad_assign"`). Nimmt sie die Zuteilung zurück, bleibt der Antrag angenommen, ohne Zuteilung, und belegt einen Platz, bis sie neu zuteilt oder ablehnt.

**Liga-Regeln im Sonderweg** (#2539, Nr. 226): „Co-Team zuteilen“ (`POST /api/tournaments/{id}/squad-registrations`) prüft dieselben
Regeln wie Eingang und Los (`league_applications.division_rule`): ein übernommenes Co-Team (F.2) in eine Staffel einer anderen Liga N
und - wenn die Season `new_squads_lowest_division` setzt - ein neues Co-Team (mit offenem Antrag oder ganz ohne) über der untersten
aktiven Liga N nur mit `deviation_reason` (mindestens fünf Zeichen), sonst 422 mit demselben Satz wie im Eingang. Geprüft unter der
Season-Sperre vor dem Schreiben. Der Grund steht im Protokoll `league.squad.assign` und - nimmt der Sonderweg einen Antrag an - an
dessen Zuteilung (`assignment.deviation_reason`). `GET /api/tournaments/{id}/squad-candidates` sagt je Co-Team vorab
`reason_needed` (der Satz), der Dialog fragt dann den Grund ab. Ohne die Einstellung (ältere Seasons) bleibt alles wie vorher. In
der Solo-Staffel gilt dasselbe für „Spieler zuteilen“ (`user_id`, Schlüssel `user:<id>`): neue Spieler über der untersten Liga N
nur mit Grund („Neue Spieler starten in der untersten Liga …“), Protokoll `league.player.assign`, `reason_needed` je Person.
Weil das Zuteilen hier über den Antrag entscheidet, gilt die Befangenheit (siehe unten): Die befangene Person bekommt 403, bevor eine Anmeldung entsteht. `POST /api/tournaments/{tid}/squad-registrations` nimmt dafür `conflict_reason` an; der Dialog „Co-Team zuteilen“ fragt nicht danach, die Absage verweist den Superadmin in den Eingang. Ohne offenen Antrag bleibt das Zuteilen ohne Befangenheit.

**Sperren:** Einreichen, Rückzug und Entscheidungen halten `league_season_resource`. Beim Zuteilen zuerst die Turnier-Sperre, dann diese. Besetzt: 409. Der Status wechselt nur mit Bedingung auf den alten Stand.
Das Einreichen mit automatischer Zuteilung und Ablehnen bzw. Warteliste einer automatischen Zuteilung (#2348) halten ebenso zuerst die Sperre ihrer Staffel.

**Abgebrochenes Zuteilen:** Anmeldung und Antrag sind zwei Schreibvorgänge ohne Transaktion. Scheitert der Antrag, fällt die neue Anmeldung wieder weg. Bleibt sie stehen (Prozess stirbt dazwischen), findet `_left_over` sie über `application_id`: Annehmen und Zuteilen schließen mit ihrer Staffel ab, auch wenn eine andere gewählt ist, und zwar unter deren Sperre und mit derselben Prüfung (`check_squad`). Ist die Staffel gesperrt: 423, bis die Leitung sie entsperrt (`POST /api/tournaments/{id}/unlock`). Fällt die Prüfung durch, bleibt der Antrag stehen, die Leitung nimmt die Anmeldung aus der Teilnehmerliste. Ablehnen, Warteliste und Rückzug antworten 409, bis eines von beiden geschehen ist.

**Routen**

| Route | Wer | Zweck |
| --- | --- | --- |
| `GET /api/leagues/{liga}/{season}` | wie Season-Sichtbarkeit | zusätzlich `application`: `{state, opens_at, closes_at, slots, slots_free, waitlist, waitlist_full, waitlist_note, entry_policy, auto_accept}` oder `null`. Keine Personen. Mit `application_auto_accept` ist `slots_free`, was eine neue Anmeldung wirklich bekommt: Plätze minus belegte minus offene Anträge, `0`, sobald jemand wartet (`_free_for_newcomers`, #2348). Der Eingang (`stats`) zählt weiter nur belegte |
| `GET /api/leagues/{liga}/{season}/application` | angemeldet, Season sichtbar | `application`, `rules`, `privacy`, `season_problems`, `squads[]`: die eigenen Co-Teams des Spiels mit `can_apply`, `state`, `application`, nur für Captain und Vertreter dazu `problems`, `warnings`, `shortfall`. `hint`, wenn das Co-Team keinen Captain hat |
| `POST /api/leagues/{liga}/{season}/applications` | Captain, Vertreter | Einreichen `{squad_id, rule_version_id, accept_rules, accept_privacy}`. Fremdes oder unbekanntes Co-Team: 403. Antwort mit `status`: `submitted`, mit `application_auto_accept` auch `accepted` (dann `staffel`, wenn zugeteilt) oder `waitlist` |
| `POST /api/leagues/{liga}/{season}/applications/{id}/withdraw` | Captain, Vertreter dieses Co-Teams | Zurückziehen |
| `GET /api/me/league-applications` | angemeldet | Letzter Antrag je eigenem Co-Team, je Season, für die Team-Seite |
| `GET /api/admin/leagues/seasons/{id}/applications` | `applications` | Eingang: `new_lowest` und `divisions[].lowest` (#1623), `items[]` (je Antrag `target_division_id` - die Liga N, deren Staffeln zuerst angeboten werden, `null` ohne Vorgabe -, `own_team`, `auto_accepted`, `lead_team_auto`, `auto_problem`, `history[].conflict_reason`, `history[].auto`, offene Punkte `warnings` und `shortfall`), `superadmin`, `stats`, `divisions[]` |
| `POST …/seasons/{id}/applications/{aid}/review` (`{conflict_reason?}`) | `applications`, nicht befangen | In Prüfung |
| `POST …/accept` (`{tournament_id?, conflict_reason?, deviation_reason?}`), `/reject` (`{reason, conflict_reason?}`), `/waitlist` (`{reason?, conflict_reason?}`), `/assign` (`{tournament_id, conflict_reason?, deviation_reason?}`) | `applications`, nicht befangen | Entscheiden und zuteilen. Antrag oder Staffel aus einer anderen Season: 404. `/waitlist` einer angenommenen Anmeldung verlangt `reason` (422), auch wenn sie von Hand angenommen war |

**Befangenheit** (#2245, Entscheidung Nr. 73, Regel in Abschnitt B.1): Über die Anmeldung des eigenen Teams entscheidet eine zweite Person. Befangen sind Kader des Co-Teams,
Captain, Vertreter, Leitung und Co-Leitung des Hauptteams und wer den Antrag eingereicht hat, auch mit Zuständigkeit `applications` oder Bereich `leagues`. Prüfen, Annehmen, Ablehnen,
Warteliste und Zuteilen antworten ihnen 403 („Über dein eigenes Team entscheidet eine andere Person.“), geprüft vor allem anderen und unter der Season-Sperre direkt vor dem Schreiben noch einmal (auch im Sonderweg), der Antrag bleibt unverändert. Kaderänderungen laufen nicht unter dieser Sperre. Anträge anderer Teams
derselben Season entscheidet die Person weiter. Der Superadmin geht als Notausnahme durch, mit `conflict_reason` (mindestens fünf Zeichen, sonst 403). Der Grund steht im Verlauf
(`history[].conflict_reason`), im Protokoll der Entscheidung (`league.application.*`, `data.conflict_override`) und unter `league.conflict.override` (`action: "application_<schritt>"`).
Der Eingang meldet `own_team` nach derselben Regel (`belongs_to_side`) und `superadmin`: Beim eigenen Team stehen statt der Knöpfe der Satz, beim Superadmin dazu das Feld
„Grund für die Notausnahme“.

**Benachrichtigungen:** Art `tournament_registration`, `meta.reason` `league_application_submitted`, `_accepted`, `_rejected`, `_waitlist`, `_assigned`, `_withdrawn`, Schlüssel `league-application:<id>:<status>:<schritt>:<user>`. An Captain und Vertreter (ohne beide die Hauptteam-Leitung), bei `submitted` und `withdrawn` auch an die Leitung (`applications`). Mail über `send_league_mail`.
Automatisch angenommen oder auf die Warteliste (#2348): Das Team bekommt dieselbe Nachricht wie bei einer Entscheidung der Leitung (ohne „eingereicht“), die Leitung den
Hinweis „… ist automatisch angenommen …“ bzw. „… steht automatisch auf der Warteliste …“. Die Nachricht zur Warteliste nennt einen Grund, wenn es einen gibt.

**Datenschutz:** Gäste sehen Fenster und freie Plätze, keine Anträge. Andere Teams sehen nichts von einem Antrag. Den Grund einer Ablehnung sehen Captain, Vertreter, Leitung und Co-Leitung des Hauptteams und die Liga-Leitung, zurückziehen dürfen nur Captain und Vertreter (`can_withdraw`). Auskunft: `league_applications`, in denen die Person steht, mit den eigenen Zustimmungen und eigenen Schritten (`my_steps`), ohne Kennungen anderer. Wer nur als Liga-Leitung handelte, bekommt wie im Adminprotokoll nur den Vorgang (Kennung des Antrags, Season, Schritt, Zeitpunkt), ohne Team und Grund. Kontolöschung: Der Antrag gehört dem Co-Team und bleibt, die Kennung der Person fällt überall heraus (`applied_by`, Zustimmungen, `withdrawn_by`, `decided_by`, `history[].by`). Den Grund einer Notausnahme (`history[].conflict_reason`) enthält die Auskunft der Liga-Leitung nicht (Vorgang ohne Inhalt wie im Adminprotokoll), bei der Kontolöschung bleibt er im Verlauf, ohne Person. Kein Geburtsdatum in Antworten.

**Löschen:** Eine Season mit Anträgen lässt sich nicht löschen (`delete-plan`, Hinweis auf Archivieren). Ein Co-Team mit offenem Antrag lässt sich erst nach dem Rückzug löschen, ein Hauptteam mit solchem Co-Team nicht auflösen.

**Audit-Aktionen neu:** `league.application.submit`, `.withdraw`, `.review`, `.accept`, `.reject`, `.waitlist`, `.assign`. Mit #2348 dazu `.auto_accept` und `.auto_waitlist` sowie `league.season.auto_accept` (Umschalten, `before`/`after`)
(`actor_id` `null`, `data.tournament_id` bei automatischer Zuteilung, `data.problem`, wenn die Staffel nicht ging); `.reject`, `.waitlist` und `.withdraw` einer automatischen Zuteilung tragen `data.registration_removed` und `data.tournament_id`.

#### Gastteams (#1665, Entscheidungen Nr. 284–286)

Ein **Gastteam** ist ein Hauptteam, das als Gast für einen anderen Verein oder eine Schule in der Liga spielt: eigene Konten, keine
Mitgliedschaft. **Kein zweites System:** Gäste melden sich über die normale Selbstanmeldung an, die Leitung lässt sie über den Eingang zu
(Nr. 286, eine eigene Einladung gibt es nicht – sie kommt nur bei Bedarf). Rechte und Datenbehandlung sind dieselben wie bei jedem Konto
ohne Mitgliedschaft, eine Gast-Rolle gibt es nicht. Logik in `services/league_guests.py`, Routen in `routes/league_guest_routes.py`.

**Das Kennzeichen steht am Hauptteam und kommt nie aus der Mitgliedschaft.** Sonst wäre an der Plakette ablesbar, wer Mitglied ist. Die
Liga-Leitung setzt und bestätigt es, die Teamleitung liefert Verein bzw. Schule. **Ohne Feld wie heute:** Ein Team ohne `guest_team`
bekommt in keiner Antwort ein Feld dazu (Gegenprobe `test_without_any_guest_team_no_answer_gets_a_new_field`).

**Wer, seit der Prüfung vom 27.11. (Entscheidungen B und C):** Setzen und entfernen darf nur die Liga-Leitung („Teams freigeben“) einer
Liga, in der das Team **gerade** angemeldet oder zugeteilt ist: ein offener oder angenommener Antrag (`submitted`, `in_review`, `waitlist`,
`accepted`) bzw. eine Anmeldung (`pending`, `approved`, `checked_in`) in einer Staffel, die nicht beendet ist - jeweils in einer Season, die
nicht `completed` oder `archived` ist (`league_guests.league_ids_of_team`). Ein abgelehnter oder zurückgezogener Antrag gibt kein Recht. Dazu
der Bereich Ligen. Verein bzw. Schule gibt es nur für **Liga-Teams** (`league_guests.is_league_team`: ein Liga-Antrag gleich welchen Stands,
eine Anmeldung in einer Liga-Staffel oder schon eine Angabe bzw. ein Kennzeichen) - sonst 409, und das Team-Blatt zeigt den Abschnitt nicht.

**`teams.guest_team`** (optional, nur ein Unterdokument am Team, keine eigene Sammlung):

| Feld | Typ | Wer | Bedeutung |
| --- | --- | --- | --- |
| `kind` | `club` \| `school` \| `null` | Teamleitung | Verein oder Schule. `null` nimmt die Angabe weg |
| `name` | str 2–80, Leerraum zusammengezogen | Teamleitung | Name des Vereins bzw. der Schule, geprüft mit dem Wortfilter (Art `guest_org`) |
| `school_name_public` | bool | Teamleitung | Nur bei `school`: Der Name darf öffentlich stehen. Ohne Haken steht nur „Gast“ (Schulteams sind oft minderjährig) |
| `confirmed_at` | ISO | Liga-Leitung | Das Kennzeichen „Gast“. Fehlt es, ist das Team kein Gastteam – auch mit Angabe |
| `confirmed_kind`, `confirmed_name` | str | Liga-Leitung | Was die Leitung beim Bestätigen gesehen hat. Ändert die Teamleitung Art oder Name danach, zeigt die Plakette bis zur neuen Bestätigung nur „Gast“, die Angabe gilt als offen (`pending`) |
| `updated_at` | ISO | – | Letzte Änderung der Angabe |

Am Feld steht **keine Person**: Wer bestätigt oder geändert hat, steht nur im Protokoll. Teamleitung und Liga-Leitung schreiben nur ihre
Teilfelder (`guest_team.kind`, `.name`, `.school_name_public` bzw. `.confirmed_*`) - speichern beide gleichzeitig, überschreibt keine die
andere. Sind Kennzeichen und Angabe beide weg, fällt das Feld
ganz weg. Die Freigabe des Schulnamens wirkt sofort, in beide Richtungen.

**Routen:**

| Route | Wer | Zweck |
| --- | --- | --- |
| `PUT /api/teams/{team_id}/guest-team` `{kind, name, school_name_public}` | Leitung und Co-Leitung des Hauptteams (sonst 403), nur für Liga-Teams (sonst 409) | Angabe der Teamleitung. 422 mit deutschem Satz bei Name ohne Art oder falscher Länge. Antwort `{guest_team, guest_badge}`. Das Web schickt sie mit dem einen „Speichern“ des Team-Blatts |
| `PUT /api/admin/leagues/teams/{team_id}/guest-team` `{confirmed, season_id?, conflict_reason?}` | Bereich Ligen oder „Teams freigeben“ in einer Liga, in der das Team gerade angemeldet oder zugeteilt ist (siehe oben; Wächter vor dem Inhalt, 403 „Das Kennzeichen „Gast“ setzt die Liga-Leitung …“). Der Eingang zeigt die Knöpfe nur bei offenen und angenommenen Anmeldungen | Setzen und bestätigen (`true`, auch neu nach einer Änderung) oder zurücknehmen (`false`, die Angabe der Teamleitung bleibt). Befangenheit wie bei der Anmeldung (Nr. 73): Wer zum Team gehört, bekommt 403, der Superadmin geht mit `conflict_reason` durch. `season_id` (nur eine Season mit Antrag des Teams) stellt den Eintrag ins Protokoll des Leitstands |
| `PUT /api/admin/leagues/seasons/{season_id}/privacy-release` `{released}` | nur Superadmin mit Zwei-Faktor | Hinweis zum Datenschutz für Gäste freigeben (Nr. 1), siehe unten |

**Plakette `guest_badge`** – `{label: "Gast", org}` mit `org` = Name, wenn bestätigt, seit der Bestätigung unverändert und bei einer Schule
freigegeben, sonst `null`. Nur an Zeilen, deren Hauptteam ein bestätigtes Gastteam ist; `league_guests.mark` nimmt es an allen anderen
Zeilen weg. Gesetzt erst an der Antwort, nie im Endstand: Ein eingefrorener Endstand (F.1) trägt kein altes Kennzeichen weiter.

| Fläche | Antwort | Feld |
| --- | --- | --- |
| Tabelle (Ligaseite, Staffel, Turnier-Tabelle; in der App folgt) | `GET /api/tournaments/{tid}/standings`, `standings` in `GET /api/leagues/{liga}/{season}/staffeln/{ref}` | `standings[].guest_badge` |
| Tabelle der Verwaltung | `GET /api/admin/leagues/staffeln/{tid}/table` | `standings[].guest_badge` |
| Teams der Season, Spielplan, Spieltage | `GET /api/leagues/{liga}/{season}/staffeln/{ref}` | `teams[].guest_badge`, `weeks[].matches[].home/away.guest_badge` |
| Matchseite | `GET /api/matches/{id}/page` (nur Staffeln) | `participants[].guest_badge` |
| Teamseite | `GET /api/teams/{id}`, `GET /api/teams/my` | `guest_badge` für alle; `guest_team` (Angaben samt `pending`, `badge`) und `can_edit_guest_team` (wahr für Leitung und Co-Leitung eines Liga-Teams) nur in den Antworten des eigenen Teams. Die Link-Vorschau (`/api/seo/meta`) nennt ein Gastteam nicht als `memberOf` des Vereins |
| Profil: aktuelle Ligen | `GET /api/users/public/{name}` | `league_current[].guest_badge` |
| Eingang der Anmeldungen | `GET /api/admin/leagues/seasons/{id}/applications` | `items[].guest_team` (auch ein Schulname ohne Freigabe), `items[].guest_badge` |
| Leitstand | `GET /api/admin/leagues/seasons/{id}/desk` | Aufgaben „Anmeldungen“: `guest_badge`, `guest_pending` |
| TV | `GET /api/tournaments/{tid}/bracket/display?table=1` | `standings[].guest_badge` nur `{label: "Gast"}` (in `tv_display.STANDING_FIELDS`) |
| Discord | Spieltag-Meldung (`league_discord`) | „(Gast)“ hinter dem Namen in Ergebnis- und Tabellenzeilen, nie Verein oder Schule |

**Nachrichten:** Setzt oder nimmt die Liga-Leitung das Kennzeichen zurück, hören Leitung und Co-Leitung des Hauptteams es in der Glocke und per
Mail (Art `tournament_registration`, `meta.reason` `league_guest_team_confirmed` bzw. `_revoked`). Bei einer neuen Anmeldung liest die Leitung
„Gastteam (Schule …).“ bzw. „Die Teamleitung gibt an: Gastteam (…). Bestätige das Kennzeichen im Eingang.“

**Protokoll:** `team.guest_team.update` (Teamleitung, `data.fields`, `kind`, `school_name_public` – ohne den Namen), `league.guest_team.confirm`
und `.revoke` (Liga-Leitung, `data.season_id`, im Leitstand „Gastteam · bestätigt“ bzw. „· widerrufen“), bei einer Notausnahme dazu
`league.conflict.override` mit `action: "guest_team_confirm"`. Die Freigabe des Datenschutzhinweises: `league.season.privacy_release`.

**Datenschutzhinweis für Gäste (Nr. 1):** Konten ohne Mitgliedschaft sehen bei der Anmeldung den Platzhalter-Satz und stimmen ihm zu, bis der
Superadmin genau den Wortlaut der Season freigibt (`league_seasons.application_privacy_release` `{text, at, by}`). Ändert die Leitung den
Text, gilt die Freigabe nicht mehr. Mitglieder sehen den Text der Season wie bisher. Gespeichert wird immer, was die Person sah
(`privacy_consent.text`, `league_applications.privacy_text_for`). Den Wortlaut entwirft die Leitung, rechtlich prüfen lässt ihn Fabian.

**Datenschutz und Rechte:** Gäste sehen und tun, was jedes Konto ohne Mitgliedschaft darf: für das eigene Team Termin, Check-in, Veto und
Ergebnis, sonst nur Öffentliches. Prüfung: `tests/test_league_guest_rights_flow.py` liest die Routentabelle der Anwendung (Inventar,
`tests/route_inventory.py` baut aus der OpenAPI-Beschreibung gültige Inhalte und Pflichtangaben) und prüft aus Sicht von Captain und
Teamleitung eines Gastteams:
- alle 129 Routen der Liga-Verwaltung mit gültigem Inhalt: jede 403;
- alle 128 schreibenden Routen unter fremdem Spiel, fremder Staffel, fremdem Team und fremder Ligaseite, mit gültigem Inhalt und echten fremden
  Kennungen (Verfahren, MOSS-Anforderung, Terminvorschlag, Antrag): 109 antworten 401 bzw. 403, 19 stehen mit Grund in `NOT_A_RIGHT` -
  9 Verfahren (für Unbeteiligte unsichtbar, 404 ist dort die Absage), 4 Routen nur für Eigenes (eigene Anmeldung, eigene Nachweise,
  eigenes aufgelöstes Team: 404), 4 mit 400 (Austritt nur für Mitglieder und Kader, Rolle und Übergabe prüfen den Inhalt vor dem Recht,
  keine Einzelanmeldung in einer Staffel) und 2 mit 409 (Verschiebung in der Staffel abgeschaltet). 422 zählt als Fehler. Die Sammlungen der
  Liga und der Teams bleiben gleich;
- alle 574 GET-Routen der Anwendung (ohne den Ereignisstrom), dazu Suche, Teamliste und Link-Vorschau, für vier Betrachter (ohne Konto,
  fremder Gast, Vereinsmitglied, Gegner): nirgends der nicht freigegebene Schulname, nirgends ein fremder Grund. Auskunft: Das Team steht wie bisher unter `teams`, samt `guest_team`. Kontolöschung: Das Feld gehört dem Team
und bleibt, eine Person steht nicht daran. Gast-Daten nach der Season bleiben wie bei jedem Konto (Nr. 286: dieselbe Datenbehandlung).

#### Los auf mehrere Staffeln einer Liga N (#1623)

Hat eine Liga N mehrere Staffeln, verteilt ein Los die angenommenen Co-Teams ohne Staffel. Rechnung im Blatt-Modul
`services/league_staffel_plan.py` (ohne Datenbank, auch für die Platzprüfung in F.2 und später für Playoff-Staffeln, #2404), Daten,
Sperren und Protokoll in `services/league_draw.py`, Routen in `routes/league_draw_routes.py`. Oberfläche: Abschnitt „Staffeln auslosen“
im Reiter „Anmeldung und Kader“ (`SeasonDrawPanel.jsx`, `lib/leagueDraw.js`, Sprungmarke `#auslosung`). **Ohne Los bleibt alles, wie
es war:** Zuteilen im Eingang und auf der Staffel-Seite gehen unverändert.

**Wer gelost wird** (`league_applications.target_division_id`): angenommene Anträge ohne Zuteilung, deren Liga N diese ist - bei
Übernommenen (F.2) die neue Liga N (`carry_over.division_id`), sonst die unterste aktive Liga N. Wer schon in einer Staffel steht,
bleibt dort; das Los füllt darum herum auf. Ein neues Co-Team in einer höheren Liga N teilt die Leitung vorher von Hand zu, mit Grund
(`new_squads_lowest_division` oben).

**Rechnung** (`league_staffel_plan.draw`, Fassung `POLICY` 2):

- **Reihenfolge aus dem Seed:** je Co-Team der SHA-256 aus Seed und Co-Team-Kennung, aufsteigend sortiert. Kein Zufallsgenerator, kein
  Zustand - gleiche Eingabe und gleicher Seed ergeben überall dasselbe. Den Seed zieht der Server (`secrets.token_hex(8)`).
- **Größen:** Jedes Co-Team geht an die gerade kleinste Staffel, in die es darf (bei Gleichstand A vor B), begrenzt durch
  `max_participants`. Leere Staffeln unterscheiden sich so um höchstens 1; stehen schon Teams in einer Staffel, gleicht das Los so
  weit aus, wie es geht. Fest liegt dabei nur der „Wasserstand“ (`_bounds`): Jede Staffel endet höchstens dort und mindestens eins
  darunter. **Welche** Staffel einen der letzten Plätze bekommt, liegt nicht vor der Geschwister-Regel fest: Drei Staffeln mit je
  zwei Teams und zwei Nachzügler, deren Hauptteams beide in A stehen, ergeben B und C - nicht „keine Verteilung“.
- **Geschwister:** Zwei Co-Teams eines Hauptteams kommen nie in dieselbe Staffel - auch nicht zu einem, das dort schon steht oder stand
  (`identity_key`). Hauptteams mit den meisten Co-Teams werden zuerst gesetzt, eine Suche mit Rückschritt findet eine Verteilung, wenn
  es eine gibt. Erlaubt die Season Geschwister (`sibling_squads_in_staffel`), zählt jedes Co-Team für sich.
- **Was nicht geht, wird gesagt** (409, nichts wird gelockert): zu wenige freie Plätze („… Bitte eine weitere Staffel anlegen oder die
  Staffelgröße erhöhen.“), mehr Co-Teams eines Hauptteams als Staffeln (mit dem Namen des Hauptteams), keine Verteilung möglich.
- **Kein Los:** in einer Liga N mit nur einer Staffel (dort teilt der Eingang direkt zu), sobald eine Staffel der Liga N begonnen hat,
  ihr Spielplan fest steht oder sie gesperrt ist (dann Zuteilen von Hand bzw. Nachmeldung). Beendete Staffeln zählen nicht. Staffeln
  mit `league_context.kind` (Playoffs, Relegation, #2404) kommen nie ins Los.

**Vorschlag der Staffelzahl** (`league_staffel_plan.suggest`, in `GET …/draws` je Liga N unter `suggestion`): Die größte Staffel ist
das Kleinere aus „Teams je Staffel höchstens“ der Liga N und dem, was die aktiven Wochen hergeben (`league_rounds.max_teams_for`).
Aus allen Co-Teams der Liga N (wartend und schon zugeteilt) ergeben sich `needed` Staffeln und ihre Größen `sizes` (Unterschied
höchstens 1). `fits: false` mit dem Satz „… Es gibt 1 Staffel – es fehlt 1.“, wenn die vorhandenen nicht reichen - auch bei nur einer
Staffel.

**Vorgeschlagene Staffeln anlegen** (#2539, Nr. 226): Fehlen laut Vorschlag Staffeln (`needed > have`, mindestens zwei Co-Teams),
zeigt der Abschnitt „Staffeln auslosen“ den Knopf „Vorgeschlagene Staffeln anlegen“ - nur mit der Zuständigkeit `season`, wie
„Staffel anlegen“. `GET /api/admin/leagues/divisions/{id}/staffeln/suggested` ist die Vorschau (`missing`, die Buchstaben `letters`,
`teams`, `have`, `needed`, `sizes`, `text`; `league_draw.staffel_gap`, liest nur). `POST` derselben Adresse mit
`{missing, confirm: true}` legt unter der Season-Sperre genau so viele Staffeln an, wie die Vorschau zeigte - ohne `confirm` 422,
fehlt nichts oder hat sich die Zahl seitdem geändert 409 (`league_draw.gap_problem`). Jede Staffel entsteht wie mit „Staffel
anlegen“ (Vorgaben von Season und Liga N, Sperren aus #2404/#2567, Protokoll `league.staffel.create`), dazu ein Eintrag
`league.staffel.create_suggested` mit Zahl und Buchstaben. Übersicht (`GET …/draws` je Liga N) und Vorschau tragen
`staffeln_locked_reason`, wenn die Liga N keine weitere Staffel nimmt (#2404, #2567): Der Knopf ist dann aus, der Grund steht darunter. Antwort `{created: [{tournament_id, staffel, …}]}`. Die Platzprüfung von
„Übernahme neu berechnen“ verweist darauf.

**Wer wartet** (#2539): `GET …/seasons/{id}` trägt je Liga N `waiting` - angenommene Anträge ohne Zuteilung, eingeordnet wie beim
Los (`target_division_id`), mit `application_id`, `display_name`, `carry_over`. Wie im Los (`waiting` dort) zählt ein offenes
Startrecht (`league_start_right_rules.assign_problem`) nicht als wartend: es steht getrennt unter `waiting_start_right` - beide
Zahlen sind gleich. Der Reiter „Ligen und Staffeln“ zeigt die Wartenden unter der Liga N, offene Zusagen als „Zusage offen: …“.

**Entwurf** (`league_divisions.draw`, optional): `{id, policy, seed, number, status: "draft"|"applied", input_hash, siblings_allowed,
entries: [{application_id, squad_id, team_id, display_name}], staffeln: [{id, staffel, title, capacity, seats, team_ids,
seated_names}], result: {squad_id: tournament_id}, swaps: [{a, b, reason, by, at}], log: [{action, by, at, number?, reason?, stale?,
conflict_reason?}], created_by, created_at, applied_by?, applied_at?}`. `result` ist das Ergebnis aus dem Seed, die geltende
Verteilung ist `result` mit den Tauschen darüber. `input_hash` deckt Co-Teams, Staffeln, ihre Plätze, wer dort steht und die
Geschwister-Regel: Ändert sich etwas davon, ist der Entwurf **veraltet** (`stale`) und lässt sich nicht übernehmen. Das Feld geht
nicht in die Folge-Season und steht nicht in `GET …/seasons/{id}`.

| Route (alle `applications`) | Zweck |
| --- | --- |
| `GET /api/admin/leagues/seasons/{id}/draws` | Je aktiver Liga N: `waiting[]`, `staffeln[]`, `suggestion`, `problem`, `can_draw`, `own_team`, `draw` (Vorschau mit `staffeln[].teams[]`, `seed`, `number`, `stale`, `fingerprint`, `swaps[]`, `log[]`); dazu `superadmin`, `siblings_allowed` |
| `POST …/draws/{division_id}` | **Auslosen.** Legt den Entwurf an. Gibt es einen zur selben Eingabe, kommt der zurück (`replay: true`) - neu laden und ein zweiter Klick würfeln nicht neu. Ein veralteter Entwurf wird ersetzt (`number` + 1) |
| `POST …/draws/{division_id}/redraw` `{reason}` | **Neu auslosen** mit neuem Seed, `number` + 1. Grund Pflicht (mindestens fünf Zeichen, sonst 422), außer der Entwurf ist veraltet |
| `POST …/draws/{division_id}/swap` `{squad_id, other_squad_id, reason}` | **Tausch** zweier geloster Co-Teams aus verschiedenen Staffeln. Grund Pflicht; die Geschwister-Regel wird neu geprüft (422), die Größen bleiben |
| `POST …/draws/{division_id}/discard` `{reason}` | **Verwerfen.** Grund Pflicht, außer der Entwurf ist veraltet - sonst wäre Verwerfen und neu Auslosen ein Wiederholen ohne Grund |
| `POST …/draws/{division_id}/apply` `{fingerprint, confirm: true}` | **Übernehmen.** Ohne `confirm` 422, anderer `fingerprint` 409 („… Vorschau neu laden“), veraltet 409 („… neu auslosen“), schon übernommen 409 |

**Übernehmen** (`league_draw.apply`): zuerst die Turnier-Sperren aller Staffeln des Loses (nach Kennung sortiert), dann die
Season-Sperre - dieselbe Reihenfolge wie das Zuteilen. Erst werden alle Co-Teams geprüft wie beim Zuteilen im Eingang (`check_squad`,
`build_registration`); geht eines nicht, antwortet es 409 mit Namen und Grund, und nichts ist geschrieben. Dann entsteht je Co-Team
über `league_applications._place` die Anmeldung und die Zuteilung, mit `assignment.draw_id` (Übernommene tragen weiter `carried`).
Danach wie nach jedem Zuteilen: Vorschau der Staffel, Spiel-IDs der Season, Protokoll `league.application.assign` (`data.draw_id`),
Nachricht an Captain und Vertreter. **Abbruch dazwischen:** Der Entwurf bleibt gültig - was er schon zuteilte, zählt beim Prüfen der
Eingabe wieder als wartend -, der nächste Versuch setzt nur die übrigen, niemand bekommt eine zweite Nachricht. Wer schon steht, tauscht
nicht mehr (409), und ein neues Los rechnet vom wirklichen Stand: Die schon Zugeteilten bleiben, verteilt werden die übrigen. Nach dem Übernehmen
bleibt das Los zum Nachlesen stehen; ändern geht dann nur über die Teilnehmerliste der Staffel. Ein späteres Los derselben Liga N
(etwa für Nachzügler vor dem Start) zählt weiter (`number`) und hängt sich an den Verlauf an: `draw.log` des übernommenen Loses bleibt
stehen (die letzten 50 Schritte).

**Befangenheit** (Nr. 73): Gehört die Person zu einem Team im Los (`belongs_to_side`), antworten Auslosen, neu Auslosen, Tausch,
Verwerfen und Übernehmen 403 („Im Los steht dein eigenes Team. …“). Der Superadmin geht als Notausnahme mit `conflict_reason` durch
(`league.conflict.override`, `action: "draw_<schritt>"`). `GET …/draws` meldet `own_team` je Liga N.

**Protokoll:** `league.draw.create`, `.redraw`, `.swap`, `.discard`, `.apply` mit `target_id` Season und `data.division_id`,
`draw_id`, `seed`, `number`; `redraw` und `discard` mit `reason` bzw. `stale`, `swap` mit `squad_ids` und `reason`, `apply` mit der
ganzen Verteilung (`placements`), `policy` und `input_hash`. Der Verlauf des Loses (`draw.log`) zeigt dasselbe in der Vorschau.

**Öffentlich** ändert sich nichts: Die Ligaseite zeigt ein Co-Team wie bisher in seiner Staffel, sobald es zugeteilt ist. Seed und
Protokoll sieht nur die Leitung.

**Nicht hier:** Staffeln automatisch anlegen, Solo-Ligen (#1629), Zusammenlegen (#1628), Setzlisten für Playoffs (#2404).

#### Nachmeldung nach dem Season-Start (#2422, Entscheidungen Nr. 180, 183–188)

Das Anmeldefenster darf über den Beginn der Season hinausgehen (Nr. 180). Ein Team, das danach in eine Staffel mit festem Spielplan kommt,
spielt **nur die restlichen Runden** (Nr. 183): Paarungen gegen alle Teams der Staffel, aber nur in Spielwochen, die noch nicht begonnen
haben. Für vergangene Wochen gibt es keine Nachholspiele, die Tabelle hat dann ungleiche Spielzahlen. Logik in `services/league_late.py`
(Frist, Blatt-Modul) und `services/league_late_entry.py` (Spiele), Routen in `routes/league_late_routes.py`.

**Frist (Nr. 184)** an `league_seasons`, Zuständigkeit `season`:

| Feld | Typ | Vorgabe neu | Fehlt | Bedeutung |
| --- | --- | --- | --- | --- |
| `late_registration_days` | int 0–365 | leer | 14 Tage | Wie lange nach dem Start eine Anmeldung höchstens geht. `0`: nur bis zum Start. Leer heißt Vorgabe, auch bei älteren Seasons. Nur an der Season: Liga N haben kein eigenes Anmeldefenster. Geht mit in die Folge-Season (F.2) |
| `application_late_extension` | `{until, reason, at}` oder fehlt | – | keine Verlängerung | Verlängerung der Leitung mit Grund, nur über die Route unten. Wer verlängert hat, steht nur im Protokoll. Geht nicht in die Folge-Season |

**Wirksames Ende** (`league_late.effective_closes`): `min(application_closes_at, start_date + late_registration_days)`; mit Verlängerung gilt
`min(application_closes_at, max(start_date + late_registration_days, until))` - eine Verlängerung verlängert nur, sie verkürzt nie (wird die
Frist später länger als eine alte Verlängerung, gilt die Frist). Endet das Fenster vor dem Start, bleibt es beim Fenster. Dieses Ende gilt überall, wo bisher das Ende des
Fensters stand: Zustand des Fensters (`window_state`), Prüfung beim Einreichen („Die Anmeldung ist vorbei: Sie lief bis …“), `application.closes_at`
der Ligaseite, Startseite (#2324), der Hinweis „Anmeldung läuft nach Season-Start weiter (bis …)“ in Vorab-Prüfung, Verwaltung und Ligaseite und die
Regelwerk-Variable `{{application.closes}}`. Neu: `{{application.late_days}}` (Nachmeldefrist in Tagen). Das gespeicherte Fenster bleibt, wie es ist.
Die Vorab-Prüfung meldet `application_late_cap` (Hinweis), wenn das Fenster über die Frist hinausreicht. `GET /api/admin/leagues/seasons/{id}` liefert
`late_registration`: `{days, stored_days, default_days, deadline, extension, effective_closes_at, capped}`.

**Verlängern:** `POST /api/admin/leagues/seasons/{id}/application-extension` `{until, reason}`, Zuständigkeit `season`, unter der Season-Sperre. Grund
mindestens fünf Zeichen. `until` muss nach dem regulären Ende der Frist, in der Zukunft und spätestens am Ende des Fensters liegen (sonst 422 mit Satz;
für mehr zuerst das Fenster verlängern). `until: null` nimmt die Verlängerung zurück, auch mit Grund. Protokoll `league.season.late_extension`
`{season_id, before, after, reason}`. Antwort `{season, late_registration}`.

**Markierung beim Zuteilen:** `squad_registration.build_registration` (Eingang, Sonderweg „Co-Team zuteilen“ der Staffel-Seite) prüft, ob die Staffel feste
Liga-Spiele hat (nicht `is_preview`). Dann trägt die neue Anmeldung `late_entry`:

| Feld | Bedeutung |
| --- | --- |
| `state` | `open`: Die Leitung hat noch nicht entschieden. `done`: Vorschau bestätigt |
| `from_matchday`, `from_week` | Erster offener Spieltag und seine Kalenderwoche (Sperrwochen übersprungen). `null`, wenn keine Woche mehr offen ist |
| `marked_at` | Zeitpunkt der Zuteilung |
| `done_at`, `done_by`, `created`, `match_ids`, `missing[]` | Nach der Bestätigung: wer, wie viele Spiele, welche, gegen wen keines (`{opponent_id, games}`) |

Ohne festen Spielplan (vor dem Start) gibt es keine Markierung: Das Team kommt beim Start in den Plan wie alle anderen. **Das Zuteilen legt keine
Spiele an** (keine stillen Änderungen).

**Vorschau** (`league_late_entry.plan`, reine Rechnung): Offen ist ein Spieltag, dessen Woche noch nicht begonnen hat (Fensterbeginn nach jetzt;
**Nr. 186:** die laufende Woche zählt als vorbei, dort stehen Termine und Fristen schon). Spieltage gibt es bis zur letzten aktiven Woche der Season
(`matchday_weeks_total` ohne Sperrwochen), mindestens bis zum letzten Spieltag. Gegner sind alle aktiven Anmeldungen der Staffel (`approved`,
`checked_in`, ohne `removal`). Eine Paarung braucht eine offene Woche, in der beide frei sind. Belegt ist eine Woche durch den Spieltag eines Spiels und, ist es
verschoben, auch durch die Woche seines Termins (`scheduled_at`); die Vorschau nennt solche Fälle unter `notes`. Ein abgesagtes Spiel
(`cancelled`) belegt keine Woche - **außer (Nr. 188)** es wurde durch eine Disqualifikation abgesagt, die noch nicht endgültig ist
(`held_registrations`: vorläufig, Einspruch offen oder Einspruchsfrist läuft). Dann bleibt die Woche belegt, und `notes` sagt es.
Gerechnet wird eine größtmögliche Zuordnung Paarung → Woche (augmentierende Wege), frühe Wochen zuerst, je Woche höchstens ein Spiel des neuen
Teams. Mit Hin- und Rückrunde braucht jeder Gegner zwei Spiele in verschiedenen Wochen, das spätere mit getauschten Seiten. Heimrecht nach dem
Ausgleich des Gegners (mehr Heim- als Auswärtsspiele: auswärts), bei Gleichstand nach dem des neuen Teams. Je Paarung `kind`:

| `kind` | Woche |
| --- | --- |
| `bye` | Der Gegner hat spielfrei (Freilos, ungerade Teamzahl) |
| `reserve` | Reservewoche nach dem letzten Spieltag (Round-Robin-Lücke) |
| `free` | Das Spiel des Gegners in dieser Woche ist abgesagt |

Was nicht passt, entfällt: `missing[]` mit `{opponent_id, opponent_name, games, text}`, `text` „Gegen X kein Spiel mehr möglich.“ bzw. „Gegen X kein
zweites Spiel mehr möglich.“. Bei gerader Teamzahl ohne Reservewoche spielt jedes Team jede Woche, dann passt kein Spiel. Die Vorschau zeigt je Paarung
Woche, Spieltag, Heim- und Gastseite und den Standardtermin (`default_at`, nach `default_time_for` mit Sperrzeiten). `fingerprint` deckt Ergebnis und
Ausgangslage (wer in welcher Woche frei ist). Steht schon ein Spiel der Paarung (Hin- und Rückrunde), bekommt das neue dessen getauschte
Seiten. Für die Verwaltung dazu `own_team` und `superadmin` (Befangenheit, Nr. 187).

**Bestätigen** (`league_late_entry.apply`): **Befangenheit (Nr. 187)** wie beim Annehmen und Zuteilen (`require_no_side_conflict`): Wer zum
Team gehört, bekommt 403, der Superadmin geht als Notausnahme mit `conflict_reason` durch (Protokoll `league.conflict.override`,
`action: "late_entry"`), geprüft vor allem anderen und unter der Sperre noch einmal. Dann zuerst die Turnier-Sperre der Staffel, dann die
Season-Sperre (wie beim Zuteilen). Dort wird die Vorschau
neu gerechnet; weicht der Fingerabdruck ab: 409 „Der Spielplan hat sich seit der Vorschau geändert …“, nichts wird angelegt. Nur `state: open` und
eine aktive Anmeldung (sonst 409), Staffel nicht gesperrt (423), nicht abgeschlossen oder beendet (409). Die Markierung wechselt mit Bedingung
auf `open` nach `done` erst, nachdem die Spiele (`matches_v2`) stehen - in derselben Form wie beim Start: Phase, Abschnitt und `settings` vom ersten
Liga-Spiel, `round` und `round_name` „Spieltag N“, neuer `match_key`, `order` danach, `status: "ready"`, dazu `generation_mode: "late_entry"` und
`late_entry: true`. Scheitert das Einfügen oder die Markierung, fallen die eingefügten Spiele wieder weg; halbe Zustände gibt es nicht.
Der Standardtermin wird nur für die neuen Spiele geschrieben (`schedule_writes` mit Quelle `default`, in Staffeln mit Terminregeln mit
Eintrag `default` in `schedule_history` wie `persist_matchday_schedule`); bestehende Spiele, Ergebnisse und Termine bleiben unberührt. Danach gelten Terminvorschläge,
Verschiebungen, Check-in und Veto wie bei jedem Spiel. Auch null Spiele lassen sich bestätigen („nur Wertung ab jetzt“). Protokoll
`league.staffel.late_entry` `{tournament_id, season_id, registration_id, from_week, match_ids, missing}`. Captain und Vertreter beider Seiten
bekommen je neuem Spiel eine Nachricht (`match_attention`, „Neues Ligaspiel: …“, Schlüssel `late-entry:<match>:<user>`).

**Routen** (Rechte-Matrix oben):

| Route | Wer | Zweck |
| --- | --- | --- |
| `GET /api/admin/leagues/seasons/{id}/late-entries` | `applications` | Nachmeldungen aller Staffeln: `items[]` `{registration_id, tournament_id, name, staffel, staffel_title, state, from_week, created, missing, active}`, offene zuerst |
| `GET /api/admin/leagues/staffeln/{tid}/late-entries/{rid}` | `applications` | Vorschau wie oben, dazu `late_entry`. Ohne Markierung 404 |
| `POST /api/admin/leagues/staffeln/{tid}/late-entries/{rid}` `{fingerprint, conflict_reason?}` | `applications`, nicht befangen | Bestätigen. Antwort: Vorschau mit `state: "done"`, `late_entry`, `match_ids` |

**Tabelle:** Jede Zeile einer Staffel trägt bei einer Nachmeldung `late_entry: true` und `late_from_week` (fehlt ohne offene Woche). Website,
TV-Tabelle, Ergebnis-PDF und App lesen dieselbe Rechnung (`_standing_rows`), der Endstand (F.1) friert das Feld mit ein. Die Anzeige: „Nachgemeldet
ab Woche X“ (ohne Woche „Nachgemeldet“). Gewertet wird wie immer nach E.1: Punkte, dann die Gleichstandsregeln der Season. Es gibt keinen
Quotienten (Punkte je Spiel); ein Team mit weniger Spielen steht nach Punkten (**Nr. 185:** bewusst so, der Hinweis an der Zeile reicht).

**Abschluss, Folge-Season, Gesamtwertung:** Ein nachgemeldetes Team zählt normal mit. Der Abschluss (F.1) prüft offene Spiele, nicht die Spielzahl je
Team, ein nachgemeldetes Team mit weniger Spielen hält ihn nicht auf. Eine noch offene Nachmeldung (`state: open`) steht im Cockpit
(`GET …/seasons/{id}/closing`, je Staffel `hints[]`, Code `late_entry_open`) als Hinweis „Nachmeldung nicht entschieden“ mit Link auf
`#nachmeldungen` - kein Sperrgrund.

**Widerruf einer Disqualifikation (Nr. 188):** `league_sanctions.undo_effect` bricht mit 409 und Klartext ab („… In Woche X steht schon ein
Nachmeldespiel von …“), wenn ein Spiel, das zurückkäme, in einer Woche liegt, in der eine der beiden Seiten schon ein Nachmeldespiel hat.
Nichts wird still doppelt belegt; die Strafe gilt weiter, bis die Leitung das Nachmeldespiel absagt oder verlegt. Folge-Season (F.2) und Gesamtwertung (F.5) lesen den Endstand.

### C.1 Spielmodi (#2206)

Modi bleiben in `games.match_modes[]`, kein zweites Modussystem. C.1 **speichert, prüft und zeigt** die neuen Felder. Endstände
gegen die Ergebnisregel prüft erst C.3 (#1617), ebenso das Übernehmen der Regel in die Season. Kein Wert eines Titels steht im
Code; Beispiele in Seeds und Tests sind erfunden. Logik in `models.GameMatchMode`, `services/game_modes.py` (Zustand, Auswahl),
`services/game_usage.py` (Verwendung). **Migration: keine.**

**Felder je Modus** (alle neuen optional; fehlt ein Feld, wird es nicht geschrieben und alles verhält sich wie vorher):

| Feld | Typ | Fehlt | Bedeutung |
| --- | --- | --- | --- |
| `mode` | str ≤ 40 | aus dem Namen | Kennung und Identität des Modus. Maps, Pools, Reihenfolgen, Turniere und Spiele zeigen auf sie |
| `label` | str 1–60 | Pflicht | Name, darf sich ändern |
| `minutes`, `per_game` | wie bisher | wie bisher | Dauerplanung (#1554), unverändert |
| `status` | `active` \| `inactive` \| `archived` | `active` | Zustand, siehe unten |
| `description` | str ≤ 500 | – | Beschreibung; wie alle Spieldaten über `GET /api/games` lesbar |
| `players_per_side` | int 1–64 | – | Spielerzahl je Seite |
| `format` | str ≤ 60 | – | Freitext, etwa die Regel-Variante des Modus |
| `result_rule` | Objekt | keine Regel | Ergebnisregel, siehe unten |
| `icon_url` | str ≤ 300 | Platzhalter | Quadratisches Symbol (#2266), siehe „Symbol“ unten |
| `settings` | `[setting]`, höchstens 40 | – | Freie Einstellungen (#2271), siehe unten; leer wird nicht geschrieben |
| `rules_text` | str ≤ 1000 | – | Kurzer Regeltext des Modus (#2271), steht im Baustein `mode_settings` |

**`result_rule`** (angewandt seit C.3):

| Feld | Typ | Regel |
| --- | --- | --- |
| `kind` | `score` \| `rounds` \| `highest` | Pflicht. `score`: Punkte bis zum Ziel. `rounds`: Runden gewinnen. `highest`: höherer Endstand gewinnt, ohne Ziel |
| `target` | int 1–100 000 | Pflicht bei `score` und `rounds` (Zielpunkte bzw. Rundensiege), bei `highest` nicht erlaubt |
| `round_limit` | int 1–999 | nur bei `rounds`, mindestens `target` |
| `time_limit_seconds` | int 1–36 000 | Zeitlimit je Map in Sekunden, freiwillig (#2271) |
| `round_time_seconds` | int 1–3 600 | Zeit je Runde in Sekunden, freiwillig (#2271) – nur Angabe für Regelwerk und Anzeige, keine Prüfung |
| `draw_allowed` | bool | Remis erlaubt, Vorgabe `false` |
| `overtime` | bool | Verlängerung bei Gleichstand, Vorgabe `false` |

**Zeiten in Sekunden (#2271), keine Migration:** Bis #2271 stand das Zeitlimit als `time_limit_minutes` (int 1–600). Ein Aufruf mit
`time_limit_minutes` wird beim Speichern in `time_limit_seconds` umgerechnet und nie mehr geschrieben. Gespeicherter Altbestand bleibt,
wie er ist, und wird beim Lesen umgerechnet (`models.normalize_rule`, `rule_time_limit_seconds`): `GET /api/games`, die Übersicht der
Season-Regeln, der Block `league` der Matchseite und die C.3-Prüfung lesen beides. Die Verwaltung nimmt `1:30`, `90 s` oder Minuten
(`10`) an.

**`settings[]`** (#2271, `models.GameModeSetting`) – Werte eines Titels stehen nie im Code:

| Feld | Typ | Regel |
| --- | --- | --- |
| `key` | str ≤ 40 | Identität der Einstellung, aus der Bezeichnung, wenn sie fehlt; bleibt beim Umbenennen. Gleiche Schlüssel bekommen `_2`, `_3` … |
| `label` | str 1–60 | Bezeichnung |
| `unit` | `seconds` \| `minutes` \| `points` \| `toggle` \| `text` \| fehlt | Einheit; fehlt = Text |
| `value` | je Einheit | `seconds` ganze Zahl ≥ 0, `minutes`/`points` Zahl (±1 000 000), `toggle` bool, sonst Text 1–120 Zeichen |
| `group` | str ≤ 40 | Gruppe, etwa „Lobby“ – freiwillig |

Reihenfolge wie gespeichert. Was nicht passt, lehnt der Server mit 422 und deutschem Satz ab. Zeichen des Zwischenformats der Bausteine
(U+E000–U+E00F, `markdown_text.strip_protected`) fallen aus Bezeichnung, Gruppe, Textwert und Regeltext weg – beim Speichern am Modus und
an der Season und beim Lesen von Altbestand (`GET /api/games`, Übersicht der Season-Regeln, Baustein `mode_settings`).

**Symbol (#2266, `services/mode_icons.py`):** `icon_url` ist eine Adresse aus dem eigenen Upload (`/api/static/uploads/<name>` mit
PNG, JPG, WebP oder SVG, optional `?v=`), die einen Eintrag in `media_uploads` hat (`filename` oder `raster_filename`). Ohne Medienrolle
(`ADMIN_MEDIA_ROLES`) nur eigene Bilder (`media_scope: "user"` und eigene `owner_id`), SVG nur mit Medienrolle. Geprüft wird nur, was
neu ist: Ein Symbol, das ein Modus schon trägt, hält an diesem Modus (Kennung nach `adopt_keys`) kein Speichern auf; an einen anderen
Modus gesetzt, ist es eine neue Zuordnung und wird geprüft. Sonst 422 mit deutschem Satz. Fehlt `icon_url`, zeigt jede
Fläche ein neutrales Platzhalter-Symbol (`components/tls/ModeIcon`).

- **Schnappschuss:** Eine Pool-Version hält das Symbol je Modus wie den Namen (`map_pools.modes[].icon_url`, nur wenn gesetzt), ebenso
  `copy_version` und „Map sperren“. Ein Liga-Spiel hält es je Map aus dem Pool (`games[].mode_icon_url`, nur wenn gesetzt), wie
  `mode_label`. Ein neues Symbol am Modus erreicht einen gespeicherten Pool erst mit dem nächsten Speichern. Bis dahin nennt die
  Verwaltung es wie eine geänderte Map: `admin_entry` trägt `outdated_modes` (Modi, deren Symbol im Pool nicht mehr dem des Spiels
  gleicht), der Pool-Editor zeigt „Symbol geändert – mit dem nächsten Speichern übernommen“. Beim Übertragen Season → Staffel zählt
  das Symbol mit (`league_service._pool_maps`): Ein nur wegen des Symbols neu gespeicherter Season-Pool kommt als neue Version in die
  Staffeln; festgehaltene Versionen und fertige Spiele bleiben, wie sie sind.
- **Mediathek:** Verwendung sind `games.match_modes.icon_url` und `map_pools.modes.icon_url`. In einer Pool-Version (außer dem
  Standard-Pool `game_default`) ist das Symbol **eingefroren** (`media_audit.is_frozen` mit Feld): Drehen und Löschen gehen nicht, auch
  nicht mit Bestätigung (409 „… Symbol eines Modus in einem gespeicherten Map-Pool …“). Map-Bilder in Pools bleiben wie bisher. Steht
  das Symbol in einer veröffentlichten Regelversion (Baustein, `league_rules.frozen_images` aus C.4), zählt es dort ebenfalls als
  eingefrorene Verwendung.
- **Lesen:** `game_modes.entries` (Auswahllisten der Verwaltung) und die Übersicht der Season-Regeln tragen `icon_url`, die öffentlichen
  Spielfelder (`match_public_view`, `league_page`) `mode_icon_url`, die Staffel-API dazu `mode_label`. Alles nur additiv.
- **Regelwerk:** Die Bausteine `map_pool`, `mode_order` und `mode_settings` setzen ein Raster-Symbol als Markdown-Bild mit dem Text
  `Modus-Symbol` vor den Namen, nur in der Web-Fassung (`markdown`). Das Web zeigt es klein (`rules.css`); die Fassung ohne Bilder
  (`text`) für PDF und Vergleich hat es nicht. SVG-Symbole erscheinen im Regelwerk nicht.

Unpassendes lehnt der Server mit 422 und deutschem Satz ab, gekürzt oder still verworfen wird nichts, auch kein unbekanntes Feld
in `result_rule`.

**Namen:** Innerhalb eines Spiels heißt jeder Modus anders (ohne Groß und klein, Leerraum zusammengefasst), sonst 422 beim Anlegen
und Ändern. Gleiche Namen aus Altbestand bleiben speicherbar, solange keine neue Dublette dazukommt.

**Zustände:**

| Zustand | Neu wählbar | Verwaltung | Bestehendes |
| --- | --- | --- | --- |
| `active` (oder fehlt) | ja | sichtbar | – |
| `inactive` | nein: neuer Map-Pool, Modus je Map der Season, Spielmodus des Turniers oder einer Phase | in Auswahllisten nur, wo er schon gesetzt ist, mit „(inaktiv)“ | bleibt gültig und sichtbar |
| `archived` | nein, dazu keine neue Zuordnung an Maps | zusätzlich aus allen Auswahllisten ausgeblendet, außer wo er schon gesetzt ist | bleibt gültig und sichtbar |

- „Neu“ heißt: Der Wert war vorher nicht gesetzt. Ein schon gesetzter Modus hält kein anderes Speichern auf (Muster
  `game_usage.chosen_is_archived`): ein Pool mit dem Modus in seiner geltenden Version, eine Season mit ihm in `game_mode_order`, ein
  Turnier mit ihm als `game_mode`, eine Phase mit ihm in `settings.game_mode`, eine Map mit ihm in `modes`. Wechselt ein Turnier das
  Spiel, ist nichts „schon gesetzt“: Der mitgenommene `game_mode` wird gegen das neue Spiel geprüft, auch ohne `game_mode` im Aufruf.
- **Unberührt:** fertige und laufende Spiele, festgehaltene Pools (`map_pool_id`), `effective_pool`, `map_pools.allowed`, das
  Kopieren Season → Staffel (`copy_version`), `GET /api/games` (inaktive und archivierte Modi stehen weiter in `match_modes`) und
  die Dauerplanung: `match_duration.game_mode` nimmt wie bisher den gewählten Modus, sonst den ersten, ohne Blick auf den Zustand.
- **Meldeformular:** Es zeigt die Modi des geltenden oder festgehaltenen Pools. Ein inaktiver Modus darin bleibt meldbar, bis ein
  neuer Pool ohne ihn gespeichert ist. So bricht eine laufende Season nicht ab.
- Die Team-Liga der Referenzen ist ausgebaut (#2025); ihre gespeicherten Blätter zählen bei `game_usage` weiter als Verwendung.

**Entfernen:** Nur ein unbenutzter Modus lässt sich entfernen, auch direkt über die API (`PATCH`/`PUT /api/games/{id}`, auch
`match_modes: null`). Verwendet heißt (`game_usage.mode_usage`): steht in einer Version eines Map-Pools des Spiels (jede Version,
außer dem Standard-Pool `game_default`), in `game_mode_order` einer Season oder Staffel, als `game_mode` eines Turniers, in
`settings.game_mode` einer Phase, in `games[]`, einer Meldung oder einem gehaltenen Ergebnis eines Spiels oder in einem
Ergebnisblatt einer Referenz-Serie des Spiels. Sonst 409: „Der Modus „…“ wird verwendet (…). Entfernen geht nicht – stell ihn auf
inaktiv oder archiviert.“ Die Zuordnung an Maps zählt nicht als Verwendung: Ein unbenutzter Modus verschwindet beim Entfernen wie
bisher auch aus den Maps (Rückfrage mit Zahl). `GET /api/games/{id}/usage` trägt je Modus zusätzlich `pool_versions`, `staffeln`,
`matches`, `references` und `in_use`.

**Umbenennen:** Die Kennung `mode` ist die Identität und ändert sich nie. Die Verwaltung schickt sie bei jedem Speichern mit.
Ein Eintrag ohne Kennung, dessen Name einem bestehenden Modus gleicht (ohne Groß und klein), bekommt dessen Kennung; passt er zu
mehreren noch freien Modi (Altbestand), gibt es 422 statt einer geratenen Kennung. Jeder andere
Eintrag ohne Kennung ist ein neuer Modus; ein alter Modus, dessen Kennung fehlt, gilt als entfernt (siehe oben). Eine neue Kennung
für einen verwendeten Modus gibt es also nicht. Gelesen werden Modi überall über die Kennung; Namen stehen nur als Schnappschuss
in Pools (`label`) und Spielen (`mode_label`) und bleiben dort, wie sie waren.

**App:** liest `match_modes` nicht, nur `map_pool.modes` (Schnappschuss). Antworten bekommen nur Felder dazu (`icon_url`,
`mode_icon_url`); die App zeigt sie nicht.

**Bekannte Grenze:** Prüfen und Schreiben beim Entfernen sind zwei Schritte. Speichert jemand in genau diesem Moment einen Pool mit
dem Modus, kann der Pool auf einen entfernten Modus zeigen. Das ist der Zustand von vor C.1 und wird gelesen wie bisher.

### C.2 Maps und Pools (#2207)

Maps bleiben in `game_maps`, Pools in `map_pools` mit unveränderlichen Versionen. C.2 gibt Maps einen Zustand wie den Modi, prüft
Pools gegen Reihenfolge und Wiederholungsregel der Season und bündelt alles in einer Prüfung vor der Veröffentlichung. Logik in
`services/game_maps.py` (Zustand), `services/map_pools.py` (Vergleich, Map herausnehmen), `services/league_pool_check.py`
(Mindestgröße, Länge der Reihenfolge, betroffene Seasons) und `services/league_readiness.py` (Prüfung). Kein Wert eines Titels steht
im Code. **Migration: keine.** Unberührt: `map_pools.allowed`, `effective_pool`, die Versionen selbst, festgehaltene Pools
(`map_pool_id`), fertige Spiele, der Vertrag `games[]`, die Dauerplanung, die Referenz-Ligen und alle anderen Formate.

**Zustand einer Map** (`game_maps.status`, fehlt = aktiv):

| Zustand | Neu in einen Pool | Bibliothek der Verwaltung | Bestehendes |
| --- | --- | --- | --- |
| `active` (oder fehlt) | ja | sichtbar | – |
| `inactive` | nein. Im selben Pool, wo sie schon im selben Modus steht, bleibt sie beim nächsten Speichern erlaubt | sichtbar mit „inaktiv“; der Pool-Editor zeigt sie nur, wo sie schon gewählt ist | bleibt gültig und meldbar |
| `archived` | nein, auch nicht im selben Pool (wie bisher) | nur mit „Archivierte zeigen“ | bleibt gültig und meldbar; der Pool-Editor nennt sie als „geändert“ |

- `PATCH /api/games/{id}/maps/{map_id}` nimmt `status: "inactive"` an. Die Antwort trägt zusätzlich `affected_seasons` und
  `warning`, wenn die Map beim Deaktivieren oder Archivieren im geltenden Pool einer Season im Entwurf oder in einer laufenden
  Season steht (Pool der Season oder einer ihrer Staffeln). **Nur Warnung, keine Sperre.** Vorab fragt die Verwaltung
  `GET /api/games/{id}/maps/{map_id}/usage`: `{pools, affected_seasons: [{season_id, season_name, league_id, league_name, status,
  in_season_pool, staffeln}]}`.
- **Löschen** geht wie bisher nur, wenn die Map in keiner Pool-Version (außer dem Standard-Pool) und keinem Ergebnisblatt steht. Neu
  zusätzlich: nicht in `games[]`, einer Meldung oder einem gehaltenen Ergebnis eines Spiels. Sonst 409 „… bitte archivieren statt
  löschen“.
- Gelesen wird der Zustand nur beim Speichern eines Pools und in der Verwaltung. Melden, Bestätigen, Veto und `effective_pool` lesen
  den Snapshot im Pool, nie den Zustand der Map.

**Pool-Versionen vergleichen:** `GET /api/admin/leagues/seasons/{id}/map-pool/versions` listet die Versionen der Season (neueste
zuerst, `{id, version, saved_at, saved_by, note, cleared, maps}`). `GET …/map-pool/compare?base=<Nr>&target=<Nr>` stellt zwei
gegenüber: `{base, target, modes: [{mode, label, added: [{map_id, name}], removed: [...], kept: Zahl, status: "added"|"removed"|"changed"|"same"}], same}`. Die Reihenfolge innerhalb eines Modus zählt nicht als Änderung. Recht: jede Zuständigkeit der Liga.

**Mindestgröße je Modus** (`league_pool_check.requirements`): Die längste Serie der Season ist das größte Best of aus Season und
aktiven Liga N (`max_maps`). Mit `game_mode_order` zählt jeder Modus so oft, wie er in den ersten `max_maps` Positionen steht
(zyklisch wie beim Melden). Daraus je Modus:

| `map_repeat` | braucht je Modus | dazu |
| --- | --- | --- |
| `always` | 1 | – |
| `other_mode` (Vorgabe) | so viele Maps, wie der Modus Positionen hat | – |
| `never` | ebenso | Modi zusammen genug verschiedene Maps (jede Teilmenge der Modi der Reihenfolge, Satz von Hall) |

Ohne Reihenfolge (Modus frei) gilt: `always` 1 Map, `other_mode` so viele Paare aus Modus und Map wie `max_maps`, `never` so viele
verschiedene Maps wie `max_maps`. Neues Season-Feld `pool_min_maps: [{mode, min_maps}]` (optional, `min_maps` 1–50, `mode` ein Modus
des Spiels, `null` für Spiele ohne Modi) überschreibt die Ableitung je Modus nach oben oder unten; fehlt es, gilt die Ableitung. Es
gehört nur der Season, die Staffel trägt es nicht. Zu klein: **Warnung** beim Speichern des Pools (`warnings[]` in der Antwort), in
der Prüfung ein Problem.

**Länge der Reihenfolge:** `game_mode_order` ist leer oder genau `max_maps` lang. Gespeichert wird beim Anlegen und Ändern der Season
(nur wenn sich Reihenfolge oder Best of ändern) und beim Ändern einer Liga N (nur wenn sich ihr Best of ändert). Season im Entwurf:
422. Season läuft schon (jeder Stand außer Entwurf): nur Warnung (`warnings[]`), damit Altbestand speicherbar bleibt.

**Map in einem Schritt sperren:** `POST /api/admin/leagues/seasons/{id}/map-pool/remove-map` mit `{map_id, mode?, reason,
expected_version?}` (Recht `season`). Ohne `mode` fällt die Map aus allen Modi. Der Server legt aus der geltenden Version eine neue an
(Snapshot ohne neue Prüfung gegen die Bibliothek, wie `copy_version`), überträgt sie auf alle Staffeln der Season (derselbe Weg wie
beim Übertragen, auch gesperrte und laufende Staffeln) und schreibt `league.season.map_pool.remove_map` mit Grund, Map, Modus, neuer
Version und je Staffel dem Ergebnis. Grund mindestens fünf Zeichen. 404 ohne Pool oder wenn die Map nie im Pool stand; 422, wenn der Pool
leer würde oder ein Modus der Reihenfolge keine Map mehr hätte; 409 bei einer älteren `expected_version`. Antwort:
`{pool, staffeln[], warnings[], unchanged}`. Alte Versionen, festgehaltene Pools und fertige Spiele bleiben.

- **Alles unter Sperren:** zuerst die Turnier-Sperren aller Staffeln der Season (feste Reihenfolge), dann die Sperre des Season-Pools
  (`mutation_lock.league_season_pool_resource`). Dieselbe Pool-Sperre halten `PUT` und `DELETE …/map-pool` und das Anlegen einer
  Staffel (`league_service.create_staffel`, die einzige Stelle, die einer Season eine Staffel hinzufügt; belegt: 409 „bitte gleich noch
  einmal“). Ist eine Sperre belegt oder kommt währenddessen eine Staffel dazu: 409, es wird nichts geschrieben.
- **Genau diese Version:** Übertragen wird die gerade angelegte Version, nie eine, die danach entsteht (`league_service.transfer_pool`
  mit `pool`). Eine Staffel mit denselben Maps und denselben Modus-Symbolen bekommt keine neue Version.
- **Erneut ausführen:** Steht die Map schon nicht mehr im geltenden Pool, aber in einer früheren Version, entsteht keine neue Version
  (`unchanged: true`); übertragen wird nur, was einer Staffel noch fehlt. Das Protokoll trägt `new_version`.

**`season_readiness`** (`GET /api/admin/leagues/seasons/{id}/readiness`, jede Zuständigkeit der Liga):
`{ok, problems: [{code, text}], warnings: [{code, text}], requirements: [{mode, label, derived, override, needed, have}], max_maps,
superadmin}`.

| Code | Art | Wann |
| --- | --- | --- |
| `pool_missing` | Problem | kein geltender Pool der Season |
| `pool_stale` | Problem | der Pool gehört zu einem anderen Spiel |
| `pool_too_small` | Problem | ein Modus oder die Modi zusammen haben zu wenige Maps (Mindestgröße oben) |
| `mode_order_length` | Problem | Reihenfolge nicht leer und nicht `max_maps` lang |
| `mode_order_missing` | Problem | ein Modus der Reihenfolge fehlt im Pool |
| `rules_missing` | Problem | kein gültiges Regelwerk (B.2), ein Regeltext allein reicht nicht |
| `rules_upcoming` | Warnung | es gibt nur eine Fassung, die erst später gilt (kein Problem, wenn eine schon gilt) |
| `divisions_missing` | Problem | keine aktive Liga N |
| `staffel_missing` | Problem | eine aktive Liga N ohne Staffel |
| `application_after_start` | Warnung | das Anmeldefenster (B.4) endet nach dem Beginn der Season: Nachmeldung erlaubt (Entscheidung Nr. 180, #1632), Text „Anmeldung läuft nach Season-Start weiter (bis …)“. Verwaltung und Ligaseite zeigen denselben Satz, der öffentliche Block trägt dafür `season_starts_at`. Das Ende ist das wirksame Ende mit Nachmeldefrist. Eine Nachmeldung nach dem Start kommt per Annahme mit Staffel in die Staffel; ihre Spiele in den offenen Wochen trägt die Leitung nach Vorschau nach (B.4, „Nachmeldung nach dem Season-Start“, #2422) |
| `application_late_cap` | Warnung | das Anmeldefenster reicht über die Nachmeldefrist hinaus (`late_registration_days`, Vorgabe 14 Tage nach dem Start, #2422): Die Anmeldung schließt früher, das Fenster bleibt gespeichert |
| `application_closed` | Warnung | das Anmeldefenster ist schon vorbei |
| `application_none` | Warnung | kein Anmeldefenster: keine Selbstanmeldung |
| `inactive_mode` | Warnung | ein inaktiver oder archivierter Modus im Pool oder in der Reihenfolge |
| `inactive_map` | Warnung | eine inaktive, archivierte oder gelöschte Map im Pool |

**Veröffentlichen:** Wechselt die Sichtbarkeit einer Season von `off` oder `admins` auf `members` oder `public` (auch beim Anlegen mit
einer dieser Sichtbarkeiten), prüft der Server vor dem Schreiben auf dem neuen Stand. `admins` („Nur Liga-Leitung“) ist **Vorschau** und
wird nicht geprüft (Entscheidung zu #2207). Probleme: 409 „Veröffentlichen geht noch nicht: …“, nichts wird gespeichert. Warnungen halten
nichts auf. Notausnahme nur für den Superadmin mit `readiness_override_reason` (mindestens fünf Zeichen, sonst 409) im selben Aufruf;
Protokoll `league.season.readiness_override` mit Grund und den Codes. Von `members` auf `public` (schon veröffentlicht) und zurück auf
`admins` oder `off` prüft nichts. Bekannte Grenze: Prüfen und Schreiben sind zwei Schritte.

**Verwaltung:** Season-Seite (#2267, Abschnitt „Season-Seite der Verwaltung“): „Was fehlt noch?“ im Reiter Überblick (Probleme, Warnungen,
jeder Punkt mit Sprung an seine Stelle, beim Superadmin das Feld für den Grund), im Reiter Spielbetrieb „Mindestgröße anpassen“ je Modus, „Map sperren“ und „Versionen vergleichen“ am Map-Pool. Maps einer
Bibliothek: Knopf „Deaktivieren“ mit Rückfrage, die betroffene Seasons nennt.

**App:** liest nur den Snapshot `map_pool.modes` und keine Map-Zustände. Antworten bekommen nur Felder dazu.

**Audit-Aktionen neu:** `league.season.map_pool.remove_map`, `league.season.readiness_override`.

### C.3 Ergebnisregeln (#1617)

C.3 wendet die Ergebnisregel der Modi (C.1) auf Liga-Meldungen an. Nur Staffeln sind betroffen: Andere Turniere, Seasons und
Staffeln ohne die neuen Felder und Maps ohne Regel verhalten sich wie vorher. Logik in `services/league_result_rules.py`, Verwaltung
in `routes/league_result_rule_routes.py`, Prüfung in `league_games.normalize_games`. Keine Werte eines Titels im Code.
**Migration: keine.**

**Season** (`league_seasons`, beide Felder optional):

| Feld | Typ | Fehlt | Bedeutung |
| --- | --- | --- | --- |
| `result_rules` | `{mode: result_rule}` | keine Prüfung | Festgehaltene Kopie der Regeln je Modus, Form wie C.1. Eine neue Season kopiert beim Anlegen die Regeln aller Modi des Spiels, die eine haben. Je Modus darf die Season abweichen; ein Modus ohne Eintrag hat in der Season keine Regel |
| `scores_required` | bool | `false` | Punkte je Map Pflicht, ein Feld für alle Modi (jede Map bekommt ihren Endstand). Neue Seasons: `true` |
| `mode_settings` | `{mode: {settings, rules_text?}}` | die des Spiels | Kopie der Einstellungen und des Regeltexts je Modus (#2271), Form wie C.1. Eine neue Season kopiert sie beim Anlegen von allen Modi, die etwas davon haben. Je Modus darf die Season abweichen. Ältere Seasons ohne das Feld: Regelwerk und Verwaltung zeigen die des Spiels |

- **Festgehalten wie ein Pool:** Ändert jemand später die Regel am Modus, bleibt die Season, wie sie ist. Die Verwaltung zeigt je
  Modus die Regel der Season und die des Spiels und markiert Abweichungen. „Vom Spiel übernehmen“ ist eine Handlung der Leitung.
- **API:** `GET /api/admin/leagues/seasons/{id}/result-rules` (jede Zuständigkeit der Liga) liefert `scores_required`, je Modus
  `{mode, label, status, icon_url?, season_rule, game_rule, differs, season_settings, game_settings, settings_differ}`, `staffeln`
  und `settings_held` (trägt die Season `mode_settings`?). Regeln kommen mit Sekunden (Altbestand umgerechnet). `PUT` (Recht
  `season`) nimmt `{scores_required, rules: {mode: result_rule | null}, settings?: {mode: {settings, rules_text} | null}}` und
  ersetzt die Kopie ganz; fehlt `settings`, bleibt `mode_settings`, wie es ist. Neue Regeln und Einstellungen nur für Modi des
  Spiels, die schon in der Season stehenden bleiben speicherbar; geprüft wie C.1 (`GameModeResultRule`, `GameModeSetting`), sonst
  422 mit deutschem Satz. Protokoll `league.season.result_rules` mit den geänderten Modi, `scores_required` und
  `settings_modes`, ohne Werte. Die Verwaltung zeigt je Einstellung „weicht vom Spiel ab“ und bietet „Einstellungen vom Spiel
  übernehmen“.
- **Staffel:** `staffel_fields` kopiert die Felder (`result_rules`, `scores_required`, `mode_settings`), wenn die Season sie trägt.
  Übertragen in der eigenen Gruppe `result_rules` („Ergebnisregeln, Einstellungen und Punktepflicht“), die wie **laufend** wirkt (auch nach Start und Ergebnis, nicht bei gesperrten Staffeln): Die
  Regel prüft nur neue Eingaben, gespeicherte Ergebnisse bleiben. Der Turnierkern liest nur `tournaments.result_rules` und
  `tournaments.scores_required`. Tests, die nicht diese Regel prüfen, schalten die Punktepflicht mit
  `league_match_world.without_score_duty` aus.

**Prüfung je Map** (Melden, Bestätigen, Ergebnis und Korrektur der Leitung; Regel = `result_rules[mode]` der Staffel):

| Fall | Regel | Satz (Beispiel) |
| --- | --- | --- |
| Punktepflicht | beide Seiten haben Punkte | „Map 1: bitte die Punkte beider Seiten eintragen – in dieser Liga sind sie Pflicht.“ |
| Mit Regel | Punkte beider Seiten oder keine; bei `score` und `rounds` ganze Zahlen | „Map 1: bitte die Punkte beider Seiten eintragen.“ |
| Sieger | der Sieger hat mehr Punkte; Gleichstand nur mit `draw_allowed` | „Map 1: Der Endstand 100:250 passt nicht zum Sieger – mehr Punkte hat Horst.“ |
| `score` ohne `overtime` | Sieger höchstens `target`, Verlierer unter `target` | „Map 1: höchstens 250 Punkte – die Map endet beim Ziel (Endstand 251:240).“ |
| `rounds` ohne `overtime` | Runden zusammen höchstens `round_limit`, Sieger höchstens `target` | „Map 1: höchstens 11 Runden – 7:5 sind 12.“ |
| `score`, `rounds` ohne Zeitlimit (`time_limit_seconds`, Altbestand `time_limit_minutes`) | der Sieger erreicht `target` (die Map endet nur dort) | „Map 1: Die Map endet erst bei 6 gewonnenen Runden – der Sieger hat 5.“ |
| `highest` | nur „Sieger hat mehr“ | – |

Mit `overtime` dürfen Ziel und Rundenlimit überschritten werden. Gleichstand mit `draw_allowed` wird angenommen; die Serie braucht
trotzdem einen Sieger der Map (Datenmodell ohne Map-Remis, offene Fachfrage). Beispiele: S&D mit Ziel 6 und Limit 11: 6:5 geht,
7:5 nicht.

**Sieger aus den Punkten (Fabian 09.11.2026):** Im Meldeformular (Captains und Leitung, `GameEditor`) setzen die Punkte den
Sieger einer Map: Stehen beide Seiten da und sind verschieden, ist Sieger, wer mehr hat (`scoreWinner` in `leagueGames.js`; in
allen Regelarten gewinnt der höhere Stand). Antippen gibt es nur noch ohne Punkte (Season ohne Punktepflicht), bei Gleichstand
und bei kampflos gewerteten Maps. Bei Punktepflicht steht statt der Team-Knöpfe „Den Sieger ergeben die Punkte“; Gleichstand in
einem Modus ohne Remis nennt gleich die Regel. Die Leitung (`staff`) behält die Knöpfe, mit dem Sieger aus den Punkten vorgewählt,
damit sie eine Regel mit Grund übergehen kann; widersprechen sich Sieger und Punkte (Altdaten), steht „Sieger aus den Punkten
übernehmen“ an der Map. Beim Tippen kann ein Zwischenstand die Serie kurz entscheiden: Weggefallene Maps merkt sich das
Formular (`rememberGames`, `settleGames(games, league, memory)`) und bringt sie mit ihren Angaben zurück. Der Server bleibt
unverändert: `winner_registration_id` wird weiter geschickt; gegen den Endstand geprüft wird er nur in Modi mit Ergebnisregel
und ohne Übergehen (`check_map`).

- **Bestätigen:** Es zählen die Punkte der ersten Meldung (unverändert). Schickt die bestätigende Seite keine Punkte, prüft der
  Server mit denen der Gegenseite – sonst scheiterte jede Bestätigung an der Punktepflicht. Die App bestätigt ohne Maps wie bisher.
- **Regelstand der Erstmeldung:** Jede Meldung mit Maps hält fest, mit welchem Regelstand sie geprüft wurde
  (`reports[].result_rule_snapshot = {result_rules, scores_required}`). Es gilt die Regel, die bei der Erstmeldung galt: Die
  Bestätigung im Browser prüft mit dem Schnappschuss der Meldung der Gegenseite, App-Bestätigung und 48-h-Automatik übernehmen deren
  schon geprüfte Maps. Ein Regelwechsel dazwischen (Übertragen) ändert daran nichts. Meldungen ohne Schnappschuss (Altbestand)
  prüfen nichts Neues. Die Matchseite zeigt der bestätigenden Seite den Regelstand der Erstmeldung. Die Korrektur der Leitung
  (`/result`) prüft immer die aktuelle Regel der Staffel.
- **Best of** (unverändert): Siegschwelle ⌊N/2⌋+1, keine Map nach der Entscheidung; im BO5 ohne Remis nur 3:0, 3:1, 3:2.
- **Korrektur der Leitung** (`/result`, auch mit `force`): dieselben Prüfungen. Übergehen darf die **Liga-Leitung mit der
  Zuständigkeit „Ergebnisse“** (`results`, Bereich Ligen oder Zuständigkeit dieser Liga; Entscheidung des Obmanns 03.11.) mit
  `rule_override_reason` (Pflichtgrund, mindestens fünf Zeichen, sonst 422; ohne Recht 403) – nur Ergebnisregel und Punktepflicht,
  nie Best of, Pool oder Aufstellung. Im eigenen Spiel entscheidet wie überall eine zweite Person (Befangenheit wie B.1,
  `require_no_conflict`); der Superadmin bleibt Notausnahme mit `conflict_reason`. Captains nie (`/result` ist Leitung). Protokoll
  `match.games.rule_override` mit Grund. Die Matchseite meldet es mit `league.can_override_rules` (wer Ergebnisse eintragen darf).

**`games[]` erweitert** (alle optional, geschrieben nur wenn gesetzt; `same_outcome`, `derived_results`, Konsens, Tabelle und App
lesen sie nicht):

| Feld | Typ | Regel |
| --- | --- | --- |
| `status` | `played` \| `replayed` | fehlt = gespielt (`played` wird nicht geschrieben). `replayed`: Endstand und Sieger stammen aus einer Wiederholung der Map |
| `replay_reason` | str 5–200 | Pflicht bei `replayed`, sonst nicht erlaubt |
| `decision` | `awarded` | Wertung: Map von der Leitung zugesprochen (nur `/result`), ohne Punkte; Regel und Punktepflicht entfallen |
| `host_registration_id` | str | Seite bzw. Host der Map, eine der beiden Anmeldungen |
| `proof_id` | str | Nachweis: ein Foto dieses Spiels (`match_proof_photos`), schon angehängt oder mit derselben Meldung angehängt |

- **`not_played`** steht nie in `games` – alle Leser zählen dort gespielte Maps. Die Matchseite liefert im Block `league`
  `not_played: [Position]`: die Positionen nach dem Serienende bis `best_of`.
- Matchseite: „wiederholt“ und „zugesprochen“ an der Map; `proof_id` sehen nur Beteiligte und Leitung (wie Aufstellungen).
- Öffentlich: `status`, `decision` und `host_registration_id` stehen (nur wenn gesetzt) in beiden
  `PUBLIC_GAME_FIELDS` (`match_public_view`, `league_page`), `proof_id` nie. `replay_reason` (der Grund einer Wiederholung) sehen
  wie Vorfälle nur die beiden Teams und die Leitung, im Block `league` der Matchseite (#2268, Fabian 13.11.) - öffentlich steht
  nur „wiederholt“. Die Ligaseite (`StaffelPanel`) zeigt „wiederholt“,
  „zugesprochen“ und je Spiel `not_played` wie die Matchseite.

**Meldeformular und Ergebnis-Fenster:** zeigen je Map die Regel („bis 250 Punkte“, „6 Runden, höchstens 11“), bei Punktepflicht
die Punktefelder ohne „freiwillig“ und prüfen vorab mit denselben Sätzen (`leagueResultRules.js`). Der Server bleibt maßgeblich.
Der Block `league` der Matchseite trägt dazu `result_rules` (nur Modi des Pools) und `scores_required`.

**Map-Wiederholung** (Nr. 15) gibt es seit #2096 (`map_repeat` an Season und Staffel, Vorgabe `other_mode`); C.3 baut nichts dazu.

### C.4 Ausrüstung (#2218)

Waffen, Aufsätze und übrige Ausrüstung stehen einmal je Spiel in einer Bibliothek (Muster `game_maps`), die Season wählt daraus eine
**Sperrliste** in unveränderlichen Versionen (Muster `map_pools`). Alles ist erlaubt außer dem, was auf der Sperrliste steht. Logik in
`services/game_equipment.py` (Kategorien, Bibliothek, Import) und `services/loadout_bans.py` (Versionen, Vergleich, Staffel und Spiel,
Baustein). Routen in `routes/game_equipment_routes.py` und `routes/league_loadout_routes.py`. Kein Wert eines Titels steht im Code.
Verwaltung: Reiter **Ausrüstung** der Spielseite (`/admin/games/<Spiel>#ausruestung`, #2249; `…/equipment` leitet dorthin) und Abschnitt
„Sperrliste“ der Season.
**Migration: keine.** Ohne Sperrliste verhält sich alles wie vorher.

**Grenze:** Das System prüft nicht, was im Spiel benutzt wird. Verstöße laufen über Protest und Strafe.

**Kategorien je Spiel** (`game_equipment_categories`, eine Zeile je Spiel: `{game_id, categories[], updated_at, updated_by}`):

| Feld | Typ | Regel |
| --- | --- | --- |
| `key` | str ≤ 40 | Kennung aus dem Namen beim Anlegen, ändert sich nie |
| `label` | str 1–40 | Name, je Spiel nur einmal (ohne Groß und klein) |
| `role` | `weapon` \| `attachment` \| `item` | Waffe (kann Aufsätze haben), Aufsatz (passt zu Waffen), sonstige Ausrüstung |

Höchstens 20 Kategorien. Ohne Kategorien bietet die Verwaltung einen Vorschlag an (Waffen, Aufsätze, Perks, Ausrüstung,
Abschussserien); gespeichert wird er erst auf Knopfdruck. Eine Kategorie mit Einträgen lässt sich nicht entfernen und ihre Rolle nicht
ändern (409), umbenennen geht.

**Einträge** (`game_equipment`):

| Feld | Typ | Regel |
| --- | --- | --- |
| `id`, `game_id` | str | Kennung, Spiel |
| `category` | str | Kennung einer Kategorie des Spiels |
| `name` | str 1–80 | je Spiel und Kategorie nur einmal (ohne Groß und klein, Leerraum zusammengefasst; 409) |
| `image_url` | str \| `null` | nur eigener Upload (`game_maps.IMAGE_URL`) mit Eintrag in `media_uploads`; ohne Medienrolle (`ADMIN_MEDIA_ROLES`) nur eigene mit `media_scope: "user"` – wie im Regelwerk (#2230), auch beim Import; ein Bild, das der Eintrag schon trägt oder aus der Quelle mitbringt, braucht nur den Eintrag. Sonst 422. Frühere stehen in `image_history` |
| `note` | str ≤ 500 | nur für die Verwaltung |
| `weapon_ids` | [str] | nur Rolle `attachment`: Waffen dieses Spiels, zu denen der Aufsatz passt. **Leer = passt zu keiner Waffe** (Obmann, 03.11.): Speichern geht, an einer Waffe sperren lässt er sich erst mit Zuordnung. `GET …/equipment` nennt sie in `attachments_without_weapon`, `POST …/equipment/assign-weapons {weapon_ids}` ordnet allen nicht archivierten auf einmal Waffen zu (Protokoll `game.equipment.assign_weapons`) |
| `status` | `active` \| `inactive` \| `archived` | Zustand wie bei Maps (C.2), fehlt = aktiv |
| `archived_at`, `created_at`, `created_by`, `updated_at`, `updated_by` | | |

Höchstens 1000 Einträge je Spiel, archivierte zählen mit. Indizes: `id` eindeutig; (`game_id`, `category`, `name_key`) eindeutig.

| Zustand | Neu auf eine Sperrliste | Verwaltung | Bestehendes |
| --- | --- | --- | --- |
| `active` | ja | sichtbar | – |
| `inactive` | nein. Steht er in der geltenden Version derselben Season (gleiche Art, bei Aufsätzen an derselben Waffe), bleibt er beim nächsten Speichern erlaubt | sichtbar mit „inaktiv“ | bleibt gültig |
| `archived` | nein, auch nicht in derselben Liste | nur mit „Archivierte zeigen“; der Editor nimmt ihn mit Hinweis heraus | bleibt gültig |

**Löschen** nur, wenn der Eintrag in keiner Version einer Sperrliste steht (auch nicht als Aufsatz), sonst 409 „… bitte archivieren
statt löschen“. Wird eine unbenutzte Waffe gelöscht, fällt sie aus den `weapon_ids` der Aufsätze.

**Aus einer anderen Spielversion übernehmen:** wie bei Maps. Die Kategorie passt über Kennung oder Namen; fehlt sie im Ziel, wird sie
mit Name und Rolle angelegt (wenn noch Platz ist). Aufsätze bekommen die Waffen des Ziels mit gleichem Namen; gibt es keine davon, kommen sie
ohne Zuordnung (passen dann zu keiner, Hinweis in der Bibliothek). Das Bild wird mitverwendet. Was schon da ist oder nicht passt, steht mit
Grund in `skipped`.

**Unterkategorien und Klassen (#2287).** Genau eine Ebene: Kategorie → Unterkategorie → Eintrag (etwa Waffen → Sturmgewehr → „Blitz 9“).
Kein Wert eines Titels im Code. Je Kategorie in `game_equipment_categories.categories[].subcategories[]`, Reihenfolge = Reihenfolge der Liste:

| Feld | Typ | Regel |
| --- | --- | --- |
| `key` | str ≤ 40 | Kennung aus dem Namen beim Anlegen, **je Spiel** eindeutig (über alle Kategorien), ändert sich nie und wird **nie neu vergeben**: Entfernte stehen in `game_equipment_categories.retired_subcategory_keys` |
| `label` | str 1–40 | Name, je Kategorie nur einmal (ohne Groß und klein) |
| `icon_url` | str \| `null` | Symbol, optional: eigener Upload wie das Bild eines Eintrags (`checked_image`, PNG/JPG/WebP); ein schon gesetztes bleibt an derselben Unterkategorie speicherbar |

Höchstens 30 je Kategorie (`SUBCATEGORIES_MAX`). Ohne Unterkategorien bietet die Verwaltung je Art einen Vorschlag aus Gattungsbegriffen an
(`SUGGESTED_SUBCATEGORIES`; Waffe: Sturmgewehr, Maschinenpistole, Leichtes MG, Schrotflinte, Präzisionsgewehr, Scharfschützengewehr,
Pistole, Raketenwerfer, Nahkampf; Aufsatz: Mündung, Lauf, Unterlauf, Optik, Magazin, Schaft, Griff, Laser; sonstige: keiner), gespeichert
erst auf Knopfdruck. Gespeichert wird je Kategorie die ganze Liste (`PUT …/categories/{key}/subcategories`). Entfernen nur ohne Einträge
(archivierte zählen mit; 409 „… hat noch N Einträge“) und wenn keine Version einer Sperrliste die Klasse ganz sperrt (409); Aufsätze
verlieren die entfernte Klasse aus `weapon_class_ids`. Das Speichern der Kategorien lässt ihre Unterkategorien unberührt; eine entfernte
(leere) Kategorie nimmt ihre mit, die Kennungen bleiben vergeben. **Sperre:** Alles Schreiben in die Bibliothek eines Spiels (Kategorien,
Unterkategorien, Eintrag anlegen und ändern, Verschieben, Zuordnen, Übernehmen) und das Speichern einer Sperrliste (nach der Pool-Sperre der
Season) läuft unter `mutation_lock.game_equipment_resource(game_id)` nacheinander und prüft erst darunter - so schreibt nie jemand eine eben
entfernte Kennung an einen Eintrag oder in eine Klassensperre (Codex Runde 1). Besetzt: 409, bitte gleich noch einmal.

Neue Felder an `game_equipment`:

| Feld | Typ | Regel |
| --- | --- | --- |
| `subcategory` | str \| `null` | Kennung einer Unterkategorie **derselben** Kategorie; fehlt oder `null` = ohne Unterkategorie (Altbestand bleibt gültig, **keine Migration**). Ändern über `PATCH`, mehrere auf einmal über `POST …/equipment/move {item_ids, subcategory}` (alle aus derselben Kategorie, 422 sonst) |
| `weapon_class_ids` | [str] | nur Aufsatz: Unterkategorien von Waffen-Kategorien (Waffenklassen). Ein Aufsatz passt zu Waffe W, wenn W in `weapon_ids` steht **oder** `W.subcategory` in `weapon_class_ids` – eine neue Waffe der Klasse passt sofort. Beide leer = passt zu keiner (Obmann 03.11., Nr. 81); `attachments_without_weapon` und `assign-weapons` (zusätzlich `weapon_class_ids`) zählen beides |

**Import:** Die Unterkategorie passt über Kennung oder Namen in der Zielkategorie; fehlt sie, wird sie mit Name und Symbol angelegt (wenn
Platz ist), sonst kommt der Eintrag ohne Unterkategorie und `notes[]` sagt es. Die Vorschau (`import-sources/{id}`) nennt je Eintrag
`subcategory_label` und `subcategory_new` („wird angelegt“). Waffenklassen eines Aufsatzes finden sich ebenso über Kennung oder Namen.

**Ganze Klasse sperren:** neue Zeilenart `kind: "class"` mit `subcategory` statt `item_id`, Modi wie bei Einzelnen. Sie sperrt **jeden
Eintrag der Unterkategorie, auch später angelegte**. Snapshot: `{kind: "class", item_id: null, subcategory, subcategory_label, category,
category_label, role, image_url (Symbol der Klasse), modes, mode_labels, items: [{item_id, name, image_url}], attachments: []}` – `items`
sind die nicht archivierten Einträge zum Zeitpunkt des Speicherns. Zeilen `item` und `attachments` tragen zusätzlich `subcategory` und
`subcategory_label` (ältere ohne = ohne Unterkategorie). Prüfung (422): Unterkategorie des Spiels; je Klasse eine Zeile; keine Einzelzeile
(Eintrag oder Aufsätze an einer Waffe) für einen Eintrag einer in **allen** Modi gesperrten Klasse; eine leere Klasse lässt sich sperren
(sie gilt ab dem ersten Eintrag). Vergleich der Versionen: Schlüssel (`class`, Kennung), Name = Name der Klasse.

**Zur Laufzeit** heißt „Klasse gesperrt“: alle Einträge, die **heute** in ihr stehen (nicht archiviert). Ligaseite (`loadout_bans`) und
Matchseite (neu: `league.loadout_bans`, `effective`) liefern je Klassenzeile `items` mit Namen und Bildern von heute; ein Spiel mit
festgehaltener Version (`loadout_ban_id`) zeigt die Einträge seines Snapshots. Die Verwaltung bekommt zusätzlich `class_new_items`
(`[{subcategory, label, names}]`: seit der Version neu in einer gesperrten Klasse – sie sind schon mitgesperrt).

**Sperrliste** (`loadout_bans`): jedes Speichern legt eine neue, unveränderliche Version an. `scope` `league_season` (Vorlage) oder
`tournament` (Kopie der Staffel). Felder: `id`, `scope`, `scope_id`, `tournament_id`, `game_id`, `version`, `cleared`, `note`,
`created_at`, `created_by`, `entries[]`. Index (`scope`, `scope_id`, `version`) eindeutig wie bei Pools: gleichzeitiges Speichern wird 409.

| Feld je Eintrag | Inhalt |
| --- | --- |
| `kind` | `item`: der Eintrag ist gesperrt. `attachments`: nur bei Waffen – die Waffe bleibt erlaubt, die genannten Aufsätze sind an ihr gesperrt |
| `item_id`, `name`, `category`, `category_label`, `role`, `image_url` | Schnappschuss des Eintrags von damals |
| `modes`, `mode_labels` | Modi, in denen die Sperre gilt; leer = alle Modi |
| `attachments[]` | nur bei `attachments`: `{item_id, name, image_url}`, mindestens einer. Seit #2299 optional je Aufsatz eigene `modes`, `mode_labels` (nur wenn gesetzt; sonst gelten die Modi der Zeile) |

Je Eintrag höchstens eine Zeile je Art, höchstens 500 Zeilen. Prüfung beim Speichern (422 mit deutschem Satz): Eintrag gehört zum Spiel,
Zustand wie oben, Modi des Spiels (`game_modes.choice_problem`, ein schon gesetzter inaktiver Modus bleibt), `attachments` nur an Waffen,
jeder Aufsatz ist der Waffe zugeordnet (`weapon_ids` mit der Waffe; leer: „keiner Waffe zugeordnet“), keine Aufsatz-Zeile an einer Waffe, die in allen Modi ganz gesperrt
ist. Leere Liste: 422 „… oder die Sperrliste entfernen“. `expected_version` schützt wie beim Pool (0 = bisher keine).
**Modi je Aufsatz (#2299):** Eine Zeile `attachments` nimmt zusätzlich `attachment_modes: {Aufsatz-Kennung: [Modi]}` an (optional, nur
Aufsätze der Zeile, sonst 422; Modi geprüft wie oben). Leer oder fehlend heißt: die Modi der Zeile. Ältere Versionen ohne das Feld gelten
unverändert, **keine Migration**. Vergleich, Übertragen auf Staffeln (`_rows_key`) und die Ansicht der Liste zählen die Modi je Aufsatz mit.

**Season → Staffel → Spiel:** Eine neue Staffel bekommt die geltende Version als eigene (`copy_version`, unter der Pool-Sperre der
Season). „Vorgaben auf Staffeln übertragen“ überträgt sie immer, auch auf gesperrte und laufende Staffeln (eigene Gruppe `loadout_bans`
„Sperrliste“). Hat die Season keine mehr, fällt die Kopie der Staffel nur vor dem ersten Ergebnis und nicht gesperrt weg. Das Spiel hält
seine Version fest: `matches_v2.loadout_ban_id` (optional) setzt das erste Festschreiben eines Ergebnisses einer Staffel, zusammen mit
`rule_version_id` – die Kennung der geltenden Version oder ausdrücklich `null` für „keine Liste“. Eine Korrektur lässt es stehen,
„Rückgängig“ nimmt es mit. Ein Fehler beim Ermitteln wird nicht verschluckt. Gilt für ein Spiel: Vermerk vorhanden → diese Version bzw.
keine; ohne Vermerk und fertig (`completed`, `forfeit`, Altbestand vor C.4) → keine; sonst die Version der Staffel → keine. Andere Formate
schreiben das Feld nie.

**Regelwerk:** Baustein `[[baustein:loadout_bans]]` „Sperrliste“ (für Anlage A gedacht, steht überall). Je Kategorie eine Tabelle mit
Bild, Name und „Gilt in“, danach die Aufsätze an erlaubten Waffen. Ohne Sperrliste: „Für diese Season ist keine Sperrliste hinterlegt –
alles ist erlaubt.“ **Eingefroren wird strukturiert im Klartext** (Folge-Review): je Baustein `{label, source, data}` – für die Sperrliste
`data = {list, groups: [{label, entries: [{name, image_url, modes}]}], weapons: [{name, image_url, attachments, modes}]}`, für den Map-Pool
`{rows: [{label, maps}]}`, für die Modusfolge `{labels}`. Markdown entsteht erst beim Darstellen (`league_rule_blocks.value`): `markdown`
mit Bildern (Web, Vorschau) und `text` ohne Bilder (PDF, Wort-Vergleich). Ältere Fassungen tragen statt `data` das fertige `markdown`/`text`
und werden so weiter gelesen. Namen aus Bibliothek und Modus sind Text: Beim Darstellen ersetzt `markdown_text.text_cell` jedes Steuerzeichen
(`` \`*_[]()!~+ ``, „|“ wird „/“) durch ein Zeichen aus dem privaten Unicode-Bereich (`U+E000`…), das keine Markdown-Regel trifft – in
allen Bausteinen. Dieses Zwischenformat bleibt auf dem Server: Das PDF (`pdf_rules_inline`) setzt das echte Zeichen ein, und `sections[].body_md`
von Regelseite und Vorschau geht durch `markdown_text.served` – Namen mit Markdown-Backslash-Escapes, ein Backslash im frei geschriebenen
Text verdoppelt. Das Web (`renderRulesSection`, `markdownLite` mit `escapes`, auch in Codeblöcken und Adressen) zeigt so beides, wie es
geschrieben ist; der Editor zeigt den Text ohne `escapes`. Gespeicherte Fassungen, die Antwort des Veröffentlichens, „Daten geändert“
(`before`, `after`, `ops`) und der Vergleich sind Klartext (`markdown_text.plain`). Altbestand mit Schutzzeichen wird beim Lesen
zurückgewandelt bzw. ausgeliefert wie neu; in keiner API-Antwort steht ein Zeichen aus `U+E000`…`U+E00F`. Eingegeben (freier Text,
Titel, Namen im Baustein) fällt ein Zeichen aus diesem Bereich weg (`strip_protected`). Ein Name wird so nie Link oder Formatierung, und
der frei geschriebene Regeltext bleibt unberührt, auch ein Backslash darin. Jede Fassung friert so ihre Liste ein. Eine geänderte Sperrliste ergibt den Hinweis „Daten geändert“ (B.2) mit markierten
Unterschieden; die Leitung bereitet daraus eine neue Fassung vor, gibt sie frei und wählt `requires_consent`. Bilder eingefrorener
Bausteine stehen zusätzlich in `league_rules.frozen_images` (nur veröffentlichte Fassungen): Die Mediathek dreht und löscht sie nicht.

**Erlaubte Ausrüstung im Regelwerk (#2287, Fabian Nr. 99):** Der Baustein `[[baustein:loadout_bans]]` heißt in der Verwaltung **„Erlaubte
Ausrüstung“** (die Kennung bleibt, vorhandene Texte gehen weiter) und zeigt, was **erlaubt** ist - gepflegt wird weiter die Sperrliste. Er
liest die **aktiven** Einträge der Bibliothek von heute (inaktive und archivierte fehlen) und zieht die Sperren der geltenden Version ab
(`loadout_bans.allowed_block`): `data = {list, layout: 3, categories: [{label, sections: [{label | null, icon_url?, state, not_in, banned,
entries: [{name, image_url, not_in, not_at: [{name, modes}]}]}]}]}`. `state`: `all` („alle erlaubt“), `some` (mit Einschränkungen oder
einzeln gesperrten Einträgen) oder `banned` (ganze Klasse in allen Modi gesperrt, oder alle ihre Einträge: nur eine Zeile „nicht erlaubt“ mit
den Namen in Klammern, keine Karten). `not_in`: Modi, in denen ein Eintrag (am Abschnitt: die ganze Klasse) nicht erlaubt ist; `not_at`:
Waffen, an denen ein Aufsatz nicht erlaubt ist. Ein **Aufsatz** zählt nur, wenn er an mindestens einer erlaubten Waffe passt (aktiv,
nicht ganz gesperrt, auch nicht über ihre Klasse, und der Aufsatz ist dort nicht in allen Modi gesperrt) - ohne Zuordnung (Nr. 81), nur zu
gesperrten Waffen oder an jeder passenden gesperrt fehlt er; die Verwaltung nennt solche in `unusable_attachments` (`[{id, name, reason}]`
im Editor der Season). Ganz gesperrte Einträge fehlen, leere Unterkategorien entfallen (eine ganz gesperrte leere
Klasse steht als „nicht erlaubt“). Ohne Sperrliste ist die ganze aktive Bibliothek erlaubt; hat das Spiel keine aktiven Einträge, bleibt
der Baustein wie bisher („keine Sperrliste – alles ist erlaubt“). Eingefroren wird `data`; weil er die Bibliothek von heute liest, ändert
jeder neue, umbenannte oder deaktivierte Eintrag die Daten - auch ein neuer in einer gesperrten Klasse (sein Name steht in der Klammer) -,
und `data_changes` meldet „Regelwerk muss freigegeben werden“ samt Vorschlag (#2269). Web (`markdown`): je Kategorie fett der Name,
Einträge ohne Unterkategorie direkt darunter, je Unterkategorie eine Zeile (Symbol als Bild mit dem Bildtext „Klassen-Symbol“, Name kursiv,
„alle erlaubt“ / „nicht in …“ / fett „nicht erlaubt“) und darunter die Einträge als Liste von Karten (Bild mit dem Bildtext „Ausrüstung“,
Name als Marke `++Name++` - im Web `<u>`, daran erkennt das CSS jede Kartenliste auch ohne Bild -, kursiv „nicht in …“ und „nicht an …“;
Raster per CSS `.tls-rules-doc`, jede Kategorie mit derselben Zwischenüberschrift). PDF und Vergleich (`text`): Tabelle Kategorie ·
Unterkategorie · Erlaubt · Einschränkungen, je Unterkategorie und Einschränkung eine Zeile („alle: A, B“, wenn die Zeile die ganze
Unterkategorie meint). Ältere Fassungen (ohne `layout`, mit den Sperren) bleiben Wort für Wort; nach dem Einspielen schlägt die
Verwaltung für eine Season mit dem Baustein darum einmal eine neue Fassung vor. **Liga- und Matchseite** zeigen dieselbe Sicht:
`allowed_equipment` (gleiche Form wie `data`, `null` ohne Bibliothek) in `GET /api/leagues/{liga}/{season}` und im Block `league` der
Matchseite (dort aus der Liste, die für das Spiel gilt). Beim ersten Festschreiben eines Ergebnisses hält das Spiel neben
`loadout_ban_id` auch die erlaubte Ausrüstung fest: `matches_v2.loadout_allowed_id` zeigt auf eine unveränderliche Zeile in
`loadout_allowed` (`{id = sha256 des Inhalts, game_id, data, created_at}`, viele Spiele teilen sie; Vereinsinhalt, Bilder als Verwendung in
der Mediathek). Danach liefert die Matchseite nur noch diesen Schnappschuss; „Rückgängig“ nimmt ihn mit, ältere Spiele ohne ihn rechnen wie
bisher (Codex Runde 1).

**Aufsätze je Waffe (#2299) und „nur in …“ (#2298, Fabian 04.11.):** Neu gebaut wird der Baustein als `layout: 4` - `layout: 3` (und
älter) bleibt eingefroren und wird Wort für Wort weiter dargestellt, in Regelwerk, Liga- und Matchseite (`loadout_allowed` von damals). Die
neue Darstellung kommt wie jede Datenänderung über „Regelwerk muss freigegeben werden“.

- **Daten:** `{list, layout: 4, categories: [{label, role, sections: [{label | null, icon_url?, state, not_in, only_in?, banned, entries:
  [{name, image_url, not_in, only_in?, attachments?}]}]}]}`. Kategorien der Art **Aufsatz entfallen** - Aufsätze stehen nur noch an der
  Waffe. `attachments` (nur an einer erlaubten Waffe mit mindestens einem passenden aktiven Aufsatz): `{count, banned: [Namen], groups:
  [{label | null, icon_url?, not_in, only_in?, entries: [{name, image_url, not_in, only_in?}]}]}`. `count`: aktive Aufsätze, die zur Waffe
  passen (`game_equipment.fits`: über die Waffe oder ihre Waffenklasse); `banned`: davon die, die **an dieser Waffe** in allen Modi nicht
  erlaubt sind (eigene Sperre, ganze Klasse oder an dieser Waffe); `groups`: die übrigen je Unterkategorie (Slot) in der Reihenfolge der
  Bibliothek, ohne Unterkategorie zuerst. `not_in` eines Aufsatzes führt eigene Sperre, Klasse und die Sperre an dieser Waffe zusammen;
  `not_in` der Gruppe ist die der Klasse. `not_at` gibt es nicht mehr. Ein Aufsatz ohne passende Waffe erscheint nirgends
  (`unusable_attachments` bleibt).
- **An keiner Waffe erlaubt (Fabian 04.11.):** Ist ein Aufsatz an **jeder** erlaubten Waffe, zu der er passt (mindestens zwei), gleich
  gesperrt (gleiche Modi bzw. alle), steht er einmal in `attachments_everywhere: [{name, not_in, only_in?}]` (oberste Ebene, nur wenn nicht
  leer; ganz gesperrte zuerst). An der Waffe fehlt er dann in `banned` und zählt in `banned_everywhere` (Zahl, nur wenn > 0) - „K gesperrt“
  bleibt ehrlich; nur in Modi gesperrt bleibt er in der Gruppe mit `everywhere: true`, der Satz zur Waffe nennt ihn nicht. Web und PDF: eine
  Zeile „**An keiner Waffe erlaubt:** Kompensator, Holo (nur in …)“ nach der letzten Kategorie mit Waffen; Liga- und Matchseite ebenso.
- **„nur in …“:** Grundlage sind die **Modi der Season** (`game_modes.season_mode_keys`: geltender Pool, dann Modusfolge, sonst die
  nicht archivierten Modi des Spiels; Matchseite: die Season der Staffel). Ist ein Eintrag, ein Abschnitt oder ein Aufsatz in **mehr** Modi
  der Season gesperrt als erlaubt, steht zusätzlich `only_in` (Namen der erlaubten Modi der Season) und der Hinweis lautet „nur in …“, sonst
  „nicht in …“. Gleichstand, keine Modi der Season oder kein erlaubter Modus mehr: kein `only_in`. Ganz gesperrt (alle Modi) bleibt ganz
  gesperrt. Gleich in Web, PDF, Liga- und Matchseite.
- **Liga- und Matchseite:** je Waffe eine Karte mit „N Aufsätze · K gesperrt“; ein Knopf (`aria-expanded`) klappt darunter über die ganze
  Breite die erlaubten Aufsätze je Slot mit Bild und Hinweis auf. Die Zeile „Gesperrt: … · dazu N Aufsätze, die an keiner Waffe erlaubt
  sind“ steht seit #2305 **ganz oben** im Kasten, vor den Slots (Fabian 05.11.); eine Umkehrung „nur erlaubt“ gibt es dort nicht.
- **Regelwerk Web (`markdown`):** `markdownLite` kennt kein `<details>` (rohes HTML wird maskiert, auch im PDF-Weg) - darum je Waffe die
  Karte wie bisher, darunter der Satz zu den Aufsätzen (ohne Kursiv, daran erkennt ihn `rules.css`).
- **PDF und Vergleich (`text`):** Kategorien der Art Waffe als Liste: je Unterkategorie die Kopfzeile wie im Web, je Waffe eine Zeile
  „<Waffe> (Hinweis) – alle passenden Aufsätze erlaubt“ bzw. „…, außer: A, B, C (nur in S&D)“ (ganz gesperrte ohne, nur in Modi gesperrte mit
  Hinweis in Klammern); eine Waffe ohne passende Aufsätze nur mit Namen. Die übrigen Kategorien als Tabelle wie bisher.
- **Verwaltung (Season-Sperrliste):** „Aufsätze“ an einer Waffe zeigt nur die passenden, je Slot, mit Häkchen „gesperrt“ und je Aufsatz den
  Modi (`attachment_modes`). „Für alle <Waffenklasse> übernehmen“ setzt an jeder anderen Waffe der Klasse dieselben Aufsätze (soweit sie
  passen und neu sperrbar sind) mit denselben Modi; „Aufsatz an allen Waffen sperren“ macht daraus eine Zeile `item` des Aufsatzes mit
  seinen Modi. Beides ändert nur das Formular, gespeichert wird wie bisher als neue Version.

**Tabelle je Kategorie (#2305, Fabian 05.11.):** Neu gebaut wird der Baustein als `layout: 5`. `layout: 3` und `layout: 4` bleiben
eingefroren und werden Wort für Wort dargestellt (Web, PDF, Liga- und Matchseite; Prüfung: `backend/tests/golden/loadout_allowed_v4.json`).
Die neue Darstellung kommt über „Regelwerk muss freigegeben werden“.

- **Daten:** wie `layout: 4`; an einer Waffe trägt jede Gruppe (Slot) zusätzlich `banned` (ganz gesperrte an dieser Waffe, ohne die an
  keiner Waffe erlaubten) - eine Gruppe kann so ohne `entries` sein. `only_allowed: true`, wenn an der Waffe **mehr passende Aufsätze ganz
  gesperrt sind als erlaubt** (die an keiner Waffe erlaubten zählen mit; nur in Modi gesperrte zählen als erlaubt). Gleichstand bleibt
  „gesperrt“ - dieselbe Regel wie `only_in` (#2298).
- **Darstellung:** Je Kategorie mit Waffen **eine Tabelle** Bild · Waffe · Aufsätze; je Unterkategorie eine Kopfzeile (Symbol, Name,
  „alle erlaubt“ / „nicht in …“ / „**nicht erlaubt** (…)“), je Waffe eine Zeile: kleines Bild, Name mit Modus-Hinweis, Ausnahmen **nach
  Slot** („Optik: A, B“, je Slot eine Zeile, Reihenfolge der Bibliothek; ein Aufsatz ohne Unterkategorie heißt „Ohne Slot“, sobald es
  weitere Slots gibt). Ohne Ausnahme „alle passenden Aufsätze erlaubt“, ohne erlaubten „**keine Aufsätze erlaubt**“. Sonst „**gesperrt:**“
  (ganz gesperrte) und „**eingeschränkt:**“ (nur in Modi gesperrte mit „(nur in …)“ bzw. „(nicht in …)“ - der Hinweis sagt, wo der Aufsatz
  erlaubt ist, darum steht er nie unter „gesperrt“); bei `only_allowed` stattdessen „**nur erlaubt:**“ mit allen erlaubten je Slot, nur in
  Modi gesperrte mit Hinweis. Was an keiner Waffe erlaubt ist, steht wie bisher einmal unter der Tabelle („An keiner Waffe erlaubt: …“);
  in „gesperrt“/„eingeschränkt“ fehlt es, in „nur erlaubt“ steht ein dort nur in Modi gesperrter mit Hinweis. Kategorien ohne Waffen bleiben
  wie in `layout: 4` (Web Karten, PDF Tabelle Kategorie · Unterkategorie · Erlaubt · Einschränkungen).
- **Fassungen:** `markdown` (Web): Kopf `| Bild | ++Waffe++ | Aufsätze |` - an der Marke erkennt `rules.css` die Tabelle; je Slot eine
  Marke `++…++` (eigene Zeile). Am Handy (< 640 px) stapelt jede Zeile (Bild und Name nebeneinander, die Aufsätze darunter), nichts scrollt
  seitlich. `pdf` (neu, `league_rule_facts.PDF`): wie `text`, nur diese Tabelle mit Bild (`pdf_service._rules_gear_table`: erkannt am Kopf
  Bild · Waffe · Aufsätze, Bild verkleinert eingebettet, Zeilen je Slot über U+2028, Kopf der Klasse über die ganze Breite); jede andere
  Tabelle und jede ältere Fassung bleibt im PDF wie bisher. `text` (Vergleich, „Regelwerk muss freigegeben werden“, Markierung im PDF):
  ohne Bildspalte, Slots mit „·“ getrennt.

**Rechte und Routen** (Protokoll je Änderung, ohne Werte aus der Anfrage):

| Route | Recht | Zweck |
| --- | --- | --- |
| `GET /api/games/{id}/equipment` | Bereich `tournaments` (wie Maps) | Spiel mit Modi, Kategorien, Einträge mit `in_lists`, `limit`, `suggested_categories` |
| `PUT /api/games/{id}/equipment/categories` | ebenso | `{categories: [{key?, label, role}]}`; Protokoll `game.equipment.categories` |
| `PUT /api/games/{id}/equipment/categories/{key}/subcategories` (#2287) | ebenso | `{subcategories: [{key?, label, icon_url?}]}` – anlegen, umbenennen, ordnen, entfernen; Protokoll `game.equipment.subcategories` |
| `POST /api/games/{id}/equipment/move` (#2287) | ebenso | `{item_ids, subcategory}` (`null` = ohne); Protokoll `game.equipment.move` |
| `POST`, `PATCH`, `DELETE /api/games/{id}/equipment[/{item}]` | ebenso | Eintrag anlegen, ändern (auch `status`), löschen; `game.equipment.create/.update/.delete` |
| `GET …/equipment/import-sources[/{source}]`, `POST …/equipment/import` | ebenso | aus anderer Spielversion; `game.equipment.import` |
| `GET /api/admin/leagues/seasons/{id}/loadout-bans` | jede Zuständigkeit der Liga | Spiel, Kategorien, Bibliothek (aktiv und inaktiv), geltende Version mit `stale` und `outdated_item_ids`, Versionen, Stand im Regelwerk |
| `PUT …/loadout-bans` | `season` | neue Version; Antwort mit `staffeln_to_sync`; `league.season.loadout_bans.save` |
| `DELETE …/loadout-bans` | `season` | entfernen (Version mit `cleared`); `league.season.loadout_bans.clear` |
| `GET …/loadout-bans/compare?base=<Nr>&target=<Nr>` | jede Zuständigkeit der Liga | `{base, target, added[], removed[], changed[], same}` je Zeile (`kind`, `item_id`) |

**Öffentlich** nur, was die Season zeigt: `GET /api/leagues/{liga}/{season}` trägt `loadout_bans` (Lesevertrag `{id, version, saved_at,
entries[]}` ohne `note` und Autor, `null` ohne Liste), die Regelseite den Baustein. Die Matchseite eines Staffel-Spiels trägt im Block
`league` dieselbe Form als `loadout_bans` (die Liste, die für dieses Spiel gilt, #2287). Die Bibliothek selbst ist nie öffentlich.

**Datenschutz:** Alle drei Sammlungen sind Vereinsinhalt (`personal_data.CLUB_CONTENT`), nur die Kennung, wer angelegt oder gespeichert
hat. Bilder: `game_equipment.image_url` und `.image_history`, `loadout_bans.entries.image_url`, `.entries.attachments.image_url` und
`.entries.items.image_url` (#2287) sowie das Symbol einer Unterkategorie (`game_equipment_categories.categories.subcategories.icon_url`)
stehen in den Verwendungsstellen der Mediathek (`media_audit`); die Kontolöschung behält sie, solange sie dort stehen. Jede Version einer
Sperrliste ist unveränderlich (`media_audit.FROZEN_COLLECTIONS`): Ein Bild darin lässt sich nicht drehen und nicht löschen (409), Duplikat-
Ersetzen und Bild-Migration schreiben sie nicht um. In der Bibliothek darf sich ein Bild ändern.

**App:** liest nichts davon, Antworten bekommen nur Felder dazu.

### E.1 Tabelle (#1625)

Tabellen-Regeln einer Liga-Staffel: direkter Vergleich mit Mini-Tabelle, Default-Win, beide nicht erschienen, Ausscheiden
(Austritt, Auflösung, Disqualifikation), Punktabzug und Entscheid der Leitung. Das ist der Tiebreaker-Teil von #1559 für
Liga-Staffeln; Swiss, Playoffs und Heimrecht bleiben dort. Rechenkern in `services/competition_standings.py` (`_league_rows`),
Regeln in `services/scoring_rules.py`, Entscheide und „beide nicht erschienen“ in `services/league_table.py`, Routen in
`routes/league_table_routes.py`. **Migration: keine.** Kein Wert eines Titels steht im Code.

**Weiche:** Ohne `scoring_rules` am Turnier rechnet die Tabelle wie bisher (`_round_robin_rows`). Mit `scoring_rules`
(nur Liga-Staffeln, `format` `league` oder `round_robin`) rechnet `_league_rows`; mit den Vorgaben für fehlende Felder
ergibt das genau die alte Reihenfolge (Regressionstest). Gruppen, Swiss, K.-o. und FFA bleiben unverändert. Alle Leser gehen
über `standings_for_structure` bzw. `public_standings`: Turnierseite, Ligaseite (`/api/leagues/…/staffeln/…`), TV, PDF,
App (`/api/tournaments/{id}/standings`), Plätze (`placements_for_structure`) und Discord.

**Neue Felder in `scoring_rules`** (je Season, Liga N überschreibt wie bisher, Übertragen in der Gruppe `before_result`):

| Feld | Werte | Fehlt (alte Seasons) | Vorgabe neuer Liga-Seasons |
| --- | --- | --- | --- |
| `table_tiebreakers` | Liste aus `head_to_head`, `score_diff`, `score_for`, `wins`, `lead_decision` | `score_diff`, `score_for` | `head_to_head`, `score_diff`, `score_for`, `lead_decision` (Nr. 25) |
| `head_to_head_criteria` | Liste aus `points`, `score_diff`, `score_for`, mindestens eines | `points`, `score_diff`, `score_for` | ebenso (Nr. 42) |
| `allow_draws` | bool | `true` | `false` – die Tabelle zeigt keine Spalte „U“; Ergebnis der Leitung, Meldung und App-Bestätigung lehnen einen geteilten Platz mit 422 ab (`match_v2_results.checked_results` → `match_rules.match_allows_draw`). Das gilt für die Serie; ob eine einzelne Map unentschieden enden darf, sagt die Ergebnisregel des Modus (`draw_allowed`, C.3, `league_games.normalize_games`) – beide Prüfungen laufen nacheinander |
| `forfeit_score` | `recorded` \| `best_of` | `recorded` (wie eingetragen) | `best_of`: Sieger bekommt ⌊Best of/2⌋+1 Maps, der andere 0 (BO5 3:0, Nr. 26) |
| `exit_rule` | `half` \| `all_for_opponents` | `half` (50-%-Regel) | `all_for_opponents` (Kommentar 02.11., Nr. 43, Nr. 48) |
| `match_points` | wie bisher | 3/1/0 | 3/0/0 |
| `match_points_mode` (#2312) | `result` \| `maps` | `result` | `result` (die Tiroler Liga stellt auf `maps` um) |

**Punkteart (`match_points_mode`, #2312):** `result` vergibt die Punkte aus `match_points` für Sieg, Remis und
Niederlage (wie bisher). `maps` („Punkte nach gewonnenen Maps“) gibt jeder Seite so viele Punkte, wie sie Maps gewonnen
hat (`score` am Ergebnis, in der Liga-Staffel die gewonnenen Maps aus `games[]`, `league_games.derived_results`): 3:2
ergibt 3 und 2 Punkte, 3:0 ergibt 3 und 0; `match_points` bleibt gespeichert, zählt dann aber nicht. Siege, Remis und
Niederlagen zählt die Tabelle weiter (`won`, `drawn`, `lost`). Bei gerader Länge (Best of 2, 4) zählen auch bei einem
Remis die Maps (2:2 ergibt je 2). Kampflos zählt mit `maps` immer wie `forfeit_score: best_of` (BO5 3:0), auch bei
`recorded` – sonst bekäme der Sieger 0 Punkte. Ebenso ein Spiel, das ein ausgeschiedenes Team mit `all_for_opponents` für
den Gegner zählt. „Beide nicht erschienen“ gibt beiden 0 Punkte. Die Mini-Tabelle des direkten Vergleichs rechnet ihr
Kriterium `points` mit derselben Punkteart, also mit den Maps der Spiele untereinander. Punktabzug wie bisher.
**Vorschlag beim Wechsel:** Die Verwaltung setzt beim Umstellen auf `maps` die Reihenfolge bei Punktgleichheit auf
`wins`, `head_to_head`, `score_diff`, `lead_decision` (mehr gewonnene Spiele → direkter Vergleich → Map-Differenz →
Entscheid der Leitung, `scoring_rules.MAPS_TABLE_TIEBREAKERS`) und `forfeit_score` auf `best_of`; beides bleibt änderbar.
Zurück auf `result` bleibt die Reihenfolge, wie sie ist. **Laufende Seasons:** Unterscheidet sich die Punkteart der
Staffel von der Season, überträgt „Vorgaben auf Staffeln übertragen“ auch nach dem ersten Ergebnis `match_points_mode`,
`table_tiebreakers` und `forfeit_score` in die `scoring_rules` der Staffel (Gruppe `table_points`, nicht bei gesperrten
und nicht bei beendeten Staffeln – `completed`, `results_published`, `archived`, `cancelled`); alles andere an
`scoring_rules` bleibt „vor dem ersten Ergebnis“. Eine abgeschlossene oder archivierte Season (`completed`, `archived`)
bekommt gar nichts davon – ihre Tabellen rechnen weiter mit der alten Punkteart; einen gespeicherten Endstand
(`league_final_tables`) gibt es erst mit F.1. **Liga N (#2318):** Eine Liga N legt bei der Tabelle nur eigene Punkte
(`overrides.scoring_rules.match_points`) über die Regeln der Season (`scoring_rules.division_rules`); direkter Vergleich,
Remis-Regel, kampflos, Ausscheiden und die Punkteart kommen immer von der Season, auch bei älteren Abweichungen mit
vollständigen Regeln. In einer Season mit `maps` gibt es keine eigenen Punkte: Die Verwaltung blendet die Felder aus, der
Server lehnt sie mit 422 ab, eine ältere Abweichung zählt nicht. Altbestand: Hätte eine Liga N vor #2318 vollständige
Regeln gespeichert und schon Ergebnisse, meldete das Regelwerk einmalig „Daten geändert“, und ihre laufenden Staffeln
rechneten weiter mit den alten Regeln. Zum Stand 09.11.2026 gibt es keine Liga N mit eigenen Punkten (Fabian), deshalb
fängt der Code diesen Fall nicht eigens ab. Jede
Umstellung schreibt zusätzlich `league.season.table_points` mit vorher und nachher ins Protokoll. Antworten: Die Staffel
der Ligaseite trägt `table_rules.match_points_mode`, die Season `match_points_mode`; die Tabelle zeigt dann „Punkte =
gewonnene Maps“. Regelwerk: Baustein „Tabelle und Wertung“ und Variable `table.points` beschreiben die Punkteart;
ein Wechsel ändert den Baustein und schlägt damit eine neue Freigabe vor.

Punkte zählen immer zuerst. `points`, `score_diff`, `score_for` und `wins` meinen Punkte, Map-Differenz, gewonnene Maps und Siege.

**Reihenfolge bei Punktgleichheit** – die Kriterien in der Reihenfolge von `table_tiebreakers`:

- Ein Gesamtkriterium (`score_diff`, `score_for`, `wins`) teilt die Gruppe nach dem Wert über alle Spiele.
- `head_to_head`: Mini-Tabelle nur aus den Spielen der Gruppe untereinander (zwei Teams: direkter Vergleich), sortiert nach
  `head_to_head_criteria`. Teilt sie die Gruppe, wird für jede Restgruppe mit mindestens zwei Teams die Mini-Tabelle neu
  gerechnet, nur mit den Spielen der Restgruppe. Teilt sie nicht mehr, geht es mit dem nächsten Kriterium weiter (Gesamtwerte).
  Der direkte Vergleich zählt nur, wenn **alle** Spiele der Gruppe untereinander gespielt sind (Entscheidung des Obmanns,
  03.11.); steht eines noch aus, wird das Kriterium übersprungen und es geht mit dem nächsten weiter. Maßgeblich ist der ganze
  Spielplan der Staffel, auch für die Tabelle des vorigen Spieltags (Bewegung). Annullierte Spiele zählen nicht mit.
- `lead_decision`: steht ein echter Gleichstand nach allen Kriterien, gilt die Reihenfolge der Leitung, wenn sie für genau diese
  Gruppe besteht (siehe unten). Ohne Entscheid teilen sich die Teams den Platz (1, 2, 2, 4), wie bisher.
- Nie entscheidet der Name oder die Reihenfolge der Anmeldung.

**Spiele in der Tabelle** (nur Spiele mit Stand `completed` oder `forfeit`):

| Fall | Erkennung | Wertung |
| --- | --- | --- |
| Kampflos (Default-Win) | Stand `forfeit`, eine Seite mit `forfeit` | Sieg/Niederlage; mit `forfeit_score: best_of` Maps ⌊Best of/2⌋+1 : 0 (Best of am Spiel, sonst am Turnier). Zeile zählt `forfeit_won` bzw. `forfeit_lost` |
| Beide nicht erschienen (Nr. 27) | `double_forfeit: true`, beide Seiten mit `forfeit` | beide verlieren: Niederlagenpunkte, keine Maps, `forfeit_lost` +1; Form „N“ für beide |
| Ausgeschiedenes Team (`exit_rule: all_for_opponents`) | Anmeldung `withdrawn` oder `disqualified` | **jedes** Spiel des Teams, auch gespielte, zählt wie ein Default-Win für den Gegner. Das echte Ergebnis bleibt am Spiel und auf Spielplan und Matchseite sichtbar |
| Zwei ausgeschiedene Teams gegeneinander (Nr. 48) | beide `withdrawn`/`disqualified` | zählt für keinen, auch nicht als gespielt |

**Tabellenende (Nr. 43, nur mit `all_for_opponents`):** Ausgeschiedene stehen unter allen anderen, ohne Rücksicht auf Punkte.
Zuerst Ausgetretene und Aufgelöste, darunter Disqualifizierte; innerhalb jeweils wer später ausschied (`removal.at`) weiter
oben. Eine Auflösung trägt die Leitung als Austritt ein (Grund „Team aufgelöst“). Mit `half` bleibt alles wie bisher
(annulliert oder kampflos verloren, Platz nach Punkten).

**Ausscheiden (`tournament_events.plan_removal`):** Mit `all_for_opponents` gibt es in Staffeln keine Annullierung mehr: alle
offenen Spiele werden kampflos verloren gewertet (wie bisher ab der Hälfte), die gespielten bleiben unverändert am Spiel; den Rest
macht die Tabelle. Modus des Plans `opponents`, Satz „alle Spiele zählen für die Gegner, das Team steht am Tabellenende“.
Andere Formate und Staffeln mit `half` unverändert.

**Punktabzug (geschrieben von E.3):** `tournaments.point_deductions: [{id, registration_id, points > 0, source,
sanction_id, created_at}]` - ohne Grund und ohne Person, beides steht an der Strafe. `point_deductions` und `table_decisions` gibt
`GET /api/tournaments/{id}` und die Turnierliste nur der Leitung der Staffel aus (`league_table.strip_lead_fields`). Die Tabelle zieht die Summe je Anmeldung von den Punkten ab (`deducted_points`), in der
Mini-Tabelle zählt er nicht. Gelesen wird nur mit `scoring_rules`. Geschrieben wird es von der Strafe „Punktabzug“ (E.3, `source: "sanction"`), der Widerruf
entfernt den Eintrag; den Grund zeigt die Tabelle nicht öffentlich.

**Entscheid der Leitung** (`tournaments.table_decisions: [{id, registration_ids, reason, decided_by, decided_at}]`):

- `GET /api/admin/leagues/staffeln/{tid}/table` (jede Zuständigkeit der Liga): Tabelle wie öffentlich, dazu `ties` (Gruppen mit
  geteiltem Platz, die die Leitung ordnen darf), `decisions` (mit `applies`: gilt gerade) und `can_decide`
  (`lead_decision` in den Regeln). Je Gleichstand und Entscheid `own_team` (die Person gehört zu einer Seite) und
  `superadmin`: Die Verwaltung zeigt bei `own_team` ohne Superadmin „Über dein eigenes Team entscheidet eine andere Person.“
  statt der Knöpfe, dem Superadmin das Feld „Grund für die Notausnahme“ (ab fünf Zeichen, geht als `conflict_reason` mit).
  Die Matchseite nimmt dafür ihr `conflict` (`{kind, override}`) – ebenso bei „beide nicht erschienen“.
- `PUT /api/admin/leagues/staffeln/{tid}/table-decision` `{registration_ids, reason, conflict_reason?}` – Zuständigkeit
  `results`. Nur für einen echten Gleichstand: die Menge muss genau einer Gruppe mit geteiltem Platz entsprechen (ein älterer
  Entscheid für dieselbe Menge zählt dabei nicht), sonst 409. Grund mindestens fünf Zeichen. Befangen ist, wer zu einer der
  Seiten gehört (`require_no_side_conflict`, Notausnahme Superadmin mit Grund). Ersetzt einen Entscheid für dieselbe Menge.
  Protokoll `league.table.decision`.
- `DELETE /api/admin/leagues/staffeln/{tid}/table-decision/{decision_id}` `{reason, conflict_reason?}` – `results`,
  Befangenheit wie beim Festlegen (Seiten des Entscheids, Notausnahme `table_decision_remove`), Protokoll
  `league.table.decision.remove`.
- Ein Entscheid gilt nur, solange genau diese Teams nach allen Kriterien gleich stehen. Ändert ein Ergebnis das, gilt er nicht mehr
  (`applies: false`) und bleibt zur Nachvollziehbarkeit stehen.
- Öffentlich trägt die Zeile `tiebreak: "lead_decision"` und `lead_decision: {reason, decided_at}`; die Tabelle zeigt
  „Platz durch Entscheid der Leitung“ mit dem Grund.

**Beide nicht erschienen** (`POST /api/admin/leagues/staffeln/{tid}/matches/{mid}/double-no-show` `{note, conflict_reason?}`,
Zuständigkeit `results`, Befangenheit wie beim Ergebnis): nur in einer Staffel, nur für ein Spiel mit zwei Seiten **vor dem
Spiel** – Stand `pending`, `ready` oder `scheduled`, ohne `started_at`, ohne Meldung (`reports`), ohne gehaltenes Ergebnis
(`pending_result`) und ohne Ergebnis, sonst 409.
Schreibt `status: "forfeit"`, `double_forfeit: true`, `results` beide mit `rank: 2, forfeit: true`, `games: []`, Begründung wie
beim Forfeit (mindestens fünf Zeichen) und je Seite den Eintrag „nicht erschienen“. Protokoll `match.forfeit.double`. Danach
dieselben Folgen wie beim kampflos (`league_table.after_change`): Station und Aufruf frei, Discord-Baum vorgemerkt,
Anzeige-Ereignis, Stand der Wettbewerbsstruktur; beim Neu ansetzen ebenso (ohne Station).
**Neu ansetzen:** `DELETE` auf dieselbe Adresse `{reason, conflict_reason?}` (Befangenheit wie beim Werten, Notausnahme
`double_no_show_undo` im Protokoll) setzt das Spiel zurück (ohne Ergebnis, Stand `scheduled` mit Termin,
sonst `ready`), Protokoll `match.forfeit.double.undo`; den Termin setzt die Leitung danach wie gewohnt.

**Antworten (nur zusätzlich, die App bleibt ohne Build lauffähig):** Jede Zeile einer Staffel-Tabelle trägt dazu `tiebreak`
(`head_to_head`, `score_diff`, `score_for`, `wins`, `lead_decision` oder `null`), `forfeit_won`, `forfeit_lost`,
`deducted_points`, `exit` (`{kind, at}` oder `null`) und `lead_decision`. Die Staffel der Ligaseite trägt `table_rules`
(`allow_draws`, `tiebreakers`, `head_to_head_criteria`, `forfeit_score`, `exit_rule`, `match_points`,
`match_points_mode`).

**Darstellung (Entscheidung 15.10.):** Platz und Zone, kein öffentliches Rating, Hervorhebung in Cyan (Gold bleibt dem
Season-Meister, F.1). Bei Gleichstand ein kleiner Hinweis, was entschied („Direkter Vergleich“, „Map-Differenz“, „Mehr Maps“,
„Mehr Siege“, „Entscheid der Leitung“), „kampflos“ bei Default-Wins, am Tabellenende „Ausgetreten“ bzw. „Disqualifiziert“.

### Darf nicht beschädigt werden

Jedes Paket prüft das per Regressionstest:

- Unveränderliche `map_pools`, `effective_pool`, `map_pools.allowed`.
- Vertrag von `games[]`, Konsens `same_outcome`, App-Bestätigung ohne Maps.
- Dauerplanung an `games.match_modes[]` (`minutes`, `per_game`).
- Gespeicherte Blätter der ausgebauten Team-Liga (`reference_round_results`, #2025).
- Turnierkern und andere Formate, `league_scope.py`, `staffel_guard.py`.

### Abgeschlossen heißt

Datenmodell und API passen zusammen, Rechte greifen, die Oberfläche trägt den ganzen Ablauf, Fehler sind verständlich,
Daten bleiben erhalten. Dazu Tests für Haupt- und Fehlerfälle, gleichzeitige Aktionen, Protokoll, Lauf gegen echtes MongoDB,
Browserlauf mit echter API bei 390 und 1440 px, App kompatibel, Doku und Handbuch aktuell. Mongomock allein reicht nicht.

### D.1 Termine (#2194)

Regelwerk § 7, Entscheidungen Nr. 17, 18 und 28. Logik in `services/league_schedule.py` (Regeln, Verschiebung, Historie, Matchseite),
`services/league_schedule_sweep.py` (Zeit-Job), Routen in `routes/league_schedule_routes.py`. **Migration: keine.** Ohne `schedule_rules`
an der Staffel verhält sich alles wie vorher (Heimrecht sofort, keine Verschiebung, keine Erinnerung). Nur Staffeln tragen die Regeln.

**Einstellung `schedule_rules`** an `league_seasons` und `tournaments` (Staffel), ein Objekt. Neue Seasons bekommen die Vorgabe, ältere
nichts. Gepflegt unter `GET|PUT /api/admin/leagues/seasons/{id}/schedule-rules` (Zuständigkeit `season`), das Speichern schreibt sofort
auf alle nicht gesperrten Staffeln der Season (eigene Gruppe `schedule` beim Übertragen, wie `running` auch nach dem Start, `staffel_fields` beim Anlegen). Protokoll
`league.season.schedule_rules` mit altem und neuem Wert.

| Feld | Typ | Vorgabe | Bedeutung |
| --- | --- | --- | --- |
| `home_rule` | bool | `true` | Nr. 17: unbeantworteter Vorschlag des Heimteams gilt nach der Frist, wenn er in der Spielwoche liegt |
| `home_rule_hours` | int 1–336 | 72 | Frist ab dem Vorschlag, Sperrzeiten zählen nicht (`response_deadline`) |
| `reschedule_notice_hours` | int 0–336 | 24 | Nr. 18: Antrag spätestens so viele Stunden vor dem geltenden Termin |
| `reschedule_max` | int 0–10 | 2 | Verschiebungen je Spiel durch beide Teams, 0 = nur die Leitung |
| `reschedule_same_week` | bool | `true` | Der neue Termin liegt in der Spielwoche des Spiels |
| `result_reminder_hours` | int 1–336 | 24 | Nr. 28: so lange nach dem Termin ohne Meldung geht die Erinnerung an beide Seiten |
| `result_overdue_hours` | int 1–720 | 48 | danach ist das Spiel bei der Leitung „überfällig“; nie kleiner als die Erinnerung |

**Fester Termin:** Ein Termin steht fest, wenn das Spiel `scheduled_at` hat und `schedule_source` `accepted` (Einigung, 72-h-Regel,
Verschiebung) oder `manual` (Leitung) ist. Davor gilt die Ersteinigung über Terminvorschläge wie bisher (der Standardtermin ist kein
fester Termin). Steht er fest, nimmt eine Staffel mit Regeln keinen neuen Vorschlag, keinen Gegenvorschlag und keine Annahme mehr an
(409 „Der Termin steht fest – für einen anderen Termin bitte eine Verschiebung beantragen.“); `can_propose_schedule` ist dann `false`.
Ablehnen und Zurückziehen gehen weiter. Wird ein Vorschlag angenommen, schließen die übrigen offenen dieses Spiels mit `declined`
(`decision_rule: "agreed_elsewhere"`).

**Mehrere Termine auf einmal (#2325):** `POST /api/matches/{id}/schedule-proposals/group` mit `{scheduled_ats: [1–3], note}` legt
je Termin einen eigenen Vorschlag an, alle mit derselben `group_id`, Notiz und `created_at`. Geprüft wird jeder Termin einzeln
(Zukunft, Sperrzeit, doppelt); bei einem Fehler 422 mit `detail.errors[{index, detail}]`, gespeichert wird dann keiner. Ein Termin
außerhalb der Spielwoche (Staffel mit Terminregeln) ist kein Fehler – wie beim einzelnen Vorschlag –, sondern ein Hinweis in
`hints[{index, detail}]` (er zählt nicht für die 72-h-Regel). Das Spiel bekommt `schedule_status`/Frist erst, wenn alles gespeichert
ist; bricht es ab, wird zurückgebaut. Doppelt gesendet (genau dieselben offenen Termine und Notiz): dieselbe Gruppe mit
`idempotent_replay`. Die Gegenseite bekommt eine Nachricht (`dedupe_key` `match-schedule-group:<gruppe>:proposed`).
`POST …/schedule-proposals/{id}/group-decision` mit `decline`, `withdraw` oder `counter` (+ `scheduled_ats`) gilt für alle offenen
der Gruppe; ein Gegenvorschlag ist wieder eine Gruppe mit `parent_proposal_id` und `parent_group_id` (nur schon angebotene Termine:
422). Angenommen wird ein Termin über `/decision` – die übrigen der Gruppe schließen dann auch ohne Terminregeln mit
`agreed_elsewhere`; ein Gegenvorschlag über `/decision` (App) schließt sie mit `countered`. Einzeln ablehnen über `/decision` lässt
die übrigen offen. Der einzelne Vorschlag (`POST …/schedule-proposals`) bleibt für App und ältere Seiten; 72-h-Regel und
`after_agreement` lesen die Vorschläge weiter einzeln.

**72-h-Regel (Nr. 17)** im Fristen-Job (`match_deadline_sweep.sweep` ruft `league_schedule_sweep.sweep`): Ein offener Vorschlag der
Heimseite (`slots[0]`) gilt, wenn `home_rule` an ist, die Frist ab `created_at` abgelaufen ist, der Termin in der Spielwoche liegt,
nicht in einer Sperrzeit, noch in der Zukunft ist, und das Spiel noch keinen festen Termin hat und nicht begonnen ist. Dann:
Vorschlag `accepted` mit `decision_rule: "home_rule"`, Spiel `scheduled_at`, `schedule_source: "accepted"`, `schedule_status: "accepted"`,
Historie `home_rule`, Nachricht an die Verantwortlichen beider Seiten (Art `match_schedule`, `meta.reason` `schedule_home_rule`,
Schlüssel `schedule-home-rule:<vorschlag>`). Sonst gilt der Standardtermin. Mit Regeln zählt ein offener Heimvorschlag im Spieltag-Lauf
nicht mehr sofort (`resolve_matchday_time` ohne Zweig „home“); ohne Regeln bleibt es beim Heimrecht wie bisher. Idempotent: geschrieben
wird nur, solange der Vorschlag `pending` ist, unter der Turniersperre.

**Verschiebung (Nr. 18)** – eigene Art am Spiel, getrennt von `match_schedule_proposals`:

| Feld an `matches_v2` | Inhalt |
| --- | --- |
| `reschedule_requests[]` | `{id, status, from_at, to_at, reason, requested_by, requested_registration_id, requested_at, approvals[{registration_id, user_id, at}], decided_by, decided_registration_id, decided_at, decision_note}` |
| `status` je Antrag | `pending`, `accepted`, `declined`, `withdrawn`, `expired` (alter Termin vorbei), `superseded` (Termin anders gesetzt) |
| `reschedule_count` | angenommene Verschiebungen der Teams |
| `schedule_history[]` | `{id, at, kind, by, registration_id, from, to, reason, request_id}`, höchstens 50, neueste zuletzt |

Arten der Historie: `agreement` (Einigung), `home_rule` (72-h-Regel), `default` (Standardtermin), `reschedule` (Verschiebung), `lead`
(Leitung). Beide Felder und `result_reminded_at`, `result_overdue_at` sind intern (`match_public_view.INTERNAL_KEYS`); die Matchseite gibt sie
mit Namen im Block `schedule_block` an Beteiligte und Leitung.

| Route | Wer | Prüfung |
| --- | --- | --- |
| `POST /api/matches/{id}/reschedule` `{scheduled_at, reason}` | Captain oder Vertreter einer Seite | Staffel mit Regeln, fester Termin, nicht begonnen, kein offener Antrag, `reschedule_count < reschedule_max`, jetzt ≤ Termin − `reschedule_notice_hours`, neuer Termin in der Zukunft (5 Minuten), nicht in einer Sperrzeit, anders als der alte, bei `reschedule_same_week` in der Spielwoche, Grund 5–500 Zeichen |
| `POST /api/matches/{id}/reschedule/{rid}/decision` `{action, note?}` | `accept`, `decline`: Captain oder Vertreter der **anderen** Seite; `withdraw`: die beantragende Seite | Antrag offen, Termin unverändert seit dem Antrag (sonst `superseded`, 409), alter Termin noch nicht erreicht (sonst `expired`, 409), beim Annehmen Grenze und Sperrzeit noch einmal |

Jede Grenze antwortet 409 mit deutschem Satz; was darüber geht, sagt der Satz: „Das entscheidet die Liga-Leitung – bitte im Matchchat
@leitung schreiben.“ Annehmen setzt `scheduled_at`, `schedule_source: "accepted"`, erhöht `reschedule_count` mit Bedingung auf den alten
Termin und den Zähler, schreibt Historie `reschedule` mit Grund und beiden Zustimmungen. Gleichzeitige Anträge oder Annahmen: Turniersperre
plus Bedingung im Schreiben, die zweite Anfrage bekommt 409. Nachrichten an die andere Seite (Art `match_schedule`, `meta.reason`
`reschedule_requested|accepted|declined|withdrawn`, Schlüssel `match-reschedule:<antrag>:<schritt>`). Protokoll `match.reschedule.request`,
`.accept`, `.decline`, `.withdraw` mit Grund, ohne Personen außer `actor_id`.

**Leitung:** Alles darüber (später, öfter, wochenübergreifend) setzt die Leitung über `PATCH /api/matches/{id}` (`matches`, Befangenheit wie
Nr. 62, Superadmin-Notausnahme mit `conflict_reason`). Neu ist das freiwillige Feld `schedule_reason` (≤ 500): Es steht in der Historie
(`lead`) und im Protokoll `match.plan.change`. Ein neuer Termin der Leitung beendet offene Anträge (`superseded`) und hebt `result_reminded_at`
und `result_overdue_at` auf. Die Matchseite bietet der Leitung dafür ein eigenes Feld mit Grund (`schedule_block.can_lead_set`).

**Überfällig (Nr. 28)** im selben Job: Ein Spiel einer Staffel mit Regeln, beide Seiten fest, Termin vorbei, ohne Meldung und ohne Ergebnis
(Status `ready` oder `scheduled`): nach `result_reminder_hours` einmal `result_reminded_at` und Nachricht an die Verantwortlichen beider Seiten
(`meta.reason` `result_missing_reminder`, Schlüssel `result-reminder:<spiel>:<termin>`), nach `result_overdue_hours` `result_overdue_at`,
Nachricht an die Liga-Leitung (`matches`, `results`; Art `match_attention`, `meta.reason` `result_overdue`) und Protokoll
`match.result.overdue`. In einer Sperrzeit läuft nichts. Erledigt ist der Fall mit Ergebnis, Wertung oder neuem Termin der Leitung.
Für F.1: `league_schedule.open_overdue(db, season_id)` liefert die offenen Fälle einer Season; ohne Entscheidung darüber kein Saisonabschluss.

**Matchseite** `schedule_block` (nur Staffeln mit Regeln, nur Beteiligte und Leitung, sonst `null`): `rules`, `fixed`, `source`,
`scheduled_at`, `window {start, end}`, `remaining`, `request_until`, `can_request`, `request_hint` (warum nicht), `requests[]` mit Namen und
`can_answer`/`can_withdraw`, `history[]` mit Namen, `home_rule_at` (wann ein offener Heimvorschlag gilt), `can_lead_set`, `own_registration_id`.

**Datenschutz:** Anträge und Historie stehen nur in `matches_v2` (keine eigene Sammlung). Auskunft `league_schedule` (`league_schedule.export_snapshot`): je Spiel die eigenen Anträge mit Grund, als Seite entschiedene nur mit der eigenen Antwort, als Leitung nur Vorgang, Stand und Zeit; Historie ebenso, Einträge der Leitung nur Art und Zeit. Kontolöschung (`league_schedule.scrub_person`): `requested_by`, `decided_by`, `approvals[].user_id`, `schedule_history[].by` und `.requested_by` werden `null`, Termin und Grund bleiben.

**Aufgaben:** `me.actions[]` `type: "match_reschedule"` („Verschiebung beantworten“, `target_type: "match"`) für die andere Seite eines offenen
Antrags. **Mein Dienst** (`/api/users/me/duty`): `overdue_matches[]` für Liga-Leitung mit `matches` oder `results` (Spiel, Staffel, Termin,
seit wann) und `ended_live[]` (siehe unten).

**Turnier nach dem Ende noch „Live“ (für alle Turniere):** Der Fristen-Job hält am Turnier `running_past_end` (bool) aktuell: `true`, solange
der Stand `live` ist, das Ende vorbei und noch offene Spiele da sind; sonst fällt das Feld weg. `derive_public_phase` zeigt dann weiter
„Läuft“ (Karte, Band, Detailseite), ohne eigene Abfrage. Sind alle Spiele fertig, zeigt die Seite „Beendet“, der Stand bleibt `live`: Die
Leitung sieht in Mein Dienst (`ended_live[]`: `{id, title, end_date, open_matches, admin_url, league}`) und in der Turnierliste den Hinweis
„Läuft laut Stand noch, Ende war am … – beenden?“ mit Weg in die Verwaltung. Umgestellt wird nie automatisch. Turnierleitung sieht Turniere
ohne Liga, Liga-Leitung mit `manage` die Staffeln ihrer Ligen.

**Wege des Servers in die Verwaltung (#2262, Paket D):** `staffel_guard.tournament_admin_path(t, anchor=, tab=)` führt eine Staffel auf
`/admin/leagues/staffeln/<id>` (mit Sprungmarke), ein Turnier auf `/admin/tournaments/<id>` (mit `?tab=`). Genutzt von Mein Dienst
(Helfer-Einsatz → `#helfer`; eine Staffel-Zeile nur mit Lese-Recht in ihrer Liga, `league_permissions.can(user, READ, league_id)`,
Fabian 18.11.), `ended_live` und Admin → Strafen (Kampflos → `#spiele`). `has_staff_assignment` im Profil zählt alte Einsätze in Staffeln nicht
(`auth._tournament_assignment_outside_staffeln`). `league_links` trägt für die Verwaltung
zusätzlich `league_id` (Brotkrumen). Die Startseite der Verwaltung (`GET /api/admin/dashboard`) zählt `open_disputes`,
`active_tournaments`, `registration_open`, `total_tournaments` sowie in `daily_tasks` `reported_results` und `schedule_deadlines` ohne
Staffeln (`daily_center.count_without_staffeln`, eine Aggregation je Turnier); für den Bereich Ligen kommt
`league_disputes: {count, season_id}` dazu (`season_id` nur, wenn alle in einer Season liegen). `GET /api/admin/feedback/overview` lässt
Staffeln weg. Die TV-Antwort `GET /api/tournaments/{id}/bracket/display` trägt `staffel: true|false` für die Liga-Wörter am TV.

### D.2 Check-in und Start (#1652)

Regelwerk § 8 (Nr. 19, 40, 46; § 8.4 und 8.5) und die Regelwerks-Sperre des Obmanns vom 03.11. Logik in `services/checkin_rules.py`
(Blatt-Modul ohne Datenbank: Regeln, Fenster, Stand, Vorschlag – lesen `league_service`, `match_deadlines` und der Regelwerk-Baustein) und
`services/match_flow.py` (Check-in, Start, Matchseite, Aufgaben, Datenschutz), `services/league_checkin_sweep.py` (Zeit-Job: Erinnerungen),
Routen in `routes/league_checkin_routes.py`. **Migration: keine.** Ohne `checkin_rules` an der Staffel verhält sich alles wie vorher: kein Check-in, kein
Vorschlag „nicht erschienen“, `started_at` setzt online niemand. Andere Formate, die App und der TV bleiben unverändert.

**Einstellung `checkin_rules`** an `league_seasons` und `tournaments` (Staffel), ein Objekt. Gepflegt unter
`GET|PUT /api/admin/leagues/seasons/{id}/checkin-rules` (Zuständigkeit `season`); das Speichern schreibt sofort auf alle nicht gesperrten
Staffeln der Season (eigene Gruppe `checkin` beim Übertragen, wirkt wie `schedule`; `staffel_fields` beim Anlegen). Neue Seasons bekommen die
Vorgabe, ältere nichts, bis die Leitung einmal speichert. Protokoll `league.season.checkin_rules` mit altem und neuem Wert.

| Feld | Typ | Vorgabe | Bedeutung |
| --- | --- | --- | --- |
| `opens_minutes_before` | int 1–240 | 15 | Nr. 19: der Check-in öffnet so viele Minuten vor dem Termin |
| `closes_minutes_after` | int 0–240 | 15 | und schließt so viele Minuten nach dem Termin |
| `min_present` | int 1–50 | 3 | Nr. 46: mindestens so viele berechtigte Anwesende je Seite. Vorgabe einer neuen Season: `lineup_min_players` (Teilnehmerliste), sonst Teamgröße − 1, mindestens 1 |
| `remind_minutes_before_close` | int 0–60 | 5 | zweite Erinnerung an Seiten ohne Check-in, so viele Minuten vor Schluss; 0 = keine |
| `open_points_remind_hours` | int 0–168 | 48 | #2313: so viele Stunden vor dem ersten Spiel erinnert der Job an fehlende Angaben (B.3); 0 = keine. Ohne Regeln gilt 48 |

**Fenster** (`match_flow.window_of`): nur mit `scheduled_at`; öffnet `scheduled_at − opens_minutes_before`, schließt
`scheduled_at + closes_minutes_after`. „Verlängern“ der Leitung (`no_show_extended_until`, bestehender Knopf) schiebt das Ende. Gerechnet wird
in UTC, Wiener Zeit steht nur in Texten; die Sommerzeit ändert am Fenster nichts.

**`matches_v2.flow`** (optional; nur Staffeln mit Regeln schreiben es, intern wie `lineups`):

| Feld | Inhalt |
| --- | --- |
| `checkin.<registration_id>` | `{at, updated_at, user_id, present: [user_id], via: "side" \| "lead", by, reason, rule_version_id, for_at, rev}` – wer wann für die Seite eingecheckt hat, die Anwesenden, bei der Leitung Person und Grund, die Regelfassung von damals, der Termin und die Termin-Revision, für die der Check-in gilt |
| `schedule_rev` | ganze Zahl, Vorgabe 0 (Altbestand ohne Feld zählt als 0): die **Termin-Revision** (Codex zu D.3, #1618). Jeder Weg zu einem neuen Termin erhöht sie um eins (`checkin_rules.new_time_change` liefert `$inc` und `$unset` zusammen): Einigung, Verschiebung, 72-h-Regel, Leitung (`PATCH`), Standardtermin des Spieltag-Plans, Stationsplan und „Neu ansetzen“ (E.1, derselbe Termin). Check-ins (`rev`), `ready_rev` und das Veto (`flow.veto.rev`) zählen nur mit `for_at` **und** `rev` des geltenden Standes – Termin A → B → wieder A ist nicht derselbe Termin |
| `ready_at`, `ready_for`, `ready_rev` | ISO, einmal je Termin und Revision gesetzt, sobald beide Seiten eingecheckt sind (Nr. 40); `ready_for`/`ready_rev` = Termin und Revision, für die es galt |
| `start` | `{at, by, registration_id, via: "side" \| "lead"}` – der festgehaltene Beginn; zugleich `started_at` und `status: "in_progress"` am Spiel |
| `notices` | `{open: <Termin>, closing: <Termin>}` – welche Erinnerung für welchen Termin schon ging |

**Stand** (`match_flow.state(match, tournament, now)`, abgeleitet, kein neuer globaler `status`): `none` (keine Regeln, kein Termin, keine zwei
Seiten), `waiting` (Termin da, Fenster noch zu), `open` (Fenster offen, mindestens eine Seite fehlt), `closed` (Fenster zu, eine Seite fehlt –
Fall bei der Leitung), `veto` (beide da, Veto offen – Haken `match_flow.veto_pending`, heute immer `False`, D.3 ersetzt ihn), `ready` (beide
da, spielbereit – Map 1 darf sofort beginnen, auch vor dem Termin), `running` (`started_at`), `finished` (entschieden, abgesagt). Der Start
schreibt wie der Stationsstart `in_progress` – App und TV zeigen „Läuft“ aus `status` und `started_at` wie bisher.

**Check-in** `POST /api/matches/{id}/checkin` `{present: [user_id], registration_id?, reason?, conflict_reason?}`:

- Für die eigene Seite: Captain oder Vertreter, ohne beide die Hauptteam-Leitung (`acting_registration`). Die Liga-Leitung mit „Spiele betreuen“
  (`matches`) trägt im Notfall für eine Seite ein (`registration_id`, `reason` mindestens fünf Zeichen), auch nach Fensterende, solange nichts
  begonnen und nichts gemeldet ist; Befangenheit wie B.1 (403, Superadmin mit `conflict_reason`), Protokoll `match.checkin.lead`.
- Prüfungen mit deutschem Satz: Staffel mit Regeln und zwei Seiten (409), nicht begonnen und keine Meldung (409), Fenster offen – „Der Check-in
  öffnet erst um …“ bzw. „Der Check-in ist seit … geschlossen – das entscheidet die Liga-Leitung“ (409, nur Seiten); Anwesende: nur Kader,
  jede Person einmal, mindestens `min_present`, nur spielberechtigt (`league_eligibility.check_participants`, Grund im Klartext, 422).
  Hier greift die Sperre für fehlende Angaben (B.3, #2313): Die Anmeldung ließ sie durch, eingecheckt wird nur, wer `ok` ist. Trägt die Person die Angabe nach,
  geht der Check-in sofort, ohne Zutun der Leitung. Auch die Leitung trägt niemanden ein, der nicht spielberechtigt ist.
- **Regelwerks-Sperre:** Hat das Co-Team der Seite der geforderten Fassung (B.2, `requires_consent`) nicht zugestimmt, gibt es keinen Check-in
  – auch nicht durch die Leitung (Entscheidung Nr. 86): 409 „Das Regelwerk hat sich geändert – bitte erst zustimmen.“ mit dem Weg zur Fassung
  (`rules_url`). Die Matchseite zeigt denselben Satz vor dem Klick.
- **Ergänzen bis Fensterende:** ein erneuter Aufruf derselben Seite ersetzt die Liste (`updated_at`), `at` bleibt; dieselbe Liste antwortet
  `idempotent_replay`. Nach Fensterende ergänzt nur die Leitung.
- Geschrieben wird unter der Turniersperre (`_serialized_match_write`) mit Bedingung auf den gelesenen Stand der Seite, `started_at` und `status`;
  gleichzeitige Klicks beider Seiten gehen beide durch, `ready_at` setzt genau einmal je Termin (Bedingung „beide da und `ready_for` ≠ Termin“). Ein zweiter
  gleichzeitiger Klick derselben Seite bekommt 409 „Gerade hat sich am Check-in etwas geändert – bitte neu laden.“
- Protokoll `match.checkin` (`registration_id`, `count`, `via`, `rule_version_id`, bei der Leitung `reason`). Nachrichten (Art `match_schedule`,
  Thema Match-Erinnerungen): an die Verantwortlichen der Gegenseite „… ist eingecheckt“ (`meta.reason` `checkin_side`, Schlüssel
  `checkin-side:<spiel>:<seite>:<at>`), sobald beide da sind an beide Seiten „Beide Seiten eingecheckt – ihr könnt starten“ (`checkin_ready`,
  `checkin-ready:<spiel>:<ready_at>`).

**Start** `POST /api/matches/{id}/checkin/start` (ohne Inhalt, `conflict_reason?` für die Leitung): Captain oder Vertreter einer Seite oder die
Leitung mit `matches` (Befangenheit wie oben). Nur im Stand `ready`; die Regelwerks-Sperre gilt für beide Seiten (409 nennt die Seite, die noch
zustimmen muss – ändert sich das Regelwerk zwischen Check-in und Start, hält das den Start auf). Setzt `started_at`, `status: "in_progress"` und
`flow.start` mit Bedingung `started_at: null`; der zweite Klick antwortet `idempotent_replay`. Protokoll `match.checkin.start`, Nachricht
„Match startet jetzt“ an die Verantwortlichen beider Seiten (`checkin_started`, `checkin-start:<spiel>:<at>`). Ab hier gelten alle Regeln für
begonnene Spiele (D.1: keine Verschiebung; kein Vorschlag „nicht erschienen“; „Ergebnis fehlt“ wie bisher).

**Erst einchecken, dann melden** (`POST /api/matches/{id}/report`, Web und App; `match_flow.report_refusal`): In einer Staffel mit
Check-in-Regeln nimmt der Server eine Meldung der Captains erst an, wenn beide Seiten für den aktuellen Termin eingecheckt sind – sonst 409
„Melden geht erst, wenn beide Seiten für diesen Termin eingecheckt sind – eure Seite / <Gegenseite> hat noch nicht eingecheckt.“ (ohne
Termin: „… der Check-in öffnet erst mit dem Termin“). Die Regelwerks-Sperre gilt dabei wie beim Start (409 nennt die Seite). Die Matchseite
liefert denselben Satz als `report_hint` und zeigt ihn statt des Meldeformulars; die App bekommt ihn als Antwort auf die Meldung. Frei
bleiben: ein begonnenes Spiel (`started_at` oder Stand „läuft“), die Bestätigung der Gegenseite (es liegt schon eine Meldung vor), die
Leitung über `/result`, andere Formate und Seasons ohne Check-in. Fehlt nur der Start-Klick, setzt die erste gültige Meldung den Start
einmal nach (`match_flow.start_by_report`: `started_at`, `status: "in_progress"`, `flow.start.via: "report"`, Protokoll
`match.checkin.start`, keine Nachricht).

**Nach Ablauf (§ 8.4, 8.5 – kein automatischer Nichtantritt):** Der Fristen-Job (`match_deadline_sweep`, Regel `check_in` in
`match_deadlines.no_show_deadline`) legt nach Fensterende genau einen Vorschlag an das Spiel: `no_show_proposal`
`{rule: "check_in", minutes, due_at, registration_ids, missing_registration_ids}`, Protokoll `match.no_show.proposed`, Nachricht „Nicht
erschienen?“ an die Liga-Leitung mit `results` oder `disputes` (Art `match_attention`, `no-show:<vorschlag>`), Eintrag in Mein Dienst
(`checkin_proposals[]`) und Karte in der Leitungsansicht (Teilnehmer = fehlende Seiten). Eine Wertung schreibt nie der Job. Die Leitung
entscheidet wie bisher über `POST /api/tournaments/{tid}/lead/no-show/{match}`: `confirm` wertet kampflos über den Forfeit-Weg (Notiz „Nicht
erschienen – Check-in bis … nicht erfolgt“, Teamstrafe wie bei jedem Kampflos), `extend` verlängert das Fenster und nimmt den Vorschlag zurück
(nach Ablauf kommt er neu). Mit Check-in-Regeln geht `confirm` nur mit diesem Vorschlag (die Ausnahme „ohne Vorschlag werten“ aus #2201 gilt
nur für Staffeln ohne Check-in), nur für eine Seite aus `missing_registration_ids` (sonst 422) und nur, solange `due_at` zum Fenster des
aktuellen Termins passt (sonst 409 – auch wenn der Job den alten Vorschlag noch nicht weggeräumt hat); `extend` prüft den Vorschlag genauso
(aus einem alten Vorschlag entsteht keine Verlängerung für den neuen Termin). Jeder neue Termin (Einigung, Verschiebung, 72-h-Regel,
Leitung, Standardtermin des Spieltag-Plans, Stationsplan – alle über `checkin_rules.new_time_unset`; „Neu ansetzen“ setzt das Feld leer)
löscht `no_show_extended_until`: Das neue Fenster endet mit seiner eigenen Regel, nicht mit der alten Verlängerung. Trägt die Leitung die fehlende Seite nach, räumt der Job den Vorschlag ab (`match.no_show.cleared`, Grund
`checked_in`). Ein begonnenes Spiel (`started_at`) oder eins mit Meldung bekommt nie einen Vorschlag (laufendes BO5 ist kein Nichtantritt).
Alte Vorschläge ohne Regel `check_in` räumt der Job wie seit #2201 ab.

**Neuer Termin, „Beide nicht erschienen“ (E.1):** Jeder Check-in trägt den Termin, für den er galt (`for_at`); setzt die Leitung einen
anderen Termin (`PATCH`, auch nach „Neu ansetzen“), zählen die alten Check-ins nicht mehr, beide Seiten checken für den neuen Termin neu ein,
„beide da“ gilt wieder einmal (`ready_for`). Ein offener Vorschlag aus dem alten Fenster zeigt keine Karte mehr (die Karte prüft das Fenster
live) und fällt im nächsten Lauf weg (`match.no_show.cleared`, Grund `rescheduled`); nach dem neuen Fenster kommt er neu. Fehlen beide Seiten,
nennt der Vorschlag beide; die Leitung wertet dann über „Beide nicht erschienen“ (E.1, Nr. 27) oder trägt nach. Eine Wertung „beide nicht
erschienen“ oder „kampflos“ beendet den Stand (`finished`); nach „Neu ansetzen“ ist das Spiel wieder offen, die Check-ins gelten erst mit dem
neuen Termin.

**Erinnerungen** (`league_checkin_sweep.sweep`, im Fristen-Job mit denselben laufenden Turnieren): bei Öffnung des Fensters „Check-in offen“ an
die Verantwortlichen beider Seiten, die noch nicht eingecheckt sind (Art `match_call` – Push mit Vibration wie „Du bist dran“, Schlüssel
`checkin-open:<spiel>:<termin>`), `remind_minutes_before_close` Minuten vor Schluss „Noch … Minuten“ an Seiten ohne Check-in
(`checkin-closing:<spiel>:<termin>`). Merker `flow.notices` je Termin: ein neuer Termin erinnert neu, ein zweiter Lauf findet nichts mehr.
In einer Sperrzeit läuft nichts.

**Matchseite** `checkin` (nur Staffeln mit Regeln, nur Beteiligte und Leitung, sonst `null`): `rules`, `state`, `scheduled_at`, `window
{opens_at, closes_at}`, `ready_at`, `started_at`, `sides[]` je Seite `{registration_id, name, own, checked_in, at, via, present: [{id, name}],
present_count, consent_open, rules_url, lead_reason}` (die Anwesenden sehen beide Seiten mit Namen und die Leitung, wie Aufstellungen –
Entscheidung Nr. 85; einen Eignungsgrund sieht nur die eigene Seite), `own_registration_id`, `can_checkin`, `checkin_hint` (warum nicht), `roster[]` der eigenen Seite
`{id, name, blocked}` (Grund im Klartext, nicht wählbar), `eligible_count` (spielberechtigt im eigenen Kader; unter `min_present`: `can_checkin` falsch,
`checkin_hint` „Nur 2 Spieler aus eurem Kader dürfen gerade spielen, mindestens 3 müssen anwesend sein …“, #2313), `me` (nur wer selbst in einem Kader des
Spiels steht und nicht spielberechtigt ist: `{reason, fix_url}`, `fix_url` ins eigene Profil bei behebbarem Stand, sonst `null`; sonst `me: null`),
`min_present`, `can_start`, `start_hint`, `proposal` (`{due_at, missing: [name]}` oder
`null`), `lead {can_enter, conflict, rosters: {registration_id: [{id, name, blocked}]}}` für die Leitung.

**Aufgabe** `me.actions[]` `type: "match_checkin"` („Jetzt einchecken“, `target_type: "match"`) für die Verantwortlichen einer Seite ohne
Check-in, solange das Fenster offen ist; ältere Apps öffnen damit die Matchseite, eingecheckt wird im Web.

**Datenschutz:** `flow` ist intern (`match_public_view.INTERNAL_KEYS`), die Matchseite gibt die Namen im Block `checkin`. Auskunft
`league_checkin` (`match_flow.export_snapshot`): je Spiel der eigene Check-in (Zeit, Anzahl, Grund als Leitung nur Vorgang und Zeit), die eigene
Anwesenheit, der eigene Start. Kontolöschung (`match_flow.scrub_person`): `user_id`, `by` und `start.by` werden `null`; Anwesenheitslisten
bleiben wie Aufstellungen (Sportdaten, das Konto heißt dort „Gelöschter User“).

**Rechte** (Ergänzung der Matrix in B.1):

| Route | Liga-Recht | Befangenheit | Helfer |
| --- | --- | --- | --- |
| `GET …/seasons/{id}/checkin-rules` | jede Zuständigkeit der Liga | – | – |
| `PUT …/seasons/{id}/checkin-rules` | `season` | – | – |
| Spiel: `POST /checkin` mit `registration_id` (für eine Seite), `POST /checkin/start` als Leitung | `matches`; Beteiligte als Captain oder Vertreter wie jede Seite | ja (Notausnahme `conflict_reason`) | – |

**Regelwerk:** Baustein `[[baustein:checkin]]` (`league_rule_blocks`) nennt Fenster und Mindestzahl der Season im Text; eingefroren beim
Veröffentlichen wie jeder Baustein. Der dynamische Umbau des Regelwerks ist #2269.

**Audit-Aktionen neu:** `match.checkin`, `match.checkin.lead`, `match.checkin.start`, `league.season.checkin_rules`.

**Haken für D.3:** `match_flow.veto_pending(match, tournament)` – zwischen `ready_at` und Start. Seit D.3 liefert er `True`, solange in
einer Staffel mit Veto-Vorlage das Veto noch läuft (`checkin_rules.veto_pending` liest `league_veto_rules`); der Start bleibt der Schritt danach.

### D.3 Veto (#1618)

Regelwerk § 6 und Anlage B (Nr. 21, 22, 23, 40, 79; Obmann 04.11.: keine Seitenwahl, Team A = Heim). Nur Liga-Staffeln (Turnier mit
`league_context`), Team gegen Team. Turniere, andere Formate, Map-Voting und Solo bleiben unverändert; ohne Veto-Vorlage an der Season
verhält sich alles wie vorher. Logik in `services/league_veto_rules.py` (Blatt-Modul ohne Datenbank: Vorlage prüfen, Simulation, zulässige
Züge, Zufallswahl, Vorschlag), `services/league_veto.py` (Zustandsautomat am Spiel, Matchseite, Datenschutz), `services/league_veto_sweep.py`
(Zeit-Job), Routen in `routes/league_veto_routes.py`. **Migration: keine.** Das Veto setzt den Check-in (D.2) voraus: Es beginnt, sobald
beide Seiten für den geltenden Termin gültig eingecheckt sind (Nr. 40); Map 1 folgt direkt danach, auch vor oder nach dem Termin – die
Verspätung zählt nur beim Check-in.

**Einstellung `veto_rules`** an `league_seasons` und `tournaments` (Staffel), ein Objekt. Gepflegt unter
`GET|PUT /api/admin/leagues/seasons/{id}/veto-rules` (Zuständigkeit `season`, lesen jede Zuständigkeit); das Speichern schreibt sofort auf
die nicht gesperrten, nicht abgeschlossenen Staffeln der Season, **zu denen sie passt** (eigene Gruppe `veto` beim Übertragen;
`staffel_fields` beim Anlegen).

**Nur, wenn es zur Staffel passt (Fabian Nr. 200, #2528):** Eine Staffel bekommt eine Vorlage der Season nur, wenn sie zu **ihrem
eigenen** Best of, ihrer Modusfolge und ihrem Pool passt – dieselbe Prüfung wie beim Check-in (`league_veto_rules.fits_problem` mit den
Werten der Staffel und ihrem Pool aus `map_pools.effective_pool`, wie beim Start des Vetos; `league_veto_fit.staffel_mismatch`). Das gilt
**ohne Ausnahme**, auch für eine Liga N mit eigenem Best of (Fabian 18.11.). Sonst behält sie ihre bisherige Vorlage, und die Antwort
nennt das in `warnings`. Die Sätze sind **zusammengefasst** (`league_veto_fit.warnings_for`, für alle Wege gleich), je Fall einer:
- passt schon zur Season nicht (`template_problems` mit Pool, Best of und Modusfolge der Season): „Die Veto-Vorlage passt noch nicht zur
  Season (siehe Kasten Veto) – die Staffeln behalten ihre bisherige.“
- passt nach dem Übertragen – mit dem Pool der Season (der geht immer mit, auch nach dem ersten Ergebnis; ohne Season-Pool fällt der der
  Staffel vor dem ersten Ergebnis weg) und, ohne Ergebnis, Best of und Modusfolge der Season bzw. ihrer Liga N: ein Satz für alle, „In
  8 Staffeln gilt die neue Veto-Vorlage erst nach „Vorgaben auf Staffeln übertragen“.“, bei einer Staffel mit Namen;
- passt auch dann nicht: je Grund ein Satz mit höchstens drei Namen, „Liga 1 · Staffel A, Liga 1 · Staffel B, Liga 1 · Staffel C und
  2 weitere spielen weiter Best of 5 – dort bleibt die bisherige Veto-Vorlage.“ (bei gleichem Best of „… mit ihrer Modusfolge und ihrem
  Map-Pool …“);
- gerade bearbeitet (Turnier-Sperre belegt): ebenso mit Namen.

Grund: Best of und Modusfolge erreichen die
Staffel nur über „Übertragen“, nach dem ersten Ergebnis gar nicht mehr (Gruppe `before_result`); eine Vorlage für ein anderes Best of
ließe dort jedes weitere Veto `skipped` enden. Das gilt an **einer Stelle** für alle Wege – `league_veto.store_template` (Pool, Map
entfernen, Pool entfernen, Serie, „Veto speichern“) – und beim Übertragen (`league_service._sync_veto`): Dort wird erst nach Feldern und
Pool gegen die Werte **nach** dem Übertragen geprüft, mit der unter der Turnier-Sperre frisch gelesenen Vorlage der Season. Staffeln
ohne Ergebnis bekommen Best of, Modusfolge und Vorlage so zusammen. Immer erlaubt: „aus“ oder eine Vorlage ohne Schritte und eine
Staffel ohne Pool (dort läuft ohnehin kein Veto). **Liga N:** Eine Liga N mit eigenem Best of, deren Veto läuft, behält ihre passende
Vorlage, wenn die Season ein anderes Best of bekommt. Nr. 106 bleibt erfüllt: Eine Liga N, deren Best of schon immer abwich, hatte nie eine
passende Vorlage, dort läuft weiter kein Veto. Gesperrte (`locked_at`) und abgeschlossene Staffeln (`final_table`) bleiben, wie sie sind.
**Sperren:** `store_template` hält die Sperre der Vorlage und nimmt je Staffel die Turnier-Sperre (`tournament_write_resource`, 5 s
Wartezeit; belegt: Warnung „… wird gerade bearbeitet – dort gilt die neue Veto-Vorlage erst nach dem nächsten Übertragen.“). Reihenfolge
immer Vorlage → Turnier; wer eine Turnier-Sperre hält (Übertragen, Map entfernen), nimmt die Sperre der Vorlage nie – alle Aufrufer rufen
`follow_season` erst nach ihren eigenen Sperren. Das Protokoll `league.season.veto_rules` zählt `staffeln` (bekommen) und `kept`
(behalten).
Neue Seasons bekommen das Objekt mit `enabled: true` und der Vorlage aus `propose` (Modusfolge und Best of; ein Pool fehlt beim Anlegen
noch, also nur Wahlen und Decider; Fabian Nr. 105) und dem Merker `auto: true` – **unberührt** (Nr. 108, Nr. 199): Solange er steht,
schlägt `league_veto.follow_season` die Vorlage bei jeder Änderung des Season-Pools (`PUT …/map-pool`, „Map aus dem Pool nehmen“,
`DELETE …/map-pool`) und
beim Speichern der Season mit neuer Modusfolge (`game_mode_order`) oder neuem `best_of` (`PATCH …/seasons/{id}`, #2528) neu vor und
speichert sie wie von Hand (Season, passende Staffeln, Protokoll mit `via: "auto"`). Das ist die **eine Stelle** für alle Wege: Sie liest
Season und Pool unter der Sperre der Vorlage (`league_season_veto_resource`, `league_season:{id}:veto`, 10 s Wartezeit) **frisch** –
nie den Stand, den der Aufrufer vor seinem Schreiben gelesen hat. Werden Pool und Modusfolge kurz nacheinander gespeichert und
verschränken sich die beiden Nachziehen, wartet das zweite und passt danach zum letzten Stand. Ist die Sperre länger als 10 s belegt,
zieht nichts nach und die Antwort warnt: „Die Veto-Vorlage konnte gerade nicht nachgezogen werden – bitte Pool oder Serie gleich noch
einmal speichern.“; `PUT …/veto-rules` nimmt dieselbe Sperre (belegt: 409
„Die Veto-Vorlage wird gerade geändert …“), ein gleichzeitiges Nachziehen überschreibt eine eigene Vorlage also nie. Ohne Pool gilt der
Vorschlag wie beim Anlegen (auch nach „Map-Pool entfernen“), ein Pool eines anderen Spiels lässt die Vorlage stehen. Die Antwort des
`PATCH` trägt die nachgezogene Vorlage in `veto_rules`. Bei neuem Best of nennt die Antwort des `PATCH` in `warnings` jede aktive
Liga N mit eigenem, anderem Best of, **deren Staffel keine passende Vorlage hat** (oder die noch keine Staffel hat) – derselbe Satz wie
`veto_division_mismatch` in „Was fehlt noch?“ („… dort läuft kein Veto …“, `league_veto_fit.division_veto_gaps`). Läuft dort das Veto mit
der behaltenen Vorlage weiter, kommt der Satz nicht. Ein schon begonnenes Veto am Spiel behält
seinen Schnappschuss (`flow.veto.template`), nur Season und passende Staffeln bekommen die neue Vorlage. Das erste Speichern über
`PUT …/veto-rules` nimmt den Merker weg; ab dann bleibt die Vorlage, und `season_readiness` nennt mit `veto_invalid`, was mit Pool,
Modusfolge oder Best of nicht aufgeht. `normalize` übergeht den
Merker, die Antwort von `GET …/veto-rules` nennt ihn als `auto`. Bestehende Seasons ohne Feld bleiben aus, keine Migration. Pflicht im System, je Season abschaltbar (Nr. 21). Liga N weicht nicht ab
(kein `overrides`-Eintrag; mit anderem Best of läuft dort nur ein Veto, solange ihre Staffel eine passende Vorlage hat – sonst Warnung,
Nr. 106 und Nr. 200). Protokoll `league.season.veto_rules` mit altem und
neuem Wert.

| Feld | Typ | Vorgabe | Bedeutung |
| --- | --- | --- | --- |
| `enabled` | bool | `false` | an/aus; aus = die Maps werden wie bisher beim Ergebnis eingetragen |
| `team_a` | `"home"` \| `"draw"` | `"home"` | Nr. 22: Team A ist das Heimteam aus dem Spielplan (`slots[0]`) – oder wird je Spiel einmal gelost |
| `step_seconds` | int 10–600 | 60 | Nr. 23: Zeit je Schritt; nach Ablauf wählt das System |
| `steps` | `[{kind, mode, team, position}]` | `[]` | die Vorlage, höchstens 60 Schritte: `kind` `ban` \| `pick` \| `decider` \| `preset` (Vorgabe der Woche, #2326 – siehe unten); `mode` ein Modus des Spiels; `team` `"A"` \| `"B"` (bei `decider` und `preset` `null` – das System); `position` 1…Best of bei `pick`, `decider` und `preset`, sonst `null`. Das Modell bleibt offen für weitere Schrittarten; eine Seitenwahl gibt es nicht (Seiten ergeben sich aus Heim/Gast) |

**Prüfung der Vorlage** (`league_veto_rules.template_problems(rules, pool, best_of, order, repeat)` – deutsche Sätze, kein JSON). Beim
`PUT` mit `enabled: true` lehnt der Server Probleme mit 422 ab (mit `enabled: false` wird nur die Form geprüft, so bleibt ein Entwurf
speicherbar); `season_readiness` prüft die gespeicherte Vorlage gegen den geltenden Pool (Code `veto_invalid`, je Satz ein Problem,
und `veto_without_checkin`, wenn die Season keinen Check-in trägt; beides nur mit `enabled: true`):

- jede Position 1…Best of genau einmal durch `pick`, `decider` oder `preset`, keine Position darüber;
- der Modus einer Position passt zu `game_mode_order` (zyklisch wie beim Melden), sofern die Reihenfolge gesetzt ist;
- jeder Modus der Vorlage hat Maps im Pool; je Modus reicht der Pool: Sperren + Wahlen + Decider + Vorgabe ≤ Maps des Modus;
- `decider` höchstens einmal je Modus und als letzter Schritt seines Modus (ein `preset` desselben Modus darf davor oder danach stehen);
  bei `map_repeat` `other_mode` oder `always` bleibt nach allen Sperren, Wahlen und der Vorgabe des Modus **genau eine** Map übrig; bei
  `never` muss die Simulation mindestens einen vollständigen Durchlauf finden (gewählte Maps fallen aus allen Modi; die Vorgabe zählt
  dabei wie eine freie Wahl vor allen anderen Schritten – es muss also *eine* Vorgabe geben, mit der die Vorlage aufgeht);
- `preset` höchstens einmal je Modus („höchstens eine Vorgabe der Woche je Modus“);
- Liga N mit eigenem Best of ≠ dem der Season: Warnung `veto_division_mismatch` („Dort läuft kein Veto – die Maps werden beim Ergebnis
  eingetragen“); in solchen Staffeln bleibt das Veto aus (`skipped`, siehe unten).

Innerhalb eines Modus steht jede Map höchstens einmal in der Vorlage-Ausführung (gesperrt, gewählt oder Decider) – unabhängig von
`map_repeat`; `map_repeat` regelt nur, ob eine in einem Modus gewählte Map in einem anderen Modus noch wählbar ist (`never`: nein,
sonst ja). `map_pools.allowed` gibt die Maps je Modus frei.

**Vorschlag** `GET …/seasons/{id}/veto-rules/proposal` (jede Zuständigkeit): eine passende Folge aus `game_mode_order`, Poolgrößen und
dem Best of der Season (`league_veto_rules.propose`), generisch ohne Werte eines Titels, zum Anpassen – nicht gespeichert. Muster wie
Anlage B: Modi in der Reihenfolge ihres ersten Auftretens; je Modus beginnt abwechselnd Team A, Team B, A …; hat ein Modus eine Position,
sperren beide abwechselnd bis eine Map bleibt, dann `decider`; hat er mehrere Positionen, sperren beide abwechselnd bis so viele Maps
bleiben wie Positionen, dann wählen beide abwechselnd, jede Wahl bekommt die nächste Position des Modus. Ohne Reihenfolge nimmt der
Vorschlag die Modi des Pools zyklisch. Eine Vorgabe der Woche schlägt er nie vor – die setzt die Leitung bewusst.

**Vorgabe der Woche** (`kind: "preset"`, #2326, Entscheidung Nr. 122 vom 09.11.). Die Liga-Leitung legt für einen Modus je Spielwoche
eine Map fest; auf diese Map gibt es weder Sperre noch Wahl, sie steht für alle Spiele der Woche fest. Nichts davon ist auf einen Titel
verdrahtet: Welcher Modus eine Vorgabe bekommt, sagt die Vorlage (ein Schritt `preset` mit Modus und Position, höchstens einer je Modus),
welche Map es in welcher Woche ist, die Season. **Migration: keine** – `veto_presets` ist ein neues, freiwilliges Feld.

- **Daten:** `league_seasons.veto_presets` = `[{week, mode, map_id}]`, je Spielwoche und Modus höchstens ein Eintrag, sortiert
  (`league_veto_rules.normalize_presets`; Woche 1…60). Die Liste steht **nur an der Season**, nicht an den Staffeln: Der Start eines
  Vetos liest sie über `league_context.season_id` (`league_veto.season_presets`) – eine Quelle, kein Übertragen, keine Gruppe in
  `SYNC_GROUPS`. Ein von Hand verbogener Wert zählt wie „keine Vorgabe“.
- **Spielwoche eines Spiels** (`league_veto.week_of` → `matchday_schedule.matchday_number_of`): der **Spieltag** des Spiels
  (`matchday_number`, sonst `round`). Spieltag N liegt in der N-ten *aktiven* Spielwoche der Season (Sperrwochen zählen nicht mit,
  `calendar_week_of`); „Spielwoche N“ in Verwaltung, Matchseite und Regelwerk meint darum immer Spieltag N. **Ein verschobenes Spiel
  behält seinen Spieltag** – es gilt die Vorgabe seines Spieltags, nicht die der Woche, in die der neue Termin fällt (auch wenn es erst
  Wochen später gespielt wird). Ein Spiel ohne Spieltag hat keine Spielwoche: Dort läuft kein Veto (`skipped`, „Dieses Spiel gehört zu
  keiner Spielwoche – die Vorgabe der Woche lässt sich nicht bestimmen.“), die Maps werden beim Ergebnis eingetragen.
- **Welche Wochen** (`league_veto.preset_weeks`): Spieltag 1 bis N, N = die Spieltage der größten Staffel laut Vorgaben
  (`rounds_needed(max_staffel_size, round_robin_legs)`, über Season und jede aktive Liga N) oder der höchste schon angesetzte Spieltag –
  was größer ist; ohne beides alle aktiven Wochen. Je Woche `start_day`/`end_day` (Wiener Kalendertage der N-ten aktiven Woche).
- **Simulation:** Die vorgegebene Map ist **vom ersten Schritt an** aus ihrem Modus genommen (`league_veto_rules.reserve`; bei
  `map_repeat: never` aus allen Modi) – egal, wo der Schritt in der Vorlage steht. Ist der Schritt an der Reihe, setzt ihn das System
  sofort wie einen Decider (`via: "auto"`, `role: "preset"`, ohne Frist). `allowed_options` bietet die Map nie an; ein Zug auf sie
  antwortet 422 „… ist die Vorgabe der Woche – weder sperrbar noch wählbar.“
- **Prüfung einer Woche** (`league_veto_rules.week_problems(rules, {mode: map_id}, pool, repeat)`): je Schritt `preset` – „Kontrolle:
  Die Vorgabe der Woche fehlt.“, „Kontrolle: Die vorgegebene Map steht nicht im Pool des Modus.“; bei `never` „Hafen ist für Stellung
  und Kontrolle vorgegeben – in dieser Season jede Map nur einmal je Serie.“ und, wenn die übrigen Schritte nicht mehr aufgehen, „Mit
  diesen Vorgaben lässt sich die Vorlage nicht zu Ende spielen – bitte eine andere Map vorgeben.“
- **Fehlende Vorgabe:** Liefert `week_problems` beim Start einen Satz (fehlt, Map nicht mehr im Pool des Spiels, geht nicht auf),
  **beginnt das Veto nicht** – kein `flow.veto`, kein `skipped`, nie eine Wertung. Der Stand bleibt `veto`; die Matchseite nennt den
  Satz (Veto-Block `blocked`, dazu `start_hint`), Start und Zug antworten weiter 409.
  `ensure_started` vermerkt je Termin einmal `flow.veto_wait = {for_at, rev, week, at}` (Bedingung auf Termin und Revision), schreibt
  das Protokoll `match.veto.waiting` (`week`, `problems`) und schickt der Liga-Leitung einen Hinweis: an alle mit Zuständigkeit `season`
  oder `matches` (`league_permissions.staff_user_ids`, wie die übrigen Hinweise an die Leitung), Art `match_attention`, Thema
  Turnier-Updates, `meta.reason` `veto_preset_missing`, Schlüssel `veto-preset-missing:<season>:<woche>` – **eine** Nachricht je
  Person, Season und Spielwoche, auch wenn mehrere Spiele warten; Link `/admin/leagues/seasons/<id>#veto`. Vor dem Check-in beider
  Seiten geht kein Hinweis hinaus (die Matchseite zeigt die Lücke trotzdem schon). Die Nachricht „Beide Seiten eingecheckt“ an die
  Teams sagt dann statt „jetzt läuft das Map-Veto“: „Das Map-Veto wartet noch auf die Vorgabe der Woche – sobald die Liga-Leitung sie
  eingetragen hat, bekommt ihr eine Nachricht und startet das Veto auf der Matchseite.“ Welche Fassung gilt, sagt
  `league_veto.outlook` (`running`, `waiting`, `skipped`): Entfällt das Veto in diesem Spiel, weil die Vorlage nicht passt (`skipped`),
  heißt es „… ihr könnt starten. In diesem Spiel läuft kein Veto, die Maps tragt ihr beim Ergebnis ein. …“ – nicht mehr „jetzt läuft das
  Map-Veto“.
- **Nachtragen startet nicht von selbst** (Fabian 11.11., Nr. 124 und 127): Hat ein Veto auf die Vorgabe gewartet
  (`league_veto.wait_of`: der Merker `flow.veto_wait` zum geltenden Termin und seiner Revision), beginnt es **nie mehr automatisch** –
  weder beim Speichern der Vorgabe noch beim Lesen der Matchseite noch im Job. Sonst liefe die Zeit je Schritt, während die Teams
  vielleicht nicht mehr da sind, und das System wählte für sie. **Der Merker allein entscheidet** (Review): Nimmt die Leitung den
  Schritt `preset` aus der Vorlage, während ein Spiel wartet, bleibt es beim Start von Hand – keine Frist läuft los. Stattdessen:
  1. Das Speichern der Vorgaben ruft `league_veto_sweep.announce_waiting`: Für jedes Spiel der Season mit gültigem Merker, dessen
     Vorgabe jetzt passt, bekommen die Verantwortlichen **beider Seiten** (Captain, Vertreter – `responsible_user_ids`) „Vorgabe da –
     Veto kann starten“ (Art `match_call`, `meta.reason` `veto_preset_ready`, Schlüssel `veto-preset-ready:<spiel>:<termin>:<rev>`).
     Einmal je Spiel und Termin: `flow.veto_wait.ready_at` wird mit Bedingung gesetzt, Protokoll `match.veto.ready`. Ein zweites
     Speichern meldet nicht noch einmal. Ein Spiel hält die anderen nicht auf. Dieselbe Meldung geht hinaus, wenn ein wartendes Veto
     auf anderem Weg startbar wird (Review): nach `PUT …/veto-rules` (etwa ohne den Schritt `preset`; Antwort mit `matches_ready`),
     nach dem Speichern des Season-Pools, nach „Map aus dem Pool nehmen“ und nach „Vorgaben auf Staffeln übertragen“. Und damit kein
     Spiel durchrutscht, liest `_wait_for_preset` die Vorgaben nach dem Schreiben des Merkers noch einmal: Hat die Leitung sie genau
     dazwischen gespeichert (ihr Lauf fand noch keinen Merker), geht die Meldung von dort hinaus – statt des Hinweises an die Leitung.
  2. Die Matchseite zeigt **„Vorgabe steht – bereit zum Veto?“** und wer schon bereit ist (Veto-Block `start`, Stand weiter `veto`,
     `start_hint` = „Das Veto beginnt, sobald beide Seiten ‚Bereit zum Veto‘ getippt haben. Vorher läuft keine Zeit.“). Bis zum Start
     gibt es **keine Frist**.
  3. **Beide Seiten tippen „Bereit zum Veto“** (Nr. 127): `POST /api/matches/{id}/veto/ready` `{ready: true|false}` – Captain oder
     Vertreter der **eigenen** Seite, Rechte wie bei einem Zug (`acting_registration`; Leitung und Unbeteiligte 403), unter der
     Turniersperre (`league_veto.set_ready`). Die Markierung steht am Merker: `flow.veto_wait.ready.<registration_id> = {at}` (ohne
     Person – die steht im Protokoll `match.veto.ready_side` mit `registration_id` und `ready`).
     - Ist erst **eine** Seite bereit, beginnt nichts. Die Gegenseite bekommt einmal „Gegenseite bereit zum Veto“ (`match_call`,
       `meta.reason` `veto_side_ready`, Schlüssel `veto-side-ready:<spiel>:<termin>:<rev>:<seite>` – auch nach Zurücknehmen und
       erneutem „Bereit“ nur einmal).
     - **Zurücknehmen** (`ready: false`) geht, solange **kein Veto läuft** (Bedingung auf den Merker; läuft das Veto, 409). Im
       Normalfall heißt das: solange die Gegenseite fehlt – mit der zweiten Seite beginnt das Veto im selben Aufruf.
     - **Beide bereit, aber kein Veto** (Nachprüfung): Macht die Leitung die Woche genau zwischen den beiden Klicks wieder
       lückenhaft, steht die zweite Markierung, aber der Start findet keine Vorgabe. Niemand sitzt dann ohne Knopf fest: Die
       Matchseite zeigt „Veto wartet auf die Vorgabe der Woche“ **und** den Block `start` (beide bereit, `can_ready: false`,
       `can_withdraw: true`, `lead.can_start: false`) – „Doch nicht bereit“ bleibt, auch ohne Vorgabe. Vervollständigt die Leitung
       die Vorgaben, beginnt `announce_ready` das Veto **selbst** (`_start_both_ready`: unter der Turniersperre, Stand frisch
       gelesen, `ensure_started(manual=True, via="ready")`, Protokoll `match.veto.start` ohne Person). Idempotent – zwei Läufe
       gleichzeitig beginnen ein Veto; das Spiel zählt in `matches_ready` mit. Ist nur eine Seite bereit, bleibt es bei der Meldung.
     - Mit der **zweiten** Seite ruft `set_ready` `ensure_started(manual=True, via="ready")`: Erst jetzt entsteht `flow.veto` mit der
       dann geltenden Vorgabe, die erste Frist läuft ab diesem Moment, beide Seiten bekommen wie immer „Veto läuft“. Protokoll
       `match.veto.start` mit `via: "ready"` und der Person, die zuletzt getippt hat.
     - **Idempotent:** Jede Markierung und der Start schreiben mit Bedingung („noch nicht markiert“, „kein Veto für diesen Termin“) –
       Doppelklick, zweites Gerät oder beide Seiten gleichzeitig beginnen genau ein Veto; Wiederholungen antworten 200 mit
       `idempotent_replay: true`. Antwort `{started, status, version, ready, idempotent_replay}`. Fehlt die Vorgabe (noch oder
       wieder), 409 mit dem Satz der Woche.
  4. **Notfall-Start der Leitung:** `POST /api/matches/{id}/veto/start` `{reason, conflict_reason?}` – Liga-Recht `matches`,
     Befangenheit wie B.1 (403, Superadmin mit `conflict_reason`), Grund 5–500 Zeichen (`league_veto.lead_start`). Beginnt das wartende
     Veto, ohne dass beide Seiten bereit sind; Protokoll `match.veto.lead` mit `action: "start"` und Grund, dazu `match.veto.start` mit
     `via: "lead"`, Eintrag in `lead_log[]` des Vetos (Datenschutz wie jeder Eingriff). Ohne wartendes Veto 409.
  Ohne Merker bleibt alles wie in D.3: Steht die Vorgabe schon vor dem Check-in beider Seiten, beginnt das Veto von selbst. **Ein neuer
  Termin oder eine neue Revision** macht den Merker ungültig und setzt damit die Bereit-Markierungen zurück
  (`league_veto.ready_sides` liest sie nur zum geltenden Termin) – nach erneutem Check-in gilt wieder der automatische Start (oder ein
  neues Warten).
- **Änderung der Vorgabe:** Sie gilt nur für Vetos, die **noch nicht begonnen** haben. Ein begonnenes Veto trägt den Schnappschuss
  `flow.veto.week` und `flow.veto.presets` (`[{mode, map_id}]`) – auch nach „Neu starten“ der Leitung und im fertigen Veto
  (`planned_games` bleibt). Erst ein neuer Termin (neue Revision) beginnt ein neues Veto mit der dann geltenden Vorgabe. Protokoll
  `league.season.veto_presets` mit `from`, `to` und `changes` (`[{week, mode, from, to}]`); daraus liest die Verwaltung die **Historie**
  (die letzten 10 Änderungen: wann, wer, welche Woche von welcher auf welche Map).
- **Routen:** `GET /api/admin/leagues/seasons/{id}/veto-presets` (jede Zuständigkeit) liefert `active` (Veto an und Schritt `preset`
  in der gespeicherten Vorlage), `weeks[]` (`{week, start_day, end_day, past, started}` – `past`: der letzte Tag der Woche
  liegt vor dem heutigen Wiener Kalendertag; `started`: in einem Spiel dieses Spieltags läuft, pausiert oder steht ein Veto), `modes[]` (`{mode, label, position, maps: [{map_id, name}]}`
  je Schritt `preset`), `presets[]`, `problems[]` (`{week, problems}` – nur Wochen, in denen etwas fehlt oder nicht passt), `rotation[]`
  (der Vorschlag „rotiert automatisch durch den Pool“: je Modus Woche für Woche die nächste Map in Pool-Reihenfolge, bei `never` weicht
  ein zweiter Modus derselben Woche aus – `league_veto_rules.rotate`, nichts davon gespeichert) und `history[]`.
  `PUT …/veto-presets` `{presets: [{week, mode, map_id}]}` (Zuständigkeit `season`) ersetzt die Liste: eine Zeile ohne Map heißt „noch
  nicht gewählt“ und fällt weg (Lücken sind speicherbar und bleiben sichtbar); 422 mit deutschem Satz bei einer Woche, die es nicht gibt,
  einem Modus ohne Schritt `preset`, einer Map außerhalb des Pools des Modus, zwei Maps für dieselbe Woche und denselben Modus oder
  einer vollständigen Woche, die nicht aufgeht. **Geprüft wird nur, was sich ändert** (Review): Eine gespeicherte Zeile, die
  unverändert wiederkommt, bleibt – auch wenn ihre Map inzwischen nicht mehr im Pool steht; neu wählen lässt sich eine solche Map
  nicht. Gespeicherte Einträge, die die Verwaltung gar nicht zeigt (der Modus hat gerade keinen Schritt `preset`, die Woche gibt es
  nicht mehr), bleiben beim Speichern erhalten, statt zu verschwinden. Antwort wie `GET`, dazu `changed` und `matches_ready` (so viele wartende
  Spiele haben gerade „Vorgabe da – Veto kann starten“ bekommen).
- **Prüfung vor der Veröffentlichung:** `season_readiness` nennt Wochen ohne (passende) Vorgabe als **Warnung** `veto_preset_missing`
  („Veto: Für Spielwoche 3, 4 und 5 steht die Vorgabe der Woche noch nicht – …“) – kein Hindernis, die Leitung darf Woche für Woche
  eintragen. „Was fehlt noch?“ springt an den Kasten Veto.

**`matches_v2.flow.veto`** (intern wie `flow.checkin`, nur Staffeln mit Vorlage schreiben es):

| Feld | Inhalt |
| --- | --- |
| `version` | ganze Zahl ab 1, steigt mit jeder Änderung – die optimistische Sperre jedes Zugs |
| `status` | `running`, `paused`, `done`, `skipped` |
| `for_at`, `rev` | Termin und Termin-Revision (`flow.schedule_rev`, D.2), für die das Veto gilt (wie `flow.ready_for`/`ready_rev`); jeder Terminweg – auch zurück auf denselben Termin oder „Neu ansetzen“ – macht es ungültig, nach erneutem Check-in beider Seiten beginnt es neu |
| `started_at`, `finished_at` | ISO |
| `template` | Schnappschuss der Vorlage beim Start (`team_a`, `step_seconds`, `steps`) – eine spätere Änderung der Season ändert ein laufendes Veto nicht |
| `week`, `presets` | Vorgabe der Woche (#2326): die Spielwoche des Spiels und der Schnappschuss `[{mode, map_id}]` der Vorgaben beim Start – `null` und `[]` ohne Schritt `preset`; eine spätere Änderung der Season ändert sie nicht |
| `map_pool_id`, `best_of`, `map_repeat` | der Pool (geltende Version, `effective_pool`) und die Werte, mit denen gespielt wird |
| `team_a`, `team_b` | `registration_id` je Seite; `team_a_via` `home` \| `draw`; bei `draw` dazu `draw: {at}` – serverseitig einmal gelost, nie neu bei einem Reload |
| `step` | Index des nächsten Schritts (0-basiert); gleich der Zahl der Schritte, wenn fertig |
| `deadline_at` | Ende des laufenden Schritts (`null` bei Pause oder fertig); nach einem Zug oder einer automatischen Wahl `jetzt + step_seconds` – nie an die alte Frist gekettet, nach einem Ausfall wählt das System also nur einen Schritt, die nächste Seite hat wieder ihre volle Zeit |
| `steps[]` | erledigte Schritte in Veto-Reihenfolge: `{index, kind, mode, mode_label, team, registration_id, position, map_id, map_name, map_image_url, role, via, by, at}`; `role` wie #1931 (`banned`, `picked`, `decider`), dazu `preset` (Vorgabe der Woche), `via` `side` (Captain/Vertreter), `auto` (Zeit abgelaufen, Decider oder Vorgabe der Woche), `by` die Person (nur bei `side`) |
| `paused` | `{at, by, reason, remaining_seconds}` oder `null` |
| `lead_log[]` | Eingriffe der Leitung `{action, at, by, reason}` |
| `skipped_reason` | bei `skipped` der Satz, warum (Vorlage passt nicht zu Best of oder Pool dieses Spiels) |

Beim Start liest der Server `effective_pool` und `result_best_of` des Spiels und prüft die Vorlage dagegen; passt sie nicht (anderes Best
of einer Liga N, Pool ohne die Modi), schreibt er `status: "skipped"` mit Grund – das Spiel läuft dann wie ohne Veto (Stand `ready`), die
Matchseite nennt den Grund. Jede Person, die am Zug ist, kommt in `flow.user_ids` (Datenschutz wie D.2). **Gesperrte Staffel**
(`tournament.locked_at`, Codex zu D.3): `ensure_started` und `settle_due` schreiben nichts – der Seitenaufruf liest nur, Zug und Eingriff
antworten 423, der Job lässt die Staffel aus; nach dem Entsperren holt der nächste Aufruf Start und Fristen nach. Die Übersicht je Modus
zeigt bei `map_repeat: never` eine in einem anderen Modus gewählte Map als `elsewhere` („in anderem Modus gespielt“), nicht als `open`.

**Stand:** `checkin_rules.veto_pending(match, tournament)` ist `True`, wenn die Staffel eine aktive Vorlage trägt (`enabled`, Schritte)
und das Veto zum geltenden Termin fehlt (es beginnt beim nächsten Lesen oder Zug) oder `running`/`paused` ist. Dann zeigt
`match_flow.state` `veto`; `done` und `skipped` ergeben `ready`. Der Start (D.2) sagt bis dahin „Erst das Veto abschließen, dann starten.“,
die Meldung der Captains (`report_refusal`) „Erst das Veto abschließen – dann melden.“ (die Leitung über `/result` bleibt frei).

**Start** (`league_veto.ensure_started`): sobald beide Seiten für den geltenden Termin eingecheckt sind – im Check-in selbst
(`became_ready`), sonst beim nächsten Lesen der Matchseite, beim ersten Zug, beim Start oder im Job. Geschrieben wird genau einmal je Termin
mit Bedingung „kein `flow.veto` für diesen `for_at`“; gleichzeitige Leser gewinnen nie beide. Team A nach `team_a`, erste Frist
`jetzt + step_seconds`. Protokoll `match.veto.start` (`team_a`, `team_a_via`, `map_pool_id`), Nachricht (Art `match_call`, Thema
Match-Erinnerungen): an die Verantwortlichen von Team A „Veto läuft – ihr seid am Zug“, an Team B „Veto läuft – … beginnt“ (`meta.reason`
`veto_start`, Schlüssel `veto-start:<spiel>:<started_at>`). Je Schritt gibt es keine Nachricht (60 Sekunden – die Seite zeigt es).

**Zug** `POST /api/matches/{id}/veto/pick` `{map_id, version}` – Captain oder Vertreter (ohne beide die Hauptteam-Leitung,
`acting_registration`) der Seite, die laut Schritt am Zug ist; die Leitung zieht nicht (Nr. 23: nach Ablauf wählt das System). Prüfungen
mit deutschem Satz: Staffel mit Vorlage (409), Veto läuft (`paused`: „Das Veto ist pausiert – …“, `done`: „Das Veto ist abgeschlossen.“),
`version` gleich dem Stand (sonst 409 „Gerade hat sich am Veto etwas geändert – bitte die Seite neu laden.“), richtige Seite (sonst 409
„Jetzt ist … am Zug.“), Unbeteiligte 403, die Map wählbar (422 „… ist hier nicht wählbar – …“: nicht im Pool für den Modus, schon
gesperrt oder gewählt, oder sie ließe die Serie nicht vervollständigen). **Wählbar** ist nur, was `map_pools.allowed` für genau diesen
Modus freigibt, im Modus noch offen ist und nach dem die restlichen Schritte noch aufgehen (`league_veto_rules.allowed_options`:
Simulation, bei `never` eine Suche mit Merkliste). Vor dem Zug räumt der Server abgelaufene Fristen auf (siehe Zeit). Geschrieben wird
unter der Turniersperre (`_serialized_match_write`) mit Bedingung auf `flow.veto.version` und `status: "running"`: Der Schritt kommt an
`steps[]`, `step` und `version` steigen, die nächste Frist beginnt. Ist der nächste Schritt ein `decider`, setzt ihn derselbe Zug sofort
(`via: "auto"`, einzige übrige Map). **Idempotent:** derselbe Zug (gleiche Seite, gleiche Map, `version` um eins älter, der Schritt steht
schon) antwortet `idempotent_replay`; zwei verschiedene Züge auf denselben Stand: der zweite bekommt 409 – nichts doppelt, nichts verloren.
Protokoll `match.veto.step` (`index`, `kind`, `mode`, `map_id`, `registration_id`, `via`).

**Zeit** (Nr. 23): Ist `deadline_at` erreicht, wählt das System zufällig und gleichverteilt (`secrets.SystemRandom`) aus den wählbaren
Maps – auch, wenn nur die Vervollständigbarkeit die Wahl einschränkt – und schreibt den Schritt mit `via: "auto"` (`league_veto.settle_due`,
Bedingung auf `version`, deshalb auch ohne Sperre sicher). Das macht der Job `league_veto` (`scheduler`, alle 10 Sekunden, nur eine Abfrage
auf den Teil-Index `veto_deadline` über `flow.veto.deadline_at` bei `status: "running"`, Schreiben unter der Turniersperre), dazu der
Fristen-Job (`match_deadline_sweep`, für die Abnahme per `--job match_deadlines`) und – damit die Seite nie auf einen Job wartet – jedes
Lesen der Matchseite und jeder Zug. Idempotent: Ein zweiter Lauf findet nichts mehr, auch nach einem Neustart des Schedulers.

**Abschluss:** Nach dem letzten Schritt `status: "done"`, `finished_at`, und am Spiel `planned_games[]` (öffentlich, nach `position`
sortiert) mit denselben Schlüsseln wie `games[]` – `{position, mode, mode_label, mode_icon_url?, map_id, map_name, map_image_url}` als
Schnappschuss aus dem Pool – dazu `role` (`picked` \| `decider`, Begriffe wie #1931, oder `preset` für die Vorgabe der Woche an ihrer
Position) und `by_registration_id` (die wählende Seite, bei Decider und Vorgabe `null`). `map_pool_id` wird gesetzt, wenn leer (wie `remember_pool`). Stand `ready`, Protokoll `match.veto.done`, Nachricht an
beide Seiten „Veto abgeschlossen – die Spielreihenfolge steht, ihr könnt starten“ (`veto_done`, `veto-done:<spiel>:<finished_at>`).
**Ergebnis:** Das Meldeformular übernimmt Modus und Map je Position aus `planned_games` (fest, nur Sieger, Punkte und Aufstellung
werden eingetragen); der Server prüft die Meldung der Captains dagegen (`league_games.normalize_games`, 422 „Map 2: laut Veto wird hier …
gespielt.“) – die Leitung trägt über `/result` frei ein und korrigiert. `games[]`, `same_outcome`, die App-Bestätigung ohne Maps und
Spiele ohne `planned_games` bleiben unverändert. Nach `started_at` ändert niemand mehr still etwas am Veto.

**Leitung** `POST /api/matches/{id}/veto/lead` `{action, reason, version, conflict_reason?}` – Liga-Recht `matches`, Befangenheit wie
B.1 (403, Superadmin mit `conflict_reason`), Grund 5–500 Zeichen, `version` wie beim Zug:

| `action` | Wirkung |
| --- | --- |
| `pause` | `running` → `paused`, `paused.remaining_seconds` = Rest der Frist |
| `resume` | `paused` → `running`, Frist = jetzt + Rest |
| `undo` | nimmt den letzten Zug einer Seite zurück (automatische Schritte danach – Decider, Vorgabe der Woche – gehen mit; das System setzt sie gleich wieder, wenn sie an der Reihe sind); gibt es noch keinen Zug einer Seite, 409; nur solange nichts begonnen (`started_at`) und nichts gemeldet ist – auch bei `done` (dann wieder `running`, `planned_games` fällt weg) |
| `restart` | beginnt die Vorlage von vorn, Team A bleibt (ein Los wird nicht neu gezogen) |

Jeder Eingriff steht in `lead_log[]` und im Protokoll `match.veto.lead` (`action`, `reason`); die Matchseite zeigt Pause und Grund beiden
Seiten.

**Matchseite** – Block `checkin.veto` (nur Staffeln mit Vorlage, nur Beteiligte und Leitung, sonst `null`): `status`, `skipped_reason`,
`version`, `step_seconds`, `team_a {registration_id, name, via}`, `team_b {registration_id, name}`, `current` (`{index, number, total, kind,
mode, mode_label, mode_icon_url?, registration_id, name, position, deadline_at, remaining_seconds}` oder `null`), `own_turn`, `can_pick`,
`pick_hint`, `options[]` (alle Maps des Modus des laufenden Schritts `{map_id, name, image_url, allowed, hint}`), `remaining[]` je Modus
`{mode, label, icon_url?, maps: [{map_id, name, image_url, status: open|banned|picked|decider|preset|elsewhere, by_name, position}]}`,
`history[]` (`{index, kind, mode_label, name, map_name, position, via, at}`), `planned_games[]`, `paused {at, reason, remaining_seconds}`,
`lead {can_act, conflict}` (nur Leitung). Vorgabe der Woche (#2326): `week` (Spielwoche des Spiels), `presets[]` (`{mode, mode_label,
mode_icon_url?, position, map_id, map_name, map_image_url}` – vor dem Start die geltenden der Season, danach der Schnappschuss des Vetos)
und `blocked` (`{week, text}`, nur im Stand `waiting`, wenn die Vorgabe fehlt oder nicht passt; sonst `null`). Im Brett steht die
vorgegebene Map von Anfang an als `preset`, bei `never` in den anderen Modi als `elsewhere`. Der Veto-Block zeigt die Vorgabe schon vor
dem Check-in („Vorgabe der Woche · Spielwoche 2“) und sagt im Wartestand „Veto wartet auf die Vorgabe der Woche“ samt dem Satz, dass
nichts von selbst gewertet wird. `start` (nur im Stand `waiting`, sonst `null`): Die nachgetragene Vorgabe steht,
das Veto wartet auf „Bereit zum Veto“ beider Seiten (oder die Vorgabe fehlt wieder und eine Seite ist schon bereit – dann neben
`blocked`, nur zum Zurücknehmen) – `{sides: [{registration_id, name, ready, own}], own_ready, other_ready, can_ready,
can_withdraw, hint, lead: {can_start, conflict} | null}`. Überschrift „Vorgabe steht – bereit zum Veto?“, je Seite „bereit“ oder „noch
nicht bereit“, der Satz darunter je nach Stand („Ihr seid bereit – wartet auf die Gegenseite.“, „… ist bereit – tippt auf ‚Bereit zum
Veto‘, dann beginnt es sofort.“), Knopf **Bereit zum Veto** bzw. **Doch nicht bereit** nur für die Seiten, für die Leitung der Kasten
**Notfall: Veto starten** mit Pflichtgrund. Im Wartestand (Vorgabe fehlt oder Start steht aus) fragt die Seite alle 3 Sekunden nach,
sobald beide Seiten eingecheckt sind – so sieht jede Seite ohne Neuladen, dass die andere bereit ist. **Detail-Runde:** Die Karte der
Vorgabe (`.tls-veto-preset` in `index.css`) hebt sich beim Aufbau 6 px an und blendet ein (`--tls-motion-mid`, `--tls-ease`), gestaffelt
um 40 ms je Karte wie die übrigen Map-Karten (`--tls-i`), danach leuchtet ihr Rahmen einmal auf (`--tls-motion-glow`). Bewegt werden nur
`transform` und `opacity`; die Karte erscheint einmal, das Nachfragen baut sie nicht neu auf. Mit „Bewegung reduzieren“ ist sie sofort da. D.3 zeigt das schlicht im Check-in-Block (wer am Zug ist, Countdown, verbleibende Maps je Modus,
Wählen, Verlauf, am Ende die Spielreihenfolge) mit kurzem Polling alle 3 Sekunden; die Live-Oberfläche mit Animationen ist D.4 (unten).

**Datenschutz:** `flow.veto` ist intern (`flow` in `match_public_view.INTERNAL_KEYS`); `planned_games` ist öffentlich (keine Personen).
Auskunft `league_checkin` (`match_flow.export_snapshot`) nennt je Spiel die eigenen Züge (`veto_step`: Schritt, Art, Zeit, Seite) und
Eingriffe als Leitung (`veto_lead`: Vorgang und Zeit). Kontolöschung (`match_flow.scrub_person`): `steps[].by`, `paused.by` und
`lead_log[].by` werden `null`, die Züge bleiben (Sportdaten).

**Rechte** (Ergänzung der Matrix in B.1):

| Route | Liga-Recht | Befangenheit | Helfer |
| --- | --- | --- | --- |
| `GET …/seasons/{id}/veto-rules`, `GET …/veto-rules/proposal` | jede Zuständigkeit der Liga | – | – |
| `PUT …/seasons/{id}/veto-rules` | `season` | – | – |
| `GET …/seasons/{id}/veto-presets` (#2326) | jede Zuständigkeit der Liga | – | – |
| `PUT …/seasons/{id}/veto-presets` (#2326) | `season` | – | – |
| Spiel: `POST /veto/pick` | keins – nur Captain oder Vertreter der Seite am Zug | – | – |
| Spiel: `POST /veto/ready` (#2326, Nr. 127) | keins – nur Captain oder Vertreter der eigenen Seite | – | – |
| Spiel: `POST /veto/start` (#2326, Nr. 127: Notfall-Start) | `matches` | ja (Notausnahme `conflict_reason`) | – |
| Spiel: `POST /veto/lead` | `matches` | ja (Notausnahme `conflict_reason`) | – |

**Verwaltung:** Season-Seite, Reiter Spielbetrieb, Kasten **Veto** (Sprungmarke `#veto`, nach „Serie“ – die Vorlage bezieht sich auf
Best of und „Modus je Map“ darüber): an/aus, Team A = Heim oder Los, Zeit je Schritt, Schrittliste (hinzufügen, nach oben/unten, löschen)
mit Prüfung live (`frontend/src/lib/leagueVeto.js`, dieselben Sätze wie der Server für Positionen und Poolgrößen; die Suche bei `never`
und der Abgleich mit dem gespeicherten Pool kommen vom Server), Knopf **„Vorschlag aus Modusfolge und Pools“**, eigener Knopf
**„Veto speichern“**. „Was fehlt noch?“ springt bei `veto_invalid` an den Kasten, bei `veto_without_checkin` zum Check-in. Die Sätze
des Servers (`problems`) gelten dem gespeicherten Stand: Weicht das Formular davon ab (nach „Vorschlag“ oder einer eigenen Änderung),
stehen sie nicht mehr bei den Meldungen des Formulars, sondern gekennzeichnet als **„Gespeicherter Stand – gilt, bis ihr ‚Veto
speichern‘ drückt“** darunter (`veto-rules-saved-problems`, #2528).
Die Art **„Vorgabe“** (`preset`) steht in der Auswahl neben Sperren, Wählen und Decider – ohne Team („Liga-Leitung“), mit Position.
Enthält die gespeicherte Vorlage sie, steht **im selben Kasten** der Block **„Vorgabe der Woche“**
(`pages/admin/league/SeasonVetoPresets.jsx`, #2326): je Spielwoche eine Zeile mit den Tagen der Woche und je Modus einer Auswahl aus dem
Pool, oben „Es fehlen noch: Spielwoche 3, 4 und 5.“ (fehlende Wochen sind markiert), Knopf **„Rotiert automatisch durch den Pool“**
(füllt **nur leere Wochen** als Vorschlag – was schon gewählt ist, bleibt; danach einzeln änderbar, nichts gespeichert), daneben
**„Alle neu verteilen“** (ersetzt auch gewählte Wochen, mit Rückfrage „Das überschreibt N gewählte Wochen“ – ohne betroffene Woche
ohne Rückfrage). **Vergangene Wochen und Wochen mit begonnenem Veto** (`past`, `started`) fasst keiner der beiden Knöpfe an; die Zeile
nennt „vorbei“ bzw. „Veto begonnen“, von Hand bleibt sie änderbar. **Geänderte Wochen** bleiben bis zum Speichern als „geändert“
markiert. Eigener Knopf **„Vorgaben speichern“** und darunter der **Verlauf** aus dem Protokoll. Steht die Art erst im ungespeicherten Formular, sagt der Block „Sobald das Veto damit an und gespeichert
ist …“. **Eine Map, die den Pool verlassen hat, wird nicht still verworfen** (Review): Die Zeile zeigt „nicht mehr im Pool“ und in der
Auswahl „Map nicht mehr im Pool – bitte neu wählen“, oben steht, welche Wochen es betrifft. Das Speichern anderer Wochen schickt sie
unverändert mit; erst neu wählen oder ausdrücklich leeren nimmt sie heraus. `veto_preset_missing` führt hierher.

**Regelwerk:** Baustein `[[baustein:veto]]` nach dem Muster der Bausteine aus den Einstellungen (#2269: Daten und Darstellung in
`league_rule_facts.veto_data`/`render_veto`, registriert in `league_rule_blocks.BLOCKS`, eingefroren als `{label, source, data}`):
Team-A-Regel, Zeit je Schritt und die Schritte als Liste („1. Team A sperrt eine Map (Stellung)“, „3. Team A wählt Map 1 (Stellung)“,
„11. Die übrige Map wird Map 3 (Kontrolle)“); aus heißt „*In dieser Season gibt es kein Veto – die Maps werden beim Ergebnis eingetragen.*“.
Dazu die Variablen `{{veto.step_seconds}}` („60 Sekunden“) und `{{veto.team_a}}` („das Heimteam laut Spielplan“ / „per Los je Spiel“).
Vorgabe der Woche (#2326): Der Baustein nennt den Schritt („9. Die Liga-Leitung gibt Map 3 je Spielwoche vor (Kontrolle)“) und die Regel
dazu als eigenen Punkt (gilt für alle Spiele der Spielwoche, auch ein verschobenes; nicht sperrbar, nicht wählbar; ohne Vorgabe beginnt
das Veto nicht). **Welche Map es je Woche ist, steht nicht im Baustein**, sondern in der Variable `{{veto.presets}}`
(`league_rule_facts.veto_presets_text`) – so löst eine neue Vorgabe nur dort „Regelwerk muss freigegeben werden“ aus, wo ein Regelwerk
die Variable verwendet, und die Regel selbst bleibt freigegeben.
Beides ist Teil von Fingerabdruck und Vorschlag: Eine geänderte Vorlage löst „Regelwerk muss freigegeben werden“ aus (`data_changes`,
`pending_release`), die veröffentlichte Fassung zeigt bis zur Freigabe ihren Stand von damals.

**App und TV:** lesen weiter `status` und `started_at`; `mobile/` unverändert. Die TV-Ansicht des Vetos kommt mit D.4 (`/display/veto/<Spiel>`). **Audit-Aktionen neu:** `match.veto.start`,
`match.veto.step`, `match.veto.done`, `match.veto.lead`, `league.season.veto_rules`; seit #2326 `match.veto.waiting`, `match.veto.ready`, `match.veto.ready_side`
und `league.season.veto_presets`.

### D.4 Veto live (#1651)

Die Live-Oberfläche des Vetos aus D.3 für beide Captains, Zuschauer und TV. **Der Zustandsautomat bleibt unverändert** (`league_veto`:
Start, Zug, Zeit, Leitung) - D.4 liest nur, dazu kommt die Erinnerung „Map-Veto wartet“. **Migration: keine.** Kein WebSocket: Live
heißt kurzer Abruf, dazu der Änderungsstrom (ein Zug ist ein `POST`, der Strom meldet ihn).

**Kurzer Abruf** `GET /api/matches/{id}/veto` (`routes/league_veto_routes.py`, `?display=1`, `?key=`): der Veto-Block ohne die ganze
Matchseite, dazu `now` (Serverzeit), `state` (Stand des Check-ins, nur Beteiligte) und `match` (`{id, tournament_id, tournament_title,
matchday_label, scheduled_at, sides[]}` - was die öffentliche Matchseite ohnehin zeigt; `tournament_id` grenzt am TV den Änderungsstrom
auf die Staffel ein). Ohne Vorlage an der Staffel oder bei klassischen Spielen
`{veto: null}`.

| Wer | Was | Schreibt |
| --- | --- | --- |
| Beteiligte (Captain, Vertreter, Kader - wie `involved` der Matchseite) und Leitung (`matches`) | derselbe Block wie `checkin.veto` der Matchseite (`league_veto.live_block`) | wie die Matchseite: `ensure_started`, `settle_due`; dazu `mark_seen` für die eigene Seite (siehe Erinnerung) |
| alle anderen, `display=1` (TV) und mit `key` | die Sicht für Zuschauer (`league_veto.spectator_view`) | nichts - Start und Fristen löst der Aufruf der Beteiligten bzw. der Job (`league_veto`, alle 10 Sekunden) |

Sichtbarkeit wie die Matchseite (`_assert_match_visible`: Staffel bzw. Season - die Season reicht ihre Sichtbarkeit an die Staffeln
weiter, `staffel_visibility`). Mit dem **Anzeige-Schlüssel** des Turniers (`key`, wie Turnierbaum und Stationen, `DISPLAY_GRANT`) auch
ohne Anmeldung und für Staffeln „Nur Mitglieder“, aber **nie** für eine Staffel im Entwurf oder eine interne (Season „aus“ bzw. „nur
Verwaltung“: `internal`, nicht öffentlich) - dieselbe Regel wie beim Event-TV (`tv_display.shown_on_event_tv`). Ein unbekanntes Spiel,
ein falscher, widerrufener oder fremder Schlüssel und eine solche Staffel antworten gleich (403 „Dieser TV-Link gilt nicht mehr …“) - die
Antwort verrät nicht, welche Spiele es gibt; abgelaufen 403 wie beim Turnierbaum. **Limit und Zwischenspeicher** (Review): Zuschauer, TV
und Abrufe mit Schlüssel zählen je Adresse und je Schlüssel (nur ein Hash davon) höchstens 600 Abrufe je Minute (`veto_live_address`,
`veto_live_key`, 429 mit Wartezeit). Die Zuschauer-Sicht gilt 2 Sekunden für alle (`SPECTATOR_CACHE_SECONDS`, je Spiel), solange sich am
Spiel nichts geändert hat - der Schlüssel ist `updated_at` und der Stand des Vetos aus dem frisch gelesenen Spiel, ein neuer Zug ist also
sofort sichtbar; `server_now` und `current.remaining_seconds` setzt jeder Abruf neu. Beteiligte und Leitung gehen nie über Limit oder
Zwischenspeicher. **Zuschauer-Sicht:** `own_turn`/`can_pick` falsch,
`own_side`, `options`, `lead`, `start`, `blocked` leer, bei einer Pause ohne `paused.reason` (den Grund schreibt die Leitung frei) und mit
`pick_hint` „Das Veto ist pausiert – die Liga-Leitung setzt es fort.“; vor dem Start nur die Vorgabe der Woche. Personen stehen nie im
Block, nur die Namen der Seiten. Die Matchseite liefert Zuschauern denselben Block als `veto_view` (nur ohne `checkin`); Beteiligte
bekommen `veto_view: null`.

**Neue Felder im Veto-Block** (Matchseite und Abruf, nur lesend): `plan[]` - der ganze Ablauf als Zeitleiste, je Schritt der Vorlage
`{index, number, kind, mode, mode_label, mode_icon_url?, side ("A"|"B"|null), name, position, state ("done"|"current"|"open"), map_id,
map_name, map_image_url, via}` (`league_veto._plan_rows`, ohne Personen); `remaining[].maps[].side` (welche Seite gesperrt bzw. gewählt
hat); `own_side` (die eigene Seite, sonst `null`); `server_now` (ISO, Zeitpunkt der Antwort).

**Takt** (`frontend/src/lib/leagueVeto.js`, `vetoPollMs`; `hooks/useVetoPolling.js`): läuft 2 s, Pause 5 s, Warten auf „Bereit“ oder die
Vorgabe 3 s (nur mit beiden Seiten eingecheckt), sonst nie; im Hintergrund-Tab (`document.hidden`) gar nicht, beim Zurückkommen
(`visibilitychange`) sofort einmal; kurz nach der Frist (800 ms) einmal extra, dann steht die Zufallswahl. Die Matchseite übernimmt die
Antwort in den geladenen Stand (`mergeLiveVeto`): Bleiben Stand und Status gleich, ersetzt sie nur den Veto-Block; beginnt oder endet das
Veto, lädt die Seite einmal ganz (Start-Knopf, Meldeformular). Der TV fragt vor dem Start und nach dem Ende alle 10 Sekunden.

**Countdown nach der Serverzeit:** Abstand Serveruhr - Geräteuhr aus `server_now` (`vetoClockOffset`, wie `seasons/clock.serverOffset`),
die Frist des Servers wird in Geräte-Zeit umgerechnet (`vetoDeadline(block, offset)`) - ein Gerät, das Minuten nachgeht, zählt trotzdem
richtig. Läuft die Zeit ab, steht „Zeit um“; gewählt wird nur auf dem Server (Nr. 23).

**Darstellung** (`components/tls/league/VetoLive.jsx`, Regeln in `index.css` „Map-Veto live“, TV in `tv.css`): Map-Karten mit Bild im Stil
der Veto-Karten der Team-Liga (`maps.css`, #1616); Team A blau (`--tls-brand`), Team B orange (eigenes Rot-Orange `--tls-veto-b`, 255 112 32 in
`styles/system.css` - bewusst keine Status-Farbe: Warn-Orange, Rot und Gold heißen schon Achtung, läuft bzw. Decider, Violett ist die Art
„Event“; Kontrast auf dem Grund 7,2 : 1, als Schild mit dunkler Schrift 7,4 : 1), Decider gold, Vorgabe der
Woche grün. Zustände: offen; gesperrt (gedimmt, leicht abgesenkt, Bann-Symbol, „gesperrt von …“); gewählt (Schild „Map N“ in der Farbe
der Seite); Decider; Vorgabe der Woche (wie #2326). Ist die eigene Seite am Zug, sind die Karten des laufenden Modus die Auswahl
(`veto-option-*`), nicht wählbare ausgegraut mit Hinweis. **Detail-Runde:** gestaffelter Aufbau (40 ms je Karte), Anheben eigener
wählbarer Karten unter dem Zeiger (nur `hover: hover` und `pointer: fine`), Nachgeben beim Antippen, einmaliges Aufleuchten jeder Wahl und
jeder Aktion der Gegenseite (die eigene Sperre dimmt nur; Zuschauer sehen jede Aktion als neu; `freshCards`), ein nachzeichnender Rahmen
um den Modus des laufenden Zugs (vier Kanten, `scale`). Bewegt werden nur `transform` (auch `translate`/`scale`) und `opacity`, mit den
Bewegungs-Variablen; „Bewegung reduzieren“ (bzw. am TV „Bewegung aus“) zeigt alles sofort, der Ring läuft dann ohne Bild-Schleife.
Countdown: Ring und Restzeit, die letzten 10 Sekunden rot mit Sanduhr und „gleich vorbei“ (auch ohne Farbe und ohne Bewegung lesbar), der
Ring atmet dazu ruhig (nur ohne „Bewegung reduzieren“). **Ablauf-Leiste:** jeder
Schritt mit Art, Seite, Modus und Ziel; fertige zeigen die Map (Zufallswahl mit Symbol), der laufende ist markiert und rückt in der Leiste
in die Mitte (nur die Leiste scrollt). **Stabile Schlüssel:** Karten `Modus:Map`, Schritte nach Index, Rahmen nach Schritt - der Abruf
baut nichts neu auf, spielt nichts ab, der Fokus bleibt.

**Barrierefreiheit:** Karten sind Knöpfe mit Namen und Zustand („Hafen: offen – antippen zum Sperren“); Schritte der Leiste mit Satz
(„Schritt 2 von 11: Falken sperrt eine Map (Stellung) – läuft“, `aria-current="step"`); der Countdown sagt höflich nur bei 30, 10 und 5
Sekunden und beim Ablauf an; der letzte Schritt steht in einer höflichen Ansage.

**Zuschauer und TV:** Die Matchseite zeigt Zuschauern das laufende Veto nur lesend (`readOnly`, ohne Auswahl, Eingriff und Bereit-Block).
**TV** `/display/veto/<Spiel>` (`pages/display/VetoTVPage.jsx`, fragt immer mit `display=1`): ohne Schlüssel sichtbar wie die
Matchseite (öffentliche Staffel ohne Anmeldung, „Nur Mitglieder“ nur angemeldet); mit `?key=` (Anzeige-Schlüssel des Turniers aus TV &
Beamer) auch ohne Anmeldung für Staffeln „Nur Mitglieder“ - nie für Entwurf oder interne Staffel (siehe oben); ein ungültiger Schlüssel
zeigt „Dieser TV-Link gilt nicht mehr“ und nichts vom Inhalt. Links wer am Zug ist mit großem Countdown, rechts das Brett je Modus,
darunter der Ablauf; nach dem Ende die Spielreihenfolge als große Karten; QR-Code zur Matchseite (ohne Schlüssel). Eine ältere Antwort
überschreibt nie eine neuere (`isOlderVeto`: Serverzeit, bei gleicher Zeit die Version - wie `mergeLiveVeto` auf der Matchseite). Link
„TV-Ansicht“ im Veto-Block der Matchseite.

**Erinnerung „Map-Veto wartet“** (`league_veto.nudge_target`/`nudge_due`, Job `league_veto` nach dem Auflösen der Fristen,
`league_veto_sweep.nudge`): an Captain und Vertreter der Seite am Zug (`responsible_user_ids`), Art `match_call`, Thema Match-Erinnerungen,
`meta.reason` `veto_turn`, Schlüssel `veto-turn:<spiel>:<started_at>:<neustarts>:<schritt>:<seite>` - **höchstens eine je Schritt und
Seite** (Merker `flow.veto_nudge = {key, at}` mit Bedingung auf Version und Schlüssel). `<neustarts>` zählt die Eingriffe „Schritt zurück“
und „Neu starten“ in `lead_log` (Review): Beginnt derselbe Schritt dadurch neu, gibt es wieder eine Erinnerung; Pause und Fortsetzen
bleiben derselbe Schritt. Fällig, wenn: das Veto läuft, der Schritt ein Zug einer
Seite ist (nie Decider oder Vorgabe), seit **20 Sekunden** kein Zug (Zeit je Schritt minus Rest), noch mindestens **5 Sekunden** übrig,
die Staffel nicht gesperrt und die Seite das Veto **nicht offen** hat. „Offen“ heißt: Captain oder Vertreter der Seite hat in den letzten
**15 Sekunden** den kurzen Abruf gemacht - der sichtbare Tab fragt alle 2 Sekunden, im Hintergrund nie. Der Abruf vermerkt das als
`flow.veto_seen.<Anmeldung> = <Zeit>` (höchstens alle 5 Sekunden ein Schreiben, nur solange das Veto läuft, ohne Person und ohne
`updated_at`). Die Werte 20 und 5 sind die Vorgaben (`NUDGE_IDLE_SECONDS` usw. in `league_veto.py`); je Season einstellbar seit E.5 (#1647).
Satz: „Ihr seid im Map-Veto am Zug: sperrt eine Map (Stellung). Noch 35 Sekunden – danach wählt das System.“

**Datenschutz:** `flow.veto_seen` und `flow.veto_nudge` sind intern wie `flow` (keine Personen, nur Anmeldungen und Zeiten); die
Zuschauer-Sicht nennt keine Personen und keinen Grund einer Pause.

### E.5 Benachrichtigungen und Erinnerungen (#1647)

Alle Liga-Erinnerungen laufen über `create_user_notification` (Postfach, Push, auf Wunsch Discord) mit Thema `match_reminders` - jede Person
schaltet sie unter „Match-Erinnerungen“ in den Benachrichtigungs-Einstellungen ab (Web und App lesen dieselben Kategorien, keine neue).
Die Erinnerung 10 Minuten vorher (`match_reminder.py`, alle Turniere) bleibt unverändert.

**Einstellung je Season** (`reminder_rules` an `league_seasons` und Staffel, Vorgabe in `league_presets.PRESETS`, geprüft in
`services/league_reminder_rules.py`): `GET|PUT /api/admin/leagues/seasons/{id}/reminder-rules` (lesen jede Zuständigkeit, speichern
„Season konfigurieren“), gilt sofort für alle nicht gesperrten Staffeln; Gruppe `reminders` beim Übertragen. Ohne Feld gelten die Vorgaben -
ältere Staffeln erinnern also wie bisher. Verwaltung: Reiter **Termine**, Kasten **Erinnerungen** (`#erinnerungen`).

| Art | Feld (Vorgabe) | An wen | Wann, wann nicht |
| --- | --- | --- | --- |
| Spiel steht an | `upcoming` (an), `upcoming_early_hours` (24), `upcoming_late_minutes` (60) | Aufgestellte, soweit noch im Kader (ohne Aufstellung der Kader), und Captains beider Seiten, je Seite mit dem Namen der anderen; nie gesperrte Konten, laut E.3 für das Spiel gesperrte Spieler nicht (als Captain schon) | ab dem Zeitpunkt bis 30 Minuten danach (Nachholfenster); nicht bei abgesagt, gestartet, laufend, nicht zum alten Termin eines verschobenen Spiels, nicht, wenn der Termin in einer Sperrzeit liegt. Fällt nur der Zeitpunkt der Erinnerung in eine Sperrzeit (erstes Spiel nach der Pause), kommt sie trotzdem (Nr. 151) |
| Termin noch offen | `unscheduled` (an), `unscheduled_week_percent` (50 = Wochenmitte), `unscheduled_hours_before_default` (24) | Captains beider Seiten | liegt der Standardtermin früher in der Woche, spätestens so viele Stunden vor ihm; solange kein fester Termin (`schedule_source` nicht `accepted`/`manual`), einmal je Spielwoche; nicht, wenn der Standardtermin schon vorbei ist (dann „Ergebnis fehlt“ und „überfällig“, Nr. 28), nicht in einer Sperrzeit |
| Ergebnis fehlt | `result_missing` (an); Zeit weiter `schedule_rules.result_reminder_hours` | Captains beider Seiten | wie D.1; wartet, solange ein Vorfall (D.5) oder ein Verfahren (E.2) offen ist; kommt nur bis „überfällig“ (mindestens eine Stunde lang) - wer sie wieder einschaltet, löst keine Flut für alte Spiele aus. Der Lauf lädt nur Spiele, deren Erinnerung oder „überfällig“ schon fällig sein kann |
| Map-Veto wartet | `veto_turn` (an), `veto_idle_seconds` (20), `veto_min_left_seconds` (5) | Seite am Zug | wie D.4, nur mit den Werten der Season (Nr. 140) |
| Discord | `discord` (aus, Nr. 34, Nr. 148) | - | Nr. 148 (13.11.): bleibt so - Direktnachricht vom Bot nur an Personen mit Discord-Opt-in, Schalter je Season, Vorgabe aus. Aus: `meta.no_discord`, nur Postfach und Push. **Das gilt für alle vier Arten:** Auch „Ergebnis fehlt“ und „Map-Veto wartet“, die vor E.5 bei Opt-in immer als Direktnachricht kamen, schicken ohne eingeschalteten Schalter keine Discord-Nachricht mehr. Ein Liga-Kanal ist nicht vorgesehen |

Texte: „Liga-Spiel in 24 Stunden“ - „<Staffel>: gegen <Gegner> am Sa 14.11. 20:00 Uhr.“ (Wiener Zeit); „Termin noch offen“ - „Noch kein
Termin vereinbart. Bitte auf der Matchseite einen Termin vorschlagen oder annehmen – ohne Einigung gilt der Standardtermin …“.

**Kein Doppelversand:** Jede Liga-Erinnerung trägt `meta.dedupe_key` (`league-upcoming:<spiel>:<termin>:<art>`,
`league-unscheduled:<spiel>:<wochenbeginn>`, `result-reminder:…`, `veto-turn:…`) und `meta.unique_dedupe`; `create_user_notification`
schreibt den Schlüssel dann auch als `unique_dedupe_key`. Der eindeutige Teilindex `notifications.user_unique_dedupe` (`user_id` +
`unique_dedupe_key`, nur Zeilen mit Schlüssel, `AUDIT_UNIQUE_INDEXES`) lässt je Person nur eine Zeile zu: Laufen zwei Jobs gleichzeitig,
verliert der zweite beim Schreiben (`DuplicateKeyError`) und schickt weder Push noch Discord. Für diese Zeilen gilt keine Abkühlzeit - der
Schlüssel ersetzt sie -, und sie zählen auch nicht in die Abkühlzeit anderer Erinnerungen („Match startet in 10 Minuten“ kommt weiter).
Merker am Spiel: `matches_v2.reminder_notes.<art>` hält den zuletzt erledigten Schlüssel; spätere Läufe lösen die Empfänger dann nicht
mehr auf. Er wird erst nach einem fehlerfreien Lauf gesetzt; ein neuer Termin ergibt einen neuen Schlüssel und damit eine neue Erinnerung.

**Veto-Sekunden:** `veto_idle_seconds` muss kleiner sein als die Zeit je Schritt (`veto_rules.step_seconds`) minus
`veto_min_left_seconds`, sonst käme die Erinnerung nie - die Route antwortet dann mit 422 und nennt den Höchstwert.

**Job:** „Spiel steht an“ und „Termin offen“ laufen im Fristen-Job (`match_deadline_sweep` → `league_reminders.sweep`, jede Minute, dieselben
laufenden Turniere), „Ergebnis fehlt“ in `league_schedule_sweep.overdue`, „Map-Veto wartet“ in `league_veto_sweep.nudge`.

**App:** keine Änderung - Push und Glocke kommen über den bestehenden Weg (`kind` `match_reminder`, `match_schedule`, `match_call`).

### D.5/E.2-Vertrag: Vorfälle, Verfahren und Nachweise (#2360)

Regelwerk v2 § 9, § 9a, § 10, § 12, § 13 und Anlage C; Entscheidungen Nr. 24, 29, 30, 31, 41, 45, 63, 103, 109, 121 und 129–136.
Dieser Abschnitt ist der gemeinsame Vertrag für **D.5 Vorfälle** und **E.2 Proteste** (#1619). Gebaut ist davon mit #2360 nur der
**Nachweis-Baustein** (Unterabschnitt „Nachweise“); alles andere legt Namen, Felder und Regeln fest, an die sich beide Pakete halten.
Nur Liga-Staffeln (Turnier mit `league_context`). **Turniere bleiben, wie sie sind:** „Problem melden“ mit 30 Minuten
(`match_disputes.DISPUTE_WINDOW_MINUTES`), ein Foto je Meldung, 30 Tage Aufbewahrung. **Migration: keine**, jedes Feld ist optional.

#### Season-Felder

Alle Felder stehen an `league_seasons` und an der Staffel (`tournaments`). Zur Laufzeit zählt der Wert der Staffel, ohne Feld der
der Season, ohne beides die Vorgabe aus `services/league_presets.PRESETS` (die **eine** Quelle für Vorgaben, ein Blatt-Modul;
`league_rule_vars.PRESETS` ist derselbe Wert; D.5 und E.2 tragen ihre neuen Felder dort ein). Liga N weicht nicht ab (kein `overrides`-Eintrag). Übertragen wird in zwei eigenen Gruppen von `SYNC_GROUPS`, die wie
`checkin` auch in einer laufenden Season gelten, nicht in einer gesperrten Staffel: `incidents` (D.5) und `protests` (E.2). Jeder Vorfall
und jedes Verfahren **speichert seine berechneten Fristen**; eine geänderte Einstellung wirkt nur auf neue Fälle.

| Feld | Typ | Vorgabe | Paket | Bedeutung |
| --- | --- | --- | --- | --- |
| `map_break_after` | int 1–7 | 2 | D.5 | reserviert (#2269): Standardpause nach dieser Map (Anlage C.3) |
| `map_break_minutes` | int 0–60 | 5 | D.5 | reserviert: Dauer der Standardpause |
| `incident_answer_minutes` | int 1–120 | 10 | D.5 | neu: Antwortzeit der Gegenseite auf einen Vorfall (Nr. 131); läuft ohne Ruhen, sie liegt mitten im Spiel |
| `incident_quota_per_map` | int 0–5 | 1 | D.5 | neu: Rehosts und technische Pausen je Team und Map (§ 9.6) |
| `clarification_mode` | `"continue"` \| `"pause_series"` | `"continue"` | D.5 | neu: Serie bei Map „in Klärung“ (Nr. 132) |
| `protest_hours` | int 1–336 | 48 | E.2 | reserviert: Protestfrist ab Bestätigung des Ergebnisses (Nr. 129, 63) |
| `statement_hours` | int 1–336 | 48 | E.2 | neu: Frist der Gegenseite für die Stellungnahme, ab Benachrichtigung (Nr. 133) |
| `protest_target_hours` | int 1–720 | 72 | E.2 | neu: Zielfrist der Leitung ab „übernommen“ (Nr. 135); danach Erinnerung und Eskalation, nie eine automatische Entscheidung |
| `protest_escalate_hours` | int 1–336 | 24 | E.2 | neu (Entscheidung Fabian 12.11.): so lange nach der Zielfrist geht ein offenes Verfahren an `manage` |
| `appeal_hours` | int 1–336 | 48 | E.2 | reserviert: Einspruchsfrist ab Bekanntgabe der Entscheidung (Nr. 41, 45); E.3 nutzt dasselbe Feld für Strafen |
| `moss_upload_hours` | int 1–168 | 24 | E.2 | neu: Frist für eine angeforderte MOSS-Datei (§ 9a.3) |
| `protest_reasons` | `[{key, label, ask_notified}]`, 1–20 | siehe unten | E.2 | neu: Gründe zum Antippen (Nr. 134); `ask_notified` stellt die Pflichtfrage „sofort hingewiesen?“ |
| `contested_result_mode` | `"counts"` \| `"excluded"` | `"counts"` | E.2 | neu: angefochtenes Ergebnis in der Tabelle (Nr. 30) |
| `evidence_keep_days` | int 0–365 | 30 | E.2 | reserviert: Aufbewahrung der Nachweise nach Season-Ende (Nr. 31, 136); gelesen seit #2360 |

Vorgabe für `protest_reasons`: `wrong_result` „Falsches Ergebnis“, `rule_violation` „Regelverstoß“, `equipment` „Ausrüstung“
(`ask_notified`), `lobby` „Lobby und Einstellungen“ (`ask_notified`), `player` „Spielberechtigung eines Spielers“ (`ask_notified`),
`cheating` „Cheat-Verdacht“, `technical` „Technik“, `other` „Sonstiges“. Die vier Schlüssel von „Problem melden“
(`match_disputes.CATEGORIES`) bleiben darin erhalten, das Alt-Feld `category` wird weiter mitgeschrieben.

**Fristen in Stunden ruhen in Sperrzeiten** (Nr. 29, 133): gerechnet wird mit `matchday_schedule.response_deadline(tournament, start, hours,
rests=...)` (Sperrzeiten und Sperrwochen zählen nicht mit; `rests=True` für Fristen der Spieler, `rests=False` für die der Leitung, siehe
„Staffel: Absage zurücknehmen“, #2766), gespeichert als ISO-Zeit am Fall. Neue Variablen für den Regeltext kommen mit dem
jeweiligen Paket nach dem Muster der reservierten (`incident.answer_minutes`, `statement.hours`, `protest.target_hours`, `moss.upload_hours`).

#### Vorfälle: `matches_v2.incidents[]` (D.5)

Eine Seite meldet einen Vorfall mit Vorschlag, die Gegenseite stimmt zu oder lehnt ab; ohne Einigung entscheidet die Leitung (Nr. 24, 131).

| Feld | Typ | Bedeutung |
| --- | --- | --- |
| `id` | str | Kennung, Bezug für Nachweise (`context.kind` `incident`, bei MOSS auch `moss`) |
| `position` | int 1…Best of | Map-Position wie in `planned_games[]` und `games[]` |
| `kind` | `disconnect` \| `rehost` \| `pause` \| `moss_crash` \| `restart_early` \| `replay` \| `other` | Art des Vorfalls |
| `between_maps` | bool | nur bei `pause`: die Map-Pause nach Anlage C.3. Sie wird **nur dokumentiert** (`minutes`), ohne Vorschlag, Antwort und Kontingent, Stand sofort `agreed` |
| `reported_by` | `{registration_id, user_id}` | meldende Seite und Person; die Leitung meldet mit `registration_id: null` |
| `at` | ISO | Zeitpunkt der Meldung |
| `score` | `{<registration_id>: int}` \| null | Stand beim Vorfall (Runden bzw. Punkte), `round` (int) und `players` (`[user_id]`, betroffene Personen) dazu optional |
| `note` | str ≤ 500 | Beschreibung, Ursache soweit bekannt |
| `proposal` | `continue_at_score` \| `rehost` \| `restart` \| `replay` | Vorschlag: beim Stand fortsetzen, Rehost beim Stand, Neustart in der frühen Phase (Anlage C.1, Nr. 103), Wiederholung der Map |
| `state` | `proposed` \| `agreed` \| `rejected` \| `expired` \| `in_review` \| `decided` \| `withdrawn` \| `closed` | siehe Ablauf |
| `answer_deadline` | ISO | `at` + `incident_answer_minutes` |
| `answer` | `{registration_id, user_id, at, note}` \| null | Antwort der Gegenseite |
| `review_cause` | `rejected` \| `expired` \| `lead` | warum die Leitung entscheidet; `lead`: sie hat den Vorfall selbst aufgenommen (Nr. 146) |
| `counts_quota` | bool | zählt gegen das Kontingent: `rehost` und `pause` (ohne `between_maps`) ja, `moss_crash` nie (§ 9a.6), alle anderen nein |
| `decision` | `{outcome, registration_id, reason, by, at, conflict_reason, missing_positions, surplus_positions, settled_at, settled_by, settle_reason}` \| null | Entscheidung der Leitung: `outcome` `continue_at_score` \| `rehost` \| `restart` \| `replay` \| `awarded` \| `no_action`; `registration_id` nur bei `awarded`; `reason` Pflicht (mindestens fünf Zeichen); `missing_positions` und `surplus_positions` (`[int]`) setzt die Leitung erst im Schritt „Serie feststellen“ (`settled_at`, `settled_by`, `settle_reason`), siehe „Fehlende und überzählige Maps“ |
| `voided` | `{mode, map_id, score, round, at}` \| null | die für ungültig erklärte Erstaustragung bei `restart` oder `replay` |
| `closed_at` | ISO \| null | gesetzt mit `agreed`, `decided`, `withdrawn` oder `closed` |
| `close_reason` | `match_ended` \| `lead` | nur bei `closed`: Das Spiel endete ohne Austragung, oder die Leitung hat den Vorfall ohne Entscheidung geschlossen; dann dazu `close_note` (Begründung, Pflicht) und `closed_by` |

- **Ablauf:** `proposed` → `agreed` (Gegenseite stimmt zu) oder `withdrawn` (meldende Seite zieht zurück, nur solange `proposed`
  **und die Antwortzeit läuft** - danach liegt der Vorfall bei der Leitung, auch wenn der Zeit-Job ihn noch nicht weitergereicht hat).
  Lehnt die Gegenseite ab (`rejected`) oder antwortet sie bis `answer_deadline` nicht (`expired`, Zeit-Job), geht der Vorfall im selben
  Schritt auf `in_review`; `rejected` und `expired` sind keine Ruhezustände, der Grund steht in `review_cause`. `in_review` → `decided`
  durch die Leitung (`disputes` oder `results`, Befangenheit wie B.1). `closed` beendet einen offenen Vorfall **ohne** Entscheidung
  über die Map (siehe „Geschlossen ohne Entscheidung“). Offen ist ein Vorfall, solange er nicht `agreed`, `decided`, `withdrawn`
  oder `closed` ist.
- **Kontingent** (§ 9.6): je Team und Map zählen die eigenen Vorfälle mit `counts_quota` in `agreed` oder `decided`. Das System zählt und
  zeigt „1 von 1 genutzt“ beiden Seiten und der Leitung; ein weiterer Vorfall bleibt meldbar, braucht aber die Zustimmung der Gegenseite
  und geht sonst an die Leitung. Nichts wird automatisch verweigert oder bestraft (§ 13.1).
- **Eine Map zählt nie doppelt** (§ 9.4, Anlage C.2.7): `games[]` trägt je Position genau **eine** geltende Austragung. Wird eine Map neu
  gestartet oder wiederholt, steht die ungültige Erstaustragung nur in `incidents[].voided`; der geltende Eintrag in `games[]` bekommt
  `status: "replayed"`, `replay_reason` (C.3) und neu `incident_id`. Kein Leser von `games[]` (Tabelle, Konsens, App) sieht die
  Erstaustragung.
- **Map-Stand „in Klärung“:** Quelle ist der Vorfall, kein zweites Feld. Eine Position ist in Klärung, solange ein Vorfall dieser
  Position `in_review` ist und das Spiel nicht zu Ende ist. Die Matchseite liefert im Block `league` je Position `map_state`: `open` \| `in_clarification` \| `replayed` \|
  `awarded` \| `played`, dazu `incidents[]` für Beteiligte und Leitung.
- **Wie zählt die Map vor der Entscheidung?** Gar nicht (Nr. 132). Solange eine Position in Klärung ist, wird kein Ergebnis des Spiels
  gültig: Melden bleibt möglich, **Bestätigen und die Frist-Automatik (`result_confirm_hours`) ruhen**, das Spiel ist nicht `completed`
  und steht nicht in der Tabelle. `games[]` am Spiel entsteht wie bisher erst mit dem gültigen Ergebnis.
  `clarification_mode` `continue` (Vorgabe): die Serie läuft unter Vorbehalt weiter, die Seiten spielen und melden die übrigen Maps;
  nach der Entscheidung gilt eine zu Ende gespielte Map wie gemeldet (`no_action`), eine abgebrochene wird beim festgehaltenen
  Stand zu Ende gespielt (`continue_at_score`, `rehost`), die Map wird wiederholt (`restart`, `replay`) oder zugesprochen
  (`awarded` → `games[].decision: "awarded"`). `pause_series`: keine weitere Map beginnt, Meldungen mit einer
  späteren Position lehnt der Server mit 409 ab, bis entschieden ist. Die Leitung kann die Serie in beiden Fällen jederzeit aussetzen
  oder neu ansetzen (Anlage C.2.6).
- **Keine Zusatz-Map auf Vorrat** (Entscheidung Fabian 11.11.): Unter Vorbehalt geht die Serie mit der nächsten Position weiter.
  Niemand spielt vorsorglich eine Map mehr, das System verlangt keine und nimmt keine an (Best of bleibt die Obergrenze der
  Positionen). Für den **vorläufigen** Stand der Serie gilt bis zur Entscheidung:
  - Eine **zu Ende gespielte** Map in Klärung zählt vorläufig wie gemeldet. Strittig ist ihre Wertung, nicht ihr Endstand.
  - Eine **nicht zu Ende gespielte** Map (Abbruch, offener Neustart, offene Wiederholung) hat keinen Sieger und zählt vorläufig
    für **keine** Seite. Sie wird nicht „wie gemeldet“ behandelt: Zu melden gibt es nur den Stand beim Abbruch
    (`incidents[].score`), kein Ergebnis. Die Seiten spielen die übrigen Positionen, solange die Serie ohne diese Map nicht
    entschieden ist.
- **Fehlende und überzählige Maps** stehen oft erst fest, wenn die Wiederholung gespielt ist - nicht schon mit der Entscheidung
  über den Vorfall. Darum zwei Schritte der Leitung (`results` oder `disputes`, nicht befangen):
  1. **Entscheidung** über den Vorfall (`decision.outcome`, `reason`). Lautet sie `restart` oder `replay`, setzt die Leitung die Map
     an; gespielt und gemeldet wird sie auf dem üblichen Weg (Termin, Melden, Bestätigen). `missing_positions` und
     `surplus_positions` bleiben dabei leer. Das Spiel bleibt offen: kein gültiges Ergebnis, nicht in der Tabelle.
  2. **Serie feststellen**, sobald alle angesetzten Maps gemeldet sind (oder gleich mit der Entscheidung, wenn nichts mehr zu
     spielen ist, etwa bei `continue_at_score`, `no_action` oder `awarded`): Erst jetzt trägt die Leitung
     `decision.missing_positions` und `decision.surplus_positions` ein, mit `settled_at`, `settled_by` und dem Pflichttext
     `settle_reason`.
     - `missing_positions`: Die Serie ist auch mit dem jetzt geltenden Stand nicht entschieden. Die Leitung setzt die fehlende
       Position an; nach ihrer Meldung stellt sie die Serie erneut fest.
     - `surplus_positions`: Mit dem jetzt geltenden Stand war die Serie schon entschieden, bevor eine unter Vorbehalt gespielte
       Map begann. Diese Maps **zählen nicht**: Sie kommen nicht in `games[]`, stehen in keiner Tabelle und keiner Map-Differenz,
       und die Matchseite zeigt sie wie nicht gespielte Positionen mit dem Hinweis „zählt nicht (Entscheidung der Leitung)“.
       Es bleibt bei der Regel „keine Map nach der Entscheidung der Serie“ (C.3).
  Gültig wird das Ergebnis (Bestätigen, Frist-Automatik, Tabelle) erst, wenn die Serie festgestellt ist und keine Position mehr fehlt.

**Gebaut mit D.5 (#1619):** `services/league_incidents.py` (Abläufe) und `services/league_incident_rules.py` (Regeln ohne
Datenbank, Blatt-Modul), Routen in `routes/league_incident_routes.py`, Oberfläche `components/tls/league/IncidentPanel.jsx` (Sätze
und Prüfung in `lib/leagueIncidents.js`). Was über die Tabelle oben hinaus gilt:

- **API** (nur Spiele einer Liga-Staffel, sonst 404; gesperrte Staffel 423; alle unter der Schreibsperre des Turniers):

  | Aufruf | Wer | Wirkung |
  | --- | --- | --- |
  | `POST /api/matches/{id}/incidents` | Captain, Vertreter, wer angemeldet hat; sonst die Leitung mit `results` oder `disputes` (nicht befangen) | meldet: `position`, `kind`, `proposal`, freiwillig `score`, `round`, `players`, `note`; die Map-Pause mit `between_maps: true` und `minutes` |
  | `POST …/incidents/{incident_id}/answer` | die Gegenseite | `{accept, note}`: `agreed` oder im selben Schritt `in_review` |
  | `POST …/incidents/{incident_id}/withdraw` | die meldende Seite | nur solange `proposed` und die Antwortzeit läuft; danach 409, der Vorfall läuft im selben Schritt ab |
  | `POST …/incidents/{incident_id}/decision` | Leitung, nicht befangen (Superadmin mit `conflict_reason`) | `{outcome, registration_id, reason, settle?}`; `settle` stellt die Serie gleich fest (nie bei `restart`, `replay`) |
  | `POST …/incidents/{incident_id}/settle` | Leitung, nicht befangen | `{missing_positions, surplus_positions, reason}`, wiederholbar, bis das Ergebnis gilt; nach `restart` oder `replay` erst, wenn danach neu gemeldet ist (sonst 409) |
  | `POST …/incidents/{incident_id}/close` | Leitung, nicht befangen (Superadmin mit `conflict_reason`) | `{reason}` (Pflicht): schließt einen **offenen** Vorfall ohne Entscheidung über die Map (`closed`, `close_reason: "lead"`) |

  Antwort jeweils `{incident_id, state, result_confirmed, hold}`; `hold` nennt, was das Ergebnis jetzt aufhält - aus **allen**
  Vorfällen des Spiels, nicht nur aus dem eben bearbeiteten. Gelesen wird über den Block `league` der Matchseite:
  `map_state` (`[{position, state, surplus?}]`, für alle), `incidents` und `incident_info` (Rechte, Auswahl, Kontingent, `hold`,
  `server_time`; nur Beteiligte und Leitung). Je Vorfall stehen dort die Rechte der Person (`can_answer`, `can_withdraw`,
  `can_decide`, `can_settle`, `can_close`) und `awaits_replay`. Eine befangene Leitung sieht wie ihre Seite und bekommt
  `incident_info.conflict`.
- **Was ein Ergebnis aufhält** (`league_incidents.result_block`, eine Stelle für Bestätigen und Frist-Automatik). `hold` ist
  `{code, position, text}`, geprüft in dieser Reihenfolge:

  | `code` | Wann | Wer ist dran |
  | --- | --- | --- |
  | `in_review` | ein Vorfall ist in Klärung | die Leitung entscheidet |
  | `proposed` | ein Vorfall wartet auf die Antwort der Gegenseite - ein **offener** Vorfall hält also schon vor `in_review` auf (Nr. 146) | die Gegenseite |
  | `rereport` | eine Map wird neu gestartet oder wiederholt, und seither ist nicht neu gemeldet | beide Seiten melden die Serie neu |
  | `unsettled` | entschieden, die Serie aber nicht festgestellt | die Leitung stellt fest |
  | `missing` | festgestellt mit `missing_positions` | die Seiten spielen die Map, die Leitung stellt erneut fest |

  So ist ein Spiel mit einer Map in Klärung nie `completed`. Ist das Spiel zu Ende, hält kein Vorfall mehr etwas auf.
  **Die Leitung** trägt über `/result` nur dann nicht ein, wenn ein Vorfall **offen** ist (`in_review`, `proposed`: 409 mit dem
  Satz, was fehlt). Ist entschieden, darf sie eintragen - ihr eingetragenes Ergebnis **stellt die Serie fest**: Sobald es gilt
  (mit Ergebnis-Fenster erst nach dessen Ablauf), bekommt jede entschiedene, noch nicht festgestellte Serie `settled_at`,
  `settled_by` und den festen Grund `settle_reason: "result_entered"` (`league_incidents.settle_by_result`, Protokoll
  `match.incident.settle` mit `by_result`, keine eigene Nachricht). Die Matchseite liefert dafür `decision.settled_by_result`
  und zeigt „Serie festgestellt: Die Liga-Leitung hat das Ergebnis eingetragen.“ „Rückgängig“ nimmt genau diese Feststellung
  wieder zurück; eine im Formular getroffene bleibt. Eine spätere Korrektur eines beendeten Spiels hält kein Vorfall auf.
- **Neustart und Wiederholung: Es zählt nur, was danach gemeldet ist.** Mit der Einigung oder Entscheidung auf `restart` oder
  `replay` steht in `voided.at`, ab wann die Erstaustragung ungültig ist. Jede frühere Meldung beschreibt diese ungültige
  Austragung und zählt nicht mehr (`league_incident_rules.current_reports`) - für die Übereinstimmung beider Seiten, für die
  einzelne Meldung der Frist-Automatik und für die Prüfung nach jedem Schritt. Bis neu gemeldet ist, hält `rereport` auf; beide
  Seiten und die Leitung lesen „Map N wird wiederholt – danach meldet ihr die Serie neu. Frühere Meldungen zählen nicht mehr.“
  (Matchseite und Nachricht zur Einigung bzw. Entscheidung). „Serie feststellen“ gibt es erst nach der neuen Meldung
  (`awaits_replay`) - oder die Leitung trägt das Ergebnis selbst ein.
- **Nach jedem Schritt** (Zustimmen, Zurückziehen, Entscheiden, Feststellen, Schließen): Hält nichts mehr auf und stimmen die
  **noch zählenden** Meldungen beider Seiten überein, gilt das Ergebnis sofort - das Bestätigen hat nur geruht. Nach `restart`
  oder `replay` wird also mit dem Schritt selbst nie etwas gültig: Es gibt noch keine Meldung von danach. Die Frist-Automatik
  (eine einzelne Meldung) rechnet frühestens ab dem Ende des letzten Vorfalls bzw. der Feststellung (`confirm_clock`), nicht ab
  der Meldung.
- **Geschlossen ohne Entscheidung** (`closed`, Nr. 146):
  - *Das Spiel ist zu Ende, ohne dass der Vorfall abgeschlossen wurde* (`forfeit`, `cancelled`, `archived`, `bye`, `completed`): Offene Vorfälle
    gelten sofort in jeder Sicht als geschlossen (`close_reason: "match_ended"`), **ohne Nachricht** - es gibt nichts mehr zu
    beantworten oder zu entscheiden. Der Zeit-Job lässt sie nicht mehr ablaufen und schreibt den Stand fest, ebenso der nächste
    Schritt an einem Vorfall dieses Spiels (er antwortet mit 409) - aber erst nach der Rechteprüfung des Aufrufs: Wer den Schritt
    nicht tun darf, schreibt auch so nichts. „In Klärung“ verschwindet öffentlich, „Mein Dienst“ nennt das Spiel nicht mehr.
  - *Die Leitung schließt* (`…/close`, `close_reason: "lead"`, Begründung Pflicht): beide Seiten bekommen „Vorfall geschlossen“,
    die Begründung steht auf der Matchseite. Gedacht für den Fall, dass über die Map nichts mehr zu entscheiden ist - etwa bevor
    das Spiel kampflos gewertet wird.
- **Kampflos erst nach dem Vorfall** (Nr. 146): „Kampflos“ (`POST /api/matches/{id}/forfeit`), „Nicht erschienen“ (Bestätigen eines
  Vorschlags) und „Beide nicht erschienen“ lehnt der Server mit 409 ab, solange ein Vorfall offen ist: „Zu Map N ist ein Vorfall
  offen. Bitte zuerst über den Vorfall entscheiden oder ihn schließen – erst dann lässt sich das Spiel kampflos werten.“
  „Verlängern“ bleibt möglich.
- **Das gültige Ergebnis** (`league_incidents.finalize`, beim Bestätigen, in der Frist-Automatik und nach der Feststellung): Eine
  Position mit Neustart oder Wiederholung bekommt `status: "replayed"`, `replay_reason` und `incident_id`; eine zugesprochene
  Position Sieger, `decision: "awarded"`, keine Punkte und `incident_id`; Positionen in `surplus_positions` und jede Position nach
  der Entscheidung der Serie fallen weg, das Ergebnis folgt dann den Maps. Passt die Meldung danach nicht (Lücke, kein Sieger der
  Serie), wird nichts geschrieben: „… das Ergebnis trägt die Liga-Leitung ein“. Maps der Leitung (`/result`) bekommen nur die
  Markierung, Sieger und Zahl der Maps bleiben, wie sie eingibt.
- **Meldungen bleiben vollständig:** Eine Meldung nennt wie bisher die Positionen 1, 2, 3 … ohne Lücke bis zum Sieger der Serie.
  Eine abgebrochene Map ohne Sieger wird daher erst mit der ganzen Serie gemeldet - nach der Entscheidung, wenn sie zu Ende
  gespielt, wiederholt oder zugesprochen ist. Eine Meldung „mit Lücke“ gibt es nicht (offener Punkt, siehe #1619).
- **Die Leitung meldet selbst** (`reported_by.registration_id: null`): Es gibt keine Gegenseite, die antworten müsste - der Vorfall
  ist sofort `in_review` mit `review_cause: "lead"`. So setzt die Leitung eine Serie aus (Anlage C.2.6).
- **Je Position ein offener Vorfall:** Ein zweiter zur selben Map wird mit 409 abgelehnt, bis der erste abgeschlossen ist (die
  Map-Pause ausgenommen). Höchstens 30 Vorfälle je Spiel.
- **Zeit-Job:** im Fristen-Job `match_deadlines` (jede Minute), `league_incidents.sweep`. `incident_due_at` am Spiel ist die
  früheste offene `answer_deadline` - nur der Zeiger für den Job, kein Stand. Antwortet die Gegenseite nach der Frist oder zieht
  die meldende Seite danach zurück, läuft der Vorfall im selben Aufruf ab (409). Der Lauf findet außerdem beendete Spiele mit
  offenem Vorfall und schließt sie; er meldet `{expired, closed}`. Nach einem Neustart des Servers holt der nächste Lauf alles
  nach (Nr. 146). Geschrieben wird mit Bedingung auf den gelesenen Stand: Zwei Läufe oder zwei Antworten zur selben Zeit wirken
  genau einmal.
- **Nachrichten:** Art `match_attention`, Schlüssel `incident:<id>:<ereignis>` (`reported`, `answered`, `review`, `decided`,
  `withdrawn`, `closed`, `settled:<zeit>`) - je Vorfall und Ereignis einmal, sonst verschluckte der Schlüssel `incident:<id>` die
  zweite Nachricht an dieselbe Person. „Mein Dienst“: `incident_reviews` (Map in Klärung, Serie feststellen), ohne eigene
  Spiele. Quelle ist `league_incident_rules.lead_task` - was die Leitung jetzt tun **kann**, nicht was das Ergebnis als Erstes
  aufhält: „Serie feststellen“ steht auch da, wenn zu einer anderen Map ein Vorschlag auf Antwort wartet; nach `restart` oder
  `replay` erst, wenn neu gemeldet ist.
- **Öffentlich:** `map_state` an der Matchseite und `in_clarification` am Spiel der Staffel-Seite (`league_page.public_match`).
- **Zwischenstand laufender Partien (#3086, für den Stream):** Bei Status `in_progress`/`running`/`waiting_result` trägt das Spiel der
  Staffel-Seite zusätzlich `live_score` (`{home, away}`: gewonnene Maps aus `games`, also nur von beiden Teams bestätigte oder von der Leitung
  gesetzte; Maps in Klärung und überzählige zählen nicht), `live_best_of` und `live_map` (`map_name`, `mode_label` der nächsten geplanten Map).
  Sonst sind alle drei `null`. Unbestätigte Meldungen, Aufstellungen und Gründe bleiben draußen; `games` und `home.score` füllen sich weiter erst
  mit dem Ende. Reine Berechnung aus dem schon geladenen Spiel, kein zusätzlicher Abruf - der Stream-Takt von 30 s braucht keinen eigenen Cache.
  `incidents` und `incident_due_at` stehen nie in der öffentlichen Sicht eines Spiels (`match_public_view`), `games[].incident_id`
  nur bei Beteiligten und Leitung. Auch die Antworten auf `POST /report`, `POST /dispute` und `PUT /lineups` tragen das Spiel **ohne** `incidents`,
  `incident_due_at` und `flow.user_ids` (`league_incidents.without_incidents`). Vorfälle liest nur der Block `league` der
  Matchseite, zugeschnitten auf die Person.
- **Oberfläche: jede Angabe an einer Stelle.** „In Klärung“ steht am Chip der Map und als Abzeichen der Vorfall-Karte, sonst
  nirgends; höchstens ein Element atmet. Restzeit und Uhrzeit der Frist stehen nur am Countdown. Wer antworten muss, liest „Ihr
  seid dran: stimmt zu oder lehnt ab.“, die meldende Seite „Die Gegenseite antwortet noch.“ Über den Karten steht nur, was an
  keiner Karte steht (`hold.code: "rereport"`). Der Vorschlag steht in der Zeile „Vorschlag“, nicht noch einmal im Satz der
  Einigung; hat die Leitung genau so entschieden, nennt ihn nur der Satz der Entscheidung. „Bis dahin gilt kein Ergebnis“ steht
  je Karte einmal - an der Feststellung, nicht in den Formularen. Mit „Bewegung reduzieren“ zeigt der Balken die echte
  Restzeit, ohne Übergang.
- **Protokoll** ohne freien Text: `match.incident.report`, `.answer`, `.withdraw`, `.expire`, `.decide`, `.settle`, `.close` mit
  Kennung, Map, Art und Stand - nie Beschreibung, Begründung oder Namen. **Datenschutz:** Auskunft und Kontolöschung über `flow.user_ids`
  (`match_flow.export_snapshot`, `scrub_person`): der Vorfall bleibt, die Kennung der Person fällt heraus, auch aus `players`
  und `closed_by`.
- **App:** `mobile/` zeigt Vorfälle noch nicht (Folgepunkt in #2173). Eine Bestätigung aus der App wird bei offenem Vorfall
  gespeichert, aber nicht gültig (`awaiting_confirmation: true`, `report_status: "clarification"`, `result_hold` mit dem Satz).
- **TV und Druck** zeigen keinen Stand je Map - dort ändert sich nichts.

#### Verfahren: Beanstandung, Protest, Einspruch (E.2)

Ein Verfahren ist ein Eintrag in `matches_v2.disputes[]` (kein zweites System, Nr. 130). Neue Einträge tragen `id` und `kind`;
Einträge ohne `kind` sind Altbestand (siehe „Altbestand und Übergang“).

| Feld | Typ | Bedeutung |
| --- | --- | --- |
| `id` | str | Kennung, Bezug für Nachweise (`protest`, `statement`, `moss`) |
| `kind` | `objection` \| `protest` \| `appeal` | Beanstandung (vor der Bestätigung, innerhalb `result_confirm_hours`), Protest (danach, innerhalb `protest_hours`), Einspruch |
| `registration_id`, `user_id`, `at` | wie bisher | Seite, Person, Zeitpunkt |
| `reason_key` | Schlüssel aus `protest_reasons` | Grund; `category` wird für alte Leser mitgeschrieben |
| `reason` | str 10–1000 | Begründung, Pflicht |
| `claimed` | `{results, games}` \| null | das abweichende Ergebnis. Pflicht ist die Begründung plus `claimed` **oder** ein Grund, der kein Ergebnis betrifft (Nr. 130) |
| `notified_immediately` | bool \| null | Pflichtantwort bei Gründen mit `ask_notified` (§ 8.8) |
| `evidence_until` | ISO | bis wann die einreichende Seite ergänzen und Nachweise nachreichen darf (Ende der Protest- bzw. Bestätigungsfrist) |
| `statement` | `{registration_id, due_at, extended_by, text, user_id, at}` \| null | Stellungnahme der Gegenseite: `due_at` = Benachrichtigung + `statement_hours`; die Leitung kann verlängern (`extended_by`) |
| `moss_requests` | `[{id, user_id, requested_by, at, due_at, state}]` | angeforderte MOSS-Dateien (§ 9a.3): `state` `requested` \| `uploaded` \| `missing` \| `excused` |
| `assignee` | `{user_id, at}` \| null | wer „übernommen“ hat (Nr. 135), sichtbar für beide Seiten; Befangene können nicht übernehmen - der Superadmin nur als Notausnahme mit Pflichtgrund (Grundregel B.1, `league.conflict.override`). Das gilt für jeden Schritt der Leitung am Verfahren; sehen tut er dabei nur, was seine Seite sieht |
| `target_at`, `escalate_at`, `reminded_at`, `escalated_at` | ISO | Zielfrist (`assignee.at` + `protest_target_hours`), gespeicherte Eskalationsfrist (`target_at` + `protest_escalate_hours`; ohne Zuständige Einreichen + `protest_target_hours`), Erinnerung an die Person, Eskalation an `manage` |
| `state` | `open` \| `withdrawn` \| `decided` | Zurückziehen bis zur Entscheidung (`withdrawn_at`, `withdrawn_by`), protokolliert; danach kein neues Verfahren derselben Seite mit demselben `reason_key` |
| `resolved_at`, `resolved_by`, `decision`, `decision_note` | wie bisher | Entscheidung: `keep` \| `change`; `decision_note` ist bei neuen Einträgen Pflicht (mindestens zehn Zeichen) |
| `appeal_until` | ISO | Ende der Einspruchsfrist, gesetzt mit der Entscheidung (`appeal_hours`) |
| `against` | `{type, ref_id}` | nur `appeal`: `protest_decision` (Kennung des Verfahrens), `forfeit` oder `correction` (Kennung des Spiels) |
| `incident_id` | str \| null | das Verfahren folgt aus diesem Vorfall (`incidents[].id` **desselben Spiels**); ein MOSS-Nachweis am Vorfall bleibt dann bis zum Ende dieses Verfahrens. Wer es setzt, steht unter „Verfahren aus einem Vorfall“ |

- **Verfahren aus einem Vorfall** (`incident_id`): Beim Einreichen wählt die Seite, ob die Beanstandung bzw. der Protest einen
  Vorfall dieses Spiels betrifft (Auswahl aus `incidents[]`, freiwillig; betrifft der gewählte Grund eine Map mit Vorfall, schlägt
  das Formular ihn vor). E.2 schreibt die Kennung dann als `incident_id` in den Eintrag. Solange das Verfahren offen ist, darf die
  Leitung (`disputes`, nicht befangen) die Zuordnung nachtragen oder ändern, mit Protokoll (`match.procedure.amend`, alter und
  neuer Wert); nach der Entscheidung bleibt sie stehen. **Der Server prüft bei jedem Schreiben, dass es den Vorfall am selben Spiel
  gibt** - sonst 422 („Diesen Vorfall gibt es an diesem Spiel nicht.“), eine Kennung eines anderen Spiels wird nie gespeichert. Ein
  Einspruch (`appeal`) trägt kein eigenes `incident_id`, er hängt über `against.ref_id` am Verfahren. Gelesen wird das Feld von
  der Aufbewahrung (`match_proof_refs`, MOSS am Vorfall) und von der Matchseite (Vorfall und Verfahren zeigen aufeinander).
- **Anzahl** (Nr. 134): je Seite und Spiel ein offenes Verfahren; die Seite ergänzt es bis `evidence_until`. Die Gegenseite kann ein
  eigenes eröffnen.
- **Beginn der Protestfrist** (Nr. 63, 129): Bestätigung des Ergebnisses, von Hand oder nach Frist. „Spielwochenende“ und „nächstes Spiel
  des Siegers“ gelten in der Liga nicht mehr.
- **Einspruch** (Nr. 41, 45, § 13.7, Anlage C.5): einmal je Ausgangsentscheidung, nur gegen Protestentscheid, Kampflos-Wertung und
  Ergebniskorrektur (Strafen: E.3 am selben Feld `appeal_hours`). Es entscheidet eine andere Person als `resolved_by` der
  Ausgangsentscheidung, auch nicht der Superadmin (`conflict_of_interest(…, decided_by=…)`), begründet und endgültig. Die
  Ausgangsentscheidung gilt bis dahin weiter.
- **Wirkung auf die Tabelle** (Nr. 30, § 11.8): Eine **Beanstandung** hält das Spiel wie heute an (`status: "disputed"`, die Automatik
  ruht), es zählt noch nicht. Ein **Protest** lässt mit `contested_result_mode` `counts` den Stand `completed` bzw. `forfeit` stehen:
  Das Ergebnis zählt vorläufig, Spiel und Tabellenzeile tragen die Markierung „in Klärung“ (Spiel: `contested: true`, Zeile:
  `contested` = Zahl der betroffenen Spiele). Mit `excluded` wird das Spiel wie heute `disputed` und zählt bis zur Entscheidung nicht.
  Eine Korrektur rechnet die Tabelle neu.

#### Sichtbarkeit (Nr. 133)

| Wer | Vorfall, Verfahren | Nachweise (Bilder, Links) | MOSS |
| --- | --- | --- | --- |
| Eigene Seite (Mitglieder des Co-Teams) | alles | ja | nur wer hochgeladen hat sowie Captain und Vertreter dieser Seite (wer für sie handeln darf; ohne Captain und Vertreter die Leitung des Hauptteams); die übrigen Spieler nicht (Entscheidung Fabian 11.11.). Wer für **beide** Seiten des Spiels handeln darf, sieht MOSS keiner Seite, nur den selbst hochgeladenen |
| Gegenseite | Grund, Text, Vorschlag, das abweichende Ergebnis (`claimed`, Entscheidung Fabian 12.11.), Stand, Stellungnahme, Entscheidung mit Begründung, wer übernommen hat | ja | nein, nur das Ergebnis der Prüfung in der Begründung (§ 9a.3) |
| Leitung mit `disputes` oder `results`, nicht befangen | alles | ja | ja |
| Befangene mit Liga-Recht | wie ihre Seite | wie ihre Seite | wie ihre Seite, nie als Leitung |
| Alle anderen, öffentlich | nur „in Klärung“ bzw. „Map wiederholt“ am Spiel und an der Tabellenzeile | nein | nein |

Wer nichts sehen darf, bekommt 404, nicht 403 (wie bei Fotos vom Ergebnis). `claimed`, `notified_immediately`, `moss_requests` und
interne Vermerke der Leitung stehen nie in öffentlichen Antworten.

#### Nachweise (gebaut mit #2360)

`services/match_proofs.py`, Routen in `routes/match_proof_routes.py`, Sammlung weiter `match_proof_photos` (kein neuer Name, keine
Migration; den eindeutigen Index nach `id` und den Index nach `match_id` legt der Start an, `database.AUDIT_UNIQUE_INDEXES` bzw.
`AUDIT_INDEXES`). Ein Bezug kann **mehrere** Nachweise tragen.

| Feld | Typ | Bedeutung |
| --- | --- | --- |
| `type` | `"image"` \| `"link"` | fehlt = Bild (Altbestand) |
| `link` | str | nur bei `link`: die Adresse eines Videos. Nur `https`, höchstens 500 Zeichen, ohne Zugangsdaten in der Adresse, keine IP-Adresse statt eines Namens, Domain frei. Wird nie eingebettet und nie vom Server abgerufen, nur als Link angezeigt |
| `context.kind` | `report` \| `incident` \| `protest` \| `statement` \| `moss` | Bezug; Altbestand kennt zusätzlich `dispute` (zählt wie `protest`) |
| `context.ref_id` | str | Kennung des Vorfalls (`incidents[].id`) bzw. des Verfahrens (`disputes[].id`); bei `report` leer; bei `moss` ein Verfahren **oder** ein Vorfall. Fehlt der Schlüssel, ist es Altbestand |
| `registration_id` | str \| null | die Seite, die hochgeladen hat (null: die Leitung) |
| `owner_id`, `match_id`, `tournament_id`, `scan_state`, Bildfelder | wie bisher | unverändert |
| `status` | `pending` \| `attached` \| `removed` | wie bisher; neu `removed` (nur MOSS): von der Seite zurückgezogen, für die Leitung aufbewahrt, dazu `removed_at`, `removed_by` |

- **API:** `GET /api/matches/{id}/proofs?kind=&ref_id=` liefert `{items, open, can_add, limit, link_max_length}`, nur was der Aufrufer
  sehen darf. Je Eintrag: `id`, `type`, `kind`, `ref_id`, `side` (Anmeldung), `own`, `own_side`, `can_remove`, `created_at`; ein Bild
  dazu `url`, `width`, `height`, `scan_state`, ein Link `link`. `POST /api/matches/{id}/proofs` (Formular: `kind`, `ref_id` und entweder
  `file` oder `link`) antwortet mit dem Eintrag, `DELETE /api/matches/{id}/proofs/{proof_id}` mit `{ok, kept_for_lead}`. Bilder liefert weiter
  `GET /api/matches/{id}/proof-photos/{id}` aus. Die Logik zum Bezug steht in `services/match_proof_refs.py` (ohne Datenbank).
  Die drei `/proofs`-Endpunkte gibt es **nur für Spiele einer Liga-Staffel**; bei jedem anderen Spiel antworten sie mit 404.
  Turniere bleiben beim einen Foto je Meldung über `/proof-photos`.
- **Hinzufügen** darf, wer für eine Seite des Spiels handelt (Captain, Vertreter, wer angemeldet hat), solange der Bezug offen ist:
  `report` bis das Ergebnis gilt, `incident` solange der Vorfall offen ist, `protest` nur die einreichende Seite bis `evidence_until`,
  `statement` nur die Gegenseite bis `statement.due_at`, `moss` jedes Mitglied einer Seite (der Spieler lädt selbst hoch). Die Leitung
  mit `results` oder `disputes` darf zu jedem offenen Bezug hinzufügen, wenn sie an dem Spiel nicht beteiligt ist (Befangenheit
  wie B.1, ohne Notausnahme); wer befangen ist, wird wie ein Mitglied seiner Seite geprüft. Höchstens zehn Nachweise je Seite und Bezug, gleiches
  Rate-Limit wie beim Foto vom Ergebnis (gemeinsamer Zähler).
- **Entfernen** darf nur, wer den Nachweis hinzugefügt hat, und nur **solange dieselbe Person zu dem Bezug auch hinzufügen dürfte**
  (Bezug offen, eigene Seite, `evidence_until` bzw. `statement.due_at` nicht vorbei): Nach der Frist lässt sich ein Beleg nicht mehr
  zurückziehen. Altbestand (über `photo_id` an Meldung oder Problem gehängt) lässt sich so nicht entfernen.
  **MOSS wird dabei nicht gelöscht**, sondern als entfernt markiert (`status: "removed"`, `removed_at`, `removed_by`): Danach sieht
  ihn nur noch die nicht befangene Leitung (in der Liste mit `removed: true`), nicht mehr die Seite und nicht mehr, wer ihn
  hochgeladen hat. Endgültig löscht ihn erst die Aufbewahrung. Die Antwort nennt das mit `kept_for_lead`. Protokoll:
  `match.proof.add`, `match.proof.remove` (Kennung, Art und Bezug, bei MOSS `kept: true`, nie die Adresse).
- **Offen** ist ein Bezug so (`match_proof_refs.resolve`, eine Stelle für Hinzufügen, Entfernen und Aufbewahrung):
  - `report`: bis das Spiel `completed`, `forfeit` oder geschlossen (`cancelled`, `archived`, `bye`) ist.
  - `incident`: solange der Vorfall nicht `agreed`, `decided`, `withdrawn` oder `closed` ist.
  - `protest`, `statement`, `moss` am Verfahren: solange das Verfahren **oder ein Einspruch gegen seine Entscheidung** offen ist
    (weder `resolved_at` noch `withdrawn_at`). Mit einem Einspruch (`kind: "appeal"`, `against.ref_id` = Kennung des Verfahrens)
    wird der Bezug also wieder offen, bis der Einspruch entschieden ist: Die Leitung kann nachfordern, ein Spieler MOSS
    nachreichen. Für die beiden Seiten gelten dabei weiter `evidence_until` und `statement.due_at`; neue Belege zum Einspruch
    selbst hängen am Einspruch (`protest` mit dessen Kennung).
  - `moss` am Vorfall: solange der Vorfall oder ein daraus folgendes Verfahren samt Einspruch offen ist.
- **MOSS:** Der Baustein kennt den Bezug `moss` schon mit Bildern (Screenshot vom Absturz, § 9a.6) und Links. Er hängt an einem
  Verfahren (`disputes[].id`) **oder an einem Vorfall** (`incidents[].id`, etwa `moss_crash`), mit denselben Sichtregeln; offen ist
  er am Vorfall, solange der Vorfall oder ein daraus folgendes Verfahren (`disputes[].incident_id`) offen ist. Die ZIP-Datei selbst
  (eigener Dateityp, eigene Größen- und Inhaltsprüfung) baut E.2 als `type: "file"` in denselben Regeln.

**Aufbewahrung** (Nr. 31, 136; `services/match_proof_retention.py`, stündlicher Job `proof_photo_retention`):

| Was | Gelöscht |
| --- | --- |
| Nie verwendetes Foto (`pending`) | 24 Stunden nach dem Hochladen (unverändert) |
| Turnier ohne Liga | 30 Tage nach dem Hochladen, nicht solange das Spiel `disputed` ist (unverändert) |
| Liga, alles außer MOSS | ab Season-Ende + `evidence_keep_days`, nicht solange am Spiel ein Vorfall oder Verfahren offen ist oder eine Einspruchsfrist läuft |
| Liga, MOSS (auch als entfernt markiert) | sobald das Verfahren beendet und die Einspruchsfrist vorbei ist: letzte Entscheidung der Kette (Protest, danach Einspruch) + `appeal_hours` bzw. das gespeicherte `appeal_until`; am Vorfall: Ende des Vorfalls (`closed_at`) bzw. eines daraus folgenden Verfahrens (`disputes[].incident_id`, ganze Kette samt Einspruch) + Einspruchsfrist, **mindestens aber bis das Ergebnis des Spiels feststeht und `protest_hours` abgelaufen sind** (ruhend in Sperrzeiten; so lange kann aus dem Vorfall noch ein Protest werden; bei einem abgesagten Spiel entfällt das). Steht das Ergebnis nie fest, gilt als Obergrenze Season-Ende + `evidence_keep_days` wie für alle anderen Nachweise. Trägt ein entschiedenes Spiel keinen Zeitpunkt der Entscheidung, läuft die Protestfrist ab dem letzten bekannten Zeitpunkt (letzte Änderung am Spiel, sonst Ende des Vorfalls); ohne auffindbaren Bezug oder ohne Zeitpunkt seines Endes `appeal_hours` nach dem Hochladen |
| Spiel oder Turnier gelöscht | sofort mit (unverändert) |
| Konto gelöscht | sofort mit - **außer** ein MOSS-Nachweis der Person wird in einem laufenden Vorfall oder Verfahren noch gebraucht (seine Frist aus der Zeile „Liga, MOSS“ ist nicht um): Der bleibt bis dahin ohne Kennung der Person (`owner_id: null`, `owner_erased: true`, `status: "removed"`; ebenso sein Eintrag in `media_scans`) nur für die nicht befangene Leitung, dann löscht ihn der Job. Das Protokoll `match.proof.add` behält wie jedes Protokoll die Kennung des Kontos, die nur noch auf die pseudonymisierte Kontozeile zeigt (Entscheidung Fabian 11.11., DSGVO Art. 17 Abs. 3 lit. e; `match_proof_retention.delete_for_user`, Protokoll `match.proof.erasure_hold` ohne Person) |

**Bildprüfung:** Ein Bild wird mit `scan_state: "pending"` gespeichert und ist bis zum Ergebnis nur für den Absender sichtbar.
Lässt sich die Prüfung beim Hochladen nicht anstoßen, reiht derselbe stündliche Job das Bild nach einer Stunde neu ein
(`match_proof_retention.rescan_stuck`), solange keine Prüfung für es ansteht.

**Season-Ende** ist der Abschluss durch die Leitung: `league_seasons.closed_at` (reserviert für F.1). Solange F.1 nicht gebaut ist, gilt
das Ende des letzten Tages der letzten Spielwoche (`league_service.week_days`, Wiener Zeit). Lässt sich das Ende nicht bestimmen
(Season ohne Kalender), bleibt es bei 30 Tagen ab dem Hochladen, weiter mit der Sperre bei offenem Verfahren. Die Werte liest
`match_proofs.setting` (Staffel, sonst Season, sonst Vorgabe). Eine laufende Strafe verlängert die
Aufbewahrung ebenfalls (Nr. 136): Nachweise an einer Strafe tragen `match_proof_photos.keep_until` (ISO), der Job löscht nichts,
dessen `keep_until` in der Zukunft liegt (E.3, Abschnitt „E.3 Strafen“, Aufbewahrung).

#### E.2 gebaut (#1619, #2297)

`services/league_procedures.py` (Verfahren), `league_procedure_notify.py` (Nachrichten, Schlüssel `procedure:<id>:<anlass>`),
`league_procedure_sweep.py` (Zeit-Job im Fristen-Job), `league_protest_settings.py` (Season-Felder, Blatt-Modul), Routen in
`routes/league_protest_routes.py`. Was über die Tabellen oben hinaus festgelegt wurde:

- **Endpunkte:** `GET|PUT /api/admin/leagues/seasons/{id}/protest-settings`, `GET …/procedures` (Eingang, Recht `disputes`);
  am Spiel `POST /appeals`, `PATCH /procedures/{pid}` (ergänzen bzw. `incident_id`), `POST …/withdraw`, `/statement`,
  `/statement/extend`, `/assign`, `/decision` (nur `keep`), `/moss-requests`, `/moss-requests/{rid}/excuse` und
  `GET /proofs/{proof_id}/file` (Download der MOSS-ZIP). `POST /dispute/decision` entscheidet in der Liga dasselbe Verfahren
  (`procedure_id`, Pflichtbegründung).
- **„Ergebnis ändern“** läuft über das Ergebnis-Fenster: Eine Korrektur der Leitung entscheidet alle offenen Verfahren des Spiels
  mit `decision: "change"` (bei gleichem Ergebnis `keep`), ihr Grund wird `decision_note` (mindestens zehn Zeichen, sonst 422).
  Bei einem offenen Einspruch darf die Person der Ausgangsentscheidung auch nicht korrigieren (403).
- **Jedes Ergebnis prüft zentral** (`league_procedures.result_decision_refusal`, aufgerufen in `submit_v2_result`): Zu einem Spiel
  mit offenem Verfahren schreibt kein Weg ein Ergebnis - auch nicht `POST /forfeit`, „nicht erschienen“ bestätigen oder ein
  gehaltenes Ergebnis - ohne das Recht `disputes`, als Befangene (Superadmin nur als Notausnahme mit Grund), beim Einspruch durch
  die Person der Ausgangsentscheidung (409) oder ohne Begründung von mindestens zehn Zeichen (422; bei der Wertung kampflos ist
  ihre Pflicht-Begründung die `decision_note`). Meldungen der Spieler und die Frist-Automatik entscheiden nie ein Verfahren (409).
  **Gehaltenes Ergebnis („Rückgängig“):** `result_hold.hold_result` prüft dasselbe schon beim Bereitlegen, die Absage kommt also
  sofort. Entsteht das Verfahren erst in den Sekunden danach, schreibt das Veröffentlichen nichts: Das bereitliegende Ergebnis
  bzw. die Wertung ist verworfen, die Person bekommt die Nachricht „Ergebnis nicht gespeichert“ mit dem Grund im Klartext
  (`reason: hold_failed`), und im Protokoll steht `match.result.hold_failed`.
- **Zurückgezogen heißt nicht mehr offen:** `match_deadlines.auto_confirm_due`, `match_disputes.open_dispute` und die Karte der
  Leitungsansicht überspringen Einträge mit `withdrawn_at` bzw. `state` `withdrawn`/`decided`; die Frist-Automatik läuft danach weiter.
  Bei geänderter Paarung bekommt ein Verfahren `decision: "void"` und `state: "decided"`.
- **Zusätzliche Felder am Eintrag:** `escalate_at`, `additions[]` (`{text, user_id, at}`, höchstens zehn), `contested_mode` (der Wert von
  `contested_result_mode` beim Einreichen), `statement.expired_at`, `against.decided_at` und `against.decided_by` (für „einmal je
  Ausgangsentscheidung“ und „eine andere Person“), an `moss_requests[]` `registration_id`, `uploaded_at`, `missing_at`,
  `excused_by`, `excused_at`, `excuse_reason`.
- **Zeit-Job:** Erinnerung an die zuständige Person bei `target_at`; `protest_escalate_hours` (Vorgabe 24, ruhend in Sperrzeiten) später
  Eskalation an `manage`. Ohne Zuständige eskaliert der Fall `protest_target_hours` nach dem Einreichen.
- **Matchseite, Block `league`:** `procedures[]` (je Rolle gefiltert), `contested`, `procedure_form` (für handelnde Seiten),
  `procedure_viewer`, `moss_candidates` (nur Leitung). In `match.disputes[]` stehen Verfahren für alle außer der nicht befangenen
  Leitung gekürzt (`at`, `id`, `kind`, `state`; die eigene Meldung zusätzlich mit Grund und Entscheidung).
- **Gegenseite mit `claimed`** (Entscheidung Fabian 12.11.): Sie sieht Grund, Begründung und das abweichende Ergebnis - die
  Stellungnahme braucht den Bezug. `notified_immediately` und `moss_requests` bleiben der eigenen Seite und der Leitung.
- **MOSS-ZIP:** `type: "file"`, nur am Bezug `moss`, eigene Grenze `MAX_MOSS_UPLOAD_MB` (Vorgabe 200, andere Dokumente bleiben bei 50 MB), gestreamt auf die Platte. Geprüft wird das Inhaltsverzeichnis, ohne zu
  entpacken (`match_proofs.check_zip`); gespeichert wird unverändert mit `sha256`.
- **Am einzelnen Spiel:** `league_page` gibt je Spiel `contested` (nur bei festem Ergebnis), die Ligaseite zeigt „in Klärung“ an derselben
  Stelle wie D.5 die Map in Klärung (`in_clarification`); der TV-Baum schreibt es statt des Stands, die PDF-Tabelle hängt es an den Namen.
- **„Braucht Aufmerksamkeit“:** Ein offenes Verfahren an einem Spiel mit festem Ergebnis (`counts`, Einspruch) ist ein Fall der Art
  `procedure` mit `action: "open"` („Zum Spiel“); `match_disputes.open_procedure_rows` liest dafür ohne `league_procedures`.
- **Verfahren im Spiel-Datensatz** (Nr. 133/137): ungekürzt nur für die nicht befangene Leitung mit `disputes` oder `results`. Alle
  anderen - Seiten, Fremde, Liga-Personal ohne diese Rechte, Beteiligte mit Liga-Recht - bekommen `at`, `id`, `kind`, `state`; wer
  eingereicht hat, dazu Grund, Text und Entscheidung der eigenen Meldung, nie `moss_requests`, `assignee`, `statement` oder
  `notified_immediately`. Eine Stelle (`match_public_view.public_dispute_row`) für `public_match_view`, `GET /matches/{id}`,
  `GET /tournaments/{id}/matches-v2`, den Baum und die Antworten von `/dispute`, `PUT /lineups` und dem Matchplan. Antworten auf
  Aktionen, die das ganze Spiel zurückgeben (Melden und Bestätigen, Ergebnis, „Rückgängig“, Wertung kampflos, Check-in, Start,
  Veto, Verschiebung, „beide nicht erschienen“), laufen durch `league_procedures.guard` - er sucht in der Antwort nach Spielen mit
  Verfahren und kürzt sie für alle außer der nicht befangenen Leitung (`tests/test_league_procedures_leak_flow.py`).
  **Strukturell abgesichert:** Zusätzlich läuft jede JSON-Antwort unter `/api/` durch die Middleware `procedure_guard`
  (`services/procedure_response_guard.py`): ohne `"disputes"` im Inhalt unverändert (ein Byte-Vergleich), sonst durch denselben
  Wächter, mit der Person der Anfrage. Neue Routen sind damit ohne eigenen Aufruf abgedeckt. Der Wächter sucht in jeder Tiefe; ein
  Knoten mit Verfahren, der sich keinem Spiel zuordnen lässt (weder `id` noch `match_id` noch Turnier und Seiten), wird im Zweifel
  für alle gekürzt. Ein Zähler (`"disputes": 3`) oder schon gekürzte Zeilen kosten weder die Benutzerabfrage noch eine Kürzung;
  in Listen wird je Staffel einmal entschieden (ein Recht, eine Abfrage der Beteiligung). Gelesen wird jede JSON-Variante
  (`application/json`, `…+json`); eine Komprimierung darf nie innerhalb des Wächters liegen (Test auf die Reihenfolge der
  Middleware). **Ausnahme:** `GET /api/dsgvo/export-my-data` streamt und kürzt selbst (`league_procedures.export_view`): die eigene
  Meldung, Stellungnahme und MOSS-Anforderung vollständig, von Verfahren anderer nur, dass es sie gibt.
- **Einspruch in der Oberfläche:** `procedure_form.appealable` (`{type, ref_id, until}`) für Kampflos-Wertung und Korrektur, an der
  Karte für den Protestentscheid. Kam die Korrektur als Entscheidung eines Verfahrens, gibt es nur den Einspruch an dessen Karte.
- **Index:** `matches_v2.disputes.state` (sparse, `procedure_state`) für den Zeit-Job.
- **Offen, eigenes Issue:** Das Bracket-Bild für Discord (`discord_bracket.py`) und die Teilen-Karte eines Ergebnisses
  (`result_share.py`) zeigen Ergebnisse, die angefochten sein können, ohne Hinweis.
- **App (#2173, Folgepunkt):** `mobile/` ist unverändert. Die App meldet weiter über `/dispute` mit `category`; Art, Pflichtfragen,
  Ergänzen, Stellungnahme, Einspruch, MOSS und die Markierung „in Klärung“ fehlen dort noch.

#### Altbestand und Übergang

- `disputes[]`-Einträge ohne `kind` und ohne `id` bleiben gültig und lesbar: `match_disputes.open_dispute`, „Braucht Aufmerksamkeit“
  und `POST /dispute/decision` behandeln alte und neue Einträge gleich (offen = ohne `resolved_at`).
- `POST /api/matches/{id}/dispute` bleibt für Turniere unverändert und schreibt dort weiter Einträge ohne `kind`. In einer Liga-Staffel
  schreibt derselbe Endpunkt ab E.2 Einträge mit `id` und `kind` (`objection` vor, `protest` nach der Bestätigung); ein Aufruf ohne die
  neuen Felder (App ohne neuen Build) bleibt erlaubt und wird mit `reason_key` aus `category` gespeichert.
- Fotos über `photo_id` (Meldung, Problem) laufen unverändert weiter: `context` ohne `ref_id`, sichtbar wie bisher, eines je Meldung.
  In der Liste eines Bezugs erscheinen sie mit `can_remove: false`.
- Aufbewahrung: Für alte Nachweise einer Liga-Staffel gilt ab jetzt die Liga-Regel (sie bleiben also länger als bisher, nie kürzer);
  Turniere bleiben bei 30 Tagen.

#### Wer baut was

| Teil | D.5 | E.2 |
| --- | --- | --- |
| Season-Felder und Einstellung | `map_break_*`, `incident_answer_minutes`, `incident_quota_per_map`, `clarification_mode`; Gruppe `incidents` | `protest_hours`, `statement_hours`, `protest_target_hours`, `protest_escalate_hours`, `appeal_hours`, `moss_upload_hours`, `protest_reasons`, `contested_result_mode`, `evidence_keep_days`; Gruppe `protests` |
| Daten | `incidents[]`, `games[].incident_id`, `map_state` | `disputes[]` mit `kind`, Stellungnahme, Zuständige, Einspruch, `contested` in Spiel und Tabelle, MOSS-Datei; `disputes[].incident_id` setzen, wenn ein Verfahren aus einem Vorfall entsteht, samt Prüfung „Vorfall am selben Spiel“ (422) |
| Zeit-Job | `answer_deadline` → `in_review` | Erinnerung und Eskalation zur Zielfrist, Ablauf der Stellungnahme |
| Ergebnis | Bestätigung und Automatik ruhen bei „in Klärung“ und bis die Serie festgestellt ist, `pause_series`, Schritt „Serie feststellen“ | Protestfenster der Liga in `match_disputes.dispute_window`, Tabelle |

**Überschneidungen** (bitte absprechen, wer zuerst mergt, der andere zieht nach):

- `routes/match_routes.py`: D.5 fasst Melden und Bestätigen an (Ruhen bei „in Klärung“), E.2 `POST /dispute`, `/dispute/decision` und
  das Fenster. Neue Endpunkte gehören in eigene Dateien (`routes/league_incident_routes.py`, `routes/league_protest_routes.py`).
- `ProblemReportForm.jsx` und `DisputeCard.jsx`: gehören E.2 (Art, Gründe, Pflichtfrage, Nachweis-Liste). D.5 baut ein eigenes Formular
  „Vorfall melden“ und fasst beide Dateien nicht an.
- Matchseite, Block `league` (`league_games.page_block`): D.5 ergänzt `incidents` und `map_state`, E.2 `procedures` und `contested`;
  jeder nur seine Schlüssel.
- Benachrichtigungen: beide nutzen die Art `match_attention` und „Mein Dienst“. D.5: `incident:<id>`, E.2: `procedure:<id>` als
  Schlüssel gegen doppelte Meldungen.
- `league_presets.PRESETS`, `SYNC_GROUPS`, `seasonTabs.js`: jeder ergänzt nur seine Zeilen bzw. seine Gruppe.
- `disputes[].incident_id`: E.2 schreibt und prüft es, D.5 liest es nur (Matchseite: „dazu läuft ein Verfahren“). Wird D.5 zuerst
  gemergt, zeigt es den Hinweis erst, sobald E.2 das Feld füllt; ohne Feld verhält sich alles wie ohne Verfahren.
- Nachweise: beide benutzen `match_proofs` und den Frontend-Baustein `ProofList` unverändert; fehlt etwas, kommt es als eigener Commit
  in den Baustein, nicht als Kopie.

### E.3 Strafen (Sanktionen im Wettbewerb)

Regelwerk § 13, Anlage C.4 bis C.6; Entscheidungen Nr. 11c, 31, 32, 34b, 41, 43, 44, 45, 101, 104, 136. Logik in
`services/league_sanctions.py` (Sperren und Aufbewahrung im Blatt-Modul `services/league_sanction_bans.py`), Routen in `routes/league_sanction_routes.py`, eigene Strafen in `routes/penalty_routes.py`.
**Keine Automatik (Nr. 32):** Jede Strafe wählt und begründet die Leitung von Hand. Die Moderation der Community
(`moderation_sanctions`, Verwarnungen und Kontosperren) bleibt getrennt und wirkt hier nur über den Stand `banned`.

**Sammlung `competition_sanctions`** (eine Zeile je Strafe; neue Sammlung, keine Migration):

| Feld | Inhalt |
| --- | --- |
| `id`, `league_id`, `season_id` | Kennung, Liga und Season, in der die Strafe verhängt wurde |
| `kind` | Art, siehe Tabelle unten |
| `target_type` | `player` oder `squad` |
| `user_id` | betroffene Person (nur `player`) |
| `squad_id`, `team_id` | Co-Team und sein Hauptteam; bei `player` das Co-Team der Person in dieser Season, soweit eindeutig |
| `tournament_id`, `registration_id` | Staffel und Anmeldung des Co-Teams; Pflicht bei `squad`, bei Sperren nach Spielen und bei allem mit Wirkung auf Tabelle oder Spiel |
| `match_id` | Spiel, auf das sich der Verstoß bezieht (frei; Pflicht bei Map- und Spielverlust) |
| `rule_ref` | Regelverstoß: Verweis auf den Paragrafen oder Katalogeintrag, 2 bis 200 Zeichen (Pflicht) |
| `catalog_key` | Schlüssel des gewählten Katalogeintrags, wenn die Leitung aus dem Katalog gewählt hat |
| `reason` | Begründung, 5 bis 2000 Zeichen (Pflicht) |
| `proof_ids[]` | Nachweise aus dem Nachweis-Baustein (`match_proof_photos` des Spiels `match_id`), höchstens 10 |
| `points` | Höhe des Punktabzugs, 1 bis 99 (nur `point_deduction`) |
| `starts_at`, `ends_at`, `matches` | Zeitraum einer Sperre: ab, bis bzw. Anzahl Liga-Spiele (1 bis 50) |
| `state` | `provisional` (vorläufig, Nr. 44) oder `final` (endgültig) |
| `final_at`, `final_by` | wann und durch wen endgültig |
| `appeal_until` | Ende der Einspruchsfrist: `final_at` + `appeal_hours` der Season (Vorgabe 48 h) |
| `appeal` | `null` oder `{id, by, at, text, state: open/upheld/granted/moot, decided_by, decided_at, note}`; `moot`: Die Strafe wurde widerrufen, bevor über den Einspruch entschieden war |
| `revoked_at`, `revoked_by`, `revoke_reason`, `revoked_via` | Widerruf mit Pflichtgrund; `revoked_via`: `revoke` (Leitung) oder `appeal` (Einspruch stattgegeben) |
| `effect` | was die Strafe geschrieben hat: `{deduction_id}` bzw. `{removal: {plan_id, previous_status, match_ids}}` |
| `conflict_reason` | Grund der Notausnahme, wenn der Superadmin über die eigene Seite entschied |
| `created_at`, `created_by`, `updated_at` | Protokoll |

Index: `id` eindeutig; `(league_id, season_id)`; `user_id`; `squad_id`; `registration_id`; `proof_ids` und `appeal.by` (beide sparse).

**Leistung:** `league_sanction_bans.bans` liest nur, was noch gelten kann (nicht widerrufen, gefragte Personen oder Co-Teams, nicht
vor dem maßgeblichen Zeitpunkt abgelaufen), ohne Obergrenze; die Spiele aller Sperren nach Spielen kommen aus einer Abfrage
(`frame_for`). Liste der Verwaltung und Eingang laden gebündelt bzw. nach Liga gefiltert.

**Arten und Wirkung**

| Art | `kind` | betrifft | Zeitraum | Wirkung |
| --- | --- | --- | --- | --- |
| Verwarnung | `warning` | Person, Co-Team | – | keine, dokumentiert |
| Gelbe Karte | `yellow_card` | Person, Co-Team | – | keine, dokumentiert (kein automatischer Abzug, Anlage C.4) |
| Rote Karte | `red_card` | Person, Co-Team | – | keine; die sportliche Maßnahme ist eine eigene Strafe |
| Punktabzug | `point_deduction` | Co-Team | – | Eintrag in `tournaments.point_deductions` (`source: "sanction"`, `sanction_id`), die Tabelle (E.1) zieht ab |
| Mapverlust | `map_loss` | Co-Team, Spiel | – | dokumentiert am Spiel; das Ergebnis ändert die Leitung über die Ergebniskorrektur (Recht `results`), nie von selbst |
| Spielverlust | `match_loss` | Co-Team, Spiel | – | wie Mapverlust |
| Spielsperre | `player_ban` | Person | `matches` (mindestens 1) **oder** `ends_at`, höchstens bis Season-Ende (Nr. 101); gilt in dieser Season | nicht spielberechtigt (`league_eligibility`) |
| Teamsperre | `team_ban` | Co-Team | `ends_at` (auch über die Season hinaus); gilt in der ganzen Liga | alle Spieler des Co-Teams nicht spielberechtigt, keine Anmeldung |
| Disqualifikation | `disqualification` | Co-Team (Anmeldung) | – | Ausscheiden über `tournament_events` (Art `disqualified`, öffentlicher Grund an der Anmeldung nur „Strafe der Liga-Leitung“): Regel der Season (`exit_rule`, Nr. 11c), Tabellenende (Nr. 43), zählt nicht als „alle Teilnehmer“ (Nr. 34b) |
| Ligaausschluss | `league_exclusion` | Person, Co-Team | ohne Ende; gilt in der ganzen Liga | nicht spielberechtigt, keine Anmeldung |
| Externe Sperre | `external` | Person | `ends_at` frei (ohne: bis zum Widerruf); gilt in der ganzen Liga | nicht spielberechtigt für die Dauer (Nr. 104). Nur Sperren des Herstellers oder einer Plattform wegen Cheating, Manipulation oder Betrug |

- **Vorläufig (Nr. 44):** nur `player_ban` und `team_ban`. Eine vorläufige Sperre wirkt sofort, braucht kein Ende und gilt, bis die
  Leitung sie bestätigt (`confirm`, dann mit Zeitraum) oder widerruft. Alle anderen Arten sind sofort endgültig.
- **Sperre nach Spielen:** Es zählen die Liga-Spiele der Anmeldung (`registration_id`) mit Stand `completed` oder `forfeit` und
  `completed_at` ab `starts_at`, in dieser Reihenfolge. Die ersten `matches` davon sind die gesperrten Spiele. Solange weniger gezählt
  sind, ist die Person in jedem offenen Spiel gesperrt; danach bleibt sie es für die gesperrten Spiele (Nachtrag der
  Teilnehmerliste). Abgesagte Spiele zählen nicht. **Spätestens mit dem Ende der Season ist die Sperre vorbei** (Nr. 101), auch
  wenn nicht alle Spiele abgesessen sind - etwa weil das Co-Team ausgeschieden ist, die Person gewechselt hat oder kein Spiel mehr
  angesetzt wird: Stand „abgelaufen“, Zeitraum „… mit dem Ende der Season beendet“. Wechselt die Person das Co-Team, zählen weiter
  die Spiele der Anmeldung, für die die Sperre verhängt wurde; gesperrt ist die Person in der ganzen Season.
- **Sperre nach Zeit:** gilt von `starts_at` bis `ends_at`. Für ein bereits entschiedenes Spiel zählt dessen `completed_at`
  (Nachtrag), sonst jetzt.
- **Spielsperre über das Season-Ende hinaus** lehnt der Server ab (422): Was darüber hinausgeht, ist Teamsperre oder Ligaausschluss.
  Season-Ende wie bei der Aufbewahrung (`match_proof_retention.season_end`); ohne bestimmbares Ende gilt nur „in dieser Season“.

**Spielberechtigung (B.3):** `league_eligibility` lädt je Kontext die laufenden Sperren (`league_sanction_bans.bans`) und setzt den
Stand `sanctioned` (`ok: false`, `reason`, `until`). Er geht jedem Stand außer `banned` vor. Damit sperrt dieselbe Prüfung
Aufstellung und Teilnehmerliste, Check-in und die Anmeldung (`registration_problems`: 403 bei gesperrtem oder ausgeschlossenem
Co-Team). Der Grundtext nennt nur die Sperre und ihr Ende („Gesperrt durch die Liga-Leitung bis …“, „… für noch 2 Liga-Spiele“,
„Vorläufig gesperrt, die Liga-Leitung prüft.“), nie Verstoß oder Begründung. `sanctioned` ist keine „fehlende Angabe“
(`NOT_OPEN_POINTS`).

**Widerruf** (`revoke`, Pflichtgrund ab fünf Zeichen): nimmt jede Wirkung zurück. Sperre: sofort wieder spielberechtigt.
Punktabzug: Eintrag aus `point_deductions` entfernt, die Tabelle rechnet neu. Disqualifikation: Anmeldung zurück auf den Stand
davor (`removal.previous_status`), Platz in der Season (`league_squad_key`) wieder belegt, Spiele, die das Ausscheiden kampflos
gewertet oder abgesagt hat, wieder so, wie sie davor standen (`effect.removal.before` je Spiel: Stand, Ergebnis, Zeitpunkt): ein
offenes behält den Termin und beginnt Check-in und Veto neu, ein laufendes läuft weiter, schon gespielte Maps (`games`) bleiben
immer. Das gilt für beide Regeln der Season (`all_for_opponents` und `half` mit Annullierung). Der Planer rechnet Stationen und
Termine neu (`_replan_schedule`). **Bewusst nicht zurückgenommen:** Ein durch das Ausscheiden geschlossener Startgeld-Auftrag
(`tournament_fees.close_price`) bleibt geschlossen und steht im Protokoll `tournament.participant.reinstated` als
`billing_closed` - Geld bewegt der Widerruf nie von selbst. Ist der Platz in der Season inzwischen anders vergeben, lehnt der Widerruf mit 409 ab. Eine widerrufene Strafe bleibt
als Zeile mit Grund stehen. Ein noch offener Einspruch ist mit dem Widerruf erledigt (`moot`, Vermerk „Strafe widerrufen“); danach
lehnt die Entscheidung über ihn mit 409 ab, und die Nachweise sind nicht länger gehalten.

**Einspruch (Nr. 41, 45):** einmal je Strafe, nur gegen endgültige, nicht widerrufene Strafen, bis `appeal_until`. Einlegen
dürfen: die betroffene Person; beim Co-Team Captain, Vertreter, Leitung und Co-Leitung des Hauptteams. Text 10 bis 2000 Zeichen.
Die Strafe gilt weiter. Es entscheidet eine Person mit `sanctions`, die die Strafe weder verhängt (`created_by`) noch bestätigt
(`final_by`) hat - auch nicht der Superadmin (`OWN_DECISION_DETAIL`) - und die nicht zur betroffenen Seite gehört. Entscheidung
`upheld` (Strafe bleibt) oder `granted` (Strafe aufgehoben, Wirkung zurück wie beim Widerruf, `revoked_via: "appeal"`), mit
Pflichtbegründung ab fünf Zeichen, endgültig. Vorläufige Sperren kennen keinen Einspruch: Sie werden ohnehin geprüft, die Frist
läuft ab der Bestätigung.

**Befangenheit (B.1):** Wer zur betroffenen Seite gehört (`require_no_side_conflict`: Kader, Captain, Vertreter, Leitung und
Co-Leitung des Hauptteams) oder selbst betroffen ist, verhängt, bestätigt und widerruft nicht. Nennt die Strafe ein Spiel, gilt
zusätzlich die Befangenheit am Spiel (`require_no_conflict`). Notausnahme nur für den Superadmin mit `conflict_reason` (ab fünf
Zeichen), Protokoll `league.conflict.override`; nicht beim Einspruch über die eigene Entscheidung.

**Katalog:** `league_sanctions.CATALOG` bildet Anlage C.4 ab (Schlüssel, Verstoß, Ausgangssanktion als Vorschlag der Art,
Paragraf). Die Verwaltung bietet ihn zur Auswahl an und füllt `rule_ref` und die Art vor; die Leitung kann beides frei ändern
oder ganz frei eintragen.

**Routen**

| Route | Recht | Inhalt |
| --- | --- | --- |
| `GET /api/admin/leagues/seasons/{season_id}/sanctions` | `sanctions` | Strafen der Season und liga-weite Sperren, Arten, Katalog, Co-Teams mit Kader je Staffel, Einspruchsfrist; je Zeile `conflict` (`side`: gehört zur betroffenen Seite, `match`: nur am genannten Spiel beteiligt, sonst `null`), `own_side` (eines von beiden) und `own_decision`. Die Liste lädt gebündelt (`league_sanctions.admin_rows`) |
| `POST /api/admin/leagues/seasons/{season_id}/sanctions` | `sanctions` | verhängen; Befangenheit, Wirkung, Protokoll, Nachricht |
| `POST …/sanctions/{id}/confirm` | `sanctions` | vorläufig → endgültig, mit Zeitraum |
| `POST …/sanctions/{id}/revoke` | `sanctions` | Widerruf mit `reason` |
| `POST …/sanctions/{id}/appeal/decision` | `sanctions`, nicht die Ausgangsperson | `{decision: upheld/granted, note}` |
| `GET /api/penalties/me` | angemeldet | zusätzlich Zeilen `kind: "league_sanction"` mit Block `sanction` (Art, Stand, Zeitraum, Frist, `can_appeal`, Einspruch); Teamstrafen für Captain, Vertreter und Hauptteam-Leitung. Wer verhängt hat, steht nicht dabei (`issued_by_name: "Liga-Leitung"`, kein `issued_by`) |
| `POST /api/penalties/sanctions/{id}/appeal` | Betroffene | Einspruch einlegen `{text}` |
| `GET /api/admin/penalties` | Verwaltung | Eingang: zeigt Liga-Strafen neben Fast-Lap-, Kampflos- und Vorfall-Einträgen, nur für Ligen, in denen die Person die Zuständigkeit `sanctions` hat (oder den Bereich Ligen); gelesen wird nach Liga gefiltert |

**Öffentlich:** Die Tabelle zeigt Punktabzug („−N Punkte Abzug“) und Disqualifikation als Hinweis an der Zeile (Web, TV, Druck;
die App liest dieselben Felder `deducted_points` und `exit`). Den Grund zeigt sie nicht. Personensperren stehen nirgends
öffentlich mit Namen: Kader und Matchseite zeigen sie nur den Beteiligten (Stand `sanctioned` wie jeder andere Stand).

**Benachrichtigungen** (`create_user_notification`, Schlüssel `sanction:<id>:<ereignis>:<user>`): `issued` (verhängt), `confirmed`,
`revoked`, `appeal` (an die Leitung mit `sanctions`, ohne die Ausgangsperson), `appeal_decided`. An die betroffene Person bzw. an
Captain, Vertreter und Hauptteam-Leitung; bei einer Spielsperre zusätzlich an Captain und Vertreter des Co-Teams (ohne Verstoß und
Begründung: „… ist gesperrt“), damit sie aufstellen können. Link `/my/penalties` („Meine Strafen“).

**Protokoll** (`audit_logs`, ohne Namen und ohne Begründungstext): `league.sanction.create`, `.confirm`, `.revoke`, `.appeal`,
`.appeal.decide` mit `sanction_id`, `kind`, `target_type`, `registration_id`, `state`, Längen der Texte.

**Aufbewahrung (Nr. 31, 136):** Nachweise in `proof_ids` tragen `match_proof_photos.keep_until` (ISO), solange die Strafe läuft,
ein Einspruch offen ist oder die Einspruchsfrist läuft: Ende der Sperre bzw. `appeal_until`, das spätere von beiden; ohne
bestimmbares Ende `9999-12-31`. Eine Sperre nach Spielen hält höchstens bis zum Ende ihrer Season; danach gilt die normale Frist. Jede Änderung an der Strafe und der stündliche Job (`league_sanction_bans.refresh_proof_holds`)
setzen den Wert neu; der Job löscht nichts, dessen `keep_until` in der Zukunft liegt.

**Kontolöschung und Auskunft:** `competition_sanctions` steht in `personal_data.py` (bleibt als Nachweis der Liga-Leitung, drei
Jahre nach der Kontolöschung endgültig gelöscht, wie `moderation_sanctions`; `account_erasure.RETAINED`). Die Auskunft enthält die
gegen die Person verhängten Strafen mit dem eigenen Einspruch, ohne die Kennungen der Leitung. Strafen eines Co-Teams tragen keine
Person und bleiben beim Co-Team. Der **eigene Einspruch gegen eine Teamstrafe** (`appeal.by`) steht in der Auskunft unter
`competition_sanction_appeals` (nur Art der Strafe und der eigene Text). Die Kontolöschung nimmt Kennung und Text heraus
(`league_sanctions.scrub_person`, `appeal.by_erased`); läuft das Verfahren noch, bleibt der Text ohne Kennung bis zur
Entscheidung und fällt dann weg (wie bei MOSS).

**Gesperrte Staffel:** Punktabzug und Disqualifikation schreiben in die Staffel und laufen unter ihrer Schreibsperre. Eine
gesperrte Staffel lehnt Verhängen, Widerruf und einen stattgegebenen Einspruch dieser beiden Arten mit 423 ab, bis die Leitung
sie entsperrt. „Strafe bleibt“ ändert nichts an der Staffel und geht auch in einer gesperrten.

**Season-Einstellungen:** keine neuen. Die Einspruchsfrist ist `appeal_hours` (E.2), die Regel beim Ausscheiden `exit_rule` (E.1).

**App (#2173, Folgepunkt):** `mobile/` ist unverändert. Die App zeigt den Stand `sanctioned` wie jeden anderen Stand der
Spielberechtigung und die Tabelle mit Abzug; eigene Strafen mit Einspruch fehlen dort noch.

### E.4 Leitstand (#2209)

Entscheidungen Nr. 28, 47, 152, 153. Logik in `services/league_desk.py`, Routen in `routes/league_desk_routes.py`, Oberfläche im Reiter
**Leitstand** der Season (`SeasonDeskTab.jsx`, Rundnachricht `SeasonBroadcastSheet.jsx`). **Keine neue Sammlung, keine neue Regel:** Der
Leitstand liest dieselben Quellen wie „Mein Dienst“ und die Reiter der Season und rechnet bei jedem Abruf frisch.

| Gruppe (`key`) | Quelle | Zuständigkeit (eine reicht) | Weg |
| --- | --- | --- | --- |
| `incidents` | `league_incidents.review_rows(season_id=…, include_involved=True)` | `results`, `disputes` | `/matches/{id}#vorfaelle` |
| `no_show` | `match_flow.proposal_rows(season_id=…)` | `matches`, `results` | Turnierleitung `?fall=ns-…` |
| `overdue` (Nr. 28) | `league_schedule.overdue_rows(season_id=…)` | `matches`, `results` | `/matches/{id}` |
| `lineups` (Nr. 47) | Spiele mit `lineup_overdue_at` und `lineups_missing` | `matches`, `results` | `/matches/{id}` |
| `procedures` (E.2) | `league_procedures.open_rows` | `disputes` | `/matches/{id}#verfahren-{pid}` |
| `sanctions` (E.3) | `competition_sanctions` vorläufig oder mit offenem Einspruch, `league_sanctions.admin_rows` | `sanctions` | `#strafen` |
| `applications` (B.4) | `league_applications` `submitted`/`in_review`, `accepted` ohne Zuteilung | `applications` | `#anmeldungen` |
| `roster` (B.4) | `league_transfers` `pending`, Spiel-IDs im Stand `late` (`league_roster.season_overview`) | `roster` | `#kader` |
| `reschedule` (D.1) | `league_schedule.pending_request` | `matches` | `/matches/{id}` |
| `rules` (B.2) | `league_rules.pending_release` | `rules` | Regelwerk der Season |

- **`GET /api/admin/leagues/seasons/{id}/desk`** (`require_league(ANY)`): `groups[]` mit `key`, `label`, `responsible`, `items[]`,
  `failed`; dazu `total`, `mine`, `can_broadcast`. Nur die Gruppen der eigenen Zuständigkeiten (Bereich Ligen: alle). Eine Aufgabe:
  `id` (`<art>:<kennung>`), `title`, `text`, `url`, `action`, `due_at`, `since`, `assignee` (`name`, `own`), `conflict`,
  `conflict_text`, `mine`, bei Vorfällen und Regelwerk `detail` (die Sätze baut die Oberfläche wie „Mein Dienst“).
- **Befangenheit (B.1):** Eigene Spiele (`involved_match_ids`), das eigene Team (`belongs_to_side`) und die eigene Ausgangsentscheidung
  bei Einsprüchen bleiben sichtbar, mit `conflict_text` („Das entscheidet eine zweite berechtigte Person“). Entschieden wird an der
  verlinkten Stelle, die Route prüft dort selbst. `mine` ist falsch bei Befangenheit, bei einem von jemand anderem übernommenen
  Verfahren und bei Verschiebungen (dort antwortet zuerst die Gegenseite).
- **Protokoll** `GET …/desk/log?page=` (`require_league(ANY)`): `audit_logs` mit `league.*` oder `match.*`, deren `target_id` die Season
  oder eine ihrer Staffeln ist oder deren `data.season_id` passt; 25 je Seite, neueste zuerst. Je Eintrag nur `label` (aus der Aktion),
  Zeit, Name der handelnden Person (sonst „Automatik“), Staffel und Spiel als Verweis - **nie** Felder aus `data` wie Gründe oder Namen. Strafen
  (`league.sanction.*`) sieht nur „Strafen“, Notausnahmen bei Befangenheit (`league.conflict.override`) nur „Liga verwalten“; der
  Bereich Ligen sieht alles. Indizes `target_id`/`data.season_id` je mit `created_at`.
- **Rundnachricht** (Nr. 153) `POST …/broadcast/preview` und `POST …/broadcast` mit `manage` oder `season` (B.1 kennt keine eigene
  Zuständigkeit dafür): `audience` `captains` (Vorgabe, `responsible_ids`) oder `players` (`player_ids`), `scope` `season`,
  `division` oder `staffel` mit `scope_id`; Anmeldungen `pending`/`approved`/`checked_in`, ohne gesperrte und abgeschaltete Konten und
  ohne die sendende Person. Betreff 3 bis 80, Text 10 bis 1000 Zeichen. Zustellung über `create_user_notification` (Art
  `league_broadcast`, Thema „Turnier-Updates“, Push-Kanal `lion_tournaments`) mit `dedupe_key` `league-broadcast:{season}:{request_id}:{user}`,
  Mail nach Wahl über `send_league_mail` (Vorlage `league_notice`) mit demselben Thema „Turnier-Updates“ wie Glocke und Push; `mailed`
  zählt nur wirklich eingereihte Mails. **Doppelversand:** Der
  Protokolleintrag `league.broadcast` mit der Kennung `league-broadcast:{season}:{request_id}` ist zugleich die Sperre; ein zweiter Aufruf
  mit derselben `request_id` antwortet mit `replay: true` und schickt nichts. Im Protokoll stehen Absender, Kreis, Zahl, Mail ja/nein und
  die Länge - nie der Text.
- **Versand im Hintergrund:** `POST …/broadcast` antwortet sofort mit `state: sending`, verschickt wird danach; je Person stehen
  `processed`, `delivered`, `mailed` und `progress_at` im Protokolleintrag. Wirft der Versand, steht der Eintrag auf `interrupted`; ohne
  Fortschritt seit 120 s gilt auch `sending` als hängend. `GET …/broadcast/{request_id}` liefert dann `stale: true`, der Dialog zeigt
  „Versand hängt – fortsetzen“ und schickt denselben Aufruf (gleiche Kennung, Betreff, Text) - zugestellt wird nur, wer die Nachricht noch
  nicht hat. Kennung und Eingaben merkt sich der Dialog je Season in `sessionStorage`, bis der Versand fertig ist. Das Protokoll zeigt den
  Stand mit „zugestellt“ und „bearbeitet“.
- **Mein Dienst:** `GET /api/users/me/duty?desks=1` liefert dazu `league_desks[]` je Season (Entwurf oder laufend) der eigenen Ligen
  mit `mine`, `total` und `url` auf `#leitstand`. Ohne `desks` (Startseite der Verwaltung) bleibt die Liste leer und kein Leitstand wird
  gerechnet. Die Kaderübersicht für Spiel-IDs „nach dem Stichtag“ liest der Leitstand nur, wenn es einen Eintrag `late_squad_ids` gibt.
- **App (#2173, Folgepunkt):** `mobile/` ist unverändert. Die Rundnachricht kommt dort als Push und in der Glocke an (Art
  `league_broadcast`); einen Leitstand gibt es in der App nicht.

### Season-Seite der Verwaltung (#2267)

`/admin/leagues/seasons/{id}` in Reitern nach dem Muster der Spielseite (#2249). Nur Oberfläche: **Daten und API unverändert**, jeder
Reiter schickt seine Felder an `PATCH /api/admin/leagues/seasons/{id}` (Teil-Anfrage, `exclude_unset`). Welcher Reiter welches Feld
trägt, steht in `frontend/src/lib/seasonTabs.js` (`TAB_FIELDS`, `TAB_PAYLOAD_KEYS`); ein Test verlangt, dass jedes Feld von
`seasonToForm` und `seasonPayload` genau einem Reiter gehört (#2023 „jede Angabe an genau einer Stelle“).

| Reiter | Sprungmarke | Inhalt | Speichern |
| --- | --- | --- | --- |
| Überblick | (keine), `#pruefung`, `#gestaltung` | Ablaufleiste, „Was fehlt noch?“ (`season_readiness`), Name, Sichtbarkeit und Stand mit Wirkung, Hinweis „Regelwerk muss freigegeben werden“, Gestaltung und Gewinne | `name`, `visibility`, `status`, Gestaltung, `prizes` (+ `readiness_override_reason`) |
| Leitstand (E.4) | `#leitstand`, `#protokoll`, `#rundnachricht` | Offene Aufgaben je Art, Protokoll der Season, Rundnachricht | nichts - erledigt wird an der verlinkten Stelle |
| Spielbetrieb | `#spielbetrieb`, `#modi`, `#mindestgroesse`, `#ergebnisregeln`, `#serie`, `#veto`, `#vorfaelle` | Modi der Season anhaken = Modi mit Maps im Pool, je Modus Maps und Bedarf; Map sperren, Versionen; Mindestgröße; Ergebnisregeln der angehakten Modi; Serie; Veto (D.3, #1618); Vorfälle und Pausen (D.5, #1619); Fristen nach dem Spiel | `best_of`, `team_size`, `game_mode_order`, `map_repeat`, `result_confirm_hours`, `lineup_amend_hours`, `map_break_after`, `map_break_minutes`, `incident_answer_minutes`, `incident_quota_per_map`, `clarification_mode`; Pool, Mindestgröße, Ergebnisregeln und Veto eigene Knöpfe |
| Termine | `#termine`, `#kalender`, `#terminregeln`, `#checkin` | Kalender, Sperrzeiten, Antwortfrist, Terminregeln (D.1), Check-in-Regeln (D.2, #1652) | Kalenderfelder, `blocked_periods`, `match_schedule_response_hours`; Terminregeln und Check-in eigene Knöpfe |
| Anmeldung und Kader | `#anmeldung`, `#selbstanmeldung`, `#spielberechtigung`, `#plattform`, `#anmeldungen`, `#kader` | Selbstanmeldung (B.4), Kader und Spielberechtigung (B.3, mit Mindestkader), Plattform und Eingabegerät (#2270), Eingang, Kaderübersicht | Felder von B.3/B.4, `min_squad_size`, `registration_deadline` (nur ohne Anmeldefenster sichtbar), `platform_field`, `allowed_platforms`, `crossplay`, `input_device` |
| Tabelle | `#tabelle`, `#punkte`, `#gleichstand` | Punkte, Gleichstand, Ausscheiden (E.1); je Staffel „Tabelle öffnen“ – Tabelle und Gleichstand-Entscheid stehen auf der Staffel-Seite (#2262) | `scoring_rules` |
| Regelwerk und Sperrliste | `#regelwerk`, `#sperrliste` | Stand des Regelwerks (B.2) mit Weg dorthin, Sperrliste (C.4) | Sperrliste eigener Knopf |
| Ligen und Staffeln | `#ligen`, `#staffeln`, `#uebertragen` | Liga N, Staffeln, Staffelgröße, Vorgaben übertragen | `max_staffel_size` |

- **Ungespeichertes:** Punkt am Reiter (auch ein geänderter, nicht gespeicherter Pool), beim Reiterwechsel eine Rückfrage mit
  „Jetzt speichern“ / „Später speichern“ (die Eingabe bleibt), beim Verlassen der Seite die Rückfrage der Spielseite. Besuchte Reiter
  bleiben geladen, Bausteine mit eigenem Speichern verlieren beim Wechsel nichts. Nach dem Speichern nimmt der Reiter den neuen Stand
  an, ungespeicherte andere Reiter behalten ihre Eingaben (`rebaseForm`).
- **Ablaufleiste** (`seasonPhases`): Vorbereitung bis zum Anmeldefenster, Anmeldung im Fenster (ohne Fenster „ohne Selbstanmeldung“),
  Einteilung bis zum Start, Spielbetrieb ab gestarteter Staffel (mit Spielwoche), Abschluss bei Stand `completed`/`archived` oder wenn
  alle Staffeln fertig sind. Der Stand bleibt die bewusste Schaltung der Leitung.
- **Regeltext:** kein Eingabefeld mehr. Mit Regelwerk ausgeblendet, ohne steht ein Hinweis mit Weg zum Regelwerk und der alte Text zum
  Lesen. Gelöscht wird nichts.
- **Beiname der Liga N:** Hinweis, wenn er die Stufe wiederholt („Liga 1“ → Titel „Liga 1 · Liga 1“).
- **Links:** Nachrichten zu neuen Anmeldungen zeigen weiter auf `#anmeldungen`, „Transfer beantragt“ auf `#kader`, „Zurück“ im
  Regelwerk auf `#regelwerk`. Unbekannte Marken öffnen den Überblick.
- „Neue Season aus …“ (F.2, #1627) steht als Knopf neben „Season löschen“, siehe „F.2 Neue Season aus dem Vorgänger“.
- „Season absagen“ (#2607) steht daneben, siehe „Season absagen“; an einer abgesagten Season stattdessen „Absage zurücknehmen“ (#2745),
  siehe „Absage zurücknehmen“.

### Season absagen (#2607, Entscheidung Nr. 302)

Eine Season lässt sich mit **einem Knopf** absagen, etwa wenn sich zu wenige anmelden. Vorher ging das nur über Umwege: jede Anmeldung
einzeln ablehnen, jede Staffel einzeln absagen, dann löschen (nur als Entwurf ohne Teams) oder archivieren - und das Archiv blendete die
Season ohne Hinweis aus. **Keine Mindestzahl, nie automatisch:** Die Leitung entscheidet, der Server warnt nur (unten „Warnung“).
Logik in `services/league_season_cancel.py`, Routen in `routes/league_routes.py`, Blatt `SeasonCancelSheet.jsx`, Folgen im Klartext
`lib/seasonCancel.js`, Schild `SeasonCancelledNotice.jsx`.

| Route | Wer | Zweck |
| --- | --- | --- |
| `GET /api/admin/leagues/seasons/{id}/cancel-plan` | `manage` | Was das Absagen täte: `can_cancel`, `cancelled`, `problems`, `kind`, `applications` mit `applications_by_status`, `staffeln`, `registrations`, `people` (Personen mit Nachricht), `teams` (Co-Teams bzw. Spieler), `carried` (übernommene Anträge), `predecessor`. Liest nur |
| `POST /api/admin/leagues/seasons/{id}/cancel` `{reason}` | `manage` | Absagen. Grund mindestens fünf Zeichen (422). Antwort `{ok, already, season, rejected, staffeln, notified}` |

- **Wann:** Season weder beendet noch archiviert, keine Staffel (auch Playoffs und Relegation) live, pausiert, beendet, mit Endstand oder
  mit einem gewerteten Spiel (`completed`, `forfeit`, ohne Vorschau). Sonst 409 mit dem Grund je Staffel. Team- und Solo-Season gleich.
- **In einem Schritt, unter Sperre:** erst die Turnier-Sperren aller Staffeln (sortiert), dann die Season-Sperre, zuletzt die Sperre des
  Map-Pools - dieselbe Reihenfolge wie beim Zuteilen und beim Anlegen einer Staffel. Unter der Sperre liest es die Staffeln neu: Kam
  inzwischen eine dazu oder ging eine weg, antwortet es 409 `CHANGED_MEANWHILE` (neu laden, noch einmal). Dann:
  1. Season `status: "cancelled"` mit `cancel_reason`, `cancelled_at`, `cancelled_by`, `status_before_cancel`. Damit ist die Anmeldung zu
     (`window_state` antwortet `closed`, das Fenster bleibt gespeichert).
  2. Jeder offene Antrag (`submitted`, `in_review`, `waitlist`, `accepted`, auch zugeteilt) wird `rejected` mit dem Grund,
     `season_cancelled: true`, ohne `active_key`; eine Zuteilung bleibt als Nachweis. Den Stand davor hält `before_cancel` fest (`status`,
     `decided_by`, `decided_at`, `decision_reason`, `auto_accepted`, `auto_problem` - nie `active_key`, #2745). Protokoll je Antrag
     `league.application.reject` mit `data.via: "season_cancel"` und `previous_status`.
  3. Jede Staffel, die nicht schon abgesagt oder archiviert ist, wird `cancelled` (`cancelled_with_season: true`, `status_before_cancel`
     seit #2745, Protokoll `tournament.status.change` mit `via: "season_cancel"` und `previous_status`) - **ohne** die Nachricht „Turnier
     abgesagt“ der Staffel. Die Staffel-Anmeldungen (`tournament_registrations`) bleiben, wie sie sind.
  4. Je Person **genau eine** Nachricht samt Mail (`create_user_notification`, Art `tournament_cancelled`, `meta.reason`
     `league_season_cancelled`, `dedupe_key` `league-season-cancelled:<season>:<user>` mit `unique_dedupe` - ab der zweiten Absage derselben
     Season (nach einem Zurücknehmen) mit `:<n>` dahinter -, Mail über `send_league_mail` mit
     `never_collect`): Captain und Vertreter je Co-Team (ohne beide die Hauptteam-Leitung), in der Solo-Liga die Person (aktives Konto).
     Dazu Zugeteilte ohne offenen Antrag (Sonderweg „Co-Team zuteilen“ bzw. „Spieler zuteilen“) - aber nur aus den Staffeln, die mit der
     Season abgesagt werden (`told_staffeln`): Wer nur in einer vorher einzeln abgesagten Staffel stand, hat seine Absage schon. Das Blatt
     zählt dieselbe Menge. Wer für zwei Co-Teams zuständig ist, bekommt eine Nachricht mit beiden Namen. Zeitkritisch wie jede Absage
     (Nr. 261, 267): nie in der Sammel-Mail, der Push wartet die Ruhezeit ab. Verschickt wird erst nach dem Lösen der Sperren.
  5. Protokoll `league.season.cancel` mit Grund, Anträgen, Staffeln, Zahl der Nachrichten und dem Stand davor.
- **Keine Befangenheit:** Das Absagen lehnt jeden Antrag gleich ab - auch den des eigenen Teams der Leitung. Es entscheidet über keinen
  einzelnen Antrag, darum gibt es hier keine Prüfung nach Nr. 73 (B.1) und keine Notausnahme.
- **Idempotent:** Ein zweites Absagen - auch gleichzeitig von einer zweiten Leitung oder nach einem Abbruch mittendrin - läuft dieselben
  Schritte noch einmal, findet nichts mehr zu tun und verschickt nichts doppelt (`already: true`, Grund und Protokoll bleiben die ersten).
- **Gleichzeitig ein Antrag:** Das Einreichen wartet auf die Season-Sperre. Kommt es vorher an, wird der Antrag mit abgelehnt; danach
  antwortet es 409 „Diese Season ist abgesagt.“
- **Danach kommt nichts mehr hinein** (409 mit `SEASON_CANCELLED` bzw. dem Satz des Wegs): Einreichen (`season_problems`), Entscheiden
  (Antrag abgelehnt), Zuteilen und Sonderweg (Staffel abgesagt), Statuswechsel der Staffel (`POST /tournaments/{id}/status`,
  `staffel_guard.season_cancelled_problem`, auch zurück in den Entwurf), Liga N anlegen und ändern, Staffel anlegen, Los, Verlängern der
  Nachmeldung, Startrechte einstellen, zusagen lassen und nachrücken, Kader (`CLOSED_SEASON_STATUSES`), „Vorgaben übertragen“
  (`…/sync`), Regelwerk veröffentlichen und zustimmen (`league_rules._publish`, `_give_consent`), Folge-Season aus der abgesagten
  Season (Vorschau nennt `NO_SUCCESSOR_CANCELLED`). Löschen einer abgesagten Season oder ihrer Liga N geht nicht; `delete-plan` trägt
  `cancelled: true`, das Blatt bietet kein Archivieren an und der Satz nennt die Sichtbarkeit „Aus“ (`CANCELLED_DELETE_HINT`). Der „Stand“
  lässt sich nicht mehr ändern (409, auch nicht archivieren); `cancelled`
  selbst setzt der Stand nie (409 „Absagen geht nur über …“), unverändert mitschicken stört nicht. Andere Felder (Sichtbarkeit,
  Gestaltung) bleiben änderbar. Der Job der Startrechte fasst abgesagte Seasons nicht an.
- **Zurücknehmen** geht mit „Absage zurücknehmen“ (#2745), siehe unten. Für einen Neustart ohne die alten Anmeldungen eine neue Season anlegen,
  mit Vorgänger über „Neue Season aus …“.
- **Startrechte (#1627, F.2a):** Eine abgesagte Season verbraucht keine. Sagt die Leitung eine Folge-Season ab, gibt sie `predecessor_id`
  frei (jetzt `cancelled_predecessor_id`, der eindeutige Index hält nur eine Folge-Season je Vorgänger); `predecessor` bleibt zur Anzeige.
  „Neue Season aus …“ beim Vorgänger geht dann wieder und vergibt dieselben Startrechte nach demselben Endstand neu, mit neuer Frist. Eine
  schon gegebene **Zusage** in der abgesagten Season gilt nicht weiter: Sie galt deren Terminen und Regeln, in der neuen Season sagt das
  Team neu zu (Fabian, Nr. 307). Den Satz „Startrechte aus der Vorgänger-Season gelten für die nächste Season weiter.“ lesen nur Captain
  und Vertreter übernommener Co-Teams (`carry_over`), nicht neu angemeldete.
- **Anzeige:** `GET /api/leagues`, `GET /api/leagues/{liga}/{season}` und der Kopf jeder Season tragen `cancel_reason` und `cancelled_at`
  (nie `cancelled_by`). Der Block `application` trägt `cancelled: true` und `cancelled_at`, `closes_at` ist höchstens die Absage - die
  Seite sagt „Abgesagt am …“ statt „Vorbei seit …“. Ligaseite: auf jeder Unterseite das Zustands-Schild „Abgesagt“ (`StatusChip`, Art `cancelled`, #1306)
  mit Datum und Grund, abgesagte Staffeln holen die Tabellen nicht nach oben; die Liga-Übersicht `/liga` sagt „Abgesagt am …“, die
  Esports-Kachel übergeht abgesagte Seasons wie beendete; die Teilen-Karte (`seo_render_routes.league_season_meta`) heißt „… · Abgesagt“
  mit dem Grund. Verwaltung: dasselbe Schild oben mit dem Weg zum Neustart, „Season absagen“, „Season
  löschen“ und „Neue Season aus …“ entfallen, der Stand steht nur lesend, die Ablaufleiste endet mit „Abschluss · abgesagt“.
- **Discord:** eine Meldung „Season abgesagt · …“ mit Grund und Link im Liga-Kanal, nur mit dem Schalter „Saisonende“ der Season und nur
  für öffentliche Seasons (`league_discord.season_cancel_post`, Schlüssel `season_cancelled:<season>`, ab der zweiten Absage
  `season_cancelled:<season>:<n>`, im Job gezählt wie das Saisonende).
  Spieltag-Meldungen gehen für eine abgesagte Season nicht mehr hinaus.
- **TV:** Die Staffeln sind abgesagte Turniere und erscheinen wie jedes abgesagte Turnier.
- **App:** unverändert. Die API liefert `status` und `cancel_reason`; die App zeigt eine abgesagte Staffel wie jedes abgesagte Turnier
  (`staffelStand` lässt `cancelled` als eigenen Turnier-Status stehen), einen unbekannten Season-Stand liest sie als nicht beendet - ohne
  Absturz. „Abgesagt“ mit Grund kommt im App-Paket.

**Warnung ohne Mindestzahl** (`league_season_cancel.entry_shortfall`): Ist die Anmeldung zu (Fenster samt Nachmeldefrist vorbei, ohne
Fenster der Meldeschluss `registration_deadline` vorbei) und hat noch keine reguläre Staffel begonnen, zählt sie je aktiver Liga N die
zugeteilten (`seat_stats`-Abfrage) und angenommenen ohne Zuteilung (bei ihrer `carry_over.division_id`, sonst bei der einzigen Liga N)
gegen das, was die Staffeln brauchen: je Staffel mindestens 2, ohne Staffel 2 (Fabian, Nr. 309). Reicht die Summe und wartet in der Liga N
niemand mehr ohne Zuteilung, prüft sie zusätzlich jede Staffel einzeln (3 und 1: „Liga 1 · Staffel B … 1 zugeteilt“). Fehlt etwas, steht in „Was fehlt noch?“ die Warnung
`entries_short` („Liga 1: Für den Spielplan sind zu wenige dabei – 1 angenommen oder zugeteilt, nötig sind mindestens 2. …“), und der
Job `league_season_shortfall` (alle 30 Minuten) schickt der Leitung mit `manage` einmal je Season die Meldung „Zu wenige für den
Spielplan“ (`dedupe_key` `league-season-shortfall:<season>:<user>`, Mail). Kein Text an Teams, nie automatisch abgesagt.

**Migration:** keine. Neue Felder fehlen in alten Seasons und bedeuten „nie abgesagt“; der Index auf `predecessor_id` bleibt, wie er ist.

### Absage zurücknehmen (#2745, Entscheidung Nr. 310)

Soll eine abgesagte Season doch stattfinden - etwa mit neuem Datum -, nimmt die Leitung die Absage mit **einem Knopf** zurück. Season,
Staffeln und Anmeldungen bekommen ihren Stand von vor der Absage, alle Betroffenen hören „Season findet doch statt“, danach setzt die Leitung
neue Termine. Logik in `services/league_season_cancel.py` (`restore_plan`, `restore`), Routen in `routes/league_routes.py`, Blatt
`SeasonRestoreSheet.jsx`, Folgen im Klartext `lib/seasonCancel.js` (`restoreConsequences`).

| Route | Wer | Zweck |
| --- | --- | --- |
| `GET /api/admin/leagues/seasons/{id}/restore-plan` | `manage` | Was zurückkommt: `can_restore`, `cancelled`, `restored` (schon zurückgenommen), `problems`, `kind`, `status` (Stand der Season danach), `cancel_reason`, `cancelled_at`, `staffeln` (`[{id, name, status, guessed}]`), `applications` mit `applications_by_status`, `kept_rejected` (von Hand abgelehnt, bleibt), `registrations`, `people`, `teams`, `predecessor` (`{id, name, restored, taken_by}`), `dates` und `dates_set` (was die Nachricht zu Terminen sagt), `hints`. Liest nur |
| `POST /api/admin/leagues/seasons/{id}/restore` `{reason}` | `manage` | Zurücknehmen. Grund mindestens fünf Zeichen (422). Antwort `{ok, already, season, applications, staffeln, notified, hints, dates, dates_set}` |

- **Recht:** wie beim Absagen „Liga verwalten“ mit bestätigter Zwei-Faktor-Anmeldung (`require_league("manage")`), sonst 403.
- **Wann:** nur eine abgesagte Season (sonst 409 „Diese Season ist nicht abgesagt …“, `NOT_CANCELLED`). War sie vor der Absage schon
  beendet oder archiviert (`status_before_cancel`), 409 `RESTORE_FINISHED` - das Absagen lässt das ohnehin nicht zu.
- **In einem Schritt, unter denselben Sperren wie das Absagen** (Turnier-Sperren aller Staffeln, Season, Map-Pool; Staffeln unter der
  Sperre neu gelesen, sonst 409 `CHANGED_MEANWHILE`):
  1. **Season** (Bedingung: noch `cancelled`): `status` = `status_before_cancel`; `cancel_reason`, `cancelled_at`, `cancelled_by`,
     `status_before_cancel` und `cancelled_predecessor_id` gehen weg und stehen als Eintrag in `cancel_history` - mit `restored_at`,
     `restored_by` und `restore_reason`.
  2. **Vorgänger:** `cancelled_predecessor_id` wird wieder `predecessor_id`, wenn keine andere Season ihn inzwischen trägt (z. B. über „Neue
     Season aus …“). Sonst bleibt die Season ohne Vorgänger (`predecessor_taken_by` im Eintrag), Vorschau und Antwort sagen es
     (`PREDECESSOR_TAKEN`): Startrechte laufen über die andere Season, „Übernahme neu berechnen“ geht hier nicht mehr, die übernommenen
     Anmeldungen kommen trotzdem zurück. Greift genau in diesem Moment eine andere Season zu (eindeutiger Index), gilt dasselbe.
  3. **Staffeln:** nur die mit `cancelled_with_season: true` - eine vorher einzeln abgesagte bleibt abgesagt. Zurück auf
     `status_before_cancel` der Staffel; bei Absagen vor #2745 auf `previous_status` aus dem Protokoll (`tournament.status.change`,
     `via: "season_cancel"`). Fehlt beides oder ist es kein Stand vor dem Start, sicher `draft` mit Hinweis `STAFFEL_GUESSED`. Dazu
     `restored_with_season: <n>` (die Runde), Protokoll `tournament.status.change` mit `via: "season_restore"`.
  4. **Anträge:** nur die mit `season_cancelled: true` - von Hand Abgelehntes bleibt abgelehnt. Zurück auf `before_cancel` (Status und
     Entscheidung); bei Absagen vor #2745 aus dem Protokoll (`league.application.reject`, `previous_status`) und der Entscheidung davor aus
     der Historie, ohne beides als eingereicht mit Hinweis `APPLICATION_GUESSED`. `active_key` entsteht neu (Co-Team
     `<season>:<squad>`, Person `<season>:user:<id>`); ist inzwischen ein anderer Antrag mit demselben Schlüssel offen, bleibt dieser
     abgelehnt (`APPLICATION_TAKEN`), bei gelöschtem Konto ohne Zuteilung ebenso (`APPLICATION_ERASED`). Neuer Schritt in der Historie
     (`season_restored: true`, Grund), `season_restored: <n>` am Antrag, Protokoll `league.application.restore`. Die Teams können danach wie
     gewohnt zurückziehen.
  5. **Staffel-Anmeldungen** (`tournament_registrations`): Das Absagen ändert sie nicht, darum gibt es nichts zurückzuholen.
  6. Protokoll `league.season.restore` (Grund, Stand, Grund der Absage, Anträge, Staffeln, Zahl der Nachrichten, Vorgänger, Hinweise) -
     im Leitstand unter „Season · Absage zurückgenommen“.
- **Nachricht** (nach dem Lösen der Sperren): je Person **genau eine** samt Mail über Glocke und Push wie beim Absagen
  (`create_user_notification`, Art `tournament_registration`, `meta.reason` `league_season_restored`, `timely`, `dedupe_key`
  `league-season-restored:<season>:<n>:<user>` mit `unique_dedupe`, Mail `never_collect`). Empfänger: Captain und Vertreter je
  zurückgeholtem Antrag (Solo: die Person) und Zugeteilte ohne Antrag in den zurückgeholten Staffeln - dieselbe Menge wie `audience` beim
  Absagen, ohne von Hand Abgelehnte. Wortlaut (`restore_texts`): „Season findet doch statt“ - „Die Liga-Leitung hat die Absage von … zurückgenommen
  – die Season findet doch statt. Grund: … Betroffen: …. Die Anmeldung gilt wieder mit ihrem Stand von vor der Absage. <Termine> Könnt ihr
  nicht mehr mitspielen, zieht die Anmeldung auf der Ligaseite zurück oder meldet euch bei der Liga-Leitung.“ **Termine** (`dates_text`):
  was schon in der Zukunft feststeht - „Anmeldung: … bis …“ bzw. „Anmeldung offen bis …“ und „Start: …“ -, sonst „Neue Termine folgen.“
  Wer die neuen Termine gleich mitteilen will, setzt sie vor dem Zurücknehmen im Reiter „Termine“ (das geht auch an der abgesagten Season).
- **Discord:** einmal „Season findet doch statt · …“ mit Grund und Terminen im Liga-Kanal (`league_discord.season_restore_post`, Schlüssel
  `season_restored:<season>:<n>`) - mit dem Schalter „Saisonende“, nur für öffentliche Seasons, nur wenn der Kanal die Absage gehört hat
  (ihre Meldung ist gesendet oder unterwegs) und höchstens sieben Tage nach dem Zurücknehmen. Der Job nimmt dafür auch Seasons im Entwurf
  mit einem Eintrag in `cancel_history`; Spieltag-Meldungen gehen weiter nur für laufende und beendete Seasons.
- **Idempotent:** Ein zweiter Klick - auch gleichzeitig von einer zweiten Leitung - antwortet `already: true`, schreibt keinen zweiten
  Eintrag, keinen zweiten Schritt und kein zweites Protokoll, und die Nachrichten sind schon verschickt (`dedupe_key`). Brach ein
  Zurücknehmen nach der Season ab, holt der zweite Klick Staffeln, Anträge und Nachrichten nach.
- **Danach geht alles wieder:** Alle Sperren der Absage hängen am Stand `cancelled` (`cancelled_problem`, `season_cancelled_problem`,
  `window_state`, Los, Startrechte, Regelwerk, Kader …) - mit dem Stand von vorher gelten sie nicht mehr: Termine und Anmeldefenster
  ändern, entscheiden, zuteilen, Liga N und Staffel anlegen, Staffel starten. Eine **zweite Absage** ist eine neue Absage: neue Nachrichten
  (`…:<n>` am Schlüssel), neue Discord-Meldung.
- **Neue Termine:** Nach dem Zurücknehmen steht oben „Absage zurückgenommen. Jetzt neue Termine setzen“ mit „Zu den Terminen“ und den
  Hinweisen des Servers - steht schon ein Termin in der Zukunft fest (`dates_set` der Antwort), nur „Termine stehen – prüf sie kurz.“
  Der Grund steht in beiden Nachrichten (Absage und Zurücknehmen) als Satz: Endet er ohne Satzzeichen, kommt ein Punkt dazu (`sentence`). Solange Start oder Ende der Anmeldung in der Vergangenheit liegen und keine Staffel begonnen hat, meldet „Was
  fehlt noch?“ die Warnung `restored_dates` (`restored_dates_warning`).
- **Anzeige:** Ligaseite, Übersicht und Teilen-Karte zeigen wieder den normalen Stand (die Absage-Felder sind weg). `cancel_history` ist nie
  öffentlich und geht nicht in eine Folge-Season (`league_successor.NOT_COPIED`).
- **Nicht zurück:** die Warnung „Zu wenige für den Spielplan“ (`league-season-shortfall:<season>:<user>`) - sie kam schon einmal je
  Season; „Was fehlt noch?“ zeigt sie weiter. Fristen von Startrechten laufen nach ihrem gespeicherten Datum weiter.
- **App:** unverändert, sie liest den Stand der Season wie bisher.
- **Abgebrochenes Zurücknehmen** (Review #2745): Steht die Season schon wieder, aber noch Staffeln mit `cancelled_with_season` bzw. Anträge
  mit `season_cancelled` (`rest_open`), sagt die Vorschau `resume: true`, `can_restore: true` und den Hinweis `RESUME`; die Season-Seite
  (`restore_pending` in `GET …/seasons/{id}`) zeigt den Knopf als „Zurücknehmen fortsetzen“, „Was fehlt noch?“ warnt mit
  `restore_unfinished`. Fortsetzen holt nur den Rest, Nachrichten gehen nicht doppelt. Offen ist ein Zurücknehmen auch, solange sein
  Eintrag in `cancel_history` kein `finished_at` trägt (Abbruch beim Verschicken): `finished_at` setzt erst der Abschluss (`_finish`), wenn
  nichts mehr liegt und die Nachrichten durch sind. Der Eintrag sammelt dabei die Hinweise (`notes`: nur Art und Kennung, kein Name -
  sofort gespeichert, auch wenn der Lauf danach abbricht). Ob Nachrichten fehlen, sagen die Merker (`restore_told` am Antrag,
  `told_registrations` am Eintrag) - auch nach einem harten Abbruch ohne Fehler; dann gibt es noch kein Protokoll. Die Personenzahl
  zählt dieselben Merker. Das Protokoll `league.season.restore` hat einen festen Schlüssel je Season und Runde
  (`league.season.restore:<season>:<n>`, Upsert): Doppelklick, Abbruch und Fortsetzen schreiben nie zwei, ein späterer Abschluss nur den
  neueren Stand (`data.round`, `data.people`, `data.notes`, `data.resumed`). `resumed_by` am Eintrag (beim Löschen eines Kontos
  geleert) nur, wenn wirklich ein Abbruch vorlag - beim Fortsetzen kam noch etwas zurück oder es fehlten Nachrichten, ohne dass ein anderer
  Lauf gerade verschickt (`telling_until`, zwei Minuten, unter der Sperre gesetzt). Ein Zurücknehmen auf eine fertig zurückgenommene Season
  (`finished_at`, nichts mehr zurückzuholen) verschickt nichts mehr - auch nicht an jemanden, der seine Glocke geleert hat - und schreibt
  nichts: Die Antwort sagt `already: true`, `notified: 0` und `message` (`ALREADY_RESTORED`).
  - **Plätze beim Zurückholen** (`_seat_plan`): Grundsatz ist der Stand vor der Absage - auch über `application_slots` bzw. dem Limit der
    Warteliste, wenn die Season damals legal darüber lag (übernommene Anträge, später gesenkte Plätze). Netto gerechnet: Die Absage hält
    die Belegung fest (`cancel_seats`, beim Zurücknehmen `seats_at_cancel`: Startplätze und Warteliste). Herabgestuft wird nur um
    `heute belegt + zurückkehrende Angenommene − max(Plätze, belegt zur Absage)`, für die Warteliste ebenso - Zuteilen, Abmelden und
    Neuanmelden in einer Lücke ändern daran nichts. Ältere Absagen ohne diese Zahl zählen, was seit der Absage neu belegt wurde
    (`_new_since_cancel`). Die zuletzt eingereichten zuerst (als Zeitpunkt verglichen), übernommene (`carry_over`) nie. Ein angenommener Antrag ohne Zuteilung kommt dann auf die Warteliste bzw. ohne Platz dort in den Eingang, ein Antrag
    auf voller Warteliste in den Eingang. Vorschau und Antwort sagen es (`SEAT_WAITLIST`, `SEAT_INBOX`, `SEAT_INBOX_NO_WAITLIST` bei
    ausgeschalteter Warteliste, `WAITLIST_FULL`), der Antrag trägt `restore_demoted` (geht mit der nächsten Absage weg), der Schritt der
    Historie den Grund (`demoted_why`). Die Nachricht sagt in einem eigenen Satz, wo die Anmeldung jetzt steht und warum (Startplatz vergeben,
    Warteliste voll bzw. ausgeschaltet; `_moved`). Herabgestuft heißt dabei genau: `restore_demoted` gesetzt und der heutige Status anders als
    vor der Absage (`_moved_state`) - steht der Antrag wieder wie vorher, liest er „gilt wieder“; hat die Leitung ihn inzwischen anders
    gestellt, nennt die Nachricht nur den heutigen Stand. Die Zuordnung läuft über die Kennung des Antrags.
  - **Empfänger** (`_restore_audience`): nur, wer von der Absage betroffen war - die in dieser Runde zurückgeholten Anträge und die
    Anmeldungen der zurückgeholten Staffeln, die zur Absage aktiv waren. Diese Liste hält das Absagen fest (`cancel_registration_ids`, beim
    Zurücknehmen als `registration_ids` am Eintrag); bei älteren Absagen gilt `created_at` bis `cancelled_at`, als Zeitpunkt verglichen.
    Wer nach einem Abbruch neu zugeteilt oder wieder angemeldet wurde, hört „findet doch statt“ nicht. Wer Bescheid hat, steht am Antrag
    (`restore_told`) bzw. am Eintrag (`told_registrations`) - die Vorschau zählt beim Fortsetzen nur die übrigen.
  - **Absagen gesperrt**, solange ein Zurücknehmen offen ist (`RESTORE_OPEN`, 409; der Knopf „Season absagen“ fehlt dann) - sonst
    bekämen liegengebliebene Anträge eine zweite Absage.
  - Die Vorschau zählt Liegengebliebene des letzten Zurücknehmens (`restore_skipped`, `restore_skipped_round`) unter `skipped`, nicht als
    „von Hand abgelehnt“ (`kept_rejected`).
- **Liegengebliebene Anträge:** Bleibt ein Antrag abgelehnt (Schlüssel vergeben, Konto gelöscht), verliert er `season_cancelled` und
  `before_cancel` und trägt `restore_skipped` (`taken` bzw. `erased`) samt Schritt in der Historie - er läuft in keinem späteren Durchgang
  wieder mit und bekommt keine Nachricht.
- **Altweg ohne festgehaltenen Stand:** Es zählt der Protokolleintrag genau dieser Absage (der erste ab ihrem Schritt in der Historie) und nur
  echte Entscheidungen, nie Schritte einer früheren Absage oder eines Zurücknehmens. Entscheidungsfelder (`decided_*`) bekommen nur
  „angenommen“ und „Warteliste“, der Zeitpunkt kommt aus der Historie (auf Millisekunden ungenau). `auto_problem` kommt zurück, wenn das
  Protokoll der Absage es trägt (seit #2745); bei älteren Absagen ist es nicht mehr da.
- **Konto löschen und Auskunft:** `before_cancel.decided_by` am Antrag sowie `cancelled_by` und `cancel_history[].cancelled_by`/`restored_by`
  an der Season fallen beim Löschen heraus (`league_applications.scrub_person`, `league_season_cancel.scrub_person`); in der Auskunft
  stehen die Anträge auch über `before_cancel.decided_by` und unter `league_season_cancels` die eigenen Schritte mit Zeit und Grund.
- **Öffentlich:** Keine Route außerhalb der Verwaltung zeigt `cancel_history` oder die Restfelder (`restored_with_season`,
  `season_restored`, `restore_skipped`) - ein Test fragt jede GET-Route als Gast, Captain und Mitglied ab.

**Migration:** keine. Ältere Absagen (vor #2745) tragen `before_cancel` und `status_before_cancel` an Antrag und Staffel nicht; das
Zurücknehmen liest den Stand dann aus Protokoll und Historie.

### Staffel: Absage zurücknehmen (#2766, wie Entscheidung Nr. 310)

Das Gegenstück zu „Staffel absagen“ (Staffel-Seite: vor dem Start der Knopf, danach der Stand „Abgesagt“, beides
`POST /tournaments/{id}/status` mit `cancelled`) - nach dem Muster der Season. Logik in `services/league_staffel_restore.py`, Routen in
`routes/league_routes.py`, Blatt `staffel/StaffelRestoreSheet.jsx`, Folgen im Klartext `lib/seasonCancel.js`
(`staffelRestoreConsequences`), Knopf in der Kachel „Status“ (`StaffelOverviewTab.jsx`).

| Route | Wer | Zweck |
| --- | --- | --- |
| `GET /api/admin/leagues/staffeln/{id}/restore-plan` | `manage` | Was zurückkommt: `can_restore`, `problems`, `status` (Stand danach), `guessed`, `cancel_reason`, `cancelled_at`, `registrations` (betroffen und noch dabei), `removed` (seither von Hand heraus), `people`, `matches` (`fixed`, `open`), `hints`, `resume`. Liest nur |
| `POST /api/admin/leagues/staffeln/{id}/restore` `{reason}` | `manage` | Zurücknehmen. Grund mindestens fünf Zeichen (422). Antwort `{ok, already, status, notified, hints, message?}` |

- **Was das Absagen einer Staffel verändert** (seit #2120 unverändert, auch in Season 1): nur `status` (eine laufende Pause wird
  abgerechnet, `paused_at` und `paused_until` fallen weg), Protokoll `tournament.status.change` mit `previous_status`, die Nachricht
  „Turnier abgesagt“ an die Spieler der aktiven Anmeldungen (Grund nur dort). Anmeldungen, Anträge, Zuteilungen, Spielplan und Spiele
  bleiben; eine abgesagte Staffel nimmt niemanden neu auf (`squad_registration.FINISHED_TOURNAMENT_STATUSES`). Seit #2766 hält das
  Absagen im selben Schreiben `staffel_cancel` fest: `status_before`, `reason`, `cancelled_at`, `cancelled_by`, `registration_ids` (aktive
  Anmeldungen, nur Kennungen), `seat_ids` und `seats` (die davon mit Platz), bei „Pausiert“ `paused_until`.
- **Stand davor** (`before`): aus `staffel_cancel`, sonst aus dem jüngsten Protokolleintrag `tournament.status.change` mit `data.status:
  cancelled` ohne `via: season_cancel`. Ein Stand vor dem Start heißt „Entwurf“ (#2262). Fehlt er: ohne festen Spielplan Entwurf, mit
  festem Spielplan „Pausiert“ (`guessed`, Hinweis in Blatt, Antwort und Eintrag) - nichts erfunden, die Leitung entscheidet danach. War die
  Staffel davor beendet oder archiviert, geht es nicht.
- **Was gegen das Zurücknehmen spricht** (409 mit Satz): nicht abgesagt; Season abgesagt (`SEASON_FIRST` - zuerst die Season); mit der
  Season abgesagt (`cancelled_with_season`, Weg über die Season); Season beendet oder archiviert (`SEASON_CLOSED` nennt den Weg: Stand
  der Season zurückstellen); Endstand (`final_table`); gesperrt; überbucht.
- **Keine Überbuchung (netto):** Es zählt die Belegung zur Absage (`seat_ids`, bei Altdaten die Anmeldungen bis zum Zeitpunkt der
  Absage). Zu viel ist nur, was seither einen Platz bekam - auch von der Warteliste nachgerückt - und über `max(max_participants, Belegung zur Absage)` hinausginge - dann 409, und die Leitung nimmt
  von Hand heraus. Eine seither gesenkte Staffelgröße allein hält nichts auf.
- **In einem Schritt, unter Sperre** (Turnier, dann Season): `status` auf den Stand davor (bei „Pausiert“ `paused_at` jetzt, `paused_until`
  nur, wenn es noch in der Zukunft liegt), `staffel_cancel` wandert als Eintrag nach `staffel_cancel_history` (`status_before`, `guessed`,
  `cancel_reason`, `cancelled_at`, `cancelled_by`, `restored_at`, `restored_by`, `restore_reason`, `registration_ids`, `seats`,
  `telling_until`), Bedingung „noch abgesagt, nicht mit der Season“ - gleichzeitig gewinnt genau einer. Protokoll
  `tournament.status.change` mit `via: "staffel_restore"` und Grund, mit festem Schlüssel
  `tournament.status.change:staffel_restore:<staffel>:<runde>` (Upsert). Nach dem Start zählt die Zeit der Absage wie eine Pause nicht als
  Spielzeit (`match_pause.settle_pause` ab `cancelled_at`, je Spiel einmal). Anmeldungen, Anträge und Spiele fasst es nicht an - von Hand
  Herausgenommenes bleibt draußen. Bricht der Lauf nach dem Zurückschreiben ab, holt „Zurücknehmen fortsetzen“ Protokoll, Spielzeit und
  Fristen nach - über die festen Schlüssel bzw. Merker nie doppelt.
- **Spieler-Fristen ruhen für die Dauer der Absage, Fristen der Leitung nicht** (Fabian, 02.12.2026). Kommt die Staffel in den
  Spielbetrieb oder auf „Pausiert“ zurück - einzeln oder mit der Season -, kommt `deadline_rests` (`{from: cancelled_at, to: restored_at}`)
  ans Turnier; überlappende Ruhezeiten zählen vereinigt, nie doppelt. Die Rechnung (`rest_times`) und das Verschieben gespeicherter
  Fristen samt Merkern (`staffel_restore_core`) liegen in Blatt-Modulen ohne Import-Kreis, damit Spieltag-Plan, Check-in, Season-Weg und
  Planung sie nutzen, ohne nach oben zu importieren. `rest_times.after_rests` verlängert eine Frist um die
  Ruhezeit, die vor ihr begann (ab ihrem Beginn gezählt). `response_deadline(..., rests=...)` verlangt die Angabe von jedem Aufrufer
  (Wächter-Test über das ganze Backend):
  - **Verlängert** (`rests=True` bzw. `after_rests`): Bestätigung gemeldeter Ergebnisse samt Mindestzeit zum Widerspruch und Ende der
    Spielwoche (`match_deadlines.auto_confirm_due`), Antwort auf Terminvorschläge und 72-h-Regel (`league_schedule`, `league_schedule_sweep`,
    `match_routes._schedule_deadline`), Vorschlag „nicht erschienen“ nach dem Check-in (`checkin_rules.no_show_info`), „Ergebnis fehlt“ und
    „überfällig“ (`league_schedule_sweep`), Protestfrist (`match_disputes.league_window_of`), Einspruch gegen Strafen
    (`league_sanctions._appeal_until`), Teilnehmerliste (`league_games.amend_deadline_for`). In Verfahren (`league_procedures`, eingeordnet
    nach dem, der handeln muss): Stellungnahme der Gegenseite und ihre Verlängerung, Nachweise zum Verfahren (`evidence_until`), MOSS-Datei
    (`_player_hours`) und jeder Einspruch - gegen einen Protestentscheid (`appeal_until`), eine Kampflos-Wertung oder Korrektur. Der Einspruch
    hat genau eine Rechnung (`league_procedures.appeal_deadline`) für Einlegen, Matchseite und die Anzeige am Saisonende
    (`league_final.running_deadlines`) - ein Test vergleicht Anzeige und Einlegen.
  - **Nicht verlängert** (`rests=False` bzw. ohne Ruhezeit): Fristen der Leitung in Verfahren (`league_procedures._lead_hours`: Zielfrist
    nach „Übernehmen“ und Eskalation, dazu die Eskalation in `league_procedure_sweep`), Aufbewahrung von Nachweisen
    (`match_proof_retention.protest_window`), Vorfälle (`answer_deadline`). Ein Test zählt je Stelle in `league_procedures`, welche Rechnung
    sie nimmt.
  - **Nachweise nie vor dem Protestrecht weg** (Spieler verlieren kein Recht): Das Löschdatum ist `max(Aufbewahrungsende ohne Ruhezeit,
    Protestfrist mit Ruhezeit)` (`protest_window`). Nach Season-Ende plus `evidence_keep_days` bleibt ein Nachweis, solange zu seinem
    entschiedenen Spiel die Protestfrist läuft (`_protest_possible`); ein eingelegter Protest hält ihn ohnehin
    (`match_proof_refs.match_hold`).
  - **Feste Zeitpunkte, keine Fristen:** Ein offener Verschiebungsantrag endet am alten Termin (`from_at`) - Job, Matchseite und Annehmen
    rechnen gleich. Das Check-in-Fenster (`window_of`) liegt um den Termin und verschiebt sich nicht; nach dem Zurücknehmen setzt die
    Leitung einen neuen Termin, der sein eigenes Fenster bringt. Nur der Vorschlag an die Leitung wartet um die Ruhezeit.
  - Gespeicherte Spieler-Fristen (`schedule_deadline_at`, `flow.veto.deadline_at` eines laufenden Vetos, `appeal_until` einer Strafe der
    Staffel in `competition_sanctions`, an Verfahren `evidence_until`, `statement.due_at`, `moss_requests[].due_at`, `appeal_until`)
    verschiebt `staffel_restore_core.after_restore` einmal (`rest_shifted_for`) - beim einzelnen Zurücknehmen und beim Zurücknehmen der
    Season (`league_season_cancel._restore_locked`), idempotent auch beim Fortsetzen, aber nur solange das Zurücknehmen nicht fertig ist
    (`finished_at`): Ein später zweiter Klick verschiebt nichts mehr. **Eine Regel** (`staffel_restore_core.moved`):
    1. Der Zeitpunkt des Zurücknehmens steht fest, bevor etwas geschrieben wird (`staffel_restoring_at` an der Staffel, bei der Season
       `restored_at` am Eintrag). Ist die Staffel beim Fortsetzen **noch abgesagt** (Abbruch vor dem Zurückschreiben), dauerte die Absage
       bis jetzt: Der Zeitpunkt wird auf jetzt gesetzt, und `deadline_rests` endet am tatsächlichen Zurückschreiben. Ist sie schon
       zurückgeschrieben, bleibt der feste Zeitpunkt. Je Spiel bzw. Strafe steht, bis wohin schon verschoben wurde (`rest_shifted_to`
       neben `rest_shifted_for`); nachgeschoben wird nur die Zeit seither (`moved(..., shifted_to=...)`), ein Objekt aus der Zwischenzeit
       bekommt die ganze Zeit. Bei der Season gilt dasselbe für Staffeln, die nach einem Abbruch zwischen Season und Staffeln noch
       abgesagt sind.
    2. **Ob** verschoben wird, entscheidet die Entstehung des Objekts: nur, was vor dem Zurücknehmen entstand (Verfahren `at`, Entscheid
       `resolved_at`, Verlängerung der Stellungnahme `extended_at`, MOSS-Anforderung `at`, Strafe `final_at` bzw. `created_at`, Antwortfrist
       `schedule_deadline_from` bzw. der offene Vorschlag `created_at`, Veto-Schritt). Was am oder nach dem Zurücknehmen entsteht, rechnet
       seine Fristen schon mit `deadline_rests` und wird nie angefasst - auch nicht beim Fortsetzen. `schedule_deadline_from` hält die
       Entstehung auch fest, wenn nach einer Ablehnung kein Vorschlag mehr offen ist.
    3. **Um wie viel:** Die Uhr der Frist steht in der Absage still - `Frist + (Zurücknehmen - max(Absage, Fensterbeginn))`, wenn die
       Frist in die Absage reicht. Fensterbeginn ist bei `evidence_until` nicht das Einreichen, sondern beim Protest die Entscheidung des
       Spiels, beim Einspruch die angefochtene Entscheidung, bei der Beanstandung die Meldung (`evidence_from`, bei Altdaten hergeleitet).
       Bei einer verlängerten Stellungnahme ist es der Beginn der Verlängerung (`extended_from`) nur, wenn er nicht nach dem Verlängern
       (`extended_at`) liegt - also die alte Frist schon abgelaufen war und die Uhr neu startete. Wurde vor Ablauf verlängert
       (`extended_from` = alte Frist, in der Zukunft), lief die Uhr seit dem Einreichen durch: Fensterbeginn bleibt `at`
       (`statement_origin`).
    4. **Reihenfolge:** Erst die gespeicherten Fristen verschieben, solange die Staffel noch abgesagt ist (die Zeit-Jobs lassen dort keine
       Spieler-Frist auslaufen), dann den Stand zurückschreiben - so läuft zwischen beiden nichts aus.
    5. „Noch zu verschieben“ (`shift_open`) zählt nur Spiele bzw. Strafen mit vor dem Zurücknehmen entstandenen, noch nicht verschobenen
       Fristen; ein Spiel ohne etwas zu verschieben bekommt sofort den Merker.
    Ein Invarianten-Test spielt Entstehung vor, in und nach der Absage, Abbruch an jeder Stelle mit Fortsetzen, Doppelklick, späten
    Klick und den Weg über Staffel und Season durch. Geschrieben wird je Spiel mit `updated_at` und auf den
    gelesenen Stand (wie `league_procedures._save_row`): Ein Zeit-Job, der vorher gelesen hat, überschreibt die Verschiebung nicht, sondern
    bekommt 409 und rechnet im nächsten Lauf neu. Scheitert das Schreiben dreimal, fehlt der Merker, `_finish` setzt kein `finished_at`
    (`shift_open`), und „Zurücknehmen fortsetzen“ holt es nach. Liefen bei Altdaten in der Absage Stellungnahme oder MOSS-Anforderung aus
    (`expired_at` bzw. `missing_at` in der Absage), holt das Zurücknehmen sie zurück. Dort auch `settle_pause` für die Spielzeit.
  - Jede Feldliste von Turnieren, die Fristen rechnet, nimmt `deadline_rests` mit (Wächter-Test). Eine Verschiebungslogik für Fristen gab
    es bei der Pause nicht - die Pause rechnet nur die Spielzeit ab.
  - Solange die Staffel abgesagt ist, lädt der Job `league_veto` ihre Vetos gar nicht erst und erinnert nicht, und der Zeit-Job der
    Verfahren (`league_procedure_sweep`) lässt Stellungnahme und MOSS-Datei nicht auslaufen; Zielfrist und Eskalation der Leitung laufen
    weiter. Die Vorschau sagt
    „Offene Fristen verlängern sich um … Tage“; ohne Zeitpunkt der Absage (Altdaten ohne Protokoll) verlängert sich nichts, und sie sagt
    das.
- **Start in der Vergangenheit:** Kommt eine Staffel vor dem Start zurück und ist ihre erste Spielwoche schon vorbei, nennt die Vorschau es
  (`START_PAST`) - ebenso die Planung vor „Liga starten“ (Warnung `start_in_past`, starten geht trotzdem). Nur für Staffeln mit einer
  Absage; gewöhnliche Staffeln bleiben ohne diese Warnung.
- **Nachricht:** Je Person genau eine „Staffel findet doch statt“ samt Mail (Art `tournament_registration`, `meta.reason`
  `league_staffel_restored`, `dedupe_key` `league-staffel-restored:<staffel>:<runde>:<user>` mit `unique_dedupe`, Mail über
  `send_league_mail` mit `never_collect`) an dieselben Personen wie die Absage: alle Spieler der Anmeldungen, die zur Absage aktiv waren
  (`registration_ids`, bei Altdaten `created_at` bis zur Absage) und es noch sind. Discord: nichts (Staffeln tragen `discord_skip`, die
  Absage meldete auch nichts). Eine neue Absage nach dem Zurücknehmen schickt „Turnier abgesagt“ neu (`dedupe_key` mit `:<n>`).
- **Abbruch, Fortsetzen, Doppelklick:** wie bei der Season. Merker `told_registrations` am Eintrag (nur Kennungen von Anmeldungen),
  `telling_until` gegen den Doppelklick, `resumed_by` beim Fortsetzen, `finished_at` am Schluss. Protokoll `league.staffel.restore` mit
  festem Schlüssel `league.staffel.restore:<staffel>:<runde>` (Upsert). Offen (`rest_open`): Die Staffel-Seite zeigt „Zurücknehmen
  fortsetzen“ (`staffel_restore.pending` an `GET /tournaments/{id}`, nur für `manage`).
- **Statusfeld:** Weg von „Abgesagt“ geht es nur noch über diesen Knopf (`staffel_guard.staffel_cancelled_problem`, 409); Archivieren
  bleibt (Fabian, 02.12.2026). Mit der Season abgesagt nennt der Satz den Weg über die Season. Erneut absagen geht erst, wenn ein offenes
  Zurücknehmen fortgesetzt ist (`cancel_problem`, 409 `RESTORE_OPEN`); die Staffel-Seite blendet „Staffel absagen“ und „Abgesagt“ so
  lange aus.
- **Konto löschen und Auskunft:** `staffel_cancel.cancelled_by` und `staffel_cancel_history[].cancelled_by`/`restored_by`/`resumed_by`
  fallen beim Löschen heraus (`league_staffel_restore.scrub_person`); in der Auskunft stehen unter `league_staffel_cancels` die eigenen
  Schritte mit Zeit und Grund.
- **Öffentlich:** `staffel_cancel`, `staffel_cancel_history`, `deadline_rests` und die Felder der Season-Absage an der Staffel
  (`cancelled_with_season`, `status_before_cancel`, `restored_with_season`) stehen in keiner Antwort, auch nicht in der Antwort auf das
  Speichern (`PUT /tournaments/{id}`): `league_staffel_restore.strip` bzw. `PUBLIC_HIDDEN_TOURNAMENT_FIELDS`. Ein Test fragt jede GET-Route
  als Gast, Spieler und Mitglied ab.

**Migration:** keine. Ältere Absagen tragen `staffel_cancel` nicht; das Zurücknehmen liest den Stand dann aus dem Protokoll.

### F.1 Saisonabschluss (#1645)

Abgeschlossen wird **je Staffel**; die Season ist abgeschlossen, wenn alle ihre Staffeln abgeschlossen sind (Entwurf, abgesagt und
archiviert zählen nicht). Der Abschluss friert die Tabelle ein. Logik in `services/league_final.py`, Routen in
`routes/league_final_routes.py`, Oberfläche im Reiter **Abschluss** der Season-Seite (`SeasonCloseTab.jsx`, `lib/leagueFinal.js`).
Entscheidungen Nr. 154 bis 157.

**Sammlung `league_final_tables`** (neu, ohne Migration): eine Zeile je Fassung des Endstands einer Staffel.

| Feld | Inhalt |
| --- | --- |
| `id`, `tournament_id`, `league_id`, `season_id`, `division_id`, `staffel` | Zuordnung |
| `version` | 1, 2, … je Staffel; eindeutig mit `tournament_id` |
| `active` | `true` für die geltende Fassung (höchstens eine je Staffel, Teilindex `league_final_active`) |
| `closed_at`, `closed_by` | wann und wer abgeschlossen hat |
| `rows` | die Tabelle wie öffentlich: Platz, Punkte, Maps, `forfeit_won`/`forfeit_lost`, `deducted_points`, `exit`, `tiebreak`, `lead_decision` |
| `participants` | Teams in der Wertung |
| `champion_place`, `champion` | ob Platz 1 hier der Meister ist (oberste Liga N), und wer: `{registration_id, display_name, team_id}` oder `null` |
| `decisions` | die geltenden Entscheide der Leitung: `{id, registration_ids, names, reason, method, decided_at}` |
| `rules` | `{table: …}` (Punkte, Reihenfolge, Remis, Default-Win, Ausscheiden von jetzt) und `version: {id, version, label}` des Regelwerks |
| `title` | Namen von Liga, Season, Liga N und Staffel zum Zeitpunkt des Abschlusses |
| `zones`, `promotion` | seit F.2: die Zonen der Liga N beim Abschluss (`league_zones.effective`) und je Anmeldung die Zone (nur Zeilen mit Zone); jede Zeile in `rows` trägt `zone` |
| `sides`, `team_ids`, `player_ids` | seit F.2: je Anmeldung Hauptteam, Co-Team und Spieler (eingesetzt, sonst Kader des Co-Teams) - Quelle der Season-Historie |
| `status_before` | Stand der Staffel vor dem Abschluss |
| `reopened_at`, `reopened_by`, `reopen_reason` | gesetzt, sobald die Fassung wieder geöffnet wurde |

Am Turnier steht dazu `final_table: {id, version, closed_at}` (sonst `null`) und `status_before_final`; an der Season
`final_closed_at`, wenn der Abschluss sie beendet hat.

**Lesen:** `tournament_view_routes._standing_rows` liefert für eine abgeschlossene Staffel `rows` der geltenden Fassung statt
einer Rechnung (`league_final_read.frozen_rows`, Blatt-Modul ohne Import-Kreis) - damit lesen Ligaseite, Turnierseite, TV, Ergebnis-PDF und App denselben Endstand.
Eine spätere Änderung an `scoring_rules`, `point_deductions`, `table_decisions` oder an einem Spiel ändert ihn nicht. Die
Verwaltung rechnet weiter (`live=True`: Reiter „Tabelle“, Vorschau im Cockpit). Der Platz im Profil
(`profile_references`) kommt ebenfalls aus dem Endstand. `GET /api/leagues/<liga>/<season>/staffeln/<staffel>` trägt
`staffel.final`: `{version, closed_at, champion, decisions: [{names, reason, method, method_label}], rules_label}` oder `null` -
nie, wer abgeschlossen hat.

**Sperrgründe (Nr. 154, `blockers`)** - jeder mit `code`, `label`, `text`, `count` und `items: [{text, url, until?}]`:

| `code` | Bedeutung | Quelle |
| --- | --- | --- |
| `not_started` | Staffel läuft nicht (Stand außerhalb `live`, `paused`, `completed`, `results_published`) | `tournaments.status` |
| `no_matches` | kein gewertetes Spiel | `matches_v2` |
| `open_matches` | ein Spiel mit zwei Seiten ist weder gespielt noch kampflos noch abgesagt | `matches_v2.status` |
| `pending_results` | ein eingetragenes Ergebnis liegt noch für „Rückgängig“ bereit und ginge gleich hinaus | `matches_v2.pending_result` |
| `incidents` | offener Vorfall oder „Serie feststellen“ | `league_incident_rules.open_incidents`, `lead_task` |
| `procedures` | offene Beanstandung, offener Protest oder Einspruch | `league_procedures.open_rows` |
| `sanctions` | vorläufige Sperre oder offener Einspruch gegen eine Strafe der Staffel | `competition_sanctions` |
| `deadlines` | laufende Protestfrist, Einspruchsfrist gegen Kampflos-Wertung, Korrektur, Protestentscheid oder Strafe | `match_disputes.league_window_of`, `appeal_until`, `league_sanctions.appeal_refusal` |
| `champion_tie` | Gleichstand um den Meistertitel in der obersten Liga N ohne Entscheid (Nr. 156) | Tabelle |
| `zone_cross_tie` | letzte offene Staffel der Liga N, und im Vergleich über Staffeln hinweg (#1627, F.2) steht die Grenze in einem Gleichstand ohne Entscheid | `league_cross_zones.resolve` |
| `no_champion` | in der obersten Liga N steht kein Team mehr in der Wertung | Tabelle |
| `incomplete_close` | Abschluss abgebrochen: Marke `final_table` am Turnier, aber keine aktive Fassung (nur Cockpit, Ausweg „Wieder öffnen“) | `league_final_tables` |

Hier steht keine zweite Regel: Fristen und Zustände kommen aus den Bausteinen von D.5, E.2 und E.3. Sobald der Leitstand
(E.4, `league_desk`) auf `main` ist, lesen beide dieselben Bausteine.

**Gleichstand auf Platz 1 (Nr. 156):** Meister ist in jeder Staffel der obersten Liga N (kleinste Stufe) das beste Team, das
noch in der Wertung steht (`league_final.leaders`). Ausgeschiedene zählen nicht mit - auch wenn sie mit der Regel `half`
rechnerisch vorn stehen. Stehen die besten Aktiven nach allen Kriterien gleich, verlangt der Abschluss einen Entscheid über
`PUT …/staffeln/{tid}/table-decision` (E.1). Neu ist das Feld `method` (`playoff` Entscheidungsspiel, `lot` Los, `lead`
Entscheid der Leitung); es steht im Entscheid, in `lead_decision.method` der Tabellenzeile und im Endstand. Für den Entscheid
um den Meistertitel ist es Pflicht (422 ohne Angabe, `league_final.decides_champion`), sonst freiwillig. Führt die Season `lead_decision` nicht in
`table_tiebreakers`, sagt das Cockpit, dass das Kriterium zuerst aufgenommen und übertragen werden muss. In unteren Ligen
bleibt ein geteilter Platz 1 geteilt und sperrt nichts.

**Abschließen** (`POST …/staffeln/{tid}/close`, `{confirm: true, conflict_reason?}`): Zuständigkeit `season`; wer zu einem
Team der Staffel gehört, schließt nicht ab (403, Superadmin als Notausnahme mit Grund). Unter der Schreibsperre des Turniers;
den Abschluss gewinnt, wer `tournaments.final_table` zuerst setzt - jeder zweite bekommt 409. Scheitert danach das Schreiben
der Fassung, fällt die Marke wieder weg: Die Staffel bleibt offen und abschließbar. Bricht der Prozess genau dazwischen ab
(Marke ohne aktive Fassung), zeigt das Cockpit „Unvollständig“ mit dem Sperrgrund `incomplete_close`; „Wieder öffnen“ nimmt
die Marke dann mit Grund zurück (`league_final._free_incomplete`, Protokoll `league.final.repair`, ohne zweite Person und
ohne Nachricht). Folgen: Staffel `completed`,
Meister-Eintrag, Season `completed`, wenn alle Staffeln abgeschlossen sind, Protokoll `league.final.close`, Nachricht an
Captains und Vertreter (`dedupe_key` `league-final:<fassung>:closed:<person>`). Ein Fehler in einer dieser Folgen kippt den
Abschluss nicht, er steht im Log (`league_final._follow_up`); dasselbe gilt beim Wiederöffnen.

**Schreibsperre nach dem Abschluss:** Eine Stelle entscheidet (`league_final_read.closed_refusal` bzw. `ensure_not_closed`),
jeder Schreibweg fragt sie - in der Route vor und unter der Schreibsperre des Turniers und noch einmal in der Schreibfunktion.
Antwort ist immer 409 mit „Die Staffel ist abgeschlossen. Erst im Reiter ‚Abschluss‘ wieder öffnen, dann korrigieren.“

| Weg | Stelle |
| --- | --- |
| Ergebnis eintragen, korrigieren, bereitlegen | `match_planning.ensure_tournament_accepts_results`, `v2_result_submission.submit_v2_result`, `result_hold.hold_result` |
| „Rückgängig“ eines veröffentlichten Ergebnisses | `match_routes.undo_match_result`, `result_hold._revert_published` |
| Veröffentlichen eines bereitliegenden Ergebnisses | `league_permissions.held_result_refusal` (das Ergebnis wird verworfen, die Person bekommt eine Nachricht) |
| Kampflos, Meldung der Teams, Teilnehmerliste, Einspruch und Entscheidung am Spiel, `PATCH` des Spiels | `match_routes._ensure_staffel_open` |
| Vorfall melden, beantworten, entscheiden, Serie feststellen | `league_incident_routes._context` |
| Einspruch einlegen und jeder Schritt in einem Verfahren (Ergänzen, Zurückziehen, Stellungnahme, Zuweisen, Entscheid, MOSS) | `league_protest_routes._context` |
| Tabellen-Entscheid, „beide nicht erschienen“ | `league_table_routes._staffel` |
| Austritt und Disqualifikation in der Teilnehmerliste | `tournament_removal_routes.remove_participant` |
| Strafe „Punktabzug“ oder „Disqualifikation“ verhängen oder widerrufen | `league_sanctions.refuse_closed_effect`, beim Verhängen noch einmal unter der Schreibsperre in `create` (andere Strafen bleiben möglich) |
| Stand der Staffel ändern (jeder Stand, auch „Archiviert“) | `staffel_guard.staffel_status_problem` (400) |

Chat, Terminvorschläge und das Lesen bleiben offen. Neue Vorgaben der Season (Protest-Einstellungen, „Vorgaben auf Staffeln
übertragen“) gehen an einer abgeschlossenen Staffel vorbei wie an einer gesperrten - eine längere Einspruchsfrist öffnet
dort nichts wieder.

**Wieder öffnen** (Nr. 155, `POST …/staffeln/{tid}/reopen`, `{reason, emergency_reason?, conflict_reason?}`): Pflichtgrund
(mindestens fünf Zeichen), Zuständigkeit `season`, und eine **zweite Person** - wer abgeschlossen hat, bekommt 403; der
Superadmin nur mit `emergency_reason` (Protokoll `league.conflict.override`, `final_reopen_own`). Die Fassung bleibt mit
`active: false` und Grund im Verlauf, die Staffel bekommt ihren Stand von vorher, die Tabelle wird wieder gerechnet. Eine
Season, die der Abschluss beendet hat, läuft wieder; eine von Hand beendete bleibt. Der nächste Abschluss schreibt die nächste
Fassung. Protokoll `league.final.reopen`, Nachricht an die Captains ohne den Grund.

**Meister-Eintrag:** ein Eintrag in `tournament_awards` je Staffel der obersten Liga N (`rank: 1`, `league: {title: "Meister",
division_label, staffel, final_table_id, version}`), am Team (`team_id`) und an den Spielern (`player_ids`: wer in der Staffel
mindestens einmal aufgestellt war, ohne Aufstellungen der Kader). `awards_for_user` zeigt Liga-Titel nur über `player_ids`,
nicht jedem Mitglied des Hauptteams; `rank_label` heißt „Meister“. Beim Wiederöffnen ruht der Eintrag (`suspended`; Profil,
Teamseite und die Sieger-Karte der News zeigen ihn dann nicht), beim
neuen Abschluss bleibt er für dasselbe Team derselbe und wechselt sonst das Team - nie zwei. Turnier-Pokalzähler, XP und
Jahreswertung bleiben unberührt (Erfolge zählen keine Staffeln). Belohnungen je Platz kamen mit F.4 (#2214, unten).

**Archiv:** Eine abgeschlossene Season (`completed`) bleibt auf Ligaseite und Übersicht sichtbar, mit Endstand. `archived`
blendet sie wie bisher aus.

**Cockpit** (`GET /api/admin/leagues/seasons/{id}/closing`, jede Zuständigkeit): `season`, `can_act`, `superadmin`,
`methods`, `responsible` und je Staffel `closed`, `final`, `blockers`, `standings` (Vorschau bzw. Endstand), `table_rules`,
`ties` (mit `own_team`), `can_decide`, `champion`, `champion_place`, `own_team`, `can_close`, `closed_by_me`, `can_reopen`,
`history`. Dazu `cross[]` und `cross_methods`: Plätze über Staffeln hinweg (#1627, F.2). `GET …/staffeln/{tid}/final-tables/{version}` liefert eine Fassung mit ihrer Tabelle.

**Nicht in F.1:** Belohnungen und Banner (F.4, #2214), die App (#2173 - sie liest den Endstand schon über die Tabellen-Route, zeigt
aber kein „Endstand“). Zonen und Folge-Season kamen mit F.2 (unten).

### F.2 Neue Season aus dem Vorgänger (#1627)

Entscheidungen Nr. 158 bis 161, dazu 11c, 34b, 43, 75. Zonen in `services/league_zones.py` (Blatt-Modul), die neue Season in
`services/league_successor.py` mit `routes/league_successor_routes.py`, Abmelden in `services/league_applications.py`, Historie in
`services/league_history.py`. Oberfläche: Blatt „Neue Season aus …“ (`SeasonSuccessorSheet.jsx`, `lib/leagueSuccessor.js`), Zonen
im Liga-N-Blatt (`SeasonDivisionsTab.jsx`) und an jeder Tabelle (`StandingsTable.jsx`, `lib/leagueTable.js`).

**Zonen** (`league_divisions.zones`, Nr. 158): `{promote, relegate, playoff_promote, playoff_relegate}`, ganze Zahlen 0–10, fehlt
das Feld: 1/1 ohne Relegation. Je **Staffel** gezählt. Dazu optional `promote_best` und `relegate_worst` über alle Staffeln der
Liga N (#1627, siehe „Zielregel je Zone über Staffeln hinweg“ unten). Die oberste aktive Liga N hat nie Aufstieg, die unterste nie Abstieg
(`effective`, auch wenn etwas anderes eingestellt ist). Zusammen mehr Plätze als `max_staffel_size` der Liga N: 422 „Die Zonen
überschneiden sich“ - auch, wenn eine kleinere Staffelgröße gespeicherte Zonen überschneiden ließe. Gepflegt über `POST/PATCH
…/divisions` (`zones`), die Verwaltung bekommt je Liga N `zones`, `zones_effective` und `zones_label`.

| Zone (`row.zone`) | Wer | Wirkung in der neuen Season |
| --- | --- | --- |
| `promotion` | die ersten `promote` der Staffel | eine Liga N höher |
| `playoff_promotion`, `playoff_relegation` | die Plätze danach bzw. davor | vorbereitet: farbig, die Teams bleiben (keine Wirkung) |
| `relegation` | die letzten `relegate` | eine Liga N tiefer |
| `out` | ausgetreten oder disqualifiziert (`exit`) | fällt heraus |
| `null` | alle anderen | bleibt |

- **Reihenfolge** (Nr. 43, 159): erst die Teams in der Wertung nach Platz, dahinter die Ausgeschiedenen - auch unter der Regel
  `half`, die sie rechnerisch vorn lässt. Ausgeschiedene steigen nie auf und belegen zuerst die Abstiegsplätze. Wer mit
  annullierten Spielen ausschied, steht in keiner Tabelle und kommt ebenfalls nicht mit.
- **Erst mit dem ersten gewerteten Spiel** gibt es Zonen (`started`).
- **Tabelle:** `_standing_rows` schreibt `zone` an jede Zeile einer Staffel (live gerechnet). Der Abschluss friert die Zeilen samt
  `zone` ein; ein Endstand von vor F.2 bekommt beim Lesen die Zonen nach der heutigen Einstellung. Web (`data-zone`, Strich links,
  Legende `ZoneLegend`, Wort für Screenreader), TV (`tv-standings__row[data-zone]`, `zone` in `tv_display.STANDING_FIELDS`) und Ergebnis-PDF (Wort hinter dem Namen,
  farbiger Strich, `pdf_service._ZONE_COLORS`) lesen dasselbe Feld. Farben: Grün hinauf, Orange hinunter, Relegation heller.
- **Gleichstand an einer Zonengrenze** (Nr. 156 „später Auf-/Abstieg“): Sperrgrund `zone_tie` im Abschluss, solange Teams auf
  demselben Platz nach `assign` verschiedene Zonen bekämen (überlappende Zonen, in denen alle gleich Platzierten in derselben Zone
  landen, sperren nicht). Entschieden wird wie beim Meister über `PUT …/table-decision` (Art
  freiwillig, das Cockpit fragt sie ab); im Cockpit stehen sie in `ties` mit `kind: "zone"` (Meister: `kind: "champion"`).

**Neue Season** (`GET`/`POST /api/admin/leagues/seasons/{id}/successor`, Zuständigkeit **`manage`** wie beim Anlegen einer Season):

| Schritt | Verhalten |
| --- | --- |
| Voraussetzung | Jede Staffel, die zählt (wie F.1: Entwurf, abgesagt, archiviert nicht), ist abgeschlossen; mindestens eine aktive Liga N. Sonst `problems` in der Vorschau und 409 beim Anlegen |
| Vorschau | `copied`, `dates_to_set`, `map_pool`, `loadout_bans`, `rules` (`kind`: `draft` eigenes Regelwerk wird Entwurf, `league` das der Liga gilt weiter, `none`), je Liga N `teams` mit `movement` (`up`, `down`, `stay`) und `capacity` (Platzprüfung, #1627), `capacity_hints`, `dropped` mit Grund, `successor` (schon angelegt), `relegation_note` |
| Anlegen | `{start_date, name?, confirm: true}` (ohne `confirm` 422). Über `league_service.create_season` mit Nummer + 1, `status: "draft"`, `visibility: "off"`, `predecessor_id`, `predecessor` |
| Übernommen | jedes Feld der Season außer `NOT_COPIED` (Kennung, Nummer, Name, Slug, Stand, Sichtbarkeit, Zeiten) und Feldern auf `_at`: also auch Ergebnis-, Termin-, Check-in-, Erinnerungs-, Veto- und Protest-Regeln, Vorgaben der Woche, Plätze und Warteliste |
| Neu zu setzen | `start_date` (Pflicht), `blocked_periods`, `registration_deadline`, Anmeldefenster, `transfer_windows`, `roster_deadline` |
| Liga N | die aktiven mit `level`, Beiname, `overrides`, `zones`, Gewinnen (ohne das Los der alten Season, `draw`). Ziel eines Teams (`target_level`): erst die Stufe rechnen (±1 oder gleich), dann auf die nächste aktive Liga N abbilden; liegen zwei gleich nah, entscheidet die Richtung (ohne Bewegung die tiefere) - eine archivierte Liga verschiebt niemanden um zwei Stufen |
| Map-Pool, Sperrliste | die geltende Version als Version 1 der neuen Season (`copy_version`, Notiz „Übernommen aus …“) |
| Regelwerk | eine eigene Fassung der Season wird Entwurf (`save_draft`) mit `carried_from: {season_id, season_name, version_id, label}`; die Verwaltung belegt beim Veröffentlichen „neu zustimmen“ vor |
| Teams | je Co-Team ein `league_applications`-Eintrag `status: "accepted"` ohne Zuteilung mit `carry_over: {from_season_id, from_season_name, from_level, from_label, from_staffel, rank, zone, movement, division_id, division_level, division_label}`, `applied_by: null`, `history[0].carry_over: true` |
| Nachricht | an Captain und Vertreter je Co-Team (`meta.reason` `league_successor`, `dedupe_key` `league-successor:<season>:<co-team>:<person>`, dazu Mail), Link `/teams`; solange die Season „Aus“ ist, nennt der Text nur „unter Teams“. Danach steht `carry_over.notified_at` am Antrag |
| Protokoll | `league.season.successor` (Season, Vorgänger, Nummer) und `league.season.successor.teams` (Zahlen) |

- **Platzprüfung bei mehreren Staffeln (#1627):** Auf- und Abstieg zählen je Staffel - zwei Staffeln unten mit je einem Aufsteiger
  schicken zwei Teams nach oben, aus einer Staffel oben kommt nur eines herunter. Die Vorschau rechnet darum je Liga N der neuen
  Season `capacity`: `{teams, staffeln_before, cap, cap_by, needed, sizes, fits, text}` (`league_successor.capacity`, Rechnung
  `league_staffel_plan.suggest`). `teams`: wie viele dort ankommen. `staffeln_before`: abgeschlossene Staffeln dieser Liga N im
  Vorgänger. `cap`: größte Staffel - das Kleinere aus „Teams je Staffel höchstens“ und dem, was `weeks_total` hergibt (`cap_by`
  `setting` bzw. `weeks`; Sperrzeiten setzt die neue Season neu, darum ohne sie). `needed` und `sizes`: Staffeln und ihre Größen.
  `fits: false`, wenn die bisherige Staffelzahl nicht reicht, mit dem Satz „5 Co-Teams, höchstens 4 je Staffel: 2 Staffeln mit 3 und
  2 Teams. Bisher gab es 1 Staffel – es fehlt 1.“; alle solchen Sätze stehen mit der Liga N davor unter `capacity_hints`. **Ein
  Hinweis, keine Sperre:** Anlegen geht, die Staffeln der neuen Season legt die Leitung an. Dort prüft `GET …/draws` (B.4 „Los auf
  mehrere Staffeln“) dieselbe Rechnung gegen die Staffeln, die es wirklich gibt, und das Zuteilen lehnt eine volle Staffel wie immer
  ab - still überfüllt wird nichts.
- **Zielregel je Zone über Staffeln hinweg (#1627, Entscheidung 23.11.):** Hat eine Liga N mehrere Staffeln, kann sie zusätzlich zu
  den festen Plätzen je Staffel Plätze über alle Staffeln vergeben - in denselben `zones`, zwei optionale Felder (0–10, fehlen sie
  oder stehen sie auf 0, gilt nichts davon und `zones` sieht aus wie vorher):

  | Feld | Bedeutung | Kandidat je Staffel |
  | --- | --- | --- |
  | `promote_best` | die N besten Nächstplatzierten aller Staffeln steigen zusätzlich auf („Platz 1 jeder Staffel und die zwei besten Zweiten“) | das Team auf dem ersten Platz nach den festen Aufsteigern **und** den Relegationsplätzen oben (Nr. 227) |
  | `relegate_worst` | spiegelbildlich: die N schlechtesten steigen zusätzlich ab | das Team auf dem letzten Platz vor den Relegationsplätzen unten und den festen Absteigern |

  Je Staffel gibt es also höchstens einen Kandidaten je Feld; mit N ≥ Staffeln gehen alle Kandidaten. **Kein Team steht je in zwei
  Zonen** (Nr. 227): Mit einem Aufsteiger und einem Relegationsplatz oben ist der Dritte der Kandidat, der Zweite spielt die
  Relegation. Kein Kandidat ist ein Ausgeschiedener (Nr. 43) und ein Platz, der schon in der anderen Hälfte liegt
  (`league_zones.cross_candidates`). Die oberste Liga N
  hat kein `promote_best`, die unterste kein `relegate_worst` (`effective`). Die Zonen-Prüfung zählt je gesetztem Feld einen Platz
  mit (422 „Die Zonen überschneiden sich“).
  - **Vergleich** (`services/league_cross_rank.py`, Blatt-Modul): **Punkte je Spiel**, dann **Map-Differenz je Spiel**
    (`score_diff`), gerechnet mit Brüchen - so zählen verschieden große Staffeln gleich, rohe Punkte nie. Danach stehen Teams
    gleich. `ranked(rows, lot=…)` nimmt als optionalen letzten Schritt eine Funktion, die Gleiche ordnet: für die Setzliste der
    Playoffs (#2404, Nr. 206). Beim Auf- und Abstieg gibt es diesen Schritt nicht (**kein Los**, Nr. 156).
  - **Erst wenn alle Staffeln der Liga N abgeschlossen sind**, steht die Zone fest (`services/league_cross_zones.py`). Vorher trägt
    keine Tabelle sie. Sie steht **nicht im Endstand**, sondern kommt beim Lesen aus den geltenden Endständen der Liga N dazu
    (`league_final_read.frozen_rows`, `league_cross_zones.overlay`): Website, TV, Ergebnis-PDF und App lesen sie an der Zeile
    (`zone` `promotion` bzw. `relegation`, dazu `zone_cross: true`), die Season-Historie ebenso (`overlay_finals`: eine Abfrage
    für alle Endstände, gerechnet wird nur für Liga N mit der Regel). Ein Wiederöffnen nimmt sie von
    selbst wieder weg. Ob es die Regel gibt, sagt der Endstand selbst (`zones`): Ohne sie kostet das keine Abfrage.
  - **Aus dem gespeicherten Stand, gesperrt ab dem ersten Abschluss (Nr. 228):** Die Regel und die Zonen je Staffel kommen aus
    `league_final_tables.zones` der abgeschlossenen Staffeln (`league_cross_zones.stored_rule`, `resolve`, `league_successor.plan`),
    nie aus der heutigen Einstellung der Liga N - eine spätere Änderung ändert keine abgeschlossene Season: Steht `promote_best`
    danach auf 0, bleibt die Zone; steht es höher, steigt niemand nachträglich auf. Die heutige Einstellung gilt nur für noch
    offene Staffeln (Vorschau im Cockpit, Sperrgrund beim letzten Abschluss). Damit beides dasselbe sagt, sind `promote_best` und
    `relegate_worst` ab dem ersten Abschluss einer Staffel der Liga N **gesperrt**: `PATCH …/divisions/{id}` mit einem anderen Wert
    antwortet 422 („Die Plätze über alle Staffeln lassen sich nicht mehr ändern: …“), ändern geht erst, wenn alle abgeschlossenen
    Staffeln der Liga N wieder geöffnet sind (wie Nr. 159). Geprüft wird unter der Season-Sperre (Nr. 232). Die Zonen je Staffel bleiben änderbar wie bisher. `GET …/seasons/{id}` meldet je Liga N `zones_cross_locked`, das
    Liga-Blatt zeigt die Felder dann ausgegraut mit Hinweis - und überhaupt nur, wo sie gelten (mehrere Staffeln; `promote_best`
    nicht in der obersten, `relegate_worst` nicht in der untersten Liga N).
  - **Staffeln stehen ab dem ersten Abschluss fest (#2567, wie Nr. 228/231; Liga-Entscheidung Nr. 313):** Eine weitere Staffel
    brächte weitere Kandidaten für die Plätze über Staffeln hinweg. Gilt in einer Liga N `promote_best` oder `relegate_worst` (wie
    `league_zones.effective` es sagt: nicht oben in der obersten, nicht unten in der untersten), antwortet
    `POST …/divisions/{id}/staffeln` ab dem ersten Abschluss einer ihrer Staffeln 422 mit Klartext
    (`league_postseason.CROSS_STAFFELN_LOCKED`), geprüft unter der Season-Sperre (Nr. 232). `GET …/seasons/{id}` meldet je Liga N
    `staffeln_locked: true` mit dem Grund in `staffeln_locked_reason`; das Web graut „Staffel anlegen“ aus und zeigt den Grund. Erst
    nach dem Wiederöffnen aller abgeschlossenen Staffeln der Liga N geht es wieder. Ohne die Einstellung bleibt alles wie vorher
    (`league_postseason.staffeln_lock_reason`, dieselbe Stelle wie die Sperre für Playoffs und Relegation aus #2404).
  - **Liga N stehen ab dem ersten Abschluss fest (Nr. 231):** Welche Liga N die oberste und die unterste ist und wohin ein Team
    geht, hängt an den aktiven Liga N der Season. Sobald in der Season eine Staffel abgeschlossen ist (`league_service.divisions_locked`),
    antworten `POST …/seasons/{id}/divisions`, `PATCH …/divisions/{id}` mit einem anderen `status` und `DELETE …/divisions/{id}` mit
    422 („In dieser Season ist schon eine Staffel abgeschlossen. Eine Liga anlegen, archivieren oder löschen geht dann nicht mehr …“).
    Erst wenn alle abgeschlossenen Staffeln wieder geöffnet sind, geht es wieder. Beiname, Abweichungen, Zonen je Staffel und Gewinne
    bleiben änderbar. `GET …/seasons/{id}` meldet `divisions_locked`; die Verwaltung graut Knopf, Papierkorb und „Stand“ aus.
  - **Season-Sperre beim Abschluss (Nr. 232):** `league_final.close` hält `league_season_resource` - dieselbe Sperre wie Anlegen,
    Ändern und Löschen einer Liga N (`league_service.create_division`, `update_division`, `delete_tree` für eine Liga N) und der
    Entscheid über Staffeln hinweg. Abschlüsse einer Season laufen damit nacheinander: Der zweite wartet kurz, sieht dann den ersten
    (Sperrgrund `zone_cross_tie`) oder bekommt 409 „… Bitte erneut versuchen.“ - und die Zonen, die der Endstand festhält, ändern sich
    nicht mitten im Abschluss. **Reihenfolge** überall: erst die Turnier-Sperre, dann die Season-Sperre (Zuteilen, Los, Nachmeldung,
    Löschen: „Turnier, Liga, Season“); kein Weg nimmt die Season-Sperre und danach eine Turnier-Sperre. Alle Sperren sind befristete
    Leases mit begrenzter Wartezeit - ein Warten ohne Ende gibt es nicht.
  - **Gleichstand an der Grenze:** Stehen an der Grenze Teams nach beiden Kriterien gleich und bekommt nur ein Teil den Platz,
    sperrt das den Abschluss der **letzten** offenen Staffel der Liga N (Sperrgrund `zone_cross_tie`, „Gleichstand zwischen den
    Staffeln“) wie `zone_tie`. Wer in den Vergleich geht, muss in seiner Staffel feststehen: Ein Gleichstand um den Kandidatenplatz
    zählt dort wie eine Zonengrenze (`zone_tie`). Als Sicherheitsnetz hält derselbe Gleichstand auch das Anlegen der neuen Season
    auf (`problems`, 409) - etwa wenn ein Entscheid nach dem letzten Abschluss zurückgenommen wurde.
  - **Entscheid der Leitung** (`services/league_cross_decisions.py`; das Lesen bleibt im Blatt-Modul `league_cross_zones`, damit
    Tabellen-Route und Abschluss es ohne Import-Kreis nutzen): `PUT /api/admin/leagues/divisions/{division_id}/zone-decision`
    `{kind, registration_ids, method, reason, conflict_reason?}` (Zuständigkeit `results`, unter der Season-Sperre). `kind`: `promote_best` oder `relegate_worst`;
    `registration_ids`: genau so viele aus dem Gleichstand, wie noch Plätze offen sind (sonst 422); `method`: `playoff`
    (Entscheidungsspiel) oder `lead` (Entscheid der Leitung) - `lot` wird abgelehnt (422 „… Ein Los gibt es beim Auf- und Abstieg
    nicht.“); `reason` mindestens fünf Zeichen. Befangenheit wie beim Gleichstand in der Tabelle: nie über das eigene Team (403),
    Superadmin als Notausnahme mit Grund (`league.conflict.override`, `action: "zone_decision"`). Gespeichert an
    `league_divisions.zone_decisions.<kind>`: `{id, registration_ids, tied, values, method, reason, by, at}`. Der Entscheid gilt
    genau für den Gleichstand, zu dem er getroffen wurde (Nr. 229): dieselbe Gruppe Gleicher (`tied`) **und** dieselben Punkte und
    dieselbe Map-Differenz je Spiel (`values`, als Brüche ohne Rundung, etwa `["2", "2/3"]`). Ändert sich eines davon - etwa nach
    Wiederöffnen und Korrektur -, ist er hinfällig und der Gleichstand wieder offen. Ein Entscheid vor dem letzten Abschluss ist
    erlaubt (mit der laufenden Tabelle der offenen Staffeln) und gilt unter derselben Bedingung weiter.
    `DELETE …/zone-decision/{kind}` `{reason, conflict_reason?}` nimmt ihn zurück - unter der Season-Sperre und mit derselben
    Befangenheit wie das Entscheiden: Wer zu einem Team des entschiedenen Gleichstands gehört, bekommt 403, der Superadmin geht als
    Notausnahme mit Grund durch (`action: "zone_decision_clear"`). Protokoll
    `league.zone.decision` und `league.zone.decision.clear`. `zone_decisions` geht nicht in die Folge-Season und steht nicht in
    `GET …/seasons/{id}`.
  - **Cockpit** (`GET …/seasons/{id}/closing`): `cross[]` je Liga N mit der Regel - `{division_id, label, final, sides[]}`, je Seite
    `{kind, label, count, zone, candidates[], tie, decision, own_team}`; Kandidaten in der Reihenfolge des Vergleichs mit `staffel`,
    `rank`, `points_per_game`, `map_diff_per_game`, `chosen`, `tied`, `passed` (im entschiedenen Gleichstand unterlegen: „bleibt“);
    `own_team` gilt für den offenen wie für den entschiedenen Gleichstand. `final: false` heißt Stand von jetzt (offene Staffeln mit
    ihrer laufenden Tabelle). Dazu `cross_methods`. Oberfläche: `SeasonCrossZones.jsx`, `lib/leagueCrossZones.js`.
  - **Neue Season:** Die Gewählten gehen eine Liga N weiter wie jeder Auf- bzw. Absteiger; in der Vorschau tragen sie
    `zone_cross: true` („Aufstieg als bester Nächstplatzierter“), `carry_over.zone` ist `promotion` bzw. `relegation`. Die
    Platzprüfung rechnet sie mit. `stamp` deckt auch die Entscheide - „Übernahme neu berechnen“ (Nr. 162) merkt einen neuen.
  - **Mit Playoffs (#2404):** Der Vergleich ist die gemeinsame Stelle - die Setzliste „unter gleich Platzierten“ nutzt
    `league_cross_rank.ranked` mit dem Los als letztem Schritt.
- **Einmalig:** Teilindex `league_season_predecessor` (eindeutig auf `predecessor_id`) und die Sperre der Vorgänger-Season. Ein
  zweites Anlegen - auch gleichzeitig - antwortet mit der vorhandenen Season (`replay: true`) bzw. 409, nie mit einer zweiten.
  Brach das erste Anlegen nach der Season ab, ergänzt der nächste Aufruf die fehlenden Schritte (jeder sieht nach, was schon da
  ist) und holt fehlende Nachrichten nach (Anträge ohne `notified_at`); erst dann steht `successor_ready` an der neuen Season. Ist
  der Vorgänger inzwischen wieder offen, antwortet das Wiederholen 409 und markiert nichts als fertig.
- **Umzug innerhalb der Season:** Ein Co-Team, das in Staffel A ausgetreten und in Staffel B aktiv ist, steht nur einmal da - bei den
  Übernommenen.
- **Der Vorgänger bleibt unverändert:** Hier wird nur gelesen - Season, Liga N, Endstände, Spiele, Anmeldungen, Pools und Regelwerk
  der alten Season. Ein Wiederöffnen nach dem Anlegen ändert die neue Season nicht.

**Abmelden** (Nr. 160): Ein übernommener Antrag lässt sich von Captain oder Vertreter bis zum `start_date` der neuen Season
zurückziehen - auf der Ligaseite (`…/applications/{id}/withdraw`) oder unter Teams (`POST /api/me/league-applications/{id}/withdraw`,
geht auch, solange die Season „Aus“ ist; nur für übernommene Anträge, sonst 404). Danach 409 „Abmelden ging bis zum Start der Season …“. Teilt die Leitung das Co-Team zu,
trägt die Zuteilung `carried: true` und verhält sich wie eine automatische (#2348): Abmelden nimmt sie mit heraus, solange kein
fester Spielplan steht und die Staffel vor Check-in und Start ist. Der Platz wird frei (`seat_stats`), nachrücken entscheidet die
Leitung (B.4). Antworten an das Team tragen `carry_over` mit `withdraw_until`; `GET /api/me/league-applications` zeigt übernommene
Anträge auch für eine noch nicht sichtbare Season (dann `url: null`). Der Eingang zeigt die Herkunft und bietet beim Zuteilen
zuerst die Staffeln der neuen Liga N an. **Zuteilen** (`…/assign`) in eine Staffel einer anderen Liga N antwortet 422 mit Klartext,
außer mit `deviation_reason` (mindestens fünf Zeichen; steht als `assignment.deviation_reason` und im Protokoll). Für neue Co-Teams
gilt dasselbe gegen die unterste Liga N, wenn die Season es so einstellt (`new_squads_lowest_division`, B.4). Seit #2539 prüft der
Sonderweg „Co-Team zuteilen“ der Staffel-Seite dasselbe (B.4 „Liga-Regeln im Sonderweg“). Hat die neue Liga N
mehrere Staffeln, verteilt das Los (B.4 „Los auf mehrere Staffeln“).

**Übernahme neu berechnen** (Entscheidung Nr. 162; `GET`/`POST /api/admin/leagues/seasons/{neue Season}/successor/recompute`,
Zuständigkeit `manage`): Wurde der Endstand des Vorgängers nach dem Anlegen wieder geöffnet, korrigiert und neu abgeschlossen, rechnet
die Leitung die Übernahme neu - nur solange die neue Season nicht begonnen hat (Entwurf oder vor `start_date`, sonst 409) und der
Vorgänger wieder abgeschlossen ist. Die Vorschau (`GET`) trägt seit #2539 dieselbe Platzprüfung wie das Anlegen (`capacity_hints`,
`league_successor.capacity_hints`, nach dem korrigierten Endstand) - ein Hinweis, keine Sperre; das Blatt zeigt sie über den Änderungen.

| Fall | Wirkung |
| --- | --- |
| übernommen, angenommen, ohne Staffel | folgt dem Endstand: `moved` (andere Liga N), `updated` (gleiche Liga, Platz oder Zone neu) |
| fehlt in der neuen Season | `added`: neuer übernommener Antrag |
| nicht mehr dabei (z. B. ausgeschieden) | `revoked`: Stand `rejected`, `carry_over.revoked_at`, Grund „Übernahme zurückgenommen“ - nichts wird gelöscht; kommt es später wieder dazu: `reactivated` |
| zugeteilt, abgemeldet oder selbst angemeldet | bleibt unverändert, steht unter `manual` („Bitte von Hand prüfen“), wenn der Endstand etwas anderes sagt. Ein zugeteilter Nachrücker (#1627, F.2a), dessen Platz nach dem korrigierten Endstand entfallen ist, steht dort mit `why: "zugeteilt, der Nachrückplatz ist entfallen"` - sonst nur „zugeteilt“ |
| aufgegeben und laut korrigiertem Endstand in einer anderen Liga N (#1627, F.2a - **nur mit der Einstellung `start_rights`**, ohne sie bleibt die Zeile unter `manual`) | `place`: abgemeldete, verfallene und von der Leitung abgelehnte Anträge (nicht zurückgenommen, kein Nachrücker) folgen ihrer neuen Platzierung - hoch, bleibt oder runter. Stand und Startrecht bleiben, wie sie sind; der Platz in der neuen Liga N ist frei (`released_places`), keine Nachricht, nicht unter `manual`. Stimmt die Liga schon, steht nichts da - auch wenn es das Co-Team nicht mehr gibt |

Vorschau zuerst (`changes`, `manual`, `stamp` = Fingerabdruck der Fassungen des Endstands); `POST {confirm, stamp}` mit veraltetem
`stamp` antwortet 409. Nachrichten an Captain und Vertreter bei `moved`, `added`, `reactivated`, `revoked`, `dedupe_key` mit `stamp`.
Wiederholt ändert es nichts mehr. Protokoll `league.season.successor.recompute`. Das Cockpit des Vorgängers trägt `successor`, das Blatt
„Wieder öffnen“ sagt dann: „Es gibt schon die neue Season X. Nach dem neuen Abschluss die Übernahme dort neu berechnen.“

**Zustimmung** (Nr. 160, 75): Übernommene Teams haben keine Zustimmung zur neuen Season - Zustimmungen gelten je Season. Wird die
Fassung mit `requires_consent` freigegeben, sperrt der Check-in (D.2, `league_rules.sides_consent`), bis Captain oder Vertreter
zugestimmt hat. Eigenes Regelwerk der Season: Der Entwurf belegt „neu zustimmen“ vor. Gilt das Liga-Regelwerk weiter, bleibt es, wie
es ist (fordert eine seiner Fassungen Zustimmung, stimmen die Teams der neuen Season ebenfalls zu); wird es geändert, belegt die
Verwaltung „neu zustimmen“ vor, solange eine übernommene Season es erbt (`successor_seasons` in der Verwaltung des Liga-Regelwerks). Die Kaderregeln (B.3) gelten wie für jede Anmeldung.

**Season-Historie** (`league_history`): `GET /api/teams/{id}` trägt `league_history`, das öffentliche Profil
(`/api/users/public/{name}`) ebenso - je geltender Fassung eines Endstands mit dem Team bzw. der Person (`team_ids`, `player_ids`,
Teilindizes nur auf `active`): Liga, Season, Liga N, Staffel, Platz von wie vielen (`of` ohne Ausgeschiedene), Punkte, `champion`, `zone`,
`exit`. Nur Seasons, die die betrachtende Person sehen darf, ohne archivierte, und nur Staffeln, die sie als Turnier sähe
(`tournament_hidden_reason`).

**Liga-Abzeichen und aktuelle Ligen (#1638, #1630, `services/league_current.py`):** Jeder Eintrag der Historie, der Abschnitt „Liga“
der Teamseite (`GET /api/teams/{id}/overview`, `league`) und das neue Feld `league_current` im öffentlichen Profil tragen
`badge: {level, nickname, champion}` (dazu `name`, wenn die Liga N einen freien Namen trägt, #2405) - Liga N aus der Liga N (`league_divisions.level`), Gold (`champion`) nur in der Historie für den
Meister. `league_current` und `league` nennen je Co-Team in laufender Staffel `rank`, `of`, `zone`, `zone_label` und `next_match`
(`{match_id, scheduled_at, matchday, opponent, link}`), beste Liga N zuerst. Platz und Zone kommen aus derselben Rechnung wie die
Tabelle (`_standing_rows` mit vorgeladenen Personen und Zonen), für alle Staffeln mit fester Zahl an Abfragen; einen Platz gibt es erst
mit dem ersten gewerteten Spiel. `league_current` folgt der Regel des Profils (`profile_visibility.scope_for`, `internal`). Die Web-Bausteine:
`LeagueBadge`, `LeagueCurrent`, `LeagueSeasonLine` (`frontend/src/components/tls/league/`), Rechnung in `lib/leagueBadge.js`.

**Relegation (Entscheidung im Paket):** nur vorbereitet - einstellbar und farbig, ohne Wirkung auf die neue Season. Ein
Entscheidungsspiel über zwei Liga N hinweg braucht eine eigene Staffel und kommt als eigenes Paket. Vertrag dafür: F.6 (#2404, Paket E).

**Nicht in F.2:** die App (`mobile/`, Folgepunkt für #2173: Zonen in der Tabelle, Abmelden, Season-Historie), Staffeln der neuen
Season automatisch anlegen und Teams zuteilen. Startrechte als eigener Zustand mit Zusage durch das Team (#1627 Abschnitt
„Saisonabschluss und Folge-Season“ Punkt 5) stehen in F.2a - je Season einstellbar; ohne die Einstellung bleibt es bei Nr. 160
(„automatisch dabei, wer nicht will, meldet sich ab“).

### F.2a Startrechte für die nächste Season (#1627)

Rest aus #1627 („Saisonabschluss und Folge-Season“ Punkt 5, „Sonderfälle“ letzter Punkt). Entscheidungen Nr. 159, 160, 162, 213, 224,
253/254/256. Regeln ohne Datenbank in `services/league_start_right_rules.py` (Blatt-Modul: Einstellung, Frist, Zustände,
Nachrückerregel - `league_applications`, `league_successor` und `league_draw` lesen dort), alles Schreibende in
`services/league_start_rights.py`, Routen in `routes/league_start_right_routes.py`. Das Abmelden bekommt `released` von der Route
mitgegeben (`on_released`), die Nachricht nach dem Abschluss stößt `routes/league_final_routes.py` an - so importiert nichts im Kreis.
Oberfläche: `SeasonStartRightsPanel.jsx` (Reiter „Anmeldung und Kader“, `#startrechte`), das Blatt „Neue Season aus …“
(`SeasonSuccessorSheet.jsx`), `StartRightBlock.jsx` (unter Teams in `SquadApplicationStatus.jsx` und auf der Ligaseite in
`LeagueApplicationPanel.jsx`), `lib/leagueStartRights.js`.

**Grundsatz: kein zweites System.** Ein Startrecht ist der übernommene Antrag der Folge-Season (`league_applications` mit `carry_over`,
F.2) - derselbe Eintrag, derselbe Eingang, dieselbe Abmeldung, dieselbe Sperre. Neu sind nur optionale Felder. **Ohne das Feld
`start_rights` an der Season verhält sich alles wie in F.2** (Nr. 160: automatisch dabei, wer nicht will, meldet sich ab; nachrücken
entscheidet die Leitung, keine zusätzliche Nachricht) - keine Migration, alte Seasons und ihre Antworten bleiben unverändert.

**Was ein Startrecht nicht ist** (#1627 Punkt 5): keine Anmeldung zu einer Staffel, keine Zustimmung zum Regelwerk (die holt B.2 vor dem
ersten Spiel nach, Nr. 160), keine Rechnung und keine Pflicht zur Teilnahme. Es hält dem Co-Team einen Startplatz in seiner Liga N frei,
bis es zusagt, absagt oder die Frist verfällt.

**Getrennte Zustände je Co-Team für die nächste Season:**

| Zustand (`state`) | Woraus | Wo sichtbar | Fest? |
| --- | --- | --- | --- |
| `forecast` Prognose | laufende Tabelle: die Zone der Zeile (`league_current.live_places`, dieselbe Rechnung wie die Tabelle) | wie bisher an jeder Tabelle; dazu für das eigene Team unter Teams mit dem Wort „Prognose“ | nein, nur Anzeige |
| `confirmed` bestätigt | gespeicherter Endstand der ganzen Season samt Playoffs und Relegation (`league_successor.plan` ohne `problems`) | Verwaltung, eigenes Team; als Nachricht (unten) | ja - ändert sich nur über Wiederöffnen (Nr. 159) |
| `offered` Zusage offen | Folge-Season angelegt, `carry_over.start_right.status: "offered"`, Frist läuft | Verwaltung, eigenes Team | – |
| `accepted` zugesagt | Zusage des Teams (oder von der Leitung eingetragen) | Verwaltung, eigenes Team | – |
| `declined` abgemeldet, `expired` verfallen, `revoked` zurückgenommen (Nr. 162) | Abmelden, Frist ohne Zusage, „Übernahme neu berechnen“ | Verwaltung, eigenes Team | – |
| `rejected` abgelehnt, `waitlist` Warteliste | die Leitung hat den übernommenen Antrag im Eingang abgelehnt bzw. zurückgestuft (B.4) | Verwaltung, eigenes Team | – |
| `participating` Teilnahme | einer Staffel zugeteilt (`assignment`, die Anmeldung der Staffel) | wie jede Teilnahme (Teilnehmerliste) | – |

Im Modus `auto` gibt es `offered` und `accepted` nicht: Der übernommene Antrag steht ohne `start_right` da und liest sich als
`confirmed` („automatisch dabei“), bis er zugeteilt ist. **Öffentlich** kommt nichts dazu: Auf- und Abstieg stehen wie bisher im
Endstand (Zonen, TV, Discord-Saisonende); wer zugesagt hat, sehen nur die Leitung und das eigene Team.

**Einstellung `league_seasons.start_rights`** (optional, je Season; `GET|PUT …/seasons/{id}/start-rights`):

| Feld | Werte | Vorgabe | Bedeutung |
| --- | --- | --- | --- |
| `mode` | `auto` \| `accept` | `accept` | Wie Teams aus dem Vorgänger ihren Platz in **dieser** Season bekommen. `auto`: wie F.2 automatisch dabei. `accept`: Das Co-Team sagt innerhalb der Frist zu |
| `accept_days` | 1–60 | 14 | Frist je Startrecht ab seiner Vergabe (`offered_at`) - auch für Nachrücker ab dem Nachrücken. Sie endet spätestens mit dem Startdatum der Season (`league_calendar.start_moment`, Nr. 253 - auch im Entwurf). In einer Pause (unten) steht sie still und ist danach um die Dauer der Pause länger. Gerechnet beim Lesen: Eine geänderte Zahl gilt sofort für alle offenen Startrechte |
| `successor` | `next` \| `lead` | `next` | Nachrückerregel. `next`: Wird ein Platz frei, rückt automatisch nach, wen die Regel unten nennt. `lead`: Die Verwaltung zeigt den Vorschlag, die Leitung löst aus |
| `remind_hours` | 0–336 | 48 | Erinnerung so viele Stunden vor Fristende, einmal je Startrecht. 0: keine. Auf die Frist gekappt: nie in ihrer ersten Hälfte (`remind_at`) - bei einem Tag Frist und 48 Stunden also zwölf Stunden vor Fristende statt sofort nach der Vergabe. Nach einem verstrichenen Nachrück-Angebot zählt die Hälfte ab dem Rückfall, und nie im selben Lauf wie „Nachrücken abgelaufen“ - diese Nachricht nennt die Frist schon |
| `announce` | bool | `true` | Nachricht „Aufstieg/Abstieg bestätigt“, sobald der Endstand **dieser** Season die Startrechte für die nächste bestätigt |
| `rest_days` | 0–30 | 3 | Restfrist (Entscheidung 26.11.): Wer ein Nachrück-Angebot verstreichen lässt, hat danach in der eigenen Liga mindestens so viele Tage für die Zusage - nie über das Startdatum hinaus |

Das Feld steht nicht in `NOT_COPIED`: Die neue Season übernimmt es vom Vorgänger (Nr. 161), `POST …/successor` nimmt es optional als
`start_rights` entgegen (das Blatt „Neue Season aus …“ fragt es ab). `PUT` mit `{"active": false}` nimmt das Feld weg. Wechselt `mode`
nach der Vergabe von `accept` auf `auto` oder wird ausgeschaltet, gelten offene Startrechte als zugesagt (`accepted_via: "mode"`) -
**nur nach Rückfrage** (Entscheidung 26.11.): Gibt es offene Startrechte, antwortet `PUT` ohne `confirm_open: true` mit 409 („7 offene
Startrechte gelten dann als zugesagt …“) und ändert nichts; die Verwaltung fragt im Panel nach (`open_rights` in der Übersicht). Ein
Nachrücker darf danach wie im Modus `auto` bis zum Start ablehnen; fällt er zurück, gilt auch sein früheres Startrecht als zugesagt.
Von `auto` auf `accept` verlangt nachträglich niemandem eine Zusage ab. Protokoll `league.season.start_rights`.

**Felder am Antrag** (`league_applications.carry_over`, alle optional):

| Feld | Inhalt |
| --- | --- |
| `start_right` | nur im Modus `accept`: `{status: offered \| accepted \| declined \| expired, offered_at, accepted_at?, accepted_by?, accepted_via? (team \| lead \| mode \| assignment), accept_reason?, closed_at?, reminded_at?, rests?, min_until?}` - `rests` (`[{from, to}]`): wann die Frist ruhte, weil ein Nachrück-Angebot offen war; `min_until`: vor diesem Zeitpunkt endet die Frist nicht (Restfrist) |
| `fills` | am Nachrücker: `{for_application_id, for_name, why (declined \| expired \| rejected), by (null = Regel), reason?, at, group (non_promoted \| relegated), back: {division_id, division_level, division_label, movement, start_right?}}` - `back` ist das Startrecht, auf das er zurückfällt |
| `filled_by` | am frei gewordenen Antrag: `{application_id, display_name, at}` - ein Platz wird nie zweimal vergeben. Es zählt nur, solange der genannte Antrag angenommen ist und als Nachrücker auf genau diesem Platz steht (`_holds`); sonst ist der Platz wieder frei, und die veraltete Vergabe wird beim nächsten Vergeben weggeräumt |
| `passed` | Kennungen frei gewordener Anträge, deren Platz das Co-Team abgelehnt hat oder verfallen ließ - es wird dafür nicht noch einmal gefragt |

Die Frist steht nicht am Antrag: `accept_until = min(max(offered_at + accept_days + Ruhezeiten, min_until + Pausen seit dem Rückfall), Startdatum der Season)` -
Ruhezeiten sind die Pausen der Season und die `rests` des Startrechts, überlappende Zeiten zählen einmal. Auch die Restfrist ruht in
jeder Pause, die nach dem Rückfall (Ende des letzten `rests`-Eintrags) in sie fällt: Eine offene Pause lässt sie ruhen, eine beendete
verlängert sie um ihre Dauer - Regel A gilt für jedes Fristende, egal woher es kommt. Dazu an der Season
`start_right_notices` (`{<squad_id>: {fact, seq, at, sent_at}}`, der letzte gemeldete Stand je Co-Team), `start_right_notices_open`
und `start_right_pauses` (`[{from, to}]`, höchstens 50: wann die Fristen ruhten; `to: null` = die Pause läuft). Nichts davon geht in
die Folge-Season (`NOT_COPIED`). Keine neue Sammlung, kein neuer Index.

**Abläufe**

| Schritt | Verhalten |
| --- | --- |
| Vergabe | Beim Anlegen der Folge-Season (F.2, `_carry_teams`) und bei „Übernahme neu berechnen“ (`added`, `reactivated`, `moved`): im Modus `accept` trägt der Antrag `start_right: {status: "offered", offered_at}`. Er belegt wie bisher einen Startplatz (`seat_stats`). Die Nachricht an Captain und Vertreter (derselbe `dedupe_key` wie F.2) sagt dann „Startrecht … bitte bis … zusagen“ statt „automatisch dabei“ |
| Zusage | `POST /api/me/league-applications/{id}/start-right` `{action: "accept"}` - Captain oder Vertreter (`may_apply`, wie Anmelden und Abmelden), unter der Season-Sperre, nur solange `offered` und vor Fristende (sonst 409 mit Klartext). Ein zweiter Aufruf - auch gleichzeitig von Captain und Vertreter - antwortet mit demselben Stand (`replay: true`) und schreibt nichts doppelt. Die Zusage ist der bestehende Anmeldeweg (B.4): derselbe Antrag, dieselben Seiten (unter Teams, Ligaseite) |
| Zusage durch die Leitung | `POST …/seasons/{id}/start-rights/{application_id}/accept` `{reason (≥ 5 Zeichen), conflict_reason?}` - etwa nach einer Zusage per Nachricht. Nie für das eigene Team (403, Superadmin als Notausnahme mit Grund). Vor dem Startdatum gilt die Frist auch hier (409); danach bleiben der Sonderweg „Co-Team zuteilen“ oder eine neue Anmeldung. Ab dem Startdatum entscheidet die Leitung (unten): Dann trägt sie die Zusage auch nach Fristende ein |
| Absage | Abmelden wie in F.2 (`…/withdraw`, bis zum Start der Season): `start_right.status: "declined"`, der Platz ist frei |
| Verfall | Der Job `league_start_rights.sweep` (alle 15 Minuten, einmal je Lauf und Replik): Frist vorbei ohne Zusage → Antrag `rejected` ohne `active_key`, `start_right.status: "expired"`, Grund „Startrecht verfallen: bis … keine Zusage.“, Nachricht an Captain und Vertreter. Schon vor dem Job gilt die Frist: Zusagen danach antworten 409. **Reihenfolge je Lauf** (Entscheidung 26.11.): erst alle Verfälle (schweigende Nachrücker fallen zurück, überfällige Startrechte verfallen), dann das Nachrücken auf die frei gewordenen Plätze in fester Reihenfolge (Liga N, Herkunft, Platz), zuletzt die Erinnerungen - das Ergebnis hängt nicht davon ab, welchen Antrag der Lauf zuerst anfasst. Schweigen alle, verfallen alle, und niemand rückt nach |
| Startdatum erreicht | Ab dem Startdatum der Folge-Season - **auch wenn sie noch Entwurf ist** (`start_reached`, Entscheidung 26.11.) - verfällt nichts mehr automatisch, rückt niemand mehr automatisch nach und wird nicht erinnert: Die Leitung entscheidet. Ein offenes Startrecht mit abgelaufener Frist bleibt `offered` (`waits_for_lead: true`), das Team kann nicht mehr selbst zusagen (409), die Leitung trägt die Zusage ein oder lehnt im Eingang ab. `…/fill` antwortet 409 („Die Season hat schon begonnen …“). Steht dann noch eine Pause offen, obwohl der Vorgänger abgeschlossen ist (der Schritt in der Route fehlte), schließt der Job sie vor dem frühen Ausstieg - sonst stünde dort für immer „Frist ruht“ statt „die Leitung entscheidet“ |
| Warteliste | Stuft die Leitung ein übernommenes Co-Team auf die Warteliste zurück (B.4), verfällt dort nichts (der Job fasst nur `accepted` an). Annehmen von der Warteliste **mit** Staffel antwortet bei offener Zusage 422 („… Bitte erst ohne Staffel annehmen …“) - kein Weg an der Zusage vorbei. Annehmen **ohne** Staffel vergibt das Startrecht neu: Die Frist beginnt neu (`reoffer_fields`). Braucht die Season keine Zusage (mehr) - Modus `auto` oder ausgeschaltet -, entsteht dabei kein neues `offered`: Das Startrecht gilt als zugesagt (`accepted_via: "mode"`), auch gleich mit Staffel |
| Erneut anmelden | Nach Verfall oder Absage geht nur der normale Weg: neue Anmeldung im Anmeldefenster (B.4) - als neue Anmeldung, über die die Leitung entscheidet (neue Co-Teams in der untersten Liga N, höher nur mit Grund, Nr. 226) |
| Zuteilen | `…/assign` und das Los (`league_draw`) nehmen nur zugesagte Startrechte: bei `offered` 422 „… hat das Startrecht noch nicht angenommen …“ bzw. das Co-Team steht im Los unter `waiting_start_right`. Der Sonderweg „Co-Team zuteilen“ gilt als Zusage durch die Leitung (`accepted_via: "assignment"`) |
| Pause | Solange der Vorgänger wieder geöffnet ist (`plan` hat `problems` - auch nach einem zurückgenommenen Entscheid über Staffeln hinweg), **steht die Frist still** und ist danach **um die Dauer der Pause länger** (Entscheidung 26.11.): `start_right_pauses` an der Folge-Season hält Beginn und Ende fest (`after_final_change` nach Wiederöffnen, Abschluss und Entscheid - erst der Pausenabgleich, dann die Nachricht; der Job gleicht bei jedem Lauf vor dem Startdatum ab, falls ein Schritt fehlte, und setzt den Beginn dann auf das jüngste Wiederöffnen einer noch offenen Staffel des Vorgängers, `reopened_at`, statt auf die Zeit des Laufs). Während der Pause verfällt nichts, rückt niemand nach und wird nicht erinnert; `accept_until` ist `null`, `paused: true`. **Zusagen bleibt möglich.** Eine Pause zählt nur, soweit sie in die laufende Frist fällt: War die Frist schon vor der Pause vorbei, bleibt sie vorbei. Nach dem neuen Abschluss rechnet „Übernahme neu berechnen“ (Nr. 162): `moved` setzt das Startrecht zurück auf `offered` mit neuer Frist (andere Liga N, neue Zusage), `updated` lässt die Zusage stehen, `revoked` nimmt es zurück. Ein Nachrücker, dessen Endstand sich nicht geändert hat, bleibt, wo er ist; sagt der Endstand für ihn jetzt etwas anderes als vor dem Nachrücken - etwa selbst den Aufstieg -, steht er ab da aus eigenem Recht dort (`fills` fällt weg, „Ablehnen“ gibt es nicht mehr). **Nimmt das Neuberechnen einen Nachrücker zurück** (`revoked`) **oder schickt es ihn in eine andere Liga N** (`moved`; ebenso, wenn er jetzt aus eigenem Recht dort steht, `updated`), hält er den Platz nicht mehr, auf den er nachgerückt war: `filled_by` fällt weg, die Antwort nennt ihn unter `released_places`, und es gilt die Nachrückerregel der Season - mit `next` rückt sofort der Nächste nach (`fill_places`), mit `lead` steht der Platz wieder unter `open_places`. **Aber nur, wenn es den Platz nach dem korrigierten Endstand noch gibt** (`_still_exists`): Sieht der Endstand das abgemeldete Co-Team nicht mehr in dieser Liga N - es steigt doch nicht auf, ist ausgeschieden -, **entfällt dieser Platz ganz**. Niemand rückt dafür nach, auch nicht von Hand (`…/fill` → 409 „Nach dem korrigierten Endstand gibt es diesen Platz nicht mehr …“); der aufgegebene Antrag selbst folgt seiner neuen Platzierung (`place`, siehe „Nachrücken“), und ein Nachrücker, der noch darauf steht, geht zurück in die Liga N, in der der Endstand ihn sieht (`moved`). Das ist ein Rückfall wie jeder andere (Nr. 260, Nr. 265, `restored_right`): Seine frühere Zusage gilt wieder; war sie noch offen, hat er die restliche Frist, mindestens `rest_days` - **keine neue volle Frist**. Er bekommt dazu eine eigene Nachricht „Neue Season: Nachrücken entfällt“ mit dem Grund („Der Platz in Liga N entfällt nach dem korrigierten Endstand“) und dem, was jetzt gilt. Sonst stiege für denselben Platz einer zu viel auf |

**Nachrücken.** Frei wird ein Platz durch Absage, Verfall oder Ablehnung durch die Leitung - und nur ein Platz, den der bestätigte
Endstand des Vorgängers noch kennt (das Co-Team steht dort in genau dieser Liga N, `_still_exists`). **Es zählt die Platzierung im
Endstand, nicht ob es das Co-Team noch gibt** (`league_successor.placed_levels`): Löscht ein Abgemeldeter sein Co-Team, bleibt sein
Platz frei für den Nachrücker - `plan` führt das Co-Team dann unter `dropped` („Das Co-Team gibt es nicht mehr“) mit `target_level`.
Ausgeschiedene und Disqualifizierte haben keinen Platz. **Jeder aufgegebene Antrag folgt seiner neuen Platzierung** (Entscheidung
26.11.): Sieht der korrigierte Endstand ein abgemeldetes, verfallenes oder von der Leitung abgelehntes Co-Team (nicht
zurückgenommen) in einer anderen Liga N - hoch, bleibt oder runter -, führt „Übernahme neu berechnen“ es als `place` (nicht unter
`manual`): Der Antrag behält Stand und Startrecht (kein neues Angebot, keine Nachricht) und zeigt in die neue Liga N; sein Platz
dort ist frei (`released_places`), und es gilt die Nachrückerregel der Season. Ein Aufstiegsplatz, den der Endstand nicht mehr
kennt, entfällt damit; dafür ist der Platz frei, den das Co-Team jetzt hätte - bleibt es in seiner Liga, bleibt dort etwa der beste
Absteiger. Ausgenommen ist der Antrag eines Nachrückers (`fills`): Er steht in der Liga des Platzes, auf den er nachgerückt war,
und bleibt unter `manual`. Zwischen Korrektur und Neuberechnen antwortet `…/fill` am alten Platz mit 409 („Nach dem korrigierten
Endstand gibt es diesen Platz nicht mehr. Bitte zuerst ‚Übernahme neu berechnen‘.“) - genau dann, wenn der Endstand das Co-Team
wirklich in einer anderen Liga N sieht als der Antrag (sonst „Für diesen Antrag ist kein Platz frei geworden.“); nach dem
Neuberechnen steht der Platz in der neuen Liga N unter `open_places`. Nachgerückt wird nur, solange das
Startdatum der Season nicht erreicht ist - auch im Entwurf (danach von Hand im Eingang, wie Nr. 162; sonst bekäme der Nachrücker
eine Frist, die schon vorbei ist) - und nur bei abgeschlossenem Vorgänger. Wer nachrückt (`league_start_right_rules.candidates`, ohne
Datenbank), für einen freien Platz in Liga N mit Stufe L:

1. War das frei gewordene Startrecht ein **Aufstieg**: zuerst **der beste Nicht-Aufsteiger** der Liga N darunter - Co-Teams, die von dort
   kommen und dort bleiben. Danach, wenn es keinen gibt, der beste Absteiger aus L (er bleibt).
2. Sonst (das Team blieb in L oder kam von oben): zuerst **der Nächste der Tabelle** - der beste Absteiger aus L bleibt in L. Danach der
   beste Nicht-Aufsteiger der Liga N darunter.
3. „Der beste“: je Staffel das bestplatzierte Co-Team der Gruppe, zwischen Staffeln der Vergleich aus F.2 (`league_cross_rank`: Punkte
   je Spiel, Map-Differenz je Spiel, aus dem gespeicherten Endstand). **Kein Los** (Nr. 156): Stehen die Besten gleich, rückt niemand
   automatisch nach - die Leitung wählt mit Grund. Das gilt auch **innerhalb einer Staffel**: Teilen sich dort mehrere den besten
   Platz der Gruppe (im Endstand derselbe `rank`), ist das ein Gleichstand (`tied`), nie „der Erste in der Liste“.
4. Nicht in Frage kommt, wer schon zugeteilt ist, selbst gerade nachrückt, abgemeldet ist oder diesen Platz schon abgelehnt hat (`passed`) -
   und **wer überfällig ist** (Entscheidung 26.11.): Nachrücken kann nur, wer zugesagt hat oder dessen eigene Frist noch läuft. Nimmt
   ein Team den Nachrückplatz an, gilt das zugleich als Zusage.
5. **Keine Kette:** Der Platz, den der Nachrücker verlässt, wird nicht automatisch weitergegeben - er ist frei für Warteliste und
   Anmeldungen (B.4). Gibt es keinen Kandidaten, bleibt auch der freie Platz so.

Der Nachrücker behält seinen Antrag; `carry_over` zeigt in die neue Liga N (`division_*`, `movement` neu gerechnet), `fills` hält fest,
für wen und warum, und `back`, worauf er zurückfällt. Im Modus `accept` beginnt für ihn eine neue Frist (`offered`). **Solange dieses
Angebot offen ist, ruht seine eigene Frist** - genau wie in der Pause (Entscheidung 26.11., `restored_right`):

| Der Nachrücker … | Dann |
| --- | --- |
| sagt zu | Er steht in der höheren Liga N - das ist zugleich seine Zusage |
| lehnt ausdrücklich ab (`{action: "decline"}`) | zurück in die eigene Liga N; das **gilt als Zusage** für sie (`accepted_via: "team"`), der Platz geht an den nächsten Kandidaten |
| schweigt, bis das Angebot verfällt | zurück in die eigene Liga N. Hatte er dort schon zugesagt, gilt die Zusage weiter. War sie noch offen, läuft ihre Frist mit dem Rest weiter, der beim Nachrücken übrig war (`rests`) - **mindestens `rest_days`** (`min_until`), nie über das Startdatum hinaus; die Erinnerung beginnt neu, die Nachricht nennt das neue Fristende |
| meldet sich ab oder wird von der Leitung abgelehnt | nicht mehr dabei. Der Platz, auf den er nachgerückt war, ist wieder frei - für ihn gilt die Nachrückerregel (`next`: sofort der Nächste, `lead`: unter `open_places`). Sein eigener Platz ist frei für Warteliste und Anmeldungen (keine Kette, Punkt 5) - ein zweiter Nachrückplatz entsteht nicht |

Fällt das Startdatum in diese Zeit, gilt „Startdatum erreicht“ oben: Nichts fällt mehr von selbst zurück oder verfällt, die Leitung
entscheidet. Im Modus `auto` rückt er sofort nach und kann bis zum Start ablehnen. Die Nachricht beim Nachrücken und die Zeile unter
Teams sagen genau das (`fills.own_open`, `fills.rest_days` in der Antwort an das eigene Team). Von Hand: `POST …/start-rights/{application_id}/fill` `{candidate_id, reason (≥ 5 Zeichen),
conflict_reason?}` am frei gewordenen Antrag - bei `successor: "lead"`, bei Gleichstand oder nach einer Ablehnung durch die Leitung;
`candidate_id` muss einer der vorgeschlagenen Kandidaten sein. Befangenheit: nie für das eigene Team.

**Nachricht „Aufstieg bestätigt“** (`announce`, #1627 „nur bestätigte Fakten, dedupliziert“): Sobald der Endstand der Season die
Startrechte bestätigt (letzter Abschluss samt Playoffs und Relegation, `plan` ohne `problems`), bekommen Captain und Vertreter jedes
auf- oder absteigenden Co-Teams genau eine Nachricht (Glocke, App-Postfach und Push, Mail; Discord-Direktnachricht nach den eigenen
Einstellungen). Co-Teams, die bleiben, bekommen keine. Vorher - aus einer laufenden Tabelle oder einer einzelnen abgeschlossenen
Staffel - wird nie gemeldet. Je Co-Team merkt sich die Season den zuletzt gemeldeten Stand (`fact`, etwa `up:1`): Ein Wiederöffnen mit
gleichem Ergebnis meldet nichts noch einmal, ein geändertes Ergebnis meldet einmal „Endstand korrigiert“. Gemeldet wird nach jedem
Schritt, der den Endstand ändert (`after_final_change` aus `routes/league_final_routes.py`): Abschluss, Wiederöffnen und der Entscheid
über Staffeln hinweg (`PUT`/`DELETE …/zone-decision`) - wird ein Entscheid nach dem letzten Abschluss umgesetzt, bekommt das bisher
gewählte Co-Team „Endstand korrigiert“ und das neue die Bestätigung. **Kein Angebot an ein aufgegebenes Team** (Nr. 271): Gibt es
die Folge-Season schon und hat das Co-Team seinen Platz dort aufgegeben (abgemeldet, verfallen, von der Leitung abgelehnt - nicht
zurückgenommen), nennt die Nachricht nur den Endstand („… steigt auf.“) - ohne „Startrecht für …“ und ohne den Satz zur Zusage. `dedupe_key`
`league-start-right:<season>:<co-team>:<seq>:<person>` mit `unique_dedupe`. Die Nachricht ersetzt keine bestehende: „Staffel
abgeschlossen“ (F.1) und die Discord-Saisonende-Meldung (F.7) bleiben, wie sie sind, und nennen den Auf- und Abstieg nicht je Person.

**Lesen**

- `GET /api/admin/leagues/seasons/{id}/start-rights` (jede Zuständigkeit): `{active, settings, defaults, predecessor, paused, started,
  open_rights, counts, rows[], open_places[]}`. `started`: Das Startdatum ist erreicht (auch im Entwurf). `open_rights`: wie viele
  Startrechte noch `offered` sind (für die Rückfrage beim Umschalten). `rows`: je übernommenem Antrag `{application_id, squad_id,
  display_name, division_label, movement, from_label, rank, state, accept_until, paused, waits_for_lead, accepted_at, accepted_via,
  fills, filled_by, own_team}`. `open_places`: frei gewordene Plätze ohne Nachrücker mit `{application_id, display_name,
  division_label, why, candidates[], pick, tied, group}`.
- Eigenes Team: `carry_over.start_right` in `GET /api/me/league-applications` und der Ligaseite (`…/application`): `{state,
  accept_until, paused, waits_for_lead, accepted_at, fills: {from_label}?, can_accept, can_decline}` - nur, wenn die Season Startrechte führt oder der Antrag
  eines trägt. Wessen Platz frei wurde, erfährt das nachrückende Team nicht (kein Antrag eines anderen Teams ist sichtbar, B.4).
  `GET /api/me/league-applications` trägt zusätzlich `start_rights[]` (leer ohne die Einstellung) für Seasons mit `start_rights`,
  die die Person sehen darf (`can_see_season`) und aus denen es noch keine Folge-Season gibt: `{squad_id, season_id, title, url,
  state: forecast | confirmed, movement, division_label, zone_label, rank}`; eine Prognose nennt keine Liga N (`division_label: null`).
- Der Eingang (`…/applications`) trägt an übernommenen Zeilen dasselbe `carry_over.start_right`; `GET …/draws` nennt je Liga N unter
  `waiting_start_right`, wer noch nicht zugesagt hat. Die Vorschau `GET …/successor` trägt `start_rights: {settings, defaults}`.
- Der Leitstand (E.4, `league_desk._applications`) fragt bei offener Zusage nicht nach „Zuteilen“: Die Aufgabe heißt „Startrechte
  ansehen“, führt zu `#startrechte` und ist zur Frist der Zusage fällig.
- Konto löschen (`league_applications.scrub_person`): `start_right.accepted_by`, `fills.by` und `revoked_by` (F.2, „Übernahme neu
  berechnen“) fallen wie die übrigen Kennungen heraus.
- Die Nachricht an die Leitung („Startrecht verfallen“) führt zu `#startrechte`.

**Rechte**

| Aktion | Wer |
| --- | --- |
| Einstellung lesen, Übersicht | jede Zuständigkeit der Liga |
| Einstellung ändern | `season` |
| Zusage eintragen, Nachrücken auslösen | `applications`, nie für das eigene Team (Superadmin als Notausnahme mit Grund, `league.conflict.override`) |
| Zusagen, Nachrücken ablehnen, abmelden | Captain und Vertreter des Co-Teams |

**Protokoll:** `league.season.start_rights` (Einstellung alt/neu), `league.start_right.accept` (`via`), `league.start_right.expire`,
`league.start_right.fill` (für wen, wer, Regel oder Leitung, Grund), `league.start_right.pass` (Nachrücken abgelehnt oder verfallen),
`league.start_right.announce` (Zahl der Nachrichten). Jeder Schritt steht zusätzlich in `history` des Antrags (`start_right`).

**Nicht in diesem Paket** (Folgepunkte): die App (`mobile/`: Zusage unter Teams, Zustände), TV (kein Bedarf: zeigt nur den Endstand),
eine eigene Discord-Meldung (das Saisonende meldet F.7), Ketten beim Nachrücken, „Aufstieg ablehnen, aber in der alten Liga bleiben“
als eigene Wahl des Teams (heute: abmelden und über die Leitung mit Grund zuteilen), Solo-Ligen (#1629).

### F.4 Belohnungen (#2214)

Entscheidungen Nr. 163 bis 166. Kein zweites System: Die Belohnungen sind Einträge in `tournament_awards` neben dem Meister-Eintrag
aus F.1, die Grafik ist eine Vorlage im Stil von `TrophyCup`/`AwardBanner`, ein echter Gewinn läuft über `prize_pickups`
(`prize_service`). Logik in `services/league_rewards.py`, Routen in `routes/league_reward_routes.py`, Teilen-Bild in
`services/reward_share.py`. Oberfläche: Reiter **Belohnungen** der Season-Seite (`SeasonRewardsTab.jsx`, `lib/leagueRewards.js`),
Grafik `components/tls/rewards/RewardArt.jsx`, Titel neben dem Namen `RewardChip.jsx` (die Sammlung je Season ist seit #2425 die Vitrine
`TrophyCabinet.jsx`), Zeremonie `RewardMoment.jsx`.

**Zusammenstellung** (Zuständigkeit `season`, ohne Migration - fehlt das Feld, gibt es keine Belohnungen und alles bleibt wie bisher):

| Feld | Inhalt |
| --- | --- |
| `league_seasons.rewards` | Liste der Belohnungen der Season (höchstens 20); fehlt oder leer: keine |
| `league_seasons.reward_players` | `fielded` (Vorgabe, Nr. 163: Spieler mit Einsatz) oder `roster` (ganzer Kader des Co-Teams zum Abschluss) |
| `league_divisions.rewards` | `null`/fehlt: die der Season; Liste: eigene Zusammenstellung dieser Liga N (leere Liste: keine) |

Eine Belohnung:

| Feld | Werte |
| --- | --- |
| `id` | fest, vom Server vergeben (bleibt beim Bearbeiten - daran hängen Vergabe und Nachricht) |
| `kind` | `banner`, `emblem`, `medal`, `title` (Banner, Emblem, Medaille, Titel) |
| `name`, `description` | Name (1–60 Zeichen), Beschreibung (bis 200) |
| `places` | `{mode: "rank", rank: n}` (Platz n), `{mode: "range", from: a, to: b}` (Platz a bis b), `{mode: "all"}` (alle Teilnehmer) |
| `recipients` | `["team"]`, `["players"]` oder beides: das Team und/oder seine Spieler nach `reward_players` |
| `image_url` | eigenes Bild über den Bild-Upload (Mediathek, kein SVG); leer heißt Lionsquad-Vorlage |
| `prize` | optional ein echter Gewinn als Text (bis 160) - wird beim Abschluss ein Eintrag in `prize_pickups` |

**Vergabe** (Nr. 165): sofort mit dem Abschluss der Staffel (F.1, `league_final.close` → `league_rewards.grant`, als Folge-Schritt:
ein Fehler kippt den Abschluss nicht). Quelle ist allein der Endstand (`league_final_tables.rows`): Platz aus `rank`, „alle Teilnehmer“
sind alle Zeilen ohne `exit` - Ausgeschiedene und Disqualifizierte bekommen nichts. Ein geteilter Platz zählt für jeden, der ihn hält.
Spieler mit Einsatz: wer in einem gespielten Spiel der Staffel (`completed`) in der Aufstellung stand (`games[].lineups`, `lineups`, wie
`league_games.participants`) - **kampflose Spiele zählen nicht** (Nr. 168). Fehlen für ein Team alle Aufstellungen in gespielten Spielen
(oder hatte es nur kampflose), bekommt sein **Kader zum Abschluss** die Spieler-Belohnung wie beim Meister-Eintrag (Nr. 167); der
Eintrag trägt dann `roster_fallback: true`, und die Reiter „Belohnungen“ und „Abschluss“ nennen das Team („Kader statt Einsatz, weil
keine Aufstellungen gemeldet“). Ganzer Kader (`roster`): die Mitglieder des Co-Teams zum Abschluss. **Einzel-Liga:** Die Person ist
zugleich Teilnehmer - eine Team-Belohnung bekommt sie immer, eine Spieler-Belohnung nur, wenn sie ein Spiel gespielt hat (mit `roster`
immer). Bekommt niemand etwas, entsteht kein Eintrag.

Je Belohnung und Anmeldung ein Eintrag in `tournament_awards`:

| Feld | Inhalt |
| --- | --- |
| `reward_key` | `<belohnung>:<anmeldung>` - eindeutig je Staffel (Teilindex `tournament_award_reward`); der Meister-Eintrag hat keinen |
| `kind` | `reward` (zählt nirgends als Turnier-Pokal; Erfolge, XP und Jahreswertung bleiben unberührt) |
| `team_id` | das Hauptteam, nur wenn `team` unter den Empfängern ist |
| `user_id` | nur in einer Einzel-Liga die Person - und nur, wenn sie die Belohnung bekommt |
| `player_ids` | die Spieler, nur wenn `players` unter den Empfängern ist |
| `roster_fallback` | `true`, wenn die Spieler-Belohnung mangels Aufstellung an den Kader ging (Nr. 167) |
| `audience_ids` | wer die Zeremonie sieht: die Spieler bzw. die Person, dazu bei Team-Belohnungen Captain und Vertreter |
| `rank`, `participants`, `matches`, `tournament`, `game`, `season`, `team` | wie beim Meister-Eintrag |
| `league` | `{title, league_id, season_id, division_label, staffel, display_name, final_table_id, version}` |
| `reward` | Schnappschuss der Belohnung: `{id, kind, name, description, places, place_label, image_url, prize, recipients, art}`; `art` = Beschriftung der Vorlage `{league, season, division, place, metal}` |
| `seen_by` | wer die Zeremonie schon gesehen hat |
| `suspended` | `true`, solange die Staffel wieder geöffnet ist |

**Wieder öffnen und neu abschließen** (Nr. 166): Beim Wiederöffnen ruhen die Belohnungen wie der Meister-Eintrag (`suspended`; Profil,
Teamseite, Ligaseite, Teilen-Bild und Zeremonie zeigen sie nicht). Der neue Abschluss teilt neu zu: Was gleich bleibt, bleibt derselbe
Eintrag (samt `seen_by`), Neues kommt dazu, Weggefallenes verschwindet - nie doppelt. Wer eine Belohnung **persönlich** neu bekommt
oder verliert (`player_ids`, `user_id`), erhält eine Nachricht (Art `league_reward`, `dedupe_key`
`league-reward:<fassung>:gain|loss:<person>`); wer dasselbe behält, nicht. Team-Belohnungen werden je Team verglichen: Captain und
Vertreter von heute bekommen eine eigene Nachricht („Belohnung für euer Team“ bzw. „Team-Belohnung entfällt“, `dedupe_key`
`league-reward:<fassung>:team-gain|team-loss:<team>:<person>`). Ein Wechsel von Captain oder Vertreter ist weder Gewinn noch Verlust.
Ein echter Gewinn wird nie entzogen: Passt er nach dem neuen Abschluss nicht mehr, bekommt er „nach Korrektur prüfen“ (`needs_review`,
wie bei Turnieren). Landet dieselbe Belohnung (`reward_key`) auf einem anderen Platz, ziehen `place` und `place_label` mit, solange der
Gewinn nicht abgeholt ist - sonst ebenfalls `needs_review`. Eine geänderte Zusammenstellung wirkt erst beim nächsten Abschluss einer
Staffel. Eine neue Season aus dem Vorgänger (F.2) übernimmt Zusammenstellung, `reward_players` und die Belohnungen je Liga N; `reward_key`
bleibt eindeutig, weil er je Staffel (Turnier) gilt.

**Sichtbarkeit:** Profil, Teamseite und Teilen-Bild zeigen eine Belohnung öffentlich nur, wenn Gäste die Season sehen
(`can_see_season`, nicht archiviert) und die Staffel als Turnier sehen (`tournament_hidden_reason`) - geprüft nach dem **heutigen**
Stand von Season und Staffel (`awards._visible`), nicht nach dem Schnappschuss im Eintrag. **Verhaltensänderung:** Das gilt seit F.4
auch für den Meister-Eintrag - der Meister einer archivierten oder nicht mehr öffentlichen Season verschwindet aus öffentlichen Profilen
und Teamseiten, passend zur Season-Historie (F.2). Mitglieder eines Teams sehen am eigenen Team alles. Liga-Einträge stehen im Profil nur
bei den Spielern (`player_ids`), nie bei jedem Mitglied des Hauptteams. Das Teilen-Bild prüft Sichtbarkeit und Ruhen bei jedem Abruf und
kommt erst danach aus dem Zwischenspeicher (`share_image_cache`, fünf Minuten, Fingerabdruck mit Fassung; `Cache-Control` über
`PUBLIC_IMAGE_PATH`).

**Sammlung und Auswahl:** Profil und Teamseite zeigen die Belohnungen gruppiert nach Season. Ausgewählt wird wie bisher das Banner
(`featured_award_id`) und neu ein Titel neben dem Namen (`featured_title_award_id` an `users` und `teams`, nur Belohnungen der Art
`title`): `POST /api/me/awards/{id}/feature?slot=title`, `DELETE /api/me/awards/feature?slot=title`, für Teams dieselben Wege unter
`/api/teams/{tid}/awards/…` (Teamleitung).

**Routen:**

| Route | Recht |
| --- | --- |
| `GET /api/admin/leagues/seasons/{id}/rewards` - Zusammenstellung, Liga N, Stand der Vergabe je Staffel | jede Zuständigkeit |
| `PUT /api/admin/leagues/seasons/{id}/rewards` - `{reward_players, items, divisions: {division_id: items \| null}}` | `season` |
| `GET /api/me/rewards/unseen`, `POST /api/me/rewards/seen` `{ids}` - Zeremonie | angemeldet, nur eigene |
| `GET /api/rewards/{award_id}/share.png` - Teilen-Bild 1200×630 | öffentlich, nur was die Sichtbarkeit erlaubt |

Die öffentliche Season (`GET /api/leagues/<liga>/<season>`) trägt `rewards` (Season) und je Liga N `rewards` (eigene oder `null`); die
Staffel (`…/staffeln/<staffel>`) trägt `staffel.rewards`: `{granted, items: [{…Belohnung, holders: [{registration_id,
display_name, rank}]}]}` - vor dem Abschluss ohne Inhaber, danach aus den Einträgen. Ergebnis-PDF einer abgeschlossenen Staffel:
Abschnitt „Belohnungen“ je Platz.

**Auskunft und Kontolöschung:** wie der Meister-Eintrag - `tournament_awards` ist Vereinsinhalt, an der Person hängen nur
Kennungen (`player_ids`, `audience_ids`, `seen_by`); die Auswahl `featured_title_award_id` verschwindet mit dem Konto.

**Gesamtpaket:** Ligaseite (Podest mit Belohnungen je Platz, „Alle Teilnehmer bekommen …“), Season-Verwaltung (Reiter
„Belohnungen“, Stand im Reiter „Abschluss“), Profil und Teamseite (Sammlung, Auswahl), Zeremonie beim nächsten Besuch, Teilen-Bild,
Nachricht, Ergebnis-PDF, Handbuch Liga und Captains. Nicht in F.4: TV (der Sieger-Moment zeigt den Meister wie bisher) und die App
(`mobile/`, Liste in #2173).

#### F.4 Nachtrag: Embleme, Reiter „Trophäen“, Rankingbanner (#2425, Nr. 34c, 59, 60)

Kein zweites System - alles liest `tournament_awards` über `awards_for_user`/`awards_for_team` wie Banner und Titel.

**Drei Embleme neben dem Namen** (Nr. 34c): `featured_emblem_award_ids` an `users` und `teams`, höchstens drei, in der gewählten
Reihenfolge; nur Belohnungen der Art `emblem` oder `medal` aus der eigenen Liste (`public_only=False`, ohne ruhende). Gesetzt mit
`PUT /api/me/awards/emblems` bzw. `PUT /api/teams/{tid}/awards/emblems` (Teamleitung und Co-Leitung), Körper `{award_ids: [...]}`;
`[]` löscht die Wahl. Mehr als drei: 400 „Höchstens 3 Embleme oder Medaillen neben dem Namen.“, fremd, ruhend oder andere Art: 404.
Profil und Teamseite liefern `featured_emblems` aus derselben Liste wie `awards` - für Gäste also nur, was öffentlich sichtbar ist
(`awards._visible`), nie Ruhendes; die gespeicherte Wahl bleibt, sie wird nur nicht gezeigt. `GET /api/me/awards` nennt
`featured_emblem_award_ids`. Kontolöschung: das Feld steht in `account_erasure.EXTRA_PERSONAL_USER_FIELDS`. Anzeige klein neben dem
Namen im Profilkopf und im Teamkopf (`EmblemRow`), daneben der Titel.

**Reiter „Trophäen“** (Nr. 59): Der Reiter „Auszeichnungen“ des Profils heißt jetzt „Trophäen“ (Schlüssel `awards`, in der Adresse auch
`?tab=trophaeen`); die Teamseite hat dafür eigene Reiter „Übersicht“ und „Trophäen“ (`?tab=trophaeen`, für Gäste nur mit Inhalt, für
die Teamleitung immer). Turnier-Pokale, Turnier-Banner, Meister-Einträge und Liga-Belohnungen stehen in einer Vitrine
(`components/tls/rewards/TrophyCabinet.jsx`, Logik `lib/trophies.js`): Karte mit Bild (Vorlage, Pokal oder hochgeladenes Bild),
Art, Name, Wettbewerb, Platz, Datum und Link zum Wettbewerb; neueste zuerst. Filter nach Art (Pokal, Medaille, Banner, Emblem, Titel),
Spiel, Season bzw. Jahr (Season der Liga bzw. Saison des Vereins, sonst das Jahr) und Platz (1, 2, 3, weitere, „Alle Teilnehmer“ als eigener Wert) - angeboten wird nur, was
vorkommt. Leerer Zustand und „Keine Trophäe passt zu diesem Filter“ mit Zurücksetzen. Wer besitzt, wählt an der Karte Banner, Titel und
Embleme; der vierte Emblem-Knopf ist gesperrt und sagt warum.

**Rankingbanner** (Nr. 60): `GET /api/leagues/{liga}/{season}/teams/{team}/banner.png` (`services/league_rank_banner.py`) - PNG
1200×300 mit Team, Liga, Season, Liga N, Staffel, Platz („von N“), Bilanz (S/U/N; ohne Remis-Regel und ohne Remis nur S/N) und Punkten,
nach Abschluss „Endstand“, Gold nur für Platz 1 einer abgeschlossenen Staffel. `{team}` ist das Co-Team der Anmeldung (`squad_id`), ohne
Co-Team das Hauptteam; mit der Hauptteam-Kennung gilt das Co-Team in der höchsten Liga N. Nur angenommene bzw. eingecheckte
Team-Anmeldungen, nur wenn Gäste die Season (`visible_season` ohne Person) und die Staffel (`tournament_hidden_reason`) sehen und die
Liga N aktiv ist - sonst 404; eine Einzel-Liga hat keines. Auf dem Bild stehen keine Personen. Zwischenspeicher wie das Teilen-Bild
(`share_image_cache`, Fingerabdruck aus den Daten - neue Daten zeichnen neu, sonst fünf Minuten). Die Daten je Link merkt der Server 30 Sekunden (`cached_payload`, auch ein 404 - ein angehängter Query-String erzeugt so keine Volllast), je IP höchstens 120 Abrufe je Minute (`enforce_rate_limit`). `Cache-Control`
über `PUBLIC_IMAGE_PATH`. Die Teamseite trägt `rank_banners` (je öffentlicher Season Liga, Season, Liga N, Staffel, `image_url`,
`page_url`) und zeigt sie mit Vorschau und **Rankingbanner kopieren**; die Staffel der Ligaseite trägt je Team `rank_banner_url`
(nur in einer öffentlichen Season), die Unterseite „Teams“ zeigt denselben Knopf.

**Gesamtpaket #2425:** Profil, Teamseite, Ligaseite (Teams), Handbuch Liga, Captains und Teams. Nicht erfasst: die Spielerlisten
(Embleme dort bräuchten je Person die Auszeichnungen - offen), TV, Druck, Mail, Discord und die App (`mobile/` zeigt noch den Reiter
„Auszeichnungen“ ohne Filter und keine Embleme - Liste in #2173).

### F.5 Gesamtwertung über Seasons (#2215)

Entscheidungen Nr. 170 bis 173. Kein zweiter Endstand: Die Gesamtwertung rechnet allein aus den geltenden Endständen
(`league_final_tables`, `active`, F.1), die Belohnungen sind Einträge in `tournament_awards` wie in F.4. Regeln in
`services/league_overall_rules.py` (Blatt-Modul: Einstellungen, Punkte, Zählen, Reihenfolge), Rechnung, Abschluss und Belohnungen in
`services/league_overall.py`, Routen in `routes/league_overall_routes.py`. Oberfläche: Verwaltung `/admin/leagues/<liga>/gesamtwertung`
(`AdminLeagueOverallPage.jsx`, Reiter **Einstellungen · Zeiträume · Abschluss · Belohnungen**, `lib/leagueOverall.js`), Ligaseite
`/liga/<liga>/<season>/gesamtwertung` (`LeagueSeasonOverallPage.jsx`), Profil und Teamseite (`league_overall`).

**Einstellungen** `leagues.overall` (Zuständigkeit `season` an der Liga, ohne Migration - fehlt das Feld oder gibt es keinen Zeitraum,
gibt es keine Gesamtwertung und alles bleibt wie bisher):

| Feld | Inhalt | Vorgabe |
| --- | --- | --- |
| `points_mode` | `teams`: Platz 1 bekommt N Punkte, der Letzte 1 (N = Teams der Staffel in der Wertung); `table`: eigene Punkte je Platz | `teams` |
| `points_table` | bei `table`: Punkte für Platz 1, 2, … (höchstens 32 Einträge, je 0–999); Plätze dahinter bekommen 0 | `[]` |
| `champion_bonus` | Zusatzpunkte für Platz 1 der Staffel (0–99) | `2` |
| `counting` | `all`: alle Seasons des Zeitraums; `best`: nur die besten X | `all` |
| `best_count` | X bei `best` (1–50) | - |
| `tiebreakers` | Reihenfolge bei gleicher Summe aus `wins` (mehr Siege in einer Staffel), `best_place` (bessere beste Platzierung), `latest` (mehr Punkte in der jüngsten Season des Zeitraums); danach Entscheid der Leitung | alle drei in dieser Reihenfolge |
| `reward_players` | `fielded` (Spieler mit Einsatz) oder `roster` (ganzer Kader des Co-Teams) - wie F.4 | `fielded` |
| `rewards` | Belohnungen der Gesamtwertung, dieselben Felder wie F.4 (höchstens 20, gelten für jede Liga N) | `[]` |
| `periods` | Wertungszeiträume `[{id, name, season_ids}]` (höchstens 20, Name 1–60 Zeichen), z. B. „2027“ oder „Seasons 1–4“ | `[]` |

- **Eine Season gehört zu höchstens einem Zeitraum** dieser Liga (422 „… steht schon im Zeitraum …“), nur Seasons dieser Liga.
- Ist eine Liga N eines Zeitraums abgeschlossen, ändern sich dessen Seasons nicht mehr und der Zeitraum lässt sich nicht löschen (409 „Erst
  im Reiter ‚Abschluss‘ wieder öffnen“). Punkte, Zählen und Reihenfolge darf die Leitung ändern - sie wirken auf laufende Wertungen, die
  abgeschlossene Fassung bleibt fest.

**Rechnung** (`league_overall.compute`, Nr. 170, 171):

- **Quelle:** je Season des Zeitraums die geltenden Endstände ihrer Staffeln. Eine wieder geöffnete Staffel zählt erst nach dem neuen
  Abschluss wieder; ein neuer Endstand rechnet die laufende Wertung sofort neu.
- **Eigene Wertung je Liga N** (`level` der Liga N der Staffel), keine Verrechnung zwischen Stufen. Steigt ein Co-Team auf oder ab,
  landen seine Punkte in der Wertung der Liga N, in der es die Season gespielt hat.
- **Platz in der Staffel:** gezählt werden nur die Teams in der Wertung (ohne `exit`); ihr Platz ist 1 + die Zahl der Teams in der Wertung
  mit besserem Platz - Ausgeschiedene schieben niemanden nach hinten, auch nicht unter der Regel `half`. **N gilt je Staffel**: Hat eine
  Liga N mehrere Staffeln, bekommt Platz 1 jeder Staffel so viele Punkte, wie seine Staffel Teams in der Wertung hat.
- **Punkte:** `teams` → N − Platz + 1; `table` → der Eintrag des Platzes, sonst 0. Platz 1 bekommt dazu `champion_bonus` - in der
  obersten Liga N ist das der Meister aus F.1, in jeder anderen Liga N der Staffelsieger.
- **Geteilter Platz:** dieselben Punkte für jeden, der ihn hält (auch den Bonus, wenn Platz 1 geteilt bleibt - das geht nur unterhalb der
  obersten Liga N).
- **Ausgeschiedene und Disqualifizierte:** 0 Punkte; die Season steht mit „ausgeschieden“ in ihrer Zeile.
- **Co-Team** (`key`): `squad:<squad_id>` aus `sides` des Endstands (sonst aus der Anmeldung), ohne Co-Team `team:<team_id>`, in einer
  Einzel-Liga `user:<user_id>` - dieselbe Identität, mit der F.2 Co-Teams in die nächste Season übernimmt. Der Name ist der aus der
  jüngsten Season. Steht ein Co-Team in einer Season zweimal (Umzug zwischen Staffeln), zählt die Zeile mit mehr Punkten.
- **Zählen** (Nr. 173): `all` alle Seasons; `best` die besten X Season-Punkte, die übrigen tragen `counted: false` und heißen
  „Streichergebnis“. Bei gleichen Punkten zählt die frühere Season. Eine Season ohne Teilnahme zählt nicht und streicht nichts.
- **Reihenfolge:** Summe, dann `tiebreakers`, dann ein **Entscheid der Leitung** (`leagues.overall_decisions`: `{id, period_id, level,
  keys, reason, method, decided_at}` - `keys` in der entschiedenen Reihenfolge; er gilt nur, solange genau diese Co-Teams gleich stehen),
  sonst ein geteilter Platz. `method` wie F.1: `playoff`, `lot`, `lead`.

**Spielerwertung** (Nr. 172): Je Season bekommt eine Person die Punkte des Co-Teams, für das sie dort gilt - dieselbe Regel wie die
Spieler-Belohnung in F.4 (`league_rewards.players_for`, Basis „Spieler mit Einsatz“): mindestens ein gespieltes Spiel (`completed`) in der
Aufstellung, kampflose zählen nicht (Nr. 168); fehlen für ein Co-Team alle Aufstellungen, gilt sein Kader (Nr. 167) zum
Abschluss der Season, wie der Endstand ihn festhielt (`sides[].player_ids`, seit F.2; ältere Endstände und
Anmeldungen ohne Co-Team lesen wie F.4 den Kader des Hauptteams von heute). Ohne gesehene Fassung (Season nach dem Abschluss nicht
öffentlich) gibt es keinen „Gesamtsieger“: Ligaseite, Profil und Teamseite tragen `complete` und nennen den Stand „Endstand ohne nicht
öffentliche Seasons“. Bei einem Teamwechsel zählen je Season die Punkte des jeweiligen Co-Teams; spielte sie in einer
Season für zwei, die höheren. Zählen und Reihenfolge wie bei den Co-Teams, ohne Entscheid der Leitung (gleich heißt geteilter Platz).
Öffentlich steht der Name nur bei einem öffentlichen Profil (mit Link), sonst „Spieler mit privatem Profil“ - der Platz bleibt.

**Sichtbarkeit:** Die Leitung (jede Zuständigkeit der Liga, Verwaltung) sieht alles. Die Ligaseite rechnet für die betrachtende Person:
nur Seasons, die sie sieht (`can_see_season`, nicht archiviert), und nur Staffeln, die sie als Turnier sähe (`tournament_hidden_reason`) -
Gäste sehen damit den öffentlichen Stand. Seasons mit Sichtbarkeit „Aus“ und versteckte Staffeln zählen dort nicht mit, die Reihenfolge
wird ohne sie gerechnet. Bei einer abgeschlossenen Wertung rechnet die Ligaseite aus der Fassung (je Co-Team die Season-Einträge) ohne die
unsichtbaren Seasons; sind alle sichtbar, steht die Fassung unverändert da. Die Inhaber der Belohnungen stehen nur, wenn die Person
jede Season und Staffel der Fassung sieht (`rewards_granted`), sonst die Belohnungen ohne Inhaber. Jede Liga N trägt `settings`: bei einer
abgeschlossenen die Rechnung ihrer Fassung (Ansicht und PDF), sonst die von heute. Die Season-Seite trägt `overall: {period_id, name} | null`
- nur dann zeigt die Navigation „Gesamtwertung“.

**Abschluss** (Nr. 173, wie F.1) je Zeitraum und Liga N - Sammlung `league_overall_finals` (neu, ohne Migration):

| Feld | Inhalt |
| --- | --- |
| `id`, `league_id`, `period_id`, `level`, `version`, `active` | Zuordnung; höchstens eine aktive Fassung je Zeitraum und Liga N (Teilindex `league_overall_active`), `version` eindeutig je Zeitraum und Liga N |
| `closed_at`, `closed_by`, `reopened_at`, `reopened_by`, `reopen_reason` | wie F.1 |
| `title` | Namen von Liga, Zeitraum und Liga N zum Abschluss |
| `settings` | Punkte, Zählen und Reihenfolge zum Abschluss |
| `seasons` | `[{id, name, number}]` des Zeitraums |
| `teams`, `players` | die Zeilen mit Platz, Summe und je Season `{points, place, of, counted, champion, exit, staffel, tournament_id}` |
| `decisions`, `sources` | geltende Entscheide; Fingerabdruck der Endstände (`tournament_id`, `final_table_id`, `version`) |

- **Sperrgründe** (`blockers`): `open_seasons` (eine Staffel dieser Liga N in einer Season des Zeitraums ist nicht abgeschlossen - Entwurf,
  abgesagt und archiviert zählen nicht), `no_rows` (niemand in der Wertung), `leader_tie` (Gleichstand auf Platz 1 ohne Entscheid).
- **Abschließen** (`POST /api/admin/leagues/{liga}/overall/{zeitraum}/levels/{n}/close`, `{confirm: true, conflict_reason?}`):
  Zuständigkeit `season`. Wer zu einem Co-Team dieser Wertung gehört (Captain, Vertreter, Kader - `belongs_to_side`), schließt nicht ab
  (403, Superadmin als Notausnahme mit Grund). Gleichzeitig: Den Abschluss gewinnt, wer die aktive Fassung zuerst schreibt (Teilindex) -
  jeder zweite bekommt 409. Folgen: Belohnungen, Protokoll `league.overall.close`.
- **Wieder öffnen** (`POST …/reopen`, `{reason, emergency_reason?, conflict_reason?}`): Pflichtgrund (mindestens fünf Zeichen), zweite
  Person (wer abgeschlossen hat: 403, Superadmin nur mit `emergency_reason`), Befangenheit wie beim Abschluss. Die Fassung bleibt mit
  `active: false` im Verlauf, die Belohnungen ruhen, die Wertung rechnet wieder. Protokoll `league.overall.reopen`.
- **Entscheid** (`PUT …/levels/{n}/decision`, `{keys, reason, method}`): Zuständigkeit `season` wie der Abschluss,
  Befangenheit ebenso; nur für Co-Teams, die gerade gleich stehen (sonst 422), nicht bei abgeschlossener Wertung (409).
  `DELETE …/decision/{id}` nimmt ihn zurück.
- **Cockpit** (`GET /api/admin/leagues/{liga}/overall/{zeitraum}`, jede Zuständigkeit): je Liga N `closed`, `final`, `blockers`, `teams`,
  `players` (Vorschau bzw. Fassung), `ties`, `can_close`, `can_reopen`, `closed_by_me`, `own_team`, `history`, `rewards` (Stand der Vergabe).

**Belohnungen auf Liga-Ebene** (wie F.4, dieselben Bausteine): beim Abschluss aus der Fassung - Platz aus `place`, „alle Teilnehmer“ sind
alle Co-Teams mit mindestens einer Season in der Wertung. Team-Belohnung an das Hauptteam, Spieler-Belohnung nach `reward_players`: mit
Einsatz (Nr. 177) wer für dieses Co-Team in mindestens einer Season eingesetzt war, die für das Co-Team zählt und mehr als 0 Punkte
brachte - eine Season mit 0 Punkten (ausgeschieden) oder nur im Streichergebnis reicht nicht; sonst der Kader des Co-Teams. Je Belohnung und Co-Team
ein Eintrag in `tournament_awards`:

| Feld | Inhalt |
| --- | --- |
| `tournament_id` | `overall:<zeitraum>:<n>` - der Bereich der Gesamtwertung (keine Staffel); damit gilt der Teilindex `tournament_award_reward` je Wertung |
| `reward_key` | `<belohnung>:<co-team>` |
| `overall` | `{league_id, period_id, level, final_id, version, season_ids}` |
| `league`, `season`, `reward` | wie F.4; `season` = `{id: <zeitraum>, name: "Gesamtwertung <Zeitraum>"}`, die Vorlage trägt „Gesamtwertung …“ statt der Season |

Gleiches bleibt derselbe Eintrag, Neues kommt dazu, Weggefallenes verschwindet, ein echter Gewinn (`prize_pickups`, gleicher Bereich) wird
nie entzogen (`needs_review`); Nachrichten wie F.4 (`dedupe_key` `league-reward:<fassung>:…`). Öffentlich in Profil, Teamseite und
Teilen-Bild nur, wenn Gäste jede Season der Fassung sehen (`awards._visible`). Nachricht und Teilen-Link (`overall.url`, `award_view.url`)
führen über die jüngste öffentliche Season zur Gesamtwertung, ohne öffentliche Season zu `/liga`. Echte Gewinne (Bereich `overall:…`) verwaltet
unter **Gewinne**, wer in der Liga „Liga verwalten“ hat.

**Lesen:**

| Route | Recht |
| --- | --- |
| `GET /api/admin/leagues/{liga}/overall` - Einstellungen, Zeiträume mit Stand je Liga N, Seasons zur Auswahl | jede Zuständigkeit |
| `PUT /api/admin/leagues/{liga}/overall` - `{points_mode, points_table, champion_bonus, counting, best_count, tiebreakers, reward_players, rewards, periods}` | `season` |
| `GET /api/leagues/{liga}/{season}/overall` - der Zeitraum dieser Season: je Liga N `teams`, `players`, `seasons` (Spalten), `closed`, Belohnungen | öffentlich nach Sichtbarkeit |
| `GET /api/leagues/{liga}/{season}/overall.pdf?level=n` - PDF der Gesamtwertung (Co-Teams und Spieler) über `pdf_service` | wie oben |

Profil (`/api/users/public/{name}`) und Teamseite (`GET /api/teams/{id}`) tragen `league_overall`: `[{league_name, period_name,
division_label, place, of, points, closed, url}]` - je Zeitraum und Liga N, in denen die Person bzw. ein Co-Team des Teams steht, nach
derselben Sichtbarkeit wie die Ligaseite; der Link führt über die jüngste Season, die die Person sieht. Höchstens die sechs jüngsten
Zeiträume (`PROFILE_PERIODS`), weil jeder eine Rechnung über seine Endstände kostet.

**Altdaten:** Ligen ohne `overall` oder ohne Zeitraum zeigen keine Gesamtwertung; ein Zeitraum ohne Abschluss zeigt die laufende Wertung.
Endstände von vor F.2 ohne `sides` lesen das Co-Team aus der Anmeldung. Keine Migration.

**Nicht in F.5:** eigene Belohnungen je Liga N (eine Zusammenstellung gilt für alle Stufen), Nachricht an die Captains beim Abschluss der
Gesamtwertung (Belohnungen schicken ihre eigene), TV und die App (`mobile/`, Liste in #2173).

### F.6 Playoffs und Relegation (#2404)

Stand 24.11.2026: **Vertrag an die Entscheidungen Nr. 203 bis 232 und Nr. 245 bis 256 angeglichen; Kern gebaut** (Abschnitt „Bau-Stand“ unten sagt, was
steht und was Folgepaket ist). Entscheidungen Nr. 203 bis 219 (Fabian, 23.11.: alle 17 Empfehlungen des
Entwurfs übernommen), Nr. 221 bis 224 (Fabian, 23.11.: offene Punkte des Vertrags, Vergleich über Staffeln aus #1627) und, soweit sie
Playoffs und Relegation berühren, Nr. 225 bis 232 (Los, fester Endstand, Sperren), dazu Nr. 245 bis 249 (Fabian, 24.11., nach der
unabhängigen Prüfung: Nichtantritt, Termin der Relegation, bestätigte Vorgaben, Bezeichnung auf der Ligaseite, Sperre ab dem
Season-Start), Nr. 250 und 251 (Fabian, 24.11., nach der Nachprüfung: Platz nach beidseitigem Nichtantritt, Meister ohne
Playoffs), Nr. 252 und 253 (Fabian, 24.11.: Best of der Playoffs bleibt, einmal gestartet bleibt gestartet) und Nr. 254 und 255
(Fabian, 24.11., nach der Schlussprüfung: Start erst merken, wenn die Season läuft; Rückfallwert fürs Best of, Relegation wie
Playoffs) sowie Nr. 256 (Fabian, 24.11.: gesperrt wird erst, wenn die Season wirklich läuft; ein korrigiertes Startdatum zieht den
gemerkten Start nach). Hürden mit Fundstellen: Prüfbericht [liga/erweiterbarkeit.md](liga/erweiterbarkeit.md) (P1-P7). Baut auf F.1
(Endstand), F.2 (Zonen, Folge-Season), F.4 (Belohnungen), F.5 (Gesamtwertung), D.3 (Veto), E.3 (Strafen) und dem K.-o.-Baum des
Turnierkerns (`services/custom_bracket.py`) auf. Wer diesen Vertrag ändern will, ändert zuerst diesen Abschnitt.

**Grundsatz**

- **Staffel = Turnier bleibt.** Playoffs und Relegation sind je Liga N **eigene Staffel-Turniere** mit `league_context` und einer Art
  (`league_context.kind`). Der K.-o.-Baum des Turnierkerns wird ohne Umbau benutzt. Die Tabellen-Weiche (`standings_for_structure`)
  und die App-Hürde P7 bleiben unberührt.
- **Nur optionale Felder.** Fehlt alles, verhält sich jede Stelle wie heute: keine Playoffs, Relegation nur farbig (F.2), Meister je
  Staffel der obersten Liga N aus der Tabelle (F.1). Nie `null` schreiben (wie bei `league_context`).
- **Der Endstand ist die einzige Quelle** (F.1): Setzliste, Relegationspaarungen und Folge-Season lesen nur geltende Fassungen aus
  `league_final_tables` - nie eine live gerechnete Tabelle.
- **Playoffs ändern keine Liga N** (#1631, Nr. 170): Wer auf- oder absteigt, sagen weiter Tabelle und Relegation.
- **Keine Migration**, keine neue Sammlung, kein neuer eindeutiger Index (Abschnitt „Migration“ unten).

#### Bau-Stand (24.11.2026)

| Teil | Stand | Wo |
| --- | --- | --- |
| Staffel-Art, Bezeichnung, Leser der Season (H6, H7 im Server) mit Wächter-Test | gebaut | `league_scope`, `tests/test_league_postseason_readers_unit.py` |
| Einstellungen an Season und Liga N mit Prüfungen und Sperre ab dem ersten Abschluss | gebaut | `league_postseason_rules`, `PUT …/seasons/{id}/postseason`, `PUT …/divisions/{id}/postseason` |
| Setzliste, Paarungen, Freilose, Relegationspaarungen (rein rechnend) | gebaut | `postseason_seeding` |
| Vorschau, Anlegen, Setzliste neu berechnen; K.-o.-Baum aus dem Turnierkern | gebaut | `league_postseason`, `routes/league_postseason_routes.py` |
| H1 bis H5, H8, V1 bis V4; Best of je Runde samt Veto-Vorlage je Best of | gebaut | siehe „Stellen, die eine Playoff-Staffel heute stören“ |
| Abschluss der Playoff- und Relegations-Staffel, Meister aus Tabelle oder Playoffs, Season-Abschluss | gebaut | `league_final`, `league_postseason_final` |
| Relegation mit Wirkung auf die Folge-Season samt „Übernahme neu berechnen“ | gebaut | `league_successor` |
| Verwaltung: Reiter „Abschluss“ mit Einstellungen, Vorschau, Anlegen, Stand, Sperrgründen | gebaut | `SeasonPostseason.jsx` |
| Öffentlich: Ligaseite mit dem Baum unter der Überschrift „Playoffs“ (ohne den Abschnittstitel des Turnierbaums, Nr. 248) und der Relegation als Paarungs-Karten (Team der oberen und der unteren Liga N, ohne Setzplätze), Kennzeichen „Playoff-Platz“ in der Tabelle | gebaut | `SeasonPostseasonSection.jsx`, `BracketTree` (`quietSections`), `StandingsTable` |
| Verwaltung: Staffel-Seite mit Reiter „Baum“ statt „Tabelle“, „Beide nicht erschienen“ mit dem K.-o.-Weg, kein Zuteilen von Hand | gebaut | `AdminLeagueStaffelPage.jsx`, `DoubleNoShowAction.jsx`, `squad_registration.build_registration` |
| Playoff-Belohnungen (Nr. 214), Zusatzpunkte und Meister-Bonus der Gesamtwertung (Nr. 215) | **Folgepaket** | Leser sind schon getrennt: Playoff-Endstände zählen nirgends als Staffel |
| Regelwerk-Baustein Anlage F, Warnungen in „Was fehlt noch?“ (Nr. 211, 216) | **Folgepaket** | - |
| Discord: Die Abschluss-Meldung der Season nennt den Meister aus den Playoffs | gebaut (kleine Anbindung) | `league_discord.playoff_champions` |
| TV und Discord: Feld `playoff` an den Tabellenzeilen (`tv_display.STANDING_FIELDS`); Saisonfinale und Abschluss-Meldung lesen Sieger und Verlierer der abgeschlossenen Relegation als Auf- und Absteiger. Beim Lesen trägt die Zeile des Endstands `zone_relegation: true`, die Zeile der Seite (`build_pages`) `via: "relegation"`. Gäste (TV, Discord) sehen das nur, wenn sie auch die Relegations-Staffel als Turnier sähen (`guest_sees_staffel`) | gebaut (kleine Anbindung im Server) | `tv_display`, `league_finale._overlay_relegation`, `build_pages` |
| Mail, Glocke, Push („qualifiziert“, „Relegation gegen …“), Historie an Profil und Team, PDF, das Kennzeichen „Playoff-Platz“ in der Tabellen-Szene am TV (`TvStandings.jsx`; das Feld liefert der Server schon), Discord-Meldungen je Playoff-Runde | **Folgepaket** | Tabelle „Gesamtpaket“ |

#### Regeln (Nr. 203-219, 221-232, 245-256)

| Nr. | Regel | Einstellung (Vorgabe) | Paket |
| --- | --- | --- | --- |
| 203 | **Wer spielt:** feste Plätze je Staffel, je Liga N einstellbar. Keine Wildcards („beste Übrige“ über Staffeln hinweg): Folgepaket H. Ausgeschiedene und Disqualifizierte (`exit`) nie, an ihre Stelle rückt der Nächste derselben Staffel (Reihenfolge wie bei den Zonen). Geht die Zahl nicht in eine Zweierpotenz auf, bekommen die Bestgesetzten ein Freilos. Ein Gleichstand an der Playoff-Grenze sperrt den Abschluss der Staffel wie an einer Zonengrenze | `playoffs.enabled` (aus), `playoffs.per_staffel` | B |
| 204 | **Ebene:** ein Playoff je Liga N über alle ihre Staffeln - nicht je Staffel, nicht über Liga-N-Grenzen | - | B, C |
| 205 | **Format:** Einfach-K.-o.; Doppel-K.-o. als wählbares Folgepaket (H) | `playoffs.format` (`single_elim`, im ersten Bau der einzige Wert) | C |
| 206 | **Setzung:** über Kreuz nach Tabellenplatz (zwei Staffeln: A1-B2, B1-A2; eine Staffel: 1-4, 2-3). Unter gleich Platzierten verschiedener Staffeln entscheiden Punkte je Spiel, dann Map-Differenz je Spiel, dann das Los mit Protokoll. Kein Neusetzen nach jeder Runde | `playoffs.seeding` (`cross`) | B |
| 207 | **Best of je Runde** einstellbar, Vorgabe überall das Best of der Season. Für jedes vorkommende Best of eine eigene Veto-Vorlage, die das System vorschlägt und die Leitung ändern kann | `playoffs.best_of`, `playoffs.best_of_rounds` | C2 |
| 208 | **Zeitplan:** je Runde eine Spielwoche, nach dem Ende der regulären Season, als eigene „Playoff-Wochen“. Sperrzeiten, Terminregeln, Check-in und Fristen wie in der Season. `weeks_total` bleibt unberührt; „Was fehlt noch?“ zeigt das Ende einschließlich der Playoffs | `playoffs.start_date` (Vorgabe: erste aktive Woche nach der letzten regulären Spielwoche) | C |
| 209 | **Heimrecht und Team A:** Der besser Gesetzte ist in jeder Runde Heimteam und Team A im Veto, je Season auf Los umstellbar. Keine Seitenwahl (Nr. 92). In Playoffs keine „Vorgabe der Woche“: volles Veto aus Sperren, Wählen und Decider | `playoffs.home` (`better_seed` \| `draw`, Vorgabe `better_seed`) | C |
| 210 | **Spiel um Platz 3** einstellbar, Vorgabe aus: Dann ist Platz 3 geteilt, beide Halbfinal-Verlierer halten ihn | `playoffs.third_place` (aus) | C, D |
| 211 | **Meister:** Season-Einstellung „Meister aus“ Tabelle (Vorgabe, wie heute) oder Playoffs. Mit Playoffs ist Meister der Sieger des Finales; Platz 1 einer Staffel heißt „Staffelsieger“ und bekommt keinen Meister-Eintrag. Hat die oberste Liga N zwei oder mehr Staffeln und steht „Tabelle“, warnt „Was fehlt noch?“ („So gibt es mehrere Meister.“) | `champion_source` (`table` \| `playoffs`, Vorgabe `table`) | D, F |
| 212 | **Relegation:** Die Relegationsplätze unten der oberen Liga N (`playoff_relegate`) spielen gegen die Relegationsplätze oben der Liga N darunter (`playoff_promote`), über Kreuz gepaart (bester Oberer gegen schlechtesten Unteren), je Paarung ein Spiel. Best of einstellbar (Vorgabe: Season), Heimrecht hat das Team der oberen Liga N. Die Anzahl muss aufgehen (Plätze × Staffeln oben = Plätze × Staffeln unten), sonst sagt die Verwaltung beim Speichern, was nicht passt | `relegation.enabled` (aus), `relegation.best_of` | E |
| 213 | **Wirkung der Relegation:** automatisch aus dem abgeschlossenen Ergebnis, ohne Bestätigung (wie Nr. 159). Sieger spielt oben, Verlierer unten. Die neue Season lässt sich erst anlegen, wenn die Relegation abgeschlossen ist. Korrekturen über Wiederöffnen und „Übernahme neu berechnen“ (Nr. 162). Ohne eingeschaltete Relegation wie heute: farbig, die Teams bleiben | - | E |
| 214 | **Belohnungen:** Die Staffel-Belohnungen (F.4) bleiben am Tabellenplatz. Die Playoffs haben eine eigene Zusammenstellung (Meister, Finalist, Platz 3, alle Playoff-Teilnehmer), vergeben beim Abschluss der Playoffs. Der Meister-Eintrag geht an den Playoff-Sieger. Die Relegation vergibt nichts. Nr. 163-168 gelten unverändert | `playoffs.rewards` (keine) | D |
| 215 | **Gesamtwertung (F.5):** Punkte weiter aus dem Staffelplatz. Bei „Meister aus Playoffs“ geht der Meister-Bonus an den Playoff-Sieger statt an die Staffelsieger der obersten Liga N; dazu optional Zusatzpunkte je Playoff-Platz. In einer Liga N ohne Playoffs bleibt Nr. 174 | `leagues.overall.playoff_points` (Vorgabe: keine, also 0) | F |
| 216 | **Regelwerk:** neuer automatischer Baustein „Playoffs und Relegation“ aus den Einstellungen (wie #2269), im Regelwerk der Tiroler Liga als eigene **Anlage F**. Wirksam nur, wenn vor dem Season-Start veröffentlicht (§ 2.3). Wird in einer laufenden Season etwas Sportliches geändert (Plätze, Format, Meister), schlägt das System eine neue Fassung mit erneuter Zustimmung vor; „Was fehlt noch?“ warnt bei eingeschalteten, aber nicht veröffentlichten Playoffs | - | F |
| 217 | **Nichtantritt:** kampflos - der Gegner kommt weiter (Serie zählt wie Nr. 26, im K.-o. zählt nur das Weiterkommen). Beide nicht erschienen: Die Leitung setzt einmal neu an; kommt wieder niemand, scheiden beide aus und der nächste Gegner kommt kampflos weiter; im Finale bleibt der Titel dann unvergeben. Relegation: Tritt das untere Team nicht an, bleibt alles; tritt das obere nicht an, steigt das untere auf; kommt niemand, bleibt alles. Scheidet ein Team vor dem ersten gespielten Playoff-Spiel aus, rückt der Nächste derselben Staffel nach: Die Setzliste lässt aus, wer nicht mehr dabei ist, und der Nächste übernimmt dessen Platz in der Platzgruppe (beim Anlegen von selbst, danach über „Setzliste neu berechnen“); die übrigen Setzplätze bleiben. Danach wird kampflos gewertet. Strafen wie im Katalog (E.3). Sperren zählen Playoff-Runden mit | - | C, E |
| 218 | **Einstellort:** Vorlage an der Season, jede Liga N kann abweichen (leer heißt „wie die Season“, wie Zonen und Belohnungen) | `league_seasons.postseason`, `league_divisions.postseason` | B |
| 219 | **Anlage:** Die Setzliste entsteht automatisch aus dem Endstand; die Leitung sieht die Vorschau und legt die Playoff-Staffel per Knopf an (Zuständigkeit `season`, wie der Abschluss). Abweichen nur über Wiederöffnen des Endstands und „Setzliste neu berechnen“, solange kein Playoff-Spiel gewertet ist. Keine Änderung der Setzliste von Hand | - | B, C |
| 221 | **Reihenfolge der Staffeln in der Setzung:** Die Staffelsieger werden einmal gereiht (Punkte je Spiel, Map-Differenz je Spiel, Los); diese Reihenfolge der Staffeln gilt für jede Platzgruppe. Bei zwei Staffeln ergibt die Reihenfolge das „über Kreuz“ von selbst, ab drei Staffeln wird getauscht - so kommt bei zwei und mehr Staffeln keine Paarung der ersten Runde aus derselben Staffel (schärft Nr. 206) | - | B |
| 222 | **Termin der Relegation:** Die Relegation rückt automatisch hinter das Ende der Playoffs der unteren Liga N; die Vorschau zeigt das Datum. **Erweitert durch Nr. 246** (auch hinter die Playoffs der oberen Liga N) | `relegation.start_date` (Vorgabe: automatisch) | E |
| 223 | **Sperren über alle Pflichtspiele:** Bei einer Sperre für N Spiele zählt jedes gewertete Pflichtspiel des Teams - Tabelle, Playoff oder Relegation (schärft Nr. 217) | - | C, E |
| 224 | **Vergleich über Staffeln hinweg** (#1627): Plätze aus verschiedenen Staffeln („beste Zweite“) werden nach Punkten je Spiel, dann Map-Differenz je Spiel, dann Entscheid der Leitung verglichen, **ohne Los** (Nr. 156). Die Vergleichsrechnung ist `league_cross_rank.ranked`; die Playoff-Setzung ruft sie auf und rechnet nichts neu, dort kommt das Los nur als letzter Schritt dazu | - | B (Nutzung) |
| 225 | **Los der Setzung:** Gelost wird genau einmal, **beim Anlegen** - die Vorschau lost nicht und zeigt Gleiche als „wird beim Anlegen gelost“. Das Los steht im Schnappschuss der Staffel (`postseason.draws`) und im Protokoll. Neu gelost wird nur mit „Setzliste neu berechnen“, mit Grund und Zählung (`postseason.draw_count`), und nur solange kein Playoff-Spiel gespielt ist; danach nicht mehr. Befangenheit wie Nr. 73/187 (Superadmin mit Grund). Keine öffentliche Zeile „Ausgelost am …“ | - | C |
| 226 | **Neue Co-Teams in der untersten Liga N** (#1623, `new_squads_lowest_division`): eine Regel der Anmeldung. Playoffs und Relegation berührt sie nicht - die Teams beider Staffel-Arten kommen nur aus dem Endstand, nie aus einer Anmeldung | - | - |
| - | **Oberste und unterste Liga N** (aus F.2, keine eigene Entscheidung): Die oberste hat keine Relegation nach oben, die unterste keine nach unten (`league_zones.effective`); eine Relegation gibt es nur zwischen zwei benachbarten aktiven Liga N. Eine Vorlage der Season mit Relegation gilt für die unterste Liga N einfach nicht. Playoffs sind in jeder Liga N möglich, auch in der untersten | - | E |
| 227 | **Kein Team in zwei Zonen:** Relegationsplätze stehen vor dem Kandidaten für „beste Zweite“; die Wirkung der Relegation überlagert darum nie eine Zone aus dem Vergleich der Staffeln | - | E |
| 228 | **Einstellungen fest ab dem ersten Abschluss:** Sobald eine reguläre Staffel der Liga N abgeschlossen ist, lassen sich ihre sportlichen Playoff-Werte (an/aus, Plätze je Staffel, Relegation an/aus) und „Meister aus“ nicht mehr ändern - erst alle Staffeln wieder öffnen (wie Nr. 159). Gelesen wird aus dem Endstand (`final.postseason`), nie aus der heutigen Einstellung | - | B |
| 231 | **Liga N anlegen, archivieren, löschen** bleibt ab dem ersten Abschluss gesperrt (F.2) - damit steht auch fest, welche Liga N ein Relegationspaar bilden. **Dazu aus der Nachprüfung (#2404):** In einer Liga N, die Playoffs spielt oder an einer Relegation hängt (als obere oder untere Liga N), lässt sich auch keine weitere **reguläre Staffel** mehr anlegen, sobald dort eine Staffel abgeschlossen ist (`league_postseason.staffeln_locked`, 422 mit Klartext auf `POST …/divisions/{id}/staffeln`) - wie viele Teams in die Playoffs kommen und ob die Relegation aufgeht, rechnet mit den Staffeln, die es beim Abschluss gab. Eine Relegation bindet **beide** Liga N des Paares: Hat eine von ihnen abgeschlossen, nimmt auch die andere keine weitere Staffel. Geprüft wird unter der Season-Sperre (Nr. 232), zusammen mit dem Anlegen. Erst wenn alle Staffeln der betroffenen Liga N wieder geöffnet sind, geht es wieder. Ohne Playoffs und Relegation bleibt das Anlegen wie bisher | - | B, E |
| 232 | **Season-Sperre:** Anlegen, „Setzliste neu berechnen“, Abschluss und Wiederöffnen (`league_final.close` und `league_final.reopen`) laufen unter `league_season_resource`, immer in der Reihenfolge Turnier → Season. Zwei gleichzeitige Aufrufe laufen nacheinander, der zweite bekommt „bitte erneut versuchen“ oder die schon angelegte Staffel | - | C, D, E |
| 245 | **Beide nicht erschienen in Playoffs und Relegation** (schärft Nr. 217): Schon das **erste** Mal zählt für beide Seiten als „nicht erschienen“ für den Strafenkatalog (E.3), obwohl einmal neu angesetzt wird. Die Leitung kann es mit Grund zurücknehmen wie in der regulären Saison - dann fallen Neuansetzung und beide Einträge weg. Beim zweiten Mal scheiden beide aus; das lässt sich nicht zurücknehmen | - | C, E |
| 246 | **Termin der Relegation** (erweitert Nr. 222): Die Relegation liegt **immer hinter den Playoffs der oberen Liga N** - und wie bisher hinter denen der unteren. Kein Team spielt so je zwei Pflichtspiele in einer Woche; das gilt auch, wenn die untere Liga N keine Playoffs hat | `relegation.start_date` (Vorgabe: automatisch; ein früheres Datum rückt trotzdem dahinter) | E |
| 247 | **Bestätigte Vorgaben** (vorher Fachfragen): `reopen_guard` mit der Vorgabe `hint`; Nachrücken nur vor dem ersten gespielten Playoff-Spiel, der Nächste derselben Staffel übernimmt den Platz; Reihung der Relegationspaarungen wie die Setzung, das Los entscheidet nur die Paarung; Sperre von an/aus, Plätzen und „Meister aus“ ab dem ersten Abschluss (Nr. 228); sind im Finale beide nicht erschienen, bleibt der Titel unvergeben | - | B, C, E |
| 248 | **Bezeichnung auf der Ligaseite:** Der Baum heißt „Playoffs“, die Paarungen „Relegation“ - nie „Winner Bracket“. Hat der Baum nur einen Abschnitt, steht kein Abschnittstitel (auch nicht die Kennung „REL“ bzw. „PO“) | - | D, E |
| 249 | **Fest ab dem Season-Start:** Best of (auch je Runde), Spiel um Platz 3 und Heimrecht der Playoffs lassen sich nicht mehr ändern, sobald die Season wirklich läuft (Nr. 256: Beginn erreicht und eine reguläre Staffel live oder ein Spiel gewertet) - **gleich, ob die Playoffs an oder aus sind**. Wiederöffnen hebt das nicht auf, Aus- und Wiedereinschalten auch nicht; wer die Playoffs erst nach dem Start einschaltet, bekommt die Werte vom Start (gab es keine: die Vorgaben). Seit Nr. 255 gilt dasselbe für das **Best of der Relegation**. Der Server antwortet 422 mit Klartext, das Web zeigt die Felder ausgegraut mit Hinweis. Im Entwurf und vor dem Start ist alles frei; Termine, Plätze je Staffel und die Relegation folgen weiter Nr. 228 | - | B |
| 250 | **Beidseitig abwesend ausgeschieden - eine Regel für alle K.-o.-Runden:** Wer nach dem zweiten „beide nicht erschienen“ ausscheidet (Nr. 217, 245), steht **einen Platz hinter den Verlierern dieser Runde, die gespielt haben**: im Halbfinale Platz 4 (mit und ohne Spiel um Platz 3), im Viertelfinale Platz 6, im Achtelfinale Platz 10. Die Betroffenen bleiben Teilnehmer (kein `exit` an der Zeile), etwa für Belohnungen. Im Finale bleibt es bei Nr. 247: Titel unvergeben, kein Platz 1 und 2 | - | D |
| 251 | **Meister ohne Playoffs:** Spielt die oberste Liga N keine Playoffs - gleich warum: zu wenige Teams nach den Einstellungen oder nach Austritten - und steht „Meister aus Playoffs“ an, dann ist Meister das **beste verbliebene Team der Tabelle**. Ist keines übrig, bleibt der Titel unvergeben. Sonst bleibt „unvergeben“ nur für „im Finale fehlen beide“ (Nr. 247) | - | D |
| 252 | **Best of der Playoffs bleibt** (schließt einen Umweg um Nr. 249): Wird nach dem Season-Start das Best of der Season geändert und steht bei den Playoffs „wie in der Season“, bleibt der **Wert vom Start** - er wird gemerkt (wie, sagt Nr. 255). Dasselbe gilt, wenn eine Liga N nach dem Start ein eigenes Best of bekommt oder verliert. Die reguläre Season ändert ihr Best of wie bisher; die Leitung bekommt beim Speichern den Hinweis, dass die Playoffs ihren Wert behalten | - | B |
| 253 | **Einmal gestartet bleibt gestartet:** Die Season merkt sich ihren Start (`league_seasons.started_at`), sobald sie wirklich läuft (Nr. 254). Für alles, was am Start hängt, gilt danach der gemerkte Start statt des aktuellen Startdatums - das Datum lässt sich weiter verschieben, die Sperren bleiben | - | B |
| 254 | **Der Start wird erst gemerkt, wenn die Season wirklich läuft** (schärft Nr. 253): ihr Beginn ist erreicht **und** mindestens eine reguläre Staffel ist live oder ein Spiel gewertet. Ein vertipptes Startdatum allein merkt nichts - es lässt sich korrigieren | - | B |
| 255 | **Rückfallwert fürs Best of** (schärft Nr. 249, 252): Gemerkt wird, sobald es Playoff- oder Relegations-Einstellungen gibt - auch im Zustand „aus“. Die **Relegation wie die Playoffs**: ihr Best of steht ab dem Start fest und wird ebenso gemerkt. Eine Liga N merkt **nur das Best of vom Start** und bleibt an die Vorlage gekoppelt (keine eigene Playoff-Einstellung). Die Folge-Season beginnt wieder mit „wie in der Season“ | `league_seasons.postseason_best_of_kept`, `league_divisions.postseason_best_of_kept` (vom Server) | B |
| 256 | **Gesperrt wird erst, wenn die Season wirklich läuft** (schärft Nr. 249, 252, 253): Die Sperre von Best of, Spiel um Platz 3 und Heimrecht (samt Best of der Relegation) und das Merken des Rückfallwerts greifen nach derselben Regel wie das Merken des Starts (Nr. 254) - das Startdatum allein sperrt und merkt nichts; im Web sind die Felder erst dann ausgegraut. Gab es zum Start keine Playoff-Einstellungen, gilt beim späteren Anlegen das Best of der Season von heute. Wird das Startdatum einer laufenden Season auf ein **schon erreichtes** Datum korrigiert, zieht der gemerkte Start nach und die Fristen zählen ab dem korrigierten Datum; liegt das neue Datum in der Zukunft, bleibt der gemerkte Start | - | B |

#### Datenmodell

Alle Felder optional; ohne Feld bleibt alles wie heute.

| Wo | Feld | Inhalt | Ohne Feld |
| --- | --- | --- | --- |
| `tournaments.league_context` | `kind` | `"playoff"` \| `"relegation"` - die **Staffel-Art**. Den Wert `"regular"` gibt es nicht: Fehlt das Feld, ist es eine reguläre Staffel | reguläre Staffel |
| | `staffel` | `"PO"` bzw. `"REL"` (mehrstellig, kann nie mit den Buchstaben A-Z kollidieren) | Buchstabe wie heute |
| | `lower_division_id` | nur Relegation: die Liga N darunter; `division_id` ist die obere | - |
| `tournaments` | `postseason` | Schnappschuss beim Anlegen: `{stamp, sources: [{tournament_id, final_table_id, version}], seeds: [{seed, registration_id, squad_id, from_tournament_id, from_staffel, from_registration_id, rank, tie}], staffel_order, draws, draw_count, settings, gone, veto_notes}`; `gone` sind die Co-Teams, die bei „Setzliste neu berechnen“ herausgefallen sind (sie bleiben bei jedem weiteren Neuberechnen draußen, auch wenn ihre Playoff-Anmeldung längst gelöscht ist), `veto_notes` die Hinweise zu Veto-Vorlagen beim Anlegen; `tie` ist `"ppg"` \| `"map_diff"` \| `"lot"` \| `null` (womit die Reihung unter gleich Platzierten entschieden wurde), `staffel_order` die Reihenfolge der Staffeln (Nr. 221), `draws` die gelosten Gruppen `[{at, by, names, order}]`, `draw_count` wie oft gelost wurde (Nr. 225), `settings` die wirksamen Einstellungen dieser Liga N beim Anlegen. Relegation: statt `seeds` die `pairs: [{upper, lower}]` | - |
| `league_seasons` | `started_at` | der gemerkte Start der Season (Nr. 253, 254) - gesetzt erst, wenn sie wirklich läuft: der Beginn der ersten Spielwoche in der Form, in der er beim Merken gespeichert war. Vom Server gesetzt, nie von der Leitung; steht nicht in `changed` einer Antwort und geht nicht in die Folge-Season mit (wie jedes Feld auf `_at`) | es gilt das Startdatum (keine Migration) |
| `league_seasons`, `league_divisions` | `postseason_best_of_kept` | der Rückfallwert fürs Best of von Playoffs und Relegation (Nr. 252, 255): das Best of der regulären Season bzw. der Liga N beim Start, gemerkt, sobald es sich danach ändert. Vom Server gesetzt, kein Teil von `postseason` (Speichern der Einstellungen fasst es nicht an), geht nicht in die Folge-Season mit | „wie in der Season“ folgt dem Best of von heute |
| `league_seasons` | `postseason` | Vorlage: `{playoffs: {enabled, per_staffel, format, seeding, best_of, best_of_rounds: [{round, best_of}], third_place, home, start_date, rewards}, relegation: {enabled, best_of, start_date}, champion_source, reopen_guard}` | keine Playoffs, Relegation farbig, Meister aus der Tabelle |
| | `postseason_end` | Ende der letzten Playoff- bzw. Relegations-Woche (UTC), vom Server gepflegt beim Speichern der Einstellungen und beim Anlegen (V1) | Season endet mit der letzten regulären Spielwoche |
| `league_divisions` | `postseason` | fehlt: wie die Season; Objekt `{playoffs?, relegation?}`: eigene Werte dieser Liga N, ein fehlender Teil heißt „wie die Season“. Die Relegation steht an der **oberen** Liga N des Paares. `champion_source` gibt es nur an der Season | wie die Season |
| `league_final_tables` | `kind` | `"playoff"` \| `"relegation"` an den Fassungen dieser Staffeln | Tabellen-Endstand |
| | `postseason` | an der Fassung einer **regulären** Staffel: `{per_staffel, staffeln, champion_source}` - was beim **ersten** Abschluss der Liga N galt (Nr. 228): Plätze je Staffel, Zahl der regulären Staffeln, „Meister aus“. Jede weitere Staffel derselben Liga N übernimmt diesen Schnappschuss unverändert, solange eine Fassung der Liga N gilt (`league_postseason._frozen`) - daraus liest der Server, ob Playoffs gespielt werden (`playoffs_feasible`) und woher der Meister kommt (`champion_from_playoffs`), nie aus der Zahl der Staffeln von heute. Nur gesetzt, wenn Playoffs an sind bzw. der Meister aus den Playoffs kommt | keine Playoffs aus dieser Staffel |
| | `champion_fallback` | `true` an der Fassung einer regulären Staffel, deren `champion` nach Nr. 251 gesetzt wurde (Meister ohne Playoffs): beim Season-Abschluss nachgetragen, bei einem Wiederöffnen in der Season wieder entfernt | Meister wie beim Abschluss festgehalten |
| | `outcome` | nur Relegation: `{<squad_id>: "up" \| "down" \| "stay"}` | - |
| | `rows[].playoff` | an der Fassung einer **regulären** Staffel: `true` für die qualifizierten Teams (eigenes Kennzeichen neben `zone`, weil ein Team in einer unteren Liga N zugleich Aufsteiger und Playoff-Teilnehmer sein kann) | nicht qualifiziert |
| `tournament_registrations` (Playoff- und Relegations-Staffel) | `seed`, `postseason` | Setzplatz und Herkunft `{from_tournament_id, from_registration_id, from_staffel, rank}` | - |
| `tournaments` (Playoff-Staffel) | `veto_by_best_of` | `{<best_of>: {enabled, team_a, step_seconds, steps}}` - eine Vorlage je vorkommendem Best of (Nr. 207), ohne Schritt `preset`. Eigenes Feld neben `veto_rules` (das trägt die Vorlage des Haupt-Best-of): `league_veto_rules.normalize` nimmt in `veto_rules` kein fremdes Feld an und schaltete das Veto sonst aus | die eine Vorlage der Staffel wie heute |
| `matches_v2` (Playoff-Staffel) | `no_show_retry` | `{at, by, previous_at, note, registration_ids, counted}`: einmal neu angesetzt nach „beide nicht erschienen“ (Nr. 217); `counted: true` heißt, dass beide Seiten dafür schon einen Eintrag „nicht erschienen“ haben (Nr. 245). Zurücknehmen entfernt das Feld | noch nicht neu angesetzt |
| | `double_forfeit_sides` | die beiden Anmeldungen, die nach dem zweiten „beide nicht erschienen“ ausgeschieden sind - ihre Plätze im Spiel sind dann Freilose, der Endstand liest hier, in welcher Runde sie ausschieden | - |
| | `postseason` | `{kind, home?, seeds?}`: die Art an jedem Spiel (`playoff` \| `relegation`); bei Heimrecht des besser Gesetzten dazu `home: "better_seed"` und `seeds: {<registration_id>: <Setzplatz>}` - daraus liest `matchday_schedule.duel_sides` Heimteam und Team A in jeder Runde (Nr. 209) | Heim ist der obere Platz im Baum |
| | `best_of` | das Best of der Runde, wenn es vom Best of der Staffel abweicht (Nr. 207) | Best of der Staffel |
| `leagues.overall` | `playoff_points` | Zusatzpunkte je Playoff-Platz `[Platz 1, Platz 2, …]` (höchstens 32 Einträge, je 0-999 - Vertragsvorgabe, siehe unter den Einstellungen) | keine Zusatzpunkte |

**Einstellungen im Einzelnen** (`league_seasons.postseason`, Zuständigkeit `season`, Prüfung beim Speichern mit 422 und Klartext):

| Feld | Werte | Vorgabe |
| --- | --- | --- |
| `playoffs.enabled` | an/aus | aus |
| `playoffs.per_staffel` | 1-16 je Staffel; höchstens `max_staffel_size` der Liga N | - (Pflicht, sobald an) |
| `playoffs.format` | `single_elim` (Doppel-K.-o. erst mit Paket H) | `single_elim` |
| `playoffs.seeding` | `cross` | `cross` |
| `playoffs.best_of` | 1, 3, 5, 7 | Best of der Season (bzw. der Liga N mit `overrides`) |
| `playoffs.best_of_rounds` | `[{round, best_of}]`, `round` ab 1 (erste Runde) bis zur Finalrunde; das Spiel um Platz 3 hat das Best of des Finales | `[]` (überall `best_of`) |
| `playoffs.third_place` | an/aus | aus |
| `playoffs.home` | `better_seed` \| `draw` | `better_seed` |
| `playoffs.start_date` | Wiener Kalendertag; frühestens nach der letzten regulären Spielwoche | erste aktive Woche nach der letzten regulären Spielwoche |
| `playoffs.rewards` | Liste wie F.4 (`places` aus dem Playoff-Endstand) | `[]` |
| `relegation.enabled` | an/aus | aus |
| `relegation.best_of` | 1, 3, 5, 7 | Best of der Season |
| `relegation.start_date` | Wiener Kalendertag; liegt er vor dem Ende der Playoffs der oberen oder der unteren Liga N, rückt die Relegation trotzdem dahinter (Nr. 222, 246) | automatisch: erste aktive Woche nach der letzten Playoff-Woche beider Liga N des Paares; hat keine von beiden Playoffs, die erste aktive Woche nach der regulären Season |
| `champion_source` | `table` \| `playoffs`; `playoffs` nur, wenn die oberste Liga N Playoffs hat (sonst 422 „Meister aus Playoffs braucht Playoffs in der obersten Liga N“) | `table` |
| `reopen_guard` | `hint` \| `block`: was beim Wiederöffnen einer regulären Staffel gilt, deren Playoffs oder Relegation schon ein gespieltes Spiel haben. `hint`: erlaubt nach den Regeln aus F.1, die Playoffs laufen mit ihrer Setzliste weiter, das Cockpit sagt es. `block`: 409, bis die Leitung die Playoff- bzw. Relegations-Staffel abgesagt hat | `hint` |

**Vertragsvorgabe, nicht von Fabian entschieden** (Paket B darf sie begründet anpassen): die Grenzen von `per_staffel` (1-16) und
`playoff_points` (höchstens 32 Einträge, je 0-999) und das Best of des Finales für das Spiel um Platz 3. Der Termin der Relegation ist
seit Nr. 246 entschieden.

**Sperre ab dem Season-Start (Nr. 249, 255, 256):** Sobald die Season **wirklich läuft** (`league_postseason.really_started`: ihr
Start ist gemerkt oder würde gemerkt, unten „Einmal gestartet bleibt gestartet“ - das Startdatum allein sperrt nichts, Nr. 256),
antwortet das Speichern mit 422 und Klartext, wenn sich `playoffs.best_of`, `playoffs.best_of_rounds`,
`playoffs.third_place`, `playoffs.home` oder `relegation.best_of` einer Liga N ändern würden - die **Relegation wie die Playoffs**
(Nr. 255). Verglichen wird, was in der Liga N gilt (Vorlage der Season, Abweichung, Vorgaben) - **ohne Blick auf an/aus**, über beide
Wege (`PUT …/seasons/{id}/postseason` und `PUT …/divisions/{id}/postseason`). Darum hilft weder Aus- und Wiedereinschalten noch ein
erstes Einschalten nach dem Start: Dann gelten die Werte vom Start bzw. die Vorgaben (Best of der Season zum Start, kein Spiel um
Platz 3, Heimrecht des besser Gesetzten). Wiederöffnen einer Staffel hebt das nicht auf. Die Vorschau meldet `started`, das Web graut
die Felder aus, sobald `started` gilt - auch das Best of der Relegation.

**Das Best of von Playoffs und Relegation bleibt (Nr. 252, 255):** `playoffs.best_of` und `relegation.best_of` dürfen leer sein („wie
in der Season“) und folgen dann dem Best of der Liga N (Season plus Abweichung). Ändert sich dieses nach dem Season-Start -
`PATCH …/seasons/{id}` mit einem anderen `best_of`, oder `PATCH …/divisions/{id}` mit einem anderen `overrides.best_of` -, merkt
`league_postseason.keep_best_of` den **Rückfallwert vom Start** - nach allen Prüfungen und bevor Season bzw. Liga N schreiben
(`before_write` von `update_season` bzw. `update_division`; eine abgelehnte Änderung merkt und protokolliert nichts), unter der
Season-Sperre (wie `save_season`, Nr. 232). Nur wenn die Season wirklich läuft (Nr. 256); im selben Schritt wird der Start gemerkt -
Rückfallwert und `started_at` entstehen immer zusammen:

- an der Season (`league_seasons.postseason_best_of_kept`), wenn ihr eigenes Best of sich ändert;
- an der Liga N (`league_divisions.postseason_best_of_kept`), wenn sie ein eigenes Best of bekommt oder verliert - oder sonst nach
  einer Änderung der Season woanders stünde als am Start.

Die **Einstellungen selbst bleiben unverändert**: Eine Liga N bekommt keine eigene Playoff-Einstellung und folgt weiter der Vorlage
(ändert die später die Plätze je Staffel, folgt die Liga N). „Wie in der Season“ heißt danach „wie zum Season-Start“ - gelesen in der
Reihenfolge: gemerkter Wert der Liga N, ihr eigenes Best of von heute, gemerkter Wert der Season, Best of der Season
(`league_postseason._best_of`). Gemerkt wird, **sobald es Einstellungen gibt** (Vorlage der Season oder eigene einer Liga N), auch
wenn Playoffs oder Relegation gerade aus sind (Nr. 255) - sonst ließe sich die Sperre über „aus, Best of der Season ändern, ein“
umgehen. Solange die Season nicht läuft und ganz ohne Einstellungen wird nichts geschrieben; gab es zum Start keine
Playoff-Einstellungen, gilt beim späteren Anlegen das Best of der Season von heute (Nr. 256). Die reguläre Season ändert ihr Best of
wie bisher. Die
Antwort trägt die Sätze dazu in `warnings` („Die Playoffs von Liga 1 behalten Best of 3 …“, „Die Relegation von Liga 1 behält
Best of 3 …“) - nur für Ligen, deren eingeschaltete Playoffs oder Relegation sonst mitgewandert wären; das Web zeigt sie als Hinweis.
Die Vorschau meldet den gemerkten Wert als `best_of_kept` - an der Antwort den der Season, je Liga N den, der für sie gilt (ihr
eigener, sonst der der Season; das Feld fehlt ohne ihn). Das Web nennt die Auswahl dann „Wie zum Season-Start (Best of 3)“, im Fenster
der Season wie in dem der Liga N. Die **Folge-Season** erbt den gemerkten Wert nicht (`league_successor.NOT_COPIED`, `_copy_divisions`):
Sie beginnt wieder mit „wie in der Season“.

**Einmal gestartet bleibt gestartet (Nr. 253, 254):** `league_calendar.season_started(season)` ist die eine Antwort auf „hat die Season
begonnen?“: Ist `started_at` gesetzt, ja - auch wenn das Startdatum danach in die Zukunft rückt oder die Season wieder Entwurf wird.
Ohne das Feld gilt, was das Datum sagt (im Entwurf nie, sonst ab dem Beginn der ersten Spielwoche) - darum **keine Migration**.

**Gemerkt wird erst, wenn die Season wirklich läuft (Nr. 254):** ihr Beginn ist erreicht **und** mindestens eine reguläre Staffel ist
live (oder gelaufen: `live`, `paused`, `completed`, `results_published`) oder ein Spiel einer regulären Staffel ist gewertet
(`league_service.start_to_remember`). Ein vertipptes Startdatum allein merkt nichts und sperrt nichts (Nr. 256): Solange nichts
läuft, lässt es sich einfach korrigieren. Gemerkt wird beim Schreiben, nicht durch einen Job:
`league_service.update_season` prüft die Bedingung am **bisherigen** Stand und hält den Start fest, **bevor** es Startdatum oder
Stand ändert; ebenso das Speichern der Playoff-Einstellungen (`league_postseason.remember_start`). Das genügt, weil die Bedingung nur
auf zwei Wegen wieder falsch werden kann - das Startdatum rückt in die Zukunft oder die Season wird Entwurf -, und beide führen durch
`update_season`. Wer wissen muss, ob die Season läuft, bevor etwas geschrieben ist (die Sperre aus Nr. 249, die Vorschau), fragt
dieselbe Bedingung (`league_postseason.really_started`). Der gemerkte Start lässt sich von außen nicht setzen und ändert sich nur auf
einem Weg (Nr. 256): Wird das Startdatum auf ein **schon erreichtes** Datum korrigiert, zieht er nach - Fristen zählen dann ab dem
korrigierten Datum. Liegt das neue Datum in der Zukunft, bleibt er, wie er war (Nr. 253). Umgestellt sind die Stellen, die am Start **sperren, Fristen zählen oder den Stand zeigen**:

| Stelle | Was am Start hängt | Liest |
| --- | --- | --- |
| `league_postseason.really_started`, `started` in der Vorschau | Sperre von Best of, Spiel um Platz 3, Heimrecht und Best of der Relegation (Nr. 249, 255), Merken des Rückfallwerts (Nr. 252) - erst wenn die Season wirklich läuft (Nr. 256) | `started_at`, sonst `league_service.start_to_remember` |
| `league_successor.started` | „Übernahme neu berechnen“ nur vor dem Start (Nr. 162) | `league_calendar.season_started` |
| `league_applications.carry_deadline`, `carry_open` | ein übernommenes Co-Team kann sich bis zum Start abmelden (Nr. 160) | `league_calendar.start_moment` |
| `league_late.late_deadline`, `effective_closes`, `clean_extension` | Nachmeldefrist: Start plus Tage (Nr. 184) | `league_late.start_of` (der gemerkte Start, sonst das Datum) |
| `league_home.season_state` | die Plakette auf der Startseite: „angekündigt“ bzw. „läuft“ | `league_calendar.start_moment` |

Was nur den **Kalender rechnet**, bleibt am Startdatum: Spielwochen und Season-Ende (`league_calendar.week_days`), die Hinweise in
„Was fehlt noch?“ (`league_readiness`), die Sätze im Regelwerk (`league_rule_facts`).
Ab dem ersten Abschluss gesperrte Werte (Nr. 228, 231) hängen nicht am Start und waren nie betroffen.

**Zu wenige Playoff-Teams:** Ergeben Plätze je Staffel × Zahl der regulären Staffeln einer Liga N weniger als zwei, **spielt diese
Liga N keine Playoffs** - sie zählt überall als „ohne Playoffs“: Die Season wartet nicht auf sie (`missing`), ihr Meister kommt aus der
Tabelle (auch bei `champion_source: "playoffs"`; an der Fassung steht dann kein `champion_source`). Das Speichern hält das nicht auf,
gibt aber den Satz dazu als `warnings` zurück; das Cockpit zeigt ihn an der Liga N (`too_few_hint`). Ob gespielt wird, steht mit dem
ersten Abschluss der Liga N fest (`postseason.staffeln` am Endstand): Eine Staffel, die danach dazukäme oder wegfiele, ändert es nicht
mehr - und eine weitere reguläre Staffel lässt sich dort nicht mehr anlegen (Zeile Nr. 231 oben).

**Meister ohne Playoffs (Nr. 251):** Bleiben nach den Abschlüssen weniger als zwei Playoff-Teams übrig (Austritte; Sperrgrund `too_few`
in der Vorschau), schließt die Season trotzdem. Hält der Endstand der obersten Liga N „Meister aus Playoffs“ fest und gibt es keine
Playoff-Staffel, ist Meister das **beste verbliebene Team der Tabelle** - das eine Team, das noch in die Playoffs gekommen wäre
(`league_postseason.table_champion`); ist keines übrig, bleibt der Titel unvergeben. Der Eintrag entsteht, sobald die Season fertig
ist (`league_final.champion_without_playoffs`, nach jedem Abschluss und Wiederöffnen geprüft - beim Abschluss **vor** dem Stand der
Season, damit die Nachricht an die Captains und die Discord-Meldung zum Saisonende den Meister schon kennen): `champion` und `champion_fallback: true`
am geltenden Endstand der Staffel dieses Teams, dazu der Meister-Eintrag in `tournament_awards`. Wird in der Season wieder geöffnet
oder entsteht doch eine Playoff-Staffel, verschwindet beides wieder - nie ein Meister aus der Tabelle neben einem aus den Playoffs.
Geprüft wird bei jedem Abschluss und Wiederöffnen - das genügt, weil eine abgeschlossene Staffel keinen Austritt mehr annimmt (Schreibsperre, 409).

Weitere Prüfungen: Relegation „geht auf“ (Nr. 212) für jedes Paar benachbarter aktiver Liga N mit eingeschalteter Relegation - beim
Speichern gegen die eingestellten Zonen und die Zahl der Staffeln, in der Vorschau noch einmal gegen die tatsächlichen Staffeln. Eine
Staffel-Art lässt sich nicht von Hand setzen (`TournamentUpdate` nimmt `league_context` weiter nicht an).

**Blatt-Bausteine in `league_scope.py`:** `staffel_kind(t)` (`None` \| `"playoff"` \| `"relegation"`), der Mongo-Filter `REGULAR_ONLY`
(`{"league_context.kind": None}` trifft „fehlt“), `staffel_label(t)` („Staffel A“, „Playoffs“, „Relegation“) und `context_label(context)`
für Stellen, die nur den `league_context` in der Hand haben. Jede Stelle, die heute
„Staffel X“ selbst baut, liest `staffel_label()`; der Server liefert das fertige Wort mit, damit alte App-Builds nichts Falsches bauen.

#### Setzliste aus dem Endstand

Blatt-Modul `services/postseason_seeding.py`, rein rechnend, ohne Datenbank - damit #1559 (Gruppen → K.-o. im Turnier)
denselben Baustein benutzt und er nicht zweimal entsteht. Verglichen wird mit `league_cross_rank.ranked`, hier steht keine zweite Rechnung.

1. **Eingabe:** die geltenden Fassungen (`league_final_tables`, `active`, ohne `kind`) aller regulären Staffeln einer Liga N, `per_staffel`,
   Setzungsart. Ist eine reguläre Staffel dieser Liga N nicht abgeschlossen, gibt es keine Setzliste (Voraussetzung in der Vorschau).
2. **Je Staffel** die Reihenfolge wie bei den Zonen (`league_zones.ordered`): erst die Teams in der Wertung nach Platz, Zeilen mit `exit`
   fallen weg. Die ersten `per_staffel` sind qualifiziert (`rows[].playoff`). Teilen sich Teams derselben Staffel einen Platz, gilt die
   Reihenfolge der Fassung, die der Abschluss schon über Gleichstand-Entscheid festgelegt hat; ein geteilter Platz **an der Grenze** sperrt
   schon den Abschluss (Nr. 203).
3. **Reihenfolge der Staffeln** (Nr. 221): Die Staffelsieger werden einmal gereiht nach Punkten je Spiel, dann Map-Differenz je Spiel - mit
   der Vergleichsrechnung über Staffeln aus #1623/#1627 (Nr. 224) -, dann Los (`DRAW_RNG`, im Los-Protokoll `record_build_draws`). Das Los
   ersetzt hier den Entscheid der Leitung, mit dem #1627 abschließt; es ist der einzige zusätzliche Schritt. Diese Reihenfolge gilt dann für
   **jede** Platzgruppe.
4. **Über Kreuz:** erst alle Ersten in Staffel-Reihenfolge, dann alle Zweiten in derselben Reihenfolge usw. - nicht als Schlange. Mit
   `custom_bracket._seed_positions` (1-N, 2-(N−1)) ergibt das A1-B2 und B1-A2, bei vier je Staffel A1-B4, B1-A4, A2-B3, B2-A3. Würde die
   erste Runde zwei Teams derselben Staffel paaren (bei zwei Staffeln nie, ab drei Staffeln möglich), tauscht das Modul in der unteren Platzgruppe benachbarte
   Setzplätze, bis keine Paarung der ersten Runde mehr staffelgleich ist; bei einer Staffel entfällt das.
5. **Freilose:** Die Baumgröße ist die nächste Zweierpotenz; die fehlenden Plätze sind Freilose für die Bestgesetzten (vorhandenes Verhalten
   von `custom_bracket`).
6. **Ausgabe:** Liste mit Setzplatz, Herkunft (`from_tournament_id`, `from_staffel`, `rank`) und Grund der Reihung (`tie`), dazu der
   Fingerabdruck `stamp` der benutzten Fassungen (dieselbe Bauart wie in `league_successor`).

**Warum die Zweiten nicht eigens gereiht werden:** Reihte man jede Platzgruppe für sich nach Punkten je Spiel, ergäbe 1-N bei zwei Staffeln
A1-A2 und B1-B2, sobald B2 vor A2 steht - das widerspräche dem „über Kreuz“ aus Nr. 206. Die Reihung unter gleich Platzierten entscheidet
darum einmal, welche Staffel vorn steht (Nr. 221). Beispiel: zwei Staffeln, zwei je Staffel, B1 hat mehr Punkte je Spiel als A1 → Setzliste B1, A1, B2,
A2 → Halbfinale B1-A2 und A1-B2.

**Relegationspaarungen** (Nr. 212, dasselbe Modul): oben die `playoff_relegate`-Plätze aller Staffeln der oberen Liga N, unten die
`playoff_promote`-Plätze aller Staffeln der unteren Liga N, jede Seite gereiht nach Platz, unter gleich Platzierten wie Schritt 3. Der beste
Obere spielt gegen den schlechtesten Unteren, der zweitbeste Obere gegen den zweitschlechtesten Unteren usw.

**Vorschau und Anlegen** (Nr. 219):

| Route | Recht | Inhalt |
| --- | --- | --- |
| `GET /api/admin/leagues/seasons/{id}` (vorhanden) | jede Zuständigkeit | je Liga N neu `staffeln_locked: true`, sobald dort keine weitere reguläre Staffel mehr angelegt werden kann (Zeile Nr. 231) - das Feld fehlt sonst. Dazu `staffeln_locked_reason` mit dem Klartext (seit #2567 auch für Plätze über Staffeln hinweg). Das Web graut „Staffel anlegen“ dann aus, mit dem Grund als Hinweis |
| `GET /api/admin/leagues/seasons/{id}/postseason` | jede Zuständigkeit | je Liga N wirksame Einstellungen, Voraussetzungen („alle regulären Staffeln abgeschlossen“), Setzliste mit Grund, Paarungen der ersten Runde, Relegationspaarungen mit dem Datum der Relegation (Nr. 222, 246), Playoff-Wochen, Warnungen schon vor dem Anlegen (`veto_notes`: Veto-Vorlage passt nicht zum Best of, `fits_problem`), `too_few_hint`, `stamp`, vorhandene Staffeln; an der Antwort `started` (Nr. 249) |
| `POST …/postseason/playoffs` bzw. `…/postseason/relegation` mit `{division_id, stamp, confirm}` | `season`, nicht befangen | legt die Staffel an. Veralteter `stamp` → 409; ohne `confirm` 422; zweiter Aufruf antwortet mit der vorhandenen Staffel (einmalig je Liga N durch den eindeutigen Index `league_staffel`) |
| `POST …/postseason/{tid}/reseed` mit `{stamp, confirm, reason}` | `season`, nicht befangen | Setzliste neu aus dem geltenden Endstand - nach einer Korrektur oder wenn ein Team ausgeschieden ist (Nachrücken, Nr. 217). Nur solange kein Playoff-Spiel gespielt ist (kampflos nach einem Austritt zählt nicht), sonst 409. Die Reihenfolge der Staffeln bleibt, solange dieselben Staffelsieger gleich stehen; sonst wird mit Grund neu gelost (Nr. 225) |
| `PUT /api/admin/leagues/seasons/{id}/postseason`, `PUT /api/admin/leagues/divisions/{id}/postseason` | `season` | die Einstellungen der Season bzw. die Abweichung einer Liga N (leerer Körper `{}`: wie die Season). Antwort `{ok, settings, warnings}` - `warnings` sind Hinweise, die das Speichern nicht aufhalten (zu wenige Playoff-Teams). 422 mit Klartext (auch die Sperre ab dem Season-Start, Nr. 249), 409 bei der Sperre nach Nr. 228 |
| `GET /api/leagues/{liga}/{season}` (vorhanden) | öffentlich, nur bei sichtbarer Season | je Liga N neu `postseason`: die Playoff- und die Relegations-Staffel (`tournament_id`, `slug`, `kind`, `label`, `closed`) - nur was angelegt ist und was die Person auch als Turnier sähe. `staffeln` trägt weiter nur die Tabellen. Den Baum der Playoffs liefert die vorhandene Turnier-Antwort `GET /api/tournaments/{id}/bracket`. Die Relegation trägt ihre Paarungen selbst: `pairs: [{pair, decided, void, match_id, scheduled_at, upper: {display_name, division_label, score, won}, lower: {…}}]` - `upper` ist das Team der oberen Liga N (Heim), Setzplätze gibt es dort nicht; `void` heißt „nicht gespielt, beide bleiben“. Dieselbe Trennung in der Verwaltung (`GET /api/admin/leagues/seasons/{id}`); in beiden Antworten **fehlt** `postseason`, solange es keine solche Staffel gibt (nie eine leere Liste) |

#### Ablauf

1. **Vor dem Season-Start:** Leitung stellt `postseason` ein (Season, Abweichungen je Liga N) und veröffentlicht das Regelwerk mit Anlage F
   (Nr. 216). „Was fehlt noch?“ warnt, solange das fehlt.
2. **Reguläre Season:** Die Tabelle zeigt das Kennzeichen „Playoff-Platz“ (live gerechnet wie `zone`); die Zonen bleiben.
3. **Abschluss der regulären Staffeln** (F.1, unverändert im Ablauf): zusätzlicher Gleichstand `kind: "playoff"` in
   `league_ties.classify_ties` an der Playoff-Grenze sperrt wie `zone_tie`. Bei `champion_source: "playoffs"` schließen die Staffeln der
   obersten Liga N mit `champion_place: false`, ohne Meister-Eintrag und ohne die Sperrgründe `champion_tie`/`no_champion`.
4. **Vorschau und Anlegen** per Knopf (oben). Das Anlegen nutzt den Weg einer Staffel (`league_service`, neben `_create_staffel`):
   `staffel_fields` der Liga N (Pool und Sperrliste als eigene Version, Regelwerk, Check-in, Proteste, Vorfälle, Erinnerungen, Sichtbarkeit),
   aber `format="single_elim"`, `seeding_mode="manual"`, `bronze_match` aus `third_place`, `best_of` aus der Einstellung,
   `league_context.kind="playoff"`, `start_date` = Playoff-Start. Je qualifiziertem Co-Team eine Anmeldung über `squad_registration` mit
   `seed` und Herkunft; Kader, Spiel-IDs und Sperren gelten weiter, weil sie an der Season hängen. Phase `single_elimination`, gebaut mit
   `build_matches_v2_from_schema`, danach `persist_competition_versions` und `record_build_draws` wie bei Turnieren. Relegation: Phase
   `custom_bracket` aus unabhängigen Duellen (`A=[1,2]`, `B=[3,4]`, …), Setzplatz 1 jedes Duells ist das Team der oberen Liga N.
5. **Spielwochen je Runde** (Nr. 208): Runde N liegt in der N-ten aktiven Playoff-Woche ab `start_date` der Playoff-Staffel (Sperrzeiten
   zählen nicht mit, wie `calendar_week_of`); das Spiel um Platz 3 liegt in der Finalwoche. Standardtermin, Terminregeln (D.1, mit der
   72-h-Regel des Heimteams), Check-in (D.2), Bestätigungs-, Protest- und Einspruchsfristen wie in der Season. Die Relegation ist eine
   Woche und liegt automatisch hinter dem Ende der Playoffs **beider** Liga N des Paares (Nr. 222, 246) - ein Team spielt so nie in
   derselben Woche Playoffs und Relegation. Die Vorschau nennt, hinter wessen Playoffs sie liegt.
6. **Best of je Runde** (Nr. 207): das Spiel bekommt das Best of seiner Runde beim Bau; jede Runde hat ihre Veto-Vorlage aus `by_best_of`.
7. **Veto** (Nr. 209): Team A ist bei `home: "better_seed"` die Seite mit dem kleineren `seed`, in jeder Runde - auch ab Runde 2, wo heute
   die Baumposition (`slots[0]`) entscheidet; bei `draw` wie heute einmal gelost. Keine Seitenwahl. Eine Vorlage der Playoff-Staffel darf
   keinen Schritt `preset` enthalten (422 beim Speichern), das Spiel braucht darum keine Spielwoche für das Veto. Passt eine Vorlage nicht
   zum Best of, warnt die Vorschau vorher (`fits_problem`, Nr. 200) - ein still übersprungenes Veto darf es in den Playoffs nicht geben.
8. **Nichtantritt** (Nr. 217): Kampflos über den vorhandenen Weg, der Gegner kommt weiter (`resolve_walkovers`). „Beide nicht erschienen“
   wirkt in einer Playoff- oder Relegations-Staffel **nicht** über die Tabelle (`league_table.double_no_show_fields`), sondern: erstes Mal
   → neuer Termin durch die Leitung, `no_show_retry` am Spiel, und für beide Seiten ein Eintrag „nicht erschienen“ wie in der regulären
   Saison (Nr. 245, `record_walkover_incident`). Zurücknehmen mit Grund über denselben Weg wie in der Tabelle
   (`DELETE …/staffeln/{tid}/matches/{mid}/double-no-show`, Antwort `no_show_step: "undo"`): Neuansetzung und beide Einträge fallen weg.
   Den Termin fasst das Zurücknehmen nicht an: Ein inzwischen gesetzter neuer Termin bleibt stehen (`previous_at` dient nur dem Protokoll).
   Zweites Mal → beide scheiden aus, der nächste Gegner kommt kampflos weiter; das lässt sich nicht zurücknehmen (409).
   Im Finale bleibt der Titel unvergeben (Endstand ohne Platz 1 und 2, `champion: null`). Relegation: unteres Team fehlt → `stay` für beide;
   oberes fehlt → unteres `up`, oberes `down`; beide fehlen → `stay` für beide. Scheidet ein Team vor dem ersten gespielten
   Playoff-Spiel aus, rückt der Nächste derselben Staffel nach (`reseed`: die Setzliste lässt das Team aus, der Nächste übernimmt
   dessen Platz in der Platzgruppe), später gilt kampflos über den vorhandenen Weg des Ausscheidens (`tournament_events`).
9. **Sperren** (Nr. 217, 223, E.3): Bei einer „Sperre nach Spielen“ zählt jedes gewertete Pflichtspiel des Co-Teams - Tabelle, Playoff
   oder Relegation -, auch wenn Playoff- und Relegations-Anmeldung eine neue `registration_id` haben (siehe V2 unten). Eine Sperre vom
   letzten Spieltag wirkt in Playoffs und Relegation weiter. Gezählt wird über die Herkunft **in beide Richtungen**: Auch eine Sperre,
   die erst in den Playoffs verhängt wird, zählt das Relegationsspiel desselben Co-Teams mit (`league_sanction_bans`).
10. **Abschluss der Playoff- und Relegations-Staffel**, dann die Season (unten).

#### Abschluss, Meister, Platz 3

- **Abschluss der Playoff-Staffel** nutzt `league_final.close`/`reopen` unverändert im Ablauf (Sperrgründe, zweite Person beim Wiederöffnen,
  Schreibsperre, Fassungen). Anders sind nur die Zeilen: statt `_standing_rows` die Plätze aus dem Baum
  (`competition_standings.placement_rows_for_structure`): 1 Sieger, 2 Finalist, 3 Sieger des Spiels um Platz 3 bzw. beide
  Halbfinal-Verlierer geteilt (Nr. 210), 4 Verlierer des Spiels um Platz 3, dann je Runde geteilt (5 für die Viertelfinal-Verlierer usw.).
  Wer nach dem zweiten „beide nicht erschienen“ ausscheidet, steht **einen Platz hinter den Verlierern seiner Runde, die gespielt
  haben** (Nr. 250, eine Regel für alle Runden): im Halbfinale Platz 4 - mit und ohne Spiel um Platz 3 -, im Viertelfinale Platz 6
  (`2^(Runden bis zum Finale) + 2`). Die Zeile trägt kein `exit`: Sie bleiben Teilnehmer. Nur im Finale gibt es dafür keinen Platz.
  Fassung mit `kind: "playoff"`. `champion_tie`, `zone_tie` und `no_champion` entfallen dort (ein unvergebener Titel nach Nr. 217 sperrt
  nicht); alle anderen Sperrgründe gelten.
- **Meister** (Nr. 211): `champion_source` fehlt oder `table` → wie heute (F.1). `playoffs` → `league_final.record_champion` schreibt den
  Eintrag beim Abschluss der Playoff-Staffel der obersten Liga N (`league.staffel` leer, `title: "Meister"`, `final_table_id`, `version`,
  dazu `final_match_id`). Wiederöffnen lässt ihn ruhen wie heute, ein neuer Abschluss mit anderem Sieger wechselt das Team - **nie zwei
  Meister**. In unteren Liga N heißt der Playoff-Sieger „Playoff-Sieger“, nicht Meister. Spielt die oberste Liga N keine Playoffs,
  gilt Nr. 251 (oben „Meister ohne Playoffs“).
- **Halb angelegte Staffel:** Bricht das Anlegen ab, bevor Phase und Baum stehen, gilt die Staffel als **unfertig** (kein Dokument in
  `tournament_stages`). Die Vorschau zeigt sie nicht als vorhanden, der nächste Aufruf räumt sie weg und baut neu - er antwortet nie
  mit der halben Staffel als „gab es schon“.
- **Endstand der Playoff-Staffel ist keine Tabelle.** Er steht mit `kind` in `league_final_tables` und wird nur dort gelesen, wo er
  ausdrücklich gemeint ist (Meister, Playoff-Belohnungen, Playoff-Zusatzpunkte, Historie „Playoffs: Halbfinale“). Alle Leser einer Season
  filtern sonst mit `REGULAR_ONLY` bzw. `kind: None`:

| Leser | Heute | Vertrag |
| --- | --- | --- |
| `league_final.season_staffeln`, `all_closed` | jede Staffel mit `league_context` zählt gleich | zählt Playoff- und Relegations-Staffeln beim „Season abgeschlossen“ mit; sind sie eingeschaltet, aber noch nicht angelegt, bleibt die Season „läuft“ - außer die Liga N stellt keine zwei Playoff-Teams (oben „Zu wenige Playoff-Teams“): Dann wartet die Season nicht |
| `league_successor.plan` (`_zone_map`, Quellen) | alle Endstände der Season | nur reguläre; Relegation als Überlagerung (unten) |
| `league_overall._sources`, `_periods_with`, `open_staffeln` | alle Endstände bzw. Staffeln | Punkte nur aus regulären; Playoff-Fassung nur für Meister-Bonus und `playoff_points`; `open_staffeln` wartet auch auf Playoff-Staffeln |
| `league_history._rows` | je Fassung eine Zeile „Platz x von y“ | nur reguläre als Zeile; die Playoff-Fassung ergänzt die Zeile desselben Co-Teams („Playoffs: Halbfinale“, „Meister“) |
| `league_readiness.season_readiness` | Runden und Wochen aller Staffeln | Rundenprüfung nur regulär; Playoff-Wochen eigene Prüfung |
| `profile_references._tournament_rank_for_user` | Platz aus dem Endstand | nur reguläre |
| `league_rewards` (`grant`, `tv_podium`) | Endstand einer Staffel | regulär mit der Zusammenstellung der Season/Liga N, Playoff-Fassung nur mit `playoffs.rewards`; Relegation nie |
| `league_rank_banner._staffeln` | alle Staffeln der Season (Platz und Bilanz des Co-Teams) | Platz und Bilanz nur aus der regulären Staffel; das Playoff-Ergebnis höchstens als Zusatz (Paket G) |
| übrige Abfragen über `league_context.season_id` (rund 30 Dateien in `services/` und `routes/`, u. a. `league_applications`, `league_late_entry`, `squad_registration`, `league_veto_fit`, `league_veto_sweep`, `league_desk`, `daily_center`) | alle Staffeln | je Abfrage eingeordnet: „alle Arten“ (Leitstand, Aufgaben, Erinnerungen, Spielbetrieb) oder „nur regulär“ (Zuteilen, Nachmeldung, Vorlagen übertragen) |

  Ein **Wächter-Test** (Paket B) verlangt, dass jede Abfrage über `league_context.season_id` und jede über `league_final_tables`
  eingeordnet ist - eine neue Abfrage ohne Einordnung lässt die CI rot werden.

#### Relegation und Folge-Season

- **Paarungen** wie oben (Nr. 212); je Paarung ein Spiel, Heimteam und Team A ist das Team der oberen Liga N.
- **Endstand** der Relegations-Staffel: Fassung mit `kind: "relegation"`, `rows` je Paarung zwei Zeilen mit Ergebnis (kein `rank`),
  `outcome` je Co-Team. Sieger aus der unteren Liga N → `up`, Verlierer aus der oberen → `down`, alle anderen Relegations-Teams `stay`.
- **Wirkung** (Nr. 213): `league_successor.plan` liest weiter nur reguläre Endstände und überlagert dann das `outcome` der abgeschlossenen
  Relegation: `up` −1 Stufe, `down` +1 Stufe, `stay` 0. `MOVES` und `_zone_map` bleiben unverändert. `carry_over.via: "relegation"` für die
  Texte („Aufstieg über die Relegation“). Der Fingerabdruck `stamp` schließt die Relegations-Fassungen ein, damit „Übernahme neu berechnen“
  (Nr. 162) eine korrigierte Relegation nachzieht. Der Vorgänger bleibt unverändert (F.2).
- **Relegation eingeschaltet, aber nicht abgeschlossen** (oder nicht angelegt) → `problems` in der Vorschau („Relegation ist noch nicht
  abgeschlossen“), Anlegen der neuen Season 409.
- **Ohne eingeschaltete Relegation** bleiben die Relegationszonen farbig ohne Wirkung (F.2, „Relegation (Entscheidung im Paket)“).

**Reihenfolge der Abschlüsse:**

1. alle regulären Staffeln einer Liga N (F.1);
2. Anlegen der Playoff-Staffel dieser Liga N; Anlegen einer Relegation, sobald die regulären Staffeln **beider** Liga N des Paares
   abgeschlossen sind;
3. Abschluss der Playoff- und der Relegations-Staffeln, unabhängig voneinander;
4. Season `completed`, wenn alle Staffeln aller Arten abgeschlossen sind (`all_closed`), `closed_at` an der Season;
5. Gesamtwertung (F.5) kann abschließen, wenn auch die Playoff-Staffeln der Season abgeschlossen sind;
6. neue Season (F.2) mit der Relegation als Überlagerung.

Wiederöffnen einer regulären Staffel bleibt möglich, nach den Regeln aus F.1 (Nr. 155: Grund, zweite Person) - der Endstand selbst bleibt
fest, Playoffs und Relegation schreiben nie in ihn zurück. Laufen ihre Playoffs schon, spielen sie mit der Setzliste ihres Schnappschusses
weiter; weicht die Setzliste nach dem neuen Abschluss ab (`stale`), zeigt das Cockpit das mit dem Hinweis, dass nur „Setzliste neu
berechnen“ (vor dem ersten gespielten Spiel) sie ändert. Ob das Wiederöffnen nach dem ersten gespielten Playoff- oder Relegationsspiel
stattdessen gesperrt ist, sagt die Einstellung `reopen_guard` (Vorgabe `hint`, also der Hinweis - bestätigt mit Nr. 247). Was ab dem
Season-Start feststeht (Nr. 249), bleibt auch nach einem Wiederöffnen fest.
Solange eine reguläre Staffel der Liga N offen ist, gibt es keine neue Setzliste (Voraussetzung in der Vorschau).
Die Playoff- und die Relegations-Staffel selbst schließen und öffnen wie jede Staffel.

#### Belohnungen und Gesamtwertung

- **Belohnungen** (Nr. 214): Vergabe beim Abschluss der Playoff-Staffel über `league_rewards.grant` (arbeitet auf `rows[].rank` und ist damit
  für den Playoff-Endstand nutzbar), Quelle der Zusammenstellung ist `postseason.playoffs.rewards` der Liga N bzw. Season. „Alle
  Playoff-Teilnehmer“ sind alle Zeilen der Playoff-Fassung ohne `exit`. Ein geteilter Platz 3 zählt für beide (F.4). Spieler mit Einsatz wie
  F.4, gezählt in den Playoff-Spielen. Die Staffel-Belohnungen am Tabellenplatz bleiben unberührt. Relegation vergibt nichts.
- **Gesamtwertung** (Nr. 215): Punkte nach F.5 aus dem Staffelplatz. `champion_bonus` geht bei `champion_source: "playoffs"` in der
  obersten Liga N an den Playoff-Sieger (nicht an die Staffelsieger); `playoff_points` (Vorgabe leer) gibt Zusatzpunkte je Playoff-Platz in
  jeder Liga N mit Playoffs, ein geteilter Platz bekommt sie für jeden. In einer Liga N ohne Playoffs bleibt Nr. 174 (Bonus an Platz 1 der
  Staffel). Die Spielerwertung folgt dem Co-Team wie bisher.

#### Regelwerk-Anlage F

Neuer Baustein `[[baustein:postseason]]` „Playoffs und Relegation“ in `league_rule_facts` (Register `league_rule_blocks.BLOCKS`), eingefroren
wie die anderen Bausteine (#2269): `{playoffs: [{division_label, enabled, per_staffel, format, seeding, best_of, best_of_rounds, third_place,
home, start}], relegation: [{upper_label, lower_label, enabled, best_of, start}], champion_source}`. Darstellung als eigene Anlage F: Teilnehmer,
Setzung mit Gleichstandsregel, Best of je Runde, Zeitplan, Heimrecht und Veto ohne Vorgabe der Woche, Platz 3, Meister, Nichtantritt,
Relegation mit Wirkung. Variablen `postseason.playoffs`, `postseason.places`, `postseason.best_of`, `postseason.third_place`,
`postseason.home`, `postseason.start`, `postseason.champion`, `postseason.relegation` (ohne Einstellung „(nicht festgelegt)“).

- § 2.3: Wirksam nur, wenn die Fassung mit dem Baustein **vor dem Season-Start** veröffentlicht ist. `season_readiness` warnt bei
  eingeschalteten Playoffs oder Relegation ohne veröffentlichten Baustein.
- Ändert sich nach dem Start etwas Sportliches (Plätze, Format, Best of, Heimrecht, Meister, Relegation), entsteht der Vorschlag wie bei
  #2269 mit vorbelegtem „neu zustimmen“ (`requires_consent`).

#### Rechte

| Aktion | Recht |
| --- | --- |
| Einstellungen `postseason` an Season und Liga N, `playoff_points` | `season` (wie Zonen und Belohnungen); lesen jede Zuständigkeit |
| Vorschau | jede Zuständigkeit der Liga |
| Playoff- bzw. Relegations-Staffel anlegen, Setzliste neu berechnen (auch zum Nachrücken) | `season`; wer zu einem Team der Liga N gehört (bei der Relegation: einer der beiden Liga N), nicht (Befangenheit wie beim Abschluss, 403; Superadmin als Notausnahme mit Grund, `league.conflict.override`) |
| Spielbetrieb, Ergebnis, „neu ansetzen“, Proteste, Strafen, Abschluss, Wiederöffnen | wie jede Staffel (B.1, F.1) |
| Bereich `leagues` | darf alles wie bisher |

Protokoll: `league.postseason.settings`, `league.postseason.create`, `league.postseason.reseed`, dazu `league.postseason.no_show` für
„beide nicht erschienen“ in einer Playoff- oder Relegations-Staffel. Neue Endpunkte
werden in `PUBLIC_ROUTE_INVENTORY` und im Capability-Inventar eingeordnet.

#### Gesamtpaket

| Fläche | Was sich ändert | Paket |
| --- | --- | --- |
| Verwaltung Season | Einstellungen Playoffs, Relegation, Meister; Vorschau mit Setzliste und Paarungen; Anlegen; Stand im Reiter „Abschluss“. Ort (eigener Reiter, z. B. „Endrunde“, nach „Reiter statt langer Seiten“) entscheidet die Gestaltung vor Paket C | B, C |
| Verwaltung Staffel-Seite (#2262) | Playoff-Staffel zeigt den Baum statt der Tabelle, Reiter „Tabelle“ entfällt dort; Relegation zeigt Paarungen | C, E |
| Web: öffentliche Season-Seite | Abschnitt „Playoffs“ mit Baum (`BracketTree`), Meister aus dem Finale; Abschnitt „Relegation“ mit Paarungen und Ergebnis | D, E |
| Web: Staffel-Seite | Kennzeichen „Playoff-Platz“ an der Tabelle samt Legende; „Staffelsieger“ statt „Meister“ bei Meister aus Playoffs (`StaffelPanel.jsx`) | B, D |
| Team- und Spielerprofil | Season-Historie mit „Playoffs: Halbfinale“ bzw. „Meister“; Meister-Auszeichnung nur für den Playoff-Sieger; Rankingbanner mit Platz aus der regulären Staffel | G |
| TV | Baum über die vorhandene Baum-Ansicht (`TvBracketStage.jsx`); Feld `playoff` in `tv_display.STANDING_FIELDS`; Sieger-Moment für den Playoff-Meister (#2410) | D |
| App (#2173) | Die Playoff-Staffel ist ein gewöhnliches K.-o.-Turnier und erscheint ohne neuen Build als Baum; die Bezeichnung kommt fertig vom Server. Für die Liste in #2173: Bezeichnung „Playoffs“/„Relegation“, Kennzeichen in der Tabelle, Abschnitt in der Season-Karte. `mobile/` wird in #2404 nicht angefasst | G (Liste) |
| Druck | Ergebnis-PDF: Kennzeichen in der Tabelle (`pdf_service._ZONE_COLORS`), Playoff-Staffel mit Baum bzw. Platzliste, Relegation mit Paarungen | D, E |
| Mail, Glocke, Push | „Für die Playoffs qualifiziert“, „Relegation: ihr spielt gegen …“, Abschluss mit Meister; `dedupe_key` nach dem Muster von F.1/F.2 | G |
| Discord | nur Meldungen im Liga-Kanal (Nr. 34), wenn die Season sie eingeschaltet hat | G |
| Regelwerk | Baustein und Variablen `postseason.*`, Anlage F | F |
| Handbuch | [handbuch/liga.md](handbuch/liga.md) (Leitung: einstellen, Vorschau, anlegen, abschließen), [handbuch/liga-captains.md](handbuch/liga-captains.md) (Teams: Qualifikation, Termine, Veto, Relegation), mit Bildern | G |

#### Stellen, die eine Playoff-Staffel heute stören

Aus dem Entwurf (H1-H6 verhindern oder verfälschen heute aktiv, H7 und H8 sind Folgestellen), alle ohne Migration lösbar und hinter
`league_context.kind` (ohne Feld unverändert):

| # | Hürde | Fundstelle | Lösung | Paket |
| --- | --- | --- | --- | --- |
| H1 | Ein Co-Team je Season nur in einer Staffel (eindeutiger Index auf `league_squad_key` = `<season>:<co-team>`) - ein Playoff-Team ließe sich gar nicht zuteilen | `squad_registration.league_squad_key`, `_squads_in_staffeln`, `_staffel_state`; Index in `database.py` | `league_squad_key()` liefert für Playoff- und Relegations-Staffeln **keinen** Schlüssel; `_squads_in_staffeln` zählt nur reguläre. Doppelte Zuteilung im selben Turnier verhindert weiter `identity_key` | B (Lesen), C (Anlegen) |
| H2 | Doppel-Einsatz vergleicht die Spieltag-Nummer über alle Staffeln der Season; im K.-o. ist das die Rundennummer - wer an Spieltag 1 spielte, würde in Playoff-Runde 1 abgelehnt | `league_games.check_double_use`, `matchday_schedule.matchday_number_of` | Vergleich nur unter Staffeln derselben Art; innerhalb einer Art unverändert | C |
| H3 | Spielwochen nur für Liga, Jeder gegen jeden und Gruppen; K.-o. hat keine - kein Standardtermin, keine Spielwochen-Frist | `matchday_schedule.MATCHDAY_FORMATS`, `plays_in_matchdays`; Nutzer `match_deadlines`, `match_routes` | `plays_in_matchdays` gilt auch für eine Staffel mit `kind` (Runde N = N-te Playoff-Woche ab ihrem `start_date`) | C |
| H4 | Veto: Team A ist `slots[0]`; „Vorgabe der Woche“ liest die Spielwoche aus der Rundennummer; eine Vorlage, die nicht zum Best of passt, überspringt das Veto still | `league_veto.ensure_started`, `week_of`, `league_veto_rules.fits_problem` | Team A/Heim = kleinerer `seed` bei `better_seed`; kein Schritt `preset` in Playoff-Vorlagen; `by_best_of` je Best of; Prüfung beim Anlegen und in der Vorschau | C, C2 |
| H5 | „Beide nicht erschienen“ setzt in jeder Liga-Staffel beide auf Rang 2 - im K.-o. käme niemand weiter, der Baum bliebe stehen | `league_table.double_no_show_fields`, `check_double_no_show` | eigener Weg „neu ansetzen“ (`no_show_retry`) bzw. „beide scheiden aus“, dann greift `resolve_walkovers` | C |
| H6 | Alle Leser der Season nehmen jede Staffel bzw. jeden Endstand als Tabelle - Playoff-Endstand zählte in der Gesamtwertung, stünde in der Historie als „Platz 1 von 4“, käme als zweite Quelle in die Folge-Season | Tabelle der Leser oben | `REGULAR_ONLY` bzw. `kind: None` je Leser, Wächter-Test | B |
| H7 | Die Bezeichnung „Staffel X“ wird an vielen Stellen selbst gebaut (rund 11 im Server, 26 im Web, 3 in der App) - eine Playoff-Staffel hieße „Liga · Staffel PO“ | u. a. `league_scope.league_label`, `league_service`, `league_overall` | alle lesen `staffel_label()`, der Server liefert das Wort mit | B |
| H8 | In einer Staffel sind `format`, `seeding_mode`, `bronze_match` gesperrt | `staffel_guard` | gewollt für die Verwaltung; das Anlegen der Playoff-Staffel schreibt direkt (wie `sync_staffel`) | C |

**Zusätzlich gefunden beim Vertrag (A):**

| # | Stelle | Folge ohne Anpassung | Lösung | Paket |
| --- | --- | --- | --- | --- |
| V1 | Season-Ende ist ohne Abschluss das Ende der letzten regulären Spielwoche (`league_calendar.season_end_at`, genutzt von `match_proof_retention.season_end` und den Spielsperren, Nr. 101) | Spielsperren und die Frist der Nachweise endeten vor den Playoffs | Ende der Season schließt die Playoff- und Relegations-Wochen ein, solange sie eingeschaltet sind | C |
| V2 | „Sperre nach Spielen“ zählt die Spiele **der Anmeldung** (`league_sanction_bans.frame_for`, `registration_id`) | in der Playoff-Staffel (neue Anmeldung) zählte kein Spiel, die Sperre liefe ins Leere bzw. endete mit der Season | Zählung über die Herkunft (`postseason.from_registration_id`) fortsetzen, in beide Richtungen: gewertete Spiele der regulären, der Playoff- und der Relegations-Anmeldung desselben Co-Teams (Nr. 223), gleich an welcher der drei Anmeldungen die Sperre hängt | C, E |
| V3 | „Vorgaben auf Staffeln übertragen“ (`sync_staffel`, `SYNC_GROUPS`) und das Übertragen einer Veto-Vorlage (`league_veto_fit`, `league_veto_sweep`) gehen an alle Staffeln der Season | Format, Best of, Kalender oder Veto-Vorlage der Playoff-Staffel würden überschrieben | an Playoff- und Relegations-Staffeln nur Gruppen, die dort gelten (Check-in, Proteste, Vorfälle, Erinnerungen); nie Format, Best of, Kalender, Veto-Vorlage | B |
| V4 | Setzung „über Kreuz“ mit eigener Reihung jeder Platzgruppe | ergäbe A1-A2 statt A1-B2 | Reihenfolge der Staffeln einmal aus den Staffelsiegern (Abschnitt „Setzliste“) | B |

#### Schnittstelle zu #1623/#1627 (paralleler Bau)

Parallel entsteht das Los auf mehrere Staffeln sowie Zielregel und Platzprüfung beim Auf-/Abstieg (Branch `feat/liga-mehrere-staffeln`). Dieser
Vertrag setzt **nur** auf den Endstand (`league_final_tables`, geltende Fassungen: `rows`, `rank`, `zone`, `exit`, `sides`) auf, nicht auf
dessen neue Bausteine. Berührungspunkte, die das später gemergte Paket nachzieht:

| Punkt | Vertrag |
| --- | --- |
| Staffeln einer Liga N anlegen und auslosen | Das Los verteilt nur auf reguläre Staffeln; `PO`/`REL` sind nie Ziel und zählen bei der nächsten freien Staffel-Kennung nicht mit |
| `league_squad_key`, `_squads_in_staffeln`, Platzzählung (`seat_stats`) | Was #1623 dort ändert, gilt nur für reguläre Staffeln (H1) |
| Zielregel und Platzprüfung in `league_successor` | Die Relegation (`outcome`) überlagert die Bewegung **vor** Zielregel und Platzprüfung; Relegations-Sieger zählen dort als Aufsteiger, Verlierer als Absteiger |
| Fingerabdruck `stamp` der Übernahme | schließt die Relegations-Fassungen ein; ändert #1627 seine Bauart, zieht Paket E nach |
| Zahl der Staffeln je Liga N | Setzliste und „Relegation geht auf“ rechnen mit den tatsächlichen regulären Staffeln der Season (Vorschau), die Einstellung prüft nur gegen die Vorgaben |
| neue Felder am Endstand | die Setzliste liest nur die oben genannten Felder und ignoriert weitere |
| Vergleich über Staffeln hinweg (Nr. 224) | #1623/#1627 baut die Vergleichsrechnung für Plätze verschiedener Staffeln („beste Zweite“): Punkte je Spiel, Map-Differenz je Spiel, Entscheid der Leitung, ohne Los. Das Setzlisten-Modul (Paket B) baut **keine eigene** Rechnung, sondern ruft diese auf und hängt nur das Los als letzten Schritt an (Nr. 221). Ist #1627 noch nicht auf `main`, wenn Paket B beginnt, wartet B darauf oder übernimmt die Rechnung als gemeinsamen Baustein, den #1627 dann mitbenutzt - nie zwei Rechnungen |

#### Pakete

Nacheinander mergebar; nach jedem Paket verhält sich eine Season ohne `postseason` exakt wie vorher. Reihenfolge: A → B → C (→ C2) → D, dann E
und F unabhängig voneinander, G zuletzt. B trägt das größte Regressionsrisiko, obwohl es nichts Sichtbares bringt.

| Paket | Inhalt | Abnahme |
| --- | --- | --- |
| **A Vertrag** | dieser Abschnitt, Feature-Matrix | Fabian gibt den Vertrag frei; Doku-Prüfung grün |
| **B Daten und Setzliste** | `league_context.kind`, `staffel_kind`/`REGULAR_ONLY`/`staffel_label`, alle Leser aus H6 und H7 umgestellt, Wächter-Test; Einstellungen `postseason` an Season und Liga N mit Prüfungen; Setzlisten-Modul; Vorschau-Endpunkt (nur lesen); Kennzeichen `playoff` an der Tabelle; V3, V4; Vergleich über Staffeln aus #1627 mitbenutzen (Nr. 224) | Ohne Einstellung ist jede Antwort bytegleich zu vorher (Regressionstest). Vorschau zeigt die richtige Setzliste für eine bis vier Staffeln und ein bis vier Plätze je Staffel, mit Gleichstand, Ausgeschiedenen und ungerader Zahl (Freilos); bei zwei und mehr Staffeln keine staffelgleiche Paarung in Runde 1 (ab drei Staffeln durch Tauschen) |
| **C Ablauf Playoffs** | Staffel anlegen, neu setzen, nachrücken; K.-o.-Baum; H1-H5, H8, V1, V2; Spielwochen je Runde, Heimrecht, Veto ohne Vorgabe, Kampflos-Regeln; Verwaltung | Lokaler Durchlauf mit echtem MongoDB: Tabelle → Playoff-Staffel → Check-in, Veto, Melden bis ins Finale; Kampflos und „beide nicht erschienen“ (neu ansetzen, dann beide raus); Sperre vom letzten Spieltag wirkt in Runde 1 und zählt Playoff-Spiele mit (Nr. 223); Browser bei 390 und 1440 px |
| **C2 Best of je Runde** | `best_of_rounds`, Veto-Vorlage je Best of (`by_best_of`) | Finale Best of 7 mit eigenem Veto neben Halbfinale Best of 5 |
| **D Abschluss und Meister** | Abschluss der Playoff-Staffel, `champion_source`, Meister-Eintrag aus dem Finale, Season-Abschluss, Playoff-Belohnungen, öffentliche Season-Seite, TV, PDF | Zwei Staffeln oben, ein Meister. Wiederöffnen und neuer Abschluss mit anderem Sieger: nie zwei Meister, Belohnungen ziehen nach; Platz 3 geteilt und mit Spiel |
| **E Relegation** | Relegations-Staffel, Paarungen, Prüfung „geht auf“, Wirkung in `league_successor` samt „neu berechnen“, Texte | Sieger der Relegation steht in der neuen Season oben, Verlierer unten; Korrektur vor dem Start zieht nach; alle drei Nichtantritt-Fälle; Relegation liegt hinter den Playoffs beider Liga N (Nr. 222, 246), Relegationsspiele zählen für Sperren (Nr. 223); ohne Relegation alles wie heute |
| **F Gesamtwertung und Regelwerk** | Meister-Bonus und `playoff_points` (F.5), Baustein „Playoffs und Relegation“ (Anlage F), „Was fehlt noch?“ | Gesamtwertung mit und ohne Playoffs nachgerechnet; Regelwerk zeigt die Einstellungen; eine Änderung nach dem Start schlägt eine neue Fassung mit Zustimmung vor |
| **G Flächen** | Profil und Teamseite (Historie, Rankingbanner), Mail/Glocke/Discord, Handbuch, Liste für die App in #2173 | Tabelle „Gesamtpaket“ abgehakt oder als „nicht erfasst“ benannt |
| **H Folgepakete** | Doppel-K.-o., Wildcards, Finaltag, Hin- und Rückspiel, Relegationsrunde bei ungleichen Zahlen | je eigenes Issue |

#### Darf nicht kaputtgehen

Jedes Paket prüft das per Regressionstest (zusätzlich zur Liste „Darf nicht beschädigt werden“ in Abschnitt 12):

- **Seasons ohne `postseason`** und abgeschlossene Seasons von heute (ohne `kind`, ohne `postseason`): reguläre Staffeln, Meister aus der
  Tabelle, Relegation farbig ohne Wirkung - Test mit Altdaten ohne die Felder, Antworten bytegleich.
- **Kein Leser aus H6 übersehen:** je Leser ein Test „Season mit Playoff-Staffel liefert dasselbe wie ohne“, dazu der Wächter-Test.
- **`league_squad_key`:** Ein Co-Team landet nie in zwei **regulären** Staffeln; der Test für gleichzeitiges Zuteilen bleibt grün.
- **Doppel-Einsatz:** Innerhalb einer Staffel-Art unverändert streng; nur der Vergleich über Arten hinweg fällt weg.
- **Fristen von Turnieren:** `plays_in_matchdays` ändert sich nur mit `league_context.kind`; K.-o.-Turniere ohne Liga bleiben unverändert.
- **Veto:** nie still übersprungen in Playoffs (Nr. 200); reguläre Staffeln behalten Vorlage und Vorgabe der Woche.
- **Meister:** nie zwei, nie doppelt aus Tabelle und Playoffs; Test „nie zwei Meister“ aus F.1 um die Playoff-Fälle erweitert.
- **Folge-Season:** ohne Relegation dieselbe Übernahme wie heute; „Übernahme neu berechnen“ greift nach korrigierter Relegation.
- **Gesamtwertung und Historie:** Playoff-Endstand zählt nie als weitere Staffel.
- **Turnierkern und andere Formate** (`custom_bracket`, Einfach- und Doppel-K.-o. in Turnieren), `league_scope`, `staffel_guard`: keine
  Änderung am Kern nötig, Änderungen nur hinter `league_context.kind`.
- **Alte App-Builds:** Die Playoff-Staffel ist ein gewöhnliches K.-o.-Turnier, die Bezeichnung kommt fertig vom Server.
- **Regelwerk:** Eine veröffentlichte Fassung ändert sich nie still (#2269); Playoffs in laufender Season nur mit neuer Fassung.

#### Migration

Keine. Alle neuen Felder sind optional, „fehlt“ heißt überall „wie heute“. Die vorhandenen Indizes passen: `league_staffel` (eindeutig je
Liga N und Staffel-Kennung, also je Liga N höchstens eine `PO` und eine `REL`), `league_squad_key` (dünn besetzt, Playoff-Anmeldungen tragen
ihn nicht), `league_final_active` (höchstens eine aktive Fassung je Turnier, gilt auch für diese Staffeln). Keine neue Sammlung. Ein
ausdrückliches `kind: "regular"` an alten Staffeln wäre eine Migration und ist nicht vorgesehen. Paket D ändert bei „Meister aus Playoffs“ das
öffentliche Wort an der Staffel-Tabelle („Staffelsieger“) - nur in Seasons, die die Leitung umstellt.

#### Offene Punkte

1. **Gestaltung** (vor Paket C): Ort der Einstellungen und der Vorschau in der Season-Verwaltung (eigener Reiter?), Farbe des Kennzeichens
   „Playoff-Platz“ neben Grün/Orange der Zonen, Darstellung auf der öffentlichen Season-Seite.
2. **Heimrecht ab Runde 2** (Anfang Paket C): entweder eine Funktion „Heimseite dieses Spiels“, die Veto, Terminregel und Anzeige lesen
   (sicherer für den Baum, braucht alle Leser von `home_registration_id`), oder beim Einzug in ein Spiel die Plätze so ordnen, dass der besser
   Gesetzte oben steht.
3. **Wiederöffnen einer regulären Staffel nach dem ersten gespielten Playoff-Spiel** - entschieden (Nr. 247): Einstellung
   `reopen_guard` mit der Vorgabe `hint` (Hinweis im Cockpit, die alte Setzliste gilt weiter); `block` sperrt das Wiederöffnen.
4. **Nachrücken vor dem ersten gespielten Playoff-Spiel** - entschieden (Nr. 247): Der Nächste derselben Staffel übernimmt den Platz
   des Ausgeschiedenen in dessen Platzgruppe, die übrigen Setzplätze bleiben. Die Leitung löst es mit „Setzliste neu berechnen“ aus;
   tut sie das nicht, gilt kampflos. Wer einmal herausgefallen ist, bleibt bei jedem weiteren Neuberechnen draußen (`postseason.gone`).
7. **Reihung der Relegationspaarungen unter gleich Platzierten** - entschieden (Nr. 247): wie bei der Setzung - Platz in der Zone,
   dann Punkte je Spiel, Map-Differenz je Spiel, zuletzt das Los beim Anlegen (es entscheidet nur, wer gegen wen spielt, nie über
   Auf- oder Abstieg - Nr. 156 bleibt gewahrt).
8. **Sperren der Einstellungen** - entschieden (Nr. 247, 249): ab dem ersten Abschluss an/aus, Plätze je Staffel, Relegation an/aus und
   „Meister aus“ (Nr. 228); ab dem Season-Start Best of, Spiel um Platz 3 und Heimrecht (Nr. 249). Termine bleiben bis zum Anlegen
   der Staffel änderbar.
9. **Vertragsvorgaben ohne Entscheid** (oben unter den Einstellungen): Grenzen von `per_staffel`, Best of des Spiels um Platz 3 - als
   Vorgaben gebaut, in den Einstellungen sichtbar.
10. **Beidseitig abwesend ausgeschieden** - entschieden (Nr. 250): einen Platz hinter den Verlierern der Runde, die gespielt haben.
11. **Keine Playoffs trotz „Meister aus Playoffs“** - entschieden (Nr. 251): Meister ist das beste verbliebene Team der Tabelle.
5. **Verhältnis zu #1559:** Das Setzlisten-Modul dort als gemeinsamen Baustein eintragen (Hinweis).
6. **Abgrenzung zu #1627 „Startrechte“:** von diesem Vertrag nicht berührt.

Entschieden am 23.11. (vorher offen): Setzung mit einmal gereihten Staffeln (Nr. 221), Relegation automatisch hinter den Playoffs der
unteren Liga N (Nr. 222), Relegationsspiele zählen für Sperren (Nr. 223), Vergleich über Staffeln aus #1627 ohne Los (Nr. 224).
Entschieden am 24.11. nach der Prüfung: Nr. 245 bis 249, nach der Nachprüfung: Nr. 250 und 251, danach Nr. 252 und 253, nach der
Schlussprüfung: Nr. 254 und 255, zuletzt Nr. 256 (Tabelle „Regeln“).

### F.7 Saisonfinale am TV und Liga im Discord (#1641, #1642)

**TV (#1641):** Nach dem Sieger-Moment (#2410) ein Schritt „Auf- und Absteiger je Liga N“ am Turnierbaum-TV, gesteuert von der Leitung.
`services/league_finale.py`:

- `build_pages(divisions, finals)`: je aktiver Liga N (nach Stufe) die Zeilen der geltenden Endstände mit `zone` `promotion` (`up`),
  `relegation` (`down`) und `out` - Relegationsplätze haben keine Wirkung (`league_zones.MOVES`) und fehlen. Ziel ist die benachbarte
  Liga N nach Stufe. Liga N ohne Bewegung fallen weg. Zonen über Staffeln hinweg (#1627, „beste Zweite“) liest `season_finals` mit
  (`zones` in der Projektion, `league_cross_zones.overlay_finals`) - TV, Steuerung und Discord-Saisonende zeigen dieselbe Zone wie
  Tabelle und Folge-Season.
- **Nr. 235 (23.11.):** am TV höchstens `TV_COLUMN_ROWS = 8` Zeilen je Spalte (Aufstieg | Abstieg und Ausscheiden), der Rest als
  `more_up`/`more_down` („und N weitere“ unter der Spalte). Discord bekommt alle Zeilen (`column_max=None`). Die Kopfleiste zeigt im
  Schritt „Saisonfinale“ mit Liga und Season.
- **Nr. 238 (24.11.): Die 8 sind eine Obergrenze.** Das Frontend entscheidet, wie viele Zeilen sicher über die Fußleiste passen:
  `lib/tvFinale.fitFinaleColumns` schätzt je Zeile die Höhe aus den Umbrüchen von Name und Ziel-Liga (`wrapLines`, Namen mit 0,7 em
  je Zeichen, Maße wie tv.css in `FINALE_BOX`) auf der gemessenen Fläche von `.tv-finale__cols` (`useTvArea`, ohne Layout 169 × 61
  Einheiten). Der Rest zählt zu „und N weitere“. Läuft eine Spalte am TV trotzdem über (Layout-Werte, unabhängig von Bewegung),
  kommt sie mit einer Zeile weniger. Namen in `--tv-fs-name`, lange in `--tv-fs-name-min`.
- Stand je Staffel-Turnier `tournaments.tv_finale = {step, division_id, updated_at}` (0 aus, 1..n Seite je Liga N) - bewusst nicht an
  der Season, weil F.2 Season-Felder in die Folge-Season kopiert. Wer geschaltet hat, steht nur im Protokoll `league.season.tv_finale`.
  **Nr. 241:** `division_id` hält jeden TV bei seiner Liga N (`current_step`), auch wenn durch einen späteren Abschluss eine Liga N
  davor dazukommt. Schließt eine Staffel ab, während das Finale läuft, übernimmt sie den zuletzt geschalteten Stand der Season
  (`league_finale.join_running`, Folgeschritt in `league_final.close`).
- `GET|POST /api/admin/leagues/seasons/{id}/tv-finale` (`{action: "next"|"end", from_step?}`): lesen jede Zuständigkeit, schalten
  `matches` (Nr. 233: bleibt bei „Spiele betreuen“). „Weiter“ bleibt auf der letzten Seite stehen. Mit `from_step` (Stand im Fenster
  der Leitung) gibt „Weiter“ 409, wenn sich der Stand geändert hat (neutraler Text „Der Stand hat sich geändert – neu geladen.“);
  das Fenster lädt dann neu und lädt auch von selbst nach (`useLiveRefresh`).
- **Nr. 244 (24.11.): „Ende“ gewinnt immer.** `control` liest Staffeln und Seiten einmal und prüft und schreibt auf genau diesen Stand:
  „Weiter“ schreibt bedingt - nur an Turniere ohne Stand oder mit dem gelesenen `updated_at` (läuft nichts: Schritt 0). „Ende“ schreibt
  immer. Hat dazwischen „Ende“ (oder ein zweites Fenster) geschrieben, ändert „Weiter“ nichts und gibt 409. Die Antwort ist der frisch
  gelesene Stand. Im Finale-Schritt zeigt der TV „THE LION SQUAD · LIGA“ und „Saisonfinale aktuell“.
- Wiederöffnen (`league_final.reopen`, auch die Reparatur eines abgebrochenen Abschlusses) nimmt `tv_finale` an allen Staffeln der
  Season weg (`league_finale.forget`) - danach zeigt der TV den Schritt erst nach dem nächsten „Weiter“. Abschließen räumt einen
  übrig gebliebenen Schritt am Turnier weg und übernimmt dann einen laufenden (Nr. 241). Geschaltet werden alle abgeschlossenen
  Staffeln zugleich; danach je Staffel ein Nachlade-Ereignis (`publish_api_change`), damit die TVs sofort folgen.
- `GET /api/tournaments/{tid}/bracket/display` trägt `league_finale = {step, count, league, season, pages}` - nur bei abgeschlossener
  Staffel, die Gäste sehen (`guest_sees_staffel`, wie `awards._visible`), in einer Season mit `public_season`. Interne und
  Leitungs-Seasons nie, auch nicht mit Anzeige-Schlüssel.
- Frontend: `lib/tvFinale.js`, `components/tv/TvFinaleMovers.jsx` (tv.css „Saisonfinale“), `BracketTVPage` pausiert die
  Wiedergabeliste, solange der Schritt steht. Verwaltung: `SeasonTvFinaleControl` im Reiter „Abschluss“ (`#tv-finale`).

**Discord (#1642):** `services/league_discord.py`, Job `league_discord` (alle 15 Minuten, `_single_replica`).

- Einstellung `league_seasons.discord_digest`: `matchday`, `season_end` (Vorgabe aus), `channel_id` (Pflicht, sobald etwas an ist; kein
  Rückfall), `wait_hours` (48, 0-336), `late` (an), `table_rows` (5, 0-20), `matchday_since` (gesetzt beim Einschalten). Die Folge-Season
  übernimmt sie samt „an“ (F.2, Nr. 236). `GET|PUT /api/admin/leagues/seasons/{id}/discord`: lesen jede Zuständigkeit, ändern `season`;
  Protokoll `league.season.discord_digest`. Verwaltung: `SeasonDiscordPanel` im Reiter „Termine“ (`#discord`).
- **Kanal nur aus der freigegebenen Liste (Nr. 234, 23.11.):** `approved_channels` = die öffentlichen „Kanäle je Zweck“ des Hauptservers
  (`settings.discord.channels`, Ziele `PUBLIC_TARGETS`: community, news, events), Kanal-ID → Zweck. `PUT` mit einem anderen Kanal: 422.
  `GET` liefert nur diese Kanäle (mit `purpose`, Name aus der Kanalliste des Bots), dazu `channel_approved` und `problems`. Der Job
  sendet nur in freigegebene Kanäle; fällt einer heraus, wird nichts belegt.
- **Spieltag fertig** (`matchday_due`): alle Spiele gewertet oder abgesagt (`SETTLED`), sonst mit `late` ab Ende der Spielwoche plus
  `wait_hours` mit „x Spiele offen“; ohne ein Ergebnis nie. Spieltage, deren Meldefrist vor `matchday_since` endete, gehen nicht hinaus;
  ohne Spielwoche (`window_end` fehlt) zählt das letzte Ergebnis (`completed_at`), ohne jede Zeitangabe gilt der Spieltag als alt.
- **Saisonende**: Season `completed` (`league_final._season_follows`), Meister aus den Endständen, Auf- und Absteiger aus `build_pages`,
  Link `/liga/{liga}/{season}`.
- Nur öffentliche Seasons (`public_season`) und Staffeln, die Gäste sehen; Discord bzw. Bot aus: nichts gesendet, nichts belegt.
- **Doppelversand:** `league_discord_posts` mit eindeutigem `dedupe_key` (`matchday:{tid}:{n}`, `season_end:{season_id}`). Vor dem Senden
  belegt der Job den Schlüssel per Upsert; nur wer ihn belegt, sendet. Wiederholt wird nur, wenn sicher nichts hinausging (`retryable`:
  `bot_offline`, `unknown_channel`, `forbidden`, Discord 4xx): `status: failed`, höchstens drei Versuche, frühestens nach 30 Minuten.
  Zeitüberschreitung, Discord 5xx oder ein unbekannter Fehler nach dem Absenden: `status: unclear`, nie wiederholt. Ein Fehler beim
  Aufbau der Meldung (vor dem Senden): `failed` mit `error: build`, sofort aufgegeben. Ein Eintrag `sending` (Lauf abgebrochen) wird
  nie von selbst wiederholt; nach `RETRY_MINUTES` gilt er als unklar. `problems` (Kasten „Meldungen, die du prüfen solltest“) listet
  `unclear`, aufgegebene und hängende Einträge mit `key`. Die Vorprüfung (`blocked`) überspringt gesendete, laufende, unklare,
  verworfene, aufgegebene und noch wartende Einträge, bevor Namen und Tabelle geladen werden.
- **Noch einmal senden (Nr. 239, 24.11.):** `POST /api/admin/leagues/seasons/{id}/discord/release` (`{key, confirm: true}`), Recht
  `season`, Protokoll `league.season.discord_release` (Person, Zeit). Atomar: Nur ein offener Eintrag (unklar, aufgegeben, hängend)
  wird auf `failed`, `attempts = MAX_ATTEMPTS - 1`, `claimed_at = ""` gesetzt - der nächste Lauf sendet genau einmal; ein zweiter
  Klick findet nichts mehr (409), ein unbekannter Schlüssel 404. Der Kasten lädt die Hinweise live nach (`useLiveRefresh`).
- **Nach einem Ausfall (Nr. 240, 24.11.):** Liegen in einer Staffel mehrere fertige, nicht gemeldete Spieltage, geht nur der neueste
  hinaus; die älteren bekommen `status: skipped`, `reason: missed` (`league_discord.skip`) und gehen nicht von selbst hinaus.
  **Nr. 243:** `problems` zeigt sie als leisen Hinweis (`status: skipped`, eigener Abschnitt „Verworfene Spieltage“); `release` nimmt sie
  an und sendet sie genau einmal (Protokoll wie gehabt, Doppelklick 409).
- **Nr. 242 (24.11.): Eine Freigabe geht vor.** `skip` nimmt freigegebene Einträge aus (`released_at`), und `matchday_posts` sendet
  freigegebene Spieltage neben dem neuesten neuen - nie werden sie verworfen. Das Ergebnis eines Versands schreibt `_send` nur auf
  einen Eintrag, der noch `sending` ist; ein spät zurückkommender Versand überschreibt keine Freigabe.
- Texte (`matchday_message`, `season_end_message`): kurz, deutsch, Markdown in Namen entschärft, lange Listen verlieren ganze Zeilen
  („… und x weitere“), nie einen halben Namen. Je Embed höchstens 6000 Zeichen (`EMBED_MAX`), sonst „… und N weitere Liga N auf der
  Season-Seite“. Discord nimmt 10 Felder je Embed: höchstens 9 Liga N plus das Feld „Weitere Ligen“ (`MAX_LEAGUE_FIELDS`).
- Die Vorschau der Folge-Season nennt die Discord-Meldungen unter „wird übernommen“ (`league_successor.COPIED_GROUPS`).

**Nicht in F.7:** Rückblick-Seite (#1640 - die Meldung verlinkt bis dahin die Season-Seite), Liga-Abzeichen statt „Liga N“ (#1638),
Meldung auf Spielservern (nur ein Kanal, gewählt aus dem Hauptserver), eine Korrektur-Meldung nach Wiederöffnen, die App.

### F.8 Saisonende-Moment (#1639)

Am Ende einer Season erleben Spieler und Co-Teams den Ausgang einmal als ruhigen Moment: **Aufstieg**, **Abstieg** oder
**Meister**. Danach bleibt ein Hinweis an Profil und Teamseite. Logik in `services/league_moments.py`, Routen in
`routes/league_moment_routes.py`, Oberfläche `components/tls/league/moment/SeasonMoment.jsx` (über den Zeremonie-Host) und
`components/tls/league/LeagueMomentHint.jsx`. Entscheidungen Fabians vom 26.11. (A bis D) unten an ihrer Stelle.

**Kein zweites System.** Quelle für **Auf- und Abstieg** ist allein der bestätigte Endstand der ganzen Season
(`league_moments.confirmed_moves`): `league_successor.plan` ohne `problems` - alle Staffeln aller Arten abgeschlossen, samt Playoffs und
Relegation (Überlagerung `via: "relegation"`), kein offener Gleichstand an einer Grenze, nichts Eingeschaltetes fehlt
(`league_postseason.missing`). Dieselbe Stelle liest die Folge-Season (F.2) und die Nachricht „Aufstieg bestätigt“ (F.2a). Der
**Meister** kommt sofort, sobald **seine** Liga N fertig ist (Fabian 26.11., `league_moments.confirmed_champions`): alle ihre Staffeln
abgeschlossen samt Playoffs (die Relegation zählt nicht - sie entscheidet nie über den Meister), keine Playoffs fehlen, und der
geltende Meister-Eintrag ist gesetzt (`tournament_awards`, `league.title: "Meister"`, nicht ruhend - aus der Tabelle oder aus den
Playoffs, F.6). Nie aus einer laufenden Tabelle. Gezeigt wird über die Warteschlange der Zeremonien (wie F.4), die Nachricht läuft über die bestehende Art
`league_reward` (Thema „Turniere“, Wichtigkeit normal, Push-Kanal der Erfolge) mit `meta.reason: "league_moment"`. TV (Saisonfinale F.7)
und Discord (Saisonende-Meldung) bleiben, wie sie sind - sie zeigen Auf- und Absteiger schon.

**Sammlung `league_moments`** (neu, ohne Migration; Indizes beim Start, eindeutig `season_entrant` auf `key`): eine Zeile je Season und
Co-Team (`key` = `<season>:<co-team>`; in einer Einzel-Liga `<season>:user:<person>`, nur für den Meister).

| Feld | Inhalt |
| --- | --- |
| `id`, `key`, `season_id`, `league_id`, `squad_id`, `team_id`, `user_id`, `registration_id`, `registration_ids` | Zuordnung; `registration_ids`: alle Anmeldungen des Co-Teams in der Season (Tabelle, Playoffs, Relegation) |
| `outcome`, `fact` | `champion`, `up` oder `down`; `fact` = `<outcome>:<Liga N danach>` (etwa `up:1`) - das vergleicht ein Wiederöffnen |
| `from`, `to` | `{level, nickname}` der Liga N vorher und nachher (Meister: gleich), gespeichert dazu `display_name`, wenn gesetzt (#2405). Die Antwort beim Lesen (unten) gibt `from`/`to` nur als `{level, nickname, label}` aus - der freie Name steckt dort in `label`, als eigenes Feld (`name`) nur in `badge_from`/`badge_to` |
| `via`, `playoffs`, `display_name`, `staffel` | über die Relegation; Meister aus den Playoffs; Name des Co-Teams; Staffel |
| `player_ids` | Spieler mit Einsatz in der Season (unten) |
| `responsible_ids` | Captain und Vertreter des Co-Teams, ohne beide die Leitung des Hauptteams - dieselben wie bei „Aufstieg bestätigt“ (`league_applications._responsible`) |
| `audience_ids` | wer den Moment bekommt: `player_ids` und `responsible_ids` |
| `claims` | `{<person>: {token, at}}`: welches Gerät den Moment gerade zeigt (unten „Lesen“) |
| `seen_by` | wer ihn gesehen und geschlossen hat - danach kommt er für diese Person nirgends mehr |
| `notified_ids`, `told_ids`, `seq` | wer die Nachricht zum geltenden Stand bekam; wer schon von einem früheren Stand erfuhr; Zähler je Änderung |
| `active`, `suspended` | `false`: der Ausgang ist nach einer Korrektur weggefallen; `true`: der Endstand steht gerade nicht fest |
| `confirmed_at`, `corrected_at`, `previous` | wann bestätigt; wann und wovon korrigiert (`{outcome, fact}`) |

An der Season: `moment_days` (1-365, Vorgabe 45, D) und die Marke `moments_pending_at` (`{at, mark}`: ein Abgleich steht aus - endet auf
`_at`, geht also nicht in die Folge-Season).

**Wer ihn bekommt** (nach den Regeln der Belohnungen, F.4 - dieselbe Funktion `league_rewards.players_for` je Staffel der Season, auch
Playoffs und Relegation): wer in einem **gespielten** Spiel aufgestellt war - kampflose Spiele zählen nicht (Nr. 168); ohne jede gemeldete
Aufstellung der Kader zum Abschluss (Nr. 167); mit „Ganzer Kader zum Abschluss“ (`reward_players: roster`) der Kader. Dazu Captain und
Vertreter. Wer nur im Kader stand und nicht spielte, bekommt ihn nicht, ebenso wenig, wer eine Anmeldung nur angelegt hat (Anmeldungen
von Co-Teams tragen ohnehin kein `user_id`; anmelden dürfen nur Captain und Vertreter, `may_apply`). Ausgetretene und Disqualifizierte
haben keinen Ausgang (`plan` führt sie unter `dropped`). Wer bleibt, bekommt keinen Moment. Ein Co-Team, das seinen Platz in der schon
angelegten Folge-Season aufgegeben hat (abgemeldet, verfallen, abgelehnt), bekommt den Moment wie alle anderen - ohne Aufforderung;
nur Captain und Vertreter mit offenem Startrecht (F.2a, `carry_over.start_right.status: "offered"`) sehen **Startrecht zusagen**.

**Sichtbar erst für Mitglieder** (C): Moment, Nachricht und Hinweis nur, wenn die Season auf „Mitglieder“ oder „Öffentlich“ steht und
die Person sie sieht (`can_see_season`). „Aus“ und „Nur Liga-Leitung“ zeigen nichts, auch nicht der Liga-Leitung. Wird die Season
sichtbar, holt `after_visibility` die Nachrichten nach (`routes/league_routes.py`).

**Abgleich** (`league_moments.sync`): nach jedem Schritt, der den Endstand ändert - Abschluss, Wiederöffnen, Entscheid über Staffeln
hinweg (gesetzt oder zurückgenommen; `routes/league_final_routes._moments_follow`, nach `_start_rights_follow` und nach den Sperren des
Abschlusses). Erst setzt er die Marke an der Season, dann gleicht er unter der Blatt-Sperre `league_season_moment_resource` ab (nimmt
keine weitere Sperre), dann nimmt er nur seine eigene Marke wieder weg. Bekommt er die Sperre nicht (ein anderer Abgleich läuft) oder
bricht er ab, bleibt die Marke stehen - der Job `league_moments` (alle 5 Minuten, `league_moments.sweep`) holt nach. Die Nachrichten
gehen danach **außerhalb der Sperre** und gebündelt an Expo (`push_batch`, #2553): erst die zum Moment (`notify`, je Person bedingt in
`notified_ids` beansprucht), dann das Zurückgestellte des Meisters (`settle`, unten). Ein Fehler hält den Schritt nicht auf. Zweimal
hintereinander - oder viermal gleichzeitig - ändert nichts. Jede Lesestelle (Zeigen, Holen, Hinweis, Nachricht, Zurückhalten der
Belohnungen) fragt frisch, ob der Endstand des Moments steht (`league_moment_rules.ready`: beim Meister seine Liga N und sein
Meister-Eintrag, sonst alle Staffeln der Season).

| Fall | Wirkung |
| --- | --- |
| Endstand steht nicht fest (Staffel offen, wieder geöffnet, Gleichstand an der Grenze, Relegation oder Playoffs offen) | Auf- und Abstieg ruhen (`suspended`); der Meister ruht nur, wenn seine Liga N wieder offen ist - nichts gezeigt, kein Hinweis, nichts gelöscht |
| bestätigt, neu | Eintrag mit `seen_by: []`; Nachricht je Person |
| bestätigt, gleicher Ausgang wie vorher (Wiederöffnen ohne Änderung) | derselbe Eintrag samt `seen_by` - nichts passiert, kein zweiter Moment, keine zweite Nachricht |
| bestätigt, anderer Ausgang (B) | derselbe Eintrag, `corrected_at`, `previous`, `seq` + 1, `seen_by` und `claims` leer: Der neue Moment kommt **einmal** mit dem Hinweis „Endstand korrigiert“ - auch für alle, die den alten sahen; Nachricht „Endstand korrigiert“ (mit Push) |
| Ausgang fällt weg (bleibt jetzt) | `active: false`, kein Hinweis, kein Moment; wer davon erfuhr, bekommt still „Endstand korrigiert“ (nur Postfach) |

**Meister mit Belohnungen** (A): ein Ablauf. Zuerst der goldene Meister-Moment, mit **Weiter** die Belohnungen derselben Season als zweite
Karte in derselben Karte (`RewardCardContent`), ohne neues Aufpoppen. Ohne eingestellte Belohnung bleibt es beim Meister-Moment.
Das gilt nur, **wenn der Moment die Person erreicht** (`league_moment_rules.reaches`, Prüfung M3): Es gibt einen Moment für das
**Co-Team** bzw. in einer Einzel-Liga für die **Person** (`league_moment_rules.entrant_of`, Schlüssel `<season>:user:<person>`; eine
Team-Anmeldung ohne Co-Team hat keinen), er gilt und ruht nicht, die Person ist unter seinen Empfängern, Mitglieder sehen die Season,
die Person sieht sie selbst, und - frisch gefragt - seine Liga N ist fertig (`league_moment_rules.ready`).
- **Zeremonie:** `GET /api/me/rewards/unseen` hält die Belohnungen des Meisters nur zurück, solange der Moment die Person erreicht, sie
  ihn noch nicht geschlossen hat und er frisch ist (höchstens `moment_days`; `league_moment_rules.held_reward_ids`, Blatt-Modul ohne
  Import-Kreis). `GET …/league-moments/unseen` bringt sie am Meister-Moment mit (`rewards`). Gesehen sind sie, wenn die zweite Karte kam;
  schließt die Person vorher, kommen sie danach wie bisher. Hatte ein anderes Gerät den Moment schon, zeigt dieses Gerät die Belohnungen
  allein. In jedem anderen Fall feiern sie sich wie vor #1639.
- **Nachricht:** Der Abschluss stellt „Neue Belohnung“ und „Belohnung für euer Team“ für die Anmeldung des Meisters (`league_rewards.grant`
  → `notify`) und „Staffel abgeschlossen“ für Captain und Vertreter des Meisters (`league_final.notify_captains`) zurück und merkt sie
  am Meister-Eintrag (`tournament_awards.moment_owed`: `{final_id, at, rewards: {gains, team_gains, team_leads, team_names}, close}`,
  nie in einer Antwort). Gleich danach entscheidet der Abgleich (`league_moments.settle`, bei belegter Sperre der Job): Er beansprucht
  das Gemerkte zuerst (bedingtes `$unset` auf `moment_owed.at`) und schickt nur dann - gleichzeitige Läufe schicken einmal; die
  Nachrichten tragen dazu `unique_dedupe`. Wem die Nachricht zum Moment ging (`notified_ids`), dem sagt es **eine** Nachricht „Meister:
  <Co-Team>“ mit „Dazu: <Belohnungen>“. Alle anderen - die Liga des Meisters ist noch nicht fertig (eine zweite Staffel läuft), die
  Season steht auf „Nur Liga-Leitung“, die Person sieht sie nicht, eine Team-Anmeldung hat kein Co-Team, die Season wurde zwischendurch wieder
  unsichtbar - bekommen die zurückgestellten Nachrichten wie vor #1639, mit denselben Schlüsseln, also nie doppelt.
- **Später sichtbar oder bestätigt:** Die Nachricht zum Moment sieht nach, was die Person zum Meister schon hörte (`_heard`, nach den
  Schlüsseln): Kam „Staffel abgeschlossen … Meister“, schweigt sie; kam die Belohnung schon, nennt sie sie nicht noch einmal.
- Bekam der Meister seine Nachricht schon (Belohnung erst nach einem Wiederöffnen nachgetragen), meldet sich die Belohnung wieder selbst.
  Verluste nach einer Korrektur meldet die Belohnung wie bisher.

**Nachricht:** je Person und Stand eine (`dedupe_key` `league-moment:<moment>:<seq>:<person>`, `unique_dedupe`; vorher wird die Person
bedingt in `notified_ids` eingetragen - zwei Läufe zugleich schicken nicht doppelt). Titel „Aufstieg in Liga 1“, „Nächste Season in
Liga 3“ bzw. „Meister: <Co-Team>“, Text „Der Endstand von <Liga · Season> steht fest: …“, Link zur Season-Seite. **Kein Doppel mit
#1627:** Führt die Season Startrechte mit Nachricht (`start_rights.announce`), bekommen Captain und Vertreter zu Auf- und Abstieg schon
„Aufstieg bestätigt“ - der Moment schickt ihnen keine zweite Nachricht (zeigt sich ihnen aber). Beide Kreise sind dieselben
(`responsible_ids` = `_responsible`), es bleibt also niemand ohne Nachricht.

**Lesen**

- `GET /api/me/league-moments/unseen` (angemeldet, nur eigene): `{moments: [...]}` - geltend, nicht ruhend, nicht geschlossen, aus einer
  Season, die Mitglieder und die Person sehen, nicht archiviert, **frisch gefragt alle Staffeln abgeschlossen** (nie einem veralteten
  Abgleich trauen), höchstens `moment_days` Tage nach dem bestätigten Endstand; der Meister zuerst, dann Aufstieg, dann Abstieg. Je Moment
  `{id, outcome, season_id, season_name, season_number, league_name, title, url, squad_id, team_id, display_name, from, to, badge_from,
  badge_to, via, playoffs, corrected, confirmed_at, texts, next_step, rewards}`; `texts`: `{label, kicker, title, name, meta, line, next,
  summary, aria, notice}` - die Texte für Web und App (`notice`: „Endstand korrigiert“), `from`/`to`: `{level, nickname, label}` (`label` mit
  freiem Namen, #2405), `badge_*` wie das Liga-Abzeichen (#1638, Gold nur für den Meister, `name` nur bei freiem Namen). Nie Personenlisten.
- `POST /api/me/league-moments/seen` `{ids, token}` (höchstens 20; `token`: Schlüssel des Geräts, 8-80 Zeichen): holt den Moment für
  dieses Gerät, `{ok, claimed}`. Geholt bekommt ihn, wer ihn noch nicht geholt hat, dasselbe Gerät noch einmal (gleicher Schlüssel - nach
  einer verlorenen Antwort kommt er beim nächsten Besuch wieder) oder ein anderes Gerät, wenn das Holen über `CLAIM_HOURS` (12) zurückliegt.
  Prüft ebenfalls „alle Staffeln abgeschlossen“. Die Website merkt sich den Schlüssel je Moment (`localStorage`, je Konto - `lib/momentMarks`, beim Abmelden geleert; sonst je Sitzung).
- `POST /api/me/league-moments/done` `{ids}`: gezeigt und geschlossen - `seen_by`, danach kommt der Moment für die Person nirgends mehr.
  Geht diese Meldung verloren, merkt sich die Website das und meldet beim nächsten Besuch still nach, statt den Moment zu zeigen.
- Profil (`GET /api/users/public/{name}`): `league_moments` - je Co-Team der jüngste Ausgang (höchstens 3), nach der Regel des Profils:
  die Person selbst alles, wofür sie den Moment bekam; andere nur bei den Spielern (`player_ids`, wie die Season-Historie), nur aus
  Seasons, die Mitglieder sehen, nie bei privaten Teams.
- Teamseite (`GET /api/teams/{id}`): `league_moments` - je Co-Team der jüngste Ausgang (höchstens 6) aus Seasons, die Mitglieder und die
  Person sehen.

**Einstellung** (D): Season-Seite, Reiter **Belohnungen**: „Saisonende-Moment beim nächsten Besuch (Tage)“, `PUT …/seasons/{id}/rewards`
`{moment_days}` (1-365, sonst 422), Vorgabe 45; `GET …/rewards` nennt `moment_days` und `moment_days_default`. Geht mit F.2 in die
Folge-Season. Seasons, die vor dem Einspielen bestätigt wurden, werden nicht nachgeholt (es lief noch keine echte Season).

**Darstellung** (`SeasonMoment.jsx`, `seasonMoment.css`, im Stil von `RewardMoment`/`PlacementMoment`, Detail-Runde):

| Ausgang | Bild | Bewegung |
| --- | --- | --- |
| Aufstieg | das Liga-Wappen (Formen aus `LeagueBadge`) mit der alten und der neuen Zahl | Wappen hebt sich, die Zahl zählt um (alt hinaus, neu von unten mit leichtem Nachfedern), wechselt die Stufe, blendet die Form mit; in Liga 1 setzt sich die Krone; Glanz und Aufleuchten |
| Meister | goldener Pokal (`TrophyCup`) mit goldenem Abzeichen; mit Belohnungen danach die zweite Karte | Pokal hebt sich, Glanz zieht darüber, goldener Schein dahinter |
| Abstieg | Wappen in ruhigem Grau-Blau, Karte „ruhig“ (`data-metal="calm"`) | Wappen setzt sich, Zahl wechselt ohne Nachfedern, kein Glanz; eine Krone von Liga 1 blendet still aus |

Die Zeilen folgen gestaffelt (`--tls-stagger-step`); alle Zeiten aus den Tokens (`check-motion-rules`). „Bewegung reduzieren“ oder
„Zeremonien dezent“: gleich der Endzustand. Dialog mit Titel und Beschreibung, Fokus-Falle und Escape (`useModalBehavior`), Satz für
Screenreader, **Weiter**, **Endstand ansehen**, gegebenenfalls **Startrecht zusagen**. Ist die Karte höher als das Fenster (Handy im
Querformat), rollt die Fläche (`.tls-placement` mit `overflow-y: auto`, Karte mit `margin: auto`) - gilt für alle Zeremonie-Karten.
Reihenfolge in der Warteschlange: vor den Belohnungen (`RewardWatcher`), nie zugleich mit einer anderen Zeremonie, im Adminbereich wartet
er. Der Moment liegt im nachgeladenen Teil des Zeremonie-Hosts (`CeremonySlot`).

**Hinweis** (`LeagueMomentHint`): Abschnitt **Saisonende** im Profil (nach „Aktuelle Ligen“) und an der Teamseite (nach „Liga“) mit
Abzeichen, Ausgang, Satz, Link **Endstand** und „Endstand korrigiert“, falls zutrifft. **Moment ansehen** spielt ihn noch einmal ab -
nur die Person selbst bzw. Mitglieder, ohne Zählung, und nur einmal in der Schlange, egal wie oft gedrückt.

**Auskunft und Kontolöschung:** wie die Belohnungen (`tournament_awards`) Vereinsinhalt (`personal_data.CLUB_CONTENT`). Beim Löschen
eines Kontos fällt die Kennung aus allen Listen und Gerätevermerken (`league_moments.scrub_person` aus `account_erasure`); der Moment
selbst bleibt.

**Nicht in F.8:** die App (`mobile/`): Moment in der App mit leichter Vibration und reduzierter Bewegung, Hinweis im Profil - die API
liefert alles (Folgepunkt im App-Paket). Momente für Playoff-Sieger unterer Liga N und für die Plätze 2 und 3 (die kommen über die
Belohnungen, F.4).

### S.1 Solo-Liga – Grundlage (#1629, Paket P1)

Eine Liga spielt mit **Co-Teams** (wie bisher) oder mit **Spielern** - 1 gegen 1, jede Person für sich. Entschieden am 27.11.
(Fabian, Nr. 285): Die erste Solo-Liga ist CoD 1v1 mit Maps; EA FC folgt mit #2401. Die Teilnehmerart steht ab dem Anlegen fest,
EA FC 1v1 und 2v2 wären zwei Ligen. Kein zweites System: dieselbe Liga, Season, Liga N, Staffel und dieselbe Anmeldung
(`tournament_registrations` mit `user_id`) - die lesenden Bausteine (Endstand, Belohnungen, Gesamtwertung, Moment, Profil) kennen
Personen schon (Lückenanalyse, Abschnitt 1). Der Code steht in `services/league_participants.py`.

**Teamgröße** (Nr. 295): fest ist sie nur in der Solo-Liga (immer 1). Team-Ligen bleiben wie bisher: Teamgröße je Season, Abweichung
je Liga N, auch nach der ersten Staffel.

**Felder und Regeln:**

| Wo | Feld / Wert | Regel |
| --- | --- | --- |
| `leagues` | `participant_kind: "team" \| "solo"` | beim Anlegen gewählt, Vorgabe `team`. `solo` nur mit einem Spiel, das Einzelspieler erlaubt (`games.supports_solo`, ohne Feld ja), sonst 422 mit Satz. Jeder andere Wert beim Ändern: 409 „Die Teilnehmerart steht ab dem Anlegen fest …“. Ein Spielwechsel einer Solo-Liga prüft das neue Spiel genauso |
| `games` | `supports_solo` | Schalter „Einzelspieler erlaubt“ auf der Spielseite (Reiter Allgemein, Nr. 296), Vorgabe an, ein Altspiel ohne Feld gilt als erlaubt. Ausschalten, solange eine Solo-Liga - auch archiviert - das Spiel spielt: 409 „Spiel hat Solo-Ligen: …“ (`game_routes.update_game`). Ausschalten und Solo-Liga anlegen laufen unter derselben Sperre (`mutation_lock.game_solo_resource`) - nie beides zugleich |
| Prüfung vor der Veröffentlichung | – | Die Warnung `solo_operations_follow` („Spielbetrieb folgt“, Nr. 297) gibt es seit #2815 nicht mehr: Die Prüfung ist dieselbe wie bei Team-Ligen |
| neue Season einer Solo-Liga | `team_size 1`, `min_squad_size 1`, `max_squad_size 1`, `lineup_min_players 1`; seit P3 dazu `one_team_per_season false`, `new_player_wait_days 0`, `transfer_windows []` | Vorgaben (S11), was die Leitung mitschickt, gilt. Check-in `min_present` folgt daraus (1). Teamgröße, Mindestkader und (seit P3) die Mindestzahl der Liste sind in Season und Liga N fest 1 (422 mit Satz). Die Regeln für Co-Teams übergeht die Prüfung je Person ohnehin (S.3) |
| Season einer Solo-Liga | `application_opens_at` / `…_closes_at` | seit P2 wie bei Team-Ligen (Selbstanmeldung als Spieler, S.2); in P1 gab es sie noch nicht |
| Staffel | `team_mode: "solo"` | aus der Liga beim Anlegen, nie geändert (`STAFFEL_LOCKED_FIELDS` „Teilnahme“) |
| Anmeldung einer Person | `user_id`, `team_id: null`, `registration_type: "solo"`, `registered_via: "league_assign"`, `source: "staff_add"`, `status: "approved"`, `identity_key "<tid>:user:<id>"` | wie jede Einzel-Anmeldung; keine Zustimmung durch das Zuteilen (wie beim Co-Team) |
| Season-Schlüssel | `league_squad_key "<season>:user:<id>"` | derselbe eindeutige Index wie für Co-Teams: eine Person je Season nur in einer Staffel. Folgt jedem Statuswechsel (`squad_registration.season_entry`) |

**Zuteilen durch die Leitung** (Zuständigkeit „Teams freigeben“): derselbe Weg wie beim Co-Team.

- `GET /api/tournaments/{tid}/squad-candidates?q=` liefert in einer Solo-Staffel `{kind: "solo", people[], seats_taken,
  max_participants, id_label}`: aktive, nicht gesperrte Konten ab zwei Zeichen nach Name (wie `mention-search`), ohne E-Mail, je Person
  `problems` (schon in der Staffel, in einer anderen Staffel der Season, Staffel voll) und Hinweise (Alter, Plattform, Spiel-ID). Eine
  Team-Staffel antwortet wie bisher.
- `POST …/squad-registrations` mit `{user_id}`: Prüfung (ein gesperrtes Konto: 400), Anmeldung, Protokoll `league.player.assign`, Vorschau
  neu mischen, Nachricht an die Person, Spiel-ID für die Season festhalten (`league_roster.after_assign` mit der Person als Kader). Ein
  Co-Team in einer Solo-Staffel oder eine Person in einer Team-Staffel: 400 mit Satz. **Sich selbst** teilt die Leitung nicht zu (403);
  der Superadmin nur als Notausnahme mit `conflict_reason` (mindestens fünf Zeichen), im Protokoll `league.conflict.override` - wie bei
  der eigenen Anmeldung (#2245). Die Suche sperrt die eigene Zeile vorab mit „Dich selbst teilt nur der Superadmin mit Grund zu …“.
  Wechselt eine Solo-Liga das Spiel, laufen Prüfung und Schreiben unter der Sperre des neuen Spiels (`game_solo_resource`).
- `DELETE …/squad-registrations/{id}` nimmt auch eine Person zurück, solange sie in keinem festen Spiel steht (`league.player.remove`).
  Selbst abmelden (`DELETE …/registrations/{id}`) kann sich die Person nicht: 403 „Eine zugeteilte Person nimmt nur die Leitung aus der
  Staffel.“ (wie beim Co-Team).
- Protokoll im Leitstand: „Spieler · übernommen“ bzw. „Spieler · entfernt“; Austritt und Ausschluss heißen in der Solo-Liga „Spieler · …“.

**Gesperrt mit „folgt“** (kein halber Weg):

| Weg | Sperre | folgt in |
| --- | --- | --- |
| Selbstanmeldung als Spieler, Eingang | gebaut mit P2, siehe S.2 | – |
| Los auf mehrere Staffeln | alle Routen des Loses 409 `league_participants.DRAW_FOLLOWS`, `GET …/draws` mit `solo_follows` und ohne Liga N; die Verwaltung zeigt den Satz unter dem Eingang | P3 (Fabian, Nr. 306) |
| Nachmeldung | gebaut mit #2815, siehe S.5 | – |
| Spielbetrieb: Check-in, Veto, Melden, Vorfälle, Strafen, Abschluss | gebaut mit #2815, siehe S.5 | – |
| Folge-Season, Startrechte, Auf- und Abstieg je Person | gebaut mit P4, siehe S.4 | – |
| App | unverändert | A9 |

**Verwaltung:** Liga anlegen mit „Teilnehmer“ neben dem Spiel (nur bei Spielen mit Einzelspielern), danach nur lesend. Übersicht,
Season-Kopf und Staffel zeigen die Art. Spielbetrieb: Teamgröße fest 1. Anmeldung und Kader: nur Mindestalter und „Jede Spiel-ID nur
einmal“, seit P3 darunter **Spieler und Spiel-IDs** (S.3). Liga N ohne eigene Teamgröße und Mindestkader. Staffel-Seite: „Spieler“ statt
„Co-Teams“, **Spieler zuteilen** mit Suche. Die Begriffe je Teilnehmerart kommen seit P4 aus einem Profil (S12, siehe S.4).

**Gegenprobe:** Ohne `participant_kind` ist jede Liga eine Team-Liga; Vorgaben, Staffel, Zuteilen, Antworten und Anfragen der
Verwaltung sind dort unverändert (`test_league_solo_kind_flow.py`, `test_league_solo_staffel_flow.py` mit Team- und Solo-Liga
nebeneinander). Keine Migration.

### S.2 Solo-Liga – Anmeldung als Spieler (#1629, Paket P2)

Die Person meldet sich **selbst** an (Fabian 27.11., F4 A): Sie hat die Rechte, die beim Co-Team Captain und Vertreter haben, und stimmt
Regelwerk und Datenschutz selbst zu (Nr. 75 gilt sinngemäß: Wer anmeldet, stimmt zu). **Kein zweites System:** derselbe Antrag
`league_applications` (B.4), dieselben Zustände, dasselbe Fenster samt Nachmeldefrist, dieselben Startplätze, dieselbe Warteliste,
„automatisch annehmen“ (Nr. 126) und `entry_policy` wie bei Co-Teams. Logik in `services/league_applications.py`
(`check_person`, `_write_person`, `_my_person_view`), die Unterscheidung in `league_participants.is_person_application`.

**Antrag einer Person** (Felder wie in B.4):

| Feld | Wert |
| --- | --- |
| `user_id` | die Person, die sich anmeldet |
| `team_id`, `squad_id`, `team_name`, `squad_name` | `null` – daran erkennt der Code einen Antrag einer Person, auch nach einer Kontolöschung |
| `display_name` | Anzeigename der Person (Schnappschuss) |
| `active_key` | `<season>:user:<id>` – derselbe eindeutige Index wie beim Co-Team: eine offene Anmeldung je Person und Season |
| `applied_by`, `rule_consent.user_id`, `privacy_consent.user_id` | die Person selbst. `league_rule_consents` mit `squad_id: null` |
| `privacy_consent.text` | Text der Season bzw. für Konten ohne Mitgliedschaft der Platzhalter, bis der Wortlaut freigegeben ist (Nr. 1, #1665/#2600). Der Platzhalter ist für Spieler formuliert (`PRIVACY_PLACEHOLDER_PERSON`) |

Die Anmeldung in der Staffel ist die Einzel-Anmeldung aus S.1 (`build_person_registration`, `identity_key "<tid>:user:<id>"`,
`league_squad_key "<season>:user:<id>"`), aus dem Antrag mit `registered_via`/`source` `league_application`, `application_id`,
`registered_by` = Person und `accepted_rules`/`accepted_privacy` `true`.

**Prüfung je Person** (`check_person`, S8; dieselbe Reihenfolge für die Person und die Leitung, nur die Ansprache unterscheidet sich):

| Grund | Code | Satz (an die Person) |
| --- | --- | --- |
| offener Antrag dieser Person in der Season | 409 | „Für dich läuft in dieser Season schon eine Anmeldung.“ |
| schon in einer Staffel der Season (Season-Schlüssel, auch nach Zuteilen durch die Leitung) | 409 | „Du spielst in dieser Season schon in einer Staffel.“ |
| gesperrtes oder deaktiviertes Konto | 403 | „Dein Konto ist gesperrt …“ |
| laufende Sperre der Liga-Leitung (`competition_sanctions`: Spielsperre, Ligaausschluss, externe Sperre; `league_eligibility.person_problems`) | 403 | der Satz der Sperre, ohne Verstoß |
| `entry_policy: members` und kein Mitglied | 400 | „Diese Season ist nur für Mitglieder. Du bist kein Vereinsmitglied.“ |

Fehlende Angaben halten wie beim Co-Team nichts auf (#2313; für das Mindestalter bestätigt von Fabian, Nr. 305 – gesperrt wird erst beim Check-in): Alter (fehlt bzw. unter der Grenze), Spiel-ID (fehlt, Format, schon
vergeben) und Plattform stehen als `warnings` (`league_eligibility.person_warnings`), an die Person in der Ansprache „Dein Geburtsdatum
fehlt im Profil.“. `shortfall` gibt es nicht. Keine Transfers, keine Kaderregeln: Der Kader ist die Person. Dazu wie immer die Gründe
der Season (`season_problems`: Fenster, beendet, Regelwerk, Plätze und Warteliste).

**Sperren auf jedem Weg in die Staffel:** Die Sperre der Person prüft auch das Zuteilen durch die Leitung (Suche zeigt den Grund vorab,
`POST …/squad-registrations` 403), Annehmen und Zuteilen aus dem Antrag und die automatische Zuteilung (`build_person_registration`).

**Routen** (dieselben wie B.4):

| Route | In der Solo-Liga |
| --- | --- |
| `GET /api/leagues/{liga}/{season}` | `application.participant_kind: "solo"` – Team-Ligen ohne das Feld. Ebenso der Block der Startseite |
| `GET …/{season}/application` | `kind: "solo"`, `squads: []`, `player` `{user_id, display_name, can_apply, state, application, problems, warnings, shortfall, can_submit}`, `privacy`, `rules`, `platform`, `season_problems`. `hint` „Als Spieler meldest du dich bis zum App-Ausbau auf der Website an.“ für ältere App-Fassungen (die Website zeigt ihn nicht) |
| `POST …/{season}/applications` | ohne `squad_id` (`{rule_version_id, accept_rules, accept_privacy}`). Mit `squad_id` 422 „In dieser Liga meldest du dich selbst als Spieler an – ohne Co-Team.“; in einer Team-Liga ohne `squad_id` 422 „Bitte ein Co-Team wählen.“ |
| `POST …/applications/{id}/withdraw` | nur die Person selbst (sonst 403 „Zurückziehen darf nur die Person, die sich angemeldet hat.“); zugeteilt 409 „Du bist schon einer Staffel zugeteilt …“, automatisch zugeteilt wie B.4 |
| `GET /api/admin/leagues/seasons/{id}/applications` | `kind: "solo"`, je Antrag einer Person `kind: "solo"` und `user_id`, `member_count` 1, ohne Captain, Vertreter, `shared_with` und Gastteam |
| `POST …/review`, `/accept`, `/reject`, `/waitlist`, `/assign` | wie B.4. `new_squads_lowest_division` gilt für neue Spieler (Nr. 226 sinngemäß), höher nur mit `deviation_reason` |

**Befangenheit** (#2245): Über die **eigene** Anmeldung entscheidet eine andere Person – Prüfen, Annehmen, Ablehnen, Warteliste und
Zuteilen antworten 403 „Über deine eigene Anmeldung entscheidet eine andere Person.“, der Superadmin geht mit `conflict_reason` durch
(Verlauf, `league.conflict.override`). Der Eingang meldet `own_team`.

**Sonderweg „Spieler zuteilen“** (S.1): Hat die Person einen offenen Antrag ohne Zuteilung, gilt er mit dem Zuteilen als angenommen
(`link_admin_assignment`, Protokoll `league.application.accept` mit `via: "squad_assign"`), unter der Season-Sperre und mit derselben
Befangenheit. Nimmt die Leitung die Zuteilung zurück (`DELETE …/squad-registrations/{id}` oder `DELETE …/registrations/{id}`), bleibt
der Antrag angenommen und belegt seinen Platz.

**Startplätze:** `seat_stats` zählt in den Staffeln der Season die aktiven Co-Team-Anmeldungen und **nur in Solo-Staffeln** dazu die
Einzel-Anmeldungen (`registration_type: "solo"` mit `user_id`, `_seated_query`). Ohne Solo-Staffel ist die Abfrage dieselbe wie vorher;
eine Einzel-Anmeldung aus dem Altbestand in einer Team-Staffel zählt nicht.

**Sätze an die Leitung** sprechen bei Anträgen von Spielern vom Spieler: unterste Liga („Neue Spieler starten in der untersten Liga …“),
Pflichtgrund beim Ablehnen und Zurückstufen („… der Spieler liest ihn.“), Startplätze, schon zugeteilt. Eine Anmeldung direkt an der
Solo-Staffel vorbei (Turnier-Anmeldung) verweist auf die Ligaseite (`staffel_guard.PERSON_REGISTRATION_REFUSED`).

**Nachrichten:** dieselben Ereignisse wie beim Co-Team (eingereicht, angenommen, Liga und Staffel, abgelehnt, Warteliste,
zurückgezogen) über `create_user_notification` mit `dedupe_key` `league-application:<id>:<status>:<schritt>:<user>` und
`send_league_mail`, an die Person (solange das Konto aktiv ist) und per Du (`_person_texts`). Die Leitung hört wie bisher eingereicht,
zurückgezogen und automatisch Entschiedenes. Beim Einreichen hört die Person, was ihr bis zum ersten Spiel fehlt (`after_submit`, ohne
Kader-Übersicht).

**Gleichzeitigkeit:** Einreichen, Entscheiden und Zurückziehen unter der Season-Sperre (Zuteilen zuerst Turnier-, dann Season-Sperre),
dazu die eindeutigen Indizes `active_key` und `league_squad_key`. Geprüft: zwei Anträge derselben Person, drei Personen auf den letzten
Platz mit „automatisch annehmen“, Annehmen und Zuteilen durch die Leitung auf den letzten Platz einer Staffel, dieselbe Person
gleichzeitig in zwei Staffeln (`test_league_solo_application_flow.py`).

**Kontolöschung:** Der Antrag einer Person bleibt als Nachweis, ohne `user_id` und mit `display_name` „Gelöschter User“. Läuft er noch
ohne Zuteilung (eingereicht, in Prüfung, Warteliste, angenommen), gilt er als zurückgezogen (Verlauf „Konto gelöscht“), der Platz ist
frei. Ist er zugeteilt, bleibt er angenommen; sein `active_key` wird `<season>:user:erased:<antrag>` (eindeutig, ohne Kennung). Eine
Anmeldung in der Staffel bleibt wie jede Einzel-Anmeldung als Zählung. **Auskunft:** die eigenen Anträge über `user_id`.

**Nicht in P2:** Los auf mehrere Staffeln (gesperrt, S.1), Spielbetrieb (P3), Folge-Season, Startrechte, Auf- und Abstieg (P4), App
(A9). Team-Ligen bleiben unverändert (Gegenprobe `test_a_team_league_applies_as_before_next_to_a_solo_league`).

### S.3 Solo-Liga – Kader und Berechtigung je Person, Vorgaben für 1 gegen 1 (#1629, Paket P3: S8, S11)

In einer Solo-Staffel ist **der Kader die Person selbst**. Dieselbe Prüfung (`league_eligibility`, B.3) gilt für Anmeldung, Aufstellung
und Check-in - nur ohne Co-Team. Der Schalter ist `league_participants.is_solo_staffel` (Staffel) bzw. `participant_kind` der Liga
(Season); er steht am Kader-Kontext (`RosterContext.solo`, `EligibilityContext.solo`). Ohne Solo-Staffel ändert sich nichts.

| Regel | Solo-Staffel | Team-Staffel |
| --- | --- | --- |
| Mindest-/Höchstkader, „Ein Team je Season“ (`one_team_per_season`), Wartezeit (`new_player_wait_days`), Stichtag (`roster_deadline`, `late_squad_ids`), Transfers | gelten nicht - auch wenn die Season sie trägt (ältere Solo-Seasons, Einträge aus einem Co-Team). `rules_view(…, solo=True)` meldet sie leer bzw. aus, `lineup_mode: "auto"`, dazu `participant_kind: "solo"` | wie bisher |
| Spiel-ID (Format, einmal je Season), Plattform, Mindestalter, Kontosperre, Sperren der Liga-Leitung (`competition_sanctions`) | gelten je Person (`status(ctx, user_id)`, ohne Co-Team) | wie bisher |
| Zulassung (`entry_policy`) | bei der Anmeldung (S.2) | wie bisher |
| Stichtag setzen (`PUT …/roster-settings`) | 409 „In einer Solo-Liga gibt es keinen Stichtag für neue Spieler …“; leeren geht | wie bisher |
| Check-in `min_present` | immer 1 (`checkin_rules.rules_of`, auch bei einem gespeicherten anderen Wert); `PUT …/checkin-rules` mit einem anderen Wert: 422 `CHECKIN_SIZE_SOLO`; `GET …/checkin-rules` meldet `participant_kind: "solo"` | wie bisher, ohne das Feld |
| Mindestzahl der Liste (`lineup_min_players`) | immer 1 (`league_games.setup`), an der Season ein anderer Wert: 422 `LIST_SIZE_SOLO` | wie bisher |
| Spielbereit (`ready_minimum`) | 1; `open_points` ohne `shortfall` („Nur 0 von 1 …“ gibt es nicht) | wie bisher |

**Aufstellung und Check-in ohne Schritt:** Ohne Angabe ist die Liste einer Seite die Person selbst (`league_games._person_or`,
`match_flow._present_list`) - geprüft wird sie wie jede Aufstellung; eine andere Person: 422 „… nur, wer im Kader steht“. Eingetragen
wird nur, wer spielen darf (`LeagueSetup.person_lineups`: spielberechtigt nach `id_status` und das Konto besteht noch):

| Weg | Person darf spielen | Person darf nicht spielen (Alter, Spiel-ID, Plattform, Sperre, gelöschtes Konto) |
| --- | --- | --- |
| Meldung im Web (je Map und mit Teilnehmerliste), Check-in | eingetragen | 422 mit ihrem Grund („… kann nicht eingetragen werden – …“) |
| Bestätigung aus der App (ohne Maps) | eingetragen (`with_people_lineups` in `_confirm_agreed_result`) | 422 mit ihrem Grund, das Ergebnis gilt nicht (Review, MUSS 1) |
| 48-h-Automatik (`match_deadline_sweep._auto_confirm`, über `league_games.setup`) | eingetragen | Das Ergebnis gilt, die Seite bleibt ohne Liste in `lineups_missing`; Protokoll `match.lineup.person_blocked` und Nachricht „Spieler nicht spielberechtigt“ an die Leitung („Ergebnisse“, „Spiele betreuen“) - keine Bitte zum Nachtragen |
| Eintragen der Leitung (`admin_games`, `admin_series`) | eingetragen | wie in Team-Ligen: Das Ergebnis geht, die Seite steht ohne Liste in `missing` (Review, SOLLTE 2) |

Nachtragen gibt es in der Solo-Liga nicht: keine Aufgabe „Aufstellung nachtragen“ auf der Startseite (`own_match_tasks`), keine Erinnerung
„Liste fehlt“, keine Frist danach (`sweep_overdue_lineups` übergeht Solo-Staffeln: kein `lineup_overdue_at`, keine Nachricht „Teilnehmerliste
fehlt nach der Frist“), keine Leitstand-Aufgabe „Liste eintragen“ (`league_desk._lineups`) und kein `league.lineup_overdue`. Das Protokoll
`match.lineup.person_blocked` steht je Spiel und Seite einmal, wie die Nachricht. Die Matchseite meldet `league.auto_lineup` und `checkin.auto_present` (`true` nur in der Solo-Staffel); das Web zeigt dann
keine Liste zum Ankreuzen und kein „Aufstellung nachtragen“. Darf die Person gerade nicht spielen, nennt der Check-in ihren eigenen Grund
(`person_roster_hint`) statt „Nur 0 von 1 Spieler …“.

**Regelwerkstext:** `eligibility_data(…, solo=True)` (aus `build_eligibility` und den Variablen) trägt `participant_kind: "solo"`;
`render_eligibility` nennt dann statt Co-Team je Season, Wartezeit, Stichtag und Transfers die Zeile „Kader: Jede Person spielt für sich
…“. Für Solo-Seasons gilt die Fassung danach als geändert (neue Fassung nötig); Team-Seasons: Daten und Text wie vorher (Test).

**Kaderübersicht** (`GET /api/admin/leagues/seasons/{id}/roster`): in einer Solo-Season `kind: "solo"`, je Person eine Zeile in derselben
Form wie beim Co-Team (`squad_id: null`, `member_count 1`, `min_squad_size 1`, `short: false`, kein Hauptteam), `season.roster_deadline`
`null`. Gezählt werden nur Einzel-Anmeldungen in Solo-Staffeln (`_season_registrations`, Merker `person`); eine Einzel-Anmeldung aus dem
Altbestand in einer Team-Staffel nicht. Die Leitung gibt eine neue ID mit Grund frei wie beim Co-Team (`…/roster/{user}/approve`).
Die Verwaltung zeigt **Spieler und Spiel-IDs** je Staffel, ohne Stichtag, Transfers und „Kader bearbeiten“.

**Eigener Stand:** `GET /api/me/league-eligibility` nennt auch die Seasons, in denen die Person selbst in einer laufenden Solo-Staffel
steht (`open_seasons_of_person`, `squad_id`/`squad_name` `null`); `GET /api/me/league-ids` ebenso (`season_member_ids` zählt die
Personen). Die Erinnerung vor dem ersten Spiel (`league_open_points`) geht an die Person, ohne Kader-Übersicht.

**Vorgaben aus der Teamgröße (S11)** - für **alle** Ligen, `league_service.default_list_minimum`: Eine neue Season ohne
`lineup_min_players` bekommt `min(3, team_size)` (vorher fest 3), der Mindestkader mit Teilnehmerliste ebenso als Untergrenze
(`max(min(3, team_size), lineup_min_players)`). Bei 4 gegen 4 (Vorgabe) und größer bleibt es bei 3 wie vorher; bei 2 gegen 2 zwei, bei
1 gegen 1 einer. Der Check-in folgt wie bisher der Liste (`defaults_for_season`). Ebenso die Staffel einer älteren Season mit
Teilnehmerliste, aber ohne `lineup_min_players` (`staffel_fields`). Gespeicherte Seasons ändern sich nicht. `games.default_team_size`
belegt die Teamgröße nicht vor (Nr. 295: Team-Ligen bleiben wie heute).

**Nicht in P3:** Freischalten des Spielbetriebs und Nachmeldung (seit #2815, S.5), Los auf mehrere Staffeln, Folge-Season (P4),
Begriffe je Teilnehmerart in voller Breite (S12, Rest mit #2815), App (A9). Tests:
`test_league_solo_roster_flow.py` (je Regel, mit Gegenprobe der Team-Liga), `test_league_solo_rules_unit.py`.

### S.4 Solo-Liga – Folge-Season, Season-Historie, Begriffe je Teilnehmerart (#1629, Paket P4: S9, S10, S12)

**Folge-Season für Spieler (S9).** Kein zweites System: F.2 (Neue Season aus dem Vorgänger) und F.2a (Startrechte) führen jeden
Teilnehmer unter **einem Schlüssel** - bei Co-Teams die Co-Team-Kennung (wie bisher, dieselben Werte und Merker), in der Solo-Liga
`user:<id>` (`league_participants.entry_of`, `entry_query`, `entry_user`, `entry_fields`). Damit gelten Zonen, beste Nächstplatzierte,
Relegation (F.6), Platzprüfung, Startrechte, Nachrücken, „Übernahme neu berechnen“ (Nr. 162) und „Aufstieg bestätigt“ unverändert auch
für Personen (Nr. 285: „Startrechte, Moment, Profil wie Co-Teams“).

| Wo | Solo-Liga | Team-Liga |
| --- | --- | --- |
| `league_successor.plan` | je Einzel-Anmeldung der Staffel (`user_id`, ohne Co-Team) ein Eintrag mit `entry: "user:<id>"`, `user_id`, `squad_id: null`. Ein gelöschtes Konto - die Kontolöschung anonymisiert (`anonymized_at`), oder das Konto fehlt - steht unter `dropped` mit „Das Konto gibt es nicht mehr“, Name „Gelöschter User“, ohne `entry` und `user_id` (samt `target_level`: der Platz bleibt wie beim gelöschten Co-Team, geführt über `reg:<anmeldung>`). Ein gesperrtes oder deaktiviertes Konto wird übernommen und trägt `blocked: true` | unverändert, dazu `entry` = Co-Team |
| Kontolöschung mit übernommenem Antrag | `account_erasure` meldet einen offenen übernommenen Antrag ab (`start_right.status: "declined"`), dann `league_start_rights.after_erasure`: Der Platz wird frei wie beim Abmelden, nach der Regel der Season rückt jemand nach. Gefunden wird der Platz über `carry_over.registration_id` (nur bei Personen, `league_successor.placed_key`) - die Kennung der Person ist dann schon weg. „Übernahme neu berechnen“ legt ein gelöschtes Konto nie neu an | – |
| Befangenheit (`league_permissions.side_of`) | der Antrag einer Person ist die Person selbst (`user_id`), auch ein übernommener ohne `applied_by`: Wer in der Leitung selbst übernommen ist, sagt nicht für sich zu, lässt sich nicht nachrücken, teilt sich nicht zu und lehnt sich nicht ab (403; Superadmin nur mit Grund); `own_team` in Startrechten und Leitstand | wie bisher (`applied_by`, Hauptteam, Co-Team) |
| gesperrte Person | handelt nicht (`may_act_for` wie `may_apply`): Zusagen, Ablehnen, Abmelden 403 | wie bisher |
| übernommener Antrag (`_carry_teams`, „Übernahme neu berechnen“ `added`/`reactivated`) | `user_id`, `team_id`/`squad_id`/`team_name`/`squad_name` `null`, `active_key "<season>:user:<id>"` - derselbe Antrag einer Person wie in S.2 | unverändert |
| Nachrichten (`_tell_captains`, `league_start_rights._tell`, `announce`) | an die Person selbst, solange ihr Konto aktiv ist (`league_applications.carried_audience`), per Du („Neue Season: du bist dabei“, „dein Startrecht“, „Du steigst auf …“, „Du rückst nach“); Weg „unter Teams bei „Als Spieler““ | an Captain und Vertreter, Texte wie bisher |
| Zusagen, Nachrücken ablehnen, Abmelden (`/api/me/league-applications/{id}/…`) | nur die Person (`league_applications.may_act_for`), sonst 403 „Zusagen und ablehnen darf nur der Spieler selbst.“ bzw. „Zurückziehen darf nur die Person …“ | Captain und Vertreter wie bisher |
| `GET /api/me/league-applications` | `items[]` dazu die eigenen Anträge als Spieler (`kind: "solo"`, `squad_id: null`), `start_rights[]` dazu die eigenen Einzel-Anmeldungen (`kind: "solo"`) | unverändert |
| Merker an der Season (`start_right_notices`) | Schlüssel `user:<id>`, ohne Namen (der gehört zum Konto) | Co-Team mit Namen wie bisher |
| eigener Ausblick (`outlook`) | nur Liga-Anmeldungen der Person (`league_squad_key`), jüngste zuerst | jüngste zuerst |
| `PUT …/start-rights` | erlaubt (vorher 409) | unverändert |
| Relegation (F.6) | `outcome` je Person `user:<id>`; die Anmeldung in der Relegations- bzw. Playoff-Staffel trägt `user_id`, `registration_type: "solo"`, `identity_key "<tid>:user:<id>"` | unverändert |
| Protokoll | `league.start_right.*` dazu `user_id` | unverändert |

**Wo die Person zusagt:** unter Teams (`/teams`) im Block **Als Spieler** - auch ohne Team und solange die neue Season „Aus“ ist - und auf
der Ligaseite (`OwnPlayerRow` mit Herkunft, Startrecht, „Abmelden“). Die Verwaltung: Knopf „Neue Season aus …“ ohne Sperre, Vorschau mit
Spielern (`SeasonSuccessorSheet solo`), Startrechte im Reiter „Anmeldung und Kader“ (`SeasonStartRightsPanel solo`). Los und
Nachmeldungen bleiben für Spieler gesperrt (S.1).

**Season-Historie (S10).** Geprüft, nichts zu bauen: Der Endstand hält je Einzel-Anmeldung `sides.<reg>.player_ids = [user_id]` und
flach `player_ids` (`league_final._people`), `league_history.for_player` findet die Person darüber - Platz, Zone, Meister wie beim
Co-Team; `league_current.for_player` kennt Einzel-Anmeldungen seit P1. Test: `test_the_profile_shows_the_solo_season_of_the_person`.

**Begriffe je Teilnehmerart (S12).** Eine Quelle je Seite: im Web `leagueTerms(quelle)` (`lib/leagueParticipants.js`, Art aus
`participant_kind` der Liga, `team_mode` der Staffel oder `kind` einer Antwort), im Server `league_participants.terms(...)`.
Profil: `entry` (Co-Team/Spieler), `side` (Team/Spieler) je mit Ein- und Mehrzahl, Artikel und Fürwort, `captain`, `leads`, `roster`
(in der Solo-Liga `null` - die Stelle fällt weg), dazu Wem-Fall, Heimseite und die Ansprache `you` („ihr“ bzw. „du“) fürs Web; die
Server-Sätze per Du stehen bei ihrem Ablauf (`league_successor._person_text`, `league_start_rights`). Umgestellt mit P4: Ligaseite (Unterseite „Spieler“, Zähler, Platzhalter, Einteilung, Terminregeln,
Regelwerk-Hinweis), Folge-Season und Startrechte (Verwaltung und eigene Sicht), Eingang, Liga N (Zonen, Staffelgröße, Belegung), Staffel-
Seite, Leitstand („Startrechte ansehen“), Platzprüfung (`league_staffel_plan.suggest(kind=…)`), Regelwerk-Baustein Check-in (nur für
Solo-Seasons mit `participant_kind` in den Daten - Team-Seasons: Daten und Text wie vorher). Den Rest (Matchseite, Abschluss, Strafen,
Erinnerungen, Gesamtwertung) zieht #2815 nach, siehe S.5.

**Gegenprobe:** Ohne Solo-Liga bleiben Schlüssel, Antworten, Merker und Texte wie vorher (`test_league_solo_successor_flow.py`
Team-Gegenprobe, die bestehenden Suites F.2/F.2a unverändert grün, `leagueTerms.test.js`). Keine Migration.

### S.5 Solo-Liga – Spielbetrieb bis zum Abschluss, Begriffe auf den restlichen Flächen (#2815, Rest aus #1629)

Die Solo-Staffel **spielt** wie eine Team-Staffel: „Liga starten“ macht den Spielplan der Personen fest, dann Check-in, Veto, Melden und
Bestätigen, Vorfälle, Proteste, Strafen, Erinnerungen und der Abschluss mit Endstand. Kein zweiter Ablauf - die Sperren aus S.1 fallen
weg, der Rest war seit P3 (Kader und Aufstellung je Person) und P4 (Folge-Season) schon da. Abnahme: Eine Solo-Season startet und läuft bis
zum Abschluss ohne Team-Begriffe und ohne Team-ID (`test_league_solo_operations_flow.py`, über die echten Routen).

**Weggefallen** (Liga-Entscheidung 313 aufgehoben mit dem Auftrag zu #2815):

| Sperre bis #2815 | jetzt |
| --- | --- |
| Status `live`, `paused`, `completed`, `results_published` einer Solo-Staffel 400 (`staffel_guard.staffel_status_problem`) | wie Team-Staffel |
| fester Spielplan (`stages/{id}/generate`, `bracket/from-format` mit `preview=false`, `bracket/apply`) 400 (`solo_fixed_plan_problem`) | wie Team-Staffel |
| Check-in an der Anmeldung (`POST …/checkin`, `…/registrations/{id}/checkin`, `PATCH …/registrations/{id}` mit `checked_in`/`no_show`) 409 | antwortet wie in der Team-Staffel; eingecheckt wird im Spiel |
| Warnung `solo_operations_follow` in „Was fehlt noch?“, Satz im Staffel-Überblick | entfernt |

Weiter gesperrt: das **Los auf mehrere Staffeln** (`DRAW_FOLLOWS`, S.1, Nr. 306) - die Leitung teilt Personen im Eingang zu.

**Ergebnis und Endstand:** Die Meldung trägt je Seite die Person als Liste (S.3). Der Endstand (`league_final_tables`) hat `team_ids: []`,
je Seite `team_id: null` und `player_ids: [<person>]`, die Zeilen keine Team-ID. Den Abschluss erfahren die Personen selbst
(`notify_captains` über `responsible_ids` der Einzel-Anmeldung), der Meister mit dem Saisonende-Moment wie beim Co-Team.

**Sonderweg „Spieler zuteilen“ nach dem Start:** wie beim Co-Team eine **Nachmeldung** (`late_entry`, Vorschau und Bestätigung unter
`…/staffeln/{tid}/late-entries/{reg}`, B.4/G.1). Die Prüfungen des Zuteilens (schon in der Staffel, gesperrtes Konto, andere Staffel der
Season, Liga N mit Grund, Befangenheit) gelten unverändert.

**Strafen (E.3) in der Solo-Season:** Die Seite ist die Person. Jede Strafe trifft sie (`target_type: "player"` mit `user_id`, optional
`registration_id` = ihre Einzel-Anmeldung); Punktabzug, Map- und Spielverlust und Disqualifikation wirken über ihre Einzel-Anmeldung, eine
Spielsperre nach Anzahl Spielen zählt deren Spiele. Eine **Teamsperre** gibt es dort nicht.

| Fall | Antwort |
| --- | --- |
| `target_type: "squad"` | 422 „In einer Solo-Liga trifft jede Strafe die Person selbst – bitte die Person wählen.“ |
| `kind: "team_ban"` | 422 „Eine Teamsperre gibt es in einer Solo-Liga nicht – …“ |
| Person ohne Einzel-Anmeldung in der Season (Seiten-Strafe oder genannte Anmeldung) | 422 „Diese Person spielt in dieser Season nicht.“ |
| Übersicht `GET …/sanctions` | `participant_kind: "solo"`, `kinds` ohne `team_ban`, jede Art `targets: ["player"]`; `targets[].squads[]` sind die Einzel-Anmeldungen (`squad_id: null`, `user_id`, `players` = die Person) |

Team-Seasons: Eingaben, Antworten und Wirkung unverändert (`test_league_sanctions_*`).

**Begriffe auf den restlichen Flächen (S12):** Im Server je Ablauf ein Satz per Du für die Solo-Staffel (an die Person selbst), Team-Texte
unverändert:

| Ablauf | Solo-Staffel |
| --- | --- |
| Check-in (`match_flow`) | „Beide Seiten sind eingecheckt – du kannst starten …“ (`READY_SOLO`), „… ist eingecheckt.“ ohne Spielerzahl, Melde-Hinweis „du und … haben noch nicht eingecheckt“, 403 „Einchecken können nur die beiden Spieler selbst …“ (`not_a_side_detail`) |
| Veto (`league_veto._tell(…, solo=…)`) | „Veto läuft – du bist am Zug“, „Map-Veto wartet – du bist am Zug“, „Tipp auf … „Bereit zum Veto““, „du kannst starten“; 403 „Ziehen kann nur der Spieler, der am Zug ist.“ |
| Vorfälle (`league_incidents._tell(…, solo_text=…)`) | „… stimmt deinem Vorschlag zu …“, „Nachweise kannst du …“; 403 „Vorfälle melden die beiden Spieler selbst …“, Antwort „… die Gegenseite.“ ohne Captain |
| Proteste (`league_procedures.submit`) | „aus deiner Sicht“, „ob du … hingewiesen hast“, „ein Verfahren von dir. Ergänze es …“, „Du hast ein Verfahren …“ |
| Verschiebung (`league_schedule`) | 403 „… beantragen die beiden Spieler selbst“ bzw. „… entscheiden die beiden Spieler selbst“; „In dieser Season wird nicht selbst verschoben.“ (für beide Arten) |
| Erinnerungen (`league_reminders`) | Texte waren schon neutral; „Liga-Spiel in …“ erreicht beide Personen (Test) |
| Abschluss-Cockpit (`league_final.blockers`) | „kein Spieler mehr in der Wertung“, „Spieler stehen gleich …“ (`league_participants.terms`) |
| Matchseite (`GET /api/matches/{id}/page`) | `league.participant_kind: "solo"` - das Web wählt damit die Begriffe |

Im Web nehmen Matchseite (Check-in, Veto, Vorfälle, Meldung, Problem melden), Abschluss-Reiter, Strafen, Gesamtwertung, Belohnungen und die
Rundmail-Kreise im Leitstand die Wörter aus `leagueTerms` (`lib/leagueParticipants.js`). App: unverändert (A9, G.2).

## 13. Feature-Matrix (Stand G.3, 15.11.2026)

Abschnitt 26 B des Auftrags vom 02.11., zuerst geführt in der privaten Projektnotiz (Stand 02.11., `main` 385beb0b3), hier auf dem
Stand nach Phase G. Regel gegen Funktion im Einzelnen: [liga/regelwerksabgleich.md](liga/regelwerksabgleich.md); Abnahme:
[liga/abnahme.md](liga/abnahme.md); Abschluss: [liga/abschlussbericht.md](liga/abschlussbericht.md).

**Status:** *vorhanden* (gab es vor dem Ausbau) · *teilweise* (ein benannter Teil fehlt) · *fehlend* · *implementiert* (gebaut, ohne
eigenen automatischen Test) · *getestet* (gebaut, automatische Tests in Backend, Vitest oder Playwright) · *abgenommen* (zusätzlich
in der Gesamtabnahme G.1 mit echtem MongoDB, echter API und Browser bei 390/1440 px; die Spalte nennt das Szenario).

| Bereich | Funktion | Status | Paket · PR | Issue |
| --- | --- | --- | --- | --- |
| Rahmen | Liga, Season, Liga N, Staffel | abgenommen (Sz. 1) | Stufe 1 | – |
| Rahmen | Spielplan einfach und doppelt, spielfrei | abgenommen (Sz. 5: 16 Teams, 120 Spiele) | A.2 #2217 | – |
| Rahmen | Sperrwochen, Standardtermin | getestet | Stufe 1, A.3 #2220 | – |
| Rahmen | Season-Prüfung vor Veröffentlichung („Was fehlt noch?“) | abgenommen (Sz. 1) | C.2 #2257 | – |
| Rahmen | Season-Seite mit Reitern, geführte Einrichtung | getestet | #2279 | #2267 |
| Rahmen | Neue Season aus der Vorgängerin, Auf- und Abstieg, Zonen | abgenommen (Sz. 18) | F.2 #2397 | #1627 |
| Rahmen | Platzprüfung je Liga N in der Vorschau der neuen Season (mehrere Staffeln) | getestet | – | #1627 |
| Rahmen | Zielregel je Zone über Staffeln hinweg („die zwei besten Zweiten“): Punkte je Spiel, Map-Differenz je Spiel, Entscheid der Leitung ohne Los; gilt erst nach Abschluss aller Staffeln | getestet | – | #1627 |
| Rahmen | Startrechte für die nächste Season: getrennte Zustände (Prognose, bestätigt, Zusage, Teilnahme), Annahmefrist, Nachrückerregel, einmalige Nachricht „Aufstieg bestätigt“ - je Season einstellbar, ohne Einstellung wie F.2 | getestet | F.2a | #1627 |
| Rahmen | Sportlicher Auf- und Abstieg als Regel je Spiel, Solo-Ligen | fehlend | – | #1627 |
| Rahmen | Unterbesetzte Divisionen zusammenlegen | fehlend | – | #1628 |
| Rahmen | Eigene Staffel-Seite in der Liga-Verwaltung, Turnierliste ohne Staffeln | getestet (Pakete A–D) | #2497, #2505, #2508, Paket D | #2262 |
| Rahmen | Erweiterbarkeit: Edition je Season, Partien ohne Maps, Playoffs, freier Name je Liga N | fehlend (Prüfbericht vorhanden: [liga/erweiterbarkeit.md](liga/erweiterbarkeit.md)) | F.3 #2399 | #2400, #2401, #2404, #2405 |
| Anmeldung | Selbstanmeldung mit Co-Team | abgenommen (Sz. 3) | B.4 #2244 | #1623 |
| Anmeldung | Anmeldefenster, Startplätze, Warteliste | abgenommen (Sz. 3, 4: letzter Platz bei gleichzeitiger Annahme); Warteliste getestet | B.4 #2244 | #1623 |
| Anmeldung | Genehmigung, Ablehnung, Zuteilung, Eingang | abgenommen (Sz. 4) | B.4 #2244 | – |
| Anmeldung | Zulassung je Season, zwei Co-Teams eines Hauptteams | getestet | B.4 #2244 | #1665 |
| Anmeldung | Gastteams: Kennzeichen der Liga-Leitung, Verein bzw. Schule, Plakette auf allen Flächen, Datenschutzhinweis für Gäste, Rechte-Audit | getestet | B.4 „Gastteams“ | #1665 |
| Anmeldung | Los auf mehrere Staffeln einer Liga N: Seed, Vorschau, Tausch mit Grund, Protokoll, Vorschlag der Staffelzahl | getestet | – | #1623 |
| Anmeldung | Neue Co-Teams zuerst in die unterste Liga N, höher nur mit Grund | getestet | – | #1623 |
| Anmeldung | Eigenes Team: zweite Person entscheidet | getestet | #2248 | #2245 |
| Anmeldung | Anmeldung trotz fehlender Angaben, Sperre erst beim Check-in | getestet | #2320 | #2313 |
| Anmeldung | Automatisch annehmen | getestet | #2355 | #2348 |
| Anmeldung | Nachmeldung nach dem Season-Start: Frist, Verlängerung, Spiele in offenen Wochen, Hinweis in der Tabelle | abgenommen (G.1 Nachmeldung) | G.1 #2423, #2422 | – |
| Anmeldung | Datenschutztext für externe Teilnehmer | teilweise: Feld und Zustimmung getestet, freigegebener Wortlaut fehlt | B.4 | Entscheidung Nr. 1 |
| Regeln | Versioniertes Regelwerk, eigene Seite, PDF, Änderungen, Zustimmung | abgenommen (Sz. 1, 3) | B.2 #2231 | #1646 |
| Regeln | Regelwerk aus den Einstellungen: Bausteine, Variablen, Freigabe | getestet | #2286, #2291 | #2269 |
| Berechtigung | Eine Prüfung für Anmeldung, Aufstellung, Check-in | abgenommen (Sz. 14, Grenzfälle „Sperren“) | B.3 #2234 | #2204 |
| Berechtigung | Spiel-ID Format, Eindeutigkeit je Season | getestet | B.3 #2234 | #2204 |
| Berechtigung | Kadergrenzen, Stichtag, Wartezeit, Transfers, Protokoll | getestet | B.3 #2234 | #2204 |
| Berechtigung | Plattform, Crossplay, Eingabegerät je Season | getestet | #2282 | #2270 |
| Berechtigung | Sperre wirkt, nie beide Seiten, Mindestkader | abgenommen (Sperre, Grenzfälle); beide Seiten und Mindestkader getestet | A.4 #2222 | #2202 |
| Rechte | Bereich Ligen, Zuständige je Liga | abgenommen (Grenzfälle „Rechte“, auch negativ) | B.1 #2227, #2241 | #2203 |
| Rechte | Befangenheit (Ergebnis, Protest, Strafe, Termin, Anmeldung) | abgenommen (Grenzfälle „Rechte“) | B.1 #2227 | #2203 |
| Modi | Anlegen, umbenennen | vorhanden | – | – |
| Modi | Status, Ergebnisregel, Schutz bei Verwendung, Symbol | getestet | C.1 #2247, #2280 | #2206 |
| Spiele | Eigene Spielseite mit Reitern | getestet | #2263, #2277 | #2249 |
| Maps | Bibliothek, Map × Modus, Import | vorhanden | – | – |
| Maps | Inaktiv, Warnung beim Archivieren | getestet | C.2 #2257 | #2207 |
| Pools | Versionen, Season-Pool, Festhalten am Spiel | abgenommen (Sz. 2) | Stufe 1, C.2 | – |
| Pools | Vergleich, Mindestgröße je Modus, Map in einem Schritt sperren | getestet | C.2 #2257 | #2207 |
| Ausrüstung | Bibliothek je Spiel, Sperrliste je Season, Unterkategorien, Aufsätze je Waffe, im Regelwerk | getestet (mit Browser-Specs `ausruestung-*.spec.js`) | C.4 #2272, #2292, #2300, #2303, #2314, #2315 | #2218 |
| BO | BO1 bis BO7, 3:0 bis 3:2, Modus je Map | abgenommen (Sz. 9) | A.2 #2217 | – |
| BO | Länge der Modusfolge gegen Best of | getestet | C.2 #2257 | – |
| Ergebnis | Melden, Bestätigen, 48 h, Korrektur | abgenommen (Sz. 9, 10, 13, Fristen-Job) | Stufe 1, A.2 | – |
| Ergebnis | Regel je Modus, Endstand gegen Sieger, Punkte Pflicht | abgenommen (Fehleingaben) | C.3 #2258 | #1617 |
| Ergebnis | Seite, Status, Nachweis, Wiederholung je Map | getestet | C.3 #2258, D.5 #2364 | #1617 |
| Termine | Vorschlag, Annahme, Standardtermin, mehrere Termine | abgenommen (Sz. 6) | Stufe 1, A.3 | – |
| Termine | Verschiebungsantrag, Historie, überfällig, 72-h-Regel | getestet (Grenzfälle: Terminänderung macht den Check-in ungültig) | D.1 #2255, #2407 | #2194 |
| Ablauf | Check-in, Bereit, Start | abgenommen (Sz. 7, Fristen-Job) | D.2 #2283, #2323 | #1652 |
| Veto | Ablauf, Timer, Zeitüberschreitung, Historie, Plan | abgenommen (Sz. 8) | D.3 #2293 | #1618 |
| Veto | Vorgabe der Woche, Bereit-Start | getestet | #2353 | #2326 |
| Veto | Oberfläche live, Zuschauer, TV | abgenommen (Sz. 8 im Browser); TV getestet | D.4 #2359 | #1651 |
| Veto | Seitenwahl, Aufstellungsgröße je Modus | fehlend (bewusst ohne Seitenwahl, Nr. 92) | – | #2402 |
| Technik | Vorfälle: Disconnect, Pause, Rehost, Wiederholung, MOSS | getestet | D.5 #2362, #2364 | #1619 |
| Technik | Vorfallarten und MOSS je Season schaltbar | fehlend | – | #2403 |
| Tabelle | Punkte, Maps, Differenz, Korrektur | abgenommen (Sz. 11, 13) | Stufe 1, A.2 | – |
| Tabelle | Direkter Vergleich, Mini-Tabelle, Entscheid der Leitung | abgenommen (Sz. 16) | E.1 #2259 | #1625, #1559 |
| Tabelle | Default-Win, Punktabzug | abgenommen (Sz. 14, 15) | E.1 #2259, E.3 #2370 | #1625 |
| Tabelle | Remis-Schalter, Tabellenende, Punkte nach gewonnenen Maps | getestet | E.1 #2259, #2319 | #1625, #2312 |
| Proteste | Beanstandung, Protest, Stellungnahme, Entscheidung, Korrektur | abgenommen (Sz. 12, 13) | E.2 #2366 | #1619 |
| Proteste | Mehrere Beweise, Video-Links, MOSS-Datei, Fristen, Aufbewahrung | getestet | #2362, E.2 #2366 | #1619, #2360 |
| Proteste | Einspruch, zweite Person entscheidet | abgenommen (Sz. 13) | E.2 #2366 | #1619 |
| Strafen | Wettbewerbsstrafen mit Wirkung, Einspruch, Widerruf | abgenommen (Sz. 14) | E.3 #2370 | – |
| Verwaltung | Liga-Leitstand, Protokoll, Rundnachricht | getestet (mit `league-desk.spec.js`) | E.4 #2385 | #2209 |
| Nachrichten | Terminaktionen | vorhanden | – | – |
| Nachrichten | Erinnerungen 24 h, 1 h, Termin offen, Ergebnis fehlt, Veto, Discord-Direktnachricht | getestet (Versand an echte Dienste außerhalb der Abnahme) | E.5 #2381 | #1647 |
| Abschluss | Cockpit, Endstand, Meister, Wiederöffnen, Archiv | abgenommen (Sz. 17) | F.1 #2389 | #1645 |
| Abschluss | Solo-Liga: Spielbetrieb von „Liga starten“ bis zum Abschluss, Strafen je Person, Nachmeldung, Begriffe je Teilnehmerart | getestet | S.5 | #2815 |
| Belohnungen | Banner, Emblem, Medaille, Titel je Platz, Platzbereich und alle; Sammlung, Zeremonie, Teilen-Bild | abgenommen (Hauptweg „Belohnungen“) | F.4 #2411 | #2214 |
| Belohnungen | Rankingbanner, drei Embleme neben dem Namen, Filter der Sammlung | fehlend | – | – (Vorschlag A4 im Regelwerksabgleich) |
| Belohnungen | Sieger-Moment am TV mit Podest | fehlend | – | #2410 |
| Gesamtwertung | Punkte je Season-Platz, Spielerwertung, Abschluss, Belohnungen je Liga | abgenommen (Hauptweg „Gesamtwertung“) | F.5 #2415 | #2215 |
| Playoffs | Einstellungen an Season und Liga N, Kennzeichen „Playoff-Platz“, Setzliste über Kreuz aus dem Endstand, Vorschau | fehlend (Vertrag F.6) | #2404 Paket B | #2404 |
| Playoffs | Playoff-Staffel als Einfach-K.-o., Spielwochen je Runde, Heimrecht des besser Gesetzten, Veto ohne Vorgabe der Woche, Nichtantritt, Nachrücken | fehlend (Vertrag F.6) | #2404 Paket C | #2404 |
| Playoffs | Best of je Runde mit Veto-Vorlage je Best of | fehlend (Vertrag F.6) | #2404 Paket C2 | #2404 |
| Playoffs | Abschluss, Meister aus Playoffs, Spiel um Platz 3, Playoff-Belohnungen, Season-Seite, TV, PDF | fehlend (Vertrag F.6) | #2404 Paket D | #2404 |
| Relegation | Relegations-Staffel, Paarungen über Kreuz, Wirkung auf die Folge-Season | fehlend (Vertrag F.6; heute nur farbig) | #2404 Paket E | #2404, #1627 |
| Gesamtwertung | Meister-Bonus an den Playoff-Sieger, Zusatzpunkte je Playoff-Platz | fehlend (Vertrag F.6) | #2404 Paket F | #2404 |
| Regeln | Regelwerk-Baustein „Playoffs und Relegation“ (Anlage F) | fehlend (Vertrag F.6) | #2404 Paket F | #2404 |
| Playoffs | Profil, Historie, Mail, Glocke, Discord, Handbuch, App-Liste | fehlend (Vertrag F.6) | #2404 Paket G | #2404, #2173 |
| Playoffs | Doppel-K.-o., Wildcards, Finaltag, Hin- und Rückspiel | fehlend (Folgepakete) | #2404 Paket H | - |
| Historie | Season-Historie an Team und Spieler | getestet | F.2 #2397 | #1627 |
| Saisonende | Moment für Aufstieg, Abstieg und Meister aus dem bestätigten Endstand, einmal je Person, Hinweis an Profil und Teamseite (Web) | getestet | F.8 | #1639 |
| Öffentlich | Season-Seite mit Spieltagen und Teams, Startseite | abgenommen (Sz. 5, 11: Ligaseite 390/1440); Startseite getestet | #2378, #2327 | #2268, #2324 |
| Tests | Echtes MongoDB, Browser mit echter API, nächtlich | abgenommen (G.1 nächtlich in GitHub Actions) | A.2 #2217, #2373, G.1 #2423 | #1632 |
| Tests | Wackelige Frontend- und Browser-Tests unter Last | teilweise | – | #2390 |
| App | Kompatibel mit allen neuen Feldern | getestet | laufend | – |
| App | Check-in, Veto live, Anmeldestatus, Zonen, Historie, Belohnungen (LionsAPP 1.7.10) | getestet (App-Tests), nicht in G.1 | G.2 #2419 | #2173 (Rest offen) |
| App | Anmelden, Vorfälle, Verfahren, Ergebnis mit Maps, Strafen | fehlend (Web, die App nennt den Weg) | – | #2173 |

**Funde der Systemanalyse (D-1 bis D-20):**

| Fund | Paket · PR | Stand |
| --- | --- | --- |
| D-1 falscher Nichtantritt | A.3 #2220 (Zwischenlösung), D.2 #2283 (`started_at` beim Start) | erledigt |
| D-2 Liga-Kampflos unsichtbar | A.3 #2220 | erledigt |
| D-3 Einspruchsfenster nach Pause | A.3 #2220, in der Liga abgelöst durch E.2 (`protest_hours`, ruht in Sperrzeiten) | erledigt |
| D-4 gesperrtes Konto aufstellbar | A.4 #2222 | erledigt, abgenommen |
| D-5 Kader unter Teamgröße | A.4 #2222 | erledigt |
| D-6 beide Seiten | A.4 #2222 | erledigt |
| D-7 vorgetäuschte Regel-Zustimmung | B.2 #2231, B.4 #2244 | erledigt |
| D-8 alte Antwortfrist | A.3 #2220 | erledigt |
| D-9 Ablehnung eskaliert | A.3 #2220 | erledigt |
| D-10 Einspruch nimmt Sieg | E.2 #2366 (Wirkung offener Proteste je Season, Vorgabe „zählt vorläufig“) | erledigt, abgenommen (Sz. 12) |
| D-11 Terminänderung spurlos | A.3 #2220, D.1 #2255 (Historie) | erledigt |
| D-12 Maps bei `/forfeit` | A.3 #2220 | erledigt |
| D-13 Karte nach Meldung | A.3 #2220 | erledigt |
| D-14 Spielplan per API löschbar | A.3 #2220 | erledigt |
| D-15 Season-Stand | A.3 #2220 | erledigt |
| D-16 Kaderaufnahme ohne Hinweis | A.4 #2222 | erledigt |
| D-17 Freigabe Teamverwaltung | A.4 #2222 | erledigt |
| D-18 Start ab 17 Teams | A.3 #2220 | erledigt |
| D-19 Standardtermin in Sperrzeit | A.3 #2220 | erledigt |
| D-20 veraltete Doku (10.11., zehn Wochen, BO3, acht Teams, 3/1/0) | je Paket, Rest G.3 | erledigt: Hinweis oben in diesem Papier, Handbuch Liga leiten und Spickzettel ohne feste Season-1-Werte |
