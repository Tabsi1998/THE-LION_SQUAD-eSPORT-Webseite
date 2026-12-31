# Mehrere Worker-Prozesse – Inventar (#1803)

Das Backend läuft standardmäßig mit **einem** uvicorn-Worker (`BACKEND_WORKERS`, Vorgabe 1, `backend/docker-entrypoint.py`). Ab etwa 80 Zuschauern
ist damit ein Kern voll (Lasttest #1683). Dieses Inventar hält fest, was im Code von einem einzigen Prozess ausgeht und
was davon schon erledigt ist. Es ist die Grundlage für die Teil-PRs:

1. **Inventar und Leader-Sperre** – erledigt: Planer und Discord-Bot laufen nur im Leader-Prozess
   (`backend/services/leader.py`, Betrieb: [Einzelläufer und Leader-Sperre](../BETRIEB.md#einzelläufer-und-leader-sperre-1803)).
2. **Änderungsstrom über Prozesse hinweg** – erledigt: gedeckelte Sammlung `change_event_log`, jeder Prozess liest mit
   (`backend/services/change_bus.py`, Betrieb: [Änderungsstrom über Prozesse](../BETRIEB.md#änderungsstrom-über-prozesse-1803)).
3. **Worker-Schalter** – erledigt: `BACKEND_WORKERS` (Vorgabe 1, 1–8), Lasttest `scripts/lasttest_worker.py`
   (Betrieb: [Mehrere Worker-Prozesse](../BETRIEB.md#mehrere-worker-prozesse-1803)). **Umschalten in Produktion ist ein
   eigener Betriebsschritt** mit Fabians Freigabe.
4. **Discord über Prozesse** – erledigt: Prozesse ohne Bot reichen Discord-Aufrufe an den Leader weiter
   (`backend/services/discord_relay.py`, Sammlung `discord_bot_calls`), Vormerkungen für Einbettungen und Brackets gehen
   über `discord_refresh_marks` (`backend/services/discord_marks.py`). Betrieb:
   [Discord über Prozesse](../BETRIEB.md#discord-über-prozesse-1803).

Lasttest (Teil 3): 150 SSE-Zuschauer über 4 Prozesse, 60 Änderungen – jede Meldung kam bei jedem Zuschauer an, gleiche
Reihenfolge, genau ein Leader; `Last-Event-ID` und die Anmeldung von Prozess 1 gelten an Prozess N. Auch der Strom mit echter
Anmeldung (Personal) an einem anderen Prozess als dem schreibenden liefert die vollen Pfade, Gäste die geschwärzten.

Stand: Dezember 2026 (nach Teil 4). Zeilen aus `backend/`.

## Einzelläufer

| Was | Wo | Mit mehreren Prozessen |
| --- | --- | --- |
| Planer (APScheduler, rund 75 Jobs) | `services/scheduler.py` `start_scheduler` | Nur im Leader. Zusätzlich sperrt jeder Takt für sich (`_single_replica`, Sperre `scheduler:<job>`), auch über Container hinweg. Ohne eigene Sperre: `discord_bot_watch` und `discord_voice_xp` (nur im Leader, wo der Bot läuft) und `ops_reachability` (prüft bei Datenbank-Ausfall ohne Sperre, Meldungen laufen über die Alarm-Sperre) |
| Discord-Bot (Gateway) | `services/discord_runtime.py` `BotRunner` | Nur im Leader (`start_if_enabled` fragt `leader.may_run_singletons()`). Vorher je Prozess eine Verbindung: Nachrichten, XP und Beitritte zählten doppelt, Begrüßungen konnten doppelt gehen |
| Migrationen | `services/migrations.py` | Eigene Sperre (`schema_migration_lock`): einer migriert, die anderen warten |
| Indizes, Abzeichen, Mailvorlagen, Navigation beim Start | `server.py` `lifespan` | Laufen in jedem Prozess. Upserts – bis auf `seed_default_nav` (liest, dann einfügen): zwei gleichzeitige Starts könnten doppelt anlegen |
| Bildfassungen aufräumen | `server.py` `_start_variant_sweep` | In jedem Prozess, harmlos (löscht dieselben Dateien) |
| Nachläufer nach Anfragen | `result_hold.schedule_publication`, `media_scan.schedule_scan`, `crown_events.schedule_crown_sync`, `ops_alerts`, `achievement_recount`, `event_tally_stock` | Sicher: Turnier-Sperre, Claim in Mongo oder Versionsvergleich |
| Mail-Warteschlange | `services/mail_queue.py` | Sicher: Claim je Mail (`find_one_and_update`) |
| Erfolgs-Warteschlange | `services/achievement_queue.py` | Ohne Claim je Eintrag – sicher nur, weil der Job gesperrt läuft |

## Bricht – erledigt mit Teil 4

- **Discord-Aufrufe aus Anfragen**: Ein Prozess ohne Verbindung legt den Aufruf in `discord_bot_calls`, der Leader führt
  ihn aus und antwortet (alle Methoden von `BotRunner`, die die Verbindung brauchen, dazu `status`,
  `connected_guild_ids`, `system_channel_id`, `role_id` über `discord_relay.ask`, die Ticket-Räume und der
  Rollenabgleich nach Rangwechsel aus `discord_rank_refresh.refresh_soon`). Holt kein Leader binnen `PICKUP_SECONDS`
  (3 s) ab oder kommt keine Antwort in der Frist, meldet der Prozess wie bisher `bot_offline`. Offene Aufträge älter als
  `STALE_SECONDS` (30 s) holt der Leader nicht mehr ab. `test_every_bot_method_that_needs_the_connection_is_relayed`
  hält neue Bot-Methoden mit Verbindung in der Liste. Nicht weitergereicht: `live_client` (nur Planer-Jobs und
  Interaktionen, beide im Leader).
- **Discord-Merklisten** (`discord_embed_queue._dirty`, `discord_bracket_state._dirty`/`_revise`): In einem Prozess, der
  nicht führt, schreibt `request_refresh` die Vormerkung zusätzlich nach `discord_refresh_marks`; der Minuten-Job holt
  sie vor jedem Lauf ab (`scheduler._pull_discord_marks`). „Bracket nochmals überarbeiten“ (#2375) geht damit nicht
  mehr verloren.

## Kurz veraltet (je Prozess eigener Zwischenspeicher)

Jeder Prozess leert nur seinen eigenen Speicher; die anderen sehen die Änderung nach Ablauf der Frist.

| Speicher | Frist | Hinweis |
| --- | --- | --- |
| `live_queue_cache` | 2 s | geleert in jedem Prozess, sobald die Meldung dort ankommt (`accept_bus_event`) |
| `routes/event_display_routes.py` `_cache` | 5 s | hängt an `change_events.current_version()`; die Nummer steigt in jedem Prozess mit jeder Meldung |
| `change_events._scope_cache` | 45 s | rund 30 Aufrufer von `reset_scope_cache()` – seit Teil 2 leeren es alle Prozesse (über `change_event_log`) |
| `maintenance` Schreibpause | 1 s | |
| `admin_mfa_policy` | 10 s | **sicherheitsrelevant:** eingeschaltete Zwei-Faktor-Pflicht greift in anderen Prozessen bis zu 10 s später |
| `league_veto_routes` Zuschauer | 2 s | |
| `ops_alerts`/`ops_monitor` Einstellungen | 30 s | |
| `ops_reachability`, `crown_events`, `team_levels`, `achievement_visibility`, `mobile_routes` Season, `reference_running_cache`, `league_overall`, `jersey_numbers`, `dolibarr_identity` | 15–60 s | |
| `partner_pages`, `partner_platforms`, `payment_qr` | 2–10 min | |

## Grenzen je Prozess

Diese Grenzen gelten mit N Prozessen N-fach:

- Printful-Budget (`printful_client._RATE_WINDOWS`: 100 Aufrufe/Minute je Prozess gegen 120 je Shop) – mit zwei
  Prozessen drohen 429-Antworten.
- Bild-Erkennung (`reference_result_image_routes`: ein Bild gleichzeitig, eines je Konto) – N-fach CPU und Speicher.
- bcrypt-Pool (`auth.py`, 4 je Prozess), SVG-Raster und Bild-Bausteine (`svg_safe`, `shop_gamertag`, `shop_motifs`,
  `share_image_cache`).

Nicht betroffen: Anmelde- und Formular-Grenzen (`services/rate_limit.py`, in Mongo), Schreib-Sperren
(`services/mutation_lock.py`), Mail-Versand, Schreibpause fürs Backup.
